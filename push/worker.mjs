import {syncGroups,status} from './groups.mjs';
import {paths,site,snapshot,changes,pack,stillCurrent,quietUntil} from './events.mjs';
import {hash,subscription,send,endpoint} from './crypto.mjs';
import {tick} from './probe.mjs';
const minute=60000,day=86400000;
const sql=(env,q,...args)=>env.DB.prepare(q).bind(...args);
const origin=new URL(site).origin;
const mode=env=>env.MODE==='live'?'live':env.MODE==='pilot'?'pilot':'shadow';
const log=(env,name,value)=>sql(env,'INSERT OR REPLACE INTO monitor(name,val) VALUES(?,?)',name,String(value)).run();
function limited(input){
 return new ReadableStream({
  async start(c){
   const reader=input.getReader();let size=0;
   for(;;){
    const {value,done}=await reader.read();
    if(done){c.close();break}
    if((size+=value.length)>4096){c.error(Error('size'));await reader.cancel();break}
    c.enqueue(value);
   }
  }
 });
}
async function api(req,env){
 const path=new URL(req.url).pathname,from=req.headers.get('Origin');
 const headers={'Cache-Control':'no-store','Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'Content-Type',
  'Access-Control-Allow-Methods':'GET,POST,OPTIONS',Vary:'Origin','X-Content-Type-Options':'nosniff'};
 const reply=(status,data={})=>Response.json(data,{status,headers});
 if(req.method==='POST'&&path==='/poll'&&env.ADMIN&&req.headers.get('Authorization')==='Bearer '+env.ADMIN){
  await scheduled(env,true);
  return reply(200);
 }
 if(path==='/metrics'&&env.ADMIN&&req.headers.get('Authorization')==='Bearer '+env.ADMIN){
  const summary=await env.DB.batch([
   env.DB.prepare('SELECT grp,count(*) AS total FROM memberships GROUP BY grp'),
   env.DB.prepare("SELECT name,val FROM monitor WHERE name NOT GLOB 'gone:*'"),
   env.DB.prepare('SELECT state,count(*) AS total,sum(attempts) AS attempts FROM jobs GROUP BY state'),
   env.DB.prepare('SELECT grp,stamp FROM snapshots'),
   env.DB.prepare('SELECT grp,created,stamp,expiry,review FROM events ORDER BY created DESC LIMIT 20'),
   env.DB.prepare("SELECT count(*) AS pending,min(due) AS oldestDue FROM jobs WHERE state IN ('ready','queued','sending')"),
   env.DB.prepare('SELECT count(*) AS devices FROM subs WHERE pilot=0')]);
  return reply(200,{mode:mode(env),data:summary.map(r=>r.results)});
 }
 if(req.method==='GET'&&path==='/config'){
  return reply(200,{mode:mode(env),key:env.PUBLIC_KEY||'',protocol:2});
 }
 if(from!==origin||(mode(env)==='shadow'&&!['/remove','/sync','/status'].includes(path)))return reply(403);
 if(req.method==='OPTIONS')return reply(200);
 if(req.method!=='POST'||req.headers.get('Content-Type')!=='application/json'||!req.body)return reply(400);
 if(!(await env.LIMIT.limit({key:req.headers.get('cf-connecting-ip')||'unknown'})).success)return reply(429);
 let data;
 try{data=await new Response(limited(req.body)).json()}catch{return reply(400)}
 if(!data||typeof data.owner!=='string'||!/^[-_a-zA-Z0-9]{43}$/.test(data.owner))return reply(400);
 const owner=await hash(data.owner);
 if(path==='/status')return status(env,owner,reply);
 if(path==='/sync'){
  if(mode(env)==='shadow'&&data.groups?.length)return reply(503);
  return syncGroups(env,owner,data,reply);
 }
 if(await sql(env,'SELECT seq FROM push_versions WHERE owner=?',owner).first()&&path!=='/test')return reply(409);
 if(path==='/remove'){
  await sql(env,'DELETE FROM subs WHERE owner=? AND grp<>?',owner,'@v2').run();
  return reply(200);
 }
 if(path==='/subscribe'){
  if(!paths.has(data.group))return reply(400);
  let sub;
  try{sub=await subscription(data.subscription)}catch{return reply(400)}
  const id=await hash(sub.endpoint),now=Date.now();
  // One high-entropy device capability, never an identity supplied by another user.
  try{
   await sql(env,`INSERT INTO subs(id,owner,subscription,grp,since,renewed,quiet,reviews,pilot)
    SELECT ?,?,?,?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM push_versions WHERE owner=?) ON CONFLICT(owner) DO UPDATE SET
    since=CASE WHEN grp=excluded.grp AND id=excluded.id THEN since ELSE excluded.since END,
    id=excluded.id,grp=excluded.grp,renewed=excluded.renewed,subscription=excluded.subscription,
    quiet=excluded.quiet,reviews=excluded.reviews,pilot=excluded.pilot`,
    id,owner,JSON.stringify(sub),data.group,now,now,Number(data.quiet===true),Number(data.reviews===true),Number(mode(env)!=='live'),owner).run();
  }catch{return reply(409)}
  return reply(200,{id});
 }
 if(path==='/test'){
  const now=Date.now();
  const row=await sql(env,'UPDATE subs SET tested=? WHERE owner=? AND tested<? RETURNING *',now,owner,now-minute).first();
  if(!row)return reply(429);
  const target=(await sql(env,'SELECT grp FROM memberships WHERE owner=? ORDER BY grp LIMIT 1',owner).first())?.grp;
  if(!target)return reply(404);
  const packet={title:'Проверка уведомлений · '+target,body:'Это тест. Расписание не изменилось.',
   tag:'mgpu-test',test:true,group:target,expiry:now+5*minute};
  const result=await send(env,JSON.parse(row.subscription),packet,300);
  if([404,410].includes(result.status))await env.DB.batch([
   sql(env,`INSERT INTO monitor(name,val) SELECT 'gone:'||owner,id||':'||? FROM subs WHERE id=? AND subscription=?
    ON CONFLICT(name) DO UPDATE SET val=excluded.val`,now+90*day,row.id,row.subscription),
   sql(env,'DELETE FROM subs WHERE id=? AND subscription=?',row.id,row.subscription)]);
  await log(env,'test_status',result.status);
  if([404,410].includes(result.status))return reply(200,{gone:true});
  return reply(result.status>=200&&result.status<300?200:502,{accepted:result.status>=200&&result.status<300});
 }
 return reply(404);
}

export async function ingest(env,group,doc,now=Date.now()){
 const next=snapshot(doc,group,now);
 const old=await sql(env,'SELECT * FROM snapshots WHERE grp=?',group).first();
 // A repeated stale document is not a successful freshness observation.
 if(now-next.stamp>3600000)throw Error('snapshot');
 if(old&&old.stamp>=next.stamp)return;
 const revision=await hash(JSON.stringify([next.semester,next.rows,next.reviews]));
 const diff=old&&old.revision!==revision?changes(JSON.parse(old.payload),next,now):[];
 const statements=[sql(env,`INSERT INTO snapshots(grp,stamp,revision,payload) VALUES(?,?,?,?)
  ON CONFLICT(grp) DO UPDATE SET stamp=excluded.stamp,revision=excluded.revision,payload=excluded.payload
  WHERE snapshots.stamp=? AND snapshots.stamp<excluded.stamp`,group,next.stamp,revision,JSON.stringify(next),old?.stamp??-1)];
 for(const item of diff){
  const {id,packet,guard}=await pack(item,next,revision);
  statements.push(sql(env,`INSERT OR IGNORE INTO events
   SELECT ?,?,?,?,?,?,?,? WHERE EXISTS(SELECT 1 FROM snapshots WHERE grp=? AND stamp=? AND revision=?)`,
   id,group,next.stamp,now,item.expiry,Number(!!item.review),JSON.stringify(packet),JSON.stringify(guard),group,next.stamp,revision));
  if(mode(env)==='live'&&!item.review){
   statements.push(sql(env,`INSERT OR IGNORE INTO jobs(event,device,due)
    SELECT ?,s.id,? FROM memberships m JOIN subs s USING(owner) WHERE s.pilot=0 AND m.grp=? AND m.since<? AND s.renewed>?
    AND EXISTS(SELECT 1 FROM events WHERE id=?)`,id,now,group,next.stamp,now-90*day,id));
  }
 }
 await env.DB.batch(statements);
}
async function observe(env,group,stamp){
 if(stamp){
  const last=await sql(env,'SELECT stamp FROM snapshots WHERE grp=?',group).first();
  if(last?.stamp>=Date.parse(stamp)){
   if(Date.now()-last.stamp>3600000)throw Error('snapshot');
   return;
  }
 }
 const response=await fetch(site+paths.get(group)+'?push='+Date.now(),{redirect:'manual',cache:'no-store',signal:AbortSignal.timeout(12000)});
 if(!response.ok)throw Error('pages'+response.status);
 const doc=await response.json();
 if(stamp&&stamp!==doc.checked_at)throw Error('version');
 await ingest(env,group,doc);
}
// A bounded provider key; never put the device endpoint or credentials into monitor.
function providerKey(sub){
 try{
  const host=endpoint(sub.endpoint).hostname;
  if(host==='web.push.apple.com')return 'pause:apple';
  if(host==='fcm.googleapis.com')return 'pause:google';
  if(host==='updates.push.services.mozilla.com')return 'pause:mozilla';
  return 'pause:microsoft';
 }catch{return 'pause:unknown'}
}
export function outcome(status,attempt,retry,now){
 if(status>=200&&status<300)return ['accepted',now];
 if([404,410].includes(status))return ['gone',now];
 const value=String(retry??'').trim();
 // Retry-After is either delta-seconds or an HTTP date, never both.
 const delay=/^\d+$/.test(value)?Number(value)*1000:Date.parse(value)-now;
 const wait=Math.max(Math.min(15*minute,30000*2**Math.min(5,Math.max(0,attempt))),Number.isFinite(delay)?delay:0);
 if([401,403].includes(status))return ['ready',now+Math.max(wait,15*minute)];
 if(!status||[408,429].includes(status)||status>=500)return ['ready',now+wait];
 return ['rejected',now];
}
export async function deliver(env,{event,device},transport=send,now=Date.now()){
 const row=await sql(env,`SELECT j.attempts,e.packet,e.guard,e.grp,e.stamp,e.expiry,e.review,
  s.quiet,s.subscription,m.grp AS target,m.since,p.revision,p.stamp AS verifiedAt,
  CASE WHEN json_extract(e.guard,'$.revision')<>p.revision THEN p.payload END AS payload
  FROM jobs j JOIN events e ON e.id=j.event JOIN snapshots p ON p.grp=e.grp
  LEFT JOIN subs s ON s.id=j.device LEFT JOIN memberships m ON m.owner=s.owner AND m.grp=e.grp WHERE j.event=? AND j.device=? AND j.state='queued'`,event,device).first();
 if(!row)return;
 const done=(state,due=now)=>sql(env,"UPDATE jobs SET state=?,due=? WHERE event=? AND device=? AND state='queued'",state,due,event,device).run();
 if(mode(env)!=='live'||row.grp!==row.target||row.since>=row.stamp||row.review||
    row.expiry<=now||row.payload&&!stillCurrent(JSON.parse(row.guard),JSON.parse(row.payload),row.revision))return done('obsolete');
 let sub;
 try{sub=JSON.parse(row.subscription)}catch{return done('rejected')}
 const provider=providerKey(sub);
 const pause=await sql(env,'SELECT val FROM monitor WHERE name=?',provider).first();
 if(Number(pause?.val)>now)return Number(pause.val)>=row.expiry?done('exhausted'):done('ready',Number(pause.val));
 if(now-row.verifiedAt>3600000)return done('ready',now+5*minute);
 const packet={...JSON.parse(row.packet),event};
 if(row.quiet&&!packet.urgent&&quietUntil(now)>now)return done('ready',quietUntil(now));
 const lock=await sql(env,`UPDATE jobs SET state='sending',attempts=attempts+1,due=?
  WHERE event=? AND device=? AND state='queued' AND attempts=? AND EXISTS(
   SELECT 1 FROM memberships m JOIN subs s USING(owner) JOIN snapshots p ON p.grp=m.grp
   WHERE s.id=? AND s.subscription=? AND s.pilot=0 AND m.grp=? AND m.since<? AND p.revision=?)`,now+2*minute,event,device,row.attempts,device,row.subscription,row.grp,row.stamp,row.revision).run();
 if(!lock.meta.changes)return;
 let result;
 try{result=await transport(env,sub,packet,(row.expiry-now)/1000)}
 catch{result={status:0}}
 let [state,due]=outcome(result.status,row.attempts,result.retry,now);
 // Transient failures remain eligible until expiry, with capped exponential backoff.
 if(state==='ready'&&due>=row.expiry)state='exhausted';
 const attempt=row.attempts+1;
 if(state==='gone')await env.DB.batch([
  sql(env,`INSERT INTO monitor(name,val) SELECT 'gone:'||owner,id||':'||? FROM subs
   WHERE id=? AND subscription=? AND EXISTS(SELECT 1 FROM jobs WHERE event=? AND device=? AND state='sending' AND attempts=?)
   ON CONFLICT(name) DO UPDATE SET val=excluded.val`,Date.now()+90*day,device,row.subscription,event,device,attempt),
  sql(env,`DELETE FROM subs WHERE id=? AND subscription=? AND EXISTS(
   SELECT 1 FROM jobs WHERE event=? AND device=? AND state='sending' AND attempts=?)`,
   device,row.subscription,event,device,attempt)]);
 if(result.status===401||result.status===403||result.status===429)await sql(env,`INSERT INTO monitor(name,val) VALUES(?,?)
  ON CONFLICT(name) DO UPDATE SET val=excluded.val WHERE CAST(monitor.val AS INTEGER)<CAST(excluded.val AS INTEGER)`,provider,String(due)).run();
 await sql(env,"UPDATE jobs SET state=?,due=? WHERE event=? AND device=? AND state='sending' AND attempts=?",state,due,event,device,attempt).run();
}
export async function drain(env,now=Date.now(),groups=[...paths.keys()]){
 if(mode(env)!=='live')return;
 // Provider pauses are checked per device, so healthy providers keep draining.
 if(!groups.length)return;
 const {results}=await sql(env,`UPDATE jobs SET state='queued',due=? WHERE rowid IN
  (SELECT rowid FROM jobs WHERE state IN ('ready','sending','queued') AND due<=?
    AND event IN (SELECT id FROM events WHERE grp IN (${groups.map(()=>'?').join(',')}))
    ORDER BY due LIMIT 300)
  RETURNING rowid AS reservation,event,device`,now+3*minute,now,...groups).all();
 const batches=[];
 for(let i=0;i<results.length;i+=5)batches.push({body:results.slice(i,i+5).map(({event,device})=>({event,device}))});
 if(!batches.length)return;
 try{await env.JOBS.sendBatch(batches)}
 catch(error){
  // The outcome may be ambiguous: keep queued jobs eligible for existing messages,
  // but shorten only our unclaimed reservations to the next minute. Do not touch
  // sending/accepted jobs or a newer lease. A crash still uses the original lease.
  for(let i=0;i<results.length;i+=90){
   const ids=results.slice(i,i+90).map(r=>r.reservation);
   await sql(env,`UPDATE jobs SET due=? WHERE state='queued' AND due=? AND rowid IN (${ids.map(()=>'?').join(',')})`,
    now+minute,now+3*minute,...ids).run();
  }
  throw error;
 }
}
async function scheduled(env,manual=false){
 const now=Date.now();
 let version={};
 try{
  const res=await fetch(site+'published.json?t='+now,{cache:'no-store',signal:AbortSignal.timeout(8000)});
  if(res.ok)version=await res.json();
 }catch{}
 const results=await Promise.allSettled([manual?null:tick(env,now),...[...paths.keys()].map(g=>observe(env,g,version[g]))]);
 await log(env,'poll',JSON.stringify({at:now,success:results.map(x=>x.status==='fulfilled'?true:/^(snapshot|pages[0-9]+|version|dispatch)$/.test(x.reason?.message)?x.reason.message:x.reason?.name)}));
 const good=[...paths.keys()].filter((g,i)=>results[i+1].status==='fulfilled');
 if(good.length)await drain(env,now,good);
 if(new Date(now).getUTCMinutes()===0){
  await env.DB.batch([sql(env,'DELETE FROM subs WHERE renewed<?',now-90*day),
   sql(env,"DELETE FROM monitor WHERE name GLOB 'gone:*' AND CAST(substr(val,45) AS INTEGER)<=?",now),
   sql(env,'DELETE FROM push_versions WHERE updated<? AND NOT EXISTS(SELECT 1 FROM subs WHERE subs.owner=push_versions.owner)',now-90*day),
   sql(env,'DELETE FROM jobs WHERE event IN (SELECT id FROM events WHERE expiry<?)',now-7*day),
   sql(env,'DELETE FROM events WHERE expiry<?',now-7*day)]);
 }
}
export default {
 async fetch(req,env){try{return await api(req,env)}catch{
  const path=new URL(req.url).pathname;
  console.warn('MGPU push API failure:', ['/config','/status','/sync','/subscribe','/remove','/poll','/metrics','/test'].includes(path)?path:'other');
  return Response.json({error:'unavailable'},{status:503,headers:{
   'Cache-Control':'no-store','Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'Content-Type',
   'Access-Control-Allow-Methods':'GET,POST,OPTIONS',Vary:'Origin','X-Content-Type-Options':'nosniff'}});
 }},
 async scheduled(_,env){await scheduled(env)},
 async queue(batch,env){
  for(const msg of batch.messages){
   for(const job of msg.body)await deliver(env,job);
   msg.ack();
  }
 }
};

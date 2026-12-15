import test from 'node:test';
import assert from 'node:assert/strict';
import {database} from './push-db.mjs';
import {readFileSync} from 'node:fs';
import {createECDH,randomBytes,generateKeyPairSync,verify} from 'node:crypto';
import {snapshot,changes,paths,stillCurrent,pack,quietUntil} from '../push/events.mjs';
import worker,{ingest,drain,deliver,outcome} from '../push/worker.mjs';
import {endpoint,send,b64} from '../push/crypto.mjs';
const now=Date.parse('2026-01-01T10:00:00Z'),group='ИОЗ-231';
function doc(grp=group){
 return {group:grp,status:'ok',semester_start:'2026-01-01',semester_end:'2026-06-01',periods:[['2026-01-01','2026-06-01']],
  checked_at:new Date(now-60000).toISOString(),source_live:true,vk_ok:true,entries:[
   {id:'a',group:grp,date:'2026-01-02',time:'14:10',end:'15:30',subject:'Курс',teacher:'А',room:'101'}]};
}
function delta(patch,grp=group){
 const d=doc(grp),old=snapshot(d,grp,now);
 Object.assign(d.entries[0],patch);d.checked_at=new Date(now).toISOString();
 return changes(old,snapshot(d,grp,now),now);
}
for(const grp of paths.keys())for(const [field,value,label] of [
 ['cancelled',true,'отменено'],['date','2026-01-03','Перенос'],['time','14:20','времени'],
 ['room','102','аудитории'],['subject','Язык','дисциплины'],['teacher','Б','преподавателя'],
 ['format','онлайн','формата'],['end','15:25','времени']]){
 test(grp+' '+field,()=>assert.ok(delta({[field]:value},grp)[0].title.includes(label)));
}
test('semantic changes, merged fields and no technical churn',()=>{
 assert.deepEqual(delta({id:'b',subject:' Курс ',room:'101 ',source:'vk'}),[]);
 const [item]=delta({date:'2026-02-02',time:'14:20',room:'123'});
 for(const s of ['2 февраля','14:20','123','101'])assert.ok(item.body.includes(s));
});
test('baseline, partial, wrong group, expired, bulk, semester, stale queue',async()=>{
 const d=doc(),a=snapshot(d,group,now);
 for(const p of [{source_live:false},{vk_ok:false},{group:'ИОЗ-232'},{entries:[]},{entries:[...d.entries,...d.entries]}])
  assert.throws(()=>snapshot({...d,...p},group,now));
 const b={...a,stamp:now,rows:a.rows.map(r=>({...r,room:'102'}))};
 for(const prev of [null,b,{...a,semester:'x'}])assert.deepEqual(changes(prev,b,now),[]);
 assert.deepEqual(changes(a,b,now+86400000*2),[]);
 const {guard}=await pack(changes(a,b,now)[0],b,'v');
 assert.equal(stillCurrent(guard,a,'w'),false);
 assert.equal(stillCurrent(guard,b,'v'),true);
 const extra={...b.rows[0],subgroup:'2',id:'y'};
 assert.match(changes(a,{...a,stamp:now,rows:[...a.rows,extra]},now)[0].body,/Подгруппа 2/);
 for(const rows of [[],Array(7).fill(extra)])assert.equal(changes(a,{...b,rows},now)[0].title,'Расписание обновлено');
});
test('night boundary Moscow, retry and expiry',()=>{
 assert.equal(quietUntil(Date.parse('2026-12-31T20:00Z')),Date.parse('2027-01-01T05:00Z'));
 assert.equal(quietUntil(now),now);
 for(const n of [0,401,403,429,500,502])assert.equal(outcome(n,0,'120',now)[1]>=now+120000,true);
 for(const n of [404,410])assert.equal(outcome(n,0,null,now)[0],'gone');
 assert.equal(outcome(400,0,null,now)[0],'rejected');
});
const ec=createECDH('prime256v1'),sub={endpoint:'https://fcm.googleapis.com/fcm/send/abcdefghijklm',keys:{auth:b64(randomBytes(16)),p256dh:b64(ec.generateKeys())}};
test('endpoint boundaries, signed encrypted packet without transport',async()=>{
 for(const bad of ['https://localhost/abcdefghijklm',sub.endpoint+'?x=1',sub.endpoint.replace('.com','.com.fake'),sub.endpoint.replace('https','http')])assert.throws(()=>endpoint(bad));
 const {privateKey,publicKey}=generateKeyPairSync('ec',{namedCurve:'prime256v1'});
 await send({VAPID:JSON.stringify(privateKey.export({format:'jwk'}))},sub,{tag:'test',body:'SECRET'},120,async(url,o)=>{
  const [a,b,s]=o.headers.Authorization.split('t=')[1].split(',')[0].split('.');
  assert.ok(verify('sha256',Buffer.from(a+'.'+b),{key:publicKey,dsaEncoding:'ieee-p1363'},Buffer.from(s,'base64url')));
  assert.equal(o.redirect,'manual');assert.equal(Buffer.from(o.body).includes('SECRET'),false);
  assert.equal(o.body[20],65);return new Response(null,{status:201});
 });
});
function setup(){
 const {db,DB}=database(),queue=[];
 const env={MODE:'live',DB,JOBS:{sendBatch:bs=>queue.push(...bs.flatMap(b=>b.body))},LIMIT:{limit:()=>({success:true})}};
 const owner=b64(randomBytes(32));
 const api=(path,data={},origin='https://dmikir999.github.io')=>worker.fetch(new Request('https://example.org/'+path,{method:'POST',
  headers:{Origin:origin,'Content-Type':'application/json'},body:JSON.stringify({owner,group,subscription:sub,...data})}),env);
 return {db,env,queue,api};
}
for(const scenario of ['accepted','pilot','switch','remove','gone','recovery','quiet','shadow','late','expired','pause']){
 test('D1 + queue '+scenario,async()=>{
  const {db,env,queue,api}=setup(),d=doc();
  assert.equal((await api('subscribe',{},'https://example.org')).status,403);
  if(scenario==='pilot')env.MODE='pilot';
  for(let i=0;i<2;i++)assert.equal((await api('subscribe',{quiet:scenario==='quiet'})).status,200);
  if(scenario!=='late')db.exec('UPDATE subs SET since=1');
  env.MODE=scenario==='shadow'?'shadow':'live';
  await ingest(env,group,d,now);await drain(env,now);assert.equal(queue.length,0);
  d.checked_at=new Date(now).toISOString();d.entries[0].room='103';
  for(let i=0;i<2;i++)await ingest(env,group,d,now);
  await drain(env,now);await drain(env,now);
  if(['pilot','shadow','late'].includes(scenario))return assert.equal(queue.length,0);
  assert.equal(queue.length,1);
  if(scenario==='switch')await api('subscribe',{group:'ИЯЗ-231'});
  if(scenario==='remove')await api('remove');
  if(scenario==='pause')db.exec("INSERT INTO monitor VALUES ('pause:google','2000000000000')");
  if(scenario==='recovery'){await drain(env,now+200000);assert.equal(queue.length,2)}
  let calls=0;
  const transport=()=>{calls++;return {status:scenario==='gone'?410:201}};
  const t=now+(scenario==='quiet'?36000000:scenario==='expired'?90000000:0);
  for(let i=0;i<2;i++)await deliver(env,queue[0],transport,t);
  assert.equal(calls,['accepted','gone','recovery'].includes(scenario)?1:0);
  if(scenario==='gone')assert.equal(db.prepare('SELECT count(*) n FROM subs').get().n,0);
 });
}
test('SW isolates group and expiry, opens only the application or the official wall',async()=>{
 const {runInNewContext}=await import('node:vm');
 const listeners={},shown=[],opened=[],windows=[];
 const scope='https://dmikir999.github.io/ioz231/';
 const self={registration:{scope,showNotification:(title,args)=>shown.push(args.data)},
  clients:{matchAll:()=>windows,openWindow:url=>opened.push(url)},
  addEventListener:(type,fn)=>listeners[type]=fn};
 const caches={open:()=>({match:()=>new Response(group)})};
 runInNewContext(readFileSync('docs/sw.js','utf8'),{self,caches,URL,__SHELL__:[]});
 const p={group,expiry:Date.now()+60000,stamp:now,title:'Тест',body:'Текст',url:'https://example.org/',date:'2026-01-02'};
 const dispatch=(type,event)=>listeners[type]({...event,waitUntil:x=>x});
 for(const patch of [{group:'ИОЗ-232'},{expiry:0},{date:'https://example.org/'},{}])
  await dispatch('push',{data:{json:()=>({...p,...patch})}});
 assert.equal(shown.length,1);
 const click=data=>dispatch('notificationclick',{notification:{data,close(){}}});
 await click(shown[0]);
 assert.equal(new URL(opened[0]).searchParams.get('day'),p.date);
 assert.equal(new URL(opened[0]).searchParams.get('published'),String(now));
 assert.ok(opened[0].startsWith(scope));
 await click({...p,review:42});
 assert.equal(opened[1],'https://vk.com/wall-70091881_42');
 let message;
 windows.push({url:scope,focus(){},postMessage:v=>message=v});
 await click(p);
 assert.equal(message.type,'open');assert.equal(message.date,p.date);assert.equal(opened.length,2);
});
test('unconfirmed reviews never produce a notification',()=>{
 const d=doc(),a=snapshot(d,group,now);
 d.checked_at=new Date(now).toISOString();
 for(const [text,expected] of [['ИОЗ-2310',0],['ИЯЗ-231',0],['ИОЗ-231',0]]){
  d.notices=[{status:'review',post_owner:-70091881,post_id:100,text,url:'https://vk.com/wall-70091881_100',timestamp:now/1000,lesson_dates:['2026-01-02']}];
  assert.equal(changes(a,snapshot(d,group,now),now).length,expected);
 }
});

test('migration preserves legacy audience and first subscription date, rejects old writes',async()=>{
 const {db,api}=setup();
 db.exec('DROP TRIGGER legacy_insert; DROP TRIGGER legacy_update; DROP TRIGGER clear_groups; DROP TABLE memberships');
 await api('subscribe');db.exec('UPDATE subs SET since=7');
 const migrate=()=>db.exec(readFileSync('push/002-groups.sql','utf8'));
 migrate();migrate();
 const status=async()=>await (await api('status')).json();
 assert.deepEqual((await status()).groups,[group]);
 const groups=[group,'ИОЗ-232'];
 assert.equal((await api('sync',{groups,seq:1})).status,200);
 migrate();
 assert.deepEqual((await status()).groups.sort(),groups);
 const since=db.prepare('SELECT since FROM memberships WHERE grp=?');
 assert.equal(since.get(group).since,7);assert.ok(since.get(groups[1]).since>7);
 for(const path of ['subscribe','remove'])assert.equal((await api(path)).status,409);
 assert.equal((await api('sync',{groups:[groups[1]],seq:3})).status,200);
 assert.equal((await api('sync',{groups,seq:2})).status,409);
 assert.deepEqual((await status()).groups,[groups[1]]);
 assert.equal((await api('sync',{groups:[],seq:4})).status,200);
 assert.equal((await api('sync',{groups,seq:3})).status,409);
 assert.deepEqual((await status()).groups,[]);
 for(const invalid of [['bad'],[group,group],null])assert.equal((await api('sync',{groups:invalid,seq:5})).status,400);
});
test('multi-group fanout and last-minute opt-out are isolated',async()=>{
 const {db,api,env,queue}=setup();
 const groups=[group,'ИОЗ-232'];
 await api('sync',{groups,seq:1});
 db.exec('UPDATE memberships SET since=1');
 for(const g of paths.keys()){
  const d=doc(g);await ingest(env,g,d,now);
  d.checked_at=new Date(now).toISOString();d.entries[0].teacher='Б';
  await ingest(env,g,d,now);
 }
 await drain(env,now);assert.equal(queue.length,2);
 await api('sync',{groups:[group],seq:2});
 const sent=[];
 for(const job of queue)await deliver(env,job,(_env,_sub,p)=>{sent.push(p.group);return {status:201}},now);
 assert.deepEqual(sent,[group]);
});
test('fresh corrections after a long outage preserve the baseline and supersede stale jobs',async()=>{
 const {db,env,api,queue}=setup();
 await api('sync',{groups:[group],seq:1});db.exec('UPDATE memberships SET since=1');
 const d=doc();await ingest(env,group,d,now);
 d.entries[0].room='222';d.checked_at=new Date(now).toISOString();
 await assert.rejects(ingest(env,group,d,now+7200000),/snapshot/);
 const later=now+86400000;
 d.checked_at=new Date(later).toISOString();await ingest(env,group,d,later);
 await drain(env,later);assert.equal(queue.length,1);
 d.entries[0].room='333';d.checked_at=new Date(later+1000).toISOString();
 await ingest(env,group,d,later+1000);await drain(env,later+1000);
 const sent=[];
 for(const job of queue)await deliver(env,job,(_env,_sub,p)=>{sent.push(p.body);return {status:201}},later+1000);
 assert.equal(sent.length,1);assert.match(sent[0],/222 → 333/);
});
test('distinct dates open distinct days and same-day changes are grouped',()=>{
 const d=doc(),a=snapshot(d,group,now);
 const r=a.rows[0];
 const items=changes(a,{...a,stamp:now,rows:[{...r,room:'102'},{...r,id:'b',time:'15:40',end:'17:00'},{...r,id:'c',date:'2026-01-03'}]},now);
 assert.equal(items.length,2);assert.match(items[0].title,/: 2/);assert.equal(items[1].date,'2026-01-03');
});

test('offline opt-out followed by rejoin does not replay earlier changes',async()=>{
 const {db,api}=setup();
 const groups=[group,'ИОЗ-232'];
 await api('sync',{groups,seq:1});
 db.exec('UPDATE memberships SET since=1');
 const {since}=await (await api('sync',{groups,reset:[group],seq:2})).json();
 assert.ok(since[group]>1);assert.equal(since[groups[1]],1);
});
test('stale publication holds queued work until a verified update',async()=>{
 const {db,api,env,queue}=setup();
 await api('sync',{groups:[group],seq:1});db.exec('UPDATE memberships SET since=1');
 const d=doc();await ingest(env,group,d,now);
 d.checked_at=new Date(now).toISOString();d.entries[0].room='222';
 await ingest(env,group,d,now);await drain(env,now);
 let accepted=0;
 const send=()=>{accepted++;return {status:201}};
 await deliver(env,queue[0],send,now+3600001);assert.equal(accepted,0);
 const fresh=now+4000000;
 d.checked_at=new Date(fresh).toISOString();
 await ingest(env,group,d,fresh);await drain(env,fresh);
 await deliver(env,queue[1],send,fresh);assert.equal(accepted,1);
});

test('Apple Web Push omits Topic for diagnostics and changes, other providers retain it',async()=>{
 const {privateKey}=generateKeyPairSync('ec',{namedCurve:'prime256v1'});
 const env={VAPID:JSON.stringify(privateKey.export({format:'jwk'}))};
 for(const tag of ['mgpu-test','a'.repeat(43)]){
  for(const url of ['https://web.push.apple.com/isolated-test',sub.endpoint]){
   const packet={tag,body:'local only'};
   const result=await send(env,{...sub,endpoint:url},packet,300,async(_,options)=>{
    const headers=new Headers(options.headers);
    assert.equal(headers.get('Topic'),url===sub.endpoint?tag.slice(0,32):null);
    assert.equal(headers.get('Content-Encoding'),'aes128gcm');
    assert.equal(headers.get('TTL'),'300');
    return new Response(null,{status:201});
   });
   assert.equal(packet.tag,tag);
   assert.equal(result.status,201);
  }
 }
});

test('unexpected API/database failure retains CORS and safe JSON',async()=>{
 const {env,api}=setup();
 env.DB={prepare(){throw Error('private database details')}};
 const response=await api('status');
 assert.equal(response.status,503);
 assert.equal(response.headers.get('Access-Control-Allow-Origin'),'https://dmikir999.github.io');
 assert.deepEqual(await response.json(),{error:'unavailable'});
});
test('repeated stale snapshot fails freshness check',async()=>{
 const {env}=setup(),d=doc();
 await ingest(env,group,d,now);
 await assert.rejects(ingest(env,group,d,now+3660001),/snapshot/);
});
test('parallel failures of one provider preserve the longer backoff',async()=>{
 const {db,env,api,queue}=setup(),d=doc();
 await api('sync',{groups:[group],seq:1});
 const owner=b64(randomBytes(32)),device={...sub,endpoint:sub.endpoint+'-other'};
 assert.equal((await api('sync',{owner,groups:[group],seq:1,subscription:device})).status,200);
 db.exec('UPDATE memberships SET since=1');
 await ingest(env,group,d,now);
 d.checked_at=new Date(now).toISOString();d.entries[0].room='222';
 await ingest(env,group,d,now);await drain(env,now);
 assert.equal(queue.length,2);
 let arrived=0,release;
 const gate=new Promise(r=>{release=r});
 const wait=async()=>{if(++arrived===2)release();await gate};
 const slow=deliver(env,queue[0],async()=>{await wait();return {status:429,retry:'900'}},now);
 const fast=deliver(env,queue[1],async()=>{await wait();await slow;return {status:429,retry:'60'}},now);
 await Promise.all([slow,fast]);
 assert.equal(Number(db.prepare("SELECT val FROM monitor WHERE name='pause:google'").get().val),now+900000);
});

test('queue publish failure is recovered from durable database after restart',async()=>{
 const {db,env,api,queue}=setup(),d=doc();
 await api('sync',{groups:[group],seq:1});
 db.exec('UPDATE memberships SET since=1');
 await ingest(env,group,d,now);
 d.checked_at=new Date(now).toISOString();d.entries[0].room='222';
 await ingest(env,group,d,now);
 await assert.rejects(drain({...env,JOBS:{sendBatch:()=>{throw Error('queue unavailable')}}},now));
 assert.equal(db.prepare("SELECT count(*) n FROM jobs WHERE state='queued'").get().n,1);
 await drain(env,now+59999);assert.equal(queue.length,0);
 await drain(env,now+60000);
 assert.equal(queue.length,1);
 let calls=0;
 await deliver(env,queue[0],()=>{calls++;return {status:201}},now+60000);
 await deliver(env,queue[0],()=>{calls++;return {status:201}},now+60000);
 assert.equal(calls,1);
 assert.equal(db.prepare("SELECT state FROM jobs").get().state,'accepted');
});
test('transient transport errors survive multiple worker restarts and respect expiry',async()=>{
 const {db,env,api,queue}=setup(),d=doc();
 await api('sync',{groups:[group],seq:1});
 db.exec('UPDATE memberships SET since=1');
 await ingest(env,group,d,now);
 d.checked_at=new Date(now).toISOString();d.entries[0].room='222';
 await ingest(env,group,d,now);
 let t=now;
 for(const code of [503,0,429,201]){
  await drain({...env},t);
  const job=queue.shift();assert.ok(job);
  await deliver({...env},job,()=>({status:code}),t);
  const state=db.prepare('SELECT state,due,attempts FROM jobs').get();
  assert.equal(state.state,code===201?'accepted':'ready');
  t=state.due;
 }
 assert.equal(db.prepare('SELECT attempts FROM jobs').get().attempts,4);
});

test('provider pause does not block other providers',async()=>{
 const {db,env,api,queue}=setup(),d=doc();
 await api('sync',{groups:[group],seq:1});
 const apple={...sub,endpoint:'https://web.push.apple.com/isolated-test'};
 await api('sync',{owner:b64(randomBytes(32)),groups:[group],seq:1,subscription:apple});
 db.exec('UPDATE memberships SET since=1');
 await ingest(env,group,d,now);d.checked_at=new Date(now).toISOString();d.entries[0].room='222';
 await ingest(env,group,d,now);
 db.exec("INSERT INTO monitor VALUES('pause:google','2000000000000')");
 await drain(env,now);assert.equal(queue.length,2);
 const sent=[];
 for(const job of queue)await deliver(env,job,(_env,s)=>{sent.push(s.endpoint);return {status:201}},now);
 assert.deepEqual(sent,[apple.endpoint]);
});
test('transient failure beyond six attempts can recover while notification remains current',async()=>{
 const {db,env,api,queue}=setup(),d=doc();
 await api('sync',{groups:[group],seq:1});db.exec('UPDATE memberships SET since=1');
 await ingest(env,group,d,now);d.checked_at=new Date(now).toISOString();d.entries[0].room='222';
 await ingest(env,group,d,now);
 let t=now;
 for(let i=0;i<8;i++){
  d.checked_at=new Date(t).toISOString();await ingest(env,group,d,t);
  await drain(env,t);const job=queue.shift();assert.ok(job);
  await deliver(env,job,()=>({status:i===7?201:503}),t);
  const state=db.prepare('SELECT state,due FROM jobs').get();
  assert.equal(state.state,i===7?'accepted':'ready');t=state.due;
 }
 assert.equal(db.prepare('SELECT attempts FROM jobs').get().attempts,8);
});

test('provider rejection tombstone blocks stale replay without advancing sequence; expires safely',async()=>{
 const {db,api}=setup();
 assert.equal((await api('sync',{groups:[group],seq:1})).status,200);
 const initial=await (await api('status')).json();
 db.prepare("INSERT INTO monitor SELECT 'gone:'||owner,id||':'||? FROM subs").run(Date.now()+86400000);
 db.exec('DELETE FROM subs');
 assert.equal((await (await api('status')).json()).gone,initial.id);
 assert.equal((await api('sync',{groups:[group],seq:2})).status,410);
 assert.equal((await (await api('status')).json()).seq,1);
 const replacement={...sub,endpoint:sub.endpoint+'-new'};
 assert.equal((await api('sync',{groups:[group],seq:2,subscription:replacement})).status,200);
 assert.equal(db.prepare('SELECT count(*) n FROM subs').get().n,1);
 assert.equal((await api('sync',{groups:[group],seq:3})).status,410);
 db.exec("UPDATE monitor SET val=substr(val,1,43)||':0' WHERE name GLOB 'gone:*'");
 assert.equal((await (await api('status')).json()).gone,null);
});

test('ambiguous enqueue failure preserves claimed and accepted jobs',async()=>{
 const {db,env,api,queue}=setup(),d=doc();
 for(let i=0;i<3;i++)assert.equal((await api('sync',{owner:b64(randomBytes(32)),groups:[group],seq:1,
  subscription:{...sub,endpoint:sub.endpoint+'-ambiguous-'+i}})).status,200);
 db.exec('UPDATE memberships SET since=1');
 await ingest(env,group,d,now);
 d.checked_at=new Date(now).toISOString();d.entries[0].room='222';
 await ingest(env,group,d,now);
 const seen=new Set(),transport=(_env,s)=>{
  assert.ok(!seen.has(s.endpoint));seen.add(s.endpoint);return {status:201};
 };
 let release,started;
 const gate=new Promise(r=>{release=r}),entered=new Promise(r=>{started=r});
 let pending;
 await assert.rejects(drain({...env,JOBS:{sendBatch:async bs=>{
  queue.push(...bs.flatMap(b=>b.body));
  await deliver(env,queue[0],transport,now);
  pending=deliver(env,queue[1],async(...args)=>{started();await gate;return transport(...args)},now);
  await entered;
  throw Error('ack lost');
 }}},now),/ack lost/);
 assert.equal(db.prepare("SELECT count(*) n FROM jobs WHERE state='accepted'").get().n,1);
 assert.equal(db.prepare("SELECT due FROM jobs WHERE state='sending'").get().due,now+120000);
 assert.equal(db.prepare("SELECT due FROM jobs WHERE state='queued'").get().due,now+60000);
 release();await pending;
 await drain(env,now+60000);
 for(const job of queue)await deliver(env,job,transport,now+60000);
 assert.equal(seen.size,3);
 assert.equal(db.prepare("SELECT count(*) n FROM jobs WHERE state='accepted'").get().n,3);
 db.close();
});

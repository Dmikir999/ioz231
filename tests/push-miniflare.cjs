// Optional local smoke. NODE_PATH may point to a local installation of esbuild and miniflare.
const {Miniflare,convertV4MiniflareOptions}=require('miniflare');
const {buildSync}=require('esbuild');
const {readFileSync}=require('node:fs');
const {createECDH,randomBytes}=require('node:crypto');
const assert=require('node:assert/strict');
const script=buildSync({stdin:{contents:`import worker from './push/worker.mjs';
export default {fetch(req,env){return worker.fetch(req,{...env,LIMIT:{limit:()=>({success:true})}})}}`,resolveDir:process.cwd()},bundle:true,format:'esm',write:false}).outputFiles[0].text;
const mf=new Miniflare(convertV4MiniflareOptions({workers:[{name:'local',modules:true,script,compatibilityDate:'2026-06-01',d1Databases:['DB'],bindings:{MODE:'live'},outboundService:()=>new Response(null,{status:503})}]}));
async function run(){
 const db=await mf.getD1Database('DB');
 const sql=file=>db.batch(readFileSync(file,'utf8').replace(/^--.*$/gm,'').trim().split(/;\s*(?=CREATE |INSERT OR IGNORE INTO memberships SELECT owner|$)/).filter(Boolean).map(s=>db.prepare(s)));
 await sql('push/schema.sql');
 await db.prepare("INSERT INTO subs(id,owner,subscription,grp,since,renewed,pilot) VALUES('id','old','{}','ИОЗ-231',123,456,0)").run();
 await sql('push/002-groups.sql');await sql('push/002-groups.sql');
 assert.equal((await db.prepare("SELECT since FROM memberships WHERE owner='old'").first()).since,123);
 const owner=randomBytes(32).toString('base64url');
 const subscription={endpoint:'https://fcm.googleapis.com/fcm/send/isolated-test',keys:{auth:randomBytes(16).toString('base64url'),p256dh:createECDH('prime256v1').generateKeys().toString('base64url')}};
 const post=(groups,seq)=>mf.dispatchFetch('https://unit.invalid/sync',{method:'POST',headers:{Origin:'https://dmikir999.github.io','Content-Type':'application/json'},body:JSON.stringify({owner,subscription,groups,seq})});
 const a=['ИОЗ-231','ИОЗ-232'];
 const res=await post(a,1);assert.equal(res.status,200);assert.deepEqual((await res.json()).groups.sort(),a);
 assert.equal((await post([],1)).status,409);
 assert.deepEqual((await (await post([a[1]],2)).json()).groups,[a[1]]);
 assert.deepEqual((await (await post([],3)).json()).groups,[]);
 assert.equal((await db.prepare("SELECT COUNT(*) AS n FROM memberships").first()).n,1);
 const {ingest,drain,deliver}=await import('../push/worker.mjs');
 const d=JSON.parse(readFileSync('docs/schedule.json','utf8'));
 const row=d.entries.find(r=>r.room&&!r.cancelled),t=Date.parse(row.date+'T00:00:00+03:00');
 d.source_live=true;d.vk_ok=true;d.checked_at=new Date(t-60000).toISOString();
 const queue=[],usage={reads:0,writes:0};
 function meter(result){
  usage.reads+=result.meta.rows_read;
  usage.writes+=result.meta.rows_written;
  return result;
 }
 const DB={
  prepare(q){return {bind(...args){
   const stmt=db.prepare(q).bind(...args);
   return {stmt,run:async()=>meter(await stmt.run()),all:async()=>meter(await stmt.all()),first:async()=>meter(await stmt.all()).results[0]};
  }}},
  batch:async statements=>(await db.batch(statements.map(s=>s.stmt))).map(meter)
 };
 const env={DB,MODE:'live',JOBS:{sendBatch:bs=>queue.push(...bs.flatMap(b=>b.body))}};
 await db.prepare("UPDATE subs SET renewed=? WHERE owner='old'").bind(t).run();
 const count=Number(process.env.LOCAL_DEVICES||10);
 await db.batch(Array.from({length:count-1},(_,i)=>db.prepare("INSERT INTO subs(id,owner,subscription,grp,since,renewed,pilot) VALUES(?,?,'{}',?,1,?,0)").bind('test'+i,'test'+i,d.group,t)));
 await ingest(env,d.group,d,t);
 usage.reads=0;usage.writes=0;
 row.room='TEST';d.checked_at=new Date(t).toISOString();
 await ingest(env,d.group,d,t);await drain(env,t);
 assert.equal(queue.length,count);
 for(const job of queue)await deliver(env,job,()=>({status:201}),t);
 assert.equal((await db.prepare("SELECT COUNT(*) AS n FROM jobs WHERE state='accepted'").first()).n,count);
 console.log('Local D1 counters',count,usage);
 const cleanup=await db.prepare("DELETE FROM jobs WHERE event IN (SELECT id FROM events WHERE expiry<?)").bind(t+86400001).run();
 console.log('Cleanup writes',cleanup.meta.rows_written);
 console.log('Local workerd + D1 migration, multi-group sync, stale request and removal passed');
}
run().finally(()=>mf.dispose());

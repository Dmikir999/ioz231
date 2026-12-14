// SQLite and a stub transport only. No Cloudflare, HTTP, VAPID or provider latency.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {database} from './push-db.mjs';
import {ingest,drain,deliver} from '../push/worker.mjs';
const seed=JSON.parse(readFileSync('docs/schedule.json','utf8'));
const row=seed.entries.find(r=>!r.cancelled&&r.room);
const t=Date.parse(row.date+'T00:00:00+03:00');
for(const scenario of ['healthy','provider-outage'])for(const count of [100,500,1000,5000]){
 const {DB,db}=database(),queue=[];
 let batches=0,rounds=0,accepted=0,attempts=0,googleFailures=0;
 const delivered=new Set();
 const env={DB,MODE:'live',JOBS:{sendBatch:records=>{
  batches+=records.length;
  for(const record of records)queue.push(...record.body);
 }}};
 const d={...structuredClone(seed),source_live:true,vk_ok:true,checked_at:new Date(t-60000).toISOString()};
 const insert=db.prepare("INSERT INTO subs(id,owner,subscription,grp,since,renewed,pilot) VALUES(?,?,?,?,?,?,0)");
 db.exec('BEGIN');
 for(let i=1;i<=count;i++){
  const host=i%2?'https://fcm.googleapis.com/fcm/send/':'https://web.push.apple.com/';
  insert.run(String(i),String(i),JSON.stringify({endpoint:host+'isolated-load-'+i}),d.group,t-120000,t-120000);
 }
 db.exec('COMMIT');
 await ingest(env,d.group,d,t);
 d.checked_at=new Date(t).toISOString();d.entries.find(r=>r.id===row.id).room='TEST';
 const start=performance.now();
 await ingest(env,d.group,d,t);
 const scheduled=performance.now();
 while(accepted<count&&rounds<30){
  const at=t+60000*rounds++;
  await drain(env,at);
  for(const job of queue.splice(0))await deliver(env,job,(_env,sub)=>{
   attempts++;
   const google=sub.endpoint.includes('fcm.googleapis.com');
   if(scenario==='provider-outage'&&google&&at<t+180000){
    googleFailures++;return {status:429,retry:'120'};
   }
   assert.ok(!delivered.has(job.device),'no duplicate successful transport calls');
   delivered.add(job.device);accepted++;return {status:201};
  },at);
  if(scenario==='provider-outage'&&rounds===1){
   assert.ok(accepted>0,'healthy provider must deliver during the outage');
   assert.ok(googleFailures>0,'inject a real provider error');
  }
 }
 assert.equal(accepted,count);
 assert.equal(db.prepare("SELECT count(*) n FROM jobs WHERE state='accepted'").get().n,count);
 console.log(JSON.stringify({scenario,count,rounds,batches,accepted,attempts,googleFailures,queueOperationsEstimate:batches*3,insertMs:Math.round(scheduled-start),totalMs:Math.round(performance.now()-start)}));
 db.close();
}

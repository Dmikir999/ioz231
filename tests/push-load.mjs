// SQLite and a stub transport only. No Cloudflare, HTTP, VAPID or provider latency.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {database} from './push-db.mjs';
import {ingest,drain,deliver} from '../push/worker.mjs';
const seed=JSON.parse(readFileSync('docs/schedule.json','utf8'));
const row=seed.entries.find(r=>!r.cancelled&&r.room);
const t=Date.parse(row.date+'T00:00:00+03:00');
for(const count of [100,500,1000,5000]){
 const {DB,db}=database(),queue=[];
 let batches=0,rounds=0,accepted=0;
 const env={DB,MODE:'live',JOBS:{sendBatch:records=>{
  batches+=records.length;
  for(const record of records)queue.push(...record.body);
 }}};
 const d={...structuredClone(seed),source_live:true,vk_ok:true,checked_at:new Date(t-60000).toISOString()};
 const insert=db.prepare("INSERT INTO subs(id,owner,subscription,grp,since,renewed,pilot) VALUES(?,?,'{}',?,?,?,0)");
 db.exec('BEGIN');
 for(let i=1;i<=count;i++)insert.run(String(i),String(i),d.group,t-120000,t-120000);
 db.exec('COMMIT');
 await ingest(env,d.group,d,t);
 d.checked_at=new Date(t).toISOString();d.entries.find(r=>r.id===row.id).room='TEST';
 const start=performance.now();
 await ingest(env,d.group,d,t);
 const scheduled=performance.now();
 while(accepted<count&&rounds<30){
  const at=t+60000*rounds++;
  await drain(env,at);
  for(const job of queue.splice(0))await deliver(env,job,()=>{accepted++;return {status:201}},at);
 }
 assert.equal(accepted,count);
 assert.equal(db.prepare("SELECT count(*) n FROM jobs WHERE state='accepted'").get().n,count);
 console.log(JSON.stringify({count,rounds,batches,accepted,insertMs:Math.round(scheduled-start),totalMs:Math.round(performance.now()-start)}));
 db.close();
}

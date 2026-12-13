import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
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
 for(const s of ['02.02','14:20','123','101'])assert.ok(item.body.includes(s));
});
test('baseline, partial, wrong group, expired, bulk, semester, stale queue',async()=>{
 const d=doc(),a=snapshot(d,group,now);
 for(const p of [{source_live:false},{vk_ok:false},{group:'ИОЗ-232'},{entries:[]},{entries:[...d.entries,...d.entries]}])
  assert.throws(()=>snapshot({...d,...p},group,now));
 const b={...a,stamp:now,rows:a.rows.map(r=>({...r,room:'102'}))};
 for(const prev of [null,b,{...a,semester:'x'},{...a,stamp:now-86400001}])assert.deepEqual(changes(prev,b,now),[]);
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
 const db=new DatabaseSync(':memory:');db.exec(readFileSync('push/schema.sql','utf8'));
 const queue=[];
 function prepare(q,args=[]){
  const stmt=db.prepare(q);
  return {bind:(...v)=>prepare(q,v),first:()=>stmt.get(...args),all:()=>({results:stmt.all(...args)}),run:()=>({meta:stmt.run(...args)})};
 }
 const env={MODE:'live',DB:{prepare,batch:ss=>ss.map(s=>s.run())},JOBS:{sendBatch:bs=>queue.push(...bs.flatMap(b=>b.body))},LIMIT:{limit:()=>({success:true})}};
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
  if(scenario==='pause')db.exec("INSERT INTO monitor VALUES ('pause','2000000000000')");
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
test('reviews require explicit matching group and official source',()=>{
 const d=doc(),a=snapshot(d,group,now);
 d.checked_at=new Date(now).toISOString();
 for(const [text,expected] of [['ИОЗ-2310',0],['ИЯЗ-231',0],['ИОЗ-231',1]]){
  d.notices=[{status:'review',post_owner:-70091881,post_id:100,text,url:'https://vk.com/wall-70091881_100',timestamp:now/1000,lesson_dates:['2026-01-02']}];
  assert.equal(changes(a,snapshot(d,group,now),now).length,expected);
 }
});

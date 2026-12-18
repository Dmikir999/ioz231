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
 for(const rows of [[],Array(7).fill(extra)])assert.equal(changes(a,{...b,rows},now)[0].title,'📋 Расписание обновлено');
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

async function pendingPair(){
 const {db,env,api,queue}=setup();
 await api('sync',{groups:[group],seq:1});
 db.exec('UPDATE memberships SET since=1');
 const d=doc();
 Object.assign(d.entries[0],{date:'2026-01-01',time:'13:00',end:'13:30'});
 d.entries.push({...d.entries[0],id:'b',time:'16:00',end:'17:30',room:'201'});
 await ingest(env,group,d,now);
 async function publish(t){
  d.checked_at=new Date(t).toISOString();
  await ingest(env,group,d,t);await drain(env,t);
 }
 d.entries[0].room='102';d.entries[1].room='202';
 await publish(now);
 const sent=[];
 const send=(job,t,status=201)=>deliver(env,job,(_env,_sub,p,ttl)=>{
  sent.push({...p,ttl});return {status};
 },t);
 return {d,queue,publish,send,sent};
}
for(const index of [0,1])test('pending batch keeps the other change after correction '+index,async()=>{
 const {d,queue,publish,send,sent}=await pendingPair();
 d.entries[index].room='303';
 await publish(now+1000);
 for(const job of queue.reverse())await send(job,now+1000);
 assert.equal(sent.length,2);
 assert.equal(sent[0].title,group);assert.match(sent[0].body,/^⚠️ Повторная смена аудитории/);
 assert.match(sent[0].body,/→ 303/);
 assert.match(sent[1].body,index===0?/201 → 202/:/101 → 102/);
 assert.notEqual(sent[0].tag,sent[1].tag);
 assert.equal(sent[1].ttl,index===0?16199:1799);
});
test('retry at the first deadline keeps only the afternoon lesson',async()=>{
 const {queue,send,sent,publish}=await pendingPair();
 await send(queue[0],now,503);
 assert.equal(sent[0].ttl,16200);
 assert.equal(sent[0].parts.length,2);
 await publish(now+1800000);
 await send(queue[1],now+1800000);
 assert.equal(sent[1].ttl,14400);
 assert.match(sent[1].body,/201 → 202/);
 assert.doesNotMatch(sent[1].body,/102/);
 assert.equal(sent[1].parts,undefined);
});
test('no delivery after last deadline or full replacement',async()=>{
 for(const expired of [true,false]){
  const {queue,send,sent,publish,d}=await pendingPair();
  const t=now+(expired?16200000:1000);
  if(!expired)for(const r of d.entries)r.room='404';
  await publish(t);await send(queue[0],t);
  assert.equal(sent.length,0);
 }
});
test('offline SW displays only the surviving lesson from a provider-held packet',async()=>{
 const {queue,send,sent}=await pendingPair();
 await send(queue[0],now);
 const {runInNewContext}=await import('node:vm');
 const listeners={},shown=[];
 const self={registration:{scope:'https://dmikir999.github.io/ioz231/',showNotification:(title,args)=>shown.push([title,args.body])},
  clients:{matchAll:()=>[]},addEventListener:(type,fn)=>listeners[type]=fn};
 const caches={open:()=>({match:()=>new Response(group)})};
 let clock=now;
 runInNewContext(readFileSync('docs/sw.js','utf8'),{self,caches,URL,__SHELL__:[],Date:class extends Date{static now(){return clock}}});
 const push=()=>listeners.push({data:{json:()=>({...sent[0],event:null})},waitUntil:x=>x});
 await push();clock+=1800000;await push();clock=sent[0].expiry;await push();
 assert.equal(shown.length,2);
 assert.deepEqual(shown.map(x=>x[0]),[group,group]);
 assert.match(shown[0][1],/^📋 1 января.*: 2/);assert.match(shown[1][1],/^📍 Смена аудитории\n1 января/);
 assert.match(shown[1][1],/201 → 202/);
});

function lessons(count=3){
 const r=snapshot(doc(),group,now).rows[0];
 return Array.from({length:count},(_,i)=>({...r,id:'lesson'+i,subject:'Предмет '+(i+1),
  time:String(i+9).padStart(2,'0')+':00',end:String(i+9).padStart(2,'0')+':50'}));
}
function edits(rows,updated){
 const a={group,semester:'s',stamp:now-1,rows};
 return changes(a,{...a,stamp:now,rows:updated},now);
}
for(const [field,value,emoji] of [
 ['cancelled',true,'❌'],['time','14:20','⏰'],['date','2026-01-03','📅'],
 ['room','412','📍'],['subject','Психология','🔄'],['teacher','Иванова А. В.','👤'],
 ['format','онлайн','💻'],['kind','Экзамен','📝']
])test('group only in title and leading emoji in body: '+field,async()=>{
 const [item]=delta({[field]:value});
 const {packet}=await pack(item,{group,stamp:now},'rev');
 assert.ok(packet.body.startsWith(emoji+' '));
 assert.equal((packet.title+packet.body).match(/\p{Extended_Pictographic}/gu).length,1);
 assert.equal(packet.title,group);
 assert.ok(!packet.body.includes(group));
 assert.ok(packet.body.length<=120);
});
test('explicit campus only, unknown location and repeat labels',()=>{
 const [r]=lessons();
 assert.equal(edits([{...r,building:'1'}],[{...r,building:'2'}])[0].title,'🏫 Смена корпуса');
 assert.equal(delta({room:'3410'})[0].title,'📍 Смена аудитории');
 assert.match(delta({room:''})[0].title,/аудитория уточняется/i);
 assert.match(edits([{...r,previous_room:'001'}],[{...r,room:'202'}])[0].title,/^⚠️/);
});
test('exam, restoration, new first lesson and cancellation take priority',()=>{
 const [a,b,c]=lessons(),e={...a,kind:'Экзамен'};
 assert.equal(edits([e],[{...e,room:'405',cancelled:true}])[0].title,'❌ Экзамен отменён');
 assert.equal(edits([e],[{...e,date:'2026-01-05'}])[0].title,'📅 Экзамен перенесён');
 assert.match(edits([{...a,cancelled:true}],[a])[0].title,/^✅/);
 assert.equal(edits([b,c],[a,b,c])[0].title,'➕ Занятия начнутся раньше');
 assert.equal(edits([a],[a,b])[0].title,'➕ Дополнительное занятие');
});
test('first, last, window, whole day and remote transitions use verified rows',()=>{
 const rows=lessons();
 for(const [index,text] of [[0,'Начало занятий в 10:00'],[1,'Окно с 09:50 до 11:00'],[2,'Занятия до 10:50']]){
  const [item]=edits(rows,rows.map((r,i)=>i===index?{...r,cancelled:true}:r));
  assert.ok(item.body.includes(text));
 }
 assert.equal(edits(rows,rows.map(r=>({...r,cancelled:true})))[0].title,'❌ Все занятия отменены');
 assert.equal(edits(rows,rows.map(r=>({...r,format:'онлайн'})))[0].title,'💻 Все занятия онлайн');
 for(const patch of [{parallel:true},{subgroup:'2'},{uncertain:true}]){
  const before=rows.map(r=>({...r,...patch}));
  const [item]=edits(before,before.map((r,i)=>i?r:{...r,cancelled:true}));
  assert.doesNotMatch(item.body,/Начало занятий/);
  if(patch.subgroup)assert.match(item.body.split('\n')[0],/Подгруппа 2/);
 }
});
test('summary prioritizes cancellation, limits lines and retains group and dates',()=>{
 const rows=lessons(5);
 const [item]=edits(rows,rows.map((r,i)=>i===4?{...r,cancelled:true}:{...r,room:'202'}));
 assert.match(item.title,/^📋.*5/);assert.match(item.body,/13:00 — отмена/);
 assert.match(item.body,/Ещё 2/);assert.equal(item.body.split('\n').length,5);
});
test('long words, merged edits and large packets stay readable and fit encrypted limit',async()=>{
 const rows=lessons(5).map(r=>({...r,subject:'Методика преподавания истории и обществознания в средней школе',teacher:'А'.repeat(90)}));
 const [single]=edits(rows,[{...rows[0],room:'305',teacher:'Иванова А. В.'},...rows.slice(1)]);
 assert.match(single.body,/101 → 305/);assert.match(single.body,/Иванова/);
 assert.doesNotMatch(single.body,/средн…|ААА…/);
 const [item]=edits(rows,rows.map(r=>({...r,room:'202',teacher:'Б'.repeat(100),format:'очно',end:r.end.slice(0,3)+'55'})));
 const {packet}=await pack(item,{group,stamp:now},'rev');
 assert.ok(Buffer.byteLength(JSON.stringify({...packet,event:'a'.repeat(43)}))<=3600);
 assert.equal(packet.parts.length,5);
});
test('calendar date and navigation stay fixed across Moscow midnight',async()=>{
 const {runInNewContext}=await import('node:vm');
 const listeners={},shown=[];
 const self={registration:{scope:'https://dmikir999.github.io/ioz231/',showNotification:(title,args)=>shown.push(args)},
  clients:{matchAll:()=>[]},addEventListener:(type,fn)=>listeners[type]=fn};
 const caches={open:()=>({match:()=>new Response(group)})};
 let clock=Date.parse('2026-01-01T20:59:59Z');
 runInNewContext(readFileSync('docs/sw.js','utf8'),{self,caches,URL,__SHELL__:[],Date:class extends Date{static now(){return clock}}});
 const {packet}=await pack(delta({room:'412'})[0],{group,stamp:now},'rev');
 const emit=p=>listeners.push({data:{json:()=>({...p})},waitUntil:x=>x});
 await emit(packet);clock+=1000;await emit(packet);await emit({...packet,dayLabel:'2 января'});
 assert.equal(shown[0].body,'📍 Смена аудитории\n2 января, IV пара, 14:10\nКурс\nАуд. 101 → 412');
 assert.equal(shown[1].body,shown[0].body);
 assert.equal(shown[2].body,packet.body);
 assert.ok(shown.every(x=>x.data.date==='2026-01-02'));
});
test('home screen and tab use the same app name',()=>{
 for(const file of ['manifest.webmanifest','manifest.json']){
  const manifest=JSON.parse(readFileSync('docs/'+file));
  assert.equal(manifest.name,'Расписание МГПУ');
  assert.equal(manifest.short_name,manifest.name);
  assert.equal(manifest.start_url,'./index.html');
 }
 const html=readFileSync('docs/index.html','utf8');
 assert.match(html,/<title>Расписание МГПУ<\/title>/);
 assert.match(html,/apple-mobile-web-app-title" content="Расписание МГПУ"/);
});
test('all groups use the event group as the sole title even in summaries',async()=>{
 for(const grp of paths.keys()){
  const rows=lessons();
  const a={group:grp,semester:'s',stamp:now-1,rows};
  const b={...a,stamp:now,rows:rows.map(r=>({...r,room:'412'}))};
  const {packet}=await pack(changes(a,b,now)[0],b,'rev');
  assert.equal(packet.title,grp);
  assert.ok(packet.parts.every(([,title,body])=>title===grp&&!body.includes(grp)));
  assert.doesNotMatch(packet.body,/ИОЗ-|ИЯЗ-|from /);
 }
});
test('the first line answers what changed even when the subject is long',async()=>{
 const [r]=lessons(),before={...r,subject:'Методика преподавания истории и обществознания в средней школе'};
 for(const [patch,lead] of [[{room:'412'},'📍 Смена аудитории'],[{cancelled:true},'❌ Занятие отменено'],[{format:'онлайн'},'💻 Смена формата'],[{time:'09:10'},'⏰ Изменение времени']]){
  const {packet}=await pack(edits([before],[{...before,...patch}])[0],{group,stamp:now},'rev');
  const [action,context,subject]=packet.body.split('\n');
  assert.equal(action,lead);assert.match(context,/2 января/);assert.match(subject,/Методика/);
 }
});
test('original December room change wording with the group as sole title',async()=>{
 const row={...lessons(1)[0],date:'2026-12-19',time:'14:10',end:'15:30',subject:'Педагогика',room:'305'};
 const {packet}=await pack(edits([row],[{...row,room:'412'}])[0],{group,stamp:now},'rev');
 assert.equal(packet.title,'ИОЗ-231');
 assert.equal(packet.body,'📍 Смена аудитории\n19 декабря, IV пара, 14:10\nПедагогика\nАуд. 305 → 412');
});

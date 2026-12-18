// DevTools injects a synthetic push locally. No provider, keys or subscribers.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {day} from '../push/copy.mjs';
import {changes,pack} from '../push/events.mjs';
if(process.env.BROWSER_ENGINE==='webkit')process.exit(0);
const ctx=await chromium.launchPersistentContext('',{permissions:['notifications']});
const origin='http://127.0.0.1:8000';
try{
 await ctx.grantPermissions(['notifications'],{origin});
 const app=await ctx.newPage(),observer=await ctx.newPage();
 const cdp=await ctx.newCDPSession(observer);
 let registrationId;
 cdp.on('ServiceWorker.workerRegistrationUpdated',({registrations})=>{
  for(const r of registrations)if(r.scopeURL===origin+'/')registrationId=r.registrationId;
 });
 await cdp.send('ServiceWorker.enable');
 await app.goto(origin);
 await app.evaluate(async()=>{
  await navigator.serviceWorker.ready;
  await new Promise(resolve=>{
   const req=indexedDB.open('mgpu-push',1);
   req.onupgradeneeded=()=>req.result.createObjectStore('state');
   req.onsuccess=()=>{
    const db=req.result,tx=db.transaction('state','readwrite');
    tx.objectStore('state').put({'ИОЗ-231':1},'groups');
    tx.oncomplete=()=>resolve();db.close();
   };
  });
 });
 const [sw]=ctx.serviceWorkers();
 await sw.evaluate(()=>{
  self.calls=[];self.received=[];
  self.addEventListener('push',e=>self.received.push(e.data.text()));
  // The headless browser has no OS tray. Capture calls at the notification boundary.
  self.registration.showNotification=async(title,opts)=>{
   if(!title||!opts.body)throw Error('empty notification');
   self.calls.push(opts.data.group);self.last={title,body:opts.body};
  };
 });
 await app.close();
 assert.equal(observer.url(),'about:blank');assert.ok(registrationId);
 const packet={event:'synthetic',group:'ИОЗ-231',tag:'a'.repeat(43),date:'2026-12-15',stamp:Date.now(),expiry:Date.now()+60000,title:'Тест МГПУ',body:'Локальная проверка'};
 const send=p=>cdp.send('ServiceWorker.deliverPushMessage',{origin,registrationId,data:JSON.stringify(p)});
 await send(packet);
 const shown=()=>sw.evaluate(()=>self.calls);
 for(let i=0;i<40&&!(await shown()).length;i++)await observer.waitForTimeout(100);

 assert.deepEqual(await shown(),[packet.group]);

 await send(packet);
 await send({...packet,group:'ИОЗ-232',tag:'b'.repeat(43)});
 await observer.waitForTimeout(600);assert.deepEqual(await shown(),[packet.group]);assert.equal(await sw.evaluate(()=>self.received.length),3);
 const t=Date.now();
 const date=new Date(t+10800000+86400000).toISOString().slice(0,10);
 const row={id:'a',date,time:'14:10',end:'15:30',room:'305',subject:'Педагогика'};
 const prev={group:packet.group,stamp:t-1,rows:[row]},next={...prev,stamp:t,rows:[{...row,room:'412'}]};
 const change=await pack(changes(prev,next,t)[0],next,'v');
 await send({...change.packet,event:change.id});
 for(let i=0;i<40&&(await shown()).length<2;i++)await observer.waitForTimeout(100);
 assert.deepEqual(await sw.evaluate(()=>self.last),{
  title:'ИОЗ-231',body:'📍 Смена аудитории\n'+day(date)+', IV пара, 14:10\nПедагогика\nАуд. 305 → 412'
 });
 console.log('Chromium closed tab: local synthetic push, duplicate and foreign group passed');
}finally{await ctx.close()}

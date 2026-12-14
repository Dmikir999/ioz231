import {chromium,webkit} from 'playwright';
import {createECDH,randomBytes} from 'node:crypto';
import assert from 'node:assert/strict';
import worker from '../push/worker.mjs';
import {database} from './push-db.mjs';
const engine=process.env.BROWSER_ENGINE==='webkit'?webkit:chromium;
const browser=await engine.launch();
const url='http://127.0.0.1:8000/?push-test=1';
const [a,b,c]=['ИОЗ-231','ИОЗ-232','ИЯЗ-231'];
const capture=process.env.BROWSER_SCREENSHOTS;
try{
 const {db,DB}=database();
 const env={DB,MODE:'live',PUBLIC_KEY:createECDH('prime256v1').generateKeys().toString('base64url'),LIMIT:{limit:()=>({success:true})}};
 const groups=()=>db.prepare('SELECT grp FROM memberships ORDER BY grp').all().map(r=>r.grp);
 const context=await browser.newContext({viewport:{width:390,height:844},reducedMotion:'reduce'});
 const page=await context.newPage();
 page.setDefaultTimeout(6000);
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await context.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 await context.exposeFunction('localApi',async(path,body)=>{
  const response=await worker.fetch(new Request('https://test.invalid/'+path,{method:body?'POST':'GET',body,
   headers:{Origin:'https://dmikir999.github.io','Content-Type':'application/json'}}),env);
  return {status:response.status,json:await response.json()};
 });
 await context.addInitScript(sub=>{
  const storage=localStorage;
  if(!storage.getItem('mgpu:selectedGroup:v1'))storage.setItem('mgpu:selectedGroup:v1','ИОЗ-232');
  storage.setItem('mgpu-install-opt-out-v1','1');
  window.prompts=0;
  window.calls={config:0,status:0,sync:0};
  window.rotations=()=>({subscribed:Number(storage.subscribed||0),unsubscribed:Number(storage.unsubscribed||0)});
  const n={permission:storage.permission||'default',requestPermission:async()=>{
   window.prompts++;return storage.permission=n.permission=window.deny?'denied':'granted';
  }};
  Object.defineProperty(window,'Notification',{value:n});
  if(!window.PushManager)window.PushManager=class{};
  const device=()=>{
   const value={...sub,endpoint:sub.endpoint+'-'+(storage.subscribed||'0')};
   return {endpoint:value.endpoint,toJSON:()=>value,options:{applicationServerKey:storage.vapid?Uint8Array.from(atob(storage.vapid),c=>c.charCodeAt(0)).buffer:null},unsubscribe:async()=>{
    storage.unsubscribed=String(Number(storage.unsubscribed||0)+1);storage.removeItem('device');return true;
   }};
  };
  const pushManager={getSubscription:async()=>storage.device?device():null,subscribe:async options=>{
   if(storage.failSubscribe==='yes')throw Error('interrupted provider subscription');
   while(window.holdSubscribe){window.subscribeWaiting=true;await new Promise(r=>setTimeout(r,20))}
   window.subscribeWaiting=false;
   storage.vapid=btoa(String.fromCharCode(...new Uint8Array(options.applicationServerKey)));
   storage.subscribed=String(Number(storage.subscribed||0)+1);storage.device='yes';return device();
  }};
  Object.defineProperty(navigator,'serviceWorker',{value:Object.assign(new EventTarget(),{ready:Promise.resolve({pushManager}),register:async()=>{}})});
  const fetchReal=window.fetch.bind(window);
  window.fetch=async(url,args)=>{
   if(!String(url).startsWith('/__isolated_push/'))return fetchReal(url,args);
   while(window.hold)await new Promise(r=>setTimeout(r,20));
   if(window.fail)throw Error('offline');
   const path=url.split('/').pop();window.calls[path]++;
   const {json,status}=await window.localApi(path,args.body);
   if(path==='status'&&window.badStatus)return new Response(JSON.stringify({...json,renewed:'invalid'}),{status:200,headers:{'Content-Type':'application/json'}});
   if(path==='sync'&&window.holdAck){
    window.ackWaiting=true;
    while(window.holdAck)await new Promise(r=>setTimeout(r,20));
    window.ackWaiting=false;
   }
   if(path==='sync'&&window.loseAck){window.loseAck=false;throw Error('lost acknowledgement')}
   return new Response(JSON.stringify(json),{status,headers:{'Content-Type':'application/json'}});
  };
 },{endpoint:'https://fcm.googleapis.com/fcm/send/isolated-test',keys:{auth:randomBytes(16).toString('base64url'),p256dh:createECDH('prime256v1').generateKeys().toString('base64url')}});
 const bell=g=>page.locator('[data-bell="'+g+'"]');
 const wait=(g,v)=>page.waitForFunction(([g,v])=>document.querySelector('[data-bell="'+g+'"]')?.getAttribute('aria-pressed')===v,[g,String(v)]);
 const open=()=>page.click('#groupToggle');
 const device=()=>page.evaluate(()=>!!localStorage.device);
 await page.goto(url);await open();
 assert.equal(await page.locator('[data-bell]').count(),3);
 assert.equal(await page.evaluate(()=>window.prompts),0);
 await page.evaluate(()=>window.deny=true);await bell(c).click();
 await page.getByText(/Разрешите уведомления/).waitFor();assert.deepEqual(groups(),[]);
 await page.evaluate(()=>{window.deny=false;Notification.permission='default';window.hold=true});
 await bell(a).evaluate(b=>{b.click();b.click()});
 await wait(a,'mixed');assert.deepEqual(groups(),[]);
 const appearance=async g=>bell(g).locator('path').first().evaluate(path=>{
  const style=getComputedStyle(path);
  return [style.fill===style.color,style.strokeDasharray];
 });
 assert.deepEqual(await appearance(a),[true,'none']);
 assert.deepEqual(await appearance(b),[false,'none']);
 await page.evaluate(()=>window.hold=false);await wait(a,true);
 assert.equal(await page.evaluate(()=>window.prompts),2);
 assert.equal(await page.locator('#activeGroup').textContent(),b);
 assert.deepEqual(groups(),[a]);
 await bell(c).click();await wait(c,true);assert.deepEqual(groups(),[a,c]);
 for(const [width,height,colorScheme] of [[320,680,'light'],[390,844,'light'],[412,915,'dark'],[1280,860,'light']]){
  await page.setViewportSize({width,height});await page.emulateMedia({colorScheme});
  for(const selector of ['#groupPicker','.group-row','.group-search']){
   assert.equal(await page.locator(selector).first().evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(255, 255, 255)');
  }
  assert.ok(await page.locator('.group-row').evaluateAll(rows=>rows.every(r=>r.scrollWidth<=r.clientWidth+1&&r.lastChild.offsetWidth>=44)));
  if(capture)await page.screenshot({path:capture+'/'+engine.name()+'-bells-'+width+'.png'});
 }
 await page.click('[data-group="'+c+'"]');await page.waitForSelector('#groupPicker',{state:'hidden'});
 assert.deepEqual(groups(),[a,c]);
 await page.reload();await open();await wait(a,true);await wait(c,true);
 await page.evaluate(()=>window.fail=true);await bell(a).click();await wait(a,false);
 await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
 assert.deepEqual(groups(),[a,c]);assert.ok(await device());
 const state=await page.evaluate(()=>new Promise((resolve,reject)=>{
  const req=indexedDB.open('mgpu-push',1);
  req.onerror=()=>reject(req.error);
  req.onsuccess=()=>{
   const db=req.result,op=db.transaction('state').objectStore('state').get('groups');
   op.onsuccess=()=>resolve(Object.keys(op.result));
   db.close();
  };
 }));
 assert.deepEqual(state,[c]);
 await page.evaluate(()=>{window.fail=false;dispatchEvent(new Event('online'))});
 await page.waitForFunction(()=>!JSON.parse(localStorage['mgpu:push:v2']).dirty);
 assert.deepEqual(groups(),[c]);
 await page.evaluate(()=>window.fail=true);await bell(c).click();
 await page.waitForFunction(()=>!localStorage.device);
 assert.equal(await page.locator('[data-bell]').count(),3);
 await page.reload();await open();await page.waitForFunction(()=>!localStorage['mgpu:push:v2']);assert.deepEqual(groups(),[]);
 await bell(a).click();await wait(a,true);assert.deepEqual(groups(),[a]);
 await page.evaluate(g=>navigator.serviceWorker.dispatchEvent(new MessageEvent('message',{data:{type:'open',group:g,date:'2026-12-15',stamp:Date.now()}})),a);
 await page.waitForFunction(()=>document.querySelector('#activeGroup')?.textContent==='ИОЗ-231'&&sessionStorage['ioz231:selectedDate']==='2026-12-15');
 assert.deepEqual(groups(),[a]);
 // Missing D1 row is not a provider rejection: keep the original device.
 const counts=()=>page.evaluate(()=>window.rotations());
 const beforeMissing=await counts();
 const original=db.prepare('SELECT id FROM subs').get().id;
 db.exec('DELETE FROM subs');
 await page.goto(url);await open();await wait(a,true);
 assert.deepEqual(groups(),[a]);assert.deepEqual(await counts(),beforeMissing);
 assert.equal(db.prepare('SELECT id FROM subs').get().id,original);
 console.log('missing D1 row:',await page.evaluate(()=>window.calls),'rotations: 0');
 // An explicit rejection of this exact endpoint requires one rotation.
 db.prepare("INSERT INTO monitor SELECT 'gone:'||owner,id||':'||? FROM subs").run(Date.now()+86400000);
 db.exec('DELETE FROM subs');
 await page.reload();await open();await wait(a,true);
 assert.deepEqual(groups(),[a]);
 assert.deepEqual(await counts(),{subscribed:beforeMissing.subscribed+1,unsubscribed:beforeMissing.unsubscribed+1});
 assert.notEqual(db.prepare('SELECT id FROM subs').get().id,original);
 console.log('confirmed provider rejection:',await page.evaluate(()=>window.calls),'rotations: 1');
 // Changing the actual application-server key must rotate once, not every launch.
 const beforeKey=await counts();
 env.PUBLIC_KEY=createECDH('prime256v1').generateKeys().toString('base64url');
 // A malformed status must not authorize rotation even with a changed VAPID key.
 await page.addInitScript(()=>{window.badStatus=true});
 await page.reload();await open();
 await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
 assert.deepEqual(await counts(),beforeKey);assert.deepEqual(groups(),[a]);
 await page.evaluate(()=>{window.badStatus=false;dispatchEvent(new Event('online'))});
 await wait(a,true);
 assert.deepEqual(await counts(),{subscribed:beforeKey.subscribed+1,unsubscribed:beforeKey.unsubscribed+1});
 let afterKey=await counts();
 await page.addInitScript(()=>{window.badStatus=false});
 await page.reload();await open();await wait(a,true);
 assert.deepEqual(await counts(),afterKey);assert.deepEqual(groups(),[a]);
 console.log('VAPID key change: one rotation; next launch: zero');
 // Rotation can be interrupted after removing the obsolete endpoint. A cold restart
 // must retain the user's intent, create exactly one new endpoint and not prompt again.
 env.PUBLIC_KEY=createECDH('prime256v1').generateKeys().toString('base64url');
 const beforeInterrupted=await counts();
 await page.evaluate(()=>localStorage.failSubscribe='yes');
 await page.reload();await open();
 await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
 assert.equal(await device(),false);
 assert.deepEqual(await counts(),{subscribed:beforeInterrupted.subscribed,unsubscribed:beforeInterrupted.unsubscribed+1});
 assert.deepEqual(await page.evaluate(()=>JSON.parse(localStorage['mgpu:push:v2']).groups),[a]);
 await page.evaluate(()=>delete localStorage.failSubscribe);
 await page.reload();await open();await wait(a,true);
 assert.deepEqual(await counts(),{subscribed:beforeInterrupted.subscribed+1,unsubscribed:beforeInterrupted.unsubscribed+1});
 assert.equal(await page.evaluate(()=>window.prompts),0);
 assert.deepEqual(groups(),[a]);
 console.log('interrupted VAPID rotation: intent preserved across reload; one new endpoint');

 afterKey=await counts();
 // Restore a stale filter and damaged but recoverable local state; retain the device.
 await page.evaluate(async()=>{
  const state=JSON.parse(localStorage['mgpu:push:v2']);
  state.seq='old';state.confirmed=null;
  localStorage['mgpu:push:v2']=JSON.stringify(state);
  await new Promise((resolve,reject)=>{
   const req=indexedDB.open('mgpu-push',2);
   req.onerror=()=>reject(req.error);req.onsuccess=()=>{
    const db=req.result,tx=db.transaction('state','readwrite');
    tx.objectStore('state').put({'ИЯЗ-231':0},'groups');
    tx.oncomplete=resolve;tx.onabort=reject;db.close();
   };
  });
 });
 await page.reload();await open();await wait(a,true);
 assert.deepEqual(await counts(),afterKey);assert.deepEqual(groups(),[a]);
 assert.deepEqual(await page.evaluate(()=>new Promise((resolve,reject)=>{
  const req=indexedDB.open('mgpu-push');req.onerror=()=>reject(req.error);req.onsuccess=()=>{
   const db=req.result,op=db.transaction('state').objectStore('state').get('groups');
   op.onsuccess=()=>resolve(Object.keys(op.result));db.close();
  };
 })),[a]);
 console.log('damaged v2 and upgraded IndexedDB:',await page.evaluate(()=>window.calls),'rotations: 0');
 await page.evaluate(()=>{localStorage.permission='denied'});
 await page.reload();await open();
 await page.waitForFunction(()=>!localStorage['mgpu:push:v2']);
 assert.deepEqual(groups(),[]);
 assert.equal(await device(),false);
 // Stop the revoked v2 document before provisioning a different, legacy installation.
 // Its pending visibility/sync callbacks must not observe another profile's fixture.
 await page.goto(new URL('/schedule.json',url).href);
 // A v1 installation has a single subscription different from its visible calendar.
 await page.evaluate(g=>{
  localStorage.permission='granted';localStorage.device='yes';
  localStorage['mgpu:push:v1']=JSON.stringify({owner:'a'.repeat(43),enabled:true,group:g});
  localStorage['mgpu:push:v2']='{interrupted';
 },c);
 await page.goto(url);await open();await wait(c,true);
 assert.deepEqual(groups(),[c]);
 assert.equal(await page.evaluate(()=>localStorage.getItem('mgpu:push:v1')),null);
 await page.evaluate(()=>window.hold=true);await bell(b).click();await wait(b,'mixed');
 assert.deepEqual(await appearance(b),[true,'none']);
 await page.waitForTimeout(330);await bell(b).click();await wait(b,false);
 await page.evaluate(()=>window.hold=false);
 await page.waitForFunction(()=>!JSON.parse(localStorage['mgpu:push:v2']).dirty);
 assert.deepEqual(groups(),[c]);
 await page.evaluate(()=>window.fail=true);await bell(a).click();
 await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
 assert.deepEqual(await appearance(a),[false,'none']);
 assert.deepEqual(await appearance(c),[false,'none']);
 await page.evaluate(()=>{window.fail=false;dispatchEvent(new Event('online'))});
 await wait(a,true);await wait(c,true);assert.deepEqual(groups(),[a,c]);
 assert.equal(await page.locator('#groupStatus').textContent(),'');
 const saved=await page.evaluate(()=>JSON.parse(localStorage['mgpu:push:v2']));
 db.prepare('UPDATE push_versions SET seq=?').run(saved.seq+500);
 // The product deliberately ignores repeat taps on the same bell within 300 ms.
 await page.waitForTimeout(330);
 await bell(a).click();await wait(a,false);
 await page.waitForFunction(()=>!JSON.parse(localStorage['mgpu:push:v2']).dirty);
 assert.deepEqual(groups(),[c]);
 // Server commits but the response is lost: recover without a new permission prompt.
 await page.evaluate(()=>window.loseAck=true);
 await bell(b).click();
 await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
 assert.deepEqual(groups(),[b,c]);
 await page.reload();await open();
 await wait(b,true);await wait(c,true);
 assert.deepEqual(groups(),[b,c]);
 await page.waitForTimeout(330);await bell(b).click();await wait(b,false);
 await page.waitForFunction(()=>!JSON.parse(localStorage['mgpu:push:v2']).dirty);
 assert.deepEqual(groups(),[c]);
 // Rejoin a group offline, then lose the acknowledgement of its membership reset.
 await page.evaluate(()=>window.fail=true);await bell(c).click();await wait(c,false);
 await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
 await page.waitForTimeout(330);await bell(c).click();
 await page.waitForFunction(()=>JSON.parse(localStorage['mgpu:push:v2']).groups.includes('ИЯЗ-231'));
 await page.evaluate(()=>{window.fail=false;window.loseAck=true;dispatchEvent(new Event('online'))});
 // The first successful reset was committed even though the response was lost.
 await page.waitForFunction(()=>!window.loseAck);
 const since=db.prepare('SELECT since FROM memberships WHERE grp=?').get(c);
 await page.evaluate(()=>dispatchEvent(new Event('online')));
 await wait(c,true);
 assert.equal(db.prepare('SELECT since FROM memberships WHERE grp=?').get(c).since,since.since);
 // Multiple interrupted checks must preserve the subscription intent and recover.
 for(let cycle=0;cycle<3;cycle++){
  await page.evaluate(()=>{window.fail=true;dispatchEvent(new Event('online'))});
  await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
  assert.deepEqual(groups(),[c]);
  await page.evaluate(()=>{window.fail=false;dispatchEvent(new Event('online'))});
  await wait(c,true);
  assert.equal(await page.locator('#groupStatus').textContent(),'');
 }
 // Disable while a replacement endpoint is being created. The last user intent wins.
 await page.evaluate(()=>window.holdSubscribe=true);
 // Use a provider rejection of the current endpoint to force recovery.
 db.prepare("INSERT OR REPLACE INTO monitor SELECT 'gone:'||owner,id||':'||? FROM subs").run(Date.now()+86400000);
 db.exec('DELETE FROM subs');
 await page.evaluate(()=>dispatchEvent(new Event('online')));
 await page.waitForFunction(()=>window.subscribeWaiting===true);
 // Respect the product's deliberate 300 ms duplicate-tap guard. The preceding
 // rejoin/recovery checks can complete within this interval on a fast runner.
 await page.waitForTimeout(330);
 assert.equal(await bell(c).getAttribute('aria-pressed'),'mixed');
 await bell(c).click();
 await page.evaluate(()=>window.holdSubscribe=false);
 try{
  await page.waitForFunction(()=>!localStorage['mgpu:push:v2']);
 }catch(error){
  console.log('opt-out recovery diagnostics',await page.evaluate(()=>{
   const s=JSON.parse(localStorage['mgpu:push:v2']||'null');
   return {groups:s?.groups,seq:s?.seq,dirty:s?.dirty,device:!!localStorage.device,
    status:document.getElementById('groupStatus').textContent,calls:window.calls,rotations:window.rotations()};
  }));
  throw error;
 }
 assert.deepEqual(groups(),[]);assert.equal(await device(),false);
 console.log('disable during rotation: no residual membership or endpoint');
 await page.waitForTimeout(330);await bell(c).click();await wait(c,true);
 const latest=await page.evaluate(()=>JSON.parse(localStorage['mgpu:push:v2']));
 db.prepare('UPDATE push_versions SET seq=?').run(latest.seq+500);
 await page.waitForTimeout(330);await bell(c).click();await wait(c,false);
 await page.waitForFunction(()=>!localStorage['mgpu:push:v2']);
 assert.deepEqual(groups(),[]);
 // Two real browsing contexts (tabs on the same origin) share intent and device.
 await page.waitForTimeout(330);await bell(c).click();await wait(c,true);
 const initialDevice=await counts();
 const initialOwner=db.prepare('SELECT owner,id FROM subs').get();
 const other=await context.newPage();
 other.setDefaultTimeout(10000);
 other.on('pageerror',e=>errors.push(e.message));
 try{
  await other.goto(url);await other.click('#groupToggle');
  await other.waitForFunction(g=>document.querySelector('[data-bell="'+g+'"]')?.getAttribute('aria-pressed')==='true',c);
  await page.evaluate(()=>window.holdAck=true);
  await bell(a).click();
  await page.waitForFunction(()=>window.ackWaiting===true);
  // First request has reached D1, but its acknowledgement is delayed.
  assert.deepEqual(groups(),[a,c]);
  await other.locator('[data-bell="'+b+'"]').click();
  await other.waitForFunction(g=>JSON.parse(localStorage['mgpu:push:v2']).groups.includes(g),b);
  await page.evaluate(()=>window.holdAck=false);
  for(const g of [a,b,c])await other.waitForFunction(g=>document.querySelector('[data-bell="'+g+'"]')?.getAttribute('aria-pressed')==='true',g);
  assert.deepEqual(groups(),[a,b,c].sort());
  assert.deepEqual(db.prepare('SELECT owner,id FROM subs').get(),initialOwner);
  assert.deepEqual(await counts(),initialDevice);
  assert.equal(db.prepare('SELECT count(*) n FROM subs').get().n,1);
  console.log('two tabs: delayed acknowledgement, concurrent groups, one owner and endpoint');
 }finally{await page.evaluate(()=>window.holdAck=false);await other.close()}
 assert.deepEqual(errors,[]);
 console.log(engine.name(),'isolated UI → Worker → SQLite passed');
}finally{await browser.close()}

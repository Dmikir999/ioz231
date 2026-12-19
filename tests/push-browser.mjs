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
 const env={DB,MODE:'live',PUBLIC_KEY:'AAAA',LIMIT:{limit:()=>({success:true})}};
 const groups=()=>db.prepare('SELECT grp FROM memberships ORDER BY grp').all().map(r=>r.grp);
 const page=await browser.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'});
 page.setDefaultTimeout(6000);
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 await page.exposeFunction('localApi',async(path,body)=>{
  const response=await worker.fetch(new Request('https://test.invalid/'+path,{method:body?'POST':'GET',body,
   headers:{Origin:'https://dmikir999.github.io','Content-Type':'application/json'}}),env);
  return {status:response.status,json:await response.json()};
 });
 await page.addInitScript(sub=>{
  const storage=localStorage;
  if(!storage.getItem('mgpu:selectedGroup:v1'))storage.setItem('mgpu:selectedGroup:v1','ИОЗ-232');
  storage.setItem('mgpu-install-opt-out-v1','1');
  window.prompts=0;
  const n={permission:storage.permission||'default',requestPermission:async()=>{
   window.prompts++;return storage.permission=n.permission=window.deny?'denied':'granted';
  }};
  Object.defineProperty(window,'Notification',{value:n});
  if(!window.PushManager)window.PushManager=class{};
  window.sub=sub;
  window.requests=[];
  window.subscribeCalls=0;window.lookups=0;window.permissionChecks=0;
  const device={get expirationTime(){return window.expiry},endpoint:sub.endpoint,toJSON:()=>sub,unsubscribe:async()=>{storage.removeItem('device');return true}};
  const pushManager={permissionState:async()=>{window.permissionChecks++;return window.pushPermission||n.permission},
   getSubscription:async()=>{window.lookups++;return storage.device?device:null},
   subscribe:async()=>{window.subscribeCalls++;
    while(window.slowProvider)await new Promise(r=>setTimeout(r,20));
    window.expiry=null;storage.device='yes';return device}};
  Object.defineProperty(navigator,'serviceWorker',{value:Object.assign(new EventTarget(),{ready:Promise.resolve({pushManager}),register:async()=>{}})});
  const fetchReal=window.fetch.bind(window);
  window.fetch=async(url,args)=>{
   if(!String(url).startsWith('/__isolated_push/'))return fetchReal(url,args);
   const path=url.split('/').pop();
   window.requests.push(path);
   if(path==='status'&&window.holdStatus){
    await new Promise((_,reject)=>args.signal.addEventListener('abort',()=>reject(args.signal.reason),{once:true}));
   }
   if(path==='sync'&&window.failOnce){
    window.failOnce=false;
    throw new TypeError('connection reset');
   }
   if(path==='status'&&window.failStatus)throw Error('status unavailable');
   while(window.hold)await new Promise(r=>setTimeout(r,20));
   if(window.fail)throw Error('offline');
   const {json,status}=await window.localApi(path,args.body);
   return new Response(JSON.stringify(json),{status,headers:{'Content-Type':'application/json'}});
  };
 },{endpoint:'https://fcm.googleapis.com/fcm/send/isolated-test',keys:{auth:randomBytes(16).toString('base64url'),p256dh:createECDH('prime256v1').generateKeys().toString('base64url')}});
 const bell=g=>page.locator('[data-bell="'+g+'"]');
 const wait=(g,v)=>page.waitForFunction(([g,v])=>document.querySelector('[data-bell="'+g+'"]')?.getAttribute('aria-pressed')===v,[g,String(v)]);
 const open=async()=>{await page.waitForFunction(()=>document.querySelector('#activeGroup')?.textContent.trim().length>0);await page.click('#groupToggle')};
 const device=()=>page.evaluate(()=>!!localStorage.device);
 await page.goto(url);await open();
 assert.equal(await page.locator('[data-bell]').count(),3);
 assert.equal(await page.evaluate(()=>window.prompts),0);
 await page.waitForFunction(()=>window.lookups===1);
 assert.equal(await page.evaluate(()=>window.subscribeCalls),0);
 assert.deepEqual(groups(),[]);
 await page.evaluate(()=>window.deny=true);await bell(c).click();
 await page.getByText(/Разрешите уведомления/).waitFor();assert.deepEqual(groups(),[]);
 await page.evaluate(()=>{window.deny=false;Notification.permission='default';window.slowProvider=true;window.hold=true});
 await bell(a).evaluate(b=>{b.click();b.click()});
 await wait(a,'mixed');assert.deepEqual(groups(),[]);
 const appearance=async g=>bell(g).locator('path').first().evaluate(path=>{
  const style=getComputedStyle(path);
  return [style.fill===style.color,style.strokeDasharray];
 });
 assert.deepEqual(await appearance(a),[true,'none']);
 assert.deepEqual(await appearance(b),[false,'none']);
 await page.getByText('Подключаем уведомления на устройстве…').waitFor();
 assert.deepEqual(await page.evaluate(()=>[window.lookups,window.permissionChecks,window.subscribeCalls]),[1,0,1]);
 assert.deepEqual(groups(),[]);
 await page.evaluate(()=>{window.slowProvider=false;window.hold=false});await wait(a,true);
 assert.equal(await page.locator('#groupStatus').textContent(),'');
 assert.equal(await page.evaluate(()=>window.prompts),2);
 assert.equal(await page.locator('#activeGroup').textContent(),b);
 assert.deepEqual(groups(),[a]);
 await bell(b).click();await wait(b,true);assert.deepEqual(groups(),[a,b]);
 // Adding ИЯЗ-231 must write even if the status service is unavailable.
 await page.evaluate(()=>{window.requests=[];window.failStatus=true});
 await bell(c).click();await wait(c,true);
 assert.deepEqual(await page.evaluate(()=>window.requests),['sync']);
 assert.deepEqual(groups(),[a,b,c]);
 assert.equal(await page.evaluate(()=>window.subscribeCalls),1);
 // A stalled background read must yield to the next change.
 await page.evaluate(()=>{window.failStatus=false;window.holdStatus=true;dispatchEvent(new Event('online'))});
 await page.waitForFunction(()=>window.requests.includes('status'));
 await bell(b).click();await wait(b,false);
 await page.waitForFunction(()=>!JSON.parse(localStorage['mgpu:push:v2']).dirty);
 assert.deepEqual(groups(),[a,c]);
 assert.equal(await page.locator('#groupStatus').textContent(),'');
 await page.evaluate(()=>{window.holdStatus=false;window.requests=[]});
 // A newer server revision requires reconciliation, without a retry timer.
 db.exec('UPDATE push_versions SET seq=seq+100');
 await bell(a).click();await wait(a,false);
 await page.waitForFunction(()=>!JSON.parse(localStorage['mgpu:push:v2']).dirty);
 assert.deepEqual(await page.evaluate(()=>window.requests),['sync','status','sync']);
 assert.deepEqual(groups(),[c]);
 // A single transport failure recovers before the normal 5-second backoff.
 await page.waitForTimeout(330);
 await page.evaluate(()=>{window.requests=[];window.failOnce=true});
 await bell(a).click();await wait(a,'mixed');
 assert.deepEqual(groups(),[c]);
 await page.waitForFunction(()=>!JSON.parse(localStorage['mgpu:push:v2']).dirty,null,{timeout:2500});
 await wait(a,true);
 assert.deepEqual(await page.evaluate(()=>window.requests),['sync','sync']);
 assert.equal(await page.locator('#groupStatus').textContent(),'');
 assert.deepEqual(groups(),[a,c]);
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
 await page.getByText(/Повторим автоматически/).waitFor();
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
 // Recover a lost local subscription even if the server still knows its URL.
 await page.goto(url);await open();await wait(a,true);
 const saved=()=>JSON.parse(db.prepare('SELECT subscription FROM subs').get().subscription);
 const auth=randomBytes(16).toString('base64url');
 await page.evaluate(value=>{
  localStorage.removeItem('device');window.sub.keys.auth=value;
  window.pushPermission='prompt';
  dispatchEvent(new Event('online'));
 },auth);
 await page.waitForFunction(()=>document.querySelector('#groupStatus').textContent.includes('Повторим'));
 assert.equal(await page.evaluate(()=>window.subscribeCalls),0);
 await page.evaluate(()=>{window.pushPermission='granted';dispatchEvent(new Event('online'))});
 await wait(a,true);
 assert.equal(saved().keys.auth,auth);
 assert.equal(await page.evaluate(()=>window.subscribeCalls),1);
 // Rotation without changing endpoint, followed by expiration on a cached page.
 const version=()=>page.evaluate(()=>JSON.parse(localStorage['mgpu:push:v2']).seq);
 const synced=seq=>page.waitForFunction(previous=>{
  const state=JSON.parse(localStorage['mgpu:push:v2']);
  return state.seq>previous&&!state.dirty;
 },seq);
 const beforeRotation=await version();
 const rotated=randomBytes(16).toString('base64url');
 await page.evaluate(value=>{
  window.sub.keys.auth=value;
  navigator.serviceWorker.dispatchEvent(new MessageEvent('message',{data:{type:'renew'}}));
 },rotated);
 await synced(beforeRotation);
 assert.equal(saved().keys.auth,rotated);
 await page.evaluate(()=>{window.expiry=Date.now()-1;dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))});
 await page.waitForFunction(()=>window.subscribeCalls===2);
 await wait(a,true);
 assert.equal(await page.evaluate(()=>window.prompts),0);
 // A rotated subscription must survive loss of the server record.
 const beforeLoss=await version();
 db.exec('DELETE FROM subs');
 await page.evaluate(()=>{window.sub.keys.auth='A'.repeat(22);dispatchEvent(new Event('online'))});
 await synced(beforeLoss);
 assert.deepEqual(groups(),[a]);
 assert.equal(saved().keys.auth,'A'.repeat(22));
 assert.equal(await page.evaluate(()=>window.subscribeCalls),2);
 // A missing endpoint (provider 410) must be registered again without changing groups.
 db.exec('DELETE FROM subs');
 await page.goto(url);await open();await wait(a,true);
 assert.deepEqual(groups(),[a]);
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
 await page.getByText(/Подключение ИОЗ-231 задерживается/).waitFor();
 assert.deepEqual(await appearance(a),[false,'none']);
 assert.deepEqual(await appearance(c),[true,'none']);
 await page.evaluate(()=>{window.fail=false;dispatchEvent(new Event('online'))});
 await wait(a,true);assert.deepEqual(groups(),[a,c]);
 assert.deepEqual(errors,[]);
 console.log(engine.name(),'isolated UI → Worker → SQLite passed');
}finally{await browser.close()}

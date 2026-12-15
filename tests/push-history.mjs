// Real historical frontend builds; isolated Worker/SQLite and simulated push provider.
import {chromium,webkit} from 'playwright';
import {createECDH,randomBytes} from 'node:crypto';
import {createServer} from 'node:http';
import {execFileSync} from 'node:child_process';
import {mkdtemp,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,extname,sep} from 'node:path';
import assert from 'node:assert/strict';
import worker from '../push/worker.mjs';
import {database} from './push-db.mjs';

const versions=[
 ['8b658cff73eb3c23c1f77ac0edcc2e3a40dc0625','v1'],
 ['5ae03838aa98dfb04f2f0e6f95dc2b8a8b6c84e9','v2'],
 ['0f83abfa646cd1a94028e2b70d3c907c69979f9d','v2']
];
const engine=process.env.BROWSER_ENGINE==='webkit'?webkit:chromium;
const [a,b]=['ИОЗ-231','ИОЗ-232'];
const stateKey='mgpu:push:v2';
const types={'.html':'text/html','.mjs':'text/javascript','.js':'text/javascript','.css':'text/css','.json':'application/json','.webmanifest':'application/manifest+json','.svg':'image/svg+xml','.png':'image/png'};
const buildId=async root=>(await readFile(root+'/index.html','utf8')).match(/name="app-build" content="([a-f0-9]+)"/)[1];
const current=resolve('_site');
const currentId=await buildId(current);
const temp=await mkdtemp(resolve(tmpdir(),'mgpu-history-'));
let root=current;
const server=createServer(async(req,res)=>{
 try{
  const path=decodeURIComponent(new URL(req.url,'http://localhost').pathname);
  const file=resolve(root,'.'+(path==='/'?'/index.html':path));
  if(!file.startsWith(root+sep))throw Error('path');
  const data=await readFile(file);
  res.writeHead(200,{'Content-Type':types[extname(file)]||'application/octet-stream','Cache-Control':'no-store'});
  res.end(data);
 }catch{res.writeHead(404);res.end()}
});
const browser=await engine.launch();
try{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const origin='http://127.0.0.1:'+server.address().port;
 const url=origin+'/?push-test=1';
 for(const [sha,format] of versions){
  const dir=await mkdtemp(resolve(temp,'release-'));
  const archive=execFileSync('git',['archive',sha,'docs','scripts/build_site.py'],{maxBuffer:100*1024*1024});
  execFileSync('tar',['-x','-C',dir],{input:archive});
  execFileSync('python',['-m','scripts.build_site'],{cwd:dir,stdio:'inherit'});
  root=resolve(dir,'_site');
  const historicalId=await buildId(root);
  assert.notEqual(historicalId,currentId);
  const ctx=await browser.newContext({viewport:{width:390,height:844},reducedMotion:'reduce'});
  const {db,DB}=database();
  const env={DB,MODE:'live',PUBLIC_KEY:createECDH('prime256v1').generateKeys().toString('base64url'),LIMIT:{limit:()=>({success:true})}};
  const groups=()=>db.prepare('SELECT grp FROM memberships ORDER BY grp').all().map(r=>r.grp);
  const page=await ctx.newPage();
  page.setDefaultTimeout(15000);
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  await page.exposeFunction('isolatedHistoricalApi',async(path,body)=>{
   assert.ok(['config','status','sync','subscribe','remove'].includes(path),'No test delivery or external API');
   const response=await worker.fetch(new Request('https://test.invalid/'+path,{method:body?'POST':'GET',body,
    headers:{Origin:'https://dmikir999.github.io','Content-Type':'application/json'}}),env);
   return {status:response.status,json:await response.json()};
  });
  await page.addInitScript(sub=>{
   const storage=localStorage;
   if(!storage.getItem('mgpu:selectedGroup:v1'))storage.setItem('mgpu:selectedGroup:v1','ИОЗ-231');
   storage.setItem('mgpu-install-opt-out-v1','1');
   const n={permission:storage.permission||'default',requestPermission:async()=>{
    storage.prompts=String(Number(storage.prompts||0)+1);
    return storage.permission=n.permission='granted';
   }};
   Object.defineProperty(window,'Notification',{value:n});
   if(!window.PushManager)window.PushManager=class{};
   const device=()=>{
    const value={...sub,endpoint:sub.endpoint+'-'+storage.subscribed};
    return {endpoint:value.endpoint,toJSON:()=>value,options:{applicationServerKey:storage.vapid?Uint8Array.from(atob(storage.vapid),c=>c.charCodeAt(0)).buffer:null},unsubscribe:async()=>{
     storage.unsubscribed=String(Number(storage.unsubscribed||0)+1);storage.removeItem('device');return true;
    }};
   };
   const pushManager={getSubscription:async()=>storage.device?device():null,subscribe:async options=>{
    if(storage.device)return device();
    storage.vapid=btoa(String.fromCharCode(...new Uint8Array(options.applicationServerKey)));
    storage.subscribed=String(Number(storage.subscribed||0)+1);storage.device='yes';return device();
   }};
   // Keep the actual browser Service Worker and Cache Storage; mock only provider methods.
   Object.defineProperty(ServiceWorkerRegistration.prototype,'pushManager',{configurable:true,get:()=>pushManager});
   const real=window.fetch.bind(window);
   window.fetch=async(url,args)=>{
    const target=new URL(typeof url==='string'?url:url.url,location.href);
    const production=target.hostname==='mgpu-notify.mgpu-ioz231-dmikir999.workers.dev';
    if(!production&&!target.pathname.startsWith('/__isolated_push/'))return real(url,args);
    if(storage.offlinePush==='yes')throw Error('isolated network failure');
    const {json,status}=await window.isolatedHistoricalApi(target.pathname.split('/').pop(),args?.body);
    return new Response(JSON.stringify(json),{status,headers:{'Content-Type':'application/json'}});
   };
  },{endpoint:'https://fcm.googleapis.com/fcm/send/isolated-history-'+sha.slice(0,7),
   keys:{auth:randomBytes(16).toString('base64url'),p256dh:createECDH('prime256v1').generateKeys().toString('base64url')}});
  try{
   await page.goto(url);
   assert.equal(await page.locator('meta[name=app-build]').getAttribute('content'),historicalId);
   await page.waitForFunction(()=>navigator.serviceWorker.controller);
   await page.click('#groupToggle');
   if(format==='v1'){
    await page.getByRole('button',{name:'Включить уведомления о заменах'}).click();
    await page.waitForFunction(()=>{const s=JSON.parse(localStorage['mgpu:push:v1']||'null');return s?.enabled&&!s.dirty});
   }else{
    await page.locator('[data-bell="'+a+'"]').click();
    await page.waitForFunction(g=>document.querySelector('[data-bell="'+g+'"]')?.getAttribute('aria-pressed')==='true',a);
    await page.locator('[data-bell="'+b+'"]').click();
    await page.waitForFunction(g=>document.querySelector('[data-bell="'+g+'"]')?.getAttribute('aria-pressed')==='true',b);
   }
   const expected=format==='v1'?[a]:[a,b];
   assert.deepEqual(groups(),expected);
   const original=db.prepare('SELECT id,owner FROM subs').get();
   const before=await page.evaluate(()=>({subscribed:localStorage.subscribed,unsubscribed:localStorage.unsubscribed||'0',prompts:localStorage.prompts,group:localStorage['mgpu:selectedGroup:v1']}));
   // Reproduce a real historical storage incompatibility; keep the server offline during upgrade.
   if(format==='v2'){
    await page.evaluate(async()=>{
     const req=indexedDB.open('mgpu-push',2);
     await new Promise((resolve,reject)=>{req.onsuccess=()=>{req.result.close();resolve()};req.onerror=()=>reject(req.error)});
    });
    await page.evaluate(()=>{localStorage.offlinePush='yes'});
    await page.reload();
    await page.click('#groupToggle');
    // Old mark() opens explicit version 1 and cannot operate on this database.
    const rejected=await page.evaluate(()=>new Promise(resolve=>{
     const req=indexedDB.open('mgpu-push',1);
     req.onerror=()=>resolve(req.error.name);req.onsuccess=()=>{req.result.close();resolve(null)};
    }));
    assert.equal(rejected,'VersionError');
   }else{
    await page.evaluate(()=>{localStorage.offlinePush='yes'});
   }
   root=current;
   // Cache creation precedes installation/activation; do not reload under the old controller.
   await page.evaluate(async()=>{
    const reg=await navigator.serviceWorker.ready;
    const previous=navigator.serviceWorker.controller;
    const changed=new Promise(resolve=>{
     const check=()=>{
      if(navigator.serviceWorker.controller&&navigator.serviceWorker.controller!==previous){
       navigator.serviceWorker.removeEventListener('controllerchange',check);resolve();
      }
     };
     navigator.serviceWorker.addEventListener('controllerchange',check);
     check();
    });
    await reg.update();
    await changed;
   });
   await page.waitForFunction(id=>caches.has('ioz231-app-'+id),currentId);
   await page.reload();
   const loaded=await page.locator('meta[name=app-build]').getAttribute('content');
   assert.equal(loaded,currentId,'Activated historical upgrade must serve the new shell: '+sha);
   await page.click('#groupToggle');
   await page.getByText('Извините, сейчас уведомления недоступны.').waitFor();
   assert.deepEqual(groups(),expected);
   assert.deepEqual(await page.evaluate(()=>({subscribed:localStorage.subscribed,unsubscribed:localStorage.unsubscribed||'0',prompts:localStorage.prompts,group:localStorage['mgpu:selectedGroup:v1']})),before);
   await page.evaluate(()=>{delete localStorage.offlinePush;dispatchEvent(new Event('online'))});
   for(const g of expected)await page.waitForFunction(g=>document.querySelector('[data-bell="'+g+'"]')?.getAttribute('aria-pressed')==='true',g);
   assert.deepEqual(groups(),expected);
   assert.deepEqual(db.prepare('SELECT id,owner FROM subs').get(),original);
   assert.deepEqual(await page.evaluate(()=>({subscribed:localStorage.subscribed,unsubscribed:localStorage.unsubscribed||'0',prompts:localStorage.prompts,group:localStorage['mgpu:selectedGroup:v1']})),before);
   assert.equal(await page.evaluate(k=>JSON.parse(localStorage[k]).dirty,stateKey),false);
   assert.equal(await page.evaluate(()=>localStorage.getItem('mgpu:push:v1')),null);
   console.log(engine.name(),sha.slice(0,7),historicalId,'→',currentId,'groups/owner/endpoint/permission preserved; zero rotations; real shell upgrade, simulated provider');
  }finally{await ctx.close();db.close()}
 }
}finally{await browser.close();await new Promise(resolve=>server.close(resolve));await rm(temp,{recursive:true,force:true})}

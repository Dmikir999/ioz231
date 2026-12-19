import {groupInfo} from './groups.mjs';

const base=location.hostname==='127.0.0.1'?'/__isolated_push':'https://mgpu-notify.mgpu-ioz231-dmikir999.workers.dev';
const key='mgpu:push:v2',legacy='mgpu:push:v1';
const pilot=new URLSearchParams(location.search).get('push-test')==='1';
const allowed=location.origin==='https://dmikir999.github.io'||(pilot&&location.hostname==='127.0.0.1');
const denied='Разрешите уведомления для расписания в настройках устройства или браузера.';
const install='Чтобы получать уведомления о заменах, установите веб-приложение.';
const ios=/iPhone|iPad|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const supported=isSecureContext&&'serviceWorker'in navigator&&'Notification'in window&&'PushManager'in window&&'indexedDB'in window;
const lock=(name,fn)=>navigator.locks?navigator.locks.request('mgpu-'+name,fn):fn();
const encode=bytes=>btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
const digest=async value=>encode(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))));
function fingerprint({endpoint,keys}){
 return digest(JSON.stringify([endpoint,keys.p256dh,keys.auth]));
}
const read=()=>JSON.parse(localStorage.getItem(key));
function save(s){
 const value=JSON.stringify(s);
 if(localStorage.getItem(key)!==value)localStorage.setItem(key,value);
}
async function request(path,data,controller=new AbortController()){
 const timeout=setTimeout(()=>controller.abort(),10000);
 try{
  const r=await fetch(base+'/'+path,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',
   signal:controller.signal,...(data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{})});
  if(!r.ok)throw Object.assign(Error('push'),{status:r.status});
  return await r.json();
 }finally{clearTimeout(timeout)}
}
function migrate(){
 if(read())return;
 const old=JSON.parse(localStorage.getItem(legacy));
 if(!old?.owner)return;
 const groups=old.enabled&&groupInfo(old.group)?[old.group]:[];
 save({owner:old.owner,groups,confirmed:old.dirty?[]:groups,seq:0,dirty:true,pilot:old.pilot});
 localStorage.removeItem(legacy);
}
// The SW reads only confirmed groups still wanted on this device.
async function mark(){
 const s=read(),groups=s?.groups.filter(g=>s.confirmed.includes(g))||[];
 const filters=Object.fromEntries(groups.map(g=>[g,s.since?.[g]||0]));
 await new Promise((resolve,reject)=>{
  const req=indexedDB.open('mgpu-push',1);
  req.onupgradeneeded=()=>req.result.createObjectStore('state');
  req.onerror=()=>reject(req.error);
  req.onsuccess=()=>{
   const db=req.result;
   const tx=db.transaction('state','readwrite');
   tx.oncomplete=()=>resolve();
   tx.onabort=()=>reject(tx.error);
   tx.objectStore('state').put(filters,'groups');
   db.close();
  };
 });
}
async function registration(){
 let timer;
 try{
  return await Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('sw')),12000)})]);
 }finally{clearTimeout(timer)}
}
export function setupPush(current,onOpen,refresh){
 let lastCheck=0,lastTap=0,lastGroup,checking=false,changing=false,retry,delay=5000,verified=false,again=false;
 // UI feedback is immediate. Only confirmed groups reach the background filter.
 const optimistic=new Set();
 let configPromise,loadedAt=0,statusCheck,quickRetry=false;
 let emptyManager,checkedAt=0;
 // Only remember an empty result. Never reuse an endpoint across launches.
 function prepareFirstUse(){
  if(Notification.permission==='denied')return;
  try{if(read()||localStorage.getItem(legacy))return}catch{return}
  registration().then(async reg=>{
   const manager=reg.pushManager;
   if(!await manager.getSubscription()&&!read()){
    emptyManager=manager;checkedAt=Date.now();
   }
  }).catch(()=>{}); // Fall back to the normal check on tap.
 }
 const superseded=Error('superseded');
 // A bell change supersedes a background read, even in another tab.
 function interruptCheck(){
  statusCheck?.abort(superseded);
 }
 async function readStatus(owner){
  statusCheck=new AbortController();
  try{return await request('status',{owner},statusCheck)}
  catch(error){throw statusCheck.signal.reason===superseded?superseded:error}
  finally{statusCheck=undefined}
 }
 function configuration(){
  if(!configPromise||Date.now()-loadedAt>30000){
   loadedAt=Date.now();
   configPromise=request('config').catch(error=>{configPromise=null;throw error});
  }
  return configPromise;
 }
 const status=document.getElementById('groupStatus');
 const say=message=>{status.textContent=message};
 const picker=document.getElementById('groupPicker');
 let installTimer,installShown=false;
 const cancelInstall=()=>{clearTimeout(installTimer);installTimer=undefined};
 picker.addEventListener('close',cancelInstall);
 picker.addEventListener('input',cancelInstall);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)cancelInstall()});
 function offerInstall(){
  say(install);
  if(installShown||installTimer!==undefined)return;
  installTimer=setTimeout(()=>{
   installTimer=undefined;
   if(!picker.open||document.hidden||status.textContent!==install||picker.hasAttribute('aria-busy'))return;
   if(document.querySelector('dialog[open]:not(#groupPicker)'))return;
   installShown=window.MGPUInstall?.show({reason:'notifications'})===true;
  },4000);
 }
 function paint(){
  let s;
  try{s=read()}catch{}
  for(const b of document.querySelectorAll('[data-bell]')){
   const g=b.dataset.bell,wanted=s?.groups.includes(g);
   const active=wanted&&supported&&Notification.permission==='granted'&&verified&&s.confirmed.includes(g);
   const pending=optimistic.has(g);
   b.toggleAttribute('data-filled',pending||!!(wanted&&supported&&Notification.permission==='granted'&&s.confirmed.includes(g)));
   b.setAttribute('aria-pressed',active?'true':wanted||pending?'mixed':'false');
   b.setAttribute('aria-busy',String(!active&&(pending||!!wanted&&checking)));
   b.setAttribute('aria-label','Уведомления о заменах для '+g+(wanted&&!active?' — ожидают проверки. Нажмите, чтобы отключить':''));
  }
 }
 async function commit(seq,patch,filter=true){
  return lock('intent',async()=>{
   const s=read();
   if(s?.seq!==seq)return false;
   save({...s,...patch});
   if(filter)await mark();
   return true;
  });
 }
 // Reserve a monotonically increasing revision before sending. If the device
 // was restored from an older snapshot, reconcile once with the server.
 async function write(s,subscription,revision,patch={}){
  const {owner,groups,reset=[]}=s;
  let previous=s.seq;
  for(;;){
   if(!await commit(previous,{...patch,seq:revision,dirty:true},false))return;
   try{
    const ack=await request('sync',{owner,groups,seq:revision,reset,subscription});
    if(ack.seq!==revision||ack.groups.length!==groups.length||!groups.every(g=>ack.groups.includes(g)))throw Error('ack');
    return ack;
   }catch(error){
    if(read()?.seq!==revision)throw superseded;
    if(error.status!==409||previous!==s.seq)throw error;
    previous=revision;
    const server=await readStatus(owner);
    revision=Math.max(previous,server.seq)+1;
   }
  }
 }
 async function sync(){
  const s=read();
  if(!s)return;
  const {owner,groups,seq}=s;

  if(groups.length&&(Notification.permission!=='granted'||s.pilot&&!pilot)){
   if(await commit(seq,{groups:[],confirmed:[],dirty:true,seq:seq+1})){
    say(Notification.permission==='denied'?denied:'Подключите уведомления заново.');again=true;
   }
   return;
  }
  const first=s.fresh&&seq===1&&groups.length>0&&optimistic.size>0;
  const [reg,config]=await Promise.all([registration(),groups.length?configuration():null]);
  const prepared=first&&reg.pushManager===emptyManager&&Date.now()-checkedAt<30000;
  emptyManager=undefined;
  let sub=prepared?null:await reg.pushManager.getSubscription();
  if(!groups.length){
   // Local delivery stops even when removal at the server must wait.
   await lock('intent',async()=>{
    if(read()?.seq!==seq)return;
    await mark();
    if(sub&&!await sub.unsubscribe()&&await reg.pushManager.getSubscription())throw Error('unsubscribe');
   });
   if(read()?.seq!==seq)return;
   const ack=await write(s,undefined,seq+1);
   if(ack)await lock('intent',()=>{if(read()?.seq===ack.seq)localStorage.removeItem(key)});
   return;
  }
  if(!sub){verified=false;paint()}
  if(config.protocol!==2||!(config.mode==='live'||pilot&&config.mode==='pilot'))throw Error('mode');
  if(s.pilot&&config.mode==='live'){
   await commit(seq,{groups:[],confirmed:[],dirty:true,seq:seq+1});again=true;return;
  }
  if(read()?.seq!==seq)return;
  // /sync returns the authoritative memberships. A pending edit needs no
  // preliminary /status. Keep the read for renewal and legacy migration.
  const direct=s.dirty&&(s.registered||s.fresh);
  const server=direct?null:await readStatus(owner);
  if(read()?.seq!==seq)return;
  // The provider may have rotated the subscription while the app was closed.
  // Only discard a missing server record's endpoint if it is the one we last synced.
  let subscription=sub?.toJSON();
  let stamp=sub&&await fingerprint(subscription);
  const expired=sub?.expirationTime!=null&&sub.expirationTime<=Date.now();
  const gone=sub&&server&&!server.id&&s.registered&&!s.dirty&&s.fingerprint===stamp;
  const recovering=!sub||expired||gone;
  if(recovering){
   verified=false;paint();
   const bytes=Uint8Array.from(atob(config.key.replaceAll('-','+').replaceAll('_','/')),c=>c.charCodeAt(0));
   const options={userVisibleOnly:true,applicationServerKey:bytes};
   const manager=reg.pushManager;
   // An explicit first tap already obtained permission. Background repairs
   // still require a non-interactive check before contacting the provider.
   if(!first&&manager.permissionState&&await manager.permissionState(options)!=='granted')throw Error('permission');
   if(read()?.seq!==seq||Notification.permission!=='granted')return;
   if(sub&&!await sub.unsubscribe()&&await manager.getSubscription())throw Error('unsubscribe');
   if(read()?.seq!==seq||Notification.permission!=='granted')return;
   const progress='Подключаем уведомления на устройстве…';
   const timer=first?setTimeout(()=>{
    if(read()?.seq===seq&&picker.open&&!status.textContent)say(progress);
   },1000):undefined;
   try{sub=await manager.subscribe(options)}
   finally{
    clearTimeout(timer);
    if(status.textContent===progress)say('');
   }
   subscription=sub.toJSON();
   stamp=await fingerprint(subscription);
  }
  if(read()?.seq!==seq||Notification.permission!=='granted')return;
  const id=await digest(subscription.endpoint);
  const matches=server&&server.id===id&&server.groups.length===groups.length&&groups.every(g=>server.groups.includes(g));
  if(server&&!matches){
   await commit(seq,{confirmed:server.id===id?groups.filter(g=>server.groups.includes(g)):[]});
   paint();
  }
  const next=Math.max(seq,server?.seq||0)+1;
  if(recovering||!matches||s.fingerprint!==stamp||s.dirty||!server.seq||Date.now()-server.renewed>=7*86400000||!!server.pilot!==(config.mode==='pilot')){
   const ack=await write(s,subscription,next,{fresh:false,pilot:config.mode==='pilot'});
   if(!ack)return;
   if(ack.id!==id||!!ack.pilot!==(config.mode==='pilot'))throw Error('ack');
   if(!await commit(ack.seq,{registered:true,fingerprint:stamp,dirty:false,confirmed:groups,reset:[],since:ack.since}))return;
  }else if(!await commit(seq,{registered:true,confirmed:groups,dirty:false,since:server.since}))return;
  quickRetry=false;
  for(const g of groups)optimistic.delete(g);
  lastCheck=Date.now();verified=true;
  if(config.mode==='pilot')say('Тестовый режим. Рассылки нет.');
 }
 async function update(){
  if(!allowed||!supported)return;
  if(checking){again=true;return}
  clearTimeout(retry);checking=true;
  try{
   await lock('intent',migrate);
   paint();
   if(!read())return;
   await lock('network',sync);
   delay=5000;
   if(status.dataset.pending===status.textContent)say('');
  }catch(error){
   if(error===superseded)return;
   // One short retry for an interrupted connection or temporary server error.
   // Keep the bell pending and never bypass a rate limit or permission denial.
   if(quickRetry&&optimistic.size&&navigator.onLine!==false&&
      (error instanceof TypeError||error.name==='AbortError'||error.status>=500)){
    quickRetry=false;
    retry=setTimeout(update,400);
    return;
   }
   optimistic.clear();configPromise=null;
   let waiting=[];
   try{const s=read();waiting=s?.groups.filter(g=>!s.confirmed.includes(g))||[]}catch{}
   const msg=waiting.length?'Подключение '+waiting.join(', ')+' задерживается. Повторим автоматически. Нажмите ещё раз для отмены.':'Нет подтверждения от сервера. Повторим автоматически.';
   status.dataset.pending=msg;say(msg);
   retry=setTimeout(update,delay);delay=Math.min(300000,delay*2);
  }finally{
   checking=false;paint();
   if(again){again=false;void update()}
  }
 }
 async function toggle(group){
  if(changing||!groupInfo(group))return;
  if(lastGroup===group&&Date.now()-lastTap<300)return;
  lastGroup=group;lastTap=Date.now();
  changing=true;say('');
  try{
   if(!allowed)return say('Откройте расписание на основном сайте.');
   if(ios&&!navigator.standalone&&!matchMedia('(display-mode: standalone)').matches)return offerInstall();
   if(!supported)return say('Этот браузер не поддерживает уведомления. Откройте сайт в другом браузере.');
   migrate();
   const remove=read()?.groups.includes(group);
   if(!remove){
    if(Notification.permission==='denied')return say(denied);
    optimistic.add(group);paint();
    if(Notification.permission!=='granted'&&await Notification.requestPermission()!=='granted'){
     optimistic.delete(group);
     return say(Notification.permission==='denied'?denied:'Разрешение не получено.');
    }
   }else optimistic.delete(group);
   await lock('intent',async()=>{
    const s=read()||{owner:encode(crypto.getRandomValues(new Uint8Array(32))),groups:[],confirmed:[],seq:0,fresh:true};
    const groups=remove?s.groups.filter(g=>g!==group):[...new Set([...s.groups,group])];
    const reset=remove?[...new Set([...(s.reset||[]),group])]:s.reset;
    save({...s,groups,reset,confirmed:s.confirmed.filter(g=>groups.includes(g)),seq:s.seq+1,dirty:true});
    paint();
    if(remove)await mark();
   });
   quickRetry=!remove;
   delay=5000;
   interruptCheck();
   void update();
  }catch{optimistic.delete(group);say('Не удалось сохранить настройку. Проверьте разрешения и повторите.');void update()}
  finally{changing=false;paint()}
 }
 navigator.serviceWorker?.addEventListener('message',e=>{
  const p=e.data;
  if(p?.type==='renew')void update();
  if(!groupInfo(p?.group))return;
  if(p.type==='open'){
   if(p.group!==current()||document.getElementById('groupPicker').open){
    const url=new URL('./',location.href);
    url.search=new URLSearchParams({group:p.group,day:p.date,published:p.stamp});
    location.assign(url);return;
   }
   onOpen(p.date);
  }
  if(p.group===current()&&['open','refresh'].includes(p.type))refresh(p.stamp);
 });
 window.addEventListener('online',update);
 window.addEventListener('pageshow',e=>{if(e.persisted)void update()});
 window.addEventListener('focus',()=>{
  if(!document.hidden&&!checking&&Date.now()-lastCheck>30000)void update();
 });
 window.addEventListener('storage',e=>{
  if(e.key!==key)return;
  emptyManager=undefined;
  verified=false;paint();
  if(e.newValue&&JSON.parse(e.newValue).dirty)interruptCheck();
  else void update();
 });
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)void update()});
 if(allowed)void update();
 function onOpen(){
  if(allowed&&supported){
   void configuration().catch(()=>{});
   prepareFirstUse();
  }
  if(!checking&&(!verified||Date.now()-lastCheck>30000||Notification.permission!=='granted'))void update();
 }
 return {paint,toggle,onOpen};
}

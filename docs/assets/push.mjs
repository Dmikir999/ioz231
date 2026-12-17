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
// Validate the advertised P-256 point before touching an existing subscription.
async function applicationKey(value){
 if(typeof value!=='string'||!/^[A-Za-z0-9_-]{87}$/.test(value))throw Error('vapid');
 const bytes=Uint8Array.from(atob(value.replaceAll('-','+').replaceAll('_','/')),c=>c.charCodeAt(0));
 if(bytes.length!==65||bytes[0]!==4||encode(bytes)!==value)throw Error('vapid');
 try{await crypto.subtle.importKey('raw',bytes,{name:'ECDSA',namedCurve:'P-256'},false,['verify'])}
 catch{throw Error('vapid')}
 return bytes;
}
function keyMismatch(sub,key){
 const bound=sub?.options?.applicationServerKey;
 // Older engines may not expose this field: absence is not evidence of a mismatch.
 if(!bound||!bound.byteLength)return false;
 return encode(new Uint8Array(bound))!==encode(key);
}
const endpointId=async sub=>encode(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sub.endpoint))));
const validOwner=s=>typeof s==='string'&&/^[\w-]{43}$/.test(s);
const validSeq=n=>Number.isSafeInteger(n)&&n>=0&&n<Number.MAX_SAFE_INTEGER;
// Reject malformed or inconsistent status before any destructive subscription action.
function validStatus(s){
 if(!s||!validSeq(s.seq)||!Array.isArray(s.groups)||s.groups.some(g=>!groupInfo(g))||new Set(s.groups).size!==s.groups.length)return false;
 if(s.id!==null&&!validOwner(s.id)||s.gone!==null&&!validOwner(s.gone))return false;
 if(!s.since||typeof s.since!=='object'||Array.isArray(s.since)||Object.keys(s.since).length!==s.groups.length||s.groups.some(g=>!Number.isSafeInteger(s.since[g])||s.since[g]<0))return false;
 if(s.id===null)return s.groups.length===0&&s.renewed===null&&s.pilot===null;
 return s.groups.length>0&&Number.isSafeInteger(s.renewed)&&s.renewed>=0&&[0,1,false,true].includes(s.pilot);
}
function normalize(s){
 if(!s||!validOwner(s.owner)||!Array.isArray(s.groups)||s.groups.some(g=>!groupInfo(g)))throw Error('local-state');
 const groups=[...new Set(s.groups)];
 const seq=validSeq(s.seq)?s.seq:0;
 const confirmed=Array.isArray(s.confirmed)?groups.filter(g=>s.confirmed.includes(g)):[];
 const reset=Array.isArray(s.reset)?[...new Set(s.reset.filter(g=>groupInfo(g)))]:[];
 const since=Object.fromEntries(groups.filter(g=>Number.isSafeInteger(s.since?.[g])&&s.since[g]>=0).map(g=>[g,s.since[g]]));
 const damaged=seq!==s.seq||groups.length!==s.groups.length||!Array.isArray(s.confirmed)||
  confirmed.length!==s.confirmed.length||typeof s.dirty!=='boolean'||(s.reset!=null&&!Array.isArray(s.reset));
 return {...s,groups,seq,confirmed,reset,since,dirty:damaged||s.dirty,
  fresh:!damaged&&s.fresh===true,sentSeq:!damaged&&s.sentSeq===seq?s.sentSeq:null};
}
function read(){
 const raw=localStorage.getItem(key);
 return raw===null?null:normalize(JSON.parse(raw));
}
function save(s){
 const value=JSON.stringify(s);
 if(localStorage.getItem(key)!==value)localStorage.setItem(key,value);
}
async function request(path,data){
 // A manual timeout also works on WebKit releases without AbortSignal.timeout.
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
 try{
  let r;
  try{r=await fetch(base+'/'+path,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',
   signal:controller.signal,...(data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{})});}
  catch{throw Error(path+(controller.signal.aborted?':timeout':':network'))}
  if(!r.ok)throw Error(path+':http-'+r.status);
  try{return await r.json()}catch{throw Error(path+':response')}
 }finally{clearTimeout(timer)}
}
function migrate(){
 let current,invalid;
 try{current=read()}catch(error){invalid=error}
 if(current){save(current);return}
 const raw=localStorage.getItem(legacy);
 if(raw===null){if(invalid)throw invalid;return}
 const old=JSON.parse(raw);
 if(!validOwner(old?.owner)||typeof old.enabled!=='boolean'||old.enabled&&!groupInfo(old.group))throw Error('local-state');
 const groups=old.enabled?[old.group]:[];
 // Only a valid legacy intent may replace an unreadable v2 record.
 // Keep the capability and desired group; confirmation must be read back.
 save({owner:old.owner,groups,confirmed:[],seq:0,dirty:true,pilot:old.pilot});
 localStorage.removeItem(legacy);
}
// The SW reads only confirmed groups still wanted on this device.
async function mark(){
 const s=read(),groups=s?.groups.filter(g=>s.confirmed.includes(g)&&Number.isSafeInteger(s.since?.[g]))||[];
 const filters=Object.fromEntries(groups.map(g=>[g,s.since[g]]));
 await new Promise((resolve,reject)=>{
  const req=indexedDB.open('mgpu-push');
  req.onupgradeneeded=()=>req.result.createObjectStore('state');
  req.onerror=()=>reject(req.error);
  req.onsuccess=()=>{
   const db=req.result;
   const tx=db.transaction('state','readwrite');
   tx.oncomplete=()=>resolve();
   tx.onabort=()=>reject(tx.error);
   const store=tx.objectStore('state'),existing=store.get('groups');
   existing.onsuccess=()=>{
    if(JSON.stringify(existing.result)!==JSON.stringify(filters))store.put(filters,'groups');
   };
   db.close();
  };
 });
}
async function registration(){
 return Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>setTimeout(()=>reject(Error('sw')),12000))]);
}
export function setupPush(current,openNotificationDate,refresh){
 let lastCheck=0,lastTap=0,lastGroup,checking=false,changing=false,retry,delay=5000,verified=false,again=false;
 // UI feedback is immediate. Only confirmed groups reach the background filter.
 const optimistic=new Set();
 let configPromise,loadedAt=0;
 function configuration(){
  if(!configPromise||Date.now()-loadedAt>30000){
   loadedAt=Date.now();
   configPromise=request('config').catch(error=>{configPromise=null;throw error});
  }
  return configPromise;
 }
 const status=document.getElementById('groupStatus');
 const unavailable='Извините, сейчас уведомления недоступны.';
 let failed=false;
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
  if(failed&&s&&!status.textContent)say(unavailable);
  for(const b of document.querySelectorAll('[data-bell]')){
   const g=b.dataset.bell,wanted=s?.groups.includes(g);
   const active=wanted&&supported&&Notification.permission==='granted'&&verified&&s.confirmed.includes(g);
   const pending=optimistic.has(g);
   b.toggleAttribute('data-filled',pending||!!active);
   b.setAttribute('aria-pressed',active?'true':wanted||pending?'mixed':'false');
   b.setAttribute('aria-busy',String(!active&&(pending||!!wanted&&checking)));
   b.setAttribute('aria-label','Уведомления о заменах для '+g+(wanted&&!active?' — ожидают проверки. Нажмите, чтобы отключить':''));
  }
 }
 async function commit(owner,seq,patch){
  return lock('intent',async()=>{
   const s=read();
   if(s?.owner!==owner||s.seq!==seq)return false;
   save({...s,...patch});await mark();return true;
  });
 }
 async function sync(){
  const s=read();
  if(!s)return;
  const {owner,groups,seq}=s;

  // A transient/default permission state is not a request to delete subscriptions.
  if(groups.length&&Notification.permission==='default'&&!(s.pilot&&!pilot))throw Error('permission');
  if(groups.length&&(Notification.permission==='denied'||s.pilot&&!pilot)){
   if(await commit(owner,seq,{groups:[],confirmed:[],dirty:true,seq:seq+1})){
    say(Notification.permission==='denied'?denied:'Подключите уведомления заново.');again=true;
   }
   return;
  }
  const reg=await registration();
  let sub=await reg.pushManager.getSubscription();
  if(!groups.length){
   // Local delivery stops even when removal at the server must wait.
   await lock('intent',async()=>{
    if(read()?.owner!==owner||read()?.seq!==seq)return;
    await mark();
    const existing=await reg.pushManager.getSubscription();
    if(existing&&!await existing.unsubscribe()&&await reg.pushManager.getSubscription())throw Error('unsubscribe');
   });
   if(read()?.owner!==owner||read()?.seq!==seq)return;
   const server=await request('status',{owner});
   if(!validStatus(server))throw Error('ack');
   if(read()?.owner!==owner||read()?.seq!==seq)return;
   const next=Math.max(seq,server.seq)+1;
   if(!await commit(owner,seq,{seq:next}))return;
   const ack=await request('sync',{owner,groups,seq:next});
   if(!validStatus(ack)||ack.seq!==next||ack.groups.length)throw Error('ack');
   await lock('intent',()=>{const latest=read();if(latest?.owner===owner&&latest.seq===next)localStorage.removeItem(key)});
   return;
  }
  if(!sub){verified=false;paint()}
  const config=await configuration();
  if(config.protocol!==2||!(config.mode==='live'||pilot&&config.mode==='pilot'))throw Error('mode');
  const bytes=await applicationKey(config.key);
  if(s.pilot&&config.mode==='live'){
   await commit(owner,seq,{groups:[],confirmed:[],dirty:true,seq:seq+1});again=true;return;
  }
  if(read()?.owner!==owner||read()?.seq!==seq)return;
  // A freshly generated device capability cannot have any prior memberships.
  const server=s.fresh&&seq===1?{seq:0,id:null,gone:null,renewed:null,pilot:null,groups:[],since:{}}:await request('status',{owner});
  if(!validStatus(server))throw Error('ack');
  if(read()?.owner!==owner||read()?.seq!==seq)return;
  // A missing D1 row is not evidence against the browser subscription.
  // Rotate only a provider-rejected endpoint or a known different VAPID binding.
  const currentId=sub?await endpointId(sub):null;
  if(sub&&(server.gone===currentId||keyMismatch(sub,bytes))){
   verified=false;paint();
   const rotated=await lock('intent',async()=>{
    const latest=read();
    if(latest?.owner!==owner||latest.seq!==seq)return false;
    const existing=await reg.pushManager.getSubscription();
    if(existing&&await endpointId(existing)===currentId){
     // Persist a cooldown before a destructive operation, including across reloads.
     if(latest.rotation?.id===currentId&&latest.rotation?.key===config.key&&
        Date.now()-latest.rotation.at<300000)throw Error('rotation');
     save({...latest,rotation:{id:currentId,key:config.key,at:Date.now()},confirmed:[],dirty:true});
     await mark();
     if(!await existing.unsubscribe()&&await reg.pushManager.getSubscription())throw Error('unsubscribe');
    }
    sub=await reg.pushManager.getSubscription();
    return true;
   });
   if(!rotated)return;
  }
  if(read()?.owner!==owner||read()?.seq!==seq)return;
  if(!sub){
   const created=await lock('intent',async()=>{
    if(read()?.owner!==owner||read()?.seq!==seq)return false;
    sub=await reg.pushManager.getSubscription()||await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:bytes});
    return true;
   });
   if(!created)return;
  }
  if(read()?.owner!==owner||read()?.seq!==seq)return;
  const id=await endpointId(sub);
  if(server.gone===id||keyMismatch(sub,bytes))throw Error('rotation');
  const matches=server.id===id&&server.groups.length===groups.length&&groups.every(g=>server.groups.includes(g));
  if(!matches){
   await commit(owner,seq,{confirmed:server.id===id?groups.filter(g=>server.groups.includes(g)):[]});
   paint();
  }
  const next=Math.max(seq,server.seq)+1;
  // A read-back of our exact in-flight sequence is the lost acknowledgement.
  // Replaying reset would move membership.since forward and discard valid jobs.
  const acknowledged=matches&&s.sentSeq===seq&&server.seq===seq&&!!server.pilot===(config.mode==='pilot');
  if(!acknowledged&&(!matches||s.dirty||!server.seq||Date.now()-server.renewed>=7*86400000||!!server.pilot!==(config.mode==='pilot'))){
   if(!await commit(owner,seq,{seq:next,sentSeq:next,fresh:false,dirty:true,pilot:config.mode==='pilot'}))return;
   const ack=await request('sync',{owner,groups,seq:next,reset:s.reset||[],subscription:sub.toJSON()});
   if(!validStatus(ack)||ack.id!==id||ack.seq!==next||ack.groups.length!==groups.length||!groups.every(g=>ack.groups.includes(g)))throw Error('ack');
   if(!await commit(owner,next,{registered:true,dirty:false,confirmed:groups,reset:[],sentSeq:null,since:ack.since}))return;
  }else if(!await commit(owner,seq,{registered:true,confirmed:groups,dirty:false,reset:[],sentSeq:null,since:server.since}))return;
  for(const g of groups)optimistic.delete(g);
  lastCheck=Date.now();verified=true;
  if(config.mode==='pilot')say('Тестовый режим. Рассылки нет.');
 }
 async function update(){
  if(!allowed||!supported)return;
  if(checking){again=true;return}
  clearTimeout(retry);checking=true;
  try{
   await lock('intent',async()=>{
    migrate();
    // Repair an interrupted local commit before making a network request.
    if(read())await mark();
   });
   paint();
   if(read())await lock('network',sync);
   delay=5000;failed=false;
   if(status.textContent===unavailable)say('');
  }catch(error){
   verified=false;failed=true;optimistic.clear();configPromise=null;
   const code=/^(?:(?:config|status|sync):(?:http-[1-5][0-9]{2}|timeout|network|response)|sw|mode|ack|unsubscribe|permission|local-state|vapid|rotation)$/.test(error?.message)?error.message:'local';
   console.warn('MGPU push:',code);
   if(!picker.hasAttribute('aria-busy'))say(unavailable);
   // An offline or hidden document cannot reliably heal itself. Resume immediately
   // on foreground/online events instead of repeatedly consuming the shared quota.
   if(!document.hidden&&navigator.onLine!==false)
    retry=setTimeout(update,Math.round(delay*(0.8+Math.random()*0.2)));
   delay=Math.min(300000,delay*2);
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
    paint();await mark();
   });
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
     if(pilot&&location.hostname==='127.0.0.1')url.searchParams.set('push-test','1');
    location.assign(url);return;
   }
   openNotificationDate(p.date);
  }
  if(p.group===current()&&['open','refresh'].includes(p.type))refresh(p.stamp);
 });
 window.addEventListener('online',update);
 window.addEventListener('storage',e=>{if(e.key===key){verified=false;paint();try{if(!e.newValue||!normalize(JSON.parse(e.newValue)).dirty)void update()}catch{void update()}}});
 navigator.serviceWorker?.addEventListener('controllerchange',()=>{verified=false;void update()});
 document.addEventListener('visibilitychange',()=>{
  if(document.hidden)clearTimeout(retry);
  else void update();
 });
 window.addEventListener('offline',()=>clearTimeout(retry));
 if(allowed)void update();
 function onOpen(){
  // No network for users without an existing notification intent.
  let hasIntent=false;
  try{hasIntent=!!(read()||localStorage.getItem(legacy))}catch{}
  if(failed&&hasIntent)say(unavailable);
  if(allowed&&supported&&hasIntent&&!checking&&(!verified||Date.now()-lastCheck>30000||Notification.permission!=='granted'))void update();
 }
 return {paint,toggle,onOpen};
}

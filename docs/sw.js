/* Versioned offline app shell. Never cache schedule.json or analytics. */
const BUILD='__BUILD__';
const CACHE='ioz231-app-'+BUILD;
const SHELL=__SHELL__;
const indexURL=new URL('./index.html',self.registration.scope).href;
const scopeURL=new URL('./',self.registration.scope);
const urls=new Set(SHELL.map(path=>new URL(path,self.registration.scope).href));
self.addEventListener('install',event=>{
 event.waitUntil((async()=>{
  const cache=await caches.open(CACHE);
  await cache.addAll(SHELL.map(path=>new Request(new URL(path,self.registration.scope),{cache:path==='./index.html'?'reload':'default'})));
  const index=await cache.match(indexURL);
  if(!index||(await index.text()).includes('name="app-build" content="'+BUILD+'"')===false){
   await caches.delete(CACHE);
   throw new Error('App build changed during installation');
  }
  await self.skipWaiting();
 })());
});
self.addEventListener('activate',event=>{
 event.waitUntil((async()=>{
  // Keep the immediately previous cache: an offline fallback can still contain its assets.
  const keys=(await caches.keys()).filter(k=>k.startsWith('ioz231-app-')&&k!==CACHE);
  await Promise.all(keys.slice(0,-1).map(k=>caches.delete(k)));
  await self.clients.claim();
 })());
});
self.addEventListener('fetch',event=>{
 const request=event.request;
 if(request.method!=='GET')return;
 const url=new URL(request.url);
 if(url.origin!==scopeURL.origin||!url.pathname.startsWith(scopeURL.pathname))return;
 if(request.mode==='navigate'&&(url.pathname===scopeURL.pathname||url.pathname===new URL(indexURL).pathname)){
  event.respondWith((async()=>{
   let response;
   // Pages caches HTML for 10 minutes. Revalidate navigations so reopening the
   // installed app cannot undo an upgrade loaded via a versioned URL.
   try{response=await fetch(request,{cache:'no-cache'})}catch{}
   if(response && response.status<500){
    if(!response.ok)return response;
    // Some mobile navigations still reuse fresh HTML from the previous release.
    // Prefer this worker's verified shell only for a known, superseded build.
    const html=await response.clone().text().catch(()=>'');
    const version=html.match(/name="app-build" content="([a-f0-9]{16})"/)?.[1];
    if(!version||version===BUILD||!await caches.has('ioz231-app-'+version))return response;
   }
   const cached=await (await caches.open(CACHE)).match(indexURL);
   return cached||response||Response.error();
  })());
  return;
 }
 // Only explicit versioned shell files are cache-first. JSON and version probes are network-only.
 if(urls.has(url.href)&&url.href!==indexURL){
  event.respondWith((async()=>{const cached=await (await caches.open(CACHE)).match(request);return cached||fetch(request)})());
 }
});

async function pushState(key,value){
 return new Promise((resolve,reject)=>{
  const req=indexedDB.open('mgpu-push',1);
  req.onupgradeneeded=()=>req.result.createObjectStore('state');
  req.onerror=()=>reject(req.error);
  req.onsuccess=()=>{
   const db=req.result;
   const tx=db.transaction('state',value===undefined?'readonly':'readwrite');
   const store=tx.objectStore('state');
   const op=value===undefined?store.get(key):store.put(value,key);
   tx.oncomplete=()=>resolve(op.result);
   tx.onabort=()=>reject(tx.error);
   db.close();
  };
 });
}
async function subscribed(group,packet){
 if(typeof indexedDB!=='undefined'){
  const groups=await pushState('groups');
  if(groups)return Object.hasOwn(groups,group)&&(packet.test||packet.stamp>groups[group]);
 }
 const cache=await caches.open('mgpu-push-settings');
 const raw=await (await cache.match(new URL('./push-group',scopeURL).href))?.text();
 if(raw===group)return true; // During upgrade v1 stored one plain string.
 try{const values=JSON.parse(raw);return Array.isArray(values)&&values.includes(group)}catch{return false}
}
async function scheduleWindows(){
 return (await self.clients.matchAll({type:'window'})).filter(c=>{
  const u=new URL(c.url);
  return u.origin===scopeURL.origin&&[scopeURL.pathname,new URL(indexURL).pathname].includes(u.pathname);
 });
}
let pendingPush=Promise.resolve();
self.addEventListener('push',event=>{
 pendingPush=pendingPush.catch(()=>{}).then(async()=>{
 let p;try{p=event.data.json()}catch{return}
 if(!p||!['ИОЗ-231','ИОЗ-232','ИЯЗ-231'].includes(p.group)||p.review||!await subscribed(p.group,p)||
    !Number.isFinite(p.expiry)||p.expiry<=Date.now()||typeof p.title!=='string'||typeof p.body!=='string'||
    !p.test&&!/^20\d\d-\d\d-\d\d$/.test(p.date))return;
 const now=Date.now();
 if(Array.isArray(p.parts)){
  const live=p.parts.filter(part=>Array.isArray(part)&&part[0]>now);
  if(!live.length)return;
  if(live.length<p.parts.length){
   const [,title,body]=live[0];
   if(p.layout===2){
    if(live.length===1)p.body=body;
    else{
     const lines=live.sort((a,b)=>a[4]-b[4]).slice(0,3).map(v=>v[3]||v[2]).sort();
     if(live.length>3)lines.push('Ещё '+(live.length-3)+' в расписании');
     p.body=['📋 '+p.dayLabel+'. Изменений: '+live.length,...lines].join('\n');
    }
   }else if(!p.dayLabel){
    p.title=(live.length===1?title:'Изменений в расписании: '+live.length)+' · '+p.group;
    p.body=live.length===1?body:title+'. '+body+' Остальные изменения — в расписании.';
   }else if(live.length===1){
    p.title=title;p.body=body.startsWith(p.dayLabel)?body:p.dayLabel+' · '+p.group+'\n'+body;
   }else{
    const lines=live.sort((a,b)=>a[4]-b[4]).slice(0,3).map(v=>v[3]||v[2]).sort();
    if(live.length>3)lines.push('Ещё '+(live.length-3)+' в расписании');
    p.title='📋 Изменений в расписании: '+live.length;
    p.body=[p.dayLabel+' · '+p.group,...lines].join('\n');
   }
  }
 }
 // Moscow civil day at delivery, not when the provider accepted the packet.
 const firstBreak=p.body.indexOf('\n');
 const prefix=p.layout!==2?'':p.body.startsWith(p.body.split(' ')[0]+' '+p.dayLabel)?
  p.body.split(' ')[0]+' ':p.body.slice(0,firstBreak+1);
 if(p.dayLabel&&p.body.startsWith(prefix+p.dayLabel)){
  const localDay=offset=>new Date(now+10800000+offset*86400000).toISOString().slice(0,10);
  const label=p.date===localDay(0)?'Сегодня':p.date===localDay(1)?'Завтра':null;
  if(label)p.body=prefix+label+p.body.slice(prefix.length+p.dayLabel.length);
 }
 const dedup=p.event&&Number.isSafeInteger(p.stamp)&&/^[\w-]{43}$/.test(p.tag);
 const slot='receipt/'+p.tag;
 if(dedup&&await pushState(slot)>=p.stamp)return;
 if(p.title!==p.group){
  p.body=p.title.replace(' · '+p.group,'')+'\n'+p.body.replace(' · '+p.group,'');
 }
 await self.registration.showNotification(p.group,{body:p.body,tag:p.tag,data:{group:p.group,date:p.date,stamp:p.stamp,expiry:p.expiry,review:p.review}});
 if(dedup)await pushState(slot,p.stamp);
 for(const c of await scheduleWindows())c.postMessage({type:'refresh',group:p.group,stamp:p.stamp});
 });
 return event.waitUntil(pendingPush);
});
self.addEventListener('notificationclick',event=>event.waitUntil((async()=>{
 event.notification.close();
 const p=event.notification.data;
 const url=new URL(scopeURL);
 const valid=p&&await subscribed(p.group,p)&&p.expiry>Date.now()&&/^20\d\d-\d\d-\d\d$/.test(p.date);
 if(valid&&Number.isSafeInteger(p.review)&&p.review>0)return self.clients.openWindow('https://vk.com/wall-70091881_'+p.review);
 if(valid&&Number.isSafeInteger(p.stamp))url.searchParams.set('published',p.stamp);
 if(valid){url.searchParams.set('group',p.group);url.searchParams.set('day',p.date)}
 const [existing]=await scheduleWindows();
 if(!existing)return self.clients.openWindow(url.href);
 await existing.focus();
 if(valid)existing.postMessage({type:'open',group:p.group,date:p.date,stamp:p.stamp});
})()));
self.addEventListener('pushsubscriptionchange',event=>event.waitUntil(
 scheduleWindows().then(list=>list.forEach(c=>c.postMessage({type:'renew'})))
));

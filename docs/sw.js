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
   try{response=await fetch(request)}catch{}
   if(response && response.status<500)return response;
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

async function pushGroup(){
 const cache=await caches.open('mgpu-push-settings');
 return (await cache.match(new URL('./push-group',scopeURL)))?.text();
}
async function scheduleWindows(){
 return (await self.clients.matchAll({type:'window'})).filter(c=>{
  const u=new URL(c.url);
  return u.origin===scopeURL.origin&&[scopeURL.pathname,new URL(indexURL).pathname].includes(u.pathname);
 });
}
self.addEventListener('push',event=>event.waitUntil((async()=>{
 let p;try{p=event.data.json()}catch{return}
 if(!p||!['ИОЗ-231','ИОЗ-232','ИЯЗ-231'].includes(p.group)||p.group!==await pushGroup()||
    !Number.isFinite(p.expiry)||p.expiry<=Date.now()||typeof p.title!=='string'||typeof p.body!=='string'||
    !p.test&&!/^20\d\d-\d\d-\d\d$/.test(p.date))return;
 await self.registration.showNotification(p.title,{body:p.body,tag:p.tag,data:{group:p.group,date:p.date,stamp:p.stamp,expiry:p.expiry,review:p.review}});
 for(const c of await scheduleWindows())c.postMessage({type:'refresh',group:p.group,stamp:p.stamp});
})()));
self.addEventListener('notificationclick',event=>event.waitUntil((async()=>{
 event.notification.close();
 const p=event.notification.data;
 const url=new URL(scopeURL);
 const valid=p&&p.group===await pushGroup()&&p.expiry>Date.now()&&/^20\d\d-\d\d-\d\d$/.test(p.date);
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

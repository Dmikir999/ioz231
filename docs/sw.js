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

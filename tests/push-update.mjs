// Two local app-shell releases, an existing v1 filter and a cold offline launch.
import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import assert from 'node:assert/strict';
const root=resolve('_site');
const id=(await readFile(root+'/index.html','utf8')).match(/name="app-build" content="([a-f0-9]+)"/)[1];
const previous='0000000000000000';
let release=previous;
const types={'.html':'text/html','.mjs':'text/javascript','.js':'text/javascript','.css':'text/css','.json':'application/json','.webmanifest':'application/manifest+json'};
const server=createServer(async(req,res)=>{
 try{
  const path=new URL(req.url,'http://localhost').pathname;
  const file=resolve(root,'.'+(path==='/'?'/index.html':path.replace(release,id)));
  if(!file.startsWith(root+sep))throw Error();
  const data=await readFile(file);
  res.writeHead(200,{'Content-Type':types[extname(file)]||'application/octet-stream','Cache-Control':path==='/'?'public, max-age=600':'no-store'});
  res.end(['/sw.js','/index.html','/'].includes(path)?data.toString().replaceAll(id,path==='/'?previous:release):data);
 }catch{res.writeHead(404);res.end()}
});
const browser=await chromium.launch();
try{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const origin='http://127.0.0.1:'+server.address().port;
 const ctx=await browser.newContext();
 const page=await ctx.newPage();
 page.setDefaultTimeout(10000);
 await page.goto(origin);
 await page.evaluate(async()=>{
  await navigator.serviceWorker.ready;
  const cache=await caches.open('mgpu-push-settings');
  await cache.put('./push-group',new Response('ИОЗ-231'));
 });
 await page.waitForFunction(()=>navigator.serviceWorker.controller);
 // Prime the browser HTTP cache for the unversioned launch URL.
 await page.evaluate(async()=>{await (await fetch('/')).text()});
 release=id;
 await page.evaluate(async()=>{
  const ready=await navigator.serviceWorker.ready;
  const changed=new Promise(resolve=>navigator.serviceWorker.addEventListener('controllerchange',()=>resolve(),{once:true}));
  await ready.update();await changed;
 });
 // Even an upstream that still returns the previous HTML must not roll back the app.
 assert.ok((await (await fetch(origin)).text()).includes('content="'+previous+'"'));
 const reopened=await ctx.newPage();
 await reopened.goto(origin);
 assert.equal(await reopened.locator('meta[name=app-build]').getAttribute('content'),id);
 await reopened.close();
 await ctx.setOffline(true);
 await page.reload();
 await page.locator('#groupList button[data-group]').first().waitFor();
 assert.equal(await page.locator('meta[name=app-build]').getAttribute('content'),id);
 assert.equal(await page.evaluate(async()=> (await (await caches.open('mgpu-push-settings')).match('./push-group')).text()),'ИОЗ-231');
 assert.equal(await page.locator('#groupList [data-bell]:visible').count(),3);
 assert.equal(await page.locator('#groupList .group-row > button[data-group]').count(),3);
 console.log('Chromium app shell replacement and offline v1 filter retention passed');
}finally{await browser.close();server.close()}

import {chromium,webkit} from 'playwright';
import assert from 'node:assert/strict';
const engine=process.env.BROWSER_ENGINE==='webkit'?webkit:chromium;
const browser=await engine.launch(process.env.TEST_CHROME?{executablePath:process.env.TEST_CHROME}:{});
try{
 const page=await browser.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'});
 page.setDefaultTimeout(6000);
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{
  localStorage.setItem('mgpu:selectedGroup:v1','ИОЗ-231');
  localStorage.setItem('mgpu-install-opt-out-v1','1');
  window.prompts=0;window.sent=[];
  const n={permission:'default',requestPermission:async()=>{window.prompts++;return n.permission='granted'}};
  Object.defineProperty(window,'Notification',{value:n});
  if(!window.PushManager)window.PushManager=class{};
  let sub;
  const pushManager={getSubscription:async()=>sub,subscribe:async()=>sub={endpoint:'mock',toJSON:()=>({}),unsubscribe:async()=>{sub=null}}};
  Object.defineProperty(navigator,'serviceWorker',{value:Object.assign(new EventTarget(),{ready:Promise.resolve({pushManager}),register:async()=>{}})});
  window.checks=0;
  const fetchReal=window.fetch.bind(window);
  window.fetch=async(url,args)=>{
   if(String(url).includes('schedule.json?'))window.checks++;
   if(!String(url).startsWith('https://mgpu-notify.'))return fetchReal(url,args);
   const path=url.split('/').pop();
   if(args.body)window.sent.push([path,JSON.parse(args.body).group]);
   return Response.json({mode:'pilot',key:'AAAA'});
  };
 });
 const root='http://127.0.0.1:8000/';
 await page.goto(root);await page.click('#groupToggle');await page.waitForTimeout(150);
 assert.equal(await page.locator('#pushOptions').count(),0);
 await page.goto(root+'?push-test=1');await page.click('#groupToggle');
 assert.equal(await page.evaluate(()=>window.prompts),0);
 await page.getByText('Включить тест уведомлений',{exact:true}).click();
 await page.getByText('Проверить на этом устройстве',{exact:true}).click();
 await page.getByText(/Сервис принял тест/).waitFor();
 assert.equal(await page.evaluate(()=>window.prompts),1);
 await page.click('#groupBack');
 const checks=await page.evaluate(()=>{
  navigator.serviceWorker.dispatchEvent(new MessageEvent('message',{data:{type:'refresh',group:'ИОЗ-231',stamp:Date.now()+1000}}));
  return window.checks;
 });
 await page.waitForFunction(count=>window.checks>count,checks);
 await page.click('#groupToggle');
 await page.click('#groupList [data-group="ИОЗ-232"]');
 await page.waitForFunction(()=>window.sent.some(([path,g])=>path==='subscribe'&&g==='ИОЗ-232'));
 await page.click('#groupToggle');
 await page.getByText('Отключить уведомления',{exact:true}).click();
 await page.waitForFunction(()=>window.sent.some(([path])=>path==='remove'));
 assert.deepEqual(errors,[]);
 console.log('Isolated push UI passed',engine.name());
}finally{await browser.close()}

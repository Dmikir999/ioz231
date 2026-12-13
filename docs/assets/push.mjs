import {readGroup} from './groups.mjs';
const base='https://mgpu-notify.mgpu-ioz231-dmikir999.workers.dev';
const key='mgpu:push:v1';
const pilot=new URLSearchParams(location.search).get('push-test')==='1';
function read(){try{return JSON.parse(localStorage.getItem(key))}catch{return null}}
const save=s=>localStorage.setItem(key,JSON.stringify(s));
function owner(){
 return btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32)))).replaceAll('+','-').replaceAll('/','_').slice(0,43);
}
async function request(path,data){
 const r=await fetch(base+'/'+path,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',
  signal:AbortSignal.timeout(10000),...(data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{})});
 if(!r.ok)throw Error('push');
 return r.json();
}
async function mark(group){
 const cache=await caches.open('mgpu-push-settings');
 await cache.put(new URL('./push-group',location.href),new Response(group));
}
export function setupPush(current,onOpen,refresh){
 let config,reg,busy=false,pending=false;
 const panel=document.createElement('div');
 panel.className='group-list';panel.id='pushOptions';
 const supported=isSecureContext&&'serviceWorker'in navigator&&'Notification'in window&&'PushManager'in window&&'caches'in window;
 function show(message=''){
  panel.replaceChildren();
  const s=read(),enabled=s?.enabled;
  if(!readGroup()||(!enabled&&!pilot&&config?.mode!=='live'))return panel.remove();
  document.getElementById('groupStatus').after(panel);
  function button(label,fn){
   const b=document.createElement('button');b.type='button';b.textContent=label;b.disabled=busy;
   b.onclick=()=>run(fn);panel.append(b);
  }
  if(!supported)message='На iPhone добавьте сайт на экран «Домой» и откройте с иконки. Нужна iOS 16.4 или новее. В других браузерах проверьте поддержку Web Push.';
  else if(enabled){
   button('Отключить уведомления',disable);
   if(config?.mode==='live'||config?.mode==='pilot'){
    button('Проверить на этом устройстве',async()=>{
     await sync(true);
     const test=await request('test',{owner:read().owner});
     if(test.gone){await disable();return 'Подписка истекла. Включите уведомления заново.'}
     return 'Сервис принял тест. Проверьте уведомления устройства.';
    });
    for(const [field,label] of [['quiet','Тихие часы 22–08 МСК'],['reviews','Сообщать о сверках']]){
     button(label+(s[field]?' · вкл':' · выкл'),async()=>{
      save({...read(),[field]:!read()[field],dirty:true});await sync(true);
     });
    }
   }
   message||=s.dirty?'Ожидается синхронизация':config?.mode==='pilot'?'Тестовый режим. Рассылки нет.':'Уведомления для '+s.group;
  }else if(Notification.permission==='denied')message='Разрешите уведомления в настройках браузера или устройства.';
  else if(config&&['pilot','live'].includes(config.mode)&&reg){
   button(config.mode==='pilot'?'Включить тест уведомлений':'Включить уведомления о заменах',enable);
   message||='Для выбранной группы. При смене группы подписка переключится. Адрес подписки и ключи шифрования сохраняются в Cloudflare.';
  }else message||='Уведомления пока недоступны.';
  const p=document.createElement('p');p.className='group-status';p.setAttribute('role','status');p.textContent=message;panel.append(p);
 }
 async function run(fn){
  if(busy){pending=true;return}
  busy=true;let message;
  try{const task=fn();show();message=await task}
  catch{message='Не удалось синхронизировать уведомления. Проверьте подключение и повторите позже.'}
  finally{busy=false;show(message);if(pending){pending=false;update()}}
 }
 async function disable(){
  const s=read();if(!s)return;
  save({owner:s.owner,enabled:false,dirty:true});
  await mark('');
  const sub=await reg?.pushManager.getSubscription();
  if(sub)await sub.unsubscribe();
  await request('remove',{owner:s.owner});localStorage.removeItem(key);
  return 'Уведомления отключены.';
 }
 async function enable(){
  if(await Notification.requestPermission()!=='granted')return 'Разрешение не получено.';
  const s={owner:read()?.owner||owner(),enabled:true,dirty:true,group:readGroup(),pilot:config.mode==='pilot'};
  save(s);
  const bytes=Uint8Array.from(atob(config.key.replaceAll('-','+').replaceAll('_','/')),c=>c.charCodeAt(0));
  try{
   await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:bytes});
   await sync(true);
  }catch(e){if(!await reg.pushManager.getSubscription())localStorage.removeItem(key);throw e}
 }
 async function sync(force=false){
  const s=read(),group=readGroup();
  if(!s)return;
  if(!s.enabled||Notification.permission!=='granted'||s.pilot&&config?.mode==='live')return disable();
  if(!group||group!==current())return;
  await mark(group);
  const sub=await reg.pushManager.getSubscription();
  if(!sub)return disable();
  const id=btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sub.endpoint)))));
  if(!force&&!s.dirty&&s.group===group&&Date.now()-s.renewed<86400000&&s.id===id)return;
  save({...s,group,dirty:true});
  await request('subscribe',{owner:s.owner,quiet:s.quiet,reviews:s.reviews,group,subscription:sub.toJSON()});
  if(read()?.enabled&&readGroup()===group)save({...s,group,dirty:false,renewed:Date.now(),id});
 }
 function update(){
  // Never contact production from an offline copy, a fork or a local preview.
  if(location.origin!=='https://dmikir999.github.io'&&!(pilot&&location.hostname==='127.0.0.1'))return;
  if(!supported){
   if(pilot||read())show();
   else request('config').then(value=>{config=value;show()}).catch(()=>{});
   return;
  }
  if(read()?.enabled&&readGroup()!==read().group)mark(readGroup()||'').catch(()=>{});
  run(async()=>{
   reg=await Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>setTimeout(reject,12000))]);
   if(read()&&!read().enabled)return disable();
   config=await request('config');
   await sync();
  });
 }
 navigator.serviceWorker?.addEventListener('message',e=>{
  if(e.data?.type==='renew')update();
  if(e.data?.group!==current()||readGroup()!==current())return;
  if(e.data.type==='open')onOpen(e.data.date);
  if(['open','refresh'].includes(e.data.type))refresh(e.data.stamp);
 });
 window.addEventListener('online',()=>{if(read())update()});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&read())update()});
 if(read()||pilot)update();
 return update;
}

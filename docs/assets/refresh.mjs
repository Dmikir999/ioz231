import { reducedMotion } from './motion.mjs';
export function createRefresh({ $, load, saveSelectedDate, initialBuild }){
/* Pull to refresh updates data in place; reload only when the published interface changes. */
const refreshIndicator=$('pullRefresh'),refreshArc=refreshIndicator.querySelector('.ring-progress');
const REFRESH_THRESHOLD=80,REFRESH_HOLD=46,REFRESH_CIRC=2*Math.PI*12;
let refreshBusy=false,pullGesture=null,pullSuppressUntil=0,refreshCollapseTimer=0,restoreTop=false;
const SETTLE_MS=220;
const root=document.documentElement;
const waitRefresh=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function setRefreshSpace(px,settle=false){
 root.classList.toggle('refresh-settling',settle&&!reducedMotion());
 root.classList.toggle('refresh-active',px>0||settle&&!reducedMotion());
 root.style.setProperty('--refresh-space',Math.max(0,px)+'px');
}
function setRefreshProgress(value){
 const p=Math.min(1,Math.max(0,value));
 refreshArc.style.strokeDashoffset=String(REFRESH_CIRC*(1-p));
 refreshIndicator.style.setProperty('--ring-opacity',String(Math.min(1,p*2)));
 refreshIndicator.style.setProperty('--ring-scale',String(.85+p*.15));
}
function resetPull(settle=true){
 clearTimeout(refreshCollapseTimer);
 refreshIndicator.classList.remove('is-tracking','is-loading');
 refreshIndicator.classList.add('is-finishing');
 setRefreshSpace(0,settle);setRefreshProgress(0);
 const duration=settle&&!reducedMotion()?SETTLE_MS:0;
 const finish=()=>{refreshCollapseTimer=0;refreshIndicator.classList.remove('is-finishing');root.classList.remove('refresh-settling','refresh-active');root.style.removeProperty('--refresh-space')};
 if(duration)refreshCollapseTimer=setTimeout(finish,duration);else finish();
 return duration;
}
let interfaceProbe=null,lastInterfaceProbe=-Infinity;
function probeInterface(minAge=0){
 if(!initialBuild||initialBuild==='dev'||navigator.onLine===false)return Promise.resolve(null);
 if(interfaceProbe)return interfaceProbe;
 if(Date.now()-lastInterfaceProbe<minAge)return Promise.resolve(null);
 lastInterfaceProbe=Date.now();
 interfaceProbe=(async()=>{
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000);
  try{
   const response=await fetch('./index.html?interface='+Date.now(),{cache:'no-store',signal:controller.signal});
   if(!response.ok)return null;
   const next=new DOMParser().parseFromString(await response.text(),'text/html');
   const build=next.querySelector('meta[name="app-build"]')?.content;
   return /^[a-f0-9]{16}$/.test(build||'')&&build!==initialBuild?build:null;
  }catch{return null}finally{clearTimeout(timeout)}
 })().finally(()=>{interfaceProbe=null});
 return interfaceProbe;
}
function interfaceURL(build,retry=false){
 const url=new URL(window.location.href);
 if(url.searchParams.get('v')===build){
  if(!retry)return null; // No automatic reload loop if the site still serves an old shell.
  url.searchParams.set('retry',String(Date.now()));
 }else{
  url.searchParams.set('v',build);url.searchParams.delete('retry');
 }
 return url.href;
}
function safeToReload(){
 return !document.hidden&&!refreshBusy&&!pullGesture&&!navigator.userActivation?.isActive&&
  !document.querySelector('dialog[open],#monthModes:not([hidden]),#calendarSubjectStrip[data-open=true]');
}
async function checkInterfaceOnResume(minAge=30000){
 if(!safeToReload())return;
 const build=await probeInterface(minAge);
 if(!build||!safeToReload())return;
 const url=interfaceURL(build);
 if(url){saveSelectedDate();window.location.replace(url)}
}
async function startRefresh(showRing=true,checkInterface=false){
 if(refreshBusy)return;
 refreshBusy=true;pullGesture=null;clearTimeout(refreshCollapseTimer);
 restoreTop=showRing&&window.scrollY<=1;
 let reloadUrl=null;
 const began=performance.now();
 if(showRing){
  refreshIndicator.classList.remove('is-tracking','is-finishing');
  refreshIndicator.classList.add('is-loading');
  setRefreshProgress(1);setRefreshSpace(REFRESH_HOLD,true);
 }else resetPull(false);
 try{
  const versionCheck=checkInterface?probeInterface():Promise.resolve(null);
  const ok=await load();
  const newInterface=await versionCheck;
  if(newInterface){
   saveSelectedDate();$('refreshStatus').textContent='Доступна новая версия приложения';
   reloadUrl=interfaceURL(newInterface,true);return;
  }
  if(showRing){
   if(!reducedMotion())await waitRefresh(Math.max(0,300-(performance.now()-began)));
   refreshIndicator.classList.remove('is-loading');
   refreshIndicator.classList.add('is-finishing');
   // No success mark, no artificial completion or visible status label.
   if(ok)setRefreshProgress(1);
   if(!reducedMotion())await waitRefresh(90);
  }
 }finally{
  const duration=resetPull(showRing);
  if(duration)await waitRefresh(duration);
  // Never override a new user gesture. Only repair the original top position.
  if(restoreTop&&Math.abs(window.scrollY)>1)window.scrollTo(0,0);
  restoreTop=false;refreshBusy=false;
  if(reloadUrl)window.location.replace(reloadUrl);
 }
}
function canPull(target){
 if(document.querySelector('dialog[open]')||target.closest('dialog'))return false;
 return window.scrollY<=1&&!target.closest('input,textarea,select,[contenteditable],#days,#monthScroll,#monthOverview,#monthModes,#calendarSubjectStrip,#calendarSubjectToggle,#monthToggle');
}
document.addEventListener('touchstart',event=>{
 pullSuppressUntil=0;
 if(refreshBusy){restoreTop=false;return}
 if(event.touches.length!==1){if(pullGesture?.active)resetPull();pullGesture=null;return}
 pullGesture=null;
 if(!canPull(event.target))return;
 const t=event.touches[0];pullGesture={x:t.clientX,y:t.clientY,active:false,distance:0};
},{passive:true});
document.addEventListener('touchmove',event=>{
 if(!pullGesture||refreshBusy)return;
 if(event.touches.length!==1){pullGesture=null;resetPull();return}
 const t=event.touches[0],dx=t.clientX-pullGesture.x,dy=t.clientY-pullGesture.y;
 if(!pullGesture.active){
  if(window.scrollY>1||dy<0||(Math.abs(dx)>12&&Math.abs(dx)>=dy)){pullGesture=null;return}
  if(dy<10||dy<Math.abs(dx)*1.25)return;
  if(!event.cancelable){pullGesture=null;return}
  pullGesture.active=true;clearTimeout(refreshCollapseTimer);
  refreshIndicator.classList.remove('is-finishing');refreshIndicator.classList.add('is-tracking');
 }
 if(!event.cancelable){pullGesture=null;resetPull();return}
 event.preventDefault();
 const distance=Math.max(0,dy),p=Math.min(1,distance/REFRESH_THRESHOLD);
 pullGesture.distance=distance;setRefreshProgress(p);
 const offset=distance<=REFRESH_THRESHOLD?distance*.60:48+Math.min(12,(distance-REFRESH_THRESHOLD)*.12);
 setRefreshSpace(reducedMotion()?(distance>12?REFRESH_HOLD:0):offset,false);
},{passive:false});
document.addEventListener('touchend',event=>{
 if(event.touches.length||!pullGesture)return;
 const g=pullGesture;pullGesture=null;if(!g.active)return;
 pullSuppressUntil=Date.now()+350;
 if(g.distance>=REFRESH_THRESHOLD)startRefresh(true,true);else resetPull();
},{passive:true});
document.addEventListener('touchcancel',()=>{if(pullGesture?.active)resetPull();pullGesture=null},{passive:true});
// An intentional scroll during loading must not be snapped back to the top.
for(const type of ['wheel','keydown'])document.addEventListener(type,()=>{if(refreshBusy)restoreTop=false},{passive:true});
document.addEventListener('click',event=>{
 if(event.detail!==0&&Date.now()<pullSuppressUntil){event.preventDefault();event.stopPropagation()}
},true);

 return {startRefresh,checkInterfaceOnResume,isBusy:()=>refreshBusy};
}

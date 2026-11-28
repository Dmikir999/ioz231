import { reducedMotion } from './motion.mjs';
export function createRefresh({ $, load, saveSelectedDate, initialBuild }){
/* Pull to refresh updates data in place; reload only when the published interface changes. */
const refreshIndicator=$('pullRefresh'),refreshArc=refreshIndicator.querySelector('.ring-progress');
const REFRESH_THRESHOLD=80,REFRESH_HOLD=46,REFRESH_CIRC=2*Math.PI*12;
let refreshBusy=false,pullGesture=null,pullSuppressUntil=0,refreshCollapseTimer=0;
const waitRefresh=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function setRefreshSpace(px,settle=false){
 document.documentElement.classList.toggle('refresh-settling',settle&&!reducedMotion());
 document.documentElement.style.setProperty('--refresh-space',Math.max(0,px)+'px');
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
 refreshCollapseTimer=setTimeout(()=>{refreshIndicator.classList.remove('is-finishing');document.documentElement.classList.remove('refresh-settling')},settle&&!reducedMotion()?220:0);
}
async function hasNewInterface(){
 if(navigator.onLine===false)return false;
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),6000);
 try{
  const response=await fetch('./index.html?interface='+Date.now(),{cache:'no-store',signal:controller.signal});
  if(!response.ok)return false;
  const next=new DOMParser().parseFromString(await response.text(),'text/html');
  const build=next.querySelector('meta[name="app-build"]')?.content;
  return build&&build!=='dev'&&build!==initialBuild?build:null;
 }catch{return false}finally{clearTimeout(timeout)}
}
let versionFlight=null;
function reloadForBuild(build){
 if(!build)return false;
 // Prevent reload loops if the host still serves an older shell for a short time.
 try{
  const key='ioz231:version-reload:'+build, last=Number(sessionStorage.getItem(key)||0);
  if(Date.now()-last<30000)return false;
  sessionStorage.setItem(key,String(Date.now()));
 }catch{}
 saveSelectedDate();$('refreshStatus').textContent='Доступна новая версия приложения';
 const url=new URL(window.location.href);url.searchParams.set('v',String(Date.now()));
 window.location.replace(url.href);return true;
}
function checkForUpdate(){
 if(refreshBusy||document.hidden)return Promise.resolve(false);
 if(versionFlight)return versionFlight;
 versionFlight=hasNewInterface().then(reloadForBuild).finally(()=>{versionFlight=null});
 return versionFlight;
}
async function startRefresh(showRing=true,checkInterface=false){
 if(refreshBusy)return;
 refreshBusy=true;releasePull(false);clearTimeout(refreshCollapseTimer);
 const began=performance.now();
 if(showRing){
  refreshIndicator.classList.remove('is-tracking','is-finishing');
  refreshIndicator.classList.add('is-loading');
  setRefreshProgress(1);setRefreshSpace(REFRESH_HOLD,true);
 }else resetPull(false);
 try{
  const versionCheck=checkInterface?hasNewInterface():Promise.resolve(false);
  const ok=await load();
  const newInterface=await versionCheck;
  if(reloadForBuild(newInterface))return;
  if(showRing){
   if(!reducedMotion())await waitRefresh(Math.max(0,300-(performance.now()-began)));
   refreshIndicator.classList.remove('is-loading');
   refreshIndicator.classList.add('is-finishing');
   // No success mark, no artificial completion or visible status label.
   if(ok)setRefreshProgress(1);
   if(!reducedMotion())await waitRefresh(90);
  }
 }finally{
  resetPull(true);refreshBusy=false;
 }
}
function canPull(target){
 if(document.querySelector('.m5-dialog[open]')||target.closest('.m5-dialog'))return false;
 return window.scrollY<=1&&!target.closest('input,textarea,select,[contenteditable],#days,#monthScroll,#calendarSubjectStrip,#calendarSubjectToggle,#monthToggle');
}
// Only attach a non-passive move listener for an eligible gesture at the top.
function releasePull(restore=true){
 const gesture=pullGesture;pullGesture=null;
 document.removeEventListener('touchmove',onPullMove);
 if(restore&&gesture?.active)resetPull();
 return gesture;
}
function onPullMove(event){
 if(!pullGesture||refreshBusy){releasePull();return}
 if(event.touches.length!==1){releasePull();return}
 const t=event.touches[0],dx=t.clientX-pullGesture.x,dy=t.clientY-pullGesture.y;
 // Upward motion or actual page scrolling must never be captured.
 if(window.scrollY>1||dy<0||(Math.abs(dx)>12&&Math.abs(dx)>=Math.abs(dy))){releasePull();return}
 if(!pullGesture.active){
  if(Math.abs(dx)>12&&Math.abs(dx)>=dy){releasePull();return}
  if(dy<10||dy<Math.abs(dx)*1.25)return;
  if(!event.cancelable){releasePull();return}
  pullGesture.active=true;clearTimeout(refreshCollapseTimer);
  refreshIndicator.classList.remove('is-finishing');refreshIndicator.classList.add('is-tracking');
 }
 if(!event.cancelable){releasePull();return}
 event.preventDefault();
 const distance=Math.max(0,dy),p=Math.min(1,distance/REFRESH_THRESHOLD);
 pullGesture.distance=distance;setRefreshProgress(p);
 const offset=distance<=REFRESH_THRESHOLD?distance*.60:48+Math.min(12,(distance-REFRESH_THRESHOLD)*.12);
 setRefreshSpace(reducedMotion()?(distance>12?REFRESH_HOLD:0):offset,false);
}
document.addEventListener('touchstart',event=>{
 releasePull();
 pullSuppressUntil=0;
 if(refreshBusy||event.touches.length!==1)return;
 if(!canPull(event.target))return;
 const t=event.touches[0];pullGesture={x:t.clientX,y:t.clientY,active:false,distance:0};
 document.addEventListener('touchmove',onPullMove,{passive:false});
},{passive:true});
document.addEventListener('touchend',event=>{
 if(!pullGesture)return;
 if(event.touches.length){releasePull();return}
 const g=releasePull(false);if(!g?.active)return;
 pullSuppressUntil=Date.now()+350;
 if(g.distance>=REFRESH_THRESHOLD)startRefresh(true,true);else resetPull();
},{passive:true});
document.addEventListener('touchcancel',()=>releasePull(),{passive:true});
window.addEventListener('scroll',()=>{if(pullGesture&&window.scrollY>1)releasePull()},{passive:true});
window.addEventListener('pagehide',()=>releasePull());
document.addEventListener('visibilitychange',()=>{if(document.hidden)releasePull()});
document.addEventListener('click',event=>{
 if(event.detail!==0&&Date.now()<pullSuppressUntil){event.preventDefault();event.stopPropagation()}
},true);

 return {startRefresh, checkForUpdate, isBusy:()=>refreshBusy};
}

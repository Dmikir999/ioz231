import { daysFrom } from './domain.mjs';
import { reducedMotion, weekSettleDuration } from './motion.mjs';
export function bindCalendarGestures({ $, getState, setMonthExpanded, navigateMonth, findMonthPanel, navigateWeek, clearWeekMotion, clearSelectionMotion, trackWeekDrag, settleWeekPair, getWeekPreview }){
const monthButton=$('monthToggle');
let foldGesture=null,foldSuppressUntil=0;
 monthButton.onclick=e=>{if(e.detail!==0&&Date.now()<foldSuppressUntil){e.preventDefault();return}setMonthExpanded(!getState().expanded)};
 monthButton.addEventListener('pointerdown',e=>{
  if(!e.isPrimary||e.button!==0)return;
  foldSuppressUntil=0;foldGesture={id:e.pointerId,x:e.clientX,y:e.clientY};
  monthButton.setPointerCapture?.(e.pointerId);
 });
 monthButton.addEventListener('pointerup',e=>{
  const g=foldGesture;foldGesture=null;if(!g||g.id!==e.pointerId)return;
  const dx=e.clientX-g.x,dy=e.clientY-g.y;
  if(Math.abs(dy)>=24&&Math.abs(dy)>Math.abs(dx)*1.25){foldSuppressUntil=Date.now()+400;setMonthExpanded(dy>0)}
  else if(Math.hypot(dx,dy)>12)foldSuppressUntil=Date.now()+400;
 });
 for(const ev of ['pointercancel','lostpointercapture'])monthButton.addEventListener(ev,()=>{foldGesture=null});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&getState().expanded&&!document.querySelector('dialog[open]')){setMonthExpanded(false);monthButton.focus()}});
// A horizontal swipe changes one month; a vertical swipe scrolls the detailed timetable.
for(const root of [$('monthScroll'),$('monthOverview')]){
 let touch=null,suppress=0;
 root.addEventListener('touchstart',e=>{
  touch=getState().expanded&&e.touches.length===1?{x:e.touches[0].clientX,y:e.touches[0].clientY,axis:null}:null;
  suppress=0;
 },{passive:true});
 root.addEventListener('touchmove',e=>{
  if(!touch)return;
  if(e.touches.length!==1){touch=null;return}
  const dx=e.touches[0].clientX-touch.x,dy=e.touches[0].clientY-touch.y;
  if(!touch.axis){
   if(Math.abs(dy)>12&&Math.abs(dy)>=Math.abs(dx))touch.axis='vertical';
   else if(Math.abs(dx)>12&&Math.abs(dx)>Math.abs(dy)*1.5)touch.axis='horizontal';
  }
  if(touch.axis==='horizontal'&&e.cancelable)e.preventDefault();
 },{passive:false});
 root.addEventListener('touchend',e=>{
  const p=touch;touch=null;if(!p||!getState().expanded||e.changedTouches.length!==1)return;
  const t=e.changedTouches[0],dx=t.clientX-p.x,dy=t.clientY-p.y;
  if(p.axis==='horizontal'){suppress=Date.now()+350;if(Math.abs(dx)>45&&Math.abs(dx)>Math.abs(dy)*1.5)navigateMonth(dx<0?1:-1)}
 },{passive:true});
 root.addEventListener('touchcancel',()=>{touch=null},{passive:true});
 root.addEventListener('click',e=>{if(e.detail!==0&&Date.now()<suppress){e.preventDefault();e.stopPropagation()}},true);
}
function calendarKeydown(e){
 if(getState().expanded&&(e.key==='PageUp'||e.key==='PageDown')){
  e.preventDefault();navigateMonth(e.key==='PageUp'?-1:1);
  const region=getState().detailed?$('monthOverview'):findMonthPanel(getState().viewMonth);
  (region?.querySelector('.day.active')||region?.querySelector('.day:not(.outside)'))?.focus({preventScroll:true});return;
 }
 const current=e.target.closest('[data-date]');
 if(!current)return;
 const offsets={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7};
 if(!Object.hasOwn(offsets,e.key))return;
 const target=daysFrom(current.dataset.date,offsets[e.key]);
 const region=getState().detailed?$('monthOverview'):getState().expanded?$('monthScroll'):$('days');
 const matches=[...region.querySelectorAll('[data-date="'+target+'"]')];
 const next=matches.find(el=>!el.classList.contains('outside'))||matches[0];
 if(next){e.preventDefault();next.focus({preventScroll:!getState().expanded})}
}
$('days').addEventListener('keydown',calendarKeydown);
$('monthScroll').addEventListener('keydown',calendarKeydown);
$('monthOverview').addEventListener('keydown',calendarKeydown);
const weekRoot=()=>$(getState().detailed?'monthOverview':'days');
let swipe=null,suppressTapUntil=0,weekDragFrame=0;
function stopWeekDragFrame(){if(weekDragFrame)cancelAnimationFrame(weekDragFrame);weekDragFrame=0}
function dragWeek(dx){
 const width=weekRoot().clientWidth;
 return Math.sign(dx)*Math.min(Math.abs(dx),width);
}
function endWeekDrag(commit=false,dx=0){
 const current=swipe;swipe=null;stopWeekDragFrame();
 if(!current||current.axis!=='horizontal')return;
 // Continue from the last position drawn on screen, not an unpainted touch event.
 const offset=current.paintedOffset||0;
 suppressTapUntil=Date.now()+350;
 if(commit)navigateWeek(dx<0?1:-1,offset,current.velocity||0);
 else if(offset&&getWeekPreview()){
   const weekPreview=getWeekPreview();
  const shift=Number(weekPreview.dataset.direction)*weekRoot().clientWidth;
  settleWeekPair(offset,0,offset+shift,shift,Math.min(200,weekSettleDuration(offset,weekRoot().clientWidth,current.velocity||0)),current.velocity||0);
 }else clearWeekMotion();
}
for(const root of [$('days'),$('monthOverview')]){
root.addEventListener('touchstart',e=>{
 if(getState().expanded)return;
 if(swipe)endWeekDrag();suppressTapUntil=0;
 swipe=e.touches.length===1?{x:e.touches[0].clientX,y:e.touches[0].clientY,axis:null,offset:0,paintedOffset:0,lastX:e.touches[0].clientX,lastTime:performance.now(),velocity:0}:null;
},{passive:true});
root.addEventListener('touchmove',e=>{
 if(!swipe)return;
 if(e.touches.length!==1){endWeekDrag();swipe=null;return}
 const dx=e.touches[0].clientX-swipe.x,dy=e.touches[0].clientY-swipe.y,now=performance.now();
  const elapsed=now-swipe.lastTime;if(elapsed>0){swipe.velocity=.55*swipe.velocity+.45*(e.touches[0].clientX-swipe.lastX)/elapsed;swipe.lastX=e.touches[0].clientX;swipe.lastTime=now;}
 if(!swipe.axis){
  if(Math.abs(dy)>12&&Math.abs(dy)>=Math.abs(dx))swipe.axis='vertical';
  else if(Math.abs(dx)>12&&Math.abs(dx)>Math.abs(dy)*1.5){swipe.axis='horizontal';clearWeekMotion();clearSelectionMotion()}
 }
 if(swipe.axis==='horizontal'){
  // Claim only a horizontal gesture; vertical page scrolling remains native.
  if(!e.cancelable){endWeekDrag();return}
  e.preventDefault();
  if(!reducedMotion()){
   swipe.offset=dragWeek(dx);
   if(!weekDragFrame)weekDragFrame=requestAnimationFrame(()=>{weekDragFrame=0;if(swipe?.axis==='horizontal'){trackWeekDrag(swipe.offset);swipe.paintedOffset=swipe.offset}});
  }
 }
},{passive:false});
root.addEventListener('touchend',e=>{
 if(getState().expanded)return;
 if(!swipe||e.changedTouches.length!==1){endWeekDrag();swipe=null;return}
 const t=e.changedTouches[0],dx=t.clientX-swipe.x,dy=t.clientY-swipe.y;
 if(performance.now()-swipe.lastTime>100)swipe.velocity=0;
  const commit=swipe.axis==='horizontal'&&Math.abs(dx)>Math.abs(dy)*1.5&&(Math.abs(dx)>45||(Math.abs(dx)>25&&Math.sign(dx)*swipe.velocity>.45));
 endWeekDrag(commit,dx);swipe=null;
},{passive:true});
root.addEventListener('touchcancel',()=>{endWeekDrag();swipe=null},{passive:true});
root.addEventListener('click',e=>{if(e.detail!==0&&Date.now()<suppressTapUntil){e.preventDefault();e.stopPropagation()}},true);
}

}

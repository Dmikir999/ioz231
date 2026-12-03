import { weekNavigationTarget, monday, daysFrom } from './domain.mjs';
export const MOTION={press:100,selection:240,week:250,open:270,close:240,month:260,lessons:220,lessonResize:240,ease:'cubic-bezier(.22,.72,.25,1)'};
const EASE_FROM_DRAG='cubic-bezier(.16,.76,.25,1)';
export const reducedMotion=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export function weekSettleDuration(distance,width,velocity=0){
 if(!width)return MOTION.week;
 return Math.round(Math.max(150,Math.min(290,175+110*Math.min(1,Math.abs(distance)/width)-40*Math.min(2,Math.abs(velocity)))));
}

export function createMotion({ $, getState, calendarDateSet, makeDateButton, findMonthPanel, monthViewportInset, renderDetailedPreview }){
const weekRoot=()=>$(getState().detailed?'monthOverview':'days');
let selectionMotion=null,weekMotion=null,weekPreview=null,weekPreviewMotion=null,lessonHeightMotion=null,calendarFold=null;
const selectionRoot=()=>$(getState().detailed?'monthOverview':getState().expanded?'monthScroll':'days');
function clearSelectionMotion(){
 const current=selectionMotion;selectionMotion=null;
 if(!current)return;
 for(const animation of current.animations)animation.cancel();
 current.layer?.remove();
 current.target.classList.remove('selection-in-flight');
}
function captureSelection(){
 if(reducedMotion())return null;
 const root=selectionRoot(),number=root.querySelector('.day.active strong');
 if(!number)return null;
 const layer=selectionMotion?.layer;
 const from=layer?.isConnected&&root.contains(layer)?layer:number;
 const rect=from.getBoundingClientRect(),bounds=root.getBoundingClientRect();
 if(!rect.width||!rect.height||rect.bottom<=bounds.top||rect.top>=bounds.bottom||rect.right<=bounds.left||rect.left>=bounds.right)return null;
 return {root,rect,color:getComputedStyle(from).backgroundColor,number};
}
function animateSelection(previous){
 clearSelectionMotion();
 if(reducedMotion())return;
 const root=selectionRoot(),number=root.querySelector('.day.active strong');
 if(!number||typeof number.animate!=='function')return;
 const to=number.getBoundingClientRect(),bounds=root.getBoundingClientRect();
 if(!to.width||!to.height)return;
 const dx=previous?previous.rect.left+previous.rect.width/2-to.left-to.width/2:0;
 const dy=previous?previous.rect.top+previous.rect.height/2-to.top-to.height/2:0;
 const slide=previous?.root===root&&Math.abs(dy)<8&&Math.abs(dx)>2&&Math.abs(dx)<=Math.max(100,to.width*2.15)&&to.bottom>bounds.top&&to.top<bounds.bottom;
 const state={target:number,layer:null,animations:[]};
 selectionMotion=state;
 const options={duration:MOTION.selection,easing:MOTION.ease,fill:'both'};
 const run=(el,frames,opts=options)=>{const a=el.animate(frames,opts);a.id='calendar-selection';state.animations.push(a);return a};
 let primary;
 if(slide){
  const color=getComputedStyle(number).backgroundColor;
  const layer=document.createElement('span');layer.className='calendar-selection-glider';
  layer.setAttribute('aria-hidden','true');
  Object.assign(layer.style,{left:(to.left-bounds.left+root.scrollLeft-root.clientLeft)+'px',top:(to.top-bounds.top+root.scrollTop-root.clientTop)+'px',width:to.width+'px',height:to.height+'px',backgroundColor:color});
  root.append(layer);state.layer=layer;number.classList.add('selection-in-flight');
  const ratio=previous.rect.width/to.width;
  primary=run(layer,[{transform:'translate3d('+dx+'px,'+dy+'px,0) scale('+ratio+')',backgroundColor:previous.color},{transform:'translate3d(0,0,0) scale(1)',backgroundColor:color}]);
  const ink=getComputedStyle(root).getPropertyValue(number.closest('.today')?'--red':'--ink').trim()||'#1c1c1e';
  run(number,[{webkitTextFillColor:ink,offset:0},{webkitTextFillColor:ink,offset:.34},{webkitTextFillColor:'#fff',offset:.76},{webkitTextFillColor:'#fff',offset:1}]);
  if(previous.number.isConnected&&root.contains(previous.number)&&previous.number!==number){
   const oldInk=getComputedStyle(previous.number).color;
   run(previous.number,[{webkitTextFillColor:'#fff',offset:0},{webkitTextFillColor:oldInk,offset:.5},{webkitTextFillColor:oldInk,offset:1}]);
  }
 }else{
  primary=run(number,[{transform:'scale(.84)',opacity:.78},{transform:'scale(1.035)',opacity:1,offset:.72},{transform:'scale(1)',opacity:1}]);
 }
 primary.onfinish=()=>{if(selectionMotion===state)clearSelectionMotion()};
 primary.oncancel=()=>{if(selectionMotion===state)clearSelectionMotion()};
}
function clearWeekMotion(){
 const days=$('days');if(weekMotion){const a=weekMotion;weekMotion=null;a.cancel()}
 if(weekPreviewMotion){weekPreviewMotion.cancel();weekPreviewMotion=null}
 if(weekPreview){weekPreview.remove();weekPreview=null}
 days.style.transform='';$('monthOverview').style.transform='';$('calendarBody').classList.remove('is-week-moving');
}
function weekTranslate(x){return 'translate3d('+x+'px,0,0)'}
function buildWeekPreview(delta,copyCurrent=false){
 if(weekPreview)weekPreview.remove();
 const days=weekRoot(),row=document.createElement('div');
 row.className=getState().detailed?'overview-week-preview':'days week-swipe-preview';if(getState().detailed)row.dataset.scale='week';row.dataset.direction=String(delta);
 row.setAttribute('aria-hidden','true');row.setAttribute('inert','');
 row.style.position='absolute';row.style.left=days.offsetLeft+'px';row.style.top=days.offsetTop+'px';row.style.width=days.clientWidth+'px';row.style.margin='0';
 if(getState().detailed){if(copyCurrent){for(const node of days.children)row.append(node.cloneNode(true))}else renderDetailedPreview(row,weekNavigationTarget(getState().selected,delta));}
 else if(copyCurrent){
  for(const button of days.querySelectorAll('.day')){const clone=button.cloneNode(true);clone.tabIndex=-1;row.append(clone)}
 }else{
  const target=weekNavigationTarget(getState().selected,delta),start=monday(target),dateSet=calendarDateSet();
  for(let i=0;i<7;i++){
   const dt=daysFrom(start,i),button=makeDateButton(dt,dateSet);
   button.classList.toggle('active',dt===target);button.setAttribute('aria-pressed',String(dt===target));button.tabIndex=-1;row.append(button);
  }
 }
 $('calendarBody').append(row);weekPreview=row;return row;
}
function trackWeekDrag(offset){
 clearSelectionMotion();
 const days=weekRoot(),width=days.clientWidth,delta=offset<0?1:-1;
 $('calendarBody').classList.add('is-week-moving');
 if(!weekPreview||weekPreview.dataset.direction!==String(delta))buildWeekPreview(delta);
 days.style.transform=weekTranslate(offset);
 weekPreview.style.transform=weekTranslate(offset+delta*width);
}
function settleWeekPair(from,to,previewFrom,previewTo,duration,velocity=0){
 const days=weekRoot(),preview=weekPreview;
 if(reducedMotion()||typeof days.animate!=='function'||!preview){clearWeekMotion();return}
 $('calendarBody').classList.add('is-week-moving');
 const easing=Math.sign(to-from)*velocity>.35?EASE_FROM_DRAG:MOTION.ease;
 const options={duration,easing,fill:'both'};
 const a=days.animate([{transform:weekTranslate(from)},{transform:weekTranslate(to)}],options);
 weekPreviewMotion=preview.animate([{transform:weekTranslate(previewFrom)},{transform:weekTranslate(previewTo)}],options);
 a.id='calendar-week-settle';weekPreviewMotion.id='calendar-week-settle';weekMotion=a;
 a.onfinish=()=>{if(weekMotion===a)clearWeekMotion()};
}
function cancelCalendarAnimations(){
 clearCalendarFold();clearWeekMotion();clearSelectionMotion();
 const body=$('calendarBody');
 for(const target of [body,$('monthOverview')]){
  for(const a of target.getAnimations?.()||[])if(a.id==='calendar-height'||a.id==='calendar-detail-enter')a.cancel();
 }
}
function animateWeekFrom(offset,duration=MOTION.week){
 const days=weekRoot();clearWeekMotion();
 if(reducedMotion()||typeof days.animate!=='function'||Math.abs(offset)<1)return;
 $('calendarBody').classList.add('is-week-moving');
 const a=days.animate([{transform:'translateX('+offset+'px)'},{transform:'translateX(0)'}],{duration,easing:MOTION.ease});weekMotion=a;
 a.onfinish=()=>{if(weekMotion===a){weekMotion=null;$('calendarBody').classList.remove('is-week-moving')}};
}
function animateCalendar(direction,oldHeight,travel=32){
 const body=$('calendarBody');
 if(typeof body.animate!=='function'||reducedMotion())return;
 const end=body.getBoundingClientRect().height;
 if(Number.isFinite(oldHeight)&&Math.abs(end-oldHeight)>1){
  const a=body.animate([{height:oldHeight+'px',overflow:'hidden'},{height:end+'px',overflow:'hidden'}],{duration:end>oldHeight?MOTION.open:MOTION.close,easing:MOTION.ease});a.id='calendar-height';
 }
 if(!direction&&getState().detailed&&Math.abs(end-oldHeight)>1){
  const overview=$('monthOverview');
  const a=overview.animate([{opacity:.84},{opacity:1}],{duration:160,easing:MOTION.ease});
  a.id='calendar-detail-enter';
 }
 if(direction)animateWeekFrom(direction*travel);
}
function clearCalendarFold(){
 if(!calendarFold)return;
 const fold=calendarFold;calendarFold=null;
 clearTimeout(fold.timer);
 for(const animation of fold.animations)animation.cancel();
 fold.layer.remove();fold.restore?.();$('calendarBody').classList.remove('is-folding');
}
function captureMonthFold(dt){
 const body=$('calendarBody'),viewport=$('monthViewport'),scroller=$('monthScroll');
 if(reducedMotion()||typeof body.animate!=='function'||viewport.hidden)return null;
 const bounds=scroller.getBoundingClientRect(),chosen=scroller.querySelector('[data-date="'+dt+'"]'),row=chosen?.closest('.month-week-row');
 const positions=new Map();
 if(row){
  const rowRect=row.getBoundingClientRect();
  if(rowRect.bottom>bounds.top&&rowRect.top<bounds.bottom){
   for(const button of row.querySelectorAll('[data-date]')){
    const rect=button.querySelector('strong').getBoundingClientRect(),dot=button.querySelector('i').getBoundingClientRect();
    positions.set(button.dataset.date,{rect,dot});
   }
  }
 }
 const clone=viewport.cloneNode(false),copyScroller=scroller.cloneNode(false);
 for(const panel of scroller.children){const rect=panel.getBoundingClientRect();if(rect.bottom<=bounds.top||rect.top>=bounds.bottom)continue;const copy=panel.cloneNode(true);Object.assign(copy.style,{position:'absolute',top:(rect.top-bounds.top)+'px',left:(rect.left-bounds.left)+'px',width:rect.width+'px',margin:0});copyScroller.append(copy)}
 clone.append(copyScroller);
 clone.removeAttribute('id');clone.setAttribute('aria-hidden','true');clone.setAttribute('inert','');
 copyScroller.removeAttribute('id');
 for(const el of clone.querySelectorAll('[id]'))el.removeAttribute('id');
 for(const el of clone.querySelectorAll('button,[tabindex]'))el.setAttribute('tabindex','-1');
 if(positions.size){
  const copyRow=copyScroller.querySelector('[data-date="'+dt+'"]')?.closest('.month-week-row');
  if(copyRow)copyRow.style.visibility='hidden';
 }
 copyScroller.style.height=bounds.height+'px';copyScroller.style.maxHeight='none';copyScroller.style.boxSizing='border-box';
 const layer=document.createElement('div');layer.className='calendar-fold-layer';layer.style.height=viewport.getBoundingClientRect().height+'px';layer.setAttribute('aria-hidden','true');layer.setAttribute('inert','');layer.append(clone);
 return {layer,copyScroller,scrollTop:0,positions,animations:[],timer:0};
}
function playMonthFold(fold,oldHeight,lessonsChanged,oldLessonHeight){
 const body=$('calendarBody'),week=$('days'),duration=MOTION.close,easing=MOTION.ease;
 clearCalendarFold();
 const endHeight=body.getBoundingClientRect().height;
 body.append(fold.layer);fold.copyScroller.scrollTop=fold.scrollTop;body.classList.add('is-folding');
 calendarFold=fold;
 const run=(el,frames,options)=>{const a=el.animate(frames,options);fold.animations.push(a);return a};
 const travel={duration,easing,fill:'both'};
 // The old calendar stays visible while its non-selected rows fade away.
 run(fold.layer,[{opacity:1},{opacity:0}],{duration:180,easing:'ease-out',fill:'both'});
 for(const button of week.querySelectorAll('[data-date]')){
  const number=button.querySelector('strong'),dot=button.querySelector('i'),label=button.querySelector('span'),from=fold.positions.get(button.dataset.date);
  if(label)run(label,[{opacity:0},{opacity:1}],{duration:150,delay:65,easing:'ease-out',fill:'both'});
  if(from){
   const to=number.getBoundingClientRect(),toDot=dot.getBoundingClientRect();
   const dx=from.rect.left+from.rect.width/2-to.left-to.width/2,dy=from.rect.top+from.rect.height/2-to.top-to.height/2;
   const scale=to.width?from.rect.width/to.width:1;
   run(number,[{transform:'translate3d('+dx+'px,'+dy+'px,0) scale('+scale+')'},{transform:'translate3d(0,0,0) scale(1)'}],travel);
   run(dot,[{transform:'translate('+(from.dot.left-toDot.left)+'px,'+(from.dot.top-toDot.top)+'px)'},{transform:'translate(0,0)'}],travel);
  }else{
   run(number,[{opacity:0,transform:'translateY(5px)'},{opacity:1,transform:'translateY(0)'}],{duration:160,delay:65,easing,fill:'both'});
   run(dot,[{opacity:0},{opacity:1}],{duration:160,delay:65,easing,fill:'both'});
  }
 }
 const heightAnimation=run(body,[{height:oldHeight+'px',overflow:'hidden'},{height:endHeight+'px',overflow:'hidden'}],travel);
 heightAnimation.id='calendar-height';
 if(lessonsChanged&&typeof $('lessons').animate==='function'){
  cancelLessonMotion();
  animateLessons(oldLessonHeight);
 }
 heightAnimation.onfinish=()=>{if(calendarFold===fold)clearCalendarFold()};
 fold.timer=setTimeout(()=>{if(calendarFold===fold)clearCalendarFold()},duration+80);
}
function prepareCalendarAnimation(){const height=$('calendarBody').getBoundingClientRect().height;cancelCalendarAnimations();return height}
function cancelLessonMotion(){
 const current=lessonHeightMotion;lessonHeightMotion=null;current?.cancel();
 $('lessonViewport').classList.remove('is-resizing');
 for(const a of $('lessons').getAnimations?.()||[])if(a.id==='lesson-change')a.cancel();
}
function measureLessonHeight(){return $('lessonViewport').getBoundingClientRect().height}
function animateLessons(oldHeight){
 const list=$('lessons'),viewport=$('lessonViewport');
 cancelLessonMotion();
 if(reducedMotion()||typeof list.animate!=='function')return;
 const endHeight=viewport.getBoundingClientRect().height;
 const a=list.animate([{opacity:.55,transform:'translate3d(0,7px,0)'},{opacity:1,transform:'translate3d(0,0,0)'}],{duration:MOTION.lessons,easing:MOTION.ease});a.id='lesson-change';
 if(!Number.isFinite(oldHeight)||oldHeight<=0||Math.abs(endHeight-oldHeight)<3)return;
 viewport.classList.add('is-resizing');
 const height=viewport.animate([{height:oldHeight+'px'},{height:endHeight+'px'}],{duration:MOTION.lessonResize,easing:MOTION.ease});
 height.id='lesson-height';
 lessonHeightMotion=height;
 const finish=()=>{if(lessonHeightMotion===height){lessonHeightMotion=null;viewport.classList.remove('is-resizing')}};
 height.onfinish=finish;height.oncancel=finish;
}
function captureWeekOpen(){
 const week=$('days'),body=$('calendarBody');
 if(reducedMotion()||typeof week.animate!=='function')return null;
 const bounds=body.getBoundingClientRect(),r=week.getBoundingClientRect(),clone=week.cloneNode(true);
 clone.removeAttribute('id');clone.setAttribute('aria-hidden','true');clone.setAttribute('inert','');
 clone.querySelectorAll('button').forEach(el=>el.tabIndex=-1);
 const layer=document.createElement('div');layer.className='calendar-open-layer';layer.setAttribute('aria-hidden','true');layer.setAttribute('inert','');
 Object.assign(clone.style,{position:'absolute',left:(r.left-bounds.left)+'px',top:(r.top-bounds.top)+'px',width:r.width+'px',margin:0});
 layer.append(clone);return {layer,clone,animations:[],timer:0};
}
function playMonthOpen(fold,oldHeight){
 const body=$('calendarBody'),viewport=$('monthViewport'),scroller=$('monthScroll');
 const chosen=findMonthPanel(getState().viewMonth)?.querySelector('[data-date="'+getState().selected+'"]'),row=chosen?.closest('.month-week-row');
 if(!row){animateCalendar(0,oldHeight);return}
 const bounds=scroller.getBoundingClientRect(),rr=row.getBoundingClientRect();
 const topInset=monthViewportInset(),bottomInset=parseFloat(getComputedStyle(scroller).scrollPaddingBottom)||0;
 if(rr.bottom>bounds.bottom-bottomInset||rr.top<bounds.top+topInset)scroller.scrollTop+=rr.top-bounds.top-topInset;
 const endHeight=body.getBoundingClientRect().height,duration=MOTION.open,options={duration,easing:MOTION.ease,fill:'both'};
 body.append(fold.layer);calendarFold=fold;
 fold.restore=()=>{row.style.visibility='';viewport.style.pointerEvents=''};
 viewport.style.pointerEvents='none';
 const run=(el,frames,opts)=>{const a=el.animate(frames,opts);fold.animations.push(a);return a};
 const targets=Array.from(row.querySelectorAll('[data-date]'));
 for(const button of fold.clone.querySelectorAll('[data-date]')){
  const target=targets.find(el=>el.dataset.date===button.dataset.date),label=button.querySelector('span');
  if(label)run(label,[{opacity:1},{opacity:0}],{duration:120,easing:'ease-out',fill:'both'});
  if(!target){run(button,[{opacity:1},{opacity:0}],{duration:160,easing:'ease-out',fill:'both'});continue}
  for(const selector of ['strong','i']){
   const el=button.querySelector(selector),dest=target.querySelector(selector),a=el.getBoundingClientRect(),z=dest.getBoundingClientRect();
   const dx=z.left+z.width/2-a.left-a.width/2,dy=z.top+z.height/2-a.top-a.height/2,scale=a.width?z.width/a.width:1;
   run(el,[{transform:'translate3d(0,0,0) scale(1)'},{transform:'translate3d('+dx+'px,'+dy+'px,0) scale('+scale+')'}],options);
  }
 }
 row.style.visibility='hidden';
 run(viewport,[{opacity:.22},{opacity:1}],{duration:185,easing:MOTION.ease,fill:'both'});
 const height=run(body,[{height:oldHeight+'px',overflow:'hidden'},{height:endHeight+'px',overflow:'hidden'}],options);height.id='calendar-height';
 height.onfinish=()=>{if(calendarFold===fold)clearCalendarFold()};
 fold.timer=setTimeout(()=>{if(calendarFold===fold)clearCalendarFold()},duration+80);
}

 return { clearSelectionMotion, captureSelection, animateSelection, clearWeekMotion, buildWeekPreview, trackWeekDrag, settleWeekPair, cancelCalendarAnimations, animateCalendar, captureMonthFold, playMonthFold, prepareCalendarAnimation, cancelLessonMotion, measureLessonHeight, animateLessons, captureWeekOpen, playMonthOpen, getWeekPreview:()=>weekPreview };
}

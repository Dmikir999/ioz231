import { createDayButtons } from './calendar-days.mjs';
import { nativePicker } from './native-picker.mjs';
import { createScheduleLoader } from './schedule-loader.mjs';
import { createSubjectFilter, subjectShortNames } from './subject-filter.mjs';
import { renderMonthOverview } from './month-overview.mjs';
import { createMotion, MOTION, reducedMotion, weekSettleDuration } from './motion.mjs';
import { bindCalendarGestures } from './gestures.mjs';
import { createRefresh } from './refresh.mjs';
import { renderScheduleView } from './schedule-view.mjs';
import { todayMoscow, date, iso, daysFrom, monday, weekNavigationTarget, monthFmt, capitalize, calendarLabel, monthShift, buildCalendarCounts } from './domain.mjs';
import { readScheduleCache } from './data.mjs';

const $=id=>document.getElementById(id);
const selectedStorageKey='ioz231:selectedDate';
function readSavedDate(){
 try{const value=sessionStorage.getItem(selectedStorageKey);if(value&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&iso(date(value))===value)return value}catch{}
 return todayMoscow();
}
function saveSelectedDate(){try{sessionStorage.setItem(selectedStorageKey,selected)}catch{}}
let selected=readSavedDate(),schedule=null,expanded=false,viewMonth=selected.slice(0,7)+'-01',calendarSubject='';
let monthMode='short';
try{if(localStorage.getItem('ioz231:calendarMode')==='long')monthMode='long'}catch{}
const detailed=()=>monthMode==='long';
 const nativeView=nativePicker($('viewToggle'),'nativeViewPicker','Вид календаря',[['short','Компактный'],['long','Подробный']],value=>chooseMonthMode(value));
 const nativeSubject=nativePicker($('calendarSubjectToggle'),'nativeSubjectPicker','Фильтр по предметам',[['','Все предметы']],value=>chooseCalendarSubject(value));
 if(nativeView)nativeView.value=monthMode;
 if(nativeSubject)nativeSubject.addEventListener('pointerdown',()=>dismissSubjectHint(),{passive:true});

function setViewMenu(open,focus=false){if(open)setSubjectStripOpen(false);$('monthModes').hidden=!open;$('viewToggle').setAttribute('aria-expanded',String(open));if(focus)$('viewToggle').focus({preventScroll:true})}
$('viewToggle').onclick=()=>setViewMenu($('monthModes').hidden);
document.addEventListener('pointerdown',e=>{if(!e.target.closest('#viewPicker'))setViewMenu(false)},{passive:true});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('monthModes').hidden){e.preventDefault();e.stopImmediatePropagation();setViewMenu(false,true)}},true);
function updateCalendarControls(){
 $('viewToggle').setAttribute('aria-label','Вид календаря: '+(detailed()?'подробный':'компактный'));
 for(const el of $('viewToggle').querySelectorAll('[data-icon]'))el.hidden=el.dataset.icon!==monthMode;
 if(nativeView)nativeView.value=monthMode;
 $('monthModes').dataset.mode=monthMode;
 for(const b of $('monthModes').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.mode===monthMode));
 const label=calendarLabel(selected,expanded,viewMonth),labelEl=$('weekLabel');
 labelEl.textContent=label.text;labelEl.classList.toggle('range-label',label.range);
 labelEl.title=label.title||label.text;
 $('today').disabled=false;
 // Presentation only: distinguish a return action from an already-current calendar.
 const currentDate=todayMoscow();
 $('today').dataset.returnNeeded=String(selected!==currentDate||(expanded&&viewMonth!==currentDate.slice(0,7)+'-01'));
 $('monthToggle').setAttribute('aria-expanded',String(expanded));
 $('monthToggle').setAttribute('aria-label',label.text+'. '+(expanded?'Свернуть календарь месяца':'Раскрыть календарь месяца'));

 $('prev').hidden=expanded;$('next').hidden=expanded;
 $('monthPrev').hidden=true;$('monthNext').hidden=true;
}

const subjectFilter=createSubjectFilter({
 $, nativeSubject, getSchedule:()=>schedule, getSubject:()=>calendarSubject,
 setSubject:value=>{calendarSubject=value}, onOpen:()=>setViewMenu(false),
 onSelectionChange:()=>{
  const oldHeight=measureLessonHeight(),changed=render();
  if(changed)animateLessons(oldHeight);
 },
});
function chooseCalendarSubject(value){subjectFilter.chooseCalendarSubject(value)}
function setSubjectStripOpen(open){subjectFilter.setSubjectStripOpen(open)}
function dismissSubjectHint(){subjectFilter.dismissSubjectHint()}
const { refreshCalendarSubject, syncSubjectHint }=subjectFilter;
const { makeDateButton, updateDateButton } = createDayButtons({
 getSelected:()=>selected, getSubject:()=>calendarSubject, selectDate,
});
function calendarDateSet(){return buildCalendarCounts(schedule?.entries||[],calendarSubject)}
function makeMonthPanel(month,dateSet){
 const panel=document.createElement('section');panel.className='month-panel';panel.dataset.month=month;
 const shown=date(month),name=capitalize(monthFmt.format(shown))+' '+shown.getUTCFullYear();
 const title=document.createElement('h3');title.className='month-panel-title';title.textContent=name;panel.append(title);
 const grid=document.createElement('div');grid.className='days month-view';grid.setAttribute('role','group');grid.setAttribute('aria-label',name);
 for(const name of ['Пн','Вт','Ср','Чт','Пт','Сб','Вс']){const el=document.createElement('span');el.className='month-weekday';el.textContent=name;grid.append(el)}
 const start=monday(month),total=Math.ceil(((shown.getUTCDay()+6)%7+new Date(Date.UTC(shown.getUTCFullYear(),shown.getUTCMonth()+1,0)).getUTCDate())/7)*7;
 let row;
 for(let i=0;i<total;i++){
  if(i%7===0){row=document.createElement('div');row.className='month-week-row';grid.append(row)}
  const dt=daysFrom(start,i);let cell;
  if(dt.slice(0,7)!==month.slice(0,7)){
   cell=document.createElement('span');cell.className='month-blank';cell.setAttribute('aria-hidden','true');
  }else cell=makeDateButton(dt,dateSet,month);
  row.append(cell);
 }
 panel.append(grid);return panel;
}
function monthOffset(panel){return panel.offsetTop}
function monthViewportInset(){return parseFloat(getComputedStyle($('monthScroll')).scrollPaddingTop)||0}
function findMonthPanel(month){return $('monthScroll').querySelector('[data-month="'+month+'"]')}
let monthMotion=0,monthScrollFrame=0,monthSettleTimer=0,monthTouching=false;
// One viewport mask; let native scrolling settle without a second snap.
function queueMonthSettle(){
 clearTimeout(monthSettleTimer);
 if(!expanded||monthTouching||monthMotion)return;
 monthSettleTimer=setTimeout(pruneMonths,200);
}
function pruneMonths(){
 if(!expanded||monthTouching||monthMotion)return;
 const scroller=$('monthScroll'),panels=Array.from(scroller.children);
 if(panels.length<=11)return;
 const current=panels.findIndex(p=>p.dataset.month===viewMonth);
 if(current<0)return;
 const first=Math.max(0,Math.min(current-5,panels.length-11)),last=first+11;
 if(panels.some((p,i)=>(i<first||i>=last)&&p.contains(document.activeElement)))return;
 const anchor=panels[current],before=anchor.offsetTop,scroll=scroller.scrollTop;
 panels.forEach((p,i)=>{if(i<first||i>=last)p.remove()});
 scroller.scrollTop=scroll+anchor.offsetTop-before;
}
function cancelMonthMotion(){
 if(monthMotion)cancelAnimationFrame(monthMotion);monthMotion=0;
 clearTimeout(monthSettleTimer);
}
function animateMonthScroll(target,duration){
 cancelMonthMotion();
 const scroller=$('monthScroll'),from=scroller.scrollTop,to=Math.max(0,Math.min(target,scroller.scrollHeight-scroller.clientHeight));
 if(!duration||reducedMotion()||Math.abs(to-from)<2){scroller.scrollTop=to;return}
 const start=performance.now();
 function step(now){
  const p=Math.min(1,(now-start)/duration),ease=1-Math.pow(1-p,3);
  scroller.scrollTop=from+(to-from)*ease;
  if(p<1&&expanded)monthMotion=requestAnimationFrame(step);
  else{monthMotion=0;syncMonthFromScroll();queueMonthSettle()}
 }
 monthMotion=requestAnimationFrame(step);
}
function scrollToMonth(month,animated=false){
 const panel=findMonthPanel(month);if(!panel)return;
 animateMonthScroll(monthOffset(panel)-monthViewportInset(),animated?MOTION.month:0);
}
function detailedMonthPanel(month){
 const panel=document.createElement('section');panel.dataset.month=month;panel.className='detailed-month-panel';
 const title=document.createElement('h3');title.className='month-panel-title';title.textContent=capitalize(monthFmt.format(date(month)))+' '+date(month).getUTCFullYear();
 const content=document.createElement('div');panel.append(title,content);updateDetailedPanel(panel);return panel;
}
function updateDetailedPanel(panel){renderMonthOverview(panel.lastElementChild,{month:panel.dataset.month,selected,schedule,calendarSubject,dateSet:calendarDateSet(),makeDateButton,updateDateButton,subjectShortNames})}
let detailedScrollFrame=0;
function detailedScrollTo(month){const root=$('monthOverview'),panel=[...root.children].find(p=>p.dataset.month===month);if(panel)root.scrollTop=panel.offsetTop-(parseFloat(getComputedStyle(root).scrollPaddingTop)||0)}
function renderDetailedMonths(){
 const root=$('monthOverview');
 if(root.dataset.multi!=='true'||![...root.children].some(p=>p.dataset.month===viewMonth)){
  root.dataset.multi='true';root.dataset.fingerprint='';root.replaceChildren(...Array.from({length:5},(_,i)=>detailedMonthPanel(monthShift(viewMonth,i-2))));detailedScrollTo(viewMonth);
 }else{
  const anchor=[...root.children].find(p=>p.dataset.month===viewMonth),before=anchor?.offsetTop||0,top=root.scrollTop;
  for(const p of root.children)updateDetailedPanel(p);
  if(anchor)root.scrollTop=top+anchor.offsetTop-before;
 }
}
function syncDetailedMonths(){
 if(!expanded||!detailed())return;
 const root=$('monthOverview');if(root.dataset.multi!=='true'||!root.children.length)return;
 if(root.scrollTop<140){const anchor=root.firstElementChild,top=root.scrollTop,before=anchor.offsetTop;root.prepend(...Array.from({length:3},(_,i)=>detailedMonthPanel(monthShift(anchor.dataset.month,i-3))));root.scrollTop=top+anchor.offsetTop-before}
 if(root.scrollHeight-root.scrollTop-root.clientHeight<180){const last=root.lastElementChild.dataset.month;root.append(...Array.from({length:3},(_,i)=>detailedMonthPanel(monthShift(last,i+1))))}
 const top=root.scrollTop+(parseFloat(getComputedStyle(root).scrollPaddingTop)||0)+3;
 let visible=root.firstElementChild;for(const p of root.children){if(p.offsetTop>top)break;visible=p}
 if(visible.dataset.month!==viewMonth){viewMonth=visible.dataset.month;updateCalendarControls()}
}
$('monthOverview').addEventListener('scroll',()=>{if(!expanded||!detailed()||detailedScrollFrame)return;detailedScrollFrame=requestAnimationFrame(()=>{detailedScrollFrame=0;syncDetailedMonths()})},{passive:true});
function renderCalendar(){
 refreshCalendarSubject();
 const week=$('days'),scroller=$('monthScroll'),dateSet=calendarDateSet();
 const wasOpen=!scroller.hidden;
 $('monthOverview').hidden=!detailed();
 $('monthOverview').dataset.scale=expanded?'month':'week';
 document.querySelector('.calendar-section').classList.toggle('overview-active',detailed());
 if(detailed()){
  cancelMonthMotion();week.hidden=true;scroller.hidden=true;$('monthViewport').hidden=true;
  updateCalendarControls();
  if(expanded)renderDetailedMonths();else{const root=$('monthOverview');if(root.dataset.multi==='true'){root.dataset.multi='false';root.dataset.fingerprint='';root.replaceChildren()}renderMonthOverview(root,{month:viewMonth,weekStart:monday(selected),selected,schedule,calendarSubject,dateSet,makeDateButton,updateDateButton,subjectShortNames})}
  return;
 }
 if(!expanded){cancelMonthMotion();if(monthScrollFrame)cancelAnimationFrame(monthScrollFrame);monthScrollFrame=0}
 week.hidden=expanded;scroller.hidden=!expanded;$('monthViewport').hidden=!expanded;
 if(!expanded)monthTouching=false;
 updateCalendarControls();
 if(!expanded){
  const start=monday(selected);
  if(week.querySelector('.day')?.dataset.date===start){
   week.querySelectorAll('.day').forEach(btn=>updateDateButton(btn,dateSet));
  }else{
   clearSelectionMotion();
   const fragment=document.createDocumentFragment();
   for(let i=0;i<7;i++)fragment.append(makeDateButton(daysFrom(start,i),dateSet));
   week.replaceChildren(fragment);
  }
  scroller.replaceChildren();return;
 }
 if(wasOpen&&scroller.children.length&&findMonthPanel(viewMonth)){
  scroller.querySelectorAll('.day').forEach(btn=>updateDateButton(btn,dateSet));return;
 }
 cancelMonthMotion();
 const fragment=document.createDocumentFragment();
 for(let i=-2;i<=2;i++)fragment.append(makeMonthPanel(monthShift(viewMonth,i),dateSet));
 scroller.replaceChildren(fragment);
 scrollToMonth(viewMonth);
}
function extendMonths(before){
 const scroller=$('monthScroll'),edge=before?scroller.firstElementChild:scroller.lastElementChild;
 if(!edge)return;
 const dateSet=calendarDateSet(),fragment=document.createDocumentFragment(),edgeMonth=edge.dataset.month;
 for(let i=0;i<4;i++)fragment.append(makeMonthPanel(monthShift(edgeMonth,before?i-4:i+1),dateSet));
 if(before){const top=scroller.scrollTop,oldHeight=scroller.scrollHeight;scroller.prepend(fragment);scroller.scrollTop=top+scroller.scrollHeight-oldHeight}
 else scroller.append(fragment);
}
function syncMonthFromScroll(){
 if(!expanded||detailed()||monthMotion)return;
 const scroller=$('monthScroll');if(!scroller.children.length)return;
 if(scroller.scrollTop<140)extendMonths(true);
 if(scroller.scrollHeight-scroller.scrollTop-scroller.clientHeight<180)extendMonths(false);
 const top=scroller.scrollTop+monthViewportInset()+3;
 let visible=scroller.firstElementChild;
 for(const panel of scroller.children){if(monthOffset(panel)>top)break;visible=panel}
 const month=visible.dataset.month;
 if(month!==viewMonth){viewMonth=month;updateCalendarControls()}
}
$('monthScroll').addEventListener('scroll',()=>{
 if(monthMotion)return;
 queueMonthSettle();
 if(monthScrollFrame)return;
 monthScrollFrame=requestAnimationFrame(()=>{monthScrollFrame=0;syncMonthFromScroll()});
},{passive:true});
$('monthScroll').addEventListener('touchstart',()=>{monthTouching=true;cancelMonthMotion()},{passive:true});
for(const event of ['touchend','touchcancel'])$('monthScroll').addEventListener(event,e=>{if(!e.touches.length){monthTouching=false;queueMonthSettle()}},{passive:true});
for(const event of ['wheel','pointerdown'])$('monthScroll').addEventListener(event,()=>{cancelMonthMotion()},{passive:true});
window.addEventListener('resize',()=>{if(expanded)syncMonthFromScroll()},{passive:true});

function render(){
 renderCalendar();
 return renderScheduleView({schedule,selected,calendarSubject,refreshError},{chooseCalendarSubject,cancelLessonMotion,syncSubjectHint});
}

let refreshError=false;
const scheduleLoader=createScheduleLoader({
 $,getSchedule:()=>schedule,setSchedule:value=>{schedule=value},
 getRefreshError:()=>refreshError,setRefreshError:value=>{refreshError=value},
 render,measureLessonHeight:()=>measureLessonHeight(),animateLessons:height=>animateLessons(height),
});
const { load }=scheduleLoader;

function getState(){return {selected,expanded,viewMonth,detailed:detailed()};}
function renderDetailedPreview(root,target){renderMonthOverview(root,{month:target.slice(0,7)+'-01',weekStart:monday(target),selected:target,schedule,calendarSubject,dateSet:calendarDateSet(),makeDateButton,updateDateButton,subjectShortNames});for(const b of root.querySelectorAll('.day')){b.classList.toggle('active',b.dataset.date===target);b.setAttribute('aria-pressed',String(b.dataset.date===target))}}
const { clearSelectionMotion, animateSelection, clearWeekMotion, buildWeekPreview, trackWeekDrag, settleWeekPair, cancelCalendarAnimations, animateCalendar, captureMonthFold, playMonthFold, prepareCalendarAnimation, cancelLessonMotion, measureLessonHeight, animateLessons, captureWeekOpen, playMonthOpen, getWeekPreview }=createMotion({ $, getState, calendarDateSet, makeDateButton, findMonthPanel, monthViewportInset, renderDetailedPreview });
function haptic(){try{if(typeof navigator.vibrate==='function')navigator.vibrate(8)}catch{}}
function selectDate(dt,restoreFocus=false){
 if(dt===selected)return;
 if(detailed()){const oldHeight=measureLessonHeight();prepareCalendarAnimation();selected=dt;if(!expanded)viewMonth=dt.slice(0,7)+'-01';saveSelectedDate();haptic();const changed=render();animateSelection();if(changed)animateLessons(oldHeight);if(restoreFocus)$('monthOverview').querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});return}
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 selected=dt;if(!expanded)viewMonth=selected.slice(0,7)+'-01';
 saveSelectedDate();haptic();const contentChanged=render();
 animateSelection();if(contentChanged)animateLessons(oldLessonHeight);
 if(restoreFocus)$(expanded?'monthScroll':'days').querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});
}
function returnToday(){
 const dt=todayMoscow();
 if(detailed()){const oldHeight=measureLessonHeight();prepareCalendarAnimation();selected=dt;viewMonth=dt.slice(0,7)+'-01';saveSelectedDate();const changed=render();if(expanded)detailedScrollTo(viewMonth);animateSelection();if(changed)animateLessons(oldHeight);return}
 if(!expanded){selectDate(dt);return}
 cancelMonthMotion();
 const month=dt.slice(0,7)+'-01';
 if(!findMonthPanel(month)){viewMonth=month;renderCalendar()}
 selectDate(dt);
 const scroller=$('monthScroll'),row=findMonthPanel(month)?.querySelector('[data-date="'+dt+'"]')?.closest('.month-week-row');
 if(!row)return;
 const bounds=scroller.getBoundingClientRect(),rect=row.getBoundingClientRect(),top=monthViewportInset();
 const bottom=parseFloat(getComputedStyle(scroller).scrollPaddingBottom)||0;
 if(rect.top<bounds.top+top||rect.bottom>bounds.bottom-bottom){
  animateMonthScroll(scroller.scrollTop+rect.top-bounds.top-top,MOTION.month);
 }
}
function navigateWeek(delta,drag=0,velocity=0){
 if(expanded)return;
 const days=$(detailed()?'monthOverview':'days'),width=days.clientWidth,slide=width>0&&!reducedMotion()&&typeof days.animate==='function';
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 const outgoing=slide?buildWeekPreview(-delta,true):null;
 selected=weekNavigationTarget(selected,delta);
 viewMonth=selected.slice(0,7)+'-01';saveSelectedDate();haptic();const changed=render();
 if(outgoing){
  const start=drag+delta*width;
  settleWeekPair(start,0,drag,-delta*width,drag?weekSettleDuration(start,width,velocity):MOTION.week,drag?velocity:0);
 }
 if(changed)animateLessons(oldLessonHeight);
}
function navigateMonth(delta){
 if(!expanded)return;
 const target=monthShift(viewMonth,delta);
 if(detailed()){viewMonth=target;const today=todayMoscow();selected=today.slice(0,7)===target.slice(0,7)?today:target;saveSelectedDate();render();detailedScrollTo(target);return}
 if(!findMonthPanel(target))extendMonths(delta<0);
 viewMonth=target;scrollToMonth(target,true);updateCalendarControls();
}
$('prev').onclick=()=>navigateWeek(-1);
$('next').onclick=()=>navigateWeek(1);
$('today').onclick=returnToday;
$('monthPrev').onclick=()=>navigateMonth(-1);
$('monthNext').onclick=()=>navigateMonth(1);
function setMonthExpanded(value){
 if(expanded===value)return;
 if(monthMode==='long'){const height=prepareCalendarAnimation();expanded=value;viewMonth=selected.slice(0,7)+'-01';renderCalendar();animateCalendar(0,height);if(!value&&$('monthToggle').getBoundingClientRect().top<0)$('monthToggle').scrollIntoView({block:'start',behavior:'instant'});return}
 if(!value){
  const height=prepareCalendarAnimation(),fold=captureMonthFold(selected);
  expanded=false;viewMonth=selected.slice(0,7)+'-01';renderCalendar();
  if(fold)playMonthFold(fold,height,false,0);else animateCalendar(0,height);
  return;
 }
 const height=prepareCalendarAnimation(),fold=captureWeekOpen();
 expanded=value;viewMonth=selected.slice(0,7)+'-01';
 renderCalendar();if(fold)playMonthOpen(fold,height);else animateCalendar(0,height);
}
function chooseMonthMode(value){if(value===monthMode)return;cancelCalendarAnimations();cancelMonthMotion();monthMode=value;try{localStorage.setItem('ioz231:calendarMode',monthMode)}catch{}if(detailed()&&expanded&&selected.slice(0,7)!==viewMonth.slice(0,7)){const today=todayMoscow();selected=today.slice(0,7)===viewMonth.slice(0,7)?today:viewMonth;saveSelectedDate();}render();}
$('monthModes').addEventListener('click',e=>{const b=e.target.closest('button[data-mode]');if(!b)return;setViewMenu(false,true);chooseMonthMode(b.dataset.mode);});
bindCalendarGestures({ $, getState, setMonthExpanded, navigateMonth, findMonthPanel, navigateWeek, clearWeekMotion, clearSelectionMotion, trackWeekDrag, settleWeekPair, getWeekPreview });
let lastCalendarToday=todayMoscow();
function updateCalendarToday(){
 const current=todayMoscow();if(current===lastCalendarToday)return;
 const wasToday=selected===lastCalendarToday&&!expanded;lastCalendarToday=current;
 if(wasToday){selected=current;viewMonth=current.slice(0,7)+'-01';saveSelectedDate();render()}
 else renderCalendar();
}
function backgroundCheck(minAge=120000){
 if(document.hidden||navigator.onLine===false||refresh.isBusy()||scheduleLoader.isLoading()||monthTouching)return;
 if(Date.now()-scheduleLoader.lastAttempt()>=minAge)load({background:true});
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden){updateCalendarToday();backgroundCheck(60000)}});
window.addEventListener('pageshow',()=>{updateCalendarToday();backgroundCheck(60000)});
window.addEventListener('online',()=>backgroundCheck(0));
setInterval(()=>{if(!document.hidden){updateCalendarToday();backgroundCheck()}},30000);

const initialBuild=document.querySelector('meta[name="app-build"]')?.content;
const refresh=createRefresh({ $, load, saveSelectedDate, initialBuild });
$('refresh').onclick=()=>refresh.startRefresh(window.scrollY<=1,true);
const cachedSchedule=readScheduleCache();
if(cachedSchedule){schedule=cachedSchedule;render()}
load();


// A network-first shell cache enables repeat offline visits; JSON always stays network-only.
if(initialBuild&&initialBuild!=='dev'&&'serviceWorker' in navigator&&window.isSecureContext){
 navigator.serviceWorker.register('./sw.js',{updateViaCache:'none'}).catch(error=>console.warn('Offline shell unavailable',error.name));
}

subjectFilter.bindOutsideDismiss();

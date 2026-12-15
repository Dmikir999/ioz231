import { browseMonth, browseWeek, followToday, selectDay, showSelectedMonth } from './calendar-state.mjs';
import { createLoadView } from './load-view.mjs';
import { indexSchedule } from './schedule-index.mjs';
import { createDayButtons } from './calendar-days.mjs';
import { nativePicker } from './native-picker.mjs';
import { createScheduleLoader } from './schedule-loader.mjs';
import { createSubjectFilter, subjectShortNames } from './subject-filter.mjs';
import { renderMonthOverview } from './month-overview.mjs';
import { createMotion, MOTION, reducedMotion, weekSettleDuration, calendarPageDistance } from './motion.mjs';
import { bindCalendarGestures } from './gestures.mjs';
import { createRefresh } from './refresh.mjs';
import { renderScheduleView } from './schedule-view.mjs';
import { todayMoscow, date, iso, daysFrom, monday, monthFmt, capitalize, calendarLabel, compactCalendarLabel } from './domain.mjs';
import { freshnessLevel,readScheduleCache,writeScheduleCache,fetchSchedule,usableSchedule,isOlderSchedule } from './data.mjs';
import {DEFAULT_GROUP,readGroup,saveGroup,groupInfo} from './groups.mjs';
import {setupPush} from './push.mjs';
import {createGroupPicker} from './group-picker.mjs';

const $=id=>document.getElementById(id);
const selectedStorageKey='ioz231:selectedDate';
function readSavedDate(){
 try{const value=sessionStorage.getItem(selectedStorageKey);if(value&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&iso(date(value))===value)return value}catch{}
 return todayMoscow();
}
function saveSelectedDate(){try{sessionStorage.setItem(selectedStorageKey,selected)}catch{}}
const deepLink=new URLSearchParams(location.search);
const linkedGroup=groupInfo(deepLink.get('group'))?.id;
if(linkedGroup&&/^20\d{2}-\d{2}-\d{2}$/.test(deepLink.get('day')))saveGroup(linkedGroup);
const savedGroup=readGroup();
let activeGroup=savedGroup||DEFAULT_GROUP;
function setGroupLabel(){ $('activeGroup').textContent=activeGroup;document.title='Расписание '+activeGroup+' · МГПУ';$('groupToggle').setAttribute('aria-label','Сменить группу. Текущая группа: '+activeGroup); }
setGroupLabel();
let selected=readSavedDate(),schedule=null,expanded=false,viewMonth=selected.slice(0,7)+'-01',calendarSubject=null;
let index = indexSchedule(schedule);
function setSchedule(value) {
 const nextIndex = indexSchedule(value);
 schedule = value;
 index = nextIndex;
}
let monthMode='short';
try{if(localStorage.getItem('ioz231:calendarMode')==='long')monthMode='long'}catch{}
const detailed=()=>monthMode==='long';
 const nativeView=nativePicker($('viewToggle'),'nativeViewPicker','Вид календаря',[['short','Компактный'],['long','Подробный']],value=>chooseMonthMode(value));
 if(nativeView)nativeView.value=monthMode;

function setViewMenu(open,focus=false){if(open)setSubjectStripOpen(false);$('monthModes').hidden=!open;$('viewToggle').setAttribute('aria-expanded',String(open));if(focus)$('viewToggle').focus({preventScroll:true})}
$('viewToggle').onclick=()=>setViewMenu($('monthModes').hidden);
document.addEventListener('pointerdown',e=>{if(!e.target.closest('#viewPicker'))setViewMenu(false)},{passive:true});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('monthModes').hidden){e.preventDefault();e.stopImmediatePropagation();setViewMenu(false,true)}},true);
let calendarHeading='';
function fitCalendarHeading(){
 const el=$('weekLabel');
 el.textContent=calendarHeading;
 if(el.scrollWidth>el.clientWidth+1)el.textContent=compactCalendarLabel(selected,expanded,viewMonth);
}
if(typeof ResizeObserver==='function'){
 new ResizeObserver(fitCalendarHeading).observe($('monthToggle'));
}
function updateCalendarControls(){
 $('viewToggle').setAttribute('aria-label','Вид календаря: '+(detailed()?'подробный':'компактный'));
 for(const el of $('viewToggle').querySelectorAll('[data-icon]'))el.hidden=el.dataset.icon!==monthMode;
 if(nativeView)nativeView.value=monthMode;
 $('monthModes').dataset.mode=monthMode;
 for(const b of $('monthModes').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.mode===monthMode));
 const label=calendarLabel(selected,expanded,viewMonth),labelEl=$('weekLabel');
 const needsFit=calendarHeading!==label.text;
 calendarHeading=label.text;
 labelEl.classList.toggle('range-label',label.range);
 if(needsFit)fitCalendarHeading();
 labelEl.title=label.title||label.text;
 $('today').disabled=false;
 // Presentation only: distinguish a return action from an already-current calendar.
 const currentDate=todayMoscow();
 $('today').dataset.returnNeeded=String(selected!==currentDate||(expanded&&viewMonth!==currentDate.slice(0,7)+'-01'));
 $('monthToggle').setAttribute('aria-expanded',String(expanded));
 $('monthToggle').setAttribute('aria-label',label.text+'. '+(expanded?'Свернуть календарь месяца':'Раскрыть календарь месяца'));

 $('prev').hidden=false;$('next').hidden=false;
 $('prev').setAttribute('aria-label',expanded?'Предыдущий месяц':'Предыдущая неделя');
 $('next').setAttribute('aria-label',expanded?'Следующий месяц':'Следующая неделя');
 $('monthPrev').hidden=true;$('monthNext').hidden=true;
}

const subjectFilter=createSubjectFilter({
 $, getIndex:()=>index, getSubject:()=>calendarSubject,
 setSubject:value=>{calendarSubject=value}, onOpen:()=>setViewMenu(false),
 onSelectionChange:()=>{
  const oldHeight=measureLessonHeight(),changed=render();
  if(changed)animateLessons(oldHeight);
 },
});
function chooseCalendarSubject(value){subjectFilter.chooseCalendarSubject(value)}
function setSubjectStripOpen(open){subjectFilter.setSubjectStripOpen(open)}
const { refreshCalendarSubject, syncSubjectHint }=subjectFilter;
const { makeDateButton, updateDateButton } = createDayButtons({
 getSelected:()=>selected, getSubject:()=>calendarSubject, selectDate,
});
function calendarDateSet(){return index.calendarCounts(calendarSubject)}
function makeMonthPanel(month,dateSet){
 const panel=document.createElement('section');panel.className='month-panel';panel.dataset.month=month;
 const shown=date(month),name=capitalize(monthFmt.format(shown))+' '+shown.getUTCFullYear();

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
function monthViewportInset(){return parseFloat(getComputedStyle($('monthScroll')).scrollPaddingTop)||0}
function findMonthPanel(month){return $('monthScroll').querySelector('[data-month="'+month+'"]')}
let monthTouching=false;
function cancelMonthMotion(){clearWeekMotion()}
function detailedMonthPanel(month){
 const panel=document.createElement('section');panel.dataset.month=month;panel.className='detailed-month-panel';
 const content=document.createElement('div');panel.append(content);return panel;
}
function updateDetailedPanel(panel){renderMonthOverview(panel.lastElementChild,{month:panel.dataset.month,selected,schedule,calendarSubject,dateSet:calendarDateSet(),makeDateButton,updateDateButton,subjectShortNames})}
function renderDetailedMonths(){
 const root=$('monthOverview');
 if(root.dataset.multi!=='true'||root.firstElementChild?.dataset.month!==viewMonth){
  root.dataset.multi='true';root.replaceChildren(detailedMonthPanel(viewMonth));root.scrollTop=0;
 }
 updateDetailedPanel(root.firstElementChild);
}
for(const root of [$('monthScroll'),$('monthOverview')]){
 root.addEventListener('touchstart',()=>{if(expanded){monthTouching=true;cancelMonthMotion()}},{passive:true});
 for(const event of ['touchend','touchcancel'])root.addEventListener(event,e=>{if(!e.touches.length)monthTouching=false},{passive:true});
}
function renderCalendar(){
 refreshCalendarSubject();
 const week=$('days'),scroller=$('monthScroll'),dateSet=calendarDateSet();
 const wasOpen=!scroller.hidden;
 $('monthOverview').hidden=!detailed();
 $('monthOverview').dataset.scale=expanded?'month':'week';
 $('monthOverview').setAttribute('aria-label',expanded?'Календарь месяца. Свайп влево или вправо для смены месяца':'Расписание недели');
 document.querySelector('.calendar-section').classList.toggle('overview-active',detailed());
 if(detailed()){
  week.hidden=true;scroller.hidden=true;$('monthViewport').hidden=true;scroller.replaceChildren();
  updateCalendarControls();
  if(expanded)renderDetailedMonths();else{const root=$('monthOverview');if(root.dataset.multi==='true'){root.dataset.multi='false';root.replaceChildren()}renderMonthOverview(root,{month:viewMonth,weekStart:monday(selected),selected,schedule,calendarSubject,dateSet,makeDateButton,updateDateButton,subjectShortNames})}
  return;
 }
 // Mode changes and month folding clear the old gesture before rendering.
 // A week navigation render must keep its freshly captured slide preview.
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
 scroller.replaceChildren(makeMonthPanel(viewMonth,dateSet));scroller.scrollTop=0;
}

let displayedFreshness;
function render(){
 displayedFreshness=freshnessLevel(schedule);
 renderCalendar();
 return renderScheduleView({schedule,index,selected,calendarSubject,refreshError},{chooseCalendarSubject,cancelLessonMotion,syncSubjectHint});
}

let refreshError=false;
const scheduleLoader=createScheduleLoader({
 getSchedule:()=>schedule,setSchedule,getGroup:()=>activeGroup,
 getRefreshError:()=>refreshError,setRefreshError:value=>{refreshError=value},
 view:createLoadView({ $, render, measureLessonHeight:()=>measureLessonHeight(), animateLessons:height=>animateLessons(height) }),
});
const { load }=scheduleLoader;

function getState(){return {selected,expanded,viewMonth,detailed:detailed()};}
function applyCalendarState(next) {
 ({selected, expanded, viewMonth} = next);
}
function renderMonthPreview(root,delta){
 const {viewMonth:month, selected:target}=browseMonth(getState(),delta,todayMoscow());
 const panel=detailed()?detailedMonthPanel(month):makeMonthPanel(month,calendarDateSet());
 root.append(panel);
 if(detailed())updateDetailedPanel(panel);
 for(const b of panel.querySelectorAll('.day')){b.classList.toggle('active',b.dataset.date===target);b.setAttribute('aria-pressed',String(b.dataset.date===target));b.tabIndex=-1}
}
function renderDetailedPreview(root,target){renderMonthOverview(root,{month:target.slice(0,7)+'-01',weekStart:monday(target),selected:target,schedule,calendarSubject,dateSet:calendarDateSet(),makeDateButton,updateDateButton,subjectShortNames});for(const b of root.querySelectorAll('.day')){b.classList.toggle('active',b.dataset.date===target);b.setAttribute('aria-pressed',String(b.dataset.date===target))}}
const { clearSelectionMotion, animateSelection, clearWeekMotion, buildWeekPreview, trackWeekDrag, settleWeekPair, cancelCalendarAnimations, animateCalendar, captureMonthFold, playMonthFold, prepareCalendarAnimation, cancelLessonMotion, measureLessonHeight, animateLessons, captureWeekOpen, playMonthOpen, getWeekPreview }=createMotion({ $, getState, calendarDateSet, makeDateButton, findMonthPanel, monthViewportInset, renderDetailedPreview, renderMonthPreview });
function haptic(){try{if(typeof navigator.vibrate==='function')navigator.vibrate(8)}catch{}}
function selectDate(dt,restoreFocus=false){
 if(dt===selected)return;
 const oldHeight=measureLessonHeight();
 prepareCalendarAnimation();
 applyCalendarState(selectDay(getState(),dt));
 saveSelectedDate();
 haptic();
 const changed=render();
 animateSelection();
 if(changed)animateLessons(oldHeight);
 const panel=detailed()?'monthOverview':expanded?'monthScroll':'days';
 if(restoreFocus)$(panel).querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});
}
function returnToday(){
 const dt=todayMoscow();
 if(!expanded){selectDate(dt);return}
 cancelMonthMotion();
 const oldHeight=measureLessonHeight();prepareCalendarAnimation();
 applyCalendarState(showSelectedMonth(selectDay(getState(),dt),true));saveSelectedDate();const changed=render();
 $(detailed()?'monthOverview':'monthScroll').scrollTop=0;
 const chosen=$(detailed()?'monthOverview':'monthScroll').querySelector('[data-date="'+dt+'"]');
 if(detailed()&&chosen){const root=$('monthOverview'),bounds=root.getBoundingClientRect(),r=chosen.getBoundingClientRect();if(r.bottom>bounds.bottom)root.scrollTop+=r.top-bounds.top-12}
 animateSelection();if(changed)animateLessons(oldHeight);
}
function navigateWeek(delta,drag=0,velocity=0){
 if(expanded)return;
 const days=$(detailed()?'monthOverview':'days'),width=days.clientWidth,slide=width>0&&!reducedMotion()&&typeof days.animate==='function';
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 const outgoing=slide?buildWeekPreview(-delta,true):null;
 applyCalendarState(browseWeek(getState(),delta,todayMoscow()));
 saveSelectedDate();haptic();const changed=render();
 if(outgoing){
  const start=drag+delta*width;
  settleWeekPair(start,0,drag,-delta*width,drag?weekSettleDuration(start,width,velocity):MOTION.week,drag?velocity:0);
 }
 if(changed)animateLessons(oldLessonHeight);
}
function navigateMonth(delta,drag=0,velocity=0){
 if(!expanded)return;
 const root=$(detailed()?'monthOverview':'monthScroll'),width=calendarPageDistance(root.clientWidth,true);
 const slide=width>0&&!reducedMotion()&&typeof root.animate==='function';
 const oldHeight=measureLessonHeight(),oldCalendarHeight=prepareCalendarAnimation();
 const outgoing=slide?buildWeekPreview(-delta,true):null;
 applyCalendarState(browseMonth(getState(),delta,todayMoscow()));
 if(!detailed())saveSelectedDate();
 haptic();
 const changed=render();
 if(outgoing){
  const start=drag+delta*width,duration=drag?weekSettleDuration(start,width,velocity):MOTION.week;
  settleWeekPair(start,0,drag,-delta*width,duration,drag?velocity:0);
  const body=$('calendarBody'),height=body.getBoundingClientRect().height;
  if(Math.abs(height-oldCalendarHeight)>1){
   const a=body.animate([{height:oldCalendarHeight+'px'},{height:height+'px'}],{duration,easing:MOTION.ease});a.id='calendar-height';
  }
 }
 if(changed)animateLessons(oldHeight);
}
$('prev').onclick=()=>expanded?navigateMonth(-1):navigateWeek(-1);
$('next').onclick=()=>expanded?navigateMonth(1):navigateWeek(1);
$('today').onclick=returnToday;
$('monthPrev').onclick=()=>navigateMonth(-1);
$('monthNext').onclick=()=>navigateMonth(1);
function setMonthExpanded(value){
 if(expanded===value)return;
 cancelMonthMotion();monthTouching=false;
 if(monthMode==='long'){const height=prepareCalendarAnimation();applyCalendarState(showSelectedMonth(getState(),value));renderCalendar();animateCalendar(0,height);if(!value&&$('monthToggle').getBoundingClientRect().top<0)$('monthToggle').scrollIntoView({block:'start',behavior:'instant'});return}
 if(!value){
  const height=prepareCalendarAnimation(),fold=captureMonthFold(selected);
  applyCalendarState(showSelectedMonth(getState(),false));renderCalendar();
  if(fold)playMonthFold(fold,height,false,0);else animateCalendar(0,height);
  return;
 }
 const height=prepareCalendarAnimation(),fold=captureWeekOpen();
 applyCalendarState(showSelectedMonth(getState(),value));
 renderCalendar();if(fold)playMonthOpen(fold,height);else animateCalendar(0,height);
}
function chooseMonthMode(value){
 if(value===monthMode)return;
 cancelCalendarAnimations();cancelMonthMotion();
 monthTouching=false;
 // A mode change starts in the selected day's week. Only the month control
 // can expand the newly selected mode; neither date nor filter is reset.
 applyCalendarState(showSelectedMonth(getState(),false));monthMode=value;
 try{localStorage.setItem('ioz231:calendarMode',monthMode)}catch{}
 render();
}
$('monthModes').addEventListener('click',e=>{const b=e.target.closest('button[data-mode]');if(!b)return;setViewMenu(false,true);chooseMonthMode(b.dataset.mode);});
bindCalendarGestures({ $, getState, setMonthExpanded, navigateMonth, findMonthPanel, navigateWeek, clearWeekMotion, clearSelectionMotion, trackWeekDrag, settleWeekPair, getWeekPreview });
let lastCalendarToday=todayMoscow();
function updateCalendarToday(){
 const current=todayMoscow();
 // The clock can cross a warning threshold even when the response is unchanged.
 if(schedule && displayedFreshness!==freshnessLevel(schedule))render();
 if(current===lastCalendarToday)return;
 const state=getState(), next=followToday(state,lastCalendarToday,current);
 lastCalendarToday=current;
 if(next!==state){applyCalendarState(next);saveSelectedDate();render()}
 else renderCalendar();
}
let expectedPublication=0,pushRetry=0,retryCount=0;
function checkPublication(stamp){
 if(!Number.isSafeInteger(stamp)||stamp<=0||stamp>Date.now()+300000)return backgroundCheck(0);
 if(stamp>expectedPublication){expectedPublication=stamp;retryCount=0}
 backgroundCheck(0);
}
function backgroundCheck(minAge=60000){
 if(expectedPublication&&Date.parse(schedule?.checked_at)>=expectedPublication)expectedPublication=0;
 if(expectedPublication){
  minAge=0;
  if(!pushRetry&&retryCount<4&&!document.hidden&&navigator.onLine!==false){
   pushRetry=setTimeout(()=>{pushRetry=0;if(expectedPublication)backgroundCheck()},[2000,5000,10000,20000][retryCount++]);
  }
 }
 if(groupPicker.isOpen()||document.hidden||navigator.onLine===false||refresh.isBusy()||scheduleLoader.isLoading()||monthTouching)return;
 if(Date.now()-scheduleLoader.lastAttempt()>=minAge)load({background:true});
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden){updateCalendarToday();backgroundCheck(15000)}});
window.addEventListener('pageshow',()=>{updateCalendarToday();backgroundCheck(15000)});
window.addEventListener('online',()=>backgroundCheck(0));
setInterval(()=>{if(!document.hidden){updateCalendarToday();backgroundCheck()}},30000);

const initialBuild=document.querySelector('meta[name="app-build"]')?.content;
const refresh=createRefresh({ $, load, saveSelectedDate, initialBuild });
$('refresh').onclick=()=>refresh.startRefresh(window.scrollY<=1,true);
// Temporarily pause the public push feature; isolated loopback tests stay enabled.
const PUBLIC_PUSH_ENABLED=false;
const pushEnabled=PUBLIC_PUSH_ENABLED||(location.hostname==='127.0.0.1'&&deepLink.get('push-test')==='1');
const push=pushEnabled?setupPush(()=>activeGroup,openPushDate,checkPublication):null;
const groupPicker=createGroupPicker({$,push,getGroup:()=>activeGroup,onOpen:()=>{push?.onOpen();setViewMenu(false);setSubjectStripOpen(false);},choose:async group=>{
 if(group===activeGroup&&usableSchedule(schedule,group)){saveGroup(group);return}
 if(refresh.isBusy())throw Error('Refresh in progress');
 let next=readScheduleCache(group),offline=false;
 try{
  const incoming=await fetchSchedule(group);
  if(!usableSchedule(incoming,group))throw Error('Invalid group snapshot');
  if(!next||!isOlderSchedule(incoming,next))next=incoming;
  else offline=true;
 }catch(error){if(!next)throw error;offline=true}
 if(!usableSchedule(next,group))throw Error('Missing group data');
 scheduleLoader.invalidate();cancelCalendarAnimations();cancelLessonMotion();clearWeekMotion();
 expectedPublication=0;clearTimeout(pushRetry);pushRetry=0;activeGroup=group;calendarSubject=null;refreshError=offline;setSchedule(next);setGroupLabel();
 writeScheduleCache(next,group);saveGroup(group);
 $('days').replaceChildren();$('monthScroll').replaceChildren();$('monthOverview').replaceChildren();
 $('monthOverview').dataset.multi='false';
 render();
 $('refresh').disabled=false;$('refresh').removeAttribute('aria-busy');$('refreshLabel').textContent='Обновить';
 $('refreshStatus').textContent='Выбрана группа '+group;
}});
// Preserve navigation from already delivered notifications while push sync is paused.
if(!pushEnabled)navigator.serviceWorker?.addEventListener('message',event=>{
 const p=event.data;
 if(p?.type!=='open'||!groupInfo(p.group)||!/^20\d{2}-\d{2}-\d{2}$/.test(p.date)||iso(date(p.date))!==p.date)return;
 if(p.group!==activeGroup||groupPicker.isOpen()){
  const url=new URL('./',location.href);
  url.search=new URLSearchParams({group:p.group,day:p.date,published:p.stamp});
  location.assign(url);return;
 }
 openPushDate(p.date);checkPublication(p.stamp);
});
function openPushDate(value){
 if(/^20\d{2}-\d{2}-\d{2}$/.test(value)&&iso(date(value))===value){
  calendarSubject=null;selectDate(value);saveSelectedDate();render();
 }
}

const cachedSchedule=readScheduleCache(activeGroup);
if(cachedSchedule){setSchedule(cachedSchedule);render()}
if(!savedGroup)groupPicker.open(true);
else load();


// A network-first shell cache enables repeat offline visits; JSON always stays network-only.
if(initialBuild&&initialBuild!=='dev'&&'serviceWorker' in navigator&&window.isSecureContext){
 navigator.serviceWorker.register('./sw.js',{updateViaCache:'none'}).catch(error=>console.warn('Offline shell unavailable',error.name));
}

subjectFilter.bindOutsideDismiss();

if(savedGroup&&deepLink.get('group')===savedGroup){
 openPushDate(deepLink.get('day'));
 checkPublication(Number(deepLink.get('published')));deepLink.delete('published');
 deepLink.delete('group');deepLink.delete('day');
 history.replaceState(history.state,'',location.pathname+(deepLink.size?'?'+deepLink:'')+location.hash);
}

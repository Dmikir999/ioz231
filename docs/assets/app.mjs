import { renderMonthOverview } from './month-overview.mjs';
import { createMotion, MOTION, reducedMotion, weekSettleDuration } from './motion.mjs';
import { bindCalendarGestures } from './gestures.mjs';
import { createRefresh } from './refresh.mjs';
import { renderScheduleView } from './schedule-view.mjs';
import { fmt, dnames, todayMoscow, date, iso, daysFrom, monday, weekNavigationTarget, monthFmt, capitalize, calendarLabel, monthShift, shiftCalendarDate, subjectKey, buildCalendarCounts, calendarCountLabel } from './domain.mjs';
import { validDate, validTime, validStamp, fullCheckTime, usableSchedule, readScheduleCache, writeScheduleCache, fetchSchedule, isOlderSchedule, sameSchedule } from './data.mjs';

const $=id=>document.getElementById(id);
const selectedStorageKey='ioz231:selectedDate';
function readSavedDate(){
 try{const value=sessionStorage.getItem(selectedStorageKey);if(value&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&iso(date(value))===value)return value}catch{}
 return todayMoscow();
}
function saveSelectedDate(){try{sessionStorage.setItem(selectedStorageKey,selected)}catch{}}
let selected=readSavedDate(),schedule=null,expanded=false,viewMonth=selected.slice(0,7)+'-01',calendarSubject='';
let viewWeek=monday(selected);
let monthMode='short';
const detailed=()=>expanded&&monthMode==='long';
function updateCalendarControls(){
 $('monthModes').hidden=!expanded;
 $('calendarLegend').hidden=!expanded;
 $('monthModes').dataset.mode=monthMode;
 for(const b of $('monthModes').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.mode===monthMode));
 const label=calendarLabel(viewWeek,expanded,viewMonth),labelEl=$('weekLabel');
 labelEl.textContent=label.text;labelEl.classList.toggle('range-label',label.range);
 labelEl.title=label.title||label.text;
 $('today').disabled=false;
 // Presentation only: distinguish a return action from an already-current calendar.
 const currentDate=todayMoscow();
 $('today').dataset.returnNeeded=String(selected!==currentDate||(expanded?viewMonth!==currentDate.slice(0,7)+'-01':viewWeek!==monday(currentDate)));
 $('monthToggle').setAttribute('aria-expanded',String(expanded));
 $('monthToggle').setAttribute('aria-label',label.text.replace(/\.$/,'')+'. '+(expanded?'Свернуть календарь месяца':'Открыть календарь месяца'));
 $('agendaJump').hidden=!expanded;
 $('agendaJumpLabel').textContent='К занятиям '+fmt.format(date(selected));

 $('prev').hidden=expanded;$('next').hidden=expanded;
 $('monthPrev').hidden=!expanded;$('monthNext').hidden=!expanded;
}

function calendarIndicator(counts){
 if(!counts||!counts.some(Boolean))return '';
 const fills=['var(--lecture-fill)','var(--practice-fill)','var(--other-fill)'],inks=['var(--lecture-ink)','var(--practice-ink)','var(--other-ink)'];
 const parts=counts.map((n,k)=>({n,k})).filter(p=>p.n);
 const width=parts.length===1?18:parts.length===2?32:34,left=(34-width)/2,gap=1,seg=(width-gap*(parts.length-1))/parts.length;
 const shapes=parts.map(({n,k},i)=>{
  const x=left+i*(seg+gap),end=x+seg;
  const shape=k===2
   ? '<polygon points="'+(x+2)+',0 '+(end-2)+',0 '+end+',6 '+(end-2)+',12 '+(x+2)+',12 '+x+',6" fill="'+fills[k]+'"/>'
   : '<rect x="'+x+'" y="0" width="'+seg+'" height="12" rx="'+(k===0?6:2)+'" fill="'+fills[k]+'"/>';
  return shape+'<text x="'+(x+seg/2)+'" y="9" text-anchor="middle" font-size="'+(parts.length===3||n>9?'8':'9.5')+'" font-weight="600" fill="'+inks[k]+'">'+n+'</text>';
 }).join('');
 return '<svg viewBox="0 0 34 12" aria-hidden="true" focusable="false">'+shapes+'</svg>';
}
const subjectShortNames=new Map([
 ['история отечественной культуры','История культуры'],
 ['логика и теория аргументации','Логика'],
 ['методика обучения истории','Методика истории'],
 ['методика обучения обществознанию','Методика общ.'],
 ['музейная педагогика','Музейная педагогика'],
 ['политология','Политология'],
 ['профессиональная этика преподавателя социально-гуманитарных дисциплин','Профессиональная этика'],
 ['кв образовательное пространство столичного мегаполиса','КВ Мегаполис'],
 ['кв организация проектной деятельности обучающихся при изучении обществознания','КВ Проект']
]);
function updateSubjectToggleLabel(){
 const toggle=$('calendarSubjectToggle'),open=$('calendarSubjectStrip').dataset.open==='true';
 toggle.setAttribute('aria-label',(open?'Скрыть фильтр по предметам':'Показать фильтр по предметам')+(calendarSubject?'. '+toggle.title:''));
}
const subjectHintKey='ioz231:subjectFilterCoachSeen:v1';
let subjectHintSeen=false;
try{subjectHintSeen=localStorage.getItem(subjectHintKey)==='1'}catch{}
function dismissSubjectHint(){
 const hint=$('subjectHint'),toggle=$('calendarSubjectToggle');
 if(hint.contains(document.activeElement))toggle.focus({preventScroll:true});
 hint.hidden=true;
}
function syncSubjectHint(hasSubjects){
 if(!hasSubjects||calendarSubject||$('calendarSubjectStrip').dataset.open!=='true'){
  dismissSubjectHint();return;
 }
 if(subjectHintSeen)return;
 subjectHintSeen=true;
 try{localStorage.setItem(subjectHintKey,'1')}catch{}
 $('subjectHint').hidden=false;
}
$('subjectHintDismiss').addEventListener('click',dismissSubjectHint);
function setSubjectStripOpen(open){
 const strip=$('calendarSubjectStrip'),toggle=$('calendarSubjectToggle');
 if(!open&&strip.contains(document.activeElement))toggle.focus({preventScroll:true});
 strip.dataset.open=String(open);strip.inert=!open;
 toggle.setAttribute('aria-expanded',String(open));
 updateSubjectToggleLabel();
 syncSubjectHint($('calendarSubjectList').childElementCount>1);
}
function refreshCalendarSubject(){
 const list=$('calendarSubjectList'),options=new Map();
 for(const e of schedule?.entries||[]){const key=subjectKey(e.subject);if(key&&!options.has(key))options.set(key,String(e.subject).trim())}
 if(calendarSubject&&!options.has(calendarSubject))calendarSubject='';
 const labels=[['','Все предметы'],...[...options].sort((a,b)=>a[1].localeCompare(b[1],'ru'))];
 const fingerprint=JSON.stringify(labels);
 if(list.dataset.options!==fingerprint){
  const focused=list.contains(document.activeElement)?document.activeElement.dataset.subject:undefined;
  const fragment=document.createDocumentFragment();
  for(const [key,label] of labels){
   const chip=document.createElement('button');chip.type='button';chip.className='subject-chip';chip.dataset.subject=key;
   chip.textContent=subjectShortNames.get(key)||label;
   chip.title=label;chip.setAttribute('aria-label',label);fragment.append(chip);
  }
  list.replaceChildren(fragment);list.dataset.options=fingerprint;
  if(focused!==undefined){
   ([...list.children].find(chip=>chip.dataset.subject===focused)||list.firstElementChild).focus({preventScroll:true});
  }
 }
 for(const chip of list.querySelectorAll('.subject-chip'))chip.setAttribute('aria-pressed',String(chip.dataset.subject===calendarSubject));
 $('calendarSubjectFilter').dataset.active=String(Boolean(calendarSubject));
 const toggle=$('calendarSubjectToggle'),reset=$('calendarSubjectReset');
 const activeLabel=options.get(calendarSubject);
 toggle.title=activeLabel?'Предмет: '+activeLabel:'Все предметы';
 if(!activeLabel&&document.activeElement===reset)toggle.focus({preventScroll:true});
 reset.hidden=!activeLabel;
 if(activeLabel){
  $('calendarSubjectName').textContent=subjectShortNames.get(calendarSubject)||activeLabel;
  reset.setAttribute('aria-label','Сбросить фильтр: '+activeLabel);
 }
 updateSubjectToggleLabel();
 syncSubjectHint(options.size>0);
}
function chooseCalendarSubject(value){
 // Preserve selected day, month scroll and display mode when switching chips.
 dismissSubjectHint();
 if(value===calendarSubject)return;
 calendarSubject=value;
 const oldHeight=measureLessonHeight(),changed=render();
 if(changed)animateLessons(oldHeight);
}
function resetCalendarSubject(){
 $('calendarSubjectToggle').focus();
 chooseCalendarSubject('');
}
$('calendarSubjectToggle').addEventListener('click',()=>setSubjectStripOpen($('calendarSubjectStrip').dataset.open!=='true'));
$('calendarSubjectReset').addEventListener('click',resetCalendarSubject);
$('lessons').addEventListener('click',e=>{if(e.target.closest('[data-reset-subject]'))resetCalendarSubject()});
$('calendarSubjectList').addEventListener('click',e=>{
 const chip=e.target.closest('.subject-chip');if(chip)chooseCalendarSubject(chip.dataset.subject===calendarSubject?'':chip.dataset.subject);
});
$('calendarSubjectStrip').addEventListener('keydown',e=>{
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();setSubjectStripOpen(false);$('calendarSubjectToggle').focus({preventScroll:true})}
});
$('calendarSubjectToggle').addEventListener('keydown',e=>{
 if(e.key==='Escape'&&$('calendarSubjectStrip').dataset.open==='true'){e.preventDefault();e.stopPropagation();setSubjectStripOpen(false)}
});
function makeDateButton(dt,dateSet,month=null){
 const dd=date(dt),current=dt===selected,now=todayMoscow(),btn=document.createElement('button');
 btn.type='button';btn.tabIndex=-1;btn.className='day'+(current?' active':'')+(dt===now?' today':'')+(month&&dt.slice(0,7)!==month.slice(0,7)?' outside':'')+(calendarSubject&&!dateSet.has(dt)?' filtered-empty':'');
 btn.dataset.date=dt;btn.setAttribute('aria-label',fmt.format(dd)+' '+dd.getUTCFullYear()+calendarCountLabel(dateSet.get(dt)));btn.setAttribute('aria-pressed',String(current));if(dt===now)btn.setAttribute('aria-current','date');
 btn.innerHTML=(month?'':'<span>'+dnames[dd.getUTCDay()]+'</span>')+'<strong>'+dd.getUTCDate()+'</strong><i class="pair-indicator" aria-hidden="true">'+calendarIndicator(dateSet.get(dt))+'</i>';
 btn.onclick=e=>selectDate(dt,e.detail===0);
 return btn;
}
function updateDateButton(btn,dateSet){
 const dt=btn.dataset.date,active=dt===selected,now=dt===todayMoscow();
 btn.classList.toggle('active',active);btn.classList.toggle('today',now);btn.classList.toggle('filtered-empty',!!calendarSubject&&!dateSet.has(dt));
 btn.setAttribute('aria-pressed',String(active));if(now)btn.setAttribute('aria-current','date');else btn.removeAttribute('aria-current');
 btn.setAttribute('aria-label',fmt.format(date(dt))+' '+date(dt).getUTCFullYear()+calendarCountLabel(dateSet.get(dt)));
 const indicator=btn.querySelector('i'),markup=calendarIndicator(dateSet.get(dt));if(indicator.innerHTML!==markup)indicator.innerHTML=markup;
}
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
function revealCompactDate(dt,animated=false){
 const panel=findMonthPanel(dt.slice(0,7)+'-01');
 const row=panel?.querySelector('[data-date="'+dt+'"]')?.closest('.month-week-row');
 if(!row)return;
 const scroller=$('monthScroll'),bounds=scroller.getBoundingClientRect(),rect=row.getBoundingClientRect();
 const top=monthViewportInset(),bottom=parseFloat(getComputedStyle(scroller).scrollPaddingBottom)||0;
 if(rect.top<bounds.top+top||rect.bottom>bounds.bottom-bottom){
  animateMonthScroll(scroller.scrollTop+rect.top-bounds.top-top,animated?MOTION.month:0);
 }
}
function alignOverviewWeek(dt){
 const overview=$('monthOverview'),header=overview.querySelector('.overview-weekdays');
 const week=overview.querySelector('[data-date="'+dt+'"]')?.closest('.overview-week');
 if(week&&header){
  overview.scrollTop+=week.getBoundingClientRect().top-header.getBoundingClientRect().bottom;
 }
}
function calendarDates(){return $(detailed()?'monthOverview':expanded?'monthScroll':'days')}
function setDateTabStop(region,button){
 const current=region.querySelector('.day[tabindex="0"]');
 if(current===button)return;
 if(current)current.tabIndex=-1;
 if(button)button.tabIndex=0;
}
function syncDateTabStop(keepFocus=true){
 const region=calendarDates(),focused=document.activeElement;
 const shown=expanded&&!detailed()?findMonthPanel(viewMonth):region;
 const target=keepFocus&&region.contains(focused)&&focused.matches('button.day')
  ? focused
  : shown?.querySelector('.day.active')||shown?.querySelector('.day');
 setDateTabStop(region,target);
}
function focusCalendarDate(dt){
 const targetMonth=dt.slice(0,7)+'-01';
 if(!expanded&&viewWeek!==monday(dt)){
  viewWeek=monday(dt);
  renderCalendar();
 }else if(expanded&&(detailed()?targetMonth!==viewMonth:!findMonthPanel(targetMonth))){
  viewMonth=targetMonth;
  renderCalendar();
 }
 const region=calendarDates(),target=region.querySelector('[data-date="'+dt+'"]');
 if(!target)return;
 setDateTabStop(region,target);
 target.focus({preventScroll:true});
 if(expanded)target.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
}
const arrowDays={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7};
$('calendarBody').addEventListener('keydown',e=>{
 const dt=e.target.closest('button.day')?.dataset.date;
 if(!dt||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
 const target=Object.hasOwn(arrowDays,e.key) ? daysFrom(dt,arrowDays[e.key])
  : expanded&&(e.key==='PageUp'||e.key==='PageDown') ? shiftCalendarDate(dt,e.key==='PageUp'?-1:1)
  : null;
 if(!target)return;
 e.preventDefault();
 focusCalendarDate(target);
});
$('calendarBody').addEventListener('focusin',e=>{
 const region=calendarDates();
 if(region.contains(e.target)&&e.target.matches('button.day'))setDateTabStop(region,e.target);
});
$('calendarBody').addEventListener('focusout',e=>{
 const region=calendarDates();
 if(region.contains(e.target)&&!region.contains(e.relatedTarget))syncDateTabStop(false);
});
function renderCalendar(){
 refreshCalendarSubject();
 const week=$('days'),scroller=$('monthScroll'),dateSet=calendarDateSet();
 const wasOpen=!scroller.hidden;
 $('monthOverview').hidden=!detailed();
 document.querySelector('.calendar-section').classList.toggle('overview-active',detailed());
 if(detailed()){
  cancelMonthMotion();week.hidden=true;scroller.hidden=true;$('monthViewport').hidden=true;
  updateCalendarControls();
  renderMonthOverview($('monthOverview'),{month:viewMonth,schedule,calendarSubject,dateSet,makeDateButton,updateDateButton,subjectShortNames});
  syncDateTabStop();
  return;
 }
 if(!expanded){cancelMonthMotion();if(monthScrollFrame)cancelAnimationFrame(monthScrollFrame);monthScrollFrame=0}
 week.hidden=expanded;scroller.hidden=!expanded;$('monthViewport').hidden=!expanded;
 if(!expanded)monthTouching=false;
 updateCalendarControls();
 if(!expanded){
  const start=viewWeek;
  if(week.querySelector('.day')?.dataset.date===start){
   week.querySelectorAll('.day').forEach(btn=>updateDateButton(btn,dateSet));
  }else{
   clearSelectionMotion();
   const fragment=document.createDocumentFragment();
   for(let i=0;i<7;i++)fragment.append(makeDateButton(daysFrom(start,i),dateSet));
   week.replaceChildren(fragment);
  }
  scroller.replaceChildren();syncDateTabStop();return;
 }
 if(wasOpen&&scroller.children.length&&findMonthPanel(viewMonth)){
  scroller.querySelectorAll('.day').forEach(btn=>updateDateButton(btn,dateSet));syncDateTabStop();return;
 }
 cancelMonthMotion();
 const fragment=document.createDocumentFragment();
 for(let i=-2;i<=2;i++)fragment.append(makeMonthPanel(monthShift(viewMonth,i),dateSet));
 scroller.replaceChildren(fragment);
 scrollToMonth(viewMonth);
 syncDateTabStop();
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
 if(month!==viewMonth){viewMonth=month;updateCalendarControls();syncDateTabStop()}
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
 return renderScheduleView({schedule,selected,calendarSubject,refreshError},{cancelLessonMotion});
}

let refreshError=false,loadFlight=null,lastFetchAttempt=0;
function load({background=false}={}){
 if(loadFlight)return loadFlight;
 lastFetchAttempt=Date.now();
 const button=$('refresh');button.disabled=true;$('refreshLabel').textContent='Обновляем…';button.setAttribute('aria-busy','true');
 $('refreshStatus').textContent='Обновление расписания';
 loadFlight=(async()=>{
  let ok=false;
  try{
   const next=await fetchSchedule();
   if(!usableSchedule(next))throw Error('Расписание недоступно или некорректно');
   if(isOlderSchedule(next,schedule))throw Error('Получена устаревшая версия расписания');
   if(sameSchedule(next,schedule)&&!refreshError){ok=true;return ok}
   const hadContent=$('lessons').childElementCount>0;
   schedule=next;refreshError=false;
   const oldLessonHeight=measureLessonHeight();const changed=render();writeScheduleCache(next);if(!background&&hadContent&&changed)animateLessons(oldLessonHeight);
   ok=true;
  }catch(err){
   console.error(err);refreshError=true;
   if(!usableSchedule(schedule))schedule=readScheduleCache()||{group:'ИОЗ-231',status:'unavailable',entries:[],notices:[]};
   render();
  }finally{
   button.disabled=false;$('refreshLabel').textContent='Обновить';button.removeAttribute('aria-busy');
   $('refreshStatus').textContent=ok?'Расписание обновлено':usableSchedule(schedule)?'Не удалось обновить. Показано сохранённое расписание':'Не удалось загрузить расписание';
  }
  return ok;
 })().finally(()=>{loadFlight=null});
 return loadFlight;
}

function getState(){return {selected,expanded,viewMonth,viewWeek};}
const { clearSelectionMotion, animateSelection, clearWeekMotion, buildWeekPreview, trackWeekDrag, settleWeekPair, cancelCalendarAnimations, animateCalendar, captureMonthFold, playMonthFold, prepareCalendarAnimation, cancelLessonMotion, measureLessonHeight, animateLessons, captureWeekOpen, playMonthOpen, getWeekPreview }=createMotion({ $, getState, calendarDateSet, makeDateButton, findMonthPanel, monthViewportInset });
function haptic(){try{if(typeof navigator.vibrate==='function')navigator.vibrate(8)}catch{}}
function selectDate(dt,restoreFocus=false){
 if(dt===selected)return;
 viewWeek=monday(dt);
 if(detailed()){selected=dt;saveSelectedDate();haptic();render();if(restoreFocus)$('monthOverview').querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});return}
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 selected=dt;if(!expanded)viewMonth=selected.slice(0,7)+'-01';
 saveSelectedDate();haptic();const contentChanged=render();
 animateSelection();if(contentChanged)animateLessons(oldLessonHeight);
 if(restoreFocus)$(expanded?'monthScroll':'days').querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});
}
function returnToday(){
 const dt=todayMoscow();
 if(detailed()){selected=dt;viewWeek=monday(dt);viewMonth=dt.slice(0,7)+'-01';saveSelectedDate();render();alignOverviewWeek(dt);return}
 if(!expanded){
  if(selected===dt){viewWeek=monday(dt);renderCalendar()}
  else selectDate(dt);
  return;
 }
 cancelMonthMotion();
 const month=dt.slice(0,7)+'-01';
 if(!findMonthPanel(month)){viewMonth=month;renderCalendar()}
 selectDate(dt);
 revealCompactDate(dt,true);
}
function navigateWeek(delta,drag=0,velocity=0){
 if(expanded)return;
 const days=$('days'),width=days.clientWidth,slide=width>0&&!reducedMotion()&&typeof days.animate==='function';
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 const outgoing=slide?buildWeekPreview(-delta,true):null;
 selected=weekNavigationTarget(viewWeek,delta);
 viewWeek=monday(selected);
 viewMonth=selected.slice(0,7)+'-01';saveSelectedDate();haptic();const changed=render();
 if(outgoing){
  const start=drag+delta*width;
  settleWeekPair(start,0,drag,-delta*width,drag?weekSettleDuration(start,width,velocity):MOTION.week);
 }
 if(changed)animateLessons(oldLessonHeight);
}
function navigateMonth(delta){
 if(!expanded)return;
 const target=monthShift(viewMonth,delta);
 if(detailed()){viewMonth=target;const today=todayMoscow();selected=today.slice(0,7)===target.slice(0,7)?today:target;viewWeek=monday(selected);saveSelectedDate();render();alignOverviewWeek(selected);return}
 if(!findMonthPanel(target))extendMonths(delta<0);
 viewMonth=target;scrollToMonth(target,true);updateCalendarControls();syncDateTabStop();
}
$('prev').onclick=()=>navigateWeek(-1);
$('next').onclick=()=>navigateWeek(1);
$('today').onclick=returnToday;
$('monthPrev').onclick=()=>navigateMonth(-1);
$('monthNext').onclick=()=>navigateMonth(1);
$('agendaJump').onclick=()=>{
 const title=$('dateTitle');
 title.focus({preventScroll:true});
 title.scrollIntoView({block:'start',behavior:reducedMotion()?'instant':'smooth'});
};
function setMonthExpanded(value,keyboard=false){
 if(expanded===value)return;
 viewWeek=monday(selected);
 if(keyboard||monthMode==='long'){
  cancelCalendarAnimations();expanded=value;viewMonth=selected.slice(0,7)+'-01';renderCalendar();
  if(value){
   if(detailed())alignOverviewWeek(selected);
   else revealCompactDate(selected);
  }
  else if($('monthToggle').getBoundingClientRect().top<0)$('monthToggle').scrollIntoView({block:'start',behavior:'instant'});
  return;
 }
 if(!value){
  const height=prepareCalendarAnimation(),fold=captureMonthFold(selected);
  expanded=false;viewMonth=selected.slice(0,7)+'-01';renderCalendar();
  if(fold)playMonthFold(fold,height,false,0);else animateCalendar(0,height);
  return;
 }
 const height=prepareCalendarAnimation(),fold=captureWeekOpen();
 expanded=value;viewMonth=selected.slice(0,7)+'-01';
 renderCalendar();if(fold)playMonthOpen(fold,height);else{revealCompactDate(selected);animateCalendar(0,height)}
}
$('monthModes').addEventListener('click',e=>{
 const button=e.target.closest('button[data-mode]');
 if(!button||button.dataset.mode===monthMode)return;
 cancelCalendarAnimations();cancelMonthMotion();
 monthMode=button.dataset.mode;
 viewMonth=selected.slice(0,7)+'-01';
 renderCalendar();
 if(detailed())alignOverviewWeek(selected);
 else revealCompactDate(selected);
});
bindCalendarGestures({ $, getState, setMonthExpanded, navigateWeek, clearWeekMotion, clearSelectionMotion, trackWeekDrag, settleWeekPair, getWeekPreview });
let lastCalendarToday=todayMoscow();
function updateCalendarToday(){
 const current=todayMoscow();if(current===lastCalendarToday)return;
 const wasToday=selected===lastCalendarToday&&!expanded;lastCalendarToday=current;
 if(wasToday){selected=current;viewWeek=monday(current);viewMonth=current.slice(0,7)+'-01';saveSelectedDate();render()}
 else renderCalendar();
}
function backgroundCheck(minAge=120000){
 if(document.hidden||navigator.onLine===false||refresh.isBusy()||loadFlight||monthTouching)return;
 if(Date.now()-lastFetchAttempt>=minAge)load({background:true});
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

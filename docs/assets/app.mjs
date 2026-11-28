import { fmt, shortFmt, dnames, longNames, todayMoscow, date, iso, daysFrom, monday, weekNavigationTarget, monthFmt, capitalize, calendarLabel, plural, monthShift, subjectKey, calendarKind, calendarEntries, buildCalendarCounts, calendarCountLabel, emptyScheduleCopy } from './domain.mjs';
import { validDate, validTime, validStamp, fullCheckTime, usableSchedule, readScheduleCache, writeScheduleCache, fetchSchedule } from './data.mjs';

const $=id=>document.getElementById(id);
const h=s=>String(s??'').replace(/[&<>"']/g,a=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[a]));
const uiIcons={"practice":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m15 5 4 4M4 20l4.5-1 12-12a2.8 2.8 0 0 0-4-4l-12 12L4 20Z\"/></svg>","lecture":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 6c-2.5-2-6-2-10-1v14c4-1 7.5-1 10 1 2.5-2 6-2 10-1V5c-4-1-7.5-1-10 1v14\"/></svg>","room":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z\"/><circle cx=\"12\" cy=\"10\" r=\"2.5\"/></svg>","teacher":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"7\" r=\"4\"/><path d=\"M3 21v-2a6 6 0 0 1 6-6h6a6 6 0 0 1 6 6v2Z\"/></svg>","other":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><path d=\"M9 8h6m-6 4h6m-6 4h4\"/></svg>"};
function kindIcon(kind){return /практик|семинар|лаборатор/i.test(kind||'')?uiIcons.practice:/лекци/i.test(kind||'')?uiIcons.lecture:uiIcons.other}

const selectedStorageKey='ioz231:selectedDate';
function readSavedDate(){
 try{const value=sessionStorage.getItem(selectedStorageKey);if(value&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&iso(date(value))===value)return value}catch{}
 return todayMoscow();
}
function saveSelectedDate(){try{sessionStorage.setItem(selectedStorageKey,selected)}catch{}}
let selected=readSavedDate(),schedule=null,expanded=false,viewMonth=selected.slice(0,7)+'-01',calendarSubject='';
function updateCalendarControls(){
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
 $('monthPrev').hidden=!expanded;$('monthNext').hidden=!expanded;
}

function calendarIndicator(counts){
 if(!counts||!counts.some(Boolean))return '';
 const fills=['var(--lecture-fill)','var(--practice-fill)','var(--other-fill)'],inks=['var(--lecture-ink)','var(--practice-ink)','var(--other-ink)'];
 const parts=counts.map((n,k)=>({n,k})).filter(p=>p.n);
 const width=parts.length===1?18:parts.length===2?32:34,left=(34-width)/2,seg=width/parts.length;
 const shapes=parts.map(({n,k},i)=>{
  const x=left+i*seg,end=x+seg;
  let shape;
  if(parts.length===1)shape='<rect x="'+x+'" y="0" width="'+width+'" height="12" rx="6" fill="'+fills[k]+'"/>';
  else if(i===0)shape='<path d="M'+end+' 0 H'+(x+6)+' A6 6 0 0 0 '+(x+6)+' 12 H'+end+' Z" fill="'+fills[k]+'"/>';
  else if(i===parts.length-1)shape='<path d="M'+x+' 0 H'+(end-6)+' A6 6 0 0 1 '+(end-6)+' 12 H'+x+' Z" fill="'+fills[k]+'"/>';
  else shape='<rect x="'+x+'" y="0" width="'+seg+'" height="12" fill="'+fills[k]+'"/>';
  return shape+'<text x="'+(x+seg/2)+'" y="9" text-anchor="middle" font-size="'+(parts.length===3||n>9?'8':'9.5')+'" font-weight="600" fill="'+inks[k]+'">'+n+'</text>';
 }).join('');
 return '<svg viewBox="0 0 34 12" aria-hidden="true" focusable="false">'+shapes+'</svg>';
}
const subjectShortNames=new Map([
 ['история отечественной культуры','История культуры'],
 ['логика и теория аргументации','Логика'],
 ['методика обучения истории','Методика истории'],
 ['методика обучения обществознанию','Методика обществознания'],
 ['музейная педагогика','Музейная педагогика'],
 ['политология','Политология'],
 ['профессиональная этика преподавателя социально-гуманитарных дисциплин','Профессиональная этика'],
 ['кв образовательное пространство столичного мегаполиса','КВ Мегаполис'],
 ['кв организация проектной деятельности обучающихся при изучении обществознания','КВ Проектная деятельность']
]);
function updateSubjectStripEdges(){
 const list=$('calendarSubjectList'),track=$('calendarSubjectTrack');
 track.dataset.left=String(list.scrollLeft>2);
 track.dataset.right=String(list.scrollWidth-list.clientWidth-list.scrollLeft>2);
}
function updateSubjectToggleLabel(){
 const toggle=$('calendarSubjectToggle'),open=$('calendarSubjectStrip').dataset.open==='true';
 toggle.setAttribute('aria-label',(open?'Скрыть фильтр по предметам':'Показать фильтр по предметам')+(calendarSubject?'. '+toggle.title:''));
}
const subjectHintKey='ioz231:subjectFilterCoachSeen:v1';
let subjectHintSeen=false,subjectHintVisible=false;
try{subjectHintSeen=localStorage.getItem(subjectHintKey)==='1'}catch{}
function markSubjectHintSeen(){subjectHintSeen=true;try{localStorage.setItem(subjectHintKey,'1')}catch{}}
function dismissSubjectHint(){
 subjectHintVisible=false;markSubjectHintSeen();
 const hint=$('subjectHint'),toggle=$('calendarSubjectToggle');
 if(hint.contains(document.activeElement))toggle.focus({preventScroll:true});
 hint.hidden=true;$('calendarSubjectFilter').dataset.coach='false';
 toggle.removeAttribute('aria-describedby');
}
function syncSubjectHint(hasSubjects){
 if(calendarSubject||$('calendarSubjectStrip').dataset.open==='true'){if(subjectHintVisible)dismissSubjectHint();return}
 if(!hasSubjects||subjectHintSeen||subjectHintVisible)return;
 subjectHintVisible=true;markSubjectHintSeen();
 $('subjectHint').hidden=false;$('calendarSubjectFilter').dataset.coach='true';
 $('calendarSubjectToggle').setAttribute('aria-describedby','subjectHintCopy');
}
$('subjectHintDismiss').addEventListener('click',dismissSubjectHint);
document.addEventListener('pointerdown',e=>{
 if(subjectHintVisible&&!e.target.closest('#subjectHint,#calendarSubjectToggle,dialog'))dismissSubjectHint();
},{passive:true});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&subjectHintVisible&&!document.querySelector('dialog[open]')){
  e.preventDefault();e.stopPropagation();dismissSubjectHint();
 }
},true);
function revealSelectedSubject(smooth=true){
 const list=$('calendarSubjectList'),chip=list.querySelector('[aria-pressed="true"]');
 if($('calendarSubjectStrip').dataset.open!=='true'||!chip)return;
 const a=list.getBoundingClientRect(),b=chip.getBoundingClientRect();
 const max=Math.max(0,list.scrollWidth-list.clientWidth),inset=20;
 const delta=b.left<a.left+inset?b.left-a.left-inset:b.right>a.right-inset?b.right-a.right+inset:0;
 if(delta)list.scrollTo({left:Math.max(0,Math.min(max,list.scrollLeft+delta)),behavior:smooth&&!reducedMotion()?'smooth':'auto'});
 updateSubjectStripEdges();
}
function setSubjectStripOpen(open){
 const strip=$('calendarSubjectStrip'),toggle=$('calendarSubjectToggle');
 if(!open&&strip.contains(document.activeElement))toggle.focus({preventScroll:true});
 strip.dataset.open=String(open);strip.inert=!open;
 toggle.setAttribute('aria-expanded',String(open));
 updateSubjectToggleLabel();
 if(open){dismissSubjectHint();requestAnimationFrame(()=>{revealSelectedSubject(false);updateSubjectStripEdges()})}
}
function refreshCalendarSubject(){
 const list=$('calendarSubjectList'),options=new Map();
 for(const e of schedule?.entries||[]){const key=subjectKey(e.subject);if(key&&!options.has(key))options.set(key,String(e.subject).trim())}
 if(calendarSubject&&!options.has(calendarSubject))calendarSubject='';
 const labels=[...options].sort((a,b)=>a[1].localeCompare(b[1],'ru'));
 const fingerprint=JSON.stringify(labels);
 if(list.dataset.options!==fingerprint){
  const scroll=list.scrollLeft,fragment=document.createDocumentFragment();
  for(const [key,label] of labels){
   const chip=document.createElement('button');chip.type='button';chip.className='subject-chip';chip.dataset.subject=key;
   chip.textContent=subjectShortNames.get(key)||label;
   chip.title=key?label:'Все предметы';chip.setAttribute('aria-label',chip.title);fragment.append(chip);
  }
  list.replaceChildren(fragment);list.dataset.options=fingerprint;list.scrollLeft=scroll;
 }
 for(const chip of list.querySelectorAll('.subject-chip'))chip.setAttribute('aria-pressed',String(chip.dataset.subject===calendarSubject));
 $('calendarSubjectFilter').dataset.active=String(Boolean(calendarSubject));
 const toggle=$('calendarSubjectToggle');toggle.title=calendarSubject?'Предмет: '+options.get(calendarSubject):'Все предметы';
 updateSubjectToggleLabel();if($('calendarSubjectStrip').dataset.open==='true')requestAnimationFrame(updateSubjectStripEdges);
}
function chooseCalendarSubject(value){
 // Preserve selected day, month scroll and display mode when switching chips.
 dismissSubjectHint();
 if(value===calendarSubject)return;
 calendarSubject=value;
 const oldHeight=measureLessonHeight(),changed=render();
 if(changed)animateLessons(oldHeight);
 revealSelectedSubject();
}
$('calendarSubjectToggle').addEventListener('click',()=>setSubjectStripOpen($('calendarSubjectStrip').dataset.open!=='true'));
$('calendarSubjectList').addEventListener('scroll',updateSubjectStripEdges,{passive:true});
window.addEventListener('resize',updateSubjectStripEdges,{passive:true});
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
 btn.type='button';btn.className='day'+(current?' active':'')+(dt===now?' today':'')+(month&&dt.slice(0,7)!==month.slice(0,7)?' outside':'')+(calendarSubject&&!dateSet.has(dt)?' filtered-empty':'');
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
const MOTION={press:100,selection:230,week:270,open:280,close:260,month:260,lessons:220,ease:'cubic-bezier(.22,.72,.25,1)'};
const reducedMotion=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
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
function renderCalendar(){
 refreshCalendarSubject();
 const week=$('days'),scroller=$('monthScroll'),dateSet=calendarDateSet();
 const wasOpen=!scroller.hidden;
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
 if(!expanded||monthMotion)return;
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
 if (/^https:\/\/cloud\.mail\.ru\/public\/[\w-]+\/[\w-]+$/.test(schedule?.source)) {
  document.querySelectorAll('[data-source-link]').forEach(link=>{link.href=schedule.source});
 }
 renderCalendar();
 const d=date(selected),wd=longNames[d.getUTCDay()];
 $('dateTitle').textContent=`${fmt.format(d)}`;
 const lessons=calendarEntries(schedule?.entries||[],calendarSubject).filter(x=>x.date===selected).sort((a,b)=>a.time.localeCompare(b.time));
 const semesterStart=schedule?.semester_start||'';
 const semesterEnd=schedule?.semester_end||'';
 const finalBySubject=new Map();
 for(const entry of schedule?.entries||[]){
  if(entry.cancelled||!entry.subject||!entry.date)continue;
  if((semesterStart&&entry.date<semesterStart)||(semesterEnd&&entry.date>semesterEnd))continue;
  const key=String(entry.subject).trim().replace(/\s+/g,' ').toLocaleLowerCase('ru-RU');
  const previous=finalBySubject.get(key);
  if(!previous||entry.date>previous.date||(entry.date===previous.date&&String(entry.time||'')>String(previous.time||'')))finalBySubject.set(key,entry);
 }
 const groups=new Map();
 const cards=[];
 for(const e of lessons){
  const key=e.parallel_id && JSON.stringify([e.parallel_id,e.time,e.end]);
  if(key && groups.has(key)){
   groups.get(key).push(e);
  }else{
   const variants=[e];
   cards.push(variants);
   if(key)groups.set(key,variants);
  }
 }
 const activeCount=(buildCalendarCounts(lessons).get(selected)||[]).reduce((total,n)=>total+n,0);
 const countEl=$('count');
 const totalCount=(buildCalendarCounts((schedule?.entries||[]).filter(e=>e.date===selected)).get(selected)||[]).reduce((total,n)=>total+n,0);
 if(calendarSubject&&usableSchedule(schedule)){
  let reset=countEl.querySelector('.filter-reset');
  if(!reset){
   reset=document.createElement('button');reset.type='button';reset.className='filter-reset';
   reset.innerHTML='<span></span><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><path d="m4 4 8 8m0-8-8 8"/></svg>';
   reset.onclick=()=>{chooseCalendarSubject('');$('calendarSubjectToggle').focus({preventScroll:true})};
   countEl.replaceChildren(reset);
  }
  reset.firstElementChild.textContent=activeCount+' из '+totalCount+' '+(totalCount%10===1&&totalCount%100!==11?'занятия':'занятий');
  reset.setAttribute('aria-label',activeCount+' из '+totalCount+' занятий. Сбросить фильтр по предмету');
  reset.title='Сбросить фильтр по предмету';
 }else countEl.textContent=cards.length?`${activeCount} ${plural(activeCount)}`:'';

 let banner='';
 if(!schedule||schedule.status==='unavailable'){
  banner='<div class="alert danger"><strong>Не удалось загрузить расписание</strong>Проверь интернет и обнови страницу.</div>';
 }else if(!schedule.vk_ok){
  banner='<div class="alert"><strong>Изменения ВКонтакте пока не подключены</strong>Показано основное расписание из Excel. Переносы и отмены из постов пока не учитываются.</div>';
 }else if(schedule.source_live===false && (schedule.errors||[]).some(x=>x.startsWith('Источник Excel:'))){
  banner='<div class="alert"><strong>Excel пока не удалось перепроверить</strong>Показана последняя сохранённая версия исходного расписания. Новые правки самой таблицы могут отсутствовать.</div>';
 }else if(schedule.warnings?.length){
  banner=`<div class="alert"><strong>Есть замечания при загрузке</strong>${h(schedule.warnings[0])}</div>`;
 } 
 const checked=fullCheckTime(schedule);
 const age=checked?Math.max(0,Date.now()-Date.parse(checked)):Infinity;
 if(usableSchedule(schedule)&&age>=24*3600000){
  banner+='<div class="alert'+(age>=48*3600000?' danger':'')+'"><strong>'+(checked?'Источники давно не проверялись':'Точное время проверки неизвестно')+'</strong>Перед занятиями сверь расписание с официальными источниками.</div>';
 }
 if((schedule?.notices||[]).some(n=>n.date===selected||n.lesson_dates?.includes(selected)))banner+='<div class="alert"><strong>Есть изменения, требующие проверки</strong>Сверь их с официальным источником в разделе ниже расписания.</div>';
 if(refreshError&&usableSchedule(schedule))banner='<div class="alert"><strong>Не удалось обновить расписание</strong>Показана последняя сохранённая версия. Проверь подключение и попробуй снова.</div>'+banner;
 $('banner').innerHTML=banner;
 const list=$('lessons'),nextList=document.createElement('div');
 if(!lessons.length){
  const {title,msg}=emptyScheduleCopy(schedule,selected,semesterStart,semesterEnd,calendarSubject);
  const empty=document.createElement('div');empty.className='empty';
  empty.innerHTML=`<div class="symbol" aria-hidden="true">☕</div><strong>${h(title)}</strong><p>${h(msg)}</p>`;nextList.append(empty);
 }else for(const variants of cards){
  const e=variants[0];
  const el=document.createElement('article');
  el.className='lesson'+(variants.every(v=>v.cancelled)?' cancelled':'');
  const sections=variants.map(e=>{
  const subjectKey=String(e.subject||'').trim().replace(/\s+/g,' ').toLocaleLowerCase('ru-RU');
  const finalBadge=!e.cancelled&&finalBySubject.get(subjectKey)===e?'<div class="final-semester-badge"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 21V4m0 0c5-4 9 4 14 0v11c-5 4-9-4-14 0"/></svg><span class="final-label">Заключительная пара в семестре</span></div>':'';
  const previousSlot=e.previous_date&&e.previous_date!==e.date
   ?`${shortFmt.format(date(e.previous_date))}, ${e.previous_time}`:e.previous_time;
  let flag='';
  if(e.cancelled)flag='Отменена';
  else if(previousSlot)flag=`Перенос с ${previousSlot}`;
  else if(e.previous_room)flag=`Смена аудитории: ${e.previous_room} → ${e.room}`;
  else if(e.previous_room===''&&e.room)flag=`Новая аудитория: ${e.room}`;
  else if(e.changed)flag='Изменено';
  const changeIcon=e.cancelled?'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/></svg>':'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 7a9 9 0 0 0-15-2L2 8m0-5v5h5M4 17a9 9 0 0 0 15 2l3-3m0 5v-5h-5"/></svg>';
  const flagContent=flag?(e.change_url&&/^https:\/\/vk\.com\/wall-?\d+_\d+$/.test(e.change_url)?`<a href="${e.change_url}" class="change-badge" target="_blank" rel="noopener">${changeIcon}<span class="change-label">${h(flag)}</span><span class="change-link-arrow" aria-hidden="true">↗</span></a>`:`<span class="change-badge">${changeIcon}<span class="change-label">${h(flag)}</span></span>`):'';
  return `<section class="lesson-option"><div class="subject">${h(e.subject)}</div><div class="details"><span class="chip${calendarKind(e.kind)===0?' calendar-kind-lecture':calendarKind(e.kind)===1?' calendar-kind-practice':''}">${kindIcon(e.kind)}${h(e.kind||'Занятие')}</span>${e.room?`<span class="chip room">${uiIcons.room}Ауд. ${h(e.room)}</span>`:''}</div>${e.teacher?`<div class="teacher">${uiIcons.teacher}<span>${h(e.teacher)}</span></div>`:''}${flagContent}${finalBadge}</section>`;
  }).join('');
  el.innerHTML=`<div><div class="time-start">${h(e.time)}</div><div class="time-end">${e.end?h(e.end):'время уточняется'}</div></div><div>${sections}</div>`;
  nextList.append(el);
 }
 const lessonsChanged=list.innerHTML!==nextList.innerHTML;
 if(lessonsChanged){cancelLessonMotion();list.replaceChildren(...nextList.childNodes)}
 syncSubjectHint($('calendarSubjectList').childElementCount>0);
 const tags=[];
 if(!schedule||schedule.status==='unavailable'){
  tags.push('<span class="source-tag bad">Расписание недоступно</span>');
 }else{
  tags.push(schedule.source_live===true?'<span class="source-tag good"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg><span>Расписание загружено из официальной таблицы ИГН</span></span>':'<span class="source-tag warn">Показано сохранённое расписание из таблицы ИГН</span>');
  tags.push(schedule.vk_ok===true?'<span class="source-tag good"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg><span>Замены и переносы занятий проверены по публикациям группы «Деканат ИГН» ВКонтакте</span></span>':'<span class="source-tag bad">Не удалось проверить изменения в группе «Деканат ИГН» ВКонтакте</span>');
 }
 $('verification').innerHTML=tags.join('');
 const review=(schedule?.notices||[]).filter(n=>n.date===selected || n.lesson_dates?.includes(selected));$('reviewSection').hidden=!review.length;$('reviewLabel').textContent=`Требуют проверки (${review.length})`;
 $('reviews').innerHTML=review.slice(0,30).map(x=>`<div class="review"><strong>${h(x.reason||'Изменение требует проверки')}</strong><p>${h(x.text||'')}</p>${x.url&&/^https:\/\/vk\.com\/wall-?\d+_\d+$/.test(x.url)?`<a target="_blank" rel="noopener" href="${x.url}">Посмотреть пост ↗</a>`:''}</div>`).join('');
 const stamp=fullCheckTime(schedule);
 $('updated').textContent=stamp?new Intl.DateTimeFormat('ru-RU',{timeZone:'Europe/Moscow',day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit'}).format(new Date(stamp)):'Точное время неизвестно';
 if(stamp&&(!schedule.source_live||!schedule.vk_ok))$('updated').textContent+=' · последняя успешная проверка обоих источников';
 return lessonsChanged;
}
let refreshError=false,loadFlight=null,lastFetchAttempt=0;
function load(){
 if(loadFlight)return loadFlight;
 lastFetchAttempt=Date.now();
 const button=$('refresh');button.disabled=true;$('refreshLabel').textContent='Обновляем…';button.setAttribute('aria-busy','true');
 $('refreshStatus').textContent='Обновление расписания';
 loadFlight=(async()=>{
  let ok=false;
  try{
   const next=await fetchSchedule();
   if(!usableSchedule(next))throw Error('Расписание недоступно или некорректно');
   const hadContent=$('lessons').childElementCount>0;
   schedule=next;refreshError=false;
   const oldLessonHeight=measureLessonHeight();const changed=render();writeScheduleCache(next);if(hadContent&&changed)animateLessons(oldLessonHeight);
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

function haptic(){try{if(typeof navigator.vibrate==='function')navigator.vibrate(8)}catch{}}
let selectionMotion=null,weekMotion=null,weekPreview=null,weekPreviewMotion=null,lessonHeightMotion=null,calendarFold=null;
function clearSelectionMotion(){
 const current=selectionMotion;selectionMotion=null;current?.cancel();
}
function animateSelection(){
 clearSelectionMotion();
 if(reducedMotion())return;
 const number=$(expanded?'monthScroll':'days').querySelector('.day.active strong');
 if(!number||typeof number.animate!=='function')return;
 const a=number.animate([{transform:'scale(.92)'},{transform:'scale(1)'}],{duration:MOTION.selection,easing:MOTION.ease});
 selectionMotion=a;a.onfinish=()=>{if(selectionMotion===a)selectionMotion=null};
}
function clearWeekMotion(){
 const days=$('days');if(weekMotion){const a=weekMotion;weekMotion=null;a.cancel()}
 if(weekPreviewMotion){weekPreviewMotion.cancel();weekPreviewMotion=null}
 if(weekPreview){weekPreview.remove();weekPreview=null}
 days.style.transform='';$('calendarBody').classList.remove('is-week-moving');
}
function weekTranslate(x){return 'translate3d('+x+'px,0,0)'}
function buildWeekPreview(delta,copyCurrent=false){
 if(weekPreview)weekPreview.remove();
 const days=$('days'),row=document.createElement('div');
 row.className='days week-swipe-preview';row.dataset.direction=String(delta);
 row.setAttribute('aria-hidden','true');row.setAttribute('inert','');
 row.style.left=days.offsetLeft+'px';row.style.top=days.offsetTop+'px';row.style.width=days.clientWidth+'px';
 if(copyCurrent){
  for(const button of days.querySelectorAll('.day')){const clone=button.cloneNode(true);clone.tabIndex=-1;row.append(clone)}
 }else{
  const target=weekNavigationTarget(selected,delta),start=monday(target),dateSet=calendarDateSet();
  for(let i=0;i<7;i++){
   const dt=daysFrom(start,i),button=makeDateButton(dt,dateSet);
   button.classList.toggle('active',dt===target);button.setAttribute('aria-pressed',String(dt===target));button.tabIndex=-1;row.append(button);
  }
 }
 $('calendarBody').append(row);weekPreview=row;return row;
}
function trackWeekDrag(offset){
 const days=$('days'),width=days.clientWidth,delta=offset<0?1:-1;
 $('calendarBody').classList.add('is-week-moving');
 if(!weekPreview||weekPreview.dataset.direction!==String(delta))buildWeekPreview(delta);
 days.style.transform=weekTranslate(offset);
 weekPreview.style.transform=weekTranslate(offset+delta*width);
}
function settleWeekPair(from,to,previewFrom,previewTo,duration){
 const days=$('days'),preview=weekPreview;
 if(reducedMotion()||typeof days.animate!=='function'||!preview){clearWeekMotion();return}
 $('calendarBody').classList.add('is-week-moving');
 const options={duration,easing:'cubic-bezier(.22,.72,.25,1)',fill:'both'};
 const a=days.animate([{transform:weekTranslate(from)},{transform:weekTranslate(to)}],options);
 weekPreviewMotion=preview.animate([{transform:weekTranslate(previewFrom)},{transform:weekTranslate(previewTo)}],options);
 weekMotion=a;
 a.onfinish=()=>{if(weekMotion===a)clearWeekMotion()};
}
function cancelCalendarAnimations(){
 clearCalendarFold();clearWeekMotion();clearSelectionMotion();
 const body=$('calendarBody');
 for(const a of body.getAnimations?.()||[])if(a.id==='calendar-height')a.cancel();
}
function animateWeekFrom(offset,duration=MOTION.week){
 const days=$('days');clearWeekMotion();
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
   run(number,[{transform:'translate('+dx+'px,'+dy+'px)'},{transform:'translate(0,0)'}],travel);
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
 const a=list.animate([{opacity:.88,transform:'translate3d(0,4px,0)'},{opacity:1,transform:'translate3d(0,0,0)'}],{duration:MOTION.lessons,easing:MOTION.ease});a.id='lesson-change';
 if(!Number.isFinite(oldHeight)||oldHeight<=0||Math.abs(endHeight-oldHeight)<3)return;
 viewport.classList.add('is-resizing');
 const height=viewport.animate([{height:oldHeight+'px'},{height:endHeight+'px'}],{duration:260,easing:MOTION.ease});
 lessonHeightMotion=height;
 const finish=()=>{if(lessonHeightMotion===height){lessonHeightMotion=null;viewport.classList.remove('is-resizing')}};
 height.onfinish=finish;height.oncancel=finish;
}
function selectDate(dt,restoreFocus=false){
 if(dt===selected)return;
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 selected=dt;if(!expanded)viewMonth=selected.slice(0,7)+'-01';
 saveSelectedDate();haptic();const contentChanged=render();
 animateSelection();if(contentChanged)animateLessons(oldLessonHeight);
 if(restoreFocus)$(expanded?'monthScroll':'days').querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});
}
function returnToday(){
 const dt=todayMoscow();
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
function weekSettleDuration(distance,width,velocity=0){
 if(!width)return MOTION.week;
 return Math.round(Math.max(150,Math.min(290,175+110*Math.min(1,Math.abs(distance)/width)-40*Math.min(2,Math.abs(velocity)))));
}
function navigateWeek(delta,drag=0,velocity=0){
 if(expanded)return;
 const days=$('days'),width=days.clientWidth,slide=width>0&&!reducedMotion()&&typeof days.animate==='function';
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 const outgoing=slide?buildWeekPreview(-delta,true):null;
 selected=weekNavigationTarget(selected,delta);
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
 if(!findMonthPanel(target))extendMonths(delta<0);
 viewMonth=target;scrollToMonth(target,true);updateCalendarControls();
}
$('prev').onclick=()=>navigateWeek(-1);
$('next').onclick=()=>navigateWeek(1);
$('today').onclick=returnToday;
$('monthPrev').onclick=()=>navigateMonth(-1);
$('monthNext').onclick=()=>navigateMonth(1);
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
 const chosen=findMonthPanel(viewMonth)?.querySelector('[data-date="'+selected+'"]'),row=chosen?.closest('.month-week-row');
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
 run(viewport,[{opacity:.05},{opacity:1}],{duration:220,easing:'ease-out',fill:'both'});
 const height=run(body,[{height:oldHeight+'px',overflow:'hidden'},{height:endHeight+'px',overflow:'hidden'}],options);height.id='calendar-height';
 height.onfinish=()=>{if(calendarFold===fold)clearCalendarFold()};
 fold.timer=setTimeout(()=>{if(calendarFold===fold)clearCalendarFold()},duration+80);
}
function setMonthExpanded(value){
 if(expanded===value)return;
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
const monthButton=$('monthToggle');
let foldGesture=null,foldSuppressUntil=0;
 monthButton.onclick=e=>{if(e.detail!==0&&Date.now()<foldSuppressUntil){e.preventDefault();return}setMonthExpanded(!expanded)};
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
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&expanded&&!document.querySelector('.m5-dialog[open]')){setMonthExpanded(false);monthButton.focus()}});
function calendarKeydown(e){
 if(expanded&&(e.key==='PageUp'||e.key==='PageDown')){
  e.preventDefault();navigateMonth(e.key==='PageUp'?-1:1);
  findMonthPanel(viewMonth)?.querySelector('.day:not(.outside)')?.focus({preventScroll:true});return;
 }
 const current=e.target.closest('[data-date]');
 if(!current)return;
 const offsets={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7};
 if(!Object.hasOwn(offsets,e.key))return;
 const target=daysFrom(current.dataset.date,offsets[e.key]);
 const region=expanded?$('monthScroll'):$('days');
 const matches=[...region.querySelectorAll('[data-date="'+target+'"]')];
 const next=matches.find(el=>!el.classList.contains('outside'))||matches[0];
 if(next){e.preventDefault();next.focus({preventScroll:!expanded})}
}
$('days').addEventListener('keydown',calendarKeydown);
$('monthScroll').addEventListener('keydown',calendarKeydown);
let swipe=null,suppressTapUntil=0,weekDragFrame=0;
function stopWeekDragFrame(){if(weekDragFrame)cancelAnimationFrame(weekDragFrame);weekDragFrame=0}
function dragWeek(dx){
 const width=$('days').clientWidth;
 return Math.sign(dx)*Math.min(Math.abs(dx),width);
}
function endWeekDrag(commit=false,dx=0){
 const current=swipe;swipe=null;stopWeekDragFrame();
 if(!current||current.axis!=='horizontal')return;
 const offset=current.offset||0;
 suppressTapUntil=Date.now()+350;
 if(commit)navigateWeek(dx<0?1:-1,offset,current.velocity||0);
 else if(offset&&weekPreview){
  const shift=Number(weekPreview.dataset.direction)*$('days').clientWidth;
  settleWeekPair(offset,0,offset+shift,shift,Math.min(200,weekSettleDuration(offset,$('days').clientWidth,current.velocity||0)));
 }else clearWeekMotion();
}
$('days').addEventListener('touchstart',e=>{
 if(swipe)endWeekDrag();suppressTapUntil=0;
 swipe=e.touches.length===1?{x:e.touches[0].clientX,y:e.touches[0].clientY,axis:null,offset:0,start:performance.now(),lastX:e.touches[0].clientX,lastTime:performance.now(),velocity:0}:null;
},{passive:true});
$('days').addEventListener('touchmove',e=>{
 if(!swipe)return;
 if(e.touches.length!==1){endWeekDrag();swipe=null;return}
 const dx=e.touches[0].clientX-swipe.x,dy=e.touches[0].clientY-swipe.y,now=performance.now();
  const elapsed=now-swipe.lastTime;if(elapsed>0){swipe.velocity=.55*swipe.velocity+.45*(e.touches[0].clientX-swipe.lastX)/elapsed;swipe.lastX=e.touches[0].clientX;swipe.lastTime=now;}
 if(!swipe.axis){
  if(Math.abs(dy)>12&&Math.abs(dy)>=Math.abs(dx))swipe.axis='vertical';
  else if(Math.abs(dx)>12&&Math.abs(dx)>Math.abs(dy)*1.5){swipe.axis='horizontal';clearWeekMotion();clearSelectionMotion()}
 }
 if(swipe.axis==='horizontal'&&!reducedMotion()){
  swipe.offset=dragWeek(dx);
  if(!weekDragFrame)weekDragFrame=requestAnimationFrame(()=>{weekDragFrame=0;if(swipe?.axis==='horizontal')trackWeekDrag(swipe.offset)});
 }
},{passive:true});
$('days').addEventListener('touchend',e=>{
 if(!swipe||e.changedTouches.length!==1){endWeekDrag();swipe=null;return}
 const t=e.changedTouches[0],dx=t.clientX-swipe.x,dy=t.clientY-swipe.y,elapsed=Math.max(1,performance.now()-swipe.start);
 if(performance.now()-swipe.lastTime>100)swipe.velocity=0;
  const commit=swipe.axis==='horizontal'&&Math.abs(dx)>Math.abs(dy)*1.5&&(Math.abs(dx)>45||(Math.abs(dx)>25&&Math.sign(dx)*swipe.velocity>.45));
 endWeekDrag(commit,dx);swipe=null;
},{passive:true});
$('days').addEventListener('touchcancel',()=>{endWeekDrag();swipe=null},{passive:true});
$('days').addEventListener('click',e=>{if(e.detail!==0&&Date.now()<suppressTapUntil){e.preventDefault();e.stopPropagation()}},true);
$('refresh').onclick=()=>startRefresh(window.scrollY<=1,true);
let lastCalendarToday=todayMoscow();
function updateCalendarToday(){
 const current=todayMoscow();if(current===lastCalendarToday)return;
 const wasToday=selected===lastCalendarToday&&!expanded;lastCalendarToday=current;
 if(wasToday){selected=current;viewMonth=current.slice(0,7)+'-01';saveSelectedDate();render()}
 else renderCalendar();
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden){updateCalendarToday();if(Date.now()-lastFetchAttempt>=60000&&!refreshBusy)load()}});
window.addEventListener('pageshow',updateCalendarToday);
setInterval(()=>{if(!document.hidden)updateCalendarToday()},60000);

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
const initialBuild=document.querySelector('meta[name="app-build"]')?.content;
async function hasNewInterface(){
 if(navigator.onLine===false)return false;
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),2200);
 try{
  const response=await fetch('./index.html?interface='+Date.now(),{cache:'no-store',signal:controller.signal});
  if(!response.ok)return false;
  const next=new DOMParser().parseFromString(await response.text(),'text/html');
  const build=next.querySelector('meta[name="app-build"]')?.content;
  return Boolean(build&&build!=='dev'&&build!==initialBuild);
 }catch{return false}finally{clearTimeout(timeout)}
}
async function startRefresh(showRing=true,checkInterface=false){
 if(refreshBusy)return;
 refreshBusy=true;pullGesture=null;clearTimeout(refreshCollapseTimer);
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
  if(newInterface&&ok){
   saveSelectedDate();$('refreshStatus').textContent='Доступна новая версия приложения';
   const url=new URL(window.location.href);url.searchParams.set('v',String(Date.now()));
   window.location.replace(url.href);return;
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
  resetPull(true);refreshBusy=false;
 }
}
function canPull(target){
 if(document.querySelector('.m5-dialog[open]')||target.closest('.m5-dialog'))return false;
 return window.scrollY<=1&&!target.closest('input,textarea,select,[contenteditable],#monthScroll,#calendarSubjectStrip,#calendarSubjectToggle,#monthToggle');
}
document.addEventListener('touchstart',event=>{
 if(refreshBusy)return;
 if(event.touches.length!==1){if(pullGesture?.active)resetPull();pullGesture=null;return}
 pullSuppressUntil=0;pullGesture=null;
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
 if(event.cancelable)event.preventDefault();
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
document.addEventListener('click',event=>{
 if(event.detail!==0&&Date.now()<pullSuppressUntil){event.preventDefault();event.stopPropagation()}
},true);
const cachedSchedule=readScheduleCache();
if(cachedSchedule){schedule=cachedSchedule;render()}
load();


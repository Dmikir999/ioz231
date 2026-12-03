import { renderMonthOverview } from './month-overview.mjs';
import { createMotion, MOTION, reducedMotion, weekSettleDuration } from './motion.mjs';
import { bindCalendarGestures } from './gestures.mjs';
import { createRefresh } from './refresh.mjs';
import { renderScheduleView } from './schedule-view.mjs';
import { fmt, shortFmt, dnames, longNames, todayMoscow, date, iso, daysFrom, monday, weekNavigationTarget, monthFmt, capitalize, calendarLabel, plural, monthShift, subjectKey, calendarKind, calendarEntries, buildCalendarCounts, calendarCountLabel, emptyScheduleCopy } from './domain.mjs';
import { validDate, validTime, validStamp, fullCheckTime, usableSchedule, readScheduleCache, writeScheduleCache, fetchSchedule, isOlderSchedule, sameSchedule } from './data.mjs';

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
 // iPhone uses a genuine HTML select, allowing WebKit to present its system picker.
 const iphonePicker=/iPhone|iPod/i.test(navigator.userAgent)&&/AppleWebKit/i.test(navigator.userAgent);
 function nativePicker(buttonId,id,label,options,change){
  if(!iphonePicker)return null;
  const button=$(buttonId),host=button.parentElement,picker=document.createElement('select');
  picker.id=id;picker.setAttribute('aria-label',label);
  picker.style.cssText='position:absolute;inset:0 auto auto 0;width:44px;height:44px;opacity:0;z-index:2;cursor:pointer;font-size:16px;margin:0;padding:0;';
  // The host may be larger than the button; anchor the select to the button itself.
  button.style.position='relative';
  button.insertAdjacentElement('afterend',picker);
  const position=()=>{picker.style.left=button.offsetLeft+'px';picker.style.top=button.offsetTop+'px';picker.style.width=button.offsetWidth+'px';picker.style.height=button.offsetHeight+'px'};
  position();if(typeof ResizeObserver==='function'){const observer=new ResizeObserver(position);observer.observe(button);observer.observe(host)}window.addEventListener('resize',position,{passive:true});
  button.tabIndex=-1;button.setAttribute('aria-hidden','true');
  picker.replaceChildren(...options.map(([value,text])=>new Option(text,value)));
  picker.addEventListener('change',()=>change(picker.value));
  return picker;
 }
 const nativeView=nativePicker('viewToggle','nativeViewPicker','Вид календаря',[['short','Компактный'],['long','Подробный']],value=>chooseMonthMode(value));
 const nativeSubject=nativePicker('calendarSubjectToggle','nativeSubjectPicker','Фильтр по предметам',[['','Все предметы']],value=>chooseCalendarSubject(value));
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
 if(chip.offsetTop<list.scrollTop||chip.offsetTop+chip.offsetHeight>list.scrollTop+list.clientHeight)list.scrollTop=chip.offsetTop;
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
 if(open){setViewMenu(false);dismissSubjectHint();requestAnimationFrame(()=>{revealSelectedSubject(false);updateSubjectStripEdges()})}
}
function refreshCalendarSubject(){
 const list=$('calendarSubjectList'),options=new Map();
 for(const e of schedule?.entries||[]){const key=subjectKey(e.subject);if(key&&!options.has(key))options.set(key,String(e.subject).trim())}
 if(calendarSubject&&!options.has(calendarSubject))calendarSubject='';
 const labels=[['','Все предметы'],...[...options].sort((a,b)=>a[1].localeCompare(b[1],'ru'))];
 const fingerprint=JSON.stringify(labels);
 if(nativeSubject){if(nativeSubject.dataset.options!==fingerprint){nativeSubject.replaceChildren(...labels.map(([key,label])=>new Option(label,key)));nativeSubject.dataset.options=fingerprint;}nativeSubject.value=calendarSubject;}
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
 const chip=e.target.closest('.subject-chip');if(chip){chooseCalendarSubject(chip.dataset.subject===calendarSubject?'':chip.dataset.subject);setSubjectStripOpen(false);$('calendarSubjectToggle').focus({preventScroll:true})}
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

function getState(){return {selected,expanded,viewMonth,detailed:detailed()};}
function renderDetailedPreview(root,target){renderMonthOverview(root,{month:target.slice(0,7)+'-01',weekStart:monday(target),selected:target,schedule,calendarSubject,dateSet:calendarDateSet(),makeDateButton,updateDateButton,subjectShortNames});for(const b of root.querySelectorAll('.day')){b.classList.toggle('active',b.dataset.date===target);b.setAttribute('aria-pressed',String(b.dataset.date===target))}}
const { clearSelectionMotion, captureSelection, animateSelection, clearWeekMotion, buildWeekPreview, trackWeekDrag, settleWeekPair, cancelCalendarAnimations, animateCalendar, captureMonthFold, playMonthFold, prepareCalendarAnimation, cancelLessonMotion, measureLessonHeight, animateLessons, captureWeekOpen, playMonthOpen, getWeekPreview }=createMotion({ $, getState, calendarDateSet, makeDateButton, findMonthPanel, monthViewportInset, renderDetailedPreview });
function haptic(){try{if(typeof navigator.vibrate==='function')navigator.vibrate(8)}catch{}}
function selectDate(dt,restoreFocus=false){
 if(dt===selected)return;
 const previousSelection=captureSelection();
 if(detailed()){const oldHeight=measureLessonHeight();prepareCalendarAnimation();selected=dt;if(!expanded)viewMonth=dt.slice(0,7)+'-01';saveSelectedDate();haptic();const changed=render();animateSelection(previousSelection);if(changed)animateLessons(oldHeight);if(restoreFocus)$('monthOverview').querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});return}
 const oldLessonHeight=measureLessonHeight();
 prepareCalendarAnimation();
 selected=dt;if(!expanded)viewMonth=selected.slice(0,7)+'-01';
 saveSelectedDate();haptic();const contentChanged=render();
 animateSelection(previousSelection);if(contentChanged)animateLessons(oldLessonHeight);
 if(restoreFocus)$(expanded?'monthScroll':'days').querySelector('[data-date="'+selected+'"]')?.focus({preventScroll:true});
}
function returnToday(){
 const dt=todayMoscow();
 if(detailed()){const previousSelection=captureSelection();const oldHeight=measureLessonHeight();prepareCalendarAnimation();selected=dt;viewMonth=dt.slice(0,7)+'-01';saveSelectedDate();const changed=render();if(expanded)detailedScrollTo(viewMonth);animateSelection(previousSelection);if(changed)animateLessons(oldHeight);return}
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

document.addEventListener('pointerdown',e=>{if($('calendarSubjectStrip').dataset.open==='true'&&!e.target.closest('#calendarSubjectStrip,#calendarSubjectToggle'))setSubjectStripOpen(false)},{passive:true});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('calendarSubjectStrip').dataset.open==='true'){e.preventDefault();e.stopImmediatePropagation();setSubjectStripOpen(false);$('calendarSubjectToggle').focus({preventScroll:true})}},true);

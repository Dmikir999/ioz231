import { nativePicker } from './native-picker.mjs';
import { reducedMotion } from './motion.mjs';

export const subjectShortNames=new Map([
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

export function createSubjectFilter({ $, getIndex, getSubject, setSubject, onOpen, onSelectionChange }){
 const picker=nativePicker($('calendarSubjectToggle'),'nativeSubjectPicker','Фильтр по предметам',[['','Все предметы']],chooseCalendarSubject);
 picker?.addEventListener('pointerdown',dismissSubjectHint,{passive:true});
 function updateSubjectStripEdges(){
  const list=$('calendarSubjectList'),track=$('calendarSubjectTrack');
  track.dataset.left=String(list.scrollLeft>2);
  track.dataset.right=String(list.scrollWidth-list.clientWidth-list.scrollLeft>2);
 }
 function updateSubjectToggleLabel(){
  const toggle=$('calendarSubjectToggle'),open=$('calendarSubjectStrip').dataset.open==='true';
  toggle.setAttribute('aria-label',(open?'Скрыть фильтр по предметам':'Показать фильтр по предметам')+(getSubject()?'. '+toggle.title:''));
 }
 const subjectHintKey='ioz231:subjectFilterCoachSeen:v1';
 let subjectVisitRecorded=false,subjectHintVisible=false;
 // Count only the first render with subjects per page load, including cached schedules.
 function isSecondVisit(){
  if(subjectVisitRecorded)return false;
  subjectVisitRecorded=true;
  try{
   const state=localStorage.getItem(subjectHintKey);
   if(state===null)localStorage.setItem(subjectHintKey,'visited');
   return state==='visited';
  }catch{return false}
 }
 function markSubjectHintSeen(){try{localStorage.setItem(subjectHintKey,'1')}catch{}}
 function dismissSubjectHint(){
  subjectHintVisible=false;markSubjectHintSeen();
  const hint=$('subjectHint'),toggle=$('calendarSubjectToggle');
  if(hint.contains(document.activeElement))toggle.focus({preventScroll:true});
  hint.hidden=true;$('calendarSubjectFilter').dataset.coach='false';
  toggle.removeAttribute('aria-describedby');
 }
 function syncSubjectHint(hasSubjects){
  if(getSubject()||$('calendarSubjectStrip').dataset.open==='true'){if(subjectHintVisible)dismissSubjectHint();return}
  if(!hasSubjects||subjectHintVisible||!isSecondVisit())return;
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
  if(open){onOpen();dismissSubjectHint();requestAnimationFrame(()=>{revealSelectedSubject(false);updateSubjectStripEdges()})}
 }
 function refreshCalendarSubject(){
  const list=$('calendarSubjectList');
  const { subjects: options, labels, labelsKey: fingerprint } = getIndex();
  const current=getSubject();
  if(current){
   const valid=new Set([...current].filter(key=>options.has(key)));
   if(valid.size!==current.size)setSubject(valid.size?valid:null);
  }
  const selected=getSubject();
  if(list.dataset.options!==fingerprint){
   const scroll=list.scrollLeft,fragment=document.createDocumentFragment();
   for(const [key,label] of labels){
    const chip=document.createElement('button');chip.type='button';chip.className='subject-chip';chip.dataset.subject=key;
    chip.textContent=subjectShortNames.get(key)||label;
    chip.title=key?label:'Все предметы';chip.setAttribute('aria-label',chip.title);fragment.append(chip);
   }
   list.replaceChildren(fragment);list.dataset.options=fingerprint;list.scrollLeft=scroll;
  }
  for(const chip of list.querySelectorAll('.subject-chip'))chip.setAttribute('aria-pressed',String(selected?selected.has(chip.dataset.subject):!chip.dataset.subject));
  $('calendarSubjectFilter').dataset.active=String(Boolean(getSubject()));
  const toggle=$('calendarSubjectToggle');toggle.title=selected?'Выбрано: '+[...selected].map(key=>subjectShortNames.get(key)||options.get(key)).join(', '):'Все предметы';
  if(picker){
   if(picker.dataset.options!==fingerprint){
    picker.replaceChildren(...labels.map(([key,label])=>new Option(label,key)));
    picker.dataset.options=fingerprint;
   }
   for(const option of picker.options){
    const key=option.value;
    const label=key?(subjectShortNames.get(key)||options.get(key)):'Все предметы';
    const text=selected?.has(key)?'✓ '+label:label;
    if(option.text!==text)option.text=text;
   }
   // The system menu performs one toggle at a time. Re-arm it for a repeat tap.
   picker.selectedIndex=selected?-1:0;
   picker.setAttribute('aria-label','Фильтр по предметам. '+toggle.title);
  }
  updateSubjectToggleLabel();if($('calendarSubjectStrip').dataset.open==='true')requestAnimationFrame(updateSubjectStripEdges);
 }
 function chooseCalendarSubject(value){
  // Preserve selected day, month scroll and display mode when switching chips.
  const current=getSubject();
  if(!value&&!current)return;
  // A new Set invalidates the calendar and count caches without mutating previous selections.
  const next=new Set(current);
  if(!value)next.clear();
  else if(next.has(value))next.delete(value);
  else next.add(value);
  dismissSubjectHint();
  setSubject(next.size?next:null);
  onSelectionChange();
 }
 $('calendarSubjectToggle').addEventListener('click',()=>setSubjectStripOpen($('calendarSubjectStrip').dataset.open!=='true'));
 $('calendarSubjectList').addEventListener('scroll',updateSubjectStripEdges,{passive:true});
 window.addEventListener('resize',updateSubjectStripEdges,{passive:true});
 $('calendarSubjectList').addEventListener('click',e=>{
  const chip=e.target.closest('.subject-chip');if(chip)chooseCalendarSubject(chip.dataset.subject);
 });
 $('calendarSubjectStrip').addEventListener('keydown',e=>{
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();setSubjectStripOpen(false);$('calendarSubjectToggle').focus({preventScroll:true})}
 });
 $('calendarSubjectToggle').addEventListener('keydown',e=>{
  if(e.key==='Escape'&&$('calendarSubjectStrip').dataset.open==='true'){e.preventDefault();e.stopPropagation();setSubjectStripOpen(false)}
 });
 function bindOutsideDismiss(){
  document.addEventListener('pointerdown',e=>{if($('calendarSubjectStrip').dataset.open==='true'&&!e.target.closest('#calendarSubjectStrip,#calendarSubjectToggle'))setSubjectStripOpen(false)},{passive:true});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('calendarSubjectStrip').dataset.open==='true'){e.preventDefault();e.stopImmediatePropagation();setSubjectStripOpen(false);$('calendarSubjectToggle').focus({preventScroll:true})}},true);
 }
 return { bindOutsideDismiss, chooseCalendarSubject, refreshCalendarSubject, setSubjectStripOpen, syncSubjectHint };
}

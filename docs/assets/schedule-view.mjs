import { fmt, shortFmt, date, longNames, capitalize, calendarEntries, calendarKind, buildCalendarCounts, plural, emptyScheduleCopy, agendaTiming, breakDuration } from './domain.mjs';
import { usableSchedule, fullCheckTime } from './data.mjs';
const $=id=>document.getElementById(id);
const h=s=>String(s??'').replace(/[&<>"']/g,a=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[a]));
const uiIcons={"practice":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m15 5 4 4M4 20l4.5-1 12-12a2.8 2.8 0 0 0-4-4l-12 12L4 20Z\"/></svg>","lecture":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 6c-2.5-2-6-2-10-1v14c4-1 7.5-1 10 1 2.5-2 6-2 10-1V5c-4-1-7.5-1-10 1v14\"/></svg>","room":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z\"/><circle cx=\"12\" cy=\"10\" r=\"2.5\"/></svg>","teacher":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"7\" r=\"4\"/><path d=\"M3 21v-2a6 6 0 0 1 6-6h6a6 6 0 0 1 6 6v2Z\"/></svg>","other":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><path d=\"M9 8h6m-6 4h6m-6 4h4\"/></svg>"};
function kindIcon(kind){return /практик|семинар|лаборатор/i.test(kind||'')?uiIcons.practice:/лекци/i.test(kind||'')?uiIcons.lecture:uiIcons.other}

export function lessonChangeLabel(lesson, before) {
 if (lesson.cancelled) return 'Отменена';
 const labels = [];
 const changed = key => !before?.change_url || before[key] !== lesson[key] ||
   before['previous_' + key] !== lesson['previous_' + key];
 if (lesson.previous_time && (changed('date') || changed('time'))) {
  const origin = lesson.previous_date && lesson.previous_date !== lesson.date
   ? shortFmt.format(date(lesson.previous_date)) + ', ' + lesson.previous_time : lesson.previous_time;
  labels.push('Перенос с ' + origin);
 }
 if (lesson.previous_teacher && changed('teacher')) labels.push('Замена преподавателя: ' + lesson.previous_teacher + ' → ' + lesson.teacher);
 if (changed('room') && lesson.room) {
  if (lesson.previous_room) labels.push('Смена аудитории: ' + lesson.previous_room + ' → ' + lesson.room);
  else if (lesson.previous_room === '') labels.push('Новая аудитория: ' + lesson.room);
 }
 return labels.join(' · ') || (lesson.changed ? 'Изменено' : '');
}

export function renderScheduleView({schedule,selected,calendarSubject,refreshError},{chooseCalendarSubject,cancelLessonMotion,syncSubjectHint}){
 if (/^https:\/\/cloud\.mail\.ru\/public\/[\w-]+\/[\w-]+$/.test(schedule?.source)) {
  document.querySelectorAll('[data-source-link]').forEach(link=>{link.href=schedule.source});
 }
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Moscow',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 const activeNotices=(schedule?.notices||[]).filter(n=>{
  const dates=[n.date,...(n.lesson_dates||[])].filter(Boolean);
  return !dates.length||dates.some(value=>value>=today);
 });
 const d=date(selected);
 $('agendaWeekday').textContent=', '+longNames[d.getUTCDay()];
 $('dateLabel').textContent=fmt.format(d);
 $('dateTitle').setAttribute('aria-label',`${fmt.format(d)}, ${longNames[d.getUTCDay()]}`);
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
 const latestChanges=new Map((Array.isArray(schedule?.change_history) ? schedule.change_history : [])
  .filter(event=>event?.lesson_id).map(event=>[event.lesson_id,event]));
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
 const timing=agendaTiming(lessons);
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
 }else countEl.textContent=cards.length?`${activeCount} ${plural(activeCount)}${timing.range?' · '+timing.range:''}`:'';

 let banner='';
 if(!schedule||schedule.status==='unavailable'){
  banner='<div class="alert danger"><strong>Не удалось загрузить расписание</strong>Проверь интернет и обнови страницу.</div>';
 }else if(!schedule.vk_ok){
  banner='<div class="alert"><strong>Не удалось обновить изменения ВКонтакте</strong>Показана последняя доступная информация. Новые переносы и отмены могут отсутствовать.</div>';
 }else if(schedule.source_live===false && (schedule.errors||[]).some(x=>x.startsWith('Источник Excel:'))){
  banner='<div class="alert"><strong>Excel пока не удалось перепроверить</strong>Показана последняя сохранённая версия исходного расписания. Новые правки самой таблицы могут отсутствовать.</div>';
 }
 // Parser warnings remain in schedule diagnostics, not in the student-facing banner.
 const checked=fullCheckTime(schedule);
 const age=checked?Math.max(0,Date.now()-Date.parse(checked)):Infinity;
 if(usableSchedule(schedule)&&age>=24*3600000){
  banner+='<div class="alert'+(age>=48*3600000?' danger':'')+'"><strong>'+(checked?'Источники давно не проверялись':'Точное время проверки неизвестно')+'</strong>Перед занятиями сверь расписание с официальными источниками.</div>';
 }
 if(activeNotices.some(n=>n.date===selected||n.lesson_dates?.includes(selected)||(!n.date&&!n.lesson_dates?.length)))banner+='<div class="alert"><strong>Есть изменения, требующие проверки</strong>Сверь их с официальным источником в разделе ниже расписания.</div>';
 if(refreshError&&usableSchedule(schedule))banner='<div class="alert"><strong>Не удалось обновить расписание</strong>Показана последняя сохранённая версия. Проверь подключение и попробуй снова.</div>'+banner;
 $('banner').innerHTML=banner;
 const list=$('lessons'),nextList=document.createElement('div');
 if(!lessons.length){
  const {title,msg}=emptyScheduleCopy(schedule,selected,semesterStart,semesterEnd,calendarSubject);
  const empty=document.createElement('div');empty.className='empty';
  empty.innerHTML=`<div class="symbol" aria-hidden="true">☕</div><strong>${h(title)}</strong><p>${h(msg)}</p>`;nextList.append(empty);
 }else {
 const shownBreaks=new Set();
 for(const variants of cards){
  const e=variants[0];
  const gap=!calendarSubject&&variants.some(v=>!v.cancelled)?timing.breaks.get(e.time):null;
  if(gap&&!shownBreaks.has(e.time)){
   const gapEl=document.createElement('div');gapEl.className='agenda-break';
   gapEl.textContent='Перерыв · '+breakDuration(gap);nextList.append(gapEl);shownBreaks.add(e.time);
  }
  const el=document.createElement('article');
  el.className='lesson'+(variants.every(v=>v.cancelled)?' cancelled':'');
  const sections=variants.map(e=>{
  const subjectKey=String(e.subject||'').trim().replace(/\s+/g,' ').toLocaleLowerCase('ru-RU');
  const finalBadge=!e.cancelled&&finalBySubject.get(subjectKey)===e?'<div class="final-semester-badge"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 21V4m0 0c5-4 9 4 14 0v11c-5 4-9-4-14 0"/></svg><span class="final-label">Заключительная пара в семестре</span></div>':'';
  const event=latestChanges.get(e.id);
  const flag=lessonChangeLabel(e,event?.url===e.change_url ? event?.before : undefined);
  const changeIcon=e.cancelled?'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/></svg>':'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 7a9 9 0 0 0-15-2L2 8m0-5v5h5M4 17a9 9 0 0 0 15 2l3-3m0 5v-5h-5"/></svg>';
  const flagContent=flag?(e.change_url&&/^https:\/\/vk\.com\/wall-?\d+_\d+$/.test(e.change_url)?`<a href="${e.change_url}" class="change-badge" target="_blank" rel="noopener">${changeIcon}<span class="change-label">${h(flag)}</span><span class="change-link-arrow" aria-hidden="true">↗</span></a>`:`<span class="change-badge">${changeIcon}<span class="change-label">${h(flag)}</span></span>`):'';
  return `<section class="lesson-option"><div class="subject">${h(e.subject)}</div><div class="details"><span class="chip${calendarKind(e.kind)===0?' calendar-kind-lecture':calendarKind(e.kind)===1?' calendar-kind-practice':''}">${kindIcon(e.kind)}${h(e.kind||'Занятие')}</span>${e.room?`<span class="chip room">${uiIcons.room}Ауд. ${h(e.room)}</span>`:''}</div>${e.teacher?`<div class="teacher">${uiIcons.teacher}<span>${h(e.teacher)}</span></div>`:''}${flagContent}${finalBadge}</section>`;
  }).join('');
  el.innerHTML=`<div><div class="time-start">${h(e.time)}</div><div class="time-end">${e.end?h(e.end):'время уточняется'}</div></div><div>${sections}</div>`;
  nextList.append(el);
 }
 }
 const lessonsChanged=list.innerHTML!==nextList.innerHTML;
 if(lessonsChanged){cancelLessonMotion();list.replaceChildren(...nextList.childNodes)}
 syncSubjectHint($('calendarSubjectList').childElementCount>0);
 const available=!!schedule&&schedule.status!=='unavailable';
 const tableVerified=available&&schedule.source_live===true;
 const vkVerified=available&&schedule.vk_ok===true;
 for(const [id,label,verified] of [['tableSource','Таблица ИГН',tableVerified],['vkSource','Деканат ВКонтакте',vkVerified]]){
  const link=$(id);
  link.querySelector('.source-check').toggleAttribute('hidden',!verified);
  link.setAttribute('aria-label',verified?label+', источник проверен':label);
 }
 const tags=[];
 if(!available)tags.push('<span class="source-tag bad">Расписание недоступно</span>');
 else{
  if(!tableVerified)tags.push('<span class="source-tag warn">Показана сохранённая таблица ИГН</span>');
  if(!vkVerified)tags.push('<span class="source-tag bad">Изменения ВКонтакте не проверены</span>');
  if(activeNotices.length)tags.push('<span class="source-tag warn">Требуют сверки: '+activeNotices.length+'</span>');
 }
 const verification=$('verification');verification.innerHTML=tags.join('');verification.hidden=!tags.length;
 const review=activeNotices.filter(n=>n.date===selected || n.lesson_dates?.includes(selected)||(!n.date&&!n.lesson_dates?.length));$('reviewSection').hidden=!review.length;$('reviewLabel').textContent=`Требуют проверки (${review.length})`;
 $('reviews').innerHTML=review.slice(0,30).map(x=>`<div class="review"><strong>${h(x.reason||'Изменение требует проверки')}</strong><p>${h(x.text||'')}</p>${x.url&&/^https:\/\/vk\.com\/wall-?\d+_\d+$/.test(x.url)?`<a target="_blank" rel="noopener" href="${x.url}">Посмотреть пост ↗</a>`:''}</div>`).join('');
 const stamp=fullCheckTime(schedule);
 $('updated').textContent=stamp?new Intl.DateTimeFormat('ru-RU',{timeZone:'Europe/Moscow',day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit'}).format(new Date(stamp)):'Точное время неизвестно';
 if(stamp&&(!schedule.source_live||!schedule.vk_ok))$('updated').textContent+=' · последняя успешная проверка обоих источников';
 return lessonsChanged;
}

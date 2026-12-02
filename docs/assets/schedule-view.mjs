import {
 fmt, shortFmt, date, longNames, todayMoscow, subjectKey, calendarEntries, calendarKind,
 buildCalendarCounts, plural, emptyScheduleCopy
} from './domain.mjs';
import { fullCheckTime } from './data.mjs';
const $=id=>document.getElementById(id);
const h=s=>String(s??'').replace(/[&<>"']/g,a=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[a]));
const uiIcons={"practice":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m15 5 4 4M4 20l4.5-1 12-12a2.8 2.8 0 0 0-4-4l-12 12L4 20Z\"/></svg>","lecture":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 6c-2.5-2-6-2-10-1v14c4-1 7.5-1 10 1 2.5-2 6-2 10-1V5c-4-1-7.5-1-10 1v14\"/></svg>","room":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z\"/><circle cx=\"12\" cy=\"10\" r=\"2.5\"/></svg>","teacher":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"7\" r=\"4\"/><path d=\"M3 21v-2a6 6 0 0 1 6-6h6a6 6 0 0 1 6 6v2Z\"/></svg>","other":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><path d=\"M9 8h6m-6 4h6m-6 4h4\"/></svg>"};
function kindIcon(kind) {
 if (/практик|семинар|лаборатор/i.test(kind || '')) return uiIcons.practice;
 return /лекци/i.test(kind || '') ? uiIcons.lecture : uiIcons.other;
}
const kindClasses = [' calendar-kind-lecture', ' calendar-kind-practice', ''];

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

const scheduleIndexes = new WeakMap();
const emptyRows = [];
const sourceTime = new Intl.DateTimeFormat('ru-RU', {
 timeZone: 'Europe/Moscow', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit'
});
const sourceLinkPattern = /^https:\/\/cloud\.mail\.ru\/public\/[\w-]+\/[\w-]+$/;
const bulletinLinkPattern = /^https:\/\/vk\.com\/wall-?\d+_\d+$/;

function indexSchedule(schedule) {
 const previous = scheduleIndexes.get(schedule);
 if (previous) return previous;
 const byDate = new Map();
 const finalBySubject = new Map();
 const start = schedule.semester_start || '';
 const end = schedule.semester_end || '';
 for (const entry of schedule.entries || emptyRows) {
  if (!byDate.has(entry.date)) byDate.set(entry.date, []);
  byDate.get(entry.date).push(entry);
  if (entry.cancelled || !entry.subject || !entry.date || (start && entry.date < start) || (end && entry.date > end)) continue;
  const key = subjectKey(entry.subject);
  const old = finalBySubject.get(key);
  if (!old || entry.date > old.date || (entry.date === old.date && entry.time > old.time)) finalBySubject.set(key, entry);
 }
 for (const entries of byDate.values()) entries.sort((a, b) => a.time.localeCompare(b.time));
 const changes = Array.isArray(schedule.change_history) ? schedule.change_history : emptyRows;
 const latestChanges = new Map(changes.filter(event => event?.lesson_id).map(event => [event.lesson_id, event]));
 const index = { byDate, finalBySubject, latestChanges };
 scheduleIndexes.set(schedule, index);
 return index;
}

function dailyNotices(schedule, selected) {
 const today = todayMoscow();
 const active = [];
 const review = [];
 for (const notice of schedule.notices || emptyRows) {
  const dates = [notice.date, ...(notice.lesson_dates || [])].filter(Boolean);
  if (!dates.length || dates.some(day => day >= today)) {
   active.push(notice);
   if (!dates.length || dates.includes(selected)) review.push(notice);
  }
 }
 return { active, review };
}

function groupCards(lessons) {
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
 return cards;
}

function setAgendaHeading(selected) {
 const day = date(selected);
 const weekday = longNames[day.getUTCDay()];
 const dayLabel = fmt.format(day);
 $('agendaWeekday').textContent = ', ' + weekday;
 $('dateLabel').textContent = dayLabel;
 $('dateTitle').setAttribute('aria-label', dayLabel + ', ' + weekday);
}

function renderAgendaCount({ selected, calendarSubject, available, lessons, dayEntries, chooseCalendarSubject }) {
 const activeCount=(buildCalendarCounts(lessons).get(selected)||[]).reduce((total,n)=>total+n,0);
 const countEl=$('count');
 const totalCount=(buildCalendarCounts(dayEntries).get(selected)||[]).reduce((total,n)=>total+n,0);
 if(calendarSubject&&available){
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
 }else countEl.textContent=lessons.length?`${activeCount} ${plural(activeCount)}`:'';

}

function renderLessons({ schedule, selected, calendarSubject, lessons, finalBySubject, latestChanges, cancelLessonMotion }) {
 const semesterStart = schedule.semester_start || '';
 const semesterEnd = schedule.semester_end || '';
 const cards = groupCards(lessons);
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
  const kind = calendarKind(e.kind);
  const finalBadge=!e.cancelled&&finalBySubject.get(subjectKey(e.subject))===e?'<div class="final-semester-badge"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 21V4m0 0c5-4 9 4 14 0v11c-5 4-9-4-14 0"/></svg><span class="final-label">Заключительная пара в семестре</span></div>':'';
  const event=latestChanges.get(e.id);
  const flag=lessonChangeLabel(e,event?.url===e.change_url ? event?.before : undefined);
  const changeIcon=e.cancelled?'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/></svg>':'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 7a9 9 0 0 0-15-2L2 8m0-5v5h5M4 17a9 9 0 0 0 15 2l3-3m0 5v-5h-5"/></svg>';
  const flagContent=flag?(bulletinLinkPattern.test(e.change_url)?`<a href="${e.change_url}" class="change-badge" target="_blank" rel="noopener">${changeIcon}<span class="change-label">${h(flag)}</span><span class="change-link-arrow" aria-hidden="true">↗</span></a>`:`<span class="change-badge">${changeIcon}<span class="change-label">${h(flag)}</span></span>`):'';
  return `<section class="lesson-option"><div class="subject">${h(e.subject)}</div><div class="details"><span class="chip${kindClasses[kind]}">${kindIcon(e.kind)}${h(e.kind||'Занятие')}</span>${e.room?`<span class="chip room">${uiIcons.room}Ауд. ${h(e.room)}</span>`:''}</div>${e.teacher?`<div class="teacher">${uiIcons.teacher}<span>${h(e.teacher)}</span></div>`:''}${flagContent}${finalBadge}</section>`;
  }).join('');
  el.innerHTML=`<div><div class="time-start">${h(e.time)}</div><div class="time-end">${e.end?h(e.end):'время уточняется'}</div></div><div>${sections}</div>`;
  nextList.append(el);
 }
 const lessonsChanged=list.innerHTML!==nextList.innerHTML;
 if(lessonsChanged){cancelLessonMotion();list.replaceChildren(...nextList.childNodes)}
 return lessonsChanged;
}

function renderSourceStatus(schedule, review, activeNotices, available, refreshError) {
 if (sourceLinkPattern.test(schedule.source)) {
  for (const link of document.querySelectorAll('[data-source-link]')) link.href = schedule.source;
 }
 let banner='';
 if(!available){
  banner='<div class="alert danger"><strong>Не удалось загрузить расписание</strong>Проверь интернет и обнови страницу.</div>';
 }else if(!schedule.vk_ok){
  banner='<div class="alert"><strong>Не удалось обновить изменения ВКонтакте</strong>Показана последняя доступная информация. Новые переносы и отмены могут отсутствовать.</div>';
 }else if(schedule.source_live===false && (schedule.errors||[]).some(x=>x.startsWith('Источник Excel:'))){
  banner='<div class="alert"><strong>Excel пока не удалось перепроверить</strong>Показана последняя сохранённая версия исходного расписания. Новые правки самой таблицы могут отсутствовать.</div>';
 }
 // Parser warnings remain in schedule diagnostics, not in the student-facing banner.
 const checked=fullCheckTime(schedule);
 const age=checked?Math.max(0,Date.now()-Date.parse(checked)):Infinity;
 if(available&&age>=24*3600000){
  banner+='<div class="alert'+(age>=48*3600000?' danger':'')+'"><strong>'+(checked?'Источники давно не проверялись':'Точное время проверки неизвестно')+'</strong>Перед занятиями сверь расписание с официальными источниками.</div>';
 }
 if(review.length)banner+='<div class="alert"><strong>Есть изменения, требующие проверки</strong>Сверь их с официальным источником в разделе ниже расписания.</div>';
 if(refreshError&&available)banner='<div class="alert"><strong>Не удалось обновить расписание</strong>Показана последняя сохранённая версия. Проверь подключение и попробуй снова.</div>'+banner;
 $('banner').innerHTML=banner;
 const tags=[];
 if(!available){
  tags.push('<span class="source-tag bad">Расписание недоступно</span>');
 }else{
  tags.push(schedule.source_live===true?'<span class="source-tag good"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg><span>Расписание загружено из официальной таблицы ИГН</span></span>':'<span class="source-tag warn">Показано сохранённое расписание из таблицы ИГН</span>');
  if(activeNotices.length)tags.push('<span class="source-tag warn">Есть объявления, требующие сверки: ' +activeNotices.length+'</span>');
  tags.push(schedule.vk_ok===true?'<span class="source-tag good"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg><span>Публикации группы «Деканат ИГН» ВКонтакте получены</span></span>':'<span class="source-tag bad">Не удалось проверить изменения в группе «Деканат ИГН» ВКонтакте</span>');
 }
 $('verification').innerHTML=tags.join('');
 $('reviewSection').hidden=!review.length;$('reviewLabel').textContent=`Требуют проверки (${review.length})`;
 $('reviews').innerHTML=review.slice(0,30).map(x=>`<div class="review"><strong>${h(x.reason||'Изменение требует проверки')}</strong><p>${h(x.text||'')}</p>${bulletinLinkPattern.test(x.url)?`<a target="_blank" rel="noopener" href="${x.url}">Посмотреть пост ↗</a>`:''}</div>`).join('');
 const stamp=fullCheckTime(schedule);
 $('updated').textContent=stamp?sourceTime.format(new Date(stamp)):'Точное время неизвестно';
 if(stamp&&(!schedule.source_live||!schedule.vk_ok))$('updated').textContent+=' · последняя успешная проверка обоих источников';
}

export function renderScheduleView({ schedule, selected, calendarSubject, refreshError }, {
 chooseCalendarSubject, cancelLessonMotion
}) {
 const available = schedule.status === 'ok';
 const { byDate, finalBySubject, latestChanges } = indexSchedule(schedule);
 const dayEntries = byDate.get(selected) || emptyRows;
 const lessons = calendarEntries(dayEntries, calendarSubject);
 const { active, review } = dailyNotices(schedule, selected);
 setAgendaHeading(selected);
 renderAgendaCount({ selected, calendarSubject, available, lessons, dayEntries, chooseCalendarSubject });
 renderSourceStatus(schedule, review, active, available, refreshError);
 return renderLessons({ schedule, selected, calendarSubject, lessons, finalBySubject, latestChanges, cancelLessonMotion });
}

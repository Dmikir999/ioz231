const fmt=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',timeZone:'UTC'});
const shortFmt=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'short',timeZone:'UTC'});
const dnames=['Вс','Пн','Вт','Ср','Чт','Пт','Сб'];
const longNames=['воскресенье','понедельник','вторник','среда','четверг','пятница','суббота'];
const moscowDateFormat=new Intl.DateTimeFormat('en-US',{timeZone:'Europe/Moscow',year:'numeric',month:'2-digit',day:'2-digit'});
function todayMoscow(now=new Date()){const parts=moscowDateFormat.formatToParts(now);const obj=Object.fromEntries(parts.map(x=>[x.type,x.value]));return `${obj.year}-${obj.month}-${obj.day}`}
function date(s){return new Date(s+'T12:00:00Z')}
function iso(d){return `${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,'0')}-${String(d.getUTCDate()).padStart(2,'0')}`}
function daysFrom(s,n){const d=date(s);d.setUTCDate(d.getUTCDate()+n);return iso(d)}
function monday(s){const d=date(s);return daysFrom(s,-(d.getUTCDay()+6)%7)}
function weekNavigationTarget(s,delta,today=todayMoscow()){
 const targetMonday=daysFrom(monday(s),7*delta);
 return targetMonday===monday(today)?today:targetMonday;
}
const shortMonthFormat=new Intl.DateTimeFormat('ru-RU',{month:'short',timeZone:'UTC'});
const monthFmt=new Intl.DateTimeFormat('ru-RU',{month:'long',timeZone:'UTC'});
const capitalize=s=>s.charAt(0).toUpperCase()+s.slice(1);
function calendarLabel(selected,expanded,viewMonth){
 if(!expanded){
  const first=monday(selected),last=daysFrom(first,6);
  const a=date(first),b=date(last);
  const text=typeof shortFmt.formatRange==='function'?shortFmt.formatRange(a,b):
   (first.slice(0,7)===last.slice(0,7)?a.getUTCDate():shortFmt.format(a))+' – '+shortFmt.format(b);
  return {text,range:true};
 }
 const shown=date(viewMonth);
 const monthLabel=capitalize(monthFmt.format(shown))+' '+shown.getUTCFullYear();
 return {text:monthLabel,range:false};
}
// A numeric week range keeps both endpoints readable with wider system fonts.
function compactCalendarLabel(selected, expanded, viewMonth){
 if(expanded){
  const shown=date(viewMonth);
  return capitalize(shortMonthFormat.format(shown).replace(/\.$/u,''))+' '+shown.getUTCFullYear();
 }
 const start=monday(selected), end=daysFrom(start,6);
 const dayMonth=dt=>dt.slice(8,10)+'.'+dt.slice(5,7);
 return dayMonth(start)+'–'+dayMonth(end);
}
function plural(n){const a=n%10,b=n%100;return b>=11&&b<=14||a===0||a>=5?'занятий':a===1?'занятие':'занятия'}

function monthShift(s,delta){const d=date(s);return iso(new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+delta,1,12)))}
function subjectKey(value){return String(value||'').trim().replace(/\s+/g,' ').toLocaleLowerCase('ru-RU')}
function calendarKind(value){return /лекци/i.test(value||'')?0:/практик|семинар|лаборатор/i.test(value||'')?1:2}
function matchesSubject(value,filter){
 if(!filter)return true;
 const key=subjectKey(value);
 return filter instanceof Set?filter.has(key):filter===key;
}
function calendarEntries(entries,subject=''){return subject?entries.filter(e=>matchesSubject(e.subject,subject)):entries.slice()}
function buildCalendarCounts(entries,subject=''){
 const result=new Map(),slots=new Map();
 for(const e of entries){
  if(e.cancelled||!e.date||!matchesSubject(e.subject,subject))continue;
  const key=e.parallel_id?JSON.stringify([e.date,e.parallel_id,e.time,e.end]):null;
  const k=calendarKind(e.kind);
  if(key){if(!slots.has(key))slots.set(key,{date:e.date,kinds:new Set()});slots.get(key).kinds.add(k)}
  else add(e.date,k);
 }
 for(const slot of slots.values())add(slot.date,slot.kinds.size===1?[...slot.kinds][0]:2);
 function add(dt,k){if(!result.has(dt))result.set(dt,[0,0,0]);result.get(dt)[k]++}
 return result;
}
function calendarCountLabel(counts){
 if(!counts)return '';
 return ', '+counts.map((n,k)=>n?(['лекций: ','практик: ','других занятий: '][k]+n):'').filter(Boolean).join(', ');
}
function emptyScheduleCopy(data,day,start,end,subject){
 if(!data||data.status==='unavailable'||!Array.isArray(data.entries))return {title:'Расписание недоступно',msg:'Проверьте подключение к интернету и обновите страницу.'};
 if((start&&day<start)||(end&&day>end))return {title:'Расписание недоступно',msg:'Эта дата за пределами загруженного семестра.'};
 if(data.periods?.length&&!data.periods.some(([a,b])=>a<=day&&day<=b))return {title:'Перерыв в занятиях',msg:'Согласно учебному календарю, в этот день занятий нет.'};
 if(subject)return {title:subject.size>1?'Нет занятий по выбранным предметам':'Нет занятий по предмету',msg:'Выберите другую дату или нажмите на счётчик занятий, чтобы сбросить фильтр.'};
 return {title:'Нет занятий',msg:'На этот день занятий нет.'};
}

export { fmt, shortFmt, dnames, longNames, todayMoscow, date, iso, daysFrom, monday, weekNavigationTarget, monthFmt, capitalize, calendarLabel, compactCalendarLabel, plural, monthShift, subjectKey, matchesSubject, calendarKind, calendarEntries, buildCalendarCounts, calendarCountLabel, emptyScheduleCopy };

const fmt=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',timeZone:'UTC'});
const shortFmt=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'short',timeZone:'UTC'});
const dnames=['Вс','Пн','Вт','Ср','Чт','Пт','Сб'];
const longNames=['воскресенье','понедельник','вторник','среда','четверг','пятница','суббота'];
function todayMoscow(){const parts=new Intl.DateTimeFormat('en-US',{timeZone:'Europe/Moscow',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());const obj=Object.fromEntries(parts.map(x=>[x.type,x.value]));return `${obj.year}-${obj.month}-${obj.day}`}
function date(s){return new Date(s+'T12:00:00Z')}
function iso(d){return `${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,'0')}-${String(d.getUTCDate()).padStart(2,'0')}`}
function daysFrom(s,n){const d=date(s);d.setUTCDate(d.getUTCDate()+n);return iso(d)}
function monday(s){const d=date(s);return daysFrom(s,-(d.getUTCDay()+6)%7)}
function weekNavigationTarget(s,delta,today=todayMoscow()){
 const targetMonday=daysFrom(monday(s),7*delta);
 return targetMonday===monday(today)?today:targetMonday;
}
const monthFmt=new Intl.DateTimeFormat('ru-RU',{month:'long',timeZone:'UTC'});
const capitalize=s=>s.charAt(0).toUpperCase()+s.slice(1);
function calendarLabel(selected,expanded,viewMonth){
 const shown=date(expanded?viewMonth:selected);
 const monthLabel=capitalize(monthFmt.format(shown))+' '+shown.getUTCFullYear();
 return {text:monthLabel,range:false};
}
function plural(n){const a=n%10,b=n%100;return b>=11&&b<=14||a===0||a>=5?'занятий':a===1?'занятие':'занятия'}

function monthShift(s,delta){const d=date(s);return iso(new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+delta,1,12)))}
function subjectKey(value){return String(value||'').trim().replace(/\s+/g,' ').toLocaleLowerCase('ru-RU')}
function calendarKind(value){return /лекци/i.test(value||'')?0:/практик|семинар|лаборатор/i.test(value||'')?1:2}
function calendarEntries(entries,subject=''){return entries.filter(e=>!subject||subjectKey(e.subject)===subject)}
function buildCalendarCounts(entries,subject=''){
 const result=new Map(),slots=new Map();
 for(const e of calendarEntries(entries,subject)){
  if(e.cancelled||!e.date)continue;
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
 if(subject)return {title:'Нет занятий по предмету',msg:'Выберите другую дату или нажмите на счётчик занятий, чтобы сбросить фильтр.'};
 return {title:'Нет занятий',msg:'На этот день занятий нет.'};
}

export { fmt, shortFmt, dnames, longNames, todayMoscow, date, iso, daysFrom, monday, weekNavigationTarget, monthFmt, capitalize, calendarLabel, plural, monthShift, subjectKey, calendarKind, calendarEntries, buildCalendarCounts, calendarCountLabel, emptyScheduleCopy };

/* Actual active time slots only: unknown ends must not invent free time. */
export function agendaTiming(entries,minBreak=30){
 const minutes=value=>/^([01]\d|2[0-3]):[0-5]\d$/.test(value||'')?Number(value.slice(0,2))*60+Number(value.slice(3)):null;
 const active=entries.filter(e=>!e.cancelled);
 const slots=new Map();
 for(const e of active){
  const start=minutes(e.time),end=minutes(e.end);
  if(start===null)return {range:'',breaks:new Map()};
  const known=end!==null&&end>start;
  const previous=slots.get(start);
  slots.set(start,{time:e.time,end:Math.max(previous?.end??start,known?end:start),known:known&&(previous?.known??true)});
 }
 const ordered=[...slots].sort((a,b)=>a[0]-b[0]);
 const breaks=new Map();
 let until=null,uncertain=false;
 for(const [start,slot] of ordered){
  if(until!==null&&!uncertain&&start-until>=minBreak)breaks.set(slot.time,start-until);
  until=Math.max(until??start,slot.end);
  uncertain=uncertain||!slot.known;
 }
 const clock=value=>String(Math.floor(value/60)).padStart(2,'0')+':'+String(value%60).padStart(2,'0');
 return {range:ordered.length&&!uncertain?ordered[0][1].time+'–'+clock(until):'',breaks};
}
export function breakDuration(minutes){
 const hours=Math.floor(minutes/60),rest=minutes%60;
 return [hours?hours+' ч':'',rest?rest+' мин':''].filter(Boolean).join(' ');
}

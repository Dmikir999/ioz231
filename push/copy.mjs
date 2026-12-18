// Absolute dates remain readable on older clients. The SW localizes at display time.
const calendar=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',timeZone:'UTC'});
export function day(date){
 const label=calendar.format(new Date(date+'T12:00Z'));
 return label[0].toUpperCase()+label.slice(1);
}
export const norm=v=>String(v??'').toLowerCase().replace(/ё/g,'е').replace(/\s+/g,'').replace(/\.(?!\d)/g,'');
const compact=(value,limit=52)=>{
 const s=String(value||'').replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu,'').replace(/\s+/g,' ').trim();
 if(s.length<=limit)return s;
 const words=s.split(' ');let result='';
 for(const word of words){
  if(result.length+word.length+1>limit)break;
  result+=(result?' ':'')+word;
 }
 return result?result+'…':'См. расписание';
};
const online=r=>/^(онлайн|дистанционно|дистанционный|дистант|online|дот)$/i.test(r.format||r.room);
const scope=r=>r.subgroup?'Подгруппа '+compact(r.subgroup.replace(/^подгруппа\s*/i,''),18):r.parallel?'Параллельное занятие':'';
const campus=r=>r.building||r.room.match(/(?:корпус|корп\.)\s*([\dа-яa-z-]+)/i)?.[1];
const place=r=>online(r)?'Занятие пройдёт онлайн':r.room?(/^(ауд|корп)/i.test(r.room)?'':'Аудитория ')+compact(r.room,35):'Аудитория уточняется';
const exam=r=>/экзамен/i.test(r.kind)?'Экзамен':/зач[её]т/i.test(r.kind)?'Зачёт':'';

const shortTime=r=>r.time+(scope(r)?' · '+scope(r):'');
const prior=(a,b)=>a+(b?' вместо '+compact(b,35):'');
function lesson({before:o,after:r,repeat},group){
 const name=compact(r.subject),type=exam(r);
 const changed=k=>!!o&&norm(o[k])!==norm(r[k]);
 const moved=changed('date'),time=changed('time'),room=changed('room'),format=changed('format')||!!o&&online(o)!==online(r);
 const test=type||exam(o||{}),who=scope(r);
 const first=day(r.date)+' в '+r.time;
 let title,info,rank=4;
 const details=[];
 if(r.cancelled){
  title=test?'❌ '+test+' отменён':'❌ Занятие отменено';info=name+' — отмена';rank=0;
 }else if(!o||o.cancelled){
  title=o?(type?'✅ '+type+' состоится':'✅ Отменённая пара состоится'):type?'📝 '+type+' добавлен':'➕ Добавлена новая пара';
  info=(o?'Состоится: ':'Добавлено: ')+name;
  details.push(o?'Отменённое занятие состоится':'Добавлено занятие',place(r));if(r.teacher)details.push('Ведёт '+compact(r.teacher,32));rank=2;
 }else{
  if(moved){
   title='📅 '+(test?test+' перенесён':'Занятие перенесено');rank=1;
   details.push((test||'Занятие')+' '+(test?'перенесён':'перенесено'));
  }else if(time||changed('end')){
   title=test?'⏰ '+test+' — новое время':'⏰ Изменилось время занятия';rank=1;
   if(time)details.push('Начало в '+r.time+' вместо '+o.time);
  }
  if(changed('end')&&(!time||!r.end||!o.end||duration(r)!==duration(o))){
   details.push(r.end?prior('Окончание в '+r.end,o.end):'Окончание уточняется');
  }
  if(format){
   title??=online(r)?'💻 Занятие онлайн':/^(очно|очный)$/i.test(r.format)?'🏫 Очное занятие':'🔄 Смена формата';
   details.push(online(r)?'Занятие пройдёт онлайн':r.format?'Формат занятия — '+compact(r.format,25):'Формат уточняется');
   rank=Math.min(rank,2);
  }
  if(changed('building')&&!online(r)){
   title??=campus(o)&&campus(r)?'🏫 Смена корпуса':'🏫 Корпус уточнён';
   details.push(r.building?prior('Корпус '+compact(r.building,24),o.building):'Корпус уточняется');
  }
  if(room&&!online(r)){
   const building=campus(o)&&campus(r)&&norm(campus(o))!==norm(campus(r));
   title??=building?'🏫 Смена корпуса':!r.room?'📍 Аудитория уточняется':!o.room?'📍 Назначена аудитория':repeat?'⚠️ Повторная смена аудитории':'📍 Смена аудитории';
   details.push(r.room?prior(place(r),online(o)?'':o.room):'Аудитория уточняется');
   rank=Math.min(rank,2);
  }
  if(changed('subject')){
   title??='🔄 Замена предмета';
   details.push('Вместо «'+compact(o.subject,48)+'»');
  }
  if(changed('teacher')){
   title??='👤 Замена преподавателя';
   details.push(r.teacher?'Занятие ведёт '+compact(r.teacher,36):'Преподаватель уточняется');
   if(o.teacher&&r.teacher)details.push('Раньше — '+compact(o.teacher,36));
  }
  if(changed('kind')){
   title??=test?'📝 Изменение аттестации':'🔄 Изменился вид занятия';
   details.push(r.kind?'Новый вид занятия — '+compact(r.kind,25):'Вид занятия уточняется');
  }
  if(!room&&!online(r)&&(moved||changed('subject')||format||changed('building')))details.push(place(r));
  info=moved?'перенос с '+day(o.date).toLowerCase():!r.room&&room&&!online(r)?'аудитория уточняется':details[0]||(online(r)?'онлайн':'изменение');
 }
 title??=online(r)?'💻 Занятие онлайн':'🔄 Изменение занятия';
 const heading=type?type+' «'+name+'»':name;
 const icon=title.split(' ')[0];
 if(r.cancelled)details.push(test?test+' отменён':'Занятие отменено');
 if(!details.length)details.push(online(r)?place(r):'Проверьте изменения в расписании');
 let action=details.shift();
 let context=first+' — '+heading;
 if(title.startsWith('⚠️'))action='Снова смена аудитории: '+action.replace(/^Аудитория /,'');
 if(title==='🔄 Замена предмета'){
  action='Замена предмета';
  details.unshift('Вместо «'+compact(o.subject,48)+'»');
 }
 if(moved&&!r.cancelled&&o&&!o.cancelled)details.unshift('Раньше — '+day(o.date)+' в '+o.time);
 if(time&&!moved&&!r.cancelled&&!o.cancelled)context=day(r.date)+' — '+heading;
 if(who)action=r.parallel&&!r.subgroup&&action.startsWith('Занятие ')?action.replace(/^Занятие /,'Параллельное занятие '):who+'. '+action;
 const body=[icon+' '+action,context,...details].join('\n');
 const brief=r.cancelled?'отмена: '+name:!o||o.cancelled?info:changed('subject')&&!moved&&!time?name+' (замена)':info+', '+name;
 return {title,body,rank,summary:shortTime(r)+' — '+compact(brief,60)};
}
function duration(r){const minutes=s=>Number(s.slice(0,2))*60+Number(s.slice(3));return minutes(r.end)-minutes(r.time)}
function impact(records,rows,group){
 if(!rows)return;
 const date=records[0].after.date;
 const all=rows.filter(r=>r.date===date).sort((a,b)=>a.time.localeCompare(b.time));
 if(!all.length||all.some(r=>scope(r)||r.uncertain)||records.some(x=>scope(x.after)||x.before&&scope(x.before)))return;
 const live=all.filter(r=>!r.cancelled),first=live[0],last=live.at(-1);
 const header=day(date);
 if(records.every(r=>r.after.cancelled)){
  if(!live.length&&all.length>1&&all.length===records.length&&!all.some(exam))
   return {title:'❌ Все занятия отменены',body:'❌ '+header+' все занятия отменены.'};
  const r=records[0].after;
  if(records.length===1&&first&&!exam(r)){
   if(r.time<first.time&&r.time===all[0].time)
    return {title:'❌ Первая пара отменена',body:'❌ Первая пара отменена\n'+header+' в '+r.time+' — '+compact(r.subject)+'\nНачало занятий в '+first.time+'.'};
   if(r.time>last.time&&last.end&&last.end<=r.time&&r.time===all.at(-1).time)
    return {title:'❌ Последняя пара отменена',body:'❌ Последняя пара отменена\n'+header+' в '+r.time+' — '+compact(r.subject)+'\nЗанятия до '+last.end+'.'};
   const prev=live.filter(v=>v.time<r.time).at(-1),next=live.find(v=>v.time>r.time);
   if(prev?.end&&next&&prev.end<=r.time&&prev.end<next.time)
    return {title:'❌ Пара отменена',body:'❌ Пара отменена\n'+header+' в '+r.time+' — '+compact(r.subject)+'\nОкно с '+prev.end+' до '+next.time+'.'};
  }
 }
 if(live.length>1&&live.every(online)&&all.length===live.length&&records.every(({before:o,after:r})=>o&&!online(o)&&online(r)&&!r.cancelled&&o.time===r.time&&o.date===r.date&&o.subject===r.subject&&o.teacher===r.teacher&&o.end===r.end&&!exam(r)))
  return {title:'💻 Все занятия онлайн',body:'💻 '+header+' все занятия онлайн.\nНачало в '+first.time+(last.end?', окончание в '+last.end:'')+'.'};
 if(records.length===1&&!records[0].before&&first?.id===records[0].after.id&&live.length>1&&!exam(first)&&first.time<live[1].time)
  return {title:'➕ Занятия начнутся раньше',body:'➕ Занятия начнутся раньше\n'+header+' в '+first.time+' — '+compact(first.subject)+'\n'+place(first)};
}
export function render(records,group,rows){
 const details=records.map(record=>lesson(record,group));
 const parts=details.map(({title,body,summary,rank},i)=>[records[i].expiry,title,body,summary,rank]);
 const special=impact(records,rows,group);
 if(special)return {...special,parts};
 if(parts.length===1)return {title:parts[0][1],body:parts[0][2],parts};
 const scopes=new Set(records.map(r=>scope(r.after)));
 const common=scopes.size===1?[...scopes][0]:'';
 const header='📋 '+day(records[0].after.date)+(common?' ('+common+')':'')+'. Изменений: '+parts.length;
 const ordered=[...parts].sort((a,b)=>a[4]-b[4]).slice(0,3).sort((a,b)=>a[3].localeCompare(b[3]));
 const lines=ordered.map(p=>common?p[3].replace(' · '+common,''):p[3]);
 if(parts.length>3)lines.push('Ещё '+(parts.length-3)+' в расписании');
 return {title:'📋 Изменений в расписании: '+parts.length,body:[header,...lines].join('\n'),parts};
}

// Absolute dates remain readable on older clients. The SW localizes at display time.
const calendar=new Intl.DateTimeFormat('ru-RU',{weekday:'short',day:'numeric',month:'long',timeZone:'UTC'});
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
const place=r=>online(r)?'онлайн':r.room?(/^(ауд|корп)/i.test(r.room)?'':'ауд. ')+compact(r.room,35):'аудитория уточняется';
const exam=r=>/экзамен/i.test(r.kind)?'Экзамен':/зач[её]т/i.test(r.kind)?'Зачёт':'';
const join=(...items)=>items.filter(Boolean).join(' · ');
const shortTime=r=>r.time+(scope(r)?' · '+scope(r):'');
const prior=(a,b)=>a+(b?' вместо '+compact(b,35):'');
function lesson({before:o,after:r,repeat},group){
 const name=compact(r.subject),type=exam(r);
 const changed=k=>!!o&&norm(o[k])!==norm(r[k]);
 const moved=changed('date'),time=changed('time'),room=changed('room'),format=changed('format')||!!o&&online(o)!==online(r);
 const test=type||exam(o||{}),who=scope(r);
 const first=join(day(r.date)+(time&&!moved&&!r.cancelled&&!o.cancelled?'':' в '+r.time),group,who);
 let title,info,rank=4;
 const details=[];
 if(r.cancelled){
  title=test?'❌ '+test+' отменён':'❌ Занятие отменено';info=name+' — отмена';rank=0;
 }else if(!o||o.cancelled){
  title=o?(type?'✅ '+type+' состоится':'✅ Отменённая пара состоится'):type?'📝 '+type+' добавлен':'➕ Добавлена новая пара';
  info=(o?'Состоится: ':'Добавлено: ')+name;
  details.push(join(compact(r.teacher,32),place(r)));rank=2;
 }else{
  if(moved){
   title='📅 '+(test?test+' перенесён':'Занятие перенесено');rank=1;
   details.push('Ранее — '+day(o.date).toLowerCase()+' в '+o.time);
  }else if(time||changed('end')){
   title=test?'⏰ '+test+' — новое время':'⏰ Изменилось время занятия';rank=1;
   if(time)details.push('Начало в '+r.time+' вместо '+o.time);
  }
  if(changed('end')&&(!time||!r.end||!o.end||duration(r)!==duration(o))){
   details.push(r.end?prior('До '+r.end,o.end):'Окончание уточняется');
  }
  if(format){
   title??=online(r)?'💻 Занятие онлайн':/^(очно|очный)$/i.test(r.format)?'🏫 Очное занятие':'🔄 Смена формата';
   if(!online(r)||title!=='💻 Занятие онлайн')details.push(online(r)?'Онлайн':compact(r.format,25)||'Формат уточняется');
   rank=Math.min(rank,2);
  }
  if(changed('building')&&!online(r)){
   title??=campus(o)&&campus(r)?'🏫 Смена корпуса':'🏫 Корпус уточнён';
   details.push(r.building?prior('Корпус '+compact(r.building,24),o.building):'Корпус уточняется');
  }
  if(room&&!online(r)){
   const building=campus(o)&&campus(r)&&norm(campus(o))!==norm(campus(r));
   title??=building?'🏫 Смена корпуса':!r.room?'📍 Аудитория уточняется':!o.room?'📍 Назначена аудитория':repeat?'⚠️ Повторная смена аудитории':'📍 Смена аудитории';
   if(r.room||title!=='📍 Аудитория уточняется')details.push(r.room?prior(place(r),online(o)?'':o.room):'Аудитория уточняется');
   else if(o.room)details.push('Ранее — '+place(o));
   rank=Math.min(rank,2);
  }
  if(changed('subject')){
   title??='🔄 Замена предмета';
   details.push('Было — '+compact(o.subject,48));
  }
  if(changed('teacher')){
   title??='👤 Замена преподавателя';
   details.push(r.teacher?join('Теперь '+compact(r.teacher,36),o.teacher&&'ранее '+compact(o.teacher,36)):'Преподаватель уточняется');
  }
  if(changed('kind')){
   title??=test?'📝 Изменение аттестации':'🔄 Изменился вид занятия';
   details.push(compact(r.kind,25)||'Вид занятия уточняется');
  }
  if(!room&&!online(r)&&(moved||changed('subject')||format||changed('building')))details.unshift(place(r));
  info=moved?'перенос с '+day(o.date).toLowerCase():!r.room&&room&&!online(r)?'аудитория уточняется':details[0]||(online(r)?'онлайн':'изменение');
 }
 title??=online(r)?'💻 Занятие онлайн':'🔄 Изменение занятия';
 const heading=join(type&&!title.includes(type)?type:'',name);
 const lines=r.cancelled?[heading]:[heading,...details];
 if(lines.length>1&&heading.length>35&&!changed('subject'))lines.push(lines.shift());
 else if(lines.length>1&&!/^(Было|Ранее)/.test(lines[1])&&lines[0].length+lines[1].length<=65){
  const suffix=lines[1].replace(/^(Начало|До|Теперь|Аудитория|Преподаватель|Формат|Окончание|Корпус|Онлайн) /,s=>s.toLowerCase());
  lines.splice(0,2,lines[0]+' — '+suffix);
 }
 const body=first+'\n'+lines.join('\n');
 const brief=r.cancelled?'отмена · '+name:!o||o.cancelled?info:changed('subject')&&!moved&&!time?name+' (замена)':info+' · '+name;
 return {title,body,rank,summary:shortTime(r)+' — '+compact(brief,60)};
}
function duration(r){const minutes=s=>Number(s.slice(0,2))*60+Number(s.slice(3));return minutes(r.end)-minutes(r.time)}
function impact(records,rows,group){
 if(!rows)return;
 const date=records[0].after.date;
 const all=rows.filter(r=>r.date===date).sort((a,b)=>a.time.localeCompare(b.time));
 if(!all.length||all.some(r=>scope(r)||r.uncertain)||records.some(x=>scope(x.after)||x.before&&scope(x.before)))return;
 const live=all.filter(r=>!r.cancelled),first=live[0],last=live.at(-1);
 const header=join(day(date),group);
 if(records.every(r=>r.after.cancelled)){
  if(!live.length&&all.length>1&&all.length===records.length&&!all.some(exam))
   return {title:'❌ Все занятия отменены',body:header+'\n'+all.map(r=>r.time).join(' · ')};
  const r=records[0].after;
  if(records.length===1&&first&&!exam(r)){
   if(r.time<first.time&&r.time===all[0].time)
    return {title:'❌ Первая пара отменена',body:join(day(date)+' в '+r.time,group)+'\n'+compact(r.subject)+'\nНачало занятий в '+first.time};
   if(r.time>last.time&&last.end&&last.end<=r.time&&r.time===all.at(-1).time)
    return {title:'❌ Последняя пара отменена',body:join(day(date)+' в '+r.time,group)+'\n'+compact(r.subject)+'\nЗанятия до '+last.end};
   const prev=live.filter(v=>v.time<r.time).at(-1),next=live.find(v=>v.time>r.time);
   if(prev?.end&&next&&prev.end<=r.time&&prev.end<next.time)
    return {title:'❌ Пара отменена',body:join(day(date)+' в '+r.time,group)+'\n'+compact(r.subject)+'\nОкно с '+prev.end+' до '+next.time};
  }
 }
 if(live.length>1&&live.every(online)&&all.length===live.length&&records.every(({before:o,after:r})=>o&&!online(o)&&online(r)&&!r.cancelled&&o.time===r.time&&o.date===r.date&&o.subject===r.subject&&o.teacher===r.teacher&&o.end===r.end&&!exam(r)))
  return {title:'💻 Все занятия онлайн',body:header+'\nНачало в '+first.time+(last.end?', окончание в '+last.end:'')};
 if(records.length===1&&!records[0].before&&first?.id===records[0].after.id&&live.length>1&&!exam(first)&&first.time<live[1].time)
  return {title:'➕ Занятия начнутся раньше',body:join(day(date)+' в '+first.time,group)+'\n'+compact(first.subject)+' · '+place(first)};
}
export function render(records,group,rows){
 const details=records.map(record=>lesson(record,group));
 const parts=details.map(({title,body,summary,rank},i)=>[records[i].expiry,title,body,summary,rank]);
 const special=impact(records,rows,group);
 if(special)return {...special,parts};
 if(parts.length===1)return {title:parts[0][1],body:parts[0][2],parts};
 const scopes=new Set(records.map(r=>scope(r.after)));
 const common=scopes.size===1?[...scopes][0]:'';
 const header=join(day(records[0].after.date),group,common||[...scopes].filter(Boolean).join(', '));
 const ordered=[...parts].sort((a,b)=>a[4]-b[4]).slice(0,3).sort((a,b)=>a[3].localeCompare(b[3]));
 const lines=ordered.map(p=>common?p[3].replace(' · '+common,''):p[3]);
 if(parts.length>3)lines.push('Ещё '+(parts.length-3)+' в расписании');
 return {title:'📋 Изменений в расписании: '+parts.length,body:[header,...lines].join('\n'),parts};
}

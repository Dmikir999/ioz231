// Use the scheduled calendar date even when the device receives a delayed push.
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
const names={'14:10':'IV','14:20':'IV','15:40':'V','17:10':'VI','18:40':'VII','20:10':'VIII'};
const when=r=>day(r.date)+', '+(names[r.time]?names[r.time]+' пара, ':'')+r.time;
const subject=r=>(/экзамен|зач[ёе]т|консультаци/i.test(r.kind)?r.kind+'. ':'')+compact(r.subject,100);
const exam=r=>/экзамен/i.test(r.kind)?'Экзамен':/зач[её]т/i.test(r.kind)?'Зачёт':'';
const place=r=>online(r)?'Онлайн':r.room?'Ауд. '+compact(r.room,35):'Аудитория уточняется';
function lesson({before:o,after:r,repeat}){
 const changed=k=>!!o&&norm(o[k])!==norm(r[k]);
 const moved=changed('date')||changed('time');
 const type=exam(r)||exam(o||{}),who=scope(r);
 const details=[],labels=[];
 let rank=4;
 const add=(label,n)=>{labels.push(label);rank=Math.min(rank,n)};
 if(r.cancelled)add(type?'❌ '+type+' отменён':'❌ Занятие отменено',0);
 else if(!o){
  add(type?'📝 '+type+' добавлен':'➕ Дополнительное занятие',2);
  if(r.room||online(r))details.push(place(r));
 }else{
  if(o.cancelled)add(o.change&&!r.change?'✅ Уточнение расписания':'✅ Занятие восстановлено',2);
  if(moved)add(o.previous_date===r.date&&o.previous_time===r.time?'⚠️ Уточнение переноса':
   changed('date')?(type?'📅 '+type+' перенесён':'📅 Перенос занятия'):'⏰ Изменение времени',1);
  if(changed('format')&&online(r))add('💻 Смена формата',2);
  for(const [key,label,prefix] of [
   ['building','🏫 Смена корпуса','Корпус '],
   ['room',campus(o)&&campus(r)&&norm(campus(o))!==norm(campus(r))?'🏫 Смена корпуса':
    !r.room?'📍 Аудитория уточняется':repeat?'⚠️ Повторная смена аудитории':'📍 Смена аудитории','Ауд. '],
   ['teacher','👤 Замена преподавателя',''],['subject','🔄 Замена дисциплины',''],
   ['format','💻 Смена формата',''],['kind',type?'📝 Изменение занятия':'🔄 Изменение занятия',''],
   ['end','⏰ Изменение времени','Окончание ']
  ]){
   if(!changed(key)||(key==='end'&&moved)||(key==='room'&&online(r)&&changed('format')))continue;
   add(label,['room','building','format'].includes(key)?2:3);
   if(key!=='subject')details.push(prefix+(compact(o[key],42)||'—')+' → '+(compact(r[key],42)||'уточняется'));
  }
  if((moved||changed('subject'))&&r.room&&r.room===o.room)details.push(place(r));
 }
 const title=labels[0]||'🔄 Изменение занятия';
 const heading=title+(who?' · '+who:'');
 const time=moved&&!r.cancelled?when(o)+' → '+when(r):when(r);
 const line=(changed('subject')&&!r.cancelled?compact(o.subject,60)+' → ':'')+subject(r);
 const body=[heading,time,line,...details].join('\n');
 const brief=r.cancelled?'отмена: '+r.subject:moved?time:details[0]||title.slice(title.indexOf(' ')+1)+' — '+line;
 return {title,body,rank,summary:r.time+(who?' · '+who:'')+' — '+compact(brief,60)};
}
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

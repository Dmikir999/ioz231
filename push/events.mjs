import {usableSchedule} from '../docs/assets/data.mjs';
import {GROUPS} from '../docs/assets/groups.mjs';
import {hash} from './crypto.mjs';
export const paths=new Map(GROUPS.map(g=>[g.id,g.path.slice(2)]));
export const site='https://dmikir999.github.io/ioz231/';
const clean=v=>String(v??'').normalize('NFKC').replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069\s]+/gu,' ').trim();
const norm=v=>clean(v).toLowerCase().replace(/ё/g,'е').replace(/[\s.]+/g,'');
const slot=r=>[r.date,r.time,norm(r.subgroup)].join('|');
const fields=['subject','teacher','room','kind','format','end','cancelled'];
const signature=r=>JSON.stringify([slot(r),...fields.map(k=>norm(r[k]))]);
const at=(r,t=r.time)=>Date.parse(r.date+'T'+t+':00+03:00');
const end=r=>r.end?at(r,r.end):at(r)+90*60000;
const names={'14:10':'IV','14:20':'IV','15:40':'V','17:10':'VI','18:40':'VII','20:10':'VIII'};
const day=d=>d.split('-').reverse().join('.');
const when=r=>day(r.date)+', '+(names[r.time]?names[r.time]+' пара, ':'')+r.time;
const subject=r=>(r.subgroup?'Подгруппа '+r.subgroup+'. ':r.parallel?'Параллельное занятие. ':'')+
 (/экзамен|зач[ёе]т|консультаци/i.test(r.kind)?r.kind+'. ':'')+r.subject.slice(0,100);
const active=(r,now)=>end(r)>now;
export function snapshot(d,group,now){
 const stamp=Date.parse(d?.checked_at);
 if(!paths.has(group)||!usableSchedule(d,group)||!d.source_live||!d.vk_ok||
    !Number.isFinite(stamp)||stamp>now+300000||d.entries.length>1500)throw Error('snapshot');
 const rows=d.entries.map(r=>({
  ...Object.fromEntries(['id','date','time','end','subject','teacher','room','kind','format','subgroup'].map(k=>[k,clean(r[k])])),
  source:r.source,change:r.change_url,parallel:!!r.parallel_id,cancelled:!!r.cancelled,previous_date:r.previous_date||'',previous_time:r.previous_time||''
 }));
 const reviews=(d.notices||[]).filter(n=>n.status==='review'&&n.post_owner===-70091881&&Number.isSafeInteger(n.post_id)
  &&n.url==='https://vk.com/wall-70091881_'+n.post_id&&n.lesson_dates?.length
  &&new RegExp('(^|[^А-ЯЁA-Z0-9])'+group.replace('-','[ _–—-]?')+'(?![А-ЯЁA-Z0-9])','i').test(n.text||''))
  .map(n=>({id:n.post_id,stamp:Math.max(n.timestamp||0,n.edited||0)*1000,dates:n.lesson_dates}));
 return {group,stamp,semester:d.semester_start,rows,reviews};
}
function pairRows(oldRows,newRows){
 const a=new Set(oldRows),b=new Set(newRows),pairs=[];
 function index(rows,key){
  const map=new Map();
  for(const item of rows){const k=key(item);if(!map.has(k))map.set(k,[]);map.get(k).push(item)}
  return map;
 }
 function match(key,other=key,exact=false){
  const left=index(a,key),right=index(b,other);
  for(const [k,L] of left){
   const R=right.get(k);
   if(!R||!k||(!exact&&(L.length!==1||R.length!==1)))continue;
   for(let i=0;i<Math.min(L.length,R.length);i++){
    a.delete(L[i]);b.delete(R[i]);if(!exact)pairs.push([L[i],R[i]]);
   }
  }
 }
 match(signature,signature,true);
 // Re-keyed source rows must not create cancellations. Never infer a move from subject alone.
 match(r=>r.id+'|'+norm(r.subgroup)+'|'+norm(r.subject));
 match(r=>slot(r)+'|'+norm(r.subject),r=>r.previous_time?
  slot({...r,date:r.previous_date||r.date,time:r.previous_time})+'|'+norm(r.subject):'');
 match(slot);
 return {pairs,removed:[...a],added:[...b]};
}
function describe(old,r){
 const labels=[],details=[];
 const moved=old.date!==r.date||old.time!==r.time;
 if(r.cancelled&&!old.cancelled)return ['Занятие отменено',subject(r)+'. '+when(r)];
 if(old.cancelled&&!r.cancelled)labels.push(old.change&&!r.change?'Уточнение расписания':'Занятие восстановлено');
 if(moved){
  labels.push(old.previous_date===r.date&&old.previous_time===r.time?'Уточнение переноса':
   r.date!==old.date?'Перенос занятия':'Изменение времени');
  details.push(when(old)+' → '+when(r));
 }else details.push(when(r));
 for(const [key,name] of [['room','Смена аудитории'],['teacher','Замена преподавателя'],['subject','Замена дисциплины'],
                           ['format','Смена формата'],['kind','Изменение занятия'],['end','Изменение времени']]){
  if(norm(old[key])===norm(r[key])||(key==='end'&&moved))continue;
  labels.push(name);
  if(key==='teacher')details.push('Изменился преподаватель');
  else if(key==='subject')details.push('Вместо «'+old.subject.slice(0,60)+'»');
  else details.push((({room:'Ауд. ',end:'Окончание '})[key]||'')+(old[key]||'—')+' → '+(r[key]||'уточняется'));
 }
 if(moved&&r.room&&r.room===old.room)details.push('Ауд. '+r.room);
 return [labels[0]||'Изменение занятия',subject(r)+'. '+details.join('. ')];
}
export function changes(prev,next,now){
 if(!prev||prev.group!==next.group||prev.semester!==next.semester||next.stamp<=prev.stamp||
    next.stamp-prev.stamp>86400000||now-next.stamp>3600000)return [];
 const {pairs,removed,added}=pairRows(prev.rows,next.rows);
 const items=[];
 function add(r,old,info){
  if(!active(r,now))return;
  if(r.cancelled&&old?.cancelled)return;
  const times=[r,old].filter(v=>v&&active(v,now));
  const deadline=Math.min(...times.map(end));
  items.push({title:info[0],body:info[1],date:r.date,expiry:Math.min(deadline,now+86400000),
   urgent:times.some(v=>at(v)-now<86400000||/экзамен|зач[ёе]т/i.test(v.kind)),key:old?.id||r.id,guard:signature(r),before:old,after:r});
 }
 for(const [o,r] of pairs)add(r,o,describe(o,r));
 // An unexplained loss, concurrent removal/addition or large rewrite is ambiguous.
 const missing=removed.filter(r=>!r.cancelled&&active(r,now));
 if(missing.length||pairs.length+added.length>5){
  const relevant=[...missing,...added,...pairs.flat()].filter(r=>active(r,now)).sort((a,b)=>at(a)-at(b));
  if(!relevant.length)return [];
  return [{title:'Расписание обновлено',body:'Проверьте актуальные занятия начиная с '+day(relevant[0].date)+'.',
   date:relevant[0].date,urgent:at(relevant[0])-now<86400000,expiry:Math.min(end(relevant[0]),now+86400000),
   guards:[],key:'summary'}];
 }
 for(const r of added)if(!r.cancelled)add(r,null,['Дополнительное занятие',subject(r)+'. '+when(r)+(r.room?'. Ауд. '+r.room:'')]);
 items.sort((a,b)=>a.expiry-b.expiry||a.date.localeCompare(b.date));
 const results=[];
 if(items.length){
  const first=items[0];
  results.push({...first,records:items.map(({before,after})=>({before,after})),guards:items.map(x=>x.guard),urgent:items.some(x=>x.urgent),
   ...(items.length>1?{title:'Изменений в расписании: '+items.length,body:first.title+'. '+first.body+' Остальные изменения — в расписании.'}:{})});
 }
 for(const n of next.reviews){
  if(n.stamp<=prev.stamp||n.stamp>now+300000||prev.reviews.some(v=>v.id===n.id&&v.stamp===n.stamp))continue;
  const date=n.dates.filter(d=>Date.parse(d+'T23:59:59+03:00')>now).sort()[0];
  if(!date||next.rows.some(r=>items.some(i=>i.date===r.date)&&n.dates.includes(r.date)))continue;
  results.push({title:'Требуется сверка',body:'Деканат опубликовал уточнение. Изменение не подтверждено. Проверьте объявление на '+day(date)+'.',
   date,review:n.id,version:n.stamp,urgent:false,key:'review-'+n.id,guards:[],expiry:Math.min(now+86400000,Date.parse(date+'T23:59:59+03:00'))});
  break;
 }
 return results;
}
export async function pack(item,next,revision){
 const {title,body,date,urgent,expiry,review,version,guards,key}=item;
 const tag=await hash(next.group+'|'+key);
 return {id:await hash(JSON.stringify([tag,revision,next.stamp])),guard:{revision,guards,review,version,records:item.records},
  packet:{stamp:next.stamp,title:title+' · '+next.group,body:body.slice(0,390),group:next.group,date,urgent,expiry,tag,review}};
}
export function stillCurrent(guard,snap,revision){
 if(guard.review)return snap.reviews.some(v=>v.id===guard.review&&v.stamp===guard.version);
 if(!guard.guards.length)return guard.revision===revision;
 const values=new Set(snap.rows.map(signature));
 return guard.guards.every(k=>values.has(k));
}
export function quietUntil(now){
 const t=new Date(now+10800000),hour=t.getUTCHours();
 if(hour>=8&&hour<22)return now;
 t.setUTCHours(hour<8?8:32,0,0,0);
 return +t-10800000;
}

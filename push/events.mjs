import {day,norm,render} from './copy.mjs';
import {usableSchedule} from '../docs/assets/data.mjs';
import {GROUPS} from '../docs/assets/groups.mjs';
import {hash} from './crypto.mjs';
export const paths=new Map(GROUPS.map(g=>[g.id,g.path.slice(2)]));
export const site='https://dmikir999.github.io/ioz231/';
const clean=v=>String(v??'').normalize('NFKC').replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069\s]+/gu,' ').trim();
const slot=r=>[r.date,r.time,norm(r.subgroup)].join('|');
const fields=['subject','teacher','room','kind','format','end','cancelled'];
const signature=r=>JSON.stringify([slot(r),...fields.map(k=>norm(r[k])),...(r.building?[norm(r.building)]:[])]);
const at=(r,t=r.time)=>Date.parse(r.date+'T'+t+':00+03:00');
const end=r=>r.end?at(r,r.end):at(r)+90*60000;
const active=(r,now)=>end(r)>now;
export function snapshot(d,group,now){
 const stamp=Date.parse(d?.checked_at);
 if(!paths.has(group)||!usableSchedule(d,group)||!d.source_live||!d.vk_ok||
    !Number.isFinite(stamp)||stamp>now+300000||d.entries.length>1500)throw Error('snapshot');
 const rows=d.entries.map(r=>({
  ...Object.fromEntries(['id','date','time','end','subject','teacher','room','kind','format','subgroup','building'].map(k=>[k,clean(r[k])])),
  uncertain:!!r.excel_scope_note||!!d.warnings?.length||!!d.notices?.some(n=>n?.status==='review'&&(!n.lesson_dates?.length||n.lesson_dates.includes(r.date))),
  previous_room:clean(r.previous_room),source:r.source,change:r.change_url,parallel:!!r.parallel_id,cancelled:!!r.cancelled,previous_date:r.previous_date||'',previous_time:r.previous_time||''
 }));
 return {group,stamp,semester:d.semester_start,rows,reviews:[]};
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
export function changes(prev,next,now){
 if(!prev||prev.group!==next.group||prev.semester!==next.semester||next.stamp<=prev.stamp||
    now-next.stamp>3600000)return [];
 const {pairs,removed,added}=pairRows(prev.rows,next.rows);
 const items=[];
 function add(r,old){
  if(!active(r,now))return;
  if(r.cancelled&&old?.cancelled)return;
  const times=[r,old].filter(v=>v&&active(v,now));
  const deadline=end(r);
  items.push({repeat:!!old&&(!!old.previous_room||!!prev.rooms?.includes(old.id)),date:r.date,expiry:Math.min(deadline,now+86400000),
   urgent:times.some(v=>at(v)-now<86400000||/экзамен|зач[ёе]т/i.test(v.kind)),key:old?.id||r.id,guard:signature(r),before:old,after:r});
 }
 for(const [o,r] of pairs)add(r,o);
 // An unexplained loss, concurrent removal/addition or large rewrite is ambiguous.
 const missing=removed.filter(r=>!r.cancelled&&active(r,now));
 const bulk=pairs.length+added.length>5;
 const dayWide=bulk&&!added.length&&pairs.length<=12&&new Set(pairs.map(([,r])=>r.date)).size===1&&pairs.every(([,r])=>!r.subgroup&&!r.parallel&&(r.cancelled||/^онлайн$/i.test(r.format)));
 if(missing.length||bulk&&!dayWide){
  const relevant=[...missing,...added,...pairs.flat()].filter(r=>active(r,now)).sort((a,b)=>at(a)-at(b));
  if(!relevant.length)return [];
  return [{title:'📋 Расписание обновлено',body:'📋 '+day(relevant[0].date)+' — расписание изменилось.\nПроверьте занятия в приложении.',
   date:relevant[0].date,urgent:at(relevant[0])-now<86400000,expiry:Math.min(Math.max(...relevant.map(end)),now+86400000),
   guards:[],key:'summary'}];
 }
 for(const r of added)if(!r.cancelled)add(r,null);
 items.sort((a,b)=>a.expiry-b.expiry||a.date.localeCompare(b.date));
 const results=[];
 for(const date of new Set(items.map(x=>x.date))){
  const sameDay=items.filter(x=>x.date===date);
  results.push(bundle(sameDay,next.group,next.rows));
 }
 return results;
}
function bundle(items,group,rows){
 const first=items[0];
 const guards=items.map(x=>x.guard),records=items.map(({before,after,expiry,repeat})=>({before,after,expiry,repeat}));
 const copy=render(records,group,rows);
 return {...first,...copy,guards,records,
  key:items.length===1?first.key:'batch:'+JSON.stringify(items.map(x=>x.key).sort()),
  expiry:Math.max(...items.map(x=>x.expiry)),urgent:items.some(x=>x.urgent)};
}
// Recheck each lesson on every attempt, including retries with the same revision.
export async function currentPacket(guard,snap,packet,now){
 if(!snap&&!packet.parts?.some(([expiry])=>expiry<=now))return packet;
 if(!guard.records?.length)return stillCurrent(guard,snap,snap.revision)?packet:null;
 const values=snap&&new Set(snap.rows.map(signature));
 const items=[];
 for(const record of guard.records){
  const {before,after,expiry=packet.expiry}=record;
  if(expiry<=now||values&&!values.has(signature(after)))continue;
  items.push({before,after,expiry,repeat:record.repeat,date:after.date,key:before?.id||after.id,guard:signature(after),
   urgent:[before,after].some(r=>r&&active(r,now)&&(at(r)-now<86400000||/экзамен|зач[ёе]т/i.test(r.kind)))});
 }
 if(!items.length)return null;
 const item=bundle(items,packet.group,snap?.rows);
 return message(item,packet.group,packet.stamp);
}
async function message(item,group,stamp){
 const {body,date,urgent,expiry,review,key,parts}=item;
 const tag=await hash(group+'|'+key);
 const packet={stamp,title:group,layout:2,body,group,date,urgent,expiry,tag,review};
 // Leave room for event id and encryption. Older SWs still understand the first three fields.
 const size=()=>new TextEncoder().encode(JSON.stringify(packet)).length;
 if(parts?.length>1){
  packet.dayLabel=day(date);
  packet.parts=parts.map(([until,,text,line,rank])=>[until,group,text,line,rank]);
  if(size()>3400)packet.parts=parts.map(([until,,text,line,rank])=>[until,group,text.split(' ')[0]+' '+day(date)+'\n'+line,line,rank]);
  if(size()>3400)packet.parts=packet.parts.map(([until,,text])=>[until,group,text]);
  if(size()>3400)packet.parts=parts.map(([until,,,line])=>[until,group,'📋 '+day(date)+' в '+line.slice(0,5)+' — проверьте расписание.']);
 }
 return packet;
}
export async function pack(item,next,revision){
 const packet=await message(item,next.group,next.stamp);
 return {id:await hash(JSON.stringify([packet.tag,revision,next.stamp])),
  guard:{revision,guards:item.guards,review:item.review,version:item.version,records:item.records},packet};
}
export function stillCurrent(guard,snap,revision){
 if(guard.review)return false;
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

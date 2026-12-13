import { date, iso } from './domain.mjs';
import {DEFAULT_GROUP,groupInfo} from './groups.mjs';
const cacheKey=group=>group===DEFAULT_GROUP?'ioz231:lastValidSchedule:v1':'mgpu:lastValidSchedule:v1:'+group;
function validDate(s){if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s))return false;const d=date(s);return Number.isFinite(d.getTime())&&iso(d)===s}
function validTime(s){return typeof s==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(s)}
function validStamp(s){return typeof s==='string'&&Number.isFinite(Date.parse(s))&&/(?:Z|[+-]\d{2}:\d{2})$/.test(s)&&Date.parse(s)<=Date.now()+300000}
function fullCheckTime(value){return validStamp(value?.sources_checked_at)?value.sources_checked_at:null}
export function freshnessLevel(value,now=Date.now()){
 const stamp=fullCheckTime(value);
 if(!stamp)return 'unknown';
 const hours=(now-Date.parse(stamp))/3600000;
 return hours>=48?'expired':hours>=24?'stale':'fresh';
}
function usableSchedule(value,group=DEFAULT_GROUP){
 if(!groupInfo(group))return false;
 if(!value||(value.schema_version!==undefined&&value.schema_version!==1)||value.group!==group||value.status!=='ok'||!Array.isArray(value.entries)||!value.entries.length)return false;
 if(!validDate(value.semester_start)||!validDate(value.semester_end)||value.semester_start>value.semester_end)return false;
 if(!Array.isArray(value.periods)||!value.periods.length||!value.periods.every((p,i)=>Array.isArray(p)&&p.length===2&&p.every(validDate)&&p[0]<=p[1]&&(!i||value.periods[i-1][1]<p[0])))return false;
 if(value.periods[0][0]!==value.semester_start||value.periods.at(-1)[1]!==value.semester_end)return false;
 for(const k of ['errors','warnings','notices'])if(value[k]!=null&&!Array.isArray(value[k]))return false;
 if(![...(value.errors||[]),...(value.warnings||[])].every(x=>typeof x==='string'))return false;
 if(!(value.notices||[]).every(n=>n&&typeof n==='object'&&(n.lesson_dates==null||Array.isArray(n.lesson_dates)&&n.lesson_dates.every(validDate))))return false;
 const ids=new Set();
 const byDay=new Map();
 return value.entries.every(e=>{
  if(!e||e.group!==group||!validDate(e.date)||!value.periods.some(([a,b])=>a<=e.date&&e.date<=b)||!validTime(e.time)||!(e.end===''||validTime(e.end)&&e.end>e.time)||typeof e.subject!=='string'||!e.subject.trim()||typeof e.id!=='string'||!e.id||ids.has(e.id))return false;
  if(['kind','teacher','room','parallel_id','previous_room','previous_time','previous_date','change_url'].some(k=>e[k]!=null&&typeof e[k]!=='string'))return false;
  if(e.previous_date&&!validDate(e.previous_date)||e.previous_time&&!validTime(e.previous_time)||e.cancelled!=null&&typeof e.cancelled!=='boolean')return false;
  if(!e.cancelled&&e.end){
   const rows=byDay.get(e.date)||[];
   if(rows.some(o=>e.time<o.end&&o.time<e.end&&!(e.parallel_id&&e.parallel_id===o.parallel_id&&e.time===o.time&&e.end===o.end)))return false;
   rows.push(e);byDay.set(e.date,rows);
  }
  ids.add(e.id);return true;
 });
}
function readScheduleCache(group=DEFAULT_GROUP){try{if(!groupInfo(group))return null;const value=JSON.parse(localStorage.getItem(cacheKey(group))||'null');return usableSchedule(value,group)?value:null}catch{return null}}
function writeScheduleCache(value,group=DEFAULT_GROUP){if(!usableSchedule(value,group))return;try{localStorage.setItem(cacheKey(group),JSON.stringify(value))}catch{}}
// Keep validators tied to the exact in-memory snapshot, never to the group alone.
// A reload or a discarded response therefore always requires a full first fetch.
const validators=new WeakMap();
async function fetchSchedule(group=DEFAULT_GROUP,current=null,signal){
 const info=groupInfo(group);if(!info)throw Error('Unknown group');
 const embedded=document.getElementById('embedded-data');
 if(group===DEFAULT_GROUP&&location.protocol==='file:'&&embedded)return JSON.parse(embedded.textContent);
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12000);
 const abort=()=>controller.abort();
 if(signal?.aborted)abort();
 else signal?.addEventListener('abort',abort,{once:true});
 try{
  const etag=current?.group===group && validators.get(current);
  const headers=etag?{'If-None-Match':etag}:{};
  const response=await fetch(info.path+'?v='+Date.now(),{cache:'no-store',headers,signal:controller.signal});
  if(response.status===304 && etag)return current;
  if(!response.ok)throw Error('HTTP '+response.status);
  const next=await response.json();
  const tag=response.headers.get('etag');
  if(tag && next?.group===group){
   // A warm start may already have identical validated data from local storage.
   if(current?.status==='ok' && current.group===group && sameSchedule(next,current)){
    validators.set(current,tag);
    return current;
   }
   validators.set(next,tag);
  }
  return next;
 }finally{clearTimeout(timeout);signal?.removeEventListener('abort',abort)}
}

// Only compare authoritative snapshot timestamps when both are available.
function isOlderSchedule(next,current){
 const a=next?.checked_at,b=current?.checked_at;
 return validStamp(a)&&validStamp(b)&&Date.parse(a)<Date.parse(b);
}
function sameSchedule(next,current){
 if(next===current)return true;
 return JSON.stringify(next)===JSON.stringify(current);
}

export { isOlderSchedule, sameSchedule, validDate, validTime, validStamp, fullCheckTime, usableSchedule, readScheduleCache, writeScheduleCache, fetchSchedule };

import {DEFAULT_GROUP} from './groups.mjs';
import { fetchSchedule, isOlderSchedule, readScheduleCache, sameSchedule, usableSchedule, writeScheduleCache } from './data.mjs';

export function createScheduleLoader({ view, getSchedule, setSchedule, getRefreshError, setRefreshError, request=fetchSchedule, getGroup=()=>DEFAULT_GROUP }){
 let loadFlight=null,lastFetchAttempt=0,generation=0;
 function invalidate(){generation++;loadFlight=null;lastFetchAttempt=0}
 function load({background=false}={}){
  if(loadFlight)return loadFlight;
  const token=generation,group=getGroup();
  const current=()=>token===generation&&group===getGroup();
  lastFetchAttempt=Date.now();
  const wasOffline=getRefreshError();
  view.start(background);
  loadFlight=(async()=>{
   let ok=false;
   try{
    const next=await request(group);
    if(!current())return false;
    if(!usableSchedule(next,group))throw Error('Расписание недоступно или некорректно');
    if(isOlderSchedule(next,getSchedule()))throw Error('Получена устаревшая версия расписания');
    if(sameSchedule(next,getSchedule())&&!getRefreshError()){ok=true;return ok}
    setSchedule(next);
    setRefreshError(false);
    const finishRender=view.updated(background);
    writeScheduleCache(next,group);
    finishRender();
    ok=true;
   }catch(err){
    if(!current())return false;
    console.error(err);setRefreshError(true);
    if(!usableSchedule(getSchedule(),group))setSchedule(readScheduleCache(group)||{group,status:'unavailable',entries:[],notices:[]});
    view.failed();
   }finally{
    if(current())view.finish(ok, !ok && usableSchedule(getSchedule(),group),background,ok && wasOffline);
   }
   return ok;
  })().finally(()=>{if(current())loadFlight=null});
  return loadFlight;
 }
 return { load, invalidate, isLoading:()=>Boolean(loadFlight), lastAttempt:()=>lastFetchAttempt };
}

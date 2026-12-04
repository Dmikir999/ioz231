import { fetchSchedule, isOlderSchedule, readScheduleCache, sameSchedule, usableSchedule, writeScheduleCache } from './data.mjs';

export function createScheduleLoader({ view, getSchedule, setSchedule, getRefreshError, setRefreshError, request=fetchSchedule }){
 let loadFlight=null,lastFetchAttempt=0;
 function load({background=false}={}){
  if(loadFlight)return loadFlight;
  lastFetchAttempt=Date.now();
  view.start();
  loadFlight=(async()=>{
   let ok=false;
   try{
    const next=await request();
    if(!usableSchedule(next))throw Error('Расписание недоступно или некорректно');
    if(isOlderSchedule(next,getSchedule()))throw Error('Получена устаревшая версия расписания');
    if(sameSchedule(next,getSchedule())&&!getRefreshError()){ok=true;return ok}
    setSchedule(next);
    setRefreshError(false);
    const finishRender=view.updated(background);
    writeScheduleCache(next);
    finishRender();
    ok=true;
   }catch(err){
    console.error(err);setRefreshError(true);
    if(!usableSchedule(getSchedule()))setSchedule(readScheduleCache()||{group:'ИОЗ-231',status:'unavailable',entries:[],notices:[]});
    view.failed();
   }finally{
    view.finish(ok, !ok && usableSchedule(getSchedule()));
   }
   return ok;
  })().finally(()=>{loadFlight=null});
  return loadFlight;
 }
 return { load, isLoading:()=>Boolean(loadFlight), lastAttempt:()=>lastFetchAttempt };
}

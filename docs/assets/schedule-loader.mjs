import { fetchSchedule, isOlderSchedule, readScheduleCache, sameSchedule, usableSchedule, writeScheduleCache } from './data.mjs';

export function createScheduleLoader({ $, getSchedule, setSchedule, getRefreshError, setRefreshError, render, measureLessonHeight, animateLessons }){
 let loadFlight=null,lastFetchAttempt=0;
 function load({background=false}={}){
  if(loadFlight)return loadFlight;
  lastFetchAttempt=Date.now();
  const button=$('refresh');button.disabled=true;$('refreshLabel').textContent='Обновляем…';button.setAttribute('aria-busy','true');
  $('refreshStatus').textContent='Обновление расписания';
  loadFlight=(async()=>{
   let ok=false;
   try{
    const next=await fetchSchedule();
    if(!usableSchedule(next))throw Error('Расписание недоступно или некорректно');
    if(isOlderSchedule(next,getSchedule()))throw Error('Получена устаревшая версия расписания');
    if(sameSchedule(next,getSchedule())&&!getRefreshError()){ok=true;return ok}
    const hadContent=$('lessons').childElementCount>0;
    setSchedule(next);setRefreshError(false);
    const oldLessonHeight=measureLessonHeight();const changed=render();writeScheduleCache(next);if(!background&&hadContent&&changed)animateLessons(oldLessonHeight);
    ok=true;
   }catch(err){
    console.error(err);setRefreshError(true);
    if(!usableSchedule(getSchedule()))setSchedule(readScheduleCache()||{group:'ИОЗ-231',status:'unavailable',entries:[],notices:[]});
    render();
   }finally{
    button.disabled=false;$('refreshLabel').textContent='Обновить';button.removeAttribute('aria-busy');
    $('refreshStatus').textContent=ok?'Расписание обновлено':usableSchedule(getSchedule())?'Не удалось обновить. Показано сохранённое расписание':'Не удалось загрузить расписание';
   }
   return ok;
  })().finally(()=>{loadFlight=null});
  return loadFlight;
 }
 return { load, isLoading:()=>Boolean(loadFlight), lastAttempt:()=>lastFetchAttempt };
}

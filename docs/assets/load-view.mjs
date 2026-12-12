// Present a refresh without making decisions about cache validity or request ordering.
export function createLoadView({ $, render, measureLessonHeight, animateLessons }) {
 return {
  start(background=false) {
   const button=$('refresh');
   button.disabled=true;
   button.setAttribute('aria-busy','true');
   $('refreshLabel').textContent='Обновляем…';
   if(!background)$('refreshStatus').textContent='Обновление расписания';
  },
  updated(background) {
   const hadContent=$('lessons').childElementCount>0;
   const height=!background && hadContent ? measureLessonHeight() : 0;
   const changed=render();
   return () => { if(!background && hadContent && changed)animateLessons(height); };
  },
  failed: render,
  finish(ok, hasSchedule, background=false, recovered=false) {
   const button=$('refresh');
   button.disabled=false;
   button.removeAttribute('aria-busy');
   $('refreshLabel').textContent='Обновить';
   if(background){
    const status=$('refreshStatus');
    const message=ok ? (recovered?'Связь восстановлена. Расписание загружено.':'')
     : hasSchedule?'Не удалось обновить. Показано сохранённое расписание':'Не удалось загрузить расписание';
    if(message && status.textContent!==message)status.textContent=message;
    return;
   }
   $('refreshStatus').textContent=ok ? 'Расписание обновлено' : hasSchedule
    ? 'Не удалось обновить. Показано сохранённое расписание' : 'Не удалось загрузить расписание';
  }
 };
}

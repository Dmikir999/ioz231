// Present a refresh without making decisions about cache validity or request ordering.
export function createLoadView({ $, render, measureLessonHeight, animateLessons }) {
 return {
  start() {
   const button=$('refresh');
   button.disabled=true;
   button.setAttribute('aria-busy','true');
   $('refreshLabel').textContent='Обновляем…';
   $('refreshStatus').textContent='Обновление расписания';
  },
  updated(background) {
   const hadContent=$('lessons').childElementCount>0;
   const height=measureLessonHeight();
   const changed=render();
   return () => { if(!background && hadContent && changed)animateLessons(height); };
  },
  failed: render,
  finish(ok, hasSchedule) {
   const button=$('refresh');
   button.disabled=false;
   button.removeAttribute('aria-busy');
   $('refreshLabel').textContent='Обновить';
   $('refreshStatus').textContent=ok ? 'Расписание обновлено' : hasSchedule
    ? 'Не удалось обновить. Показано сохранённое расписание' : 'Не удалось загрузить расписание';
  }
 };
}

import { date, daysFrom, monday, calendarEntries, calendarKind, subjectKey } from './domain.mjs';
export function monthOverviewModel(entries,month,subject=''){
 const d=date(month),prefix=month.slice(0,7),start=monday(month);
 const total=Math.ceil(((d.getUTCDay()+6)%7+new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate())/7)*7;
 const all=entries.filter(e=>!e.cancelled&&e.date?.slice(0,7)===prefix);
 const visible=calendarEntries(all,subject);
 const slots=[...new Set(all.map(e=>e.time||''))].sort((a,b)=>a&&b?a.localeCompare(b):a?-1:b?1:0);
 const byDay=new Map();
 for(const e of visible){const k=e.date+'|'+(e.time||'');if(!byDay.has(k))byDay.set(k,[]);byDay.get(k).push(e)}
 const layoutByDay=new Map();for(const e of all){const k=e.date+'|'+(e.time||'');if(!layoutByDay.has(k))layoutByDay.set(k,[]);layoutByDay.get(k).push(e)}
 return {slots,byDay,layoutByDay,weeks:Array.from({length:total/7},(_,w)=>Array.from({length:7},(_,i)=>daysFrom(start,w*7+i)))};
}
const shortNames=new Map([['Методика обучения истории','Методика истории'],['Методика обучения обществознанию','Методика общ.'],['Профессиональная этика','Проф. этика'],['Музейная педагогика','Музейная пед.']]);
const mobileNames = new Map([
 ['история отечественной культуры', 'Ист.\nкульт.'],
 ['логика и теория аргументации', 'Лог.'],
 ['методика обучения истории', 'Мет.\nист.'],
 ['методика обучения обществознанию', 'Мет.\nобщ.'],
 ['музейная педагогика', 'Муз.\nпед.'],
 ['политология', 'Полит'],
 ['профессиональная этика преподавателя социально-гуманитарных дисциплин', 'Проф.\nэтика'],
 ['кв образовательное пространство столичного мегаполиса', 'КВ\nМег.'],
 ['кв организация проектной деятельности обучающихся при изучении обществознания', 'КВ\nПро-\nект']
]);

export function renderMonthOverview(root,{month,schedule,calendarSubject,dateSet,makeDateButton,updateDateButton,subjectShortNames}){
 const entries=schedule?.entries||[],model=monthOverviewModel(entries,month,calendarSubject);
 const fingerprint=JSON.stringify([month,calendarSubject,schedule?.status,model.slots,[...model.layoutByDay],[...model.byDay]]);
 if(root.dataset.fingerprint===fingerprint){root.querySelectorAll('.day').forEach(b=>updateDateButton(b,dateSet));return}
 const sameMonth=root.dataset.renderedMonth===month;
 const anchor=sameMonth?[...root.querySelectorAll('.overview-week')].find(el=>el.getBoundingClientRect().bottom>root.getBoundingClientRect().top):null;
 const anchorDate=anchor?.querySelector('[data-date]')?.dataset.date;
 const anchorTop=anchor?.getBoundingClientRect().top;
 const focused=root.contains(document.activeElement)?document.activeElement?.dataset.date:null;
 root.dataset.fingerprint=fingerprint;root.dataset.renderedMonth=month;
 const frag=document.createDocumentFragment(),grid=()=>{const el=document.createElement('div');el.className='overview-grid';return el};
 const header=grid();
 header.classList.add('overview-weekdays');
 header.append(document.createElement('span'));
 for(const name of ['Пн','Вт','Ср','Чт','Пт','Сб','Вс']){
  const day=document.createElement('span');
  day.className='month-weekday';
  day.textContent=name;
  header.append(day);
 }
 frag.append(header);
 for(const week of model.weeks){const section=document.createElement('section');section.className='overview-week';const dates=grid();dates.append(document.createElement('span'));
 for(const day of week){dates.append(day.slice(0,7)===month.slice(0,7)?makeDateButton(day,dateSet,month):document.createElement('span'))}section.append(dates);
 const rows=grid();for(const slot of model.slots.filter(t=>week.some(day=>model.layoutByDay.has(day+'|'+t)))){const label=document.createElement('span');label.className='overview-time';label.textContent=slot||'—';rows.append(label);for(const day of week){const cell=document.createElement('div');cell.className='overview-cell';if(day.slice(0,7)!==month.slice(0,7))cell.classList.add('overview-outside');
 for(const entry of model.layoutByDay.get(day+'|'+slot)||[]){
  const tile=document.createElement('div');
  const shown=(model.byDay.get(day+'|'+slot)||[]).includes(entry);
  if(!shown){tile.style.visibility='hidden';tile.setAttribute('aria-hidden','true')}
  tile.className='overview-pair';
  tile.dataset.kind=String(calendarKind(entry.kind));
  tile.lang='ru';
  tile.setAttribute('aria-label',[entry.subject,entry.time,entry.kind].filter(Boolean).join(', '));
  const key=subjectKey(entry.subject);
  const name=subjectShortNames.get(key)||entry.subject||'Занятие';
  const label=document.createElement('span');
  label.className='overview-pair-name';
  label.textContent=shortNames.get(name)||name;
  tile.append(label);
  const mobileName=mobileNames.get(key);
  if(mobileName&&mobileName!==label.textContent){
   label.classList.add('overview-pair-name-wide');
   const mobileLabel=document.createElement('span');
   mobileLabel.className='overview-pair-name overview-pair-name-mobile';
   mobileLabel.textContent=mobileName;
   tile.append(mobileLabel);
  }
  tile.title=entry.subject||'Занятие';
  cell.append(tile);
 }rows.append(cell)}}section.append(rows);frag.append(section)}
 if(!model.slots.length){const note=document.createElement('p');note.className='overview-note';note.textContent=!schedule||schedule.status==='unavailable'?'Расписание пока недоступно':calendarSubject?'Нет занятий по выбранному предмету в этом месяце':'Нет занятий в доступном расписании на этот месяц';frag.append(note)}
 root.replaceChildren(frag);
 if(anchorDate&&root.scrollTop>1){const next=root.querySelector('[data-date="'+anchorDate+'"]')?.closest('.overview-week');if(next)root.scrollTop+=next.getBoundingClientRect().top-anchorTop}
 if(focused)root.querySelector('[data-date="'+focused+'"]')?.focus({preventScroll:true});
}

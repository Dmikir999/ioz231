import { date, daysFrom, monday, calendarEntries, calendarKind, fmt } from './domain.mjs';
export function monthOverviewModel(entries,month,subject='',weekStart=null){
 const d=date(month),prefix=month.slice(0,7),start=monday(month);
 const total=Math.ceil(((d.getUTCDay()+6)%7+new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate())/7)*7;
 const inScope=dt=>weekStart?dt>=weekStart&&dt<=daysFrom(weekStart,6):dt?.slice(0,7)===prefix;
 const all=entries.filter(e=>!e.cancelled&&e.date&&inScope(e.date));
 const visible=calendarEntries(all,subject);
 const slots=[...new Set(all.map(e=>e.time||''))].sort((a,b)=>a&&b?a.localeCompare(b):a?-1:b?1:0);
 const byDay=new Map();
 for(const e of visible){const k=e.date+'|'+(e.time||'');if(!byDay.has(k))byDay.set(k,[]);byDay.get(k).push(e)}
 const layoutByDay=new Map();for(const e of all){const k=e.date+'|'+(e.time||'');if(!layoutByDay.has(k))layoutByDay.set(k,[]);layoutByDay.get(k).push(e)}
 return {slots,byDay,layoutByDay,weeks:Array.from({length:weekStart?1:total/7},(_,w)=>Array.from({length:7},(_,i)=>daysFrom(weekStart||start,w*7+i)))};
}
const compactSubjects=new Map([
 ['история отечественной культуры',['Ист. культ.','Культ.']],
 ['логика и теория аргументации',['Логика','Логика']],
 ['методика обучения истории',['Метод. ист.','Ист.']],
 ['методика обучения обществознанию',['Метод. общ.','Общ.']],
 ['музейная педагогика',['Муз. пед.','Музей']],
 ['политология',['Полит.','Полит.']],
 ['профессиональная этика преподавателя социально-гуманитарных дисциплин',['Проф. этика','Этика']],
 ['кв образовательное пространство столичного мегаполиса',['Город. среда','Город']],
 ['кв организация проектной деятельности обучающихся при изучении обществознания',['Учеб. проект','Проект']],
]);
const overviewSubjectKey=subject=>String(subject||'').trim().replace(/\s+/gu,' ').toLocaleLowerCase('ru-RU');
export function overviewSubjectLabel(subject,subjectShortNames=new Map(),oneLine=false){
 const key=overviewSubjectKey(subject);
 const known=compactSubjects.get(key);
 if(known)return known[oneLine?1:0];
 return (subjectShortNames.get(key)||String(subject||'Занятие').trim()).replace(/^кв\s+/iu,'')||'Занятие';
}
// Inline blocks keep long words from breaking into arbitrary fragments in seven narrow columns.
function overviewName(subject,shortNames,oneLine){
 const name=overviewSubjectLabel(subject,shortNames,oneLine);
 const label=document.createElement('span');label.className='overview-pair-name';
 if(compactSubjects.has(overviewSubjectKey(subject)))label.dataset.curated='true';
 for(const [i,word] of String(name).trim().split(/\s+/u).entries()){
  if(i)label.append(' ');
  const token=document.createElement('span');token.className='overview-pair-word';token.textContent=word;label.append(token);
 }
 return label;
}
export function renderMonthOverview(root,{month,weekStart=null,selected,schedule,calendarSubject,dateSet,makeDateButton,updateDateButton,subjectShortNames}){
 const entries=schedule?.entries||[],model=monthOverviewModel(entries,month,calendarSubject,weekStart);
 const fingerprint=JSON.stringify([month,weekStart,calendarSubject,schedule?.status,model.slots,[...model.layoutByDay],[...model.byDay]]);
 if(root.dataset.fingerprint===fingerprint){root.querySelectorAll('.day').forEach(b=>updateDateButton(b,dateSet));return}
 const sameMonth=root.dataset.renderedMonth===month;
 const anchor=sameMonth?[...root.querySelectorAll('.overview-week')].find(el=>el.getBoundingClientRect().bottom>root.getBoundingClientRect().top):null;
 const anchorDate=anchor?.querySelector('[data-date]')?.dataset.date;
 const anchorTop=anchor?.getBoundingClientRect().top;
 const focused=root.contains(document.activeElement)?document.activeElement?.dataset.date:null;
 root.dataset.fingerprint=fingerprint;root.dataset.renderedMonth=month;
 const frag=document.createDocumentFragment(),grid=()=>{const el=document.createElement('div');el.className='overview-grid';return el};
 const header=grid();header.append(document.createElement('span'));for(const name of ['Пн','Вт','Ср','Чт','Пт','Сб','Вс']){const el=document.createElement('span');el.className='month-weekday';el.textContent=name;header.append(el)}frag.append(header);
 for(const week of model.weeks){const section=document.createElement('section');section.className='overview-week';const dates=grid();dates.append(document.createElement('span'));
 for(const day of week){dates.append((weekStart||day.slice(0,7)===month.slice(0,7))?makeDateButton(day,dateSet,day.slice(0,7)+'-01'):document.createElement('span'))}section.append(dates);
 const rows=grid();for(const slot of model.slots.filter(t=>week.some(day=>model.layoutByDay.has(day+'|'+t)))){const label=document.createElement('span');label.className='overview-time';label.textContent=slot||'—';rows.append(label);for(const day of week){const cell=document.createElement('div');cell.className='overview-cell';if(!weekStart&&day.slice(0,7)!==month.slice(0,7))cell.classList.add('overview-outside');
 const entriesInCell=model.layoutByDay.get(day+'|'+slot)||[];
 const visibleInCell=model.byDay.get(day+'|'+slot)||[];
 const elective=e=>/^кв(?:\s|$)/iu.test(String(e.subject||'').trim());
 const combined=entriesInCell.length===2&&entriesInCell.every(elective)&&calendarKind(entriesInCell[0].kind)===calendarKind(entriesInCell[1].kind);
 if(combined){
  const b=document.createElement('div');b.className='overview-pair';b.dataset.kind=String(calendarKind(entriesInCell[0].kind));b.lang='ru';b.style.gap='2px';
  b.classList.toggle('is-combined',visibleInCell.length>1);
  b.title=visibleInCell.map(e=>e.subject).join(' / ');b.setAttribute('aria-label',b.title);
  if(!visibleInCell.length){b.style.visibility='hidden';b.setAttribute('aria-hidden','true')}
  for(const [index,entry] of visibleInCell.entries()){if(index>0){const line=document.createElement('span');line.setAttribute('aria-hidden','true');line.style.cssText='display:block;width:72%;height:1px;flex:0 0 1px;background:currentColor;opacity:.25;border-radius:1px';b.append(line)}const label=overviewName(entry.subject,subjectShortNames,visibleInCell.length>1);b.append(label)}cell.append(b);
 }else{
 if(entriesInCell.length>1)cell.classList.add('overview-split');for(const entry of entriesInCell){const b=document.createElement('div');const shown=visibleInCell.includes(entry);if(!shown){b.style.visibility='hidden';b.setAttribute('aria-hidden','true')}b.className='overview-pair';b.dataset.kind=String(calendarKind(entry.kind));b.lang='ru';b.setAttribute('aria-label',[entry.subject,entry.time,entry.kind].filter(Boolean).join(', '));const label=overviewName(entry.subject,subjectShortNames,entriesInCell.length>1);b.append(label);b.title=entry.subject||'Занятие';cell.append(b)}
 }rows.append(cell)}}section.append(rows);frag.append(section)}
 if(!model.slots.length){const note=document.createElement('p');note.className='overview-note';note.textContent=!schedule||schedule.status==='unavailable'?'Расписание пока недоступно':calendarSubject?'Нет занятий по выбранному предмету в выбранном периоде':'Нет занятий в доступном расписании на выбранный период';frag.append(note)}
 root.replaceChildren(frag);
 if(!sameMonth||weekStart)root.scrollTop=0;
 if(anchorDate&&root.scrollTop>1){const next=root.querySelector('[data-date="'+anchorDate+'"]')?.closest('.overview-week');if(next)root.scrollTop+=next.getBoundingClientRect().top-anchorTop}
 if(focused)root.querySelector('[data-date="'+focused+'"]')?.focus({preventScroll:true});
}

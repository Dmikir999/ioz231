import { date, daysFrom, monday, calendarEntries, calendarKind, fmt } from './domain.mjs';
export function monthOverviewModel(entries,month,subject=''){
 const d=date(month),prefix=month.slice(0,7),start=monday(month);
 const total=Math.ceil(((d.getUTCDay()+6)%7+new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate())/7)*7;
 const all=entries.filter(e=>!e.cancelled&&e.date?.slice(0,7)===prefix);
 const visible=calendarEntries(all,subject);
 const slots=[...new Set(visible.map(e=>e.time||''))].sort((a,b)=>a&&b?a.localeCompare(b):a?-1:b?1:0);
 const byDay=new Map();
 for(const e of visible){const k=e.date+'|'+(e.time||'');if(!byDay.has(k))byDay.set(k,[]);byDay.get(k).push(e)}
 return {slots,byDay,weeks:Array.from({length:total/7},(_,w)=>Array.from({length:7},(_,i)=>daysFrom(start,w*7+i)))};
}
const shortNames=new Map([['Методика обучения истории','Методика истории'],['Методика обучения обществознанию','Методика общ.'],['Профессиональная этика','Проф. этика'],['Музейная педагогика','Музейная пед.']]);
const uiIcons={"practice":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m15 5 4 4M4 20l4.5-1 12-12a2.8 2.8 0 0 0-4-4l-12 12L4 20Z\"/></svg>","lecture":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 6c-2.5-2-6-2-10-1v14c4-1 7.5-1 10 1 2.5-2 6-2 10-1V5c-4-1-7.5-1-10 1v14\"/></svg>","room":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z\"/><circle cx=\"12\" cy=\"10\" r=\"2.5\"/></svg>","teacher":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"7\" r=\"4\"/><path d=\"M3 21v-2a6 6 0 0 1 6-6h6a6 6 0 0 1 6 6v2Z\"/></svg>","other":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><path d=\"M9 8h6m-6 4h6m-6 4h4\"/></svg>"};
function kindIcon(kind){return /практик|семинар|лаборатор/i.test(kind||'')?uiIcons.practice:/лекци/i.test(kind||'')?uiIcons.lecture:uiIcons.other}
function openPair(entry,trigger){
 const dialog=document.createElement('dialog');dialog.className='overview-dialog';dialog.setAttribute('aria-label',entry.subject||'Занятие');
 const add=(tag,value)=>{const el=document.createElement(tag);el.textContent=value;dialog.append(el);return el};
 const close=add('button','×');close.className='overview-close';close.setAttribute('aria-label','Закрыть');close.onclick=()=>dialog.close();
 add('p',new Intl.DateTimeFormat('ru-RU',{weekday:'long',day:'numeric',month:'long',timeZone:'UTC'}).format(date(entry.date))).className='overview-detail-date';add('h2',entry.subject||'Занятие');add('p',[entry.time,entry.end].filter(Boolean).join('–')).className='overview-detail-time';const kind=add('p',entry.kind||'Занятие');kind.className='overview-detail-kind';kind.dataset.kind=String(calendarKind(entry.kind));kind.insertAdjacentHTML('afterbegin',kindIcon(entry.kind));const meta=document.createElement('div');meta.className='overview-detail-meta';dialog.append(meta);meta.append(kind);if(entry.room){const room=add('p','Ауд. '+entry.room);room.insertAdjacentHTML('afterbegin',uiIcons.room);meta.append(room)}if(entry.teacher){const teacher=add('p',entry.teacher);teacher.className='overview-detail-teacher';teacher.insertAdjacentHTML('afterbegin',uiIcons.teacher)}
 if(entry.change_url&&/^https:\/\/vk\.com\/wall-?\d+_\d+$/.test(entry.change_url)){const link=add('a','Изменение ВКонтакте');link.href=entry.change_url;link.target='_blank';link.rel='noopener'}
 dialog.addEventListener('close',()=>{dialog.remove();if(trigger.isConnected)trigger.focus({preventScroll:true})},{once:true});
 document.body.append(dialog);dialog.showModal();close.focus({preventScroll:true});
}
export function renderMonthOverview(root,{month,selected,schedule,calendarSubject,dateSet,makeDateButton,updateDateButton,subjectShortNames}){
 const entries=schedule?.entries||[],model=monthOverviewModel(entries,month,calendarSubject);
 const fingerprint=JSON.stringify([month,calendarSubject,schedule?.status,model.slots,[...model.byDay]]);
 if(root.dataset.fingerprint===fingerprint){root.querySelectorAll('.day').forEach(b=>updateDateButton(b,dateSet));return}
 const sameMonth=root.dataset.renderedMonth===month;
 const anchor=sameMonth?[...root.querySelectorAll('.overview-week')].find(el=>el.getBoundingClientRect().bottom>0):null;
 const anchorDate=anchor?.querySelector('[data-date]')?.dataset.date;
 const anchorTop=anchor?.getBoundingClientRect().top;
 const focused=root.contains(document.activeElement)?document.activeElement?.dataset.date:null;
 root.dataset.fingerprint=fingerprint;root.dataset.renderedMonth=month;
 const frag=document.createDocumentFragment(),grid=()=>{const el=document.createElement('div');el.className='overview-grid';return el};
 const header=grid();header.append(document.createElement('span'));for(const name of ['Пн','Вт','Ср','Чт','Пт','Сб','Вс']){const el=document.createElement('span');el.className='month-weekday';el.textContent=name;header.append(el)}frag.append(header);
 for(const week of model.weeks){const section=document.createElement('section');section.className='overview-week';const dates=grid();dates.append(document.createElement('span'));
 for(const day of week){dates.append(day.slice(0,7)===month.slice(0,7)?makeDateButton(day,dateSet,month):document.createElement('span'))}section.append(dates);
 const rows=grid();for(const slot of model.slots.filter(t=>week.some(day=>model.byDay.has(day+'|'+t)))){const label=document.createElement('span');label.className='overview-time';label.textContent=slot||'—';rows.append(label);for(const day of week){const cell=document.createElement('div');cell.className='overview-cell';if(day.slice(0,7)!==month.slice(0,7))cell.classList.add('overview-outside');
 for(const entry of model.byDay.get(day+'|'+slot)||[]){const b=document.createElement('button');b.type='button';b.className='overview-pair';b.dataset.kind=String(calendarKind(entry.kind));b.lang='ru';b.setAttribute('aria-label',[entry.subject,entry.time,entry.kind].filter(Boolean).join(', '));const name=subjectShortNames.get(String(entry.subject||'').trim().replace(/\s+/g,' ').toLocaleLowerCase('ru-RU'))||entry.subject||'Занятие';const label=document.createElement('span');label.className='overview-pair-name';label.textContent=shortNames.get(name)||name;b.append(label);b.title=entry.subject||'Занятие';b.onclick=()=>openPair(entry,b);cell.append(b)}rows.append(cell)}}section.append(rows);frag.append(section)}
 if(!model.slots.length){const note=document.createElement('p');note.className='overview-note';note.textContent=!schedule||schedule.status==='unavailable'?'Расписание пока недоступно':calendarSubject?'Нет занятий по выбранному предмету в этом месяце':'Нет занятий в доступном расписании на этот месяц';frag.append(note)}
 root.replaceChildren(frag);
 if(anchorDate&&window.scrollY>1){const next=root.querySelector('[data-date="'+anchorDate+'"]')?.closest('.overview-week');if(next)window.scrollBy(0,next.getBoundingClientRect().top-anchorTop)}
 if(focused)root.querySelector('[data-date="'+focused+'"]')?.focus({preventScroll:true});
}

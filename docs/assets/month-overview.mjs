import { date, daysFrom, monday, calendarEntries, calendarKind, fmt } from './domain.mjs';
export function monthOverviewModel(entries,month,subject=''){
 const d=date(month),prefix=month.slice(0,7),start=monday(month);
 const total=Math.ceil(((d.getUTCDay()+6)%7+new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate())/7)*7;
 const all=entries.filter(e=>!e.cancelled&&e.date?.slice(0,7)===prefix);
 const slots=[...new Set(all.map(e=>e.time||''))].sort();
 const byDay=new Map();
 for(const e of calendarEntries(all,subject)){const k=e.date+'|'+(e.time||'');if(!byDay.has(k))byDay.set(k,[]);byDay.get(k).push(e)}
 return {slots,byDay,weeks:Array.from({length:total/7},(_,w)=>Array.from({length:7},(_,i)=>daysFrom(start,w*7+i)))};
}
const shortNames=new Map([['Методика обучения истории','Методика истории'],['Методика обучения обществознанию','Методика общ.'],['Профессиональная этика','Проф. этика'],['Музейная педагогика','Музейная пед.']]);
function openPair(entry,trigger){
 const dialog=document.createElement('dialog');dialog.className='overview-dialog';dialog.setAttribute('aria-label',entry.subject||'Занятие');
 const add=(tag,value)=>{const el=document.createElement(tag);el.textContent=value;dialog.append(el);return el};
 const close=add('button','×');close.className='overview-close';close.setAttribute('aria-label','Закрыть');close.onclick=()=>dialog.close();
 add('p',new Intl.DateTimeFormat('ru-RU',{weekday:'long',day:'numeric',month:'long',timeZone:'UTC'}).format(date(entry.date))).className='overview-detail-date';add('h2',entry.subject||'Занятие');add('p',[entry.time,entry.end].filter(Boolean).join('–')).className='overview-detail-time';const kind=add('p',entry.kind||'Занятие');kind.className='overview-detail-kind';kind.dataset.kind=String(calendarKind(entry.kind));if(entry.room)add('p','Ауд. '+entry.room);if(entry.teacher)add('p',entry.teacher);
 if(entry.change_url&&/^https:\/\/vk\.com\/wall-?\d+_\d+$/.test(entry.change_url)){const link=add('a','Изменение ВКонтакте');link.href=entry.change_url;link.target='_blank';link.rel='noopener'}
 dialog.addEventListener('close',()=>{dialog.remove();if(trigger.isConnected)trigger.focus({preventScroll:true})},{once:true});
 document.body.append(dialog);dialog.showModal();close.focus({preventScroll:true});
}
export function renderMonthOverview(root,{month,selected,schedule,calendarSubject,dateSet,makeDateButton,updateDateButton,subjectShortNames}){
 const entries=schedule?.entries||[],model=monthOverviewModel(entries,month,calendarSubject);
 const fingerprint=JSON.stringify([month,calendarSubject,schedule?.status,model.slots,[...model.byDay]]);
 if(root.dataset.fingerprint===fingerprint){root.querySelectorAll('.day').forEach(b=>updateDateButton(b,dateSet));return}
 root.dataset.fingerprint=fingerprint;
 const frag=document.createDocumentFragment(),grid=()=>{const el=document.createElement('div');el.className='overview-grid';return el};
 const header=grid();header.append(document.createElement('span'));for(const name of ['Пн','Вт','Ср','Чт','Пт','Сб','Вс']){const el=document.createElement('span');el.className='month-weekday';el.textContent=name;header.append(el)}frag.append(header);
 for(const week of model.weeks){const section=document.createElement('section');section.className='overview-week';const dates=grid();dates.append(document.createElement('span'));
 for(const day of week){dates.append(day.slice(0,7)===month.slice(0,7)?makeDateButton(day,dateSet,month):document.createElement('span'))}section.append(dates);
 const rows=grid();for(const slot of model.slots){const label=document.createElement('span');label.className='overview-time';label.textContent=slot||'—';rows.append(label);for(const day of week){const cell=document.createElement('div');cell.className='overview-cell';
 for(const entry of model.byDay.get(day+'|'+slot)||[]){const b=document.createElement('button');b.type='button';b.className='overview-pair';b.dataset.kind=String(calendarKind(entry.kind));b.lang='ru';b.setAttribute('aria-label',[entry.subject,entry.time,entry.kind].filter(Boolean).join(', '));const name=subjectShortNames.get(String(entry.subject||'').trim().replace(/\s+/g,' ').toLocaleLowerCase('ru-RU'))||entry.subject||'Занятие';b.textContent=shortNames.get(name)||name;b.onclick=()=>openPair(entry,b);cell.append(b)}rows.append(cell)}}section.append(rows);frag.append(section)}
 if(!model.slots.length){const note=document.createElement('p');note.className='overview-note';note.textContent='Нет занятий в доступном расписании на этот месяц';frag.append(note)}
 root.replaceChildren(frag);
}

import { calendarCountLabel, date, dnames, fmt, todayMoscow } from './domain.mjs';

function calendarIndicator(counts){
 if(!counts||!counts.some(Boolean))return '';
 const fills=['var(--lecture-fill)','var(--practice-fill)','var(--other-fill)'],inks=['var(--lecture-ink)','var(--practice-ink)','var(--other-ink)'];
 const parts=counts.map((n,k)=>({n,k})).filter(p=>p.n);
 const width=parts.length===1?18:parts.length===2?32:34,left=(34-width)/2,seg=width/parts.length;
 const shapes=parts.map(({n,k},i)=>{
  const x=left+i*seg,end=x+seg;
  let shape;
  if(parts.length===1)shape='<rect x="'+x+'" y="0" width="'+width+'" height="12" rx="6" fill="'+fills[k]+'"/>';
  else if(i===0)shape='<path d="M'+end+' 0 H'+(x+6)+' A6 6 0 0 0 '+(x+6)+' 12 H'+end+' Z" fill="'+fills[k]+'"/>';
  else if(i===parts.length-1)shape='<path d="M'+x+' 0 H'+(end-6)+' A6 6 0 0 1 '+(end-6)+' 12 H'+x+' Z" fill="'+fills[k]+'"/>';
  else shape='<rect x="'+x+'" y="0" width="'+seg+'" height="12" fill="'+fills[k]+'"/>';
  return shape+'<text x="'+(x+seg/2)+'" y="9" text-anchor="middle" font-size="'+(parts.length===3||n>9?'8':'9.5')+'" font-weight="600" fill="'+inks[k]+'">'+n+'</text>';
 }).join('');
 return '<svg viewBox="0 0 34 12" aria-hidden="true" focusable="false">'+shapes+'</svg>';
}

export function createDayButtons({ getSelected, getSubject, selectDate }){
 const renderedCounts = new WeakMap();
 function makeDateButton(dt,dateSet,month=null){
  const dd=date(dt),current=dt===getSelected(),now=todayMoscow(),btn=document.createElement('button');
  btn.type='button';btn.className='day'+(current?' active':'')+(dt===now?' today':'')+(month&&dt.slice(0,7)!==month.slice(0,7)?' outside':'')+(getSubject()&&!dateSet.has(dt)?' filtered-empty':'');
  btn.dataset.date=dt;btn.setAttribute('aria-label',fmt.format(dd)+' '+dd.getUTCFullYear()+calendarCountLabel(dateSet.get(dt)));btn.setAttribute('aria-pressed',String(current));if(dt===now)btn.setAttribute('aria-current','date');
  btn.innerHTML=(month?'':'<span>'+dnames[dd.getUTCDay()]+'</span>')+'<strong><b>'+dd.getUTCDate()+'</b></strong><i class="pair-indicator" aria-hidden="true">'+calendarIndicator(dateSet.get(dt))+'</i>';
  renderedCounts.set(btn, dateSet.get(dt));
  btn.onclick=e=>selectDate(dt,e.detail===0);
  return btn;
 }
 function updateDateButton(btn,dateSet){
  const dt=btn.dataset.date,active=dt===getSelected(),now=dt===todayMoscow();
  btn.classList.toggle('active',active);btn.classList.toggle('today',now);btn.classList.toggle('filtered-empty',!!getSubject()&&!dateSet.has(dt));
  btn.setAttribute('aria-pressed',String(active));if(now)btn.setAttribute('aria-current','date');else btn.removeAttribute('aria-current');
  const counts=dateSet.get(dt);
  if(renderedCounts.has(btn) && renderedCounts.get(btn)===counts)return;
  const day=date(dt);
  btn.setAttribute('aria-label',fmt.format(day)+' '+day.getUTCFullYear()+calendarCountLabel(counts));
  btn.querySelector('i').innerHTML=calendarIndicator(counts);
  renderedCounts.set(btn,counts);
 }
 return { makeDateButton, updateDateButton };
}

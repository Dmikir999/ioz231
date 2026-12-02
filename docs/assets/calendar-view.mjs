import {
 calendarCountLabel, calendarLabel, date, dnames, fmt, monthStart, monthWeeks,
 todayMoscow, weekDates, weekdaysMondayFirst
} from './domain.mjs';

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
export function createDateButtons(getSelection, onSelect) {
 function updateDateButton(button, dateSet, selected) {
  const state = getSelection();
  const day = button.dataset.date;
  const parsed = date(day);
  const counts = dateSet.get(day);
  const active = day === (selected ?? state.selected);
  const today = day === todayMoscow();

  button.classList.toggle('active', active);
  button.classList.toggle('today', today);
  button.classList.toggle('filtered-empty', Boolean(state.calendarSubject) && !counts);
  button.setAttribute('aria-pressed', String(active));
  if (today) button.setAttribute('aria-current', 'date');
  else button.removeAttribute('aria-current');
  button.setAttribute('aria-label', fmt.format(parsed) + ' ' + parsed.getUTCFullYear() + calendarCountLabel(counts));
  const indicator = button.querySelector('i');
  const markup = calendarIndicator(counts);
  if (indicator.innerHTML !== markup) indicator.innerHTML = markup;
 }

 function makeDateButton(day, dateSet, month = null, selected) {
  const parsed = date(day);
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'day';
  button.classList.toggle('outside', Boolean(month) && monthStart(day) !== month);
  button.dataset.date = day;
  button.innerHTML = (month ? '' : '<span>' + dnames[parsed.getUTCDay()] + '</span>')
   + '<strong>' + parsed.getUTCDate() + '</strong><i class="pair-indicator" aria-hidden="true"></i>';
  button.onclick = event => onSelect(day, event.detail === 0);
  updateDateButton(button, dateSet, selected);
  return button;
 }

 return { makeDateButton, updateDateButton };
}

export function monthPanel(month, className) {
 const panel = document.createElement('section');
 panel.className = className;
 panel.dataset.month = month;
 const title = document.createElement('h3');
 title.className = 'month-panel-title';
 title.textContent = calendarLabel(month, false, month).text;
 panel.append(title);
 return panel;
}

export function weekdayLabel(name) {
 const label = document.createElement('span');
 label.className = 'month-weekday';
 label.textContent = name;
 return label;
}

export function compactMonthPanel(month, dateSet, makeDateButton) {
 const panel = monthPanel(month, 'month-panel');
 const grid = document.createElement('div');
 grid.className = 'days month-view';
 grid.setAttribute('role', 'group');
 grid.setAttribute('aria-label', panel.firstElementChild.textContent);
 grid.append(...weekdaysMondayFirst.map(weekdayLabel));

 for (const week of monthWeeks(month)) {
  const row = document.createElement('div');
  row.className = 'month-week-row';
  for (const day of week) {
   if (monthStart(day) === month) {
    row.append(makeDateButton(day, dateSet, month));
   } else {
    const blank = document.createElement('span');
    blank.className = 'month-blank';
    blank.setAttribute('aria-hidden', 'true');
    row.append(blank);
   }
  }
  grid.append(row);
 }
 panel.append(grid);
 return panel;
}

export function renderCompactWeek(root, start, dateSet, { makeDateButton, updateDateButton, clearSelectionMotion }) {
 if (root.firstElementChild?.dataset.date === start) {
  for (const button of root.children) updateDateButton(button, dateSet);
 } else {
  clearSelectionMotion();
  root.replaceChildren(...weekDates(start).map(day => makeDateButton(day, dateSet)));
 }
}

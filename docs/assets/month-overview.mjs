import { calendarKind, monthStart, monthWeeks, subjectKey, weekdaysMondayFirst, weekDates } from './domain.mjs';
import { weekdayLabel } from './calendar-view.mjs';

const slotKey = (day, time) => day + '|' + time;
const isElective = entry => /^кв(?:\s|$)/iu.test(String(entry.subject || '').trim());
const shortNames = new Map([
 ['Методика обучения истории', 'Методика истории'],
 ['Методика обучения обществознанию', 'Методика общ.'],
 ['Профессиональная этика', 'Проф. этика'],
 ['Музейная педагогика', 'Музейная пед.']
]);
const lastRender = new WeakMap();
const emptyEntries = [];

function addToSlot(map, key, entry) {
 if (!map.has(key)) map.set(key, []);
 map.get(key).push(entry);
}

export function monthOverviewModel(entries, month, subject = '', weekStart = null) {
 const weeks = weekStart ? [weekDates(weekStart)] : monthWeeks(month);
 const days = new Set(weeks.flat().filter(day => weekStart || monthStart(day) === month));
 const times = new Set();
 const byDay = new Map();
 const layoutByDay = new Map();

 for (const entry of entries) {
  if (entry.cancelled || !days.has(entry.date)) continue;
  const time = entry.time || '';
  const key = slotKey(entry.date, time);
  times.add(time);
  addToSlot(layoutByDay, key, entry);
  if (!subject || subjectKey(entry.subject) === subject) addToSlot(byDay, key, entry);
 }

 const slots = [...times].sort((a, b) => a && b ? a.localeCompare(b) : a ? -1 : b ? 1 : 0);
 return { slots, byDay, layoutByDay, weeks };
}

function overviewGrid() {
 const grid = document.createElement('div');
 grid.className = 'overview-grid';
 return grid;
}

function displayName(entry, subjectShortNames) {
 const name = subjectShortNames.get(subjectKey(entry.subject)) || entry.subject || 'Занятие';
 return shortNames.get(name) || name.replace(/^кв\s+/iu, '').replace(/^Проектная деятельность$/iu, 'Проекты');
}

function pairTile(kind, title, label, shown) {
 const tile = document.createElement('div');
 tile.className = 'overview-pair';
 tile.dataset.kind = String(kind);
 tile.lang = 'ru';
 tile.title = title;
 tile.setAttribute('aria-label', label);
 if (!shown) {
  tile.style.visibility = 'hidden';
  tile.setAttribute('aria-hidden', 'true');
 }
 return tile;
}

function makePairName(entry, subjectShortNames) {
 const label = document.createElement('span');
 label.className = 'overview-pair-name';
 label.textContent = displayName(entry, subjectShortNames);
 return label;
}

function renderCell(all, visible, subjectShortNames, outside) {
 const cell = document.createElement('div');
 cell.className = 'overview-cell';
 if (outside) cell.classList.add('overview-outside');
 const combined = all.length === 2 && all.every(isElective)
  && calendarKind(all[0].kind) === calendarKind(all[1].kind);

 if (combined) {
  const title = visible.map(entry => entry.subject).join(' / ');
  const tile = pairTile(calendarKind(all[0].kind), title, title, visible.length > 0);
  tile.style.gap = '2px';
  for (const [index, entry] of visible.entries()) {
   if (index > 0) {
    const divider = document.createElement('span');
    divider.style.cssText = 'display:block;width:72%;height:1px;flex:0 0 1px;background:currentColor;opacity:.25;border-radius:1px';
    divider.setAttribute('aria-hidden', 'true');
    tile.append(divider);
   }
   const label = makePairName(entry, subjectShortNames);
   if (visible.length > 1) {
    Object.assign(label.style, { webkitLineClamp: '2', lineHeight: '1.05', flexShrink: '1', minHeight: '0' });
   }
   tile.append(label);
  }
  cell.append(tile);
 } else {
  if (all.length > 1) cell.classList.add('overview-split');
  for (const entry of all) {
   const tile = pairTile(calendarKind(entry.kind), entry.subject || 'Занятие',
    [entry.subject, entry.time, entry.kind].filter(Boolean).join(', '), visible.includes(entry));
   tile.append(makePairName(entry, subjectShortNames));
   cell.append(tile);
  }
 }
 return cell;
}

function renderWeek(week, model, options) {
 const { month, weekStart, dateSet, makeDateButton, selected, subjectShortNames } = options;
 const section = document.createElement('section');
 section.className = 'overview-week';
 const dates = overviewGrid();
 dates.append(document.createElement('span'));
 const contains = day => weekStart || monthStart(day) === month;
 for (const day of week) {
  dates.append(contains(day)
   ? makeDateButton(day, dateSet, monthStart(day), selected)
   : document.createElement('span'));
 }
 const rows = overviewGrid();
 for (const time of model.slots) {
  if (!week.some(day => model.layoutByDay.has(slotKey(day, time)))) continue;
  const timeLabel = document.createElement('span');
  timeLabel.className = 'overview-time';
  timeLabel.textContent = time || '—';
  rows.append(timeLabel);
  for (const day of week) {
   const key = slotKey(day, time);
   rows.append(renderCell(model.layoutByDay.get(key) || emptyEntries,
    model.byDay.get(key) || emptyEntries, subjectShortNames, !contains(day)));
  }
 }
 section.append(dates, rows);
 return section;
}

export function renderMonthOverview(root, options) {
 const { month, weekStart = null, selected, schedule, calendarSubject, dateSet, updateDateButton } = options;
 const entries = schedule?.entries || emptyEntries;
 const previous = lastRender.get(root);
 const scope = JSON.stringify([month, weekStart, calendarSubject, schedule?.status]);
 const updateButtons = () => {
  for (const button of root.querySelectorAll('.day')) updateDateButton(button, dateSet, selected);
 };

 if (previous?.entries === entries && previous.scope === scope && root.childElementCount) {
  updateButtons();
  return;
 }

 const model = monthOverviewModel(entries, month, calendarSubject, weekStart);
 const fingerprint = JSON.stringify([scope, model.slots, [...model.layoutByDay], [...model.byDay]]);
 lastRender.set(root, { entries, scope, fingerprint, month });
 if (previous?.fingerprint === fingerprint && root.childElementCount) {
  updateButtons();
  return;
 }

 const sameMonth = previous?.month === month;
 const anchor = sameMonth
  ? [...root.querySelectorAll('.overview-week')].find(row => row.getBoundingClientRect().bottom > root.getBoundingClientRect().top)
  : null;
 const anchorDate = anchor?.querySelector('[data-date]')?.dataset.date;
 const anchorTop = anchor?.getBoundingClientRect().top;
 const focused = root.contains(document.activeElement) ? document.activeElement?.dataset.date : null;
 const header = overviewGrid();
 header.append(document.createElement('span'), ...weekdaysMondayFirst.map(weekdayLabel));
 const fragment = document.createDocumentFragment();
 fragment.append(header, ...model.weeks.map(week => renderWeek(week, model, options)));
 if (!model.slots.length) {
  const note = document.createElement('p');
  note.className = 'overview-note';
  if (!schedule || schedule.status === 'unavailable') {
   note.textContent = 'Расписание пока недоступно';
  } else {
   note.textContent = calendarSubject
    ? 'Нет занятий по выбранному предмету в выбранном периоде'
    : 'Нет занятий в доступном расписании на выбранный период';
  }
  fragment.append(note);
 }
 root.replaceChildren(fragment);
 if (!sameMonth || weekStart) root.scrollTop = 0;
 if (anchorDate && root.scrollTop > 1) {
  const next = root.querySelector(`[data-date="${anchorDate}"]`)?.closest('.overview-week');
  if (next) root.scrollTop += next.getBoundingClientRect().top - anchorTop;
 }
 if (focused) root.querySelector(`[data-date="${focused}"]`)?.focus({ preventScroll: true });
}

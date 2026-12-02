import { renderMonthOverview } from './month-overview.mjs';
import { createMotion, MOTION, reducedMotion, weekSettleDuration } from './motion.mjs';
import { bindCalendarGestures } from './gestures.mjs';
import { createRefresh } from './refresh.mjs';
import { renderScheduleView } from './schedule-view.mjs';
import { createScheduleLoader } from './schedule-loader.mjs';
import { createSubjectFilter, subjectShortNames } from './subject-filter.mjs';
import { compactMonthPanel, createDateButtons, monthPanel, renderCompactWeek } from './calendar-view.mjs';
import { createMonthScroller } from './month-scroll.mjs';
import { buildCalendarCounts, calendarLabel, monday, monthShift, monthStart, todayMoscow, weekNavigationTarget } from './domain.mjs';
import { validDate } from './data.mjs';

const $ = id => document.getElementById(id);
const selectedStorageKey = 'ioz231:selectedDate';
const modeStorageKey = 'ioz231:calendarMode';

function readSelectedDate() {
 try {
  const value = sessionStorage.getItem(selectedStorageKey);
  if (validDate(value)) return value;
 } catch {}
 return todayMoscow();
}

function readCalendarMode() {
 try {
  if (localStorage.getItem(modeStorageKey) === 'long') return 'long';
 } catch {}
 return 'short';
}

let selected = readSelectedDate();
let viewMonth = monthStart(selected);
let monthMode = readCalendarMode();
let expanded = false;
let calendarSubject = '';
let lastCalendarToday = todayMoscow();

const detailed = () => monthMode === 'long';
const getState = () => ({ selected, expanded, viewMonth, detailed: detailed(), calendarSubject });
const week = $('days');
const compactMonths = $('monthScroll');
const overview = $('monthOverview');
const activeCalendar = () => detailed() ? overview : expanded ? compactMonths : week;

function saveSelectedDate(day = selected) {
 try { sessionStorage.setItem(selectedStorageKey, day); } catch {}
}

function setSelectedDate(day, followMonth = !expanded) {
 selected = day;
 if (followMonth) viewMonth = monthStart(day);
 saveSelectedDate();
}

function monthPreferredDate(month) {
 const today = todayMoscow();
 return monthStart(today) === month ? today : month;
}

function haptic() {
 try { navigator.vibrate?.(8); } catch {}
}

const dateButtons = createDateButtons(getState, selectDate);
const { makeDateButton, updateDateButton } = dateButtons;
let lastCalendarCounts;

function calendarDateSet() {
 const entries = loader.snapshot.entries;
 if (lastCalendarCounts?.entries !== entries || lastCalendarCounts.subject !== calendarSubject) {
  lastCalendarCounts = { entries, subject: calendarSubject, counts: buildCalendarCounts(entries, calendarSubject) };
 }
 return lastCalendarCounts.counts;
}

function setViewMenu(open, focus = false) {
 if (open) subjectFilter.setOpen(false);
 $('monthModes').hidden = !open;
 $('viewToggle').setAttribute('aria-expanded', String(open));
 if (focus) $('viewToggle').focus({ preventScroll: true });
}

document.addEventListener('pointerdown', event => {
 if (!event.target.closest('#viewPicker')) setViewMenu(false);
}, { passive: true });
document.addEventListener('keydown', event => {
 if (event.key === 'Escape' && !$('monthModes').hidden) {
  event.preventDefault();
  event.stopImmediatePropagation();
  setViewMenu(false, true);
 }
}, true);

function updateCalendarControls() {
 const label = calendarLabel(selected, expanded, viewMonth);
 const labelEl = $('weekLabel');
 const today = todayMoscow();
 labelEl.textContent = label.text;
 labelEl.classList.toggle('range-label', label.range);
 labelEl.title = label.title || label.text;
 $('today').disabled = false;
 $('today').dataset.returnNeeded = String(selected !== today || (expanded && viewMonth !== monthStart(today)));
 $('monthToggle').setAttribute('aria-expanded', String(expanded));
 $('monthToggle').setAttribute('aria-label', label.text + '. ' + (expanded ? 'Свернуть календарь месяца' : 'Раскрыть календарь месяца'));
 $('prev').hidden = expanded;
 $('next').hidden = expanded;
 $('monthPrev').hidden = true;
 $('monthNext').hidden = true;

 $('viewToggle').setAttribute('aria-label', 'Вид календаря: ' + (detailed() ? 'подробный' : 'компактный'));
 for (const icon of $('viewToggle').querySelectorAll('[data-icon]')) icon.hidden = icon.dataset.icon !== monthMode;
 $('monthModes').dataset.mode = monthMode;
 for (const button of $('monthModes').querySelectorAll('button')) {
  button.setAttribute('aria-pressed', String(button.dataset.mode === monthMode));
 }
}

function onMonthChange(month) {
 if (month === viewMonth) return;
 viewMonth = month;
 updateCalendarControls();
}

function overviewOptions(month, weekStart = null, previewDate) {
 return {
  month, weekStart, selected: previewDate, schedule: loader.snapshot, calendarSubject,
  dateSet: calendarDateSet(), makeDateButton, updateDateButton, subjectShortNames
 };
}

function updateDetailedPanel(panel) {
 renderMonthOverview(panel.lastElementChild, overviewOptions(panel.dataset.month));
}

const compactScroller = createMonthScroller(compactMonths, {
 compact: true, isActive: () => expanded && !detailed(), getViewMonth: () => viewMonth, onMonthChange,
 renderPanel: month => compactMonthPanel(month, calendarDateSet(), makeDateButton)
});
const detailedScroller = createMonthScroller(overview, {
 isActive: () => expanded && detailed(), onMonthChange,
 renderPanel(month) {
  const panel = monthPanel(month, 'detailed-month-panel');
  panel.append(document.createElement('div'));
  updateDetailedPanel(panel);
  return panel;
 }
});

function renderCalendar() {
 const entries = loader.snapshot.entries;
 subjectFilter.sync(entries);
 const long = detailed();
 const compactWasOpen = !compactMonths.hidden;
 overview.hidden = !long;
 overview.dataset.scale = expanded ? 'month' : 'week';
 overview.closest('.calendar-section').classList.toggle('overview-active', long);
 week.hidden = long || expanded;
 compactMonths.hidden = long || !expanded;
 $('monthViewport').hidden = compactMonths.hidden;
 updateCalendarControls();

 if (long) {
  compactScroller.cancelAnimation();
  if (expanded) {
   detailedScroller.render(viewMonth, updateDetailedPanel);
  } else {
   if (overview.firstElementChild?.matches('.detailed-month-panel')) overview.replaceChildren();
   renderMonthOverview(overview, overviewOptions(viewMonth, monday(selected)));
  }
 } else if (expanded) {
  const counts = calendarDateSet();
  compactScroller.render(viewMonth, panel => {
   for (const button of panel.querySelectorAll('.day')) updateDateButton(button, counts);
  }, compactWasOpen);
 } else {
  compactScroller.suspend();
  renderCompactWeek(week, monday(selected), calendarDateSet(), { ...dateButtons, clearSelectionMotion: motion.clearSelectionMotion });
  compactMonths.replaceChildren();
 }
}

function render() {
 renderCalendar();
 const changed = renderScheduleView({ schedule: loader.snapshot, selected, calendarSubject, refreshError: loader.refreshError }, {
  chooseCalendarSubject, cancelLessonMotion: motion.cancelLessonMotion
 });
 subjectFilter.syncSubjectHint($('calendarSubjectList').childElementCount > 0);
 return changed;
}

function chooseCalendarSubject(value) {
 subjectFilter.dismissSubjectHint();
 if (value === calendarSubject) return;
 calendarSubject = value;
 const height = motion.measureLessonHeight();
 if (render()) motion.animateLessons(height);
 subjectFilter.revealSelectedSubject();
}

const subjectFilter = createSubjectFilter({
 $, getSubject: () => calendarSubject, onSelect: chooseCalendarSubject,
 clearInvalidSubject: () => { calendarSubject = ''; }, closeFormatMenu: () => setViewMenu(false)
});

const motion = createMotion({
 $, getState, activeCalendar, calendarDateSet, makeDateButton,
 findMonthPanel: compactScroller.find, monthViewportInset: compactScroller.inset,
 renderDetailedPreview: (root, target) => renderMonthOverview(root, overviewOptions(monthStart(target), monday(target), target))
});

function selectDate(day, restoreFocus = false) {
 if (day === selected) return;
 const height = motion.measureLessonHeight();
 motion.prepareCalendarAnimation();
 setSelectedDate(day);
 haptic();
 const changed = render();
 motion.animateSelection();
 if (changed) motion.animateLessons(height);
 if (restoreFocus) activeCalendar().querySelector(`[data-date="${selected}"]`)?.focus({ preventScroll: true });
}

function returnToday() {
 const day = todayMoscow();
 const month = monthStart(day);
 if (detailed()) {
  const height = motion.measureLessonHeight();
  motion.prepareCalendarAnimation();
  setSelectedDate(day, true);
  const changed = render();
  if (expanded) detailedScroller.scrollToMonth(month);
  motion.animateSelection();
  if (changed) motion.animateLessons(height);
  return;
 }
 if (!expanded) {
  selectDate(day);
  return;
 }
 compactScroller.cancelAnimation();
 if (!compactScroller.find(month)) {
  viewMonth = month;
  renderCalendar();
 }
 selectDate(day);
 const row = compactScroller.find(month)?.querySelector(`[data-date="${day}"]`)?.closest('.month-week-row');
 if (!row) return;
 const bounds = compactMonths.getBoundingClientRect();
 const rect = row.getBoundingClientRect();
 const inset = compactScroller.inset();
 const bottom = parseFloat(getComputedStyle(compactMonths).scrollPaddingBottom) || 0;
 if (rect.top < bounds.top + inset || rect.bottom > bounds.bottom - bottom) {
  compactScroller.scrollToOffset(compactMonths.scrollTop + rect.top - bounds.top - inset, true);
 }
}

function navigateWeek(delta, drag = 0, velocity = 0) {
 if (expanded) return;
 const root = activeCalendar();
 const width = root.clientWidth;
 const slide = width > 0 && !reducedMotion() && typeof root.animate === 'function';
 const height = motion.measureLessonHeight();
 motion.prepareCalendarAnimation();
 if (slide) motion.buildWeekPreview(-delta, true);
 setSelectedDate(weekNavigationTarget(selected, delta));
 haptic();
 const changed = render();
 if (slide) {
  const start = drag + delta * width;
  motion.settleWeekPair(start, 0, drag, -delta * width, drag ? weekSettleDuration(start, width, velocity) : MOTION.week);
 }
 if (changed) motion.animateLessons(height);
}

function navigateMonth(delta) {
 if (!expanded) return;
 const target = monthShift(viewMonth, delta);
 if (detailed()) {
  viewMonth = target;
  setSelectedDate(monthPreferredDate(target), false);
  render();
  detailedScroller.scrollToMonth(target);
  return;
 }
 if (!compactScroller.find(target)) compactScroller.extend(delta < 0);
 viewMonth = target;
 compactScroller.scrollToMonth(target, true);
 updateCalendarControls();
}

function setMonthExpanded(value) {
 if (expanded === value) return;
 const height = motion.prepareCalendarAnimation();
 const fold = detailed() ? null : value ? motion.captureWeekOpen() : motion.captureMonthFold(selected);
 expanded = value;
 viewMonth = monthStart(selected);
 renderCalendar();
 if (!fold) motion.animateCalendar(height);
 else if (value) motion.playMonthOpen(fold, height);
 else motion.playMonthFold(fold, height);
 if (detailed() && !value && $('monthToggle').getBoundingClientRect().top < 0) {
  $('monthToggle').scrollIntoView({ block: 'start', behavior: 'instant' });
 }
}

function changeCalendarMode(mode) {
 setViewMenu(false, true);
 if (mode === monthMode) return;
 motion.cancelCalendarAnimations();
 monthMode = mode;
 try { localStorage.setItem(modeStorageKey, mode); } catch {}
 if (detailed() && expanded && monthStart(selected) !== viewMonth) {
  setSelectedDate(monthPreferredDate(viewMonth), false);
 }
 render();
}

$('prev').onclick = () => navigateWeek(-1);
$('next').onclick = () => navigateWeek(1);
$('today').onclick = returnToday;
$('monthPrev').onclick = () => navigateMonth(-1);
$('monthNext').onclick = () => navigateMonth(1);
$('viewToggle').onclick = () => setViewMenu($('monthModes').hidden);
$('monthModes').addEventListener('click', event => {
 const button = event.target.closest('button[data-mode]');
 if (button) changeCalendarMode(button.dataset.mode);
});

bindCalendarGestures({
 $, getState, activeCalendar, setMonthExpanded, navigateMonth, navigateWeek,
 findMonthPanel: compactScroller.find,
 ...motion
});

function updateCalendarToday() {
 const current = todayMoscow();
 if (current === lastCalendarToday) return;
 const wasToday = selected === lastCalendarToday && !expanded;
 lastCalendarToday = current;
 if (wasToday) {
  setSelectedDate(current);
  render();
 } else {
  renderCalendar();
 }
}

const loader = createScheduleLoader({
 onChange(background) {
  const hadContent = $('lessons').childElementCount > 0;
  const height = motion.measureLessonHeight();
  const changed = render();
  if (!background && hadContent && changed) motion.animateLessons(height);
 },
 onStatus(status) {
  const button = $('refresh');
  const loading = status === 'loading';
  button.disabled = loading;
  $('refreshLabel').textContent = loading ? 'Обновляем…' : 'Обновить';
  if (loading) button.setAttribute('aria-busy', 'true');
  else button.removeAttribute('aria-busy');
  $('refreshStatus').textContent = {
   loading: 'Обновление расписания',
   updated: 'Расписание обновлено',
   cached: 'Не удалось обновить. Показано сохранённое расписание',
   unavailable: 'Не удалось загрузить расписание'
  }[status];
 }
});

const initialBuild = document.querySelector('meta[name="app-build"]')?.content;
const refresh = createRefresh({ $, load: loader.load, saveSelectedDate, initialBuild });
$('refresh').onclick = () => refresh.startRefresh(window.scrollY <= 1, true);
if (loader.hasSnapshot) render();
loader.load();

function backgroundCheck(minAge = 120000) {
 if (document.hidden || navigator.onLine === false || refresh.isBusy() || loader.busy ||
     compactScroller.isTouching()) return;
 if (Date.now() - loader.lastAttempt >= minAge) loader.load({ background: true });
}

function onReturn() {
 if (document.hidden) return;
 updateCalendarToday();
 backgroundCheck(60000);
}

document.addEventListener('visibilitychange', onReturn);
window.addEventListener('pageshow', onReturn);
window.addEventListener('online', () => backgroundCheck(0));
setInterval(() => {
 if (!document.hidden) {
  updateCalendarToday();
  backgroundCheck();
 }
}, 30000);

if (initialBuild && initialBuild !== 'dev' && 'serviceWorker' in navigator && window.isSecureContext) {
 navigator.serviceWorker.register('./sw.js', { updateViaCache: 'none' })
  .catch(error => console.warn('Offline shell unavailable', error.name));
}

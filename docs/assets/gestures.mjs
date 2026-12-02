import { daysFrom } from './domain.mjs';
import { reducedMotion, weekSettleDuration } from './motion.mjs';

const offsets = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };

export function bindCalendarGestures({
 $, getState, activeCalendar, setMonthExpanded, navigateMonth, findMonthPanel, navigateWeek,
 clearWeekMotion, clearSelectionMotion, trackWeekDrag, settleWeekPair, getWeekPreview
}) {
 const monthButton = $('monthToggle');
 let foldGesture = null;
 let foldSuppressUntil = 0;
 let swipe = null;
 let suppressTapUntil = 0;
 let weekDragFrame = 0;

 monthButton.onclick = event => {
  if (event.detail !== 0 && Date.now() < foldSuppressUntil) {
   event.preventDefault();
   return;
  }
  setMonthExpanded(!getState().expanded);
 };
 monthButton.addEventListener('pointerdown', event => {
  if (!event.isPrimary || event.button !== 0) return;
  foldSuppressUntil = 0;
  foldGesture = { id: event.pointerId, x: event.clientX, y: event.clientY };
  monthButton.setPointerCapture?.(event.pointerId);
 });
 monthButton.addEventListener('pointerup', event => {
  const gesture = foldGesture;
  foldGesture = null;
  if (!gesture || gesture.id !== event.pointerId) return;
  const dx = event.clientX - gesture.x;
  const dy = event.clientY - gesture.y;
  if (Math.abs(dy) >= 24 && Math.abs(dy) > Math.abs(dx) * 1.25) {
   foldSuppressUntil = Date.now() + 400;
   setMonthExpanded(dy > 0);
  } else if (Math.hypot(dx, dy) > 12) {
   foldSuppressUntil = Date.now() + 400;
  }
 });
 for (const event of ['pointercancel', 'lostpointercapture']) {
  monthButton.addEventListener(event, () => { foldGesture = null; });
 }

 document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && getState().expanded && !document.querySelector('dialog[open]')) {
   setMonthExpanded(false);
   monthButton.focus();
  }
 });

 function calendarKeydown(event) {
  if (getState().expanded && (event.key === 'PageUp' || event.key === 'PageDown')) {
   event.preventDefault();
   navigateMonth(event.key === 'PageUp' ? -1 : 1);
   const state = getState();
   const region = state.detailed ? activeCalendar() : findMonthPanel(state.viewMonth);
   region?.querySelector('.day.active,.day:not(.outside)')?.focus({ preventScroll: true });
   return;
  }

  const current = event.target.closest('[data-date]');
  if (!current || !Object.hasOwn(offsets, event.key)) return;
  const target = daysFrom(current.dataset.date, offsets[event.key]);
  const matches = [...activeCalendar().querySelectorAll(`[data-date="${target}"]`)];
  const next = matches.find(day => !day.classList.contains('outside')) || matches[0];
  if (next) {
   event.preventDefault();
   next.focus({ preventScroll: !getState().expanded });
  }
 }

 function endWeekDrag(commit = false, dx = 0) {
  const current = swipe;
  swipe = null;
  cancelAnimationFrame(weekDragFrame);
  weekDragFrame = 0;
  if (current?.axis !== 'horizontal') return;
  if (getState().expanded || current.root !== activeCalendar()) {
   clearWeekMotion();
   return;
  }

  const { offset, velocity, root } = current;
  suppressTapUntil = Date.now() + 350;
  const preview = getWeekPreview();
  if (commit) {
   navigateWeek(dx < 0 ? 1 : -1, offset, velocity);
  } else if (offset && preview) {
   const width = root.clientWidth;
   const shift = Number(preview.dataset.direction) * width;
   settleWeekPair(offset, 0, offset + shift, shift, Math.min(200, weekSettleDuration(offset, width, velocity)));
  } else {
   clearWeekMotion();
  }
 }

 for (const root of [$('days'), $('monthOverview')]) {
  root.addEventListener('touchstart', event => {
   if (getState().expanded) return;
   if (swipe) endWeekDrag();
   suppressTapUntil = 0;
   if (event.touches.length !== 1) return;
   const { clientX, clientY } = event.touches[0];
   swipe = { root, x: clientX, y: clientY, axis: null, offset: 0, lastX: clientX, lastTime: performance.now(), velocity: 0 };
  }, { passive: true });

  root.addEventListener('touchmove', event => {
   if (swipe?.root !== root) return;
   if (event.touches.length !== 1 || getState().expanded || root !== activeCalendar()) {
    endWeekDrag();
    return;
   }
   const { clientX, clientY } = event.touches[0];
   const dx = clientX - swipe.x;
   const dy = clientY - swipe.y;
   const now = performance.now();
   const elapsed = now - swipe.lastTime;
   if (elapsed > 0) {
    swipe.velocity = .55 * swipe.velocity + .45 * (clientX - swipe.lastX) / elapsed;
    swipe.lastX = clientX;
    swipe.lastTime = now;
   }
   if (!swipe.axis) {
    if (Math.abs(dy) > 12 && Math.abs(dy) >= Math.abs(dx)) swipe.axis = 'vertical';
    else if (Math.abs(dx) > 12 && Math.abs(dx) > Math.abs(dy) * 1.5) {
     swipe.axis = 'horizontal';
     clearWeekMotion();
     clearSelectionMotion();
    }
   }
   if (swipe.axis !== 'horizontal') return;
   // Vertical scrolling stays native, including in the detailed week.
   if (!event.cancelable) {
    endWeekDrag();
    return;
   }
   event.preventDefault();
   if (!reducedMotion()) {
    swipe.offset = Math.sign(dx) * Math.min(Math.abs(dx), root.clientWidth);
    if (!weekDragFrame) weekDragFrame = requestAnimationFrame(() => {
     weekDragFrame = 0;
     if (swipe?.axis === 'horizontal' && !getState().expanded && root === activeCalendar()) {
      trackWeekDrag(swipe.offset);
     }
    });
   }
  }, { passive: false });

  root.addEventListener('touchend', event => {
   if (swipe?.root !== root) return;
   if (event.changedTouches.length !== 1) {
    endWeekDrag();
    return;
   }
   const { clientX, clientY } = event.changedTouches[0];
   const dx = clientX - swipe.x;
   const dy = clientY - swipe.y;
   if (performance.now() - swipe.lastTime > 100) swipe.velocity = 0;
   const commit = swipe.axis === 'horizontal' && Math.abs(dx) > Math.abs(dy) * 1.5
    && (Math.abs(dx) > 45 || (Math.abs(dx) > 25 && Math.sign(dx) * swipe.velocity > .45));
   endWeekDrag(commit, dx);
  }, { passive: true });
  root.addEventListener('touchcancel', () => { if (swipe?.root === root) endWeekDrag(); }, { passive: true });
  root.addEventListener('click', event => {
   if (event.detail !== 0 && Date.now() < suppressTapUntil) {
    event.preventDefault();
    event.stopPropagation();
   }
  }, true);
 }

 for (const root of [$('days'), $('monthScroll'), $('monthOverview')]) {
  root.addEventListener('keydown', calendarKeydown);
 }
}

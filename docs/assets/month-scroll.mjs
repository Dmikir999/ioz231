import { monthShift } from './domain.mjs';
import { MOTION, reducedMotion } from './motion.mjs';

export function createMonthScroller(root, { compact, isActive, getViewMonth, onMonthChange, renderPanel }) {
 const extensionSize = compact ? 4 : 3;
 let animation = 0;
 let frame = 0;
 let settleTimer = 0;
 let touching = false;

 function inset() {
  return parseFloat(getComputedStyle(root).scrollPaddingTop) || 0;
 }

 function find(month) {
  return root.querySelector(`[data-month="${month}"]`);
 }

 function retainPosition(anchor, update) {
  const top = root.scrollTop;
  const offset = anchor.offsetTop;
  update();
  root.scrollTop = top + anchor.offsetTop - offset;
 }

 function createPanels(month, first, count) {
  return Array.from({ length: count }, (_, index) => renderPanel(monthShift(month, first + index)));
 }

 function extend(before) {
  const edge = before ? root.firstElementChild : root.lastElementChild;
  if (!edge) return;
  const panels = createPanels(edge.dataset.month, before ? -extensionSize : 1, extensionSize);
  if (!before) {
   root.append(...panels);
  } else if (compact) {
   const top = root.scrollTop;
   const height = root.scrollHeight;
   root.prepend(...panels);
   root.scrollTop = top + root.scrollHeight - height;
  } else {
   retainPosition(edge, () => root.prepend(...panels));
  }
 }

 function sync() {
  if (!isActive() || animation || !root.firstElementChild) return;
  if (root.scrollTop < 140) extend(true);
  if (root.scrollHeight - root.scrollTop - root.clientHeight < 180) extend(false);
  const top = root.scrollTop + inset() + 3;
  let visible = root.firstElementChild;
  for (const panel of root.children) {
   if (panel.offsetTop > top) break;
   visible = panel;
  }
  onMonthChange(visible.dataset.month);
 }

 function prune() {
  if (!isActive() || touching || animation || root.childElementCount <= 11) return;
  const panels = [...root.children];
  const index = panels.findIndex(panel => panel.dataset.month === getViewMonth());
  if (index < 0) return;
  const first = Math.max(0, Math.min(index - 5, panels.length - 11));
  const discarded = panels.filter((_, i) => i < first || i >= first + 11);
  if (discarded.some(panel => panel.contains(document.activeElement))) return;
  retainPosition(panels[index], () => discarded.forEach(panel => panel.remove()));
 }

 function queuePrune() {
  if (!compact) return;
  clearTimeout(settleTimer);
  if (isActive() && !touching && !animation) settleTimer = setTimeout(prune, 200);
 }

 function cancelAnimation() {
  cancelAnimationFrame(animation);
  animation = 0;
  clearTimeout(settleTimer);
 }

 function suspend() {
  cancelAnimation();
  cancelAnimationFrame(frame);
  frame = 0;
  touching = false;
 }

 function scrollToOffset(offset, animated = false) {
  if (!compact) {
   root.scrollTop = offset;
   return;
  }
  cancelAnimation();
  const from = root.scrollTop;
  const to = Math.max(0, Math.min(offset, root.scrollHeight - root.clientHeight));
  if (!animated || reducedMotion() || Math.abs(to - from) < 2) {
   root.scrollTop = to;
   return;
  }
  const start = performance.now();
  function step(now) {
   const progress = Math.min(1, (now - start) / MOTION.month);
   root.scrollTop = from + (to - from) * (1 - (1 - progress) ** 3);
   if (progress < 1 && isActive()) {
    animation = requestAnimationFrame(step);
   } else {
    animation = 0;
    sync();
    queuePrune();
   }
  }
  animation = requestAnimationFrame(step);
 }

 function scrollToMonth(month, animated = false) {
  const panel = find(month);
  if (panel) scrollToOffset(panel.offsetTop - inset(), animated);
 }

 function render(month, updatePanel, reuse = true) {
  const anchor = reuse && find(month);
  if (!anchor) {
   if (compact) cancelAnimation();
   root.replaceChildren(...createPanels(month, -2, 5));
   scrollToMonth(month);
  } else if (compact) {
   for (const panel of root.children) updatePanel(panel);
  } else {
   retainPosition(anchor, () => {
    for (const panel of root.children) updatePanel(panel);
   });
  }
 }

 root.addEventListener('scroll', () => {
  if (!isActive() || animation) return;
  queuePrune();
  if (frame) return;
  frame = requestAnimationFrame(() => { frame = 0; sync(); });
 }, { passive: true });

 if (compact) {
  root.addEventListener('touchstart', () => {
   touching = true;
   cancelAnimation();
  }, { passive: true });
  for (const event of ['touchend', 'touchcancel']) root.addEventListener(event, e => {
   if (e.touches.length) return;
   touching = false;
   queuePrune();
  }, { passive: true });
  for (const event of ['wheel', 'pointerdown']) root.addEventListener(event, cancelAnimation, { passive: true });
  window.addEventListener('resize', sync, { passive: true });
 }

 return { find, inset, render, extend, suspend, cancelAnimation, scrollToMonth, scrollToOffset, isTouching: () => touching };
}

import { buildCalendarCounts, subjectKey } from './domain.mjs';

// The loader replaces the whole snapshot on refresh. Its indexes share that lifetime.
export function indexSchedule(schedule) {
 const entries = schedule?.entries || [];
 const byDay = new Map(), subjects = new Map(), finalBySubject = new Map();
 for (const entry of entries) {
  if (!byDay.has(entry.date)) byDay.set(entry.date, []);
  byDay.get(entry.date).push(entry);
  const key = subjectKey(entry.subject);
  if (key && !subjects.has(key)) subjects.set(key, entry.subject.trim());
  if (entry.cancelled || !entry.subject || !entry.date) continue;
  if (schedule.semester_start && entry.date < schedule.semester_start ||
      schedule.semester_end && entry.date > schedule.semester_end) continue;
  const previous = finalBySubject.get(key);
  if (!previous || entry.date > previous.date ||
      entry.date === previous.date && (entry.time || '') > (previous.time || '')) {
   finalBySubject.set(key, entry);
  }
 }
 for (const rows of byDay.values()) rows.sort((a,b) => a.time.localeCompare(b.time));
 const latestChanges = new Map();
 if (Array.isArray(schedule?.change_history)) {
  for (const event of schedule.change_history) {
   if (event?.lesson_id) latestChanges.set(event.lesson_id, event);
  }
 }
 const labels = [['', 'Все предметы'], ...[...subjects].sort((a,b) => a[1].localeCompare(b[1], 'ru'))];
 const counts = new Map(), selections = new WeakMap();
 function calendarCounts(subject = '') {
  const cache = subject instanceof Set ? selections : counts;
  if (!cache.has(subject)) cache.set(subject, buildCalendarCounts(entries, subject));
  return cache.get(subject);
 }
 return { byDay, subjects, labels, labelsKey: JSON.stringify(labels), finalBySubject, latestChanges, calendarCounts };
}

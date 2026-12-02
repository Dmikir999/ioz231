import { fetchSchedule, isOlderSchedule, readScheduleCache, sameSchedule, usableSchedule, writeScheduleCache } from './data.mjs';

const unavailableSchedule = { group: 'ИОЗ-231', status: 'unavailable', entries: [], notices: [] };

export function createScheduleLoader({ onChange, onStatus }) {
 let snapshot = readScheduleCache();
 let refreshError = false;
 let flight = null;
 let lastAttempt = 0;

 function load({ background = false } = {}) {
  if (flight) return flight;
  lastAttempt = Date.now();
  onStatus('loading');
  flight = update(background).finally(() => { flight = null; });
  return flight;
 }

 async function update(background) {
  let status = 'updated';
  try {
   const next = await fetchSchedule();
   if (!usableSchedule(next)) throw new Error('Расписание недоступно или некорректно');
   if (isOlderSchedule(next, snapshot)) throw new Error('Получена устаревшая версия расписания');
   if (!sameSchedule(next, snapshot) || refreshError) {
    snapshot = next;
    refreshError = false;
    onChange(background);
    writeScheduleCache(next);
   }
   return true;
  } catch (error) {
   console.error(error);
   refreshError = true;
   if (!snapshot) snapshot = readScheduleCache();
   status = snapshot ? 'cached' : 'unavailable';
   onChange(background);
   return false;
  } finally {
   onStatus(status);
  }
 }

 return {
  load,
  get snapshot() { return snapshot || unavailableSchedule; },
  get hasSnapshot() { return Boolean(snapshot); },
  get refreshError() { return refreshError; },
  get busy() { return Boolean(flight); },
  get lastAttempt() { return lastAttempt; }
 };
}

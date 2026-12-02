import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { monday, daysFrom, monthShift, weekNavigationTarget, calendarLabel, buildCalendarCounts } from '../docs/assets/domain.mjs';
import { usableSchedule } from '../docs/assets/data.mjs';
import { createScheduleLoader } from '../docs/assets/schedule-loader.mjs';
const data=JSON.parse(fs.readFileSync(new URL('../docs/schedule.json',import.meta.url),'utf8'));
test('calendar week and month boundaries',()=>{
 assert.equal(monday('2027-01-01'),'2026-12-28');
 assert.equal(daysFrom('2028-02-28',1),'2028-02-29');
 assert.equal(monthShift('2026-12-01',1),'2027-01-01');
 assert.equal(weekNavigationTarget('2026-12-07',-1,'2026-12-02'),'2026-12-02');
 assert.equal(weekNavigationTarget('2026-12-02',1,'2026-12-02'),'2026-12-07');
 assert.deepEqual(calendarLabel('2027-01-01',false,'2027-01-01'),{text:'Январь 2027',range:false});
 assert.deepEqual(calendarLabel('2026-12-31',false,'2026-12-01'),{text:'Декабрь 2026',range:false});
 assert.deepEqual(calendarLabel('2026-12-31',true,'2027-01-01'),{text:'Январь 2027',range:false});
});
test('parallel, cancelled and filtered slots',()=>{
 const a={date:'2026-11-28',time:'15:40',end:'17:00',parallel_id:'p',kind:'Лекция',subject:'A'};
 const b={...a,subject:'B'};
 assert.deepEqual(buildCalendarCounts([a,b,{...a,parallel_id:null,cancelled:true}]).get(a.date),[1,0,0]);
 assert.deepEqual(buildCalendarCounts([a,b],'b').get(a.date),[1,0,0]);
});
test('published schedule validates and malformed payload is refused',()=>{
 assert.ok(usableSchedule(data));
 const row=data.entries[0];
 for(const change of [{date:'2026-11-31'},{time:'25:00'},{end:'00:00'},{subject:''},{group:'ИОЗ-232'}]){
  assert.equal(usableSchedule({...data,entries:[{...row,...change}]}),false);
 }
 assert.equal(usableSchedule({...data,entries:[row,row]}),false);
 assert.ok(usableSchedule({...data,entries:[{...row,end:''}]}));
});

test('one refresh keeps the last valid snapshot through stale or malformed responses', async t => {
 const initial = { ...data, checked_at: '2026-09-01T10:00:00+03:00' };
 const snapshot = { ...data, checked_at: '2026-09-01T11:00:00+03:00' };
 const saved = new Map([['ioz231:lastValidSchedule:v1', JSON.stringify(initial)]]);
 const globals = {
  document: { getElementById: () => null },
  location: { protocol: 'https:' },
  localStorage: { getItem: key => saved.get(key), setItem: (key, value) => saved.set(key, value) }
 };
 for (const [name, value] of Object.entries(globals)) {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, name);
  Object.defineProperty(globalThis, name, { value, configurable: true });
  t.after(() => {
   if (descriptor) Object.defineProperty(globalThis, name, descriptor);
   else delete globalThis[name];
  });
 }
 let reply;
 const fetch = t.mock.method(globalThis, 'fetch', () => new Promise(resolve => { reply = resolve; }));
 t.mock.method(console, 'error', () => {});
 const states = [];
 const statuses = [];
 const loader = createScheduleLoader({
  onChange: () => states.push({ checkedAt: loader.snapshot.checked_at, error: loader.refreshError }),
  onStatus: status => statuses.push(status)
 });
 assert.equal(loader.snapshot.checked_at, initial.checked_at);

 async function respond(payload) {
  const flight = loader.load();
  assert.equal(loader.load({ background: true }), flight);
  assert.equal(loader.busy, true);
  reply(Response.json(payload));
  const ok = await flight;
  assert.equal(loader.busy, false);
  return ok;
 }
 assert.equal(await respond(snapshot), true);
 assert.equal(await respond(initial), false);
 assert.equal(await respond({ ...snapshot, entries: [] }), false);
 assert.equal(await respond(snapshot), true);
 assert.equal(await respond(snapshot), true);
 assert.equal(fetch.mock.callCount(), 5);
 assert.deepEqual(states, [false, true, true, false].map(error => ({ checkedAt: snapshot.checked_at, error })));
 assert.deepEqual(statuses, [
  'loading', 'updated', 'loading', 'cached', 'loading', 'cached', 'loading', 'updated', 'loading', 'updated'
 ]);
 assert.equal(JSON.parse(saved.get('ioz231:lastValidSchedule:v1')).checked_at, snapshot.checked_at);
});

import './snapshot-order.test.mjs';

import test from 'node:test';import assert from 'node:assert/strict';import {monthOverviewModel,overviewSubjectLabel} from '../docs/assets/month-overview.mjs';
test('seven columns, shared slots, cancellation and filtering',()=>{const entries=[{date:'2026-12-01',time:'17:10',subject:'Логика'},{date:'2026-12-08',time:'15:40',subject:'Этика'},{date:'2026-12-08',time:'17:10',subject:'Логика'},{date:'2026-12-09',time:'09:00',cancelled:true}];const m=monthOverviewModel(entries,'2026-12-01','логика');assert.equal(m.weeks.length,5);assert.ok(m.weeks.every(w=>w.length===7));assert.equal(m.weeks[0][0],'2026-11-30');assert.deepEqual(m.slots,['15:40','17:10']);assert.equal(m.byDay.size,2)});
test('no matching subject preserves time slots',()=>{const m=monthOverviewModel([{date:'2026-12-01',time:'09:00',subject:'Логика'}],'2026-12-01','этика');assert.deepEqual(m.slots,['09:00']);assert.equal(m.layoutByDay.size,1);assert.equal(m.byDay.size,0)});
test('month boundaries include four and six weeks',()=>{assert.equal(monthOverviewModel([],'2027-02-01').weeks.length,4);assert.equal(monthOverviewModel([],'2026-08-01').weeks.length,6)});

test('detailed week includes dates across months and years',()=>{const m=monthOverviewModel([{date:'2026-12-31',time:'09:00',subject:'A'},{date:'2027-01-01',time:'10:00',subject:'B'},{date:'2027-01-04',time:'11:00',subject:'C'}],'2026-12-01','','2026-12-28');assert.equal(m.weeks.length,1);assert.equal(m.weeks[0][6],'2027-01-03');assert.equal(m.byDay.size,2);assert.deepEqual(m.slots,['09:00','10:00'])});

test('detailed labels distinguish similar subjects and fit a split slot',()=>{
 assert.equal(overviewSubjectLabel('  Политология '),'Полит.');
 assert.equal(overviewSubjectLabel('История отечественной культуры'),'Ист. культ.');
 assert.equal(overviewSubjectLabel('Методика обучения истории'),'Метод. ист.');
 assert.equal(overviewSubjectLabel('Методика обучения обществознанию'),'Метод. общ.');
 const split=['КВ Образовательное пространство столичного мегаполиса','КВ Организация проектной деятельности обучающихся при изучении обществознания'].map(subject=>overviewSubjectLabel(subject,undefined,true));
 assert.deepEqual(split,['Город','Проект']);
 assert.equal(overviewSubjectLabel('КВ Новый предмет'),'Новый предмет');
});

test('detailed week keeps the grid and filters split tiles until the filter is cleared',()=>{
 const logic={date:'2026-12-15',time:'20:10',subject:'Логика'};
 const entries=[{...logic,time:'15:40',subject:'Этика'},logic,{...logic,subject:'История'}];
 const week=subject=>monthOverviewModel(entries,'2026-12-01',subject,'2026-12-14');
 const filtered=week('логика');
 assert.deepEqual(filtered.slots,['15:40','20:10']);
 assert.deepEqual([...filtered.byDay],[['2026-12-15|20:10',[logic]]]);
 const all=week('');
 assert.deepEqual(filtered.layoutByDay,all.byDay);
 assert.deepEqual(all.slots,['15:40','20:10']);
 assert.equal(all.byDay.get('2026-12-15|20:10').length,2);
});

import {calendarEntries,buildCalendarCounts} from '../docs/assets/domain.mjs';
test('multiple subjects filter daily cards, counts and detailed grid consistently',()=>{
 const day='2026-12-15';
 const a={date:day,time:'18:40',end:'20:00',subject:'Логика',kind:'Лекция',parallel_id:'p'};
 const b={...a,subject:'Этика'};
 const c={...a,subject:'История',time:'20:10',end:'21:30',parallel_id:null};
 const rows=[a,b,c];
 const filter=new Set(['логика','история']);
 assert.deepEqual(calendarEntries(rows,filter),[a,c]);
 assert.deepEqual(buildCalendarCounts(rows,filter).get(day),[2,0,0]);
 const both=new Set(['логика','этика']);
 assert.deepEqual(buildCalendarCounts(rows,both).get(day),[1,0,0]);
 for(const week of [null,'2026-12-14']){
  const model=monthOverviewModel(rows,'2026-12-01',both,week);
  assert.deepEqual(model.slots,['18:40','20:10']);
  assert.deepEqual([...model.byDay.values()],[[a,b]]);
 }
});

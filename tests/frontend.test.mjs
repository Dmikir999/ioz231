import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { monday, daysFrom, monthShift, shiftCalendarDate, weekNavigationTarget, calendarLabel, buildCalendarCounts, emptyScheduleCopy } from '../docs/assets/domain.mjs';
import { usableSchedule } from '../docs/assets/data.mjs';
const data=JSON.parse(fs.readFileSync(new URL('../docs/schedule.json',import.meta.url),'utf8'));
test('calendar week and month boundaries',()=>{
 assert.equal(monday('2027-01-01'),'2026-12-28');
 assert.equal(daysFrom('2028-02-28',1),'2028-02-29');
 assert.equal(monthShift('2026-12-01',1),'2027-01-01');
 assert.equal(shiftCalendarDate('2026-12-31',1),'2027-01-31');
 assert.equal(shiftCalendarDate('2028-03-31',-1),'2028-02-29');
 assert.equal(weekNavigationTarget('2026-12-07',-1,'2026-12-02'),'2026-12-02');
 assert.equal(weekNavigationTarget('2026-12-02',1,'2026-12-02'),'2026-12-07');
 assert.equal(calendarLabel('2027-01-01',false,'2027-01-01').range,true);
});
test('empty schedule distinguishes filter results, free days and unavailable data',()=>{
 const schedule={entries:[],periods:[['2026-12-07','2026-12-20']]};
 const copy=(data,day,noSubjectMatch)=>emptyScheduleCopy(data,day,'2026-12-01','2026-12-31',noSubjectMatch);
 assert.equal(copy(schedule,'2026-12-15',false).title,'Нет занятий');
 assert.equal(copy(schedule,'2026-12-15',true).showReset,true);
 assert.equal(copy(schedule,'2026-12-05',true).title,'Перерыв в занятиях');
 assert.equal(copy(schedule,'2027-01-01',true).title,'Расписание не загружено на эту дату');
 assert.equal(copy(null,'2026-12-15',true).title,'Расписание недоступно');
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

import './snapshot-order.test.mjs';

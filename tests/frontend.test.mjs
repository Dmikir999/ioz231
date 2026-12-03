import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { monday, daysFrom, monthShift, weekNavigationTarget, calendarLabel, buildCalendarCounts, agendaTiming, breakDuration } from '../docs/assets/domain.mjs';
import { usableSchedule } from '../docs/assets/data.mjs';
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

import './snapshot-order.test.mjs';

test('agenda range and long breaks use actual active time slots',()=>{
 const a={time:'09:00',end:'10:30'},b={time:'10:40',end:'12:10'},c={time:'13:10',end:'14:40'};
 const result=agendaTiming([a,b,c,{...a,end:'10:35'},{time:'12:20',end:'13:00',cancelled:true}]);
 assert.equal(result.range,'09:00–14:40');
 assert.deepEqual([...result.breaks],[['13:10',60]]);
 assert.equal(breakDuration(95),'1 ч 35 мин');
 assert.equal(agendaTiming([{...a,end:''},c]).range,'');
 assert.equal(agendaTiming([{...a,end:''},c]).breaks.size,0);
 assert.equal(agendaTiming([{...a,cancelled:true}]).range,'');
 assert.equal(agendaTiming([a,{time:'10:00',end:'12:55'},c]).breaks.size,0);
});

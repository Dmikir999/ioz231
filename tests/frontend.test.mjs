import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { monday, daysFrom, monthShift, weekNavigationTarget, calendarLabel, buildCalendarCounts } from '../docs/assets/domain.mjs';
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
test('detailed labels distinguish calendar week from full month',()=>{
 const heading=(selected,expanded=false,month=selected.slice(0,7)+'-01')=>calendarLabel(selected,expanded,month,true);
 assert.match(heading('2026-12-04').text,/^30.*нояб.*[–—-].*6.*дек/u);
 assert.match(heading('2026-12-08').text,/^7.*[–—-].*13.*дек/u);
 assert.match(heading('2027-01-01').text,/^28.*дек.*[–—-].*3.*янв/u);
 assert.equal(heading('2026-12-04').range,true);
 assert.deepEqual(heading('2026-12-04',true,'2027-01-01'),{text:'Январь 2027',range:false});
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

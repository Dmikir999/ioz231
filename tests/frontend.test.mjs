import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { todayMoscow, monday, daysFrom, monthShift, weekNavigationTarget, calendarLabel, buildCalendarCounts } from '../docs/assets/domain.mjs';
import { indexSchedule } from '../docs/assets/schedule-index.mjs';
import { usableSchedule } from '../docs/assets/data.mjs';
const data=JSON.parse(fs.readFileSync(new URL('../docs/schedule.json',import.meta.url),'utf8'));
test('calendar week and month boundaries',()=>{
 assert.equal(monday('2027-01-01'),'2026-12-28');
 assert.equal(daysFrom('2028-02-28',1),'2028-02-29');
 assert.equal(monthShift('2026-12-01',1),'2027-01-01');
 assert.equal(weekNavigationTarget('2026-12-07',-1,'2026-12-02'),'2026-12-02');
 assert.equal(weekNavigationTarget('2026-12-02',1,'2026-12-02'),'2026-12-07');
 assert.deepEqual(calendarLabel('2026-12-31',true,'2027-01-01'),{text:'Январь 2027',range:false});
});
test('labels distinguish calendar week from full month',()=>{
 const heading=(selected,expanded=false,month=selected.slice(0,7)+'-01')=>calendarLabel(selected,expanded,month);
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

test('day indexes and subject totals follow the current snapshot', () => {
 const first = {date:'2026-12-01',time:'09:00',end:'10:00',subject:' Логика ',parallel_id:'p'};
 const alternate = {...first,subject:'Этика'};
 const last = {...first,date:'2026-12-07',subject:'ЛОГИКА'};
 const cancelled = {...last,date:'2026-12-08',cancelled:true};
 const entries = [last,first,alternate,cancelled];
 const events = [{lesson_id:'a',url:'old'},{lesson_id:'a',url:'new'}];
 const index = indexSchedule({entries,change_history:events});
 assert.deepEqual(index.byDay.get(first.date),[first,alternate]);
 assert.equal(index.calendarCounts().get(first.date)[2],1);
 assert.equal(index.calendarCounts('этика').get(first.date)[2],1);
 assert.equal(index.calendarCounts().has(cancelled.date),false);
 assert.equal(index.finalBySubject.get('логика'),last);
 assert.equal(index.latestChanges.get('a'),events[1]);
 assert.equal(index.subjects.get('логика'),'ЛОГИКА');
 const updated = indexSchedule({entries:[first]});
 assert.equal(updated.finalBySubject.get('логика'),first);
 assert.equal(updated.calendarCounts('этика').size,0);
 assert.equal(updated.latestChanges.size,0);
});

test('browser side of the shared lesson contract', () => {
 const cases=JSON.parse(fs.readFileSync(new URL('./entry_contract.json',import.meta.url)));
 for(const sample of cases){
  const first={id:'a',group:'ИОЗ-231',subject:'История',date:'2026-11-28',time:'15:40',end:'17:00',...sample.changes};
  const entries=sample.second?[first,{...first,...sample.second}]:[first];
  const snapshot={status:'ok',group:first.group,semester_start:first.date,semester_end:first.date,periods:[[first.date,first.date]],entries};
  assert.equal(usableSchedule(snapshot),sample.browser,sample.case);
 }
});

test('calendar transitions keep the viewed month independent of the selected day',async()=>{
 const {selectDay,browseWeek,browseMonth,showSelectedMonth,followToday}=await import('../docs/assets/calendar-state.mjs');
 assert.equal(todayMoscow(new Date('2026-12-31T20:59:59Z')), '2026-12-31');
 assert.equal(todayMoscow(new Date('2026-12-31T21:00:00Z')), '2027-01-01');
 const start={selected:'2026-12-31',viewMonth:'2026-12-01',expanded:true,detailed:true};
 assert.deepEqual(browseMonth(start,1,'2027-01-03'),{...start,viewMonth:'2027-01-01'});
 const compact=browseMonth({...start,detailed:false},1,'2027-01-03');
 assert.equal(compact.selected,'2027-01-03');
 const week=showSelectedMonth(start,false);
 assert.equal(browseWeek(week,1,'2027-01-08').selected,'2027-01-08');
 assert.equal(selectDay(week,'2027-01-02').viewMonth,'2027-01-01');
 assert.equal(followToday(week,'2026-12-31','2027-01-01').selected,'2027-01-01');
 assert.equal(followToday(start,'2026-12-31','2027-01-01'),start);
 assert.equal(followToday(week,'2026-12-30','2026-12-31'),week);
});

test('overlapping refreshes share the request and a retry clears the previous error',async t=>{
 const {createScheduleLoader}=await import('../docs/assets/schedule-loader.mjs');
 let schedule=null, failed=false, deliver;
 const calls=[];
 const view={
  start:()=>calls.push('start'),
  updated:background=>{calls.push(['render',background]);return ()=>calls.push('finish-render')},
  failed:()=>calls.push('error'),
  finish:(ok,hasSchedule)=>calls.push(['finish',ok,hasSchedule])
 };
 const loader=createScheduleLoader({
  view,getSchedule:()=>schedule,setSchedule:value=>{schedule=value},
  getRefreshError:()=>failed,setRefreshError:value=>{failed=value},
  request:()=>new Promise(resolve=>{deliver=resolve})
 });
 const first=loader.load({background:true});
 assert.equal(loader.load(),first);
 deliver(data);
 assert.equal(await first,true);
 assert.deepEqual(calls,['start',['render',true],'finish-render',['finish',true,false]]);
 calls.length=0;
 t.mock.method(console,'error',()=>{});
 const invalid=loader.load();
 deliver({});
 assert.equal(await invalid,false);
 assert.equal(schedule,data);
 assert.equal(failed,true);
 assert.deepEqual(calls,['start','error',['finish',false,true]]);
 calls.length=0;
 const retry=loader.load();
 deliver(data);
 assert.equal(await retry,true);
 assert.equal(failed,false);
 assert.deepEqual(calls,['start',['render',false],'finish-render',['finish',true,false]]);
});

test('freshness crosses both warning thresholds with an unchanged snapshot',async()=>{
 const {freshnessLevel}=await import('../docs/assets/data.mjs');
 const value={sources_checked_at:'2025-01-01T00:00:00Z'};
 const at=hours=>Date.parse(value.sources_checked_at)+hours*3600000;
 assert.equal(freshnessLevel(value,at(24)-1),'fresh');
 assert.equal(freshnessLevel(value,at(24)),'stale');
 assert.equal(freshnessLevel(value,at(48)-1),'stale');
 assert.equal(freshnessLevel(value,at(48)),'expired');
 assert.equal(freshnessLevel({}),'unknown');
});

test('quiet background checks announce failures and recovery without measuring hidden transitions',async()=>{
 const {createLoadView}=await import('../docs/assets/load-view.mjs');
 const elements={refresh:{setAttribute(){},removeAttribute(){}},refreshLabel:{},refreshStatus:{textContent:'ready'},lessons:{childElementCount:1}};
 const view=createLoadView({$:key=>elements[key],render:()=>true,measureLessonHeight:()=>assert.fail()});
 view.start(true);
 view.updated(true)();
 view.finish(true,false,true);
 assert.equal(elements.refreshStatus.textContent,'ready');
 view.finish(false,true,true);
 assert.match(elements.refreshStatus.textContent,/сохранённое/);
 view.finish(true,false,true,true);
 assert.match(elements.refreshStatus.textContent,/восстановлена/);
 view.start(false);
 assert.equal(elements.refreshStatus.textContent,'Обновление расписания');
 view.finish(true,false);
 assert.equal(elements.refreshStatus.textContent,'Расписание обновлено');
});

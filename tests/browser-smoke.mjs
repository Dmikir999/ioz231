import { chromium, webkit, devices } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { execFileSync } from 'node:child_process';
const fixture=JSON.parse(fs.readFileSync(new URL('../docs/schedule.json',import.meta.url),'utf8'));
const day=fixture.entries.find(e=>!e.cancelled).date;
const url='http://127.0.0.1:8000/';
const incoming=JSON.parse(execFileSync('python3',['-c',`
import json
from tests.test_vk_incoming import BASE, CASES, PERIODS, apply_verified_changes, bulletin
events = []
rows, notices, links = apply_verified_changes(BASE, [bulletin(CASES[-1][0])], PERIODS, journal=events)
print(json.dumps(dict(entries=rows, notices=notices, change_history=events, applied_change_links=links)))
`],{encoding:'utf8'}));
for(let attempt=0;attempt<20;attempt++){
 try{if((await fetch(url)).ok)break}catch{}
 await new Promise(r=>setTimeout(r,250));
}
for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
 const browser=await engine.launch();
 try{
  const context=await browser.newContext({...devices['iPhone 13'],reducedMotion:'reduce'});
  await context.addInitScript(d=>{
   if(!sessionStorage.getItem('ioz231:selectedDate'))sessionStorage.setItem('ioz231:selectedDate',d);
   localStorage.setItem('mgpu-install-opt-out-v1','1');
   localStorage.setItem('ioz231:subjectFilterCoachSeen:v1','1');
  },day);
  const page=await context.newPage();
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto(url,{waitUntil:'domcontentloaded'});
  await page.locator('.lesson').first().waitFor();
  assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),day);
  await page.locator('#monthToggle').click();
  await page.waitForFunction(()=>document.getElementById('monthToggle').getAttribute('aria-expanded')==='true');
  assert.equal(await page.locator('#monthScroll .month-day-label').count(),0);
  const expectedWeekday=dt=>new Intl.DateTimeFormat('ru-RU',{weekday:'long',timeZone:'UTC'}).format(new Date(dt+'T12:00:00Z')).replace(/^./,c=>c.toUpperCase());
  assert.equal(await page.locator('#agendaWeekday').textContent(),expectedWeekday(day));
  const weekdayBox=await page.locator('#agendaWeekday').boundingBox(),dateBox=await page.locator('#dateTitle').boundingBox();
  assert.ok(weekdayBox.y+weekdayBox.height<=dateBox.y+1);
  const countBox=await page.locator('#count').boundingBox();
  assert.ok(countBox&&countBox.x>=dateBox.x+dateBox.width);
  assert.ok(Math.abs((dateBox.y+dateBox.height/2)-(countBox.y+countBox.height/2))<=2);
  assert.equal(await page.locator('#count').evaluate(el=>getComputedStyle(el,'::before').content),'none');
  const nextDay=page.locator('#monthScroll .day.active').locator('xpath=following-sibling::button[1]');
  if(await nextDay.count()){
   const nextDate=await nextDay.getAttribute('data-date');
   await nextDay.click();
   assert.equal(await page.locator('#agendaWeekday').textContent(),expectedWeekday(nextDate));
  }
  assert.equal(await page.locator('#monthScroll .month-panel').first().evaluate(el=>getComputedStyle(el).borderBottomWidth),'0px');
  assert.equal(await page.locator('#monthScroll .month-week-row').first().evaluate(el=>getComputedStyle(el).borderTopWidth),'1px');
  await page.locator('#monthModes [data-mode="long"]').click();
  await page.locator('#monthOverview .overview-week').first().waitFor();
  assert.equal(await page.locator('#monthOverview .month-weekday').count(),7);
  const widths=await page.locator('#monthOverview .month-weekday').evaluateAll(els=>els.map(e=>e.getBoundingClientRect().width));
  assert.ok(Math.max(...widths)-Math.min(...widths)<=1);
  const overviewDay=page.locator('#monthOverview .day').first();
  const overviewDate=await overviewDay.getAttribute('data-date');
  await overviewDay.click();
  assert.equal(await page.locator('#monthOverview .day.active').getAttribute('data-date'),overviewDate);
  assert.equal(await page.locator('#monthModes [data-mode="long"]').getAttribute('aria-pressed'),'true');
  assert.equal(await page.locator('#monthScroll').isVisible(),false);
  assert.ok(await page.locator('#monthOverview .overview-time').count()>0);
  assert.equal(await page.locator('#monthOverview .overview-week').evaluateAll(weeks=>weeks.some(w=>[...w.querySelectorAll('.overview-time')].some(t=>{let cell=t.nextElementSibling;for(let i=0;i<7&&cell;i++,cell=cell.nextElementSibling){if(cell.querySelector('.overview-pair'))return false}return true}))),false,'No entirely empty time rows');
  assert.ok(await page.locator('#monthOverview .overview-cell:empty').count()>0);
  assert.equal(await page.locator('#monthOverview .overview-pair small').count(),0);
  const pair=page.locator('#monthOverview .overview-pair').first();
  await pair.click();
  assert.equal(await page.locator('.overview-dialog[open]').count(),0);
  assert.equal(await pair.evaluate(el=>el.tagName), 'DIV','Lesson tiles are static');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),true);
  await page.locator('#monthNext').click();
  assert.ok(await page.locator('#monthOverview .day.active').isVisible(),'Navigating month selects a visible date');
  await page.locator('#monthPrev').click();
  assert.equal(await page.locator('#monthModes [data-mode="long"]').getAttribute('aria-pressed'),'true');
  await page.locator('#monthModes [data-mode="short"]').click();
  await page.locator('#monthScroll').waitFor();
  await page.evaluate(()=>document.documentElement.style.setProperty('--status-bar-safe-top','44px'));
  const cover=await page.evaluate(()=>{const s=getComputedStyle(document.body,'::before');return [s.position,s.height,s.pointerEvents,s.backgroundColor]});
  assert.deepEqual(cover,['fixed','44px','none','rgb(247, 247, 247)']);
  await page.evaluate(()=>document.documentElement.style.removeProperty('--status-bar-safe-top'));
  await page.locator('#monthToggle').click();
  await page.locator('#days .day.active').waitFor();
  await page.locator('#calendarSubjectToggle').click();
  await page.locator('#calendarSubjectList [data-subject]:not([data-subject=""])').first().click();
  await page.locator('#calendarSubjectReset').click();
  assert.equal(await page.locator('#calendarSubjectReset').isVisible(),false);
  assert.equal(await page.evaluate(()=>document.activeElement.id),'calendarSubjectToggle');
  await page.locator('#today').click();
  const today=await page.locator('#days .day.active').getAttribute('data-date');
  await page.locator('#next').click();
  await page.locator('#prev').click();
  assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),today);
  if(name==='chromium'){
   await page.waitForFunction(()=>navigator.serviceWorker.controller!==null);
   await context.setOffline(true);
   await page.reload({waitUntil:'domcontentloaded'});
   await page.locator('#days .day.active').waitFor();
   await page.waitForFunction(()=>document.getElementById('banner').textContent.includes('Не удалось обновить расписание'));
   await context.setOffline(false);
  }
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.locator('#monthToggle').click();
  await page.waitForFunction(()=>document.getElementById('monthToggle').getAttribute('aria-expanded')==='true');
  await page.locator('#monthToggle').click();
  await page.waitForFunction(()=>document.getElementById('monthToggle').getAttribute('aria-expanded')==='false');
  await page.locator('#next').click();
  await page.locator('#prev').click();
  await page.waitForFunction(()=>!document.querySelector('.calendar-fold-layer,.calendar-open-layer,.week-swipe-preview'));
  assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),today);
  // Regression: pull-to-refresh -> horizontal week swipe -> vertical scroll.
  // Synthetic touch events exercise both application controllers on Chromium and WebKit.
  const gesture=async(selector,dx,dy)=>page.evaluate(({selector,dx,dy})=>{
   const el=document.querySelector(selector),rect=el.getBoundingClientRect();
   const x=rect.left+rect.width/2,y=rect.top+rect.height/2;
   const fire=(type,px,py)=>{
    const t={clientX:px,clientY:py,identifier:1,target:el};
    const event=new Event(type,{bubbles:true,cancelable:true});
    Object.defineProperties(event,{touches:{value:type==='touchend'?[]:[t]},changedTouches:{value:[t]}});
    el.dispatchEvent(event);return event.defaultPrevented;
   };
   fire('touchstart',x,y);
   const prevented=fire('touchmove',x+dx,y+dy);
   fire('touchend',x+dx,y+dy);
   return prevented;
  },{selector,dx,dy});
  await page.waitForFunction(()=>!document.querySelector('#refresh[disabled]'));
  await page.evaluate(()=>{window.scrollTo(0,0);document.querySelector('main.app-shell').style.minHeight='160vh'});
  const shell=page.locator('main.app-shell'),header=page.locator('header');
  const initialTop=(await header.boundingBox()).y;
  for(let repeat=0;repeat<2;repeat++){
   assert.equal(await gesture('header',0,105),true);
   await page.waitForFunction(()=>document.querySelector('#pullRefresh').classList.contains('is-loading'));
   await page.waitForFunction(()=>!document.querySelector('html.refresh-active,html.refresh-settling,#pullRefresh.is-loading,#pullRefresh.is-finishing'));
   assert.equal(await shell.evaluate(el=>getComputedStyle(el).transform),'none');
   assert.ok(Math.abs((await header.boundingBox()).y-initialTop)<=2);
   const before=await page.locator('#days .day.active').getAttribute('data-date');
   assert.equal(await gesture('#days',-110,4),true);
   await page.waitForFunction(()=>!document.querySelector('.week-swipe-preview'));
   assert.notEqual(await page.locator('#days .day.active').getAttribute('data-date'),before);
   assert.equal(await gesture('#days',110,4),true);
   await page.waitForFunction(()=>!document.querySelector('.week-swipe-preview'));
   assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),before);
   assert.equal(await gesture('#days',0,110),false);
   assert.equal(await page.locator('#pullRefresh').evaluate(el=>el.classList.contains('is-loading')),false);
   await page.evaluate(()=>window.scrollTo(0,150));
   await page.waitForFunction(()=>window.scrollY>100);
   await page.evaluate(()=>window.scrollTo(0,0));
   await page.waitForFunction(()=>window.scrollY<=1);
   assert.ok(Math.abs((await header.boundingBox()).y-initialTop)<=2);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),true);
  }
  // An online event triggers a silent refresh without resetting the selected date.
  const selectedBefore=await page.locator('#days .day.active').getAttribute('data-date');
  const response=page.waitForResponse(r=>r.url().includes('/schedule.json?')&&r.ok());
  await page.evaluate(()=>window.dispatchEvent(new Event('online')));
  await response;
  await page.waitForFunction(()=>!document.querySelector('#refresh[disabled]'));
  assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),selectedBefore);
  assert.equal(await page.locator('#pullRefresh').evaluate(el=>el.classList.contains('is-loading')),false);
  assert.deepEqual(errors,[]);
  await context.close();
  const narrowContext=await browser.newContext({
   ...devices['iPhone 13'],viewport:{width:320,height:740},screen:{width:320,height:740},
   reducedMotion:'reduce',serviceWorkers:'block'
  });
  try{
   await narrowContext.addInitScript(()=>localStorage.setItem('mgpu-install-opt-out-v1','1'));
   const narrow=await narrowContext.newPage();
   await narrow.clock.setFixedTime(new Date('2026-12-01T12:00:00Z'));
   await narrow.goto(url);
   await narrow.locator('#lessons .lesson').first().waitFor();
   const monthToggle=narrow.getByRole('button',{name:/Открыть календарь месяца/});
   assert.equal(await monthToggle.locator('.calendar-control-icon').isVisible(),true);
   assert.equal(await narrow.locator('#subjectHint').isVisible(),false,'The first screen has no overlay');
   await narrow.locator('#calendarSubjectToggle').click();
   assert.equal(await narrow.locator('#calendarSubjectStrip #subjectHint').isVisible(),true);
   await narrow.locator('#calendarSubjectToggle').click();
   assert.equal(await narrow.locator('#subjectHint').isVisible(),false);
   await monthToggle.click();
   const future=narrow.locator('#monthScroll [data-date="2026-12-15"]');
   await future.click();
   await narrow.getByRole('button',{name:'Сетка',exact:true}).click();
   const overview=narrow.locator('#monthOverview');
   const [toggleTop,navTop]=await narrow.locator('#monthToggle,.week-nav').evaluateAll(elements=>elements.map(el=>el.getBoundingClientRect().top));
   assert.ok(Math.abs(toggleTop-navTop)<2,'The calendar and navigation fit on one line');
   assert.ok(await overview.locator('[data-date="2026-12-15"]').evaluate(el=>{
    const heading=el.closest('#monthOverview').querySelector('.overview-weekdays');
    return Math.abs(el.closest('.overview-week').getBoundingClientRect().top-heading.getBoundingClientRect().bottom)<2;
   }),'Opening the grid aligns the selected week under the weekday header');
   const headingTop=(await overview.locator('.overview-weekdays').boundingBox()).y;
   await overview.evaluate(el=>{el.scrollTop+=60});
   assert.ok(Math.abs((await overview.locator('.overview-weekdays').boundingBox()).y-headingTop)<2);
   for(const [subject,label] of [['истории','Мет.\nист.'],['обществознанию','Мет.\nобщ.']]){
    const name=overview.locator(`[aria-label^="Методика обучения ${subject},"] .overview-pair-name-mobile`).first();
    assert.equal(await name.textContent(),label);
   }
   const clipped=await overview.locator('.overview-pair-name-mobile').evaluateAll(labels=>labels
    .filter(el=>el.scrollHeight>el.clientHeight||el.scrollWidth>el.clientWidth)
    .map(el=>el.textContent));
   assert.deepEqual(clipped,[],'Mobile abbreviations fit their tiles');
   assert.equal(await narrow.evaluate(()=>document.documentElement.scrollWidth===innerWidth),true);
   await narrow.getByRole('button',{name:'К занятиям 15 декабря'}).click();
   assert.equal(await narrow.evaluate(()=>document.activeElement.id),'dateTitle');
   assert.equal(await narrow.locator('#dateTitle').textContent(),'15 декабря');
   assert.equal(await overview.isVisible(),true);
   assert.deepEqual(await narrow.locator('#calendarLegend li').allTextContents(),['Лекции','Практика','Другие']);
   const gridGeometry=()=>overview.evaluate(el=>{
    const tile=el.querySelector('[aria-label^="Политология,"]');
    const week=el.querySelector('[data-date="2026-12-15"]').closest('.overview-week');
    const bounds=el.getBoundingClientRect();
    return [el.scrollTop,el.scrollHeight,tile.getBoundingClientRect().width,week.getBoundingClientRect().top-bounds.top];
   });
   const beforeFilter=await gridGeometry();
   await narrow.locator('#calendarSubjectToggle').click();
   const options=narrow.locator('#calendarSubjectList');
   assert.equal(await options.getByRole('button').first().textContent(),'Все предметы');
   assert.ok(await options.evaluate(el=>el.scrollWidth===el.clientWidth
    &&el.firstElementChild.offsetTop<el.lastElementChild.offsetTop),'Subject options wrap without horizontal scrolling');
   await options.getByRole('button',{name:'Политология',exact:true}).click();
   await narrow.locator('#calendarSubjectToggle').click();
   const reset=narrow.getByRole('button',{name:'Сбросить фильтр: Политология',exact:true});
   assert.equal(await reset.textContent(),'Политология');
   assert.equal(await narrow.locator('#count').textContent(),'0 из 3 занятий');
   assert.equal(await narrow.locator('#count button').count(),0);
   assert.equal(await narrow.locator('#lessons .empty strong').textContent(),'Нет занятий по предмету');
   assert.equal(await narrow.locator('#lessons button[data-reset-subject]').textContent(),'Все предметы');
   assert.deepEqual(await gridGeometry(),beforeFilter);
   await overview.locator('[data-date="2026-12-17"]').click();
   assert.equal(await narrow.locator('#lessons .empty strong').textContent(),'Нет занятий');
   await reset.press('Enter');
   assert.equal(await reset.isVisible(),false);
   assert.equal(await narrow.evaluate(()=>document.activeElement.id),'calendarSubjectToggle');
   assert.equal(await narrow.locator('#dateTitle').textContent(),'17 декабря');
   await overview.locator('[data-date="2026-12-15"]').click();
   await narrow.locator('#calendarSubjectToggle').click();
   await options.getByRole('button',{name:'Политология',exact:true}).click();
   await narrow.locator('#calendarSubjectToggle').click();
   await narrow.locator('#lessons button[data-reset-subject]').click();
   assert.equal(await narrow.locator('#count').textContent(),'3 занятия');
   assert.equal(await narrow.locator('#lessons .lesson').count(),3);
   await narrow.locator('#today').click();
   assert.equal(await overview.locator('.day.active').getAttribute('data-date'),'2026-12-01');
   assert.ok(await overview.evaluate(el=>el.scrollTop<2),'Today returns the first week into view');
   await narrow.getByRole('button',{name:'Даты',exact:true}).click();
   await narrow.locator('#monthNext').click();
   await narrow.getByRole('button',{name:/Январь 2027.*Свернуть/}).waitFor();
   await narrow.getByRole('button',{name:'Сетка',exact:true}).click();
   assert.equal(await overview.locator('.day.active').getAttribute('data-date'),'2026-12-01');
   await narrow.getByRole('button',{name:'Даты',exact:true}).press('Enter');
   await narrow.getByRole('button',{name:'Сетка',exact:true}).press('Tab');
   const focusedDate=()=>narrow.evaluate(()=>document.activeElement.dataset.date);
   assert.equal(await focusedDate(),'2026-12-01');
   assert.equal(await narrow.locator('#monthScroll .day[tabindex="0"]').count(),1);
   await narrow.keyboard.press('ArrowDown');
   await narrow.keyboard.press('ArrowRight');
   assert.equal(await focusedDate(),'2026-12-09');
   assert.equal(await narrow.locator('#dateTitle').textContent(),'1 декабря');
   await narrow.keyboard.press('Enter');
   assert.equal(await narrow.locator('#dateTitle').textContent(),'9 декабря');
   await narrow.keyboard.press('Tab');
   assert.equal(await narrow.evaluate(()=>document.activeElement.id),'agendaJump');
   await narrow.keyboard.press('Shift+Tab');
   assert.equal(await focusedDate(),'2026-12-09');
   await narrow.keyboard.press('PageDown');
   assert.equal(await focusedDate(),'2027-01-09');
   await narrow.keyboard.press('Escape');
   assert.equal(await narrow.evaluate(()=>document.activeElement.id),'monthToggle');
   assert.equal(await narrow.locator('#monthToggle').getAttribute('aria-expanded'),'false');
   await narrow.locator('#days [data-date="2026-12-09"]').press('ArrowUp');
   assert.equal(await focusedDate(),'2026-12-02');
   assert.equal(await narrow.locator('#dateTitle').textContent(),'9 декабря');
   await narrow.keyboard.press('Space');
   assert.equal(await narrow.locator('#dateTitle').textContent(),'2 декабря');
   await narrow.locator('#monthToggle').press('Enter');
   await narrow.getByRole('button',{name:'Сетка',exact:true}).press('Enter');
   await narrow.getByRole('button',{name:'Сетка',exact:true}).press('Tab');
   assert.equal(await focusedDate(),'2026-12-02');
   await narrow.keyboard.press('ArrowUp');
   assert.equal(await focusedDate(),'2026-11-25');
   assert.equal(await narrow.locator('#dateTitle').textContent(),'2 декабря');
  }finally{await narrowContext.close()}
  const incomingContext=await browser.newContext({serviceWorkers:'block'});
  try{
   await incomingContext.addInitScript(()=>sessionStorage.setItem('ioz231:selectedDate','2026-12-01'));
   await incomingContext.route('**/schedule.json*',route=>route.fulfill({
    json:{...fixture,...incoming,checked_at:new Date().toISOString()}
   }));
   const incomingPage=await incomingContext.newPage();
   await incomingPage.goto(url);
   const badges=incomingPage.locator('#lessons a.change-badge');
   await badges.first().waitFor();
   assert.equal(await badges.count(),2);
   assert.deepEqual(await badges.locator('.change-label').allTextContents(),[
    'Смена аудитории: 3205 → 3304','Замена преподавателя: Доц. А.Ю. Челнокова → Доц. И.А. Нидерман'
   ]);
   for(const badge of await badges.all())assert.equal(await badge.getAttribute('href'),incoming.applied_change_links[0]);
   assert.equal(await incomingPage.locator('#reviewSection').isVisible(),false);
  }finally{await incomingContext.close()}
  console.log(name+' browser smoke passed');
 }finally{await browser.close()}
}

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
async function checkCalendarNavigation(browser){
 const context=await browser.newContext({...devices['iPhone 13'],reducedMotion:'reduce'});
 try{
  const page=await context.newPage();
  const widths=[320,375,390];
  for(const width of widths){
   await page.setViewportSize({width,height:844});
   await page.goto(url);
   await page.evaluate(()=>localStorage.removeItem('ioz231:subjectFilterCoachSeen:v1'));
   await page.reload();
   await page.locator('#subjectHint').waitFor();
   const selected=await page.locator('#days .active').getAttribute('data-date');
   const next=await page.locator('#next').boundingBox();
   await page.touchscreen.tap(next.x+next.width/2,next.y+next.height/2);
   await page.waitForFunction(old=>document.querySelector('#days .active').dataset.date!==old,selected);
  }
  const lastDay=page.locator('#days button.day').last();
  const sunday=await lastDay.getAttribute('data-date');
  await lastDay.focus();
  await page.keyboard.press('ArrowRight');
  const monday=new Date(sunday+'T12:00:00Z');
  monday.setUTCDate(monday.getUTCDate()+1);
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.date),monday.toISOString().slice(0,10));
  await page.locator('#monthToggle').click();
  assert.equal(await page.locator('#monthScroll button.day[tabindex="0"]').count(),1);
  const selected=await page.locator('#dateTitle').innerText();
  await page.locator('#monthNext').click();
  const viewedMonth=await page.locator('#weekLabel').innerText();
  await page.locator('#calendarFormatToggle').click();
  await page.locator('[data-mode="long"]').click();
  assert.equal(await page.locator('#dateTitle').innerText(),selected);
  assert.equal(await page.locator('#weekLabel').innerText(),viewedMonth);
  await page.locator('#today').click();
  await page.locator('#monthOverview').evaluate(el=>el.scrollTop=el.scrollHeight);
  await page.locator('#today').click();
  const visible=await page.locator('#monthOverview').evaluate(el=>{
   const cell=el.querySelector('.active').getBoundingClientRect();
   const box=el.getBoundingClientRect();
   return cell.top>=box.top-1&&cell.bottom<=box.bottom+1;
  });
  assert.ok(visible,'Today brings the selected date into the detailed calendar viewport');
  const overview=page.locator('#monthOverview');
  const months=()=>overview.locator('.overview-month').evaluateAll(nodes=>nodes.map(node=>node.dataset.month));
  const initial=await months();
  await overview.evaluate(el=>el.scrollTop=0);
  await page.waitForFunction(old=>document.querySelector('#monthOverview').firstElementChild.dataset.month<old,initial[0]);
  await overview.evaluate(el=>el.scrollTop=el.scrollHeight);
  await page.waitForFunction(old=>document.querySelector('#monthOverview').lastElementChild.dataset.month>old,initial.at(-1));
  assert.equal(await page.locator('#agendaJump').innerText(),'К расписанию на '+await page.locator('#dateTitle').innerText());
  await page.locator('#agendaJump').click();
  assert.equal(await page.evaluate(()=>document.activeElement.id),'dateTitle');

 }finally{await context.close()}
}

for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
 const browser=await engine.launch();
 try{
  await checkCalendarNavigation(browser);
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
  await page.locator('#calendarFormatToggle').click();
  await page.locator('#monthModes [data-mode="long"]').click();
  const month=page.locator('#monthOverview .overview-month').filter({has:page.locator('.day.active')});
  await month.locator('.overview-week').first().waitFor();
  assert.equal(await month.locator('.month-weekday').count(),7);
  const widths=await month.locator('.month-weekday').evaluateAll(els=>els.map(e=>e.getBoundingClientRect().width));
  assert.ok(Math.max(...widths)-Math.min(...widths)<=1);
  const overviewDay=month.locator('.day').first();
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
  await page.locator('#calendarFormatToggle').click();
  await page.locator('#monthModes [data-mode="short"]').click();
  await page.locator('#monthScroll').waitFor();
  await page.evaluate(()=>document.documentElement.style.setProperty('--status-bar-safe-top','44px'));
  const cover=await page.evaluate(()=>{const s=getComputedStyle(document.body,'::before');return [s.position,s.height,s.pointerEvents,s.backgroundColor]});
  assert.deepEqual(cover,['fixed','44px','none','rgb(247, 247, 247)']);
  await page.evaluate(()=>document.documentElement.style.removeProperty('--status-bar-safe-top'));
  await page.locator('#monthToggle').click();
  await page.locator('#days .day.active').waitFor();
  await page.locator('#calendarSubjectToggle').click();
  await page.locator('.subject-chip').first().click();
  await page.locator('#count .filter-reset').waitFor();
  await page.locator('#count .filter-reset').click();
  assert.equal(await page.locator('#count .filter-reset').count(),0);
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

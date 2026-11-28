import { chromium, webkit, devices } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const fixture=JSON.parse(fs.readFileSync(new URL('../docs/schedule.json',import.meta.url),'utf8'));
const day=fixture.entries.find(e=>!e.cancelled).date;
const url='http://127.0.0.1:8000/';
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
  assert.equal(await page.locator('meta[name="apple-mobile-web-app-status-bar-style"]').getAttribute('content'),'default');
  const shell=page.locator('main.app-shell');
  assert.equal(await shell.evaluate(el=>getComputedStyle(el).transform),'none');
  const before=await page.locator('header').boundingBox();
  await page.evaluate(()=>document.documentElement.style.setProperty('--refresh-space','46px'));
  const after=await page.locator('header').boundingBox();
  assert.ok(Math.abs(after.y-before.y-46)<2);
  assert.equal(await shell.evaluate(el=>getComputedStyle(el).transform),'none');
  await page.evaluate(()=>document.documentElement.style.removeProperty('--refresh-space'));
  assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),day);
  // Exercise gesture arbitration after a real refresh and a full page reload.
  await page.locator('#refresh').click();
  await page.waitForFunction(()=>!document.getElementById('pullRefresh').classList.contains('is-loading'));
  await page.reload({waitUntil:'domcontentloaded'});
  await page.locator('.lesson').first().waitFor();
  const viewport=page.viewportSize();
  await page.setViewportSize({width:viewport.width,height:500});
  await page.evaluate(()=>window.scrollTo(0,0));
  assert.ok(await page.evaluate(()=>document.scrollingElement.scrollHeight>innerHeight));
  const direction=await page.evaluate(()=>{
   const el=document.querySelector('header');
   const send=(type,y,ended=false)=>{
    const event=new Event(type,{bubbles:true,cancelable:true});
    Object.defineProperty(event,'touches',{value:ended?[]:[{clientX:100,clientY:y}]});
    el.dispatchEvent(event);return event.defaultPrevented;
   };
   send('touchstart',180);
   const upward=send('touchmove',100);
   send('touchend',100,true);
   send('touchstart',100);
   const downward=send('touchmove',140);
   const reversal=send('touchmove',80);
   send('touchend',80,true);
   send('touchstart',180);
   const nextUpward=send('touchmove',100);
   send('touchend',100,true);
   return {upward,downward,reversal,nextUpward};
  });
  assert.deepEqual(direction,{upward:false,downward:true,reversal:false,nextUpward:false});
  if(name==='chromium'){
   await page.mouse.move(180,300);
   await page.mouse.wheel(0,350);
  }else await page.evaluate(()=>window.scrollTo(0,350));
  await page.waitForFunction(()=>window.scrollY>30);
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.setViewportSize(viewport);

  // Trigger the actual red-ring pull handler, then swipe the week while refreshing
  // and after refresh completes. Calendar swipes must never be cancelled by pull.
  const touchGesture=async(selector,x,y,dx,dy)=>page.evaluate(({selector,x,y,dx,dy})=>{
   const el=document.querySelector(selector);
   const send=(type,px,py,ended=false)=>{
    const event=new Event(type,{bubbles:true,cancelable:true});
    const point={clientX:px,clientY:py};
    Object.defineProperty(event,'touches',{value:ended?[]:[point]});
    Object.defineProperty(event,'changedTouches',{value:[point]});
    el.dispatchEvent(event);return event.defaultPrevented;
   };
   send('touchstart',x,y);
   const cancelled=send('touchmove',x+dx,y+dy);
   send('touchend',x+dx,y+dy,true);
   return cancelled;
  },{selector,x,y,dx,dy});
  await page.waitForFunction(()=>!document.getElementById('refresh').disabled);
  await page.emulateMedia({reducedMotion:'no-preference'});
  const startWeek=await page.locator('#days .day').first().getAttribute('data-date');
  assert.equal(await touchGesture('header',120,100,0,110),true);
  assert.ok(await page.locator('#pullRefresh').evaluate(el=>el.classList.contains('is-loading')));
  assert.equal(await touchGesture('#days',250,200,-120,2),false);
  const followingWeek=await page.locator('#days .day').first().getAttribute('data-date');
  assert.notEqual(followingWeek,startWeek);
  await page.waitForFunction(()=>!document.getElementById('refresh').disabled&&!document.getElementById('pullRefresh').classList.contains('is-loading')&&!document.documentElement.classList.contains('refresh-settling'));
  assert.equal(await touchGesture('#days',100,200,120,2),false);
  assert.equal(await page.locator('#days .day').first().getAttribute('data-date'),startWeek);
  await page.waitForFunction(()=>!document.querySelector('.week-swipe-preview'));
  await page.emulateMedia({reducedMotion:'reduce'});
  // Ignore the synthetic click guard for the just-completed swipe (350ms).
  await page.waitForTimeout(400);
  await page.locator('#days [data-date="'+day+'"]').click();
  await page.evaluate(()=>window.scrollTo(0,0));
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
  assert.deepEqual(errors,[]);
  await context.close();
  console.log(name+' browser smoke passed');
 }finally{await browser.close()}
}

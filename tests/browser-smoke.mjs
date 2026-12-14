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
const engines=[['chromium',chromium],['webkit',webkit]];
const requested=process.env.BROWSER_ENGINE;
if(requested&&!engines.some(([name])=>name===requested))throw new Error('Unknown browser engine: '+requested);
const output=process.env.BROWSER_SCREENSHOTS;
if(output)fs.mkdirSync(output,{recursive:true});
for(const [name,engine] of engines.filter(([name])=>!requested||requested===name)){
 const browser=await engine.launch();
 try{
  const context=await browser.newContext({...devices['iPhone 13'],userAgent:'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36',reducedMotion:'reduce'});
  await context.addInitScript(d=>{
   if(!sessionStorage.getItem('ioz231:selectedDate'))sessionStorage.setItem('ioz231:selectedDate',d);
   localStorage.setItem('mgpu:selectedGroup:v1','ИОЗ-231');localStorage.setItem('mgpu-install-opt-out-v1','1');
   localStorage.setItem('ioz231:subjectFilterCoachSeen:v1','1');
  },day);
  const page=await context.newPage();
  const capture=async label=>{if(output)await page.screenshot({path:output+'/'+name+'-'+label+'.png',animations:'disabled',scale:'css'});};
  try{
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto(url,{waitUntil:'domcontentloaded'});
  await page.locator('.lesson').first().waitFor();
  const canvas=await page.evaluate(()=>[document.documentElement,document.body,document.querySelector('main.app-shell')].map(el=>getComputedStyle(el).backgroundColor));
  assert.deepEqual(canvas,Array(3).fill('rgb(255, 255, 255)'));
  const lessonStyle=await page.locator('.lesson').first().evaluate(el=>({bg:getComputedStyle(el).backgroundColor,shadow:getComputedStyle(el).boxShadow,vertical:getComputedStyle(el.firstElementChild).borderRightWidth}));
  const metadataIcons=await page.locator('.lesson :is(.chip.calendar-kind-lecture,.chip.calendar-kind-practice,.chip.room,.teacher) svg').evaluateAll(els=>els.map(el=>getComputedStyle(el).display));
  assert.ok(metadataIcons.every(display=>display==='none'),'Decorative lesson metadata icons remain hidden');
  assert.equal(lessonStyle.bg,'rgba(0, 0, 0, 0)');assert.equal(lessonStyle.shadow,'none');assert.equal(lessonStyle.vertical,'0px');
  if(await page.locator('.lesson').count()>1)assert.equal(await page.locator('.lesson').nth(1).evaluate(el=>getComputedStyle(el).borderTopWidth),'1px');
  assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),day);
  const originalViewport=page.viewportSize();
  // Installation poster uses the exact 512px app artwork and remains usable on small iPhones.
  await page.waitForFunction(()=>!!window.MGPUInstall);
  // A touch dismissal of the install dialog must not leave the group switcher outlined.
  const installGroup=page.locator('#groupToggle');
  await installGroup.focus();
  assert.equal(await page.evaluate(()=>window.MGPUInstall.show({force:true,demo:true})),true);
  await page.locator('.m5-close').tap();
  await page.locator('.m5-dialog').waitFor({state:'hidden'});
  assert.equal(await installGroup.evaluate(el=>getComputedStyle(el).outlineStyle),'none');
  await installGroup.evaluate(el=>el.blur());
  // iOS browser notification prompt, including cancellation and once-per-session behavior.
  const installContext=await browser.newContext({...devices['iPhone 13'],reducedMotion:'reduce',serviceWorkers:'block'});
  try{
   await installContext.addInitScript(()=>{
    localStorage.setItem('mgpu:selectedGroup:v1','ИОЗ-231');
    localStorage.setItem('mgpu-install-opt-out-v1','1');
    localStorage.setItem('ioz231:subjectFilterCoachSeen:v1','1');
   });
   const p=await installContext.newPage();
   await p.goto(url+'?push-test=1',{waitUntil:'domcontentloaded'});
   await p.waitForFunction(()=>!!window.MGPUInstall);
   await p.locator('#groupToggle').tap();
   await p.locator('[data-bell="ИОЗ-231"]').tap();
   assert.equal(await p.locator('#groupStatus').textContent(),'Чтобы получать уведомления о заменах, установите веб-приложение.');
   await p.locator('#groupBack').tap();
   await p.waitForTimeout(4250);
   assert.equal(await p.locator('.m5-dialog[open]').count(),0);
   await p.locator('#groupToggle').tap();
   await p.locator('[data-bell="ИОЗ-231"]').tap();
   await p.waitForTimeout(2500);
   assert.equal(await p.locator('.m5-dialog[open]').count(),0,'Install banner must not interrupt reading the hint');
   await p.locator('.m5-dialog[open]').waitFor({timeout:3500});
   assert.equal(await p.locator('.m5-copy p').textContent(),'Получай уведомления о заменах расписания своей группы.');
   await p.locator('.m5-intro [data-open]').tap();
   await p.locator('[data-safari-note]').waitFor();
   await p.locator('.m5-close').tap();
   await p.locator('.m5-dialog').waitFor({state:'hidden'});
   assert.equal(await p.locator('#groupPicker').evaluate(el=>el.open),true);
   await p.locator('[data-bell="ИОЗ-232"]').tap();
   await p.waitForTimeout(4250);
   assert.equal(await p.locator('.m5-dialog[open]').count(),0);
   await p.locator('#groupBack').tap();
   assert.equal(await p.locator('#groupToggle').evaluate(el=>getComputedStyle(el).outlineStyle),'none');
  }finally{await installContext.close()}
  for(const viewport of [{width:320,height:568},{width:390,height:844},{width:430,height:932}]){
   await page.setViewportSize(viewport);
   const geometry=await page.locator('#days .day').evaluateAll(days=>days.map(day=>{
    const rect=selector=>day.querySelector(selector).getBoundingClientRect();
    const cx=r=>r.left+r.width/2,cy=r=>r.top+r.height/2;
    const disc=rect('strong'),digits=rect('strong>b');
    return [disc.width-disc.height,cx(rect('span'))-cx(disc),cx(digits)-cx(disc),cy(digits)-cy(disc)];
   }));
   assert.equal(geometry.length,7);
   assert.ok(geometry.flat().every(delta=>Math.abs(delta)<=1),JSON.stringify(geometry));
   assert.equal(await page.evaluate(()=>window.MGPUInstall.show({force:true,demo:true})),true);
   const poster=page.locator('.m5-art > img');
   await poster.waitFor();
   const dimensions=await poster.evaluate(async el=>{
    await el.decode();
    const response=await fetch(el.currentSrc);
    if(!response.ok)throw Error('Missing poster SVG: '+response.status);
    const svg=new DOMParser().parseFromString(await response.text(),'image/svg+xml');
    if(svg.querySelector('parsererror'))throw Error('Invalid poster SVG');
    const images=svg.querySelectorAll('image');
    if(images.length!==2)throw Error('Poster must retain the photo and app icon');
    const ref=images[1].getAttributeNS('http://www.w3.org/1999/xlink','href');
    const icon=new Image();icon.src=ref;await icon.decode();
    const expected=await fetch('./icon-512.png').then(r=>r.blob());
    const embedded=await fetch(ref).then(r=>r.blob());
    const hash=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await b.arrayBuffer()))).join(',');
    if(await hash(expected)!==await hash(embedded))throw Error('Poster icon is not the current app icon');
    const box=el.getBoundingClientRect();
    return {width:icon.naturalWidth,height:icon.naturalHeight,renderWidth:box.width,renderHeight:box.height};
   });
   assert.equal(dimensions.width,512);assert.equal(dimensions.height,512);
   assert.ok(dimensions.renderWidth<=viewport.width+1&&dimensions.renderHeight>0,'Poster fits viewport');
   await capture('install-'+viewport.width);
   await page.locator('.m5-intro [data-open]').click();
   await page.locator('.m5-guide').waitFor();
   const icons=await page.locator('.m5-guide img').evaluateAll(async els=>Promise.all(els.map(async el=>{await el.decode();return [el.naturalWidth,el.naturalHeight]})));
   assert.deepEqual(icons,[[512,512],[512,512]]);
   await page.locator('.m5-close').click();
   await page.locator('.m5-dialog').waitFor({state:'hidden'});
  }
  await page.setViewportSize(originalViewport);

  for(const width of [320,360,375,390,402,430,440]){
   await page.setViewportSize({width,height:originalViewport.height});
   const bounds=await page.evaluate(()=>{
    const rect=s=>{const r=document.querySelector(s).getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height}};
    const title=document.querySelector('header .appname'),group=document.querySelector('header .group'),range=document.createRange();range.selectNodeContents(title);
    const capsule=getComputedStyle(document.querySelector('header.schedule-header'),'::before');
    return {switcher:rect('#groupToggle'),title:rect('header .appname'),titleText:range.getBoundingClientRect().right,titleLines:range.getClientRects().length,group:rect('header .group'),view:rect('#viewToggle'),filter:rect('#calendarSubjectToggle'),header:rect('header'),calendar:rect('.calendar-section'),titleSize:parseFloat(getComputedStyle(title).fontSize),groupSize:parseFloat(getComputedStyle(group).fontSize),groupWeight:getComputedStyle(group).fontWeight,capsule:{width:parseFloat(capsule.width),height:parseFloat(capsule.height),pointerEvents:capsule.pointerEvents},width:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth};
   });
   assert.ok(bounds.titleText<=bounds.header.right+1&&bounds.titleLines===1&&bounds.group.top>=bounds.title.bottom-1&&bounds.group.top<=bounds.title.bottom+1&&Math.abs(bounds.group.left-bounds.title.left)<=1&&bounds.group.right<=bounds.header.right&&bounds.filter.right<=bounds.header.right+1&&bounds.group.bottom<=bounds.calendar.top+1,`Header collision at ${width}px`);
   assert.ok(Math.abs(bounds.view.top-bounds.filter.top)<=1&&Math.abs(bounds.view.right-bounds.filter.left)<=1&&Math.abs(bounds.switcher.top-bounds.view.top)<=1&&bounds.switcher.width>=43.5&&bounds.switcher.height>=43.5&&bounds.title.top>=bounds.switcher.bottom+15,`Header action alignment at ${width}px`);
   assert.ok(Math.abs(bounds.capsule.width-88)<=1&&Math.abs(bounds.capsule.height-44)<=1&&bounds.capsule.pointerEvents==='none',`Shared capsule at ${width}px`);
   assert.ok(bounds.titleSize>=27.9&&bounds.titleSize<=34.1&&(width<375||Math.abs(bounds.titleSize-34)<=.1)&&Math.abs(bounds.groupSize-14)<=.1&&bounds.groupWeight==='400',`Header typography at ${width}px`);
   assert.ok(bounds.scrollWidth<=bounds.width+1,`Horizontal overflow at ${width}px`);
   const metrics=await page.evaluate(()=>{
    const rect=s=>document.querySelector(s).getBoundingClientRect();
    const style=s=>getComputedStyle(document.querySelector(s));
    const days=[...document.querySelectorAll('#days .day')].map(e=>e.getBoundingClientRect().width);
    const targets=['#groupToggle','#viewToggle','#calendarSubjectToggle','#monthToggle','#prev','#today','#next'].map(s=>({w:rect(s).width,h:rect(s).height,right:rect(s).right}));
    const navSelectors=['#monthToggle','#prev','#today','#next'];
    const surfaces=navSelectors.map(s=>{const p=getComputedStyle(document.querySelector(s),'::before');return {height:parseFloat(p.height),width:parseFloat(p.width)}});
    const navBounds=navSelectors.map(rect);
    const independentTargets=navBounds.every((r,i)=>i===0||navBounds[i-1].right<=r.left);
    const edgeHits=navSelectors.every(s=>{
     const el=document.querySelector(s),r=rect(s),x=r.left+r.width/2;
     return [r.top+2,r.bottom-2].every(y=>document.elementFromPoint(x,y)?.closest('button')===el);
    });
    const arrowSizes=['#prev svg','#next svg'].map(s=>rect(s).width);
    const vertical={controlsToGrid:rect('#days').top-rect('.controls').bottom,gridToAgenda:rect('.section-top').top-rect('#days').bottom,agendaToLesson:rect('.lesson').top-rect('.section-top').bottom+parseFloat(style('.lesson').paddingTop)};
    return {days,targets,surfaces,independentTargets,edgeHits,arrowSizes,vertical,padding:parseFloat(style('.lesson').paddingTop),bottom:parseFloat(style('.lesson').paddingBottom),timeColumn:rect('.lesson > div:first-child').width,navGap:parseFloat(style('.week-nav').gap),gutters:['header','.calendar-section','.schedule-section','footer'].map(s=>parseFloat(style(s).paddingLeft))};
   });
   assert.ok(metrics.targets.every(t=>t.w>=43.5&&t.h>=43.5&&t.right<=width+1),`Touch target or overflow at ${width}px`);
   assert.ok(metrics.surfaces.every(s=>Math.abs(s.height-34)<=1)&&[1,3].every(i=>Math.abs(metrics.surfaces[i].width-34)<=1),`Compact navigation surfaces at ${width}px`);
   assert.ok(metrics.independentTargets&&metrics.edgeHits,`Independent full-size navigation touch targets at ${width}px`);
   assert.ok(metrics.arrowSizes.every(s=>Math.abs(s-18)<=1),`Navigation icon size at ${width}px`);
   assert.ok(Math.max(...metrics.days)-Math.min(...metrics.days)<=1,`Unequal week columns at ${width}px`);
   const rowPadding=16; // Deployed compact agenda rows.
   assert.equal(metrics.padding,4);assert.equal(metrics.bottom,rowPadding);
   assert.ok(metrics.vertical.controlsToGrid>=15&&metrics.vertical.controlsToGrid<=20,`Controls to grid at ${width}px`);
   assert.ok(metrics.vertical.gridToAgenda>=29&&metrics.vertical.gridToAgenda<=38,`Grid to agenda at ${width}px`);
   assert.ok(metrics.vertical.agendaToLesson>=23&&metrics.vertical.agendaToLesson<=32,`Agenda to first lesson at ${width}px`);
   assert.ok(metrics.timeColumn>=59&&metrics.timeColumn<=65);
   assert.ok(metrics.navGap>=2&&metrics.navGap<=4);
   assert.ok(metrics.gutters.every(g=>g===metrics.gutters[0]),`Inconsistent page gutters at ${width}px`);
   await capture('week-'+width);
   const button=page.locator('#monthToggle'),label=page.locator('#weekLabel');
   const weekBox=await button.boundingBox();
   assert.match(await label.innerText(),/\d.+[–—-].*\d/u);
   const fontAndFit=()=>label.evaluate(el=>({px:parseFloat(getComputedStyle(el).fontSize),fits:el.scrollWidth<=el.clientWidth+1}));
   const weekType=await fontAndFit();
   assert.ok(Math.abs(weekType.px-Math.max(12,Math.min(width*.033,14)))<.02&&weekType.fits,'Week label keeps its original size and fits');
   await button.tap();
   assert.match(await label.innerText(),/^\p{L}+ \d{4}$/u);
   const monthType=await fontAndFit();
   assert.ok(Math.abs(monthType.px-Math.max(14,Math.min(width*.038,16)))<.02&&monthType.fits,'Month label keeps its original size and fits');
   assert.deepEqual(await button.boundingBox(),weekBox);
   await button.tap();
   assert.deepEqual(await button.boundingBox(),weekBox);
  }
  console.log(name+' responsive geometry passed at 320, 375, 390, 402, 430, 440px');
  await page.setViewportSize(originalViewport);
  await page.locator('#monthToggle').click();
  await page.waitForFunction(()=>document.getElementById('monthToggle').getAttribute('aria-expanded')==='true');
  await capture('month-compact');
  assert.equal(await page.locator('#monthScroll .month-day-label').count(),0);
  assert.equal(await page.locator('#monthScroll .month-panel').count(),1);
  const currentMonth=await page.locator('#monthScroll .month-panel').getAttribute('data-month');
  const swipeMonth=async(selector,dx,dy)=>page.evaluate(({selector,dx,dy})=>{
   const el=document.querySelector(selector);
   for(const [type,x,y] of [['touchstart',180,100],['touchmove',180+dx,100+dy],['touchend',180+dx,100+dy]]){
    const t={clientX:x,clientY:y,identifier:1,target:el};
    const e=new Event(type,{bubbles:true,cancelable:true});
    Object.defineProperties(e,{touches:{value:type==='touchend'?[]:[t]},changedTouches:{value:[t]}});
    el.dispatchEvent(e);
   }
  },{selector,dx,dy});
  const monthGap=()=>page.evaluate(()=>{
   const row=document.querySelector('#monthScroll .month-week-row:last-child').getBoundingClientRect();
   const heading=document.querySelector('.section-top').getBoundingClientRect();
   return heading.top-row.bottom;
  });
  assert.ok(await monthGap()<=40,'No reserved empty week below the month');
  await swipeMonth('#monthScroll',-100,4);
  assert.equal(await page.locator('#monthScroll .month-panel').count(),1);
  assert.notEqual(await page.locator('#monthScroll .month-panel').getAttribute('data-month'),currentMonth);
  assert.ok(await monthGap()<=40,'Month height follows its real number of weeks');
  await swipeMonth('#monthScroll',0,-100);
  await page.locator('#prev').click();
  assert.equal(await page.locator('#monthScroll .month-panel').getAttribute('data-month'),currentMonth);
  await page.locator('#monthScroll [data-date="'+day+'"]').tap();
  await page.emulateMedia({reducedMotion:'no-preference'});
  const dragMonth=async(selector,dx,dy)=>page.evaluate(async({selector,dx,dy})=>{
   const el=document.querySelector(selector),fire=(type,x,y)=>{
    const t={clientX:x,clientY:y,identifier:1,target:el};
    const e=new Event(type,{bubbles:true,cancelable:true});
    Object.defineProperties(e,{touches:{value:type==='touchend'?[]:[t]},changedTouches:{value:[t]}});
    el.dispatchEvent(e);return e.defaultPrevented;
   };
   fire('touchstart',180,100);const prevented=fire('touchmove',180+dx,100+dy);
   await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   const drawn=new DOMMatrix(getComputedStyle(el).transform).m41;
   const previewEl=document.querySelector('.month-swipe-preview'),preview=!!previewEl;
   const gap=preview?Math.round(Math.abs(previewEl.getBoundingClientRect().left-el.getBoundingClientRect().left)-el.clientWidth):null;
   fire('touchend',180+dx,100+dy);
   const outgoing=document.querySelector('.month-swipe-preview');
   const start=outgoing?.getAnimations().find(a=>a.id==='calendar-month-settle')?.effect.getKeyframes()[0].transform;
   return {prevented,drawn,preview,gap,outgoingStart:start?new DOMMatrix(start).m41:null};
  },{selector,dx,dy});
  const releaseMonth=await dragMonth('#monthScroll',-100,4);
  assert.deepEqual(releaseMonth,{prevented:true,drawn:-100,preview:true,gap:28,outgoingStart:-100});
  await page.waitForFunction(()=>!document.querySelector('.month-swipe-preview'));
  const nextMonth=await page.locator('#monthScroll .month-panel').getAttribute('data-month');
  assert.notEqual(nextMonth,currentMonth);
  await dragMonth('#monthScroll',-20,2);
  await page.waitForFunction(()=>!document.querySelector('.month-swipe-preview'));
  assert.equal(await page.locator('#monthScroll .month-panel').getAttribute('data-month'),nextMonth);
  await dragMonth('#monthScroll',100,4);
  await page.waitForFunction(()=>!document.querySelector('.month-swipe-preview'));
  assert.equal(await page.locator('#monthScroll .month-panel').getAttribute('data-month'),currentMonth);
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.locator('#monthScroll [data-date="'+day+'"]').tap();
  const expectedWeekday=dt=>', '+['воскресенье','понедельник','вторник','среда','четверг','пятница','суббота'][new Date(dt+'T12:00:00Z').getUTCDay()];
  assert.equal(await page.locator('#agendaWeekday').textContent(),expectedWeekday(day));
  const weekdayBox=await page.locator('#agendaWeekday').boundingBox(),dateBox=await page.locator('#dateTitle').boundingBox();
  assert.ok(weekdayBox.y>=dateBox.y-1&&weekdayBox.y+weekdayBox.height<=dateBox.y+dateBox.height+1);
  const dateTypography=await page.locator('#dateTitle').evaluate(el=>['dateLabel','agendaWeekday'].map(id=>{const s=getComputedStyle(document.getElementById(id));return [s.fontFamily,s.fontSize,s.fontWeight,s.color,s.letterSpacing,s.lineHeight]}));
  assert.deepEqual(dateTypography[0],dateTypography[1]);
  const countBox=await page.locator('#count').boundingBox();
  assert.ok(countBox&&countBox.x>=dateBox.x+dateBox.width);
  assert.ok(Math.abs((dateBox.y+dateBox.height/2)-(countBox.y+countBox.height/2))<=2);
  assert.equal(await page.locator('#count').evaluate(el=>getComputedStyle(el,'::before').content),'none');
  const nextDay=page.locator('#monthScroll .day.active').locator('xpath=following-sibling::button[1]');
  if(await nextDay.count()){
   const nextDate=await nextDay.getAttribute('data-date');
   await nextDay.tap();
   assert.equal(await page.locator('#agendaWeekday').textContent(),expectedWeekday(nextDate));
  }
  assert.equal(await page.locator('#monthScroll .month-panel').first().evaluate(el=>getComputedStyle(el).borderBottomWidth),'0px');
  assert.equal(await page.locator('#monthScroll .month-week-row').first().evaluate(el=>getComputedStyle(el).borderTopWidth),'1px');
  await page.locator('#viewToggle').click();
  assert.equal(await page.locator('#monthModes').evaluate(el=>getComputedStyle(el).animationName),'none');
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.waitForFunction(()=>matchMedia('(prefers-reduced-motion:no-preference)').matches);
  assert.equal(await page.locator('#monthModes').evaluate(el=>getComputedStyle(el).animationName),'polished-menu-enter');
  assert.equal(await page.locator('#monthModes').evaluate(el=>getComputedStyle(el).animationDuration),'0.24s');
  await page.emulateMedia({reducedMotion:'reduce'});
  const selectedBeforeViewSwitch=await page.locator('#monthScroll .day.active').getAttribute('data-date');
  await page.locator('#monthModes [data-mode="long"]').click();
  await page.locator('#monthOverview .overview-week').first().waitFor();
  assert.equal(await page.locator('#monthOverview .overview-week').count(),1);
  assert.equal(await page.locator('#monthToggle').getAttribute('aria-expanded'),'false');
  assert.equal(await page.locator('#monthOverview .day.active').getAttribute('data-date'),selectedBeforeViewSwitch);
  assert.equal(await page.locator('#monthOverview .detailed-month-panel').count(),0);
  assert.equal(await page.locator('#weekLabel').evaluate(el=>el.classList.contains('range-label')),true);
  assert.match(await page.locator('#weekLabel').innerText(),/\d.+[–—-].*\d/u);
  assert.match(await page.locator('#monthToggle').getAttribute('aria-label'),/Раскрыть календарь месяца/);
  const readGrid=()=>page.locator('#monthOverview .overview-week').evaluate(el=>({
   times:[...el.querySelectorAll('.overview-time')].map(t=>t.textContent),
   cells:[...el.querySelectorAll('.overview-cell')].map(c=>({
    height:c.offsetHeight,empty:c.matches(':empty'),background:getComputedStyle(c).backgroundColor,
    titles:[...c.querySelectorAll('.overview-pair')].map(b=>b.title)
   }))
  }));
  const fullGrid=await readGrid();
  const freeSlot=fullGrid.cells.find(c=>c.empty);
  assert.ok(freeSlot);
  await page.locator('#calendarSubjectToggle').click();
  await page.locator('.subject-chip:not([data-subject=""])').first().click();
  const filteredGrid=await readGrid();
  assert.deepEqual(filteredGrid.times,fullGrid.times);
  assert.deepEqual(filteredGrid.cells.map(c=>c.height),fullGrid.cells.map(c=>c.height));
  const cleared=filteredGrid.cells.filter((c,i)=>!fullGrid.cells[i].empty&&c.empty);
  assert.ok(cleared.length>0&&cleared.every(c=>c.background===freeSlot.background));
  const choices=page.locator('.subject-chip:not([data-subject=""])');
  await choices.nth(1).click();
  assert.equal(await page.locator('.subject-chip[aria-pressed=true]').count(),2);
  assert.deepEqual((await readGrid()).times,fullGrid.times);
  await choices.nth(1).click();
  assert.deepEqual(await readGrid(),filteredGrid);
  await page.locator('.subject-chip[data-subject=""]').click();
  await page.keyboard.press('Escape');
  assert.deepEqual(await readGrid(),fullGrid);
  const detailedWeekBox=await page.locator('#monthToggle').boundingBox();
  await page.locator('#monthToggle').click();
  assert.deepEqual(await page.locator('#monthToggle').boundingBox(),detailedWeekBox);
  assert.equal(await page.locator('#weekLabel').evaluate(el=>el.classList.contains('range-label')),false);
  assert.match(await page.locator('#weekLabel').innerText(),/^\p{L}+ \d{4}$/u);
  assert.match(await page.locator('#monthToggle').getAttribute('aria-label'),/Свернуть календарь месяца/);
  const expandedMonth=await page.locator('#monthOverview').evaluate(el=>{
   const style=getComputedStyle(el),bounds=el.getBoundingClientRect();
   const weeks=[...el.querySelectorAll('.overview-week')];
   return {maxHeight:style.maxHeight,overflow:style.overflowY,mask:style.maskImage,
    contentFits:el.scrollHeight<=el.clientHeight+1,
    lastWeekFits:weeks.at(-1).getBoundingClientRect().bottom<=bounds.bottom+1};
  });
  assert.equal(expandedMonth.maxHeight,'none');
  assert.equal(expandedMonth.overflow,'visible');
  assert.equal(expandedMonth.mask,'none');
  assert.ok(expandedMonth.contentFits&&expandedMonth.lastWeekFits,'All weeks expand within the page');
  await capture('month-detailed');
  assert.equal(await page.locator('#monthOverview .detailed-month-panel').count(),1);
  assert.equal(await page.locator('#monthOverview .day.active').getAttribute('data-date'),selectedBeforeViewSwitch);
  const widths=await page.locator('#monthOverview .month-weekday').evaluateAll(els=>els.map(e=>e.getBoundingClientRect().width));
  assert.ok(Math.max(...widths)-Math.min(...widths)<=1);
  const overviewDay=page.locator('#monthOverview .detailed-month-panel').first().locator('.day').first();
  const overviewDate=await overviewDay.getAttribute('data-date');
  await overviewDay.tap();
  assert.equal(await page.locator('#monthOverview .day.active').getAttribute('data-date'),overviewDate);
  assert.equal(await page.locator('#monthToggle').getAttribute('aria-expanded'),'true');
  assert.equal(await page.locator('#agendaWeekday').textContent(),expectedWeekday(overviewDate));
  assert.equal(await page.locator('#monthModes [data-mode="long"]').getAttribute('aria-pressed'),'true');
  assert.equal(await page.locator('#monthScroll').isVisible(),false);
  assert.ok(await page.locator('#monthOverview .overview-time').count()>0);
  assert.equal(await page.locator('#monthOverview .overview-week').evaluateAll(weeks=>weeks.some(w=>[...w.querySelectorAll('.overview-time')].some(t=>{let cell=t.nextElementSibling;for(let i=0;i<7&&cell;i++,cell=cell.nextElementSibling){if(cell.querySelector('.overview-pair'))return false}return true}))),false,'No entirely empty time rows');
  assert.ok(await page.locator('#monthOverview .overview-cell:empty').count()>0);
  assert.equal(await page.locator('#monthOverview .overview-pair small').count(),0);
  const pair=page.locator('#monthOverview .detailed-month-panel').first().locator('.overview-pair').first();
  await pair.click();
  assert.equal(await page.locator('.overview-dialog[open]').count(),0);
  assert.equal(await pair.evaluate(el=>el.tagName), 'DIV','Lesson tiles are static');
  const labels=await page.locator('#monthOverview .overview-pair-name').evaluateAll(nodes=>nodes.map(el=>({
   label:el.textContent,words:[...el.querySelectorAll('.overview-pair-word')].map(word=>word.textContent),
   full:el.closest('.overview-pair').getAttribute('title'),
   wordStyle:getComputedStyle(el.firstElementChild).whiteSpace,ellipsis:getComputedStyle(el.firstElementChild).textOverflow,
  })));
  assert.ok(labels.length>0&&labels.every(({label,words,full,wordStyle,ellipsis})=>
   label===words.join(' ')&&full&&wordStyle==='nowrap'&&ellipsis==='ellipsis'),'Keep title words intact and retain full lesson labels');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),true);
  assert.equal(await page.locator('#monthNext').isVisible(),false);
  const detailedMonth=await page.locator('#monthOverview .detailed-month-panel').getAttribute('data-month');
  const agendaBeforePaging=await page.locator('#dateTitle').innerText();
  const assertBrowsedWithoutSelecting=async()=>{
   assert.equal(await page.locator('#monthOverview .day.active').count(),0);
   assert.equal(await page.locator('#dateTitle').innerText(),agendaBeforePaging);
  };
  await page.locator('#next').tap();
  await assertBrowsedWithoutSelecting();
  await page.locator('#prev').tap();
  assert.equal(await page.locator('#monthOverview .day.active').getAttribute('data-date'),overviewDate);
  await swipeMonth('#monthOverview',-100,4);
  assert.equal(await page.locator('#monthOverview .detailed-month-panel').count(),1);
  assert.notEqual(await page.locator('#monthOverview .detailed-month-panel').getAttribute('data-month'),detailedMonth);
  await assertBrowsedWithoutSelecting();
  await swipeMonth('#monthOverview',100,4);
  assert.equal(await page.locator('#monthOverview .detailed-month-panel').getAttribute('data-month'),detailedMonth);
  await page.emulateMedia({reducedMotion:'no-preference'});
  const detailedRelease=await dragMonth('#monthOverview',-100,4);
  assert.deepEqual(detailedRelease,{prevented:true,drawn:-100,preview:true,gap:28,outgoingStart:-100});
  await page.waitForFunction(()=>!document.querySelector('.month-swipe-preview'));
  await dragMonth('#monthOverview',100,4);
  await page.waitForFunction(()=>!document.querySelector('.month-swipe-preview'));
  assert.equal(await page.locator('#monthOverview .detailed-month-panel').getAttribute('data-month'),detailedMonth);
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.locator('#monthOverview .day.active').press('PageDown');
  await assertBrowsedWithoutSelecting();
  assert.ok(await page.locator('#monthOverview .day:focus').isVisible(),'Keyboard paging focuses a visible date without selecting it');
  assert.equal(await page.locator('#monthPrev').isVisible(),false);
  await page.locator('#monthOverview .day:focus').press('PageUp');
  assert.equal(await page.locator('#monthOverview .day.active').getAttribute('data-date'),overviewDate);
  assert.equal(await page.locator('#monthModes [data-mode="long"]').getAttribute('aria-pressed'),'true');
  await page.locator('#monthToggle').click();
  assert.equal(await page.locator('#monthOverview .overview-week').count(),1);
  await page.locator('#next').click();
  assert.equal(await page.locator('#monthOverview .overview-week').count(),1);
  await page.locator('#monthToggle').click();
  assert.ok(await page.locator('#monthOverview .overview-week').count()>=4);
  const selectedBeforeCompact=await page.locator('#monthOverview .day.active').getAttribute('data-date');
  await page.locator('#viewToggle').click();
  await page.locator('#monthModes [data-mode="short"]').click();
  await page.locator('#days .day.active').waitFor();
  assert.equal(await page.locator('#days .day.active').getAttribute('data-date'),selectedBeforeCompact);
  assert.equal(await page.locator('#monthToggle').getAttribute('aria-expanded'),'false');
  assert.equal(await page.locator('#monthScroll').isVisible(),false);
  assert.equal(await page.locator('.status-bar-fill').count(),0,'Do not cover the calendar with a separate status-bar overlay');
  const filter=page.locator('#calendarSubjectToggle');
  const idleFilterColor=await filter.evaluate(el=>getComputedStyle(el).color);
  await filter.click();
  assert.equal(await filter.getAttribute('aria-expanded'),'true');
  assert.notEqual(await filter.evaluate(el=>getComputedStyle(el).color),idleFilterColor);
  assert.equal(await page.locator('.subject-chip').first().textContent(),'Все предметы');
  await page.locator('.subject-chip:not([data-subject=""])').first().click();
  await filter.click();
  await page.locator('#count .filter-reset').waitFor();
  assert.notEqual(await filter.evaluate(el=>getComputedStyle(el).color),idleFilterColor);
  await page.locator('#count .filter-reset').click();
  assert.equal(await filter.evaluate(el=>getComputedStyle(el).color),idleFilterColor);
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
  const gesture=async(selector,dx,dy,paint=false)=>page.evaluate(async({selector,dx,dy,paint})=>{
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
   if(paint)await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   const drawn=paint?new DOMMatrix(getComputedStyle(el).transform).m41:0;
   fire('touchend',x+dx,y+dy);
   if(!paint)return prevented;
   const outgoing=document.querySelector('.week-swipe-preview');
   const start=outgoing?.getAnimations().find(a=>a.id==='calendar-week-settle')?.effect.getKeyframes()[0].transform;
   return {prevented,drawn,outgoingStart:start?new DOMMatrix(start).m41:null};
  },{selector,dx,dy,paint});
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
   const release=await gesture('#days',-110,4,true);
   assert.equal(release.prevented,true);
   assert.equal(release.drawn,-110);
   assert.equal(release.outgoingStart,release.drawn,'Settling starts from the painted finger position');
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
  }catch(error){if(output)await capture('failure').catch(()=>{});throw error;}
  finally{await context.close();}
  const incomingContext=await browser.newContext({serviceWorkers:'block'});
  try{
   await incomingContext.addInitScript(()=>sessionStorage.setItem('ioz231:selectedDate','2026-12-01'));
   await incomingContext.route('**/schedule.json*',route=>route.fulfill({
    json:{...fixture,...incoming,checked_at:new Date().toISOString()}
   }));
   const incomingPage=await incomingContext.newPage();
   await incomingContext.addInitScript(()=>localStorage.setItem('mgpu:selectedGroup:v1','ИОЗ-231'));await incomingPage.goto(url);
   const badges=incomingPage.locator('#lessons a.change-badge');
   await badges.first().waitFor();
   assert.equal(await badges.count(),2);
   assert.deepEqual(await badges.locator('.change-label').allTextContents(),[
    'Смена аудитории: 3205 → 3304','Замена преподавателя: Доц. А.Ю. Челнокова → Доц. И.А. Нидерман'
   ]);
   for(const badge of await badges.all())assert.equal(await badge.getAttribute('href'),incoming.applied_change_links[0]);
   assert.equal(await incomingPage.locator('#reviewSection').isVisible(),false);
  }finally{await incomingContext.close()}
  const sourceContext=await browser.newContext({...devices['iPhone 13'],serviceWorkers:'block'});
  try{
   await sourceContext.addInitScript(()=>sessionStorage.setItem('ioz231:selectedDate','2026-12-01'));
   let sourceState={source_live:true,vk_ok:true,errors:[]};
   await sourceContext.route('**/schedule.json*',route=>route.fulfill({
    json:{...fixture,notices:[],checked_at:new Date().toISOString(),sources_checked_at:new Date().toISOString(),...sourceState}
   }));
   const sourcePage=await sourceContext.newPage();
   async function loadSourceState(){
    await sourceContext.addInitScript(()=>localStorage.setItem('mgpu:selectedGroup:v1','ИОЗ-231'));await sourcePage.goto(url);
    await sourcePage.locator('.lesson').first().waitFor();
   }
   const tableCheck=sourcePage.locator('#tableSource .source-check'),vkCheck=sourcePage.locator('#vkSource .source-check');
   await loadSourceState();
   assert.equal(await tableCheck.isVisible(),true);
   assert.equal(await vkCheck.isVisible(),true);
   assert.equal(await sourcePage.locator('#verification').isVisible(),false);
   const palette=await sourcePage.locator('#lessons').evaluate(el=>{
    const color=s=>getComputedStyle(el.querySelector(s)).color;
    return ['.time-start','.calendar-kind-lecture','.calendar-kind-practice'].map(color);
   });
   assert.deepEqual(palette,['rgb(185, 26, 53)','rgb(36, 91, 67)','rgb(140, 54, 45)']);
   // When the selected date differs from today, the return button has red text, never a pink fill.
   const todayStyle=await sourcePage.locator('#today').evaluate(el=>({
    canReturn:el.dataset.returnNeeded==='true',
    ink:getComputedStyle(el).color,
    fill:getComputedStyle(el,'::before').backgroundColor,
   }));
   if(todayStyle.canReturn)assert.deepEqual([todayStyle.ink,todayStyle.fill],['rgb(185, 26, 53)','rgb(255, 255, 255)']);


   assert.equal(await sourcePage.locator('footer .footer-links a').count(),2);
   sourceState={source_live:false,vk_ok:true,errors:['Источник Excel: offline']};
   await loadSourceState();
   await sourcePage.locator('#banner').getByText('Excel пока не удалось перепроверить').waitFor();
   assert.equal(await tableCheck.isVisible(),false);
   assert.equal(await vkCheck.isVisible(),true);
   await sourcePage.locator('#verification').getByText('Показана сохранённая таблица ИГН').waitFor();
   sourceState={source_live:true,vk_ok:false,errors:[]};
   await loadSourceState();
   await sourcePage.locator('#banner').getByText('Не удалось обновить изменения ВКонтакте').waitFor();
   assert.equal(await tableCheck.isVisible(),true);
   assert.equal(await vkCheck.isVisible(),false);
   await sourcePage.locator('#verification').getByText('Изменения ВКонтакте не проверены').waitFor();
  }finally{await sourceContext.close()}
  const nativeContext=await browser.newContext({...devices['iPhone 13'],serviceWorkers:'block'});
  try{
   await nativeContext.addInitScript(d=>{sessionStorage.setItem('ioz231:selectedDate',d);localStorage.setItem('mgpu:selectedGroup:v1','ИОЗ-231');localStorage.setItem('mgpu-install-opt-out-v1','1');localStorage.setItem('ioz231:subjectFilterCoachSeen:v1','1');},day);
   const p=await nativeContext.newPage();await p.goto(url);await p.locator('.lesson').first().waitFor();
   const mode=p.locator('#nativeViewPicker'),subject=p.locator('#nativeSubjectPicker');
   const nativeViewport=p.viewportSize();
   for(const viewport of [nativeViewport,{width:320,height:568},{width:844,height:390},nativeViewport]){
    await p.setViewportSize(viewport);
    // ResizeObserver must realign both transparent controls, even after rotation.
    for(const [picker,button] of [[mode,'#viewToggle'],[subject,'#calendarSubjectToggle']]){
     assert.equal(await picker.evaluate(el=>el.tagName),'SELECT');
     await p.waitForFunction(([id,selector])=>{const a=document.getElementById(id).getBoundingClientRect(),b=document.querySelector(selector).getBoundingClientRect();return Math.abs(a.x-b.x)<=1&&Math.abs(a.y-b.y)<=1&&Math.abs(a.width-b.width)<=1&&Math.abs(a.height-b.height)<=1},[await picker.getAttribute('id'),button]);
     const a=await picker.boundingBox(),b=await p.locator(button).boundingBox();
     assert.ok(a&&b&&a.width>=43.5&&a.height>=43.5,'Native picker covers its button');
     assert.equal(await picker.evaluate(el=>{const r=el.getBoundingClientRect();return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===el}),true);
    }
    const a=await mode.boundingBox(),b=await subject.boundingBox();
    assert.ok(a.x+a.width<=b.x+1,'Native pickers do not overlap');
   }
   await p.locator('#monthToggle').click();
   await p.locator('#monthScroll .month-panel').waitFor();
   await mode.selectOption('long');await p.locator('#monthOverview .overview-week').first().waitFor();
   assert.equal(await p.locator('#monthToggle').getAttribute('aria-expanded'),'false');
   assert.equal(await p.locator('#monthOverview .day.active').getAttribute('data-date'),day);
   await p.locator('#monthToggle').click();
   await p.locator('#monthOverview .detailed-month-panel').waitFor();
   assert.equal(await p.locator('#monthOverview .day.active').getAttribute('data-date'),day);
   await mode.selectOption('short');await p.locator('#days .day.active').waitFor();
   assert.equal(await subject.evaluate(el=>el.multiple),false);
   const options=subject.locator('option');
   const first=await options.nth(1).getAttribute('value');
   const second=await options.nth(2).getAttribute('value');
   const checked=()=>subject.evaluate(el=>Array.from(el.options).filter(o=>o.text.startsWith('✓ ')).map(o=>o.value));
   await subject.selectOption(first);
   assert.deepEqual(await checked(),[first]);
   await subject.selectOption(second);
   assert.deepEqual(await checked(),[first,second]);
   await p.locator('#count .filter-reset').waitFor();
   assert.equal(await subject.evaluate(el=>el.selectedIndex),-1);
   await subject.selectOption(second);
   assert.deepEqual(await checked(),[first]);
   await subject.selectOption(first);
   assert.deepEqual(await checked(),[]);
   assert.equal(await subject.evaluate(el=>el.selectedIndex),0);
   await subject.selectOption(second);
   await subject.selectOption(first);
   await subject.selectOption('');
   assert.deepEqual(await checked(),[]);
   assert.equal(await p.locator('#count .filter-reset').count(),0);
   assert.equal(await p.locator('#days .day.active').getAttribute('data-date'),day);
   assert.equal(await p.locator('#monthModes').isVisible(),false);
   assert.equal(await p.locator('#calendarSubjectStrip').getAttribute('data-open'),'false');
  }finally{await nativeContext.close()}
  console.log(name+' browser smoke passed');
 }finally{await browser.close()}
}

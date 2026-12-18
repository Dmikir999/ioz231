import { chromium, webkit } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const fixture=JSON.parse(fs.readFileSync(new URL('../docs/schedule.json',import.meta.url),'utf8'));
const groups=['ИОЗ-231','ИОЗ-232','ИЯЗ-231'];
const slugs=['schedule.json','schedules/ioz232.json','schedules/iyaz231.json'];
const url='http://127.0.0.1:8000/';
const requested=process.env.BROWSER_ENGINE;
const real=process.env.REAL_GROUPS==='1';
const snapshots=real?slugs.map(path=>JSON.parse(fs.readFileSync(new URL('../docs/'+path,import.meta.url),'utf8'))):[];
const capture=process.env.BROWSER_SCREENSHOTS;
if(capture)fs.mkdirSync(capture,{recursive:true});
for(const [name,engine] of [['chromium',chromium],['webkit',webkit]].filter(([n])=>!requested||requested===n)){
 const browser=await engine.launch();
 try{
 const ctx=await browser.newContext({viewport:{width:390,height:844},reducedMotion:'reduce',serviceWorkers:'block'});
 await ctx.addInitScript(()=>{localStorage.setItem('mgpu-install-opt-out-v1','1')});
 // Regression guard: the app must not request Yandex Metrika after its removal.
 const analyticsRequests=[],pushRequests=[];
 ctx.on('request',req=>{const u=new URL(req.url());if(u.hostname.endsWith('.workers.dev')||u.pathname.startsWith('/__isolated_push'))pushRequests.push(req.url())});
 ctx.on('request',req=>{if(/(^|\.)mc\.yandex\.(ru|com)$/i.test(new URL(req.url()).hostname))analyticsRequests.push(req.url())});
 const page=await ctx.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 let fail=false,offline=false;
 // Synthetic responses deliberately isolate frontend behavior from network and real-data tests.
 for(let i=0;i<groups.length;i++){
  const group=groups[i];
  await ctx.route('**/'+slugs[i]+'?*',route=>{
   if(offline||fail&&i===2)return route.fulfill({status:503,body:'unavailable'});
   const data=real?snapshots[i]:{...fixture,group,entries:fixture.entries.map(e=>({...e,group,subject:group+' '+e.subject}))};
   return route.fulfill({json:data});
  });
 }
 await page.goto(url);
 const dialog=page.locator('#groupPicker');await dialog.waitFor({state:'visible'});
 const assertOpeningFocus=async()=>{
  assert.equal(await page.evaluate(()=>document.activeElement?.id),'groupPickerTitle');
  assert.equal(await page.locator('#groupPickerTitle').evaluate(el=>getComputedStyle(el).outlineStyle),'none');
  assert.equal(await page.locator('#groupBack').evaluate(el=>getComputedStyle(el).outlineStyle),'none');
 };
 await assertOpeningFocus();
 assert.equal(await page.locator('#groupList [data-bell]:visible').count(),3);
 assert.equal(await page.locator('#groupList .group-row > button[data-group]').count(),3);
 assert.equal(await page.locator('#groupBack').isVisible(),false);
 assert.equal(await page.locator('.group-selected-label').count(),0);
 if(capture)await page.screenshot({path:capture+'/'+name+'-group-picker.png',animations:'disabled'});
 for(const width of [320,360,390,430,768,1024,1440]){
  await page.setViewportSize({width,height:844});
  const dims=await dialog.evaluate(el=>({scroll:el.scrollWidth,width:el.clientWidth,buttons:[...el.querySelectorAll('#groupList button')].map(b=>b.getBoundingClientRect().height)}));
  assert.ok(dims.scroll<=dims.width+1,'Group dialog overflow at '+width);
  assert.ok(dims.buttons.every(h=>h>=44));
 }
 await page.setViewportSize({width:390,height:844});
 await page.locator('#groupSearch').click();
 assert.equal(await page.evaluate(()=>document.activeElement?.id),'groupSearch');
 assert.equal(await page.locator('#groupSearch').evaluate(el=>getComputedStyle(el).outlineStyle),'none');
 await page.locator('#groupSearch').fill('не существует');
 assert.equal(await page.locator('#groupList button[data-group]').count(),0);
 assert.match(await page.locator('#groupStatus').textContent(),/не найдена/);
 await page.locator('#groupSearch').fill('232');
 assert.equal(await page.locator('#groupSearch').evaluate(el=>getComputedStyle(el).outlineStyle),'none');
 assert.equal(await page.locator('#groupList button[data-group]').count(),1);
 await page.locator('#groupList button[data-group]').click();await dialog.waitFor({state:'hidden'});
 assert.equal(await page.locator('#activeGroup').textContent(),groups[1]);
 assert.equal(await page.evaluate(()=>localStorage.getItem('mgpu:selectedGroup:v1')),groups[1]);
 const hint=page.locator('#subjectHint');
 assert.equal(await hint.isVisible(),false);
 await page.locator('#groupToggle').click();
 await dialog.waitFor({state:'visible'});
 assert.deepEqual(await page.locator('#groupList [data-bell]:visible').evaluateAll(nodes=>nodes.map(b=>b.dataset.bell)),groups);
 const selected=page.locator('#groupList [aria-current=true]');
 assert.equal(await selected.getAttribute('data-group'),groups[1]);
 assert.equal(await selected.locator('.group-selected-label').textContent(),'Выбрано');
 assert.equal(await selected.locator('svg').count(),0);
 assert.equal(await page.locator('#groupList button[data-group]:not([aria-current=true]) svg').count(),2);
 await assertOpeningFocus();
 // A keyboard user still gets an explicit focus indicator on interactive controls.
 await page.keyboard.press(name==='webkit'&&process.platform==='darwin'?'Alt+Shift+Tab':'Shift+Tab');
 assert.equal(await page.evaluate(()=>document.activeElement?.id),'groupBack');
 assert.notEqual(await page.locator('#groupBack').evaluate(el=>getComputedStyle(el).outlineStyle),'none');
 await page.mouse.move(300,500);
 await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
 await page.waitForFunction(()=>document.activeElement?.id==='groupToggle');
 const focus=await page.locator('#groupToggle').evaluate(el=>{
  const style=getComputedStyle(el);
  return {background:style.backgroundColor,outline:style.outlineStyle};
 });
 assert.equal(focus.background,'rgb(255, 255, 255)');
 assert.notEqual(focus.outline,'none');
 await page.locator('#groupToggle').click();
 fail=true;await page.locator('#groupList button[data-group]').nth(2).click();
 await page.waitForFunction(()=>document.querySelector('#groupStatus').textContent.includes('недоступно'));
 assert.equal(await page.locator('#activeGroup').textContent(),groups[1]);
 assert.equal(await page.evaluate(()=>localStorage.getItem('mgpu:selectedGroup:v1')),groups[1]);
 fail=false;await page.locator('#groupList button[data-group]').nth(2).click();await dialog.waitFor({state:'hidden'});
 assert.equal(await page.locator('#activeGroup').textContent(),groups[2]);
 assert.equal(await hint.isVisible(),false);
 await page.reload();
 await hint.waitFor({state:'visible',timeout:5000});
 await page.locator('#subjectHintDismiss').click();
 await hint.waitFor({state:'hidden'});
 await page.reload();await page.waitForFunction(()=>document.querySelector('#activeGroup').textContent==='ИЯЗ-231');
 assert.equal(await dialog.isVisible(),false);
 await page.waitForSelector('#calendarSubjectList > *',{state:'attached'});
 assert.equal(await hint.isVisible(),false);
 await page.locator('#groupToggle').click();await page.locator('#groupList button[data-group]').first().click();await dialog.waitFor({state:'hidden'});
 assert.equal(await page.locator('#activeGroup').textContent(),groups[0]);
 // Cached switching must succeed when the source becomes unavailable.
 offline=true;await page.locator('#groupToggle').click();await page.locator('#groupList button[data-group]').nth(1).click();await dialog.waitFor({state:'hidden'});
 assert.equal(await page.locator('#activeGroup').textContent(),groups[1]);
 assert.match(await page.locator('#banner').textContent(),/последняя сохранённая версия/);
 assert.equal(await page.evaluate(()=>localStorage.getItem('mgpu:selectedGroup:v1')),groups[1]);
 if(capture)await page.screenshot({path:capture+'/'+name+'-cached-group.png',animations:'disabled'});
 // Desktop popover geometry must stay anchored across live window resizes.
 const desktopWidths=[851,1024,1280,1440,1920,2560];
 await page.setViewportSize({width:desktopWidths[0],height:900});
 await page.locator('#calendarSubjectToggle').click();
 const assertDesktopFilter=async(width)=>{
  const g=await page.evaluate(()=>{
   const button=document.querySelector('#calendarSubjectToggle').getBoundingClientRect();
   const menu=document.querySelector('#calendarSubjectStrip').getBoundingClientRect();
   return {gap:menu.top-button.bottom,offset:menu.right-button.right,left:menu.left,right:menu.right,viewport:document.documentElement.clientWidth};
  });
  assert.ok(Math.abs(g.gap-6)<=1,name+' filter vertical anchor at '+width+': '+JSON.stringify(g));
  assert.ok(Math.abs(g.offset)<=1,name+' filter right edge at '+width+': '+JSON.stringify(g));
  assert.ok(g.left>=0&&g.right<=g.viewport+1,name+' filter inside viewport at '+width);
 };
 for(const width of desktopWidths){
  await page.setViewportSize({width,height:900});
  await assertDesktopFilter(width);
 }
 await page.keyboard.press('Escape');
 assert.equal(await page.locator('#calendarSubjectStrip').getAttribute('data-open'),'false');
 // The return arrow must overlay the original group button, not the form.
 await page.locator('#groupToggle').click();
 await dialog.waitFor({state:'visible'});
 for(const width of desktopWidths){
  await page.setViewportSize({width,height:900});
  const g=await page.evaluate(()=>{
   const toggle=document.querySelector('#groupToggle').getBoundingClientRect();
   const back=document.querySelector('#groupBack').getBoundingClientRect();
   const search=document.querySelector('.group-search').getBoundingClientRect();
   return {dx:back.left-toggle.left,dy:back.top-toggle.top,dw:back.width-toggle.width,dh:back.height-toggle.height,formWidth:search.width,center:search.left+search.width/2,viewport:document.documentElement.clientWidth};
  });
  for(const key of ['dx','dy','dw','dh'])assert.ok(Math.abs(g[key])<=1,name+' return alignment '+key+' at '+width+': '+JSON.stringify(g));
  assert.ok(Math.abs(g.formWidth-492)<=1,name+' form width at '+width);
  assert.ok(Math.abs(g.center-g.viewport/2)<=1,name+' form center at '+width);
 }
 if(capture)await page.screenshot({path:capture+'/'+name+'-desktop-group.png',animations:'disabled'});
 await page.locator('#groupBack').click();await dialog.waitFor({state:'hidden'});
 console.log(name+' desktop filter and return alignment passed at '+desktopWidths.join(', '));
 assert.deepEqual(pushRequests,[],'Local preview must not contact the push API');
 assert.deepEqual(analyticsRequests,[],'Yandex Metrika must not be loaded');
 assert.deepEqual(errors,[]);
 console.log(name+' group switching passed ('+(real?'real':'synthetic')+' snapshots)');
 await ctx.close();
 }finally{await browser.close()}
}

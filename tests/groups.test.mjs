import test from 'node:test';
import assert from 'node:assert/strict';
import {GROUPS,readGroup,saveGroup,matchingGroups} from '../docs/assets/groups.mjs';
import {usableSchedule} from '../docs/assets/data.mjs';
import {createScheduleLoader} from '../docs/assets/schedule-loader.mjs';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
const original=JSON.parse(fs.readFileSync(new URL('../docs/schedule.json',import.meta.url),'utf8'));
function snapshot(group){return {...original,group,entries:original.entries.map(e=>({...e,group}))}}
test('group validation rejects mixed snapshots',()=>{
 for(const {id} of GROUPS){assert.ok(usableSchedule(snapshot(id),id));for(const {id:other} of GROUPS)if(other!==id)assert.equal(usableSchedule(snapshot(id),other),false)}
 assert.equal(usableSchedule({...snapshot('ИОЗ-232'),entries:original.entries},'ИОЗ-232'),false);
});
test('storage and search',()=>{
 const values=new Map(),storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
 assert.equal(readGroup(storage),null);assert.equal(saveGroup('unknown',storage),false);
 assert.equal(saveGroup('ИЯЗ-231',storage),true);assert.equal(readGroup(storage),'ИЯЗ-231');
 assert.deepEqual(matchingGroups('иоз 232').map(g=>g.id),['ИОЗ-232']);assert.equal(matchingGroups('231').length,2);
});
test('obsolete response cannot replace another group',async()=>{
 let group='ИОЗ-231',value=null,error=false,resolveOld;
 const view={start(){},updated(){return ()=>{}},failed(){},finish(){}};
 const loader=createScheduleLoader({view,getGroup:()=>group,getSchedule:()=>value,setSchedule:v=>value=v,getRefreshError:()=>error,setRefreshError:v=>error=v,request:id=>id==='ИОЗ-231'?new Promise(r=>resolveOld=r):Promise.resolve(snapshot(id))});
 const old=loader.load();loader.invalidate();group='ИОЗ-232';assert.equal(await loader.load(),true);
 resolveOld(snapshot('ИОЗ-231'));assert.equal(await old,false);assert.equal(value.group,'ИОЗ-232');assert.equal(error,false);
});

test('frontend and backend group registries match',()=>{
 const backend=JSON.parse(execFileSync('python3',['-c','import json;from scripts.group_context import GROUP_SPECS;print(json.dumps(GROUP_SPECS))'],{encoding:'utf8'}));
 assert.deepEqual(GROUPS.map(g=>({id:g.id,path:g.path})),Object.entries(backend).map(([id,spec])=>({id,path:id==='ИОЗ-231'?'./schedule.json':'./schedules/'+spec.slug+'.json'})));
});

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {GROUPS} from '../docs/assets/groups.mjs';
import {usableSchedule} from '../docs/assets/data.mjs';
for (const group of GROUPS) test('Real snapshot contract: '+group.id,()=>{
 const path=new URL('../docs/'+group.path.slice(2),import.meta.url);
 const data=JSON.parse(fs.readFileSync(path,'utf8'));
 assert.ok(usableSchedule(data,group.id),'Snapshot rejected by actual frontend');
 assert.ok(data.entries.length>=40);
 assert.ok(data.entries.every(e=>e.group===group.id));
 assert.ok(data.source&&data.vk);
});

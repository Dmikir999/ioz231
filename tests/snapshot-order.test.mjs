import {test} from 'node:test';
import assert from 'node:assert/strict';
import {isOlderSchedule,sameSchedule} from '../docs/assets/data.mjs';
test('older authoritative timestamp is rejected',()=>{
 const old={checked_at:'2025-01-01T10:00:00Z'},next={checked_at:'2025-01-01T11:00:00Z'};
 assert.equal(isOlderSchedule(old,next),true);
 assert.equal(isOlderSchedule(next,old),false);
 assert.equal(isOlderSchedule(next,next),false);
});
test('legacy snapshots are not ordered by missing timestamps',()=>{
 assert.equal(isOlderSchedule({}, {checked_at:'2025-01-01T10:00:00Z'}),false);
});
test('identical snapshots need no render',()=>{
 assert.equal(sameSchedule({entries:[1]},{entries:[1]}),true);
 assert.equal(sameSchedule({entries:[1]},{entries:[2]}),false);
});

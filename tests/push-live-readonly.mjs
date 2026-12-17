// No real device, subscription, send or admin credentials.
import assert from 'node:assert/strict';
import {randomBytes} from 'node:crypto';
const base='https://mgpu-notify.mgpu-ioz231-dmikir999.workers.dev';
const origin='https://dmikir999.github.io';
async function request(path,init={}){
 const response=await fetch(base+path,{...init,redirect:'error',cache:'no-store',signal:AbortSignal.timeout(12000),
  headers:{Origin:origin,...init.headers}});
 assert.equal(response.status,200,path+' HTTP status');
 assert.equal(response.headers.get('access-control-allow-origin'),origin,path+' CORS');
 return response;
}
const config=await (await request('/config')).json();
assert.equal(config.protocol,2,'production protocol');
assert.equal(config.mode,'live','production mode');
assert.ok(typeof config.key==='string'&&/^[A-Za-z0-9_-]{87}$/.test(config.key),'public key format');
console.log('Production config: live, protocol 2, key format and CORS valid');
await request('/status',{method:'OPTIONS',headers:{'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'}});
const owner=randomBytes(32).toString('base64url');
const state=await (await request('/status',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({owner})})).json();
assert.equal(state.seq,0);assert.deepEqual(state.groups,[]);assert.ok(state.id==null);
console.log('Production status: read-only D1 query and CORS valid; no subscription created');

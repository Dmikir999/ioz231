import test from 'node:test';
import assert from 'node:assert/strict';
import {createHandler} from '../push/pilot-proxy.mjs';
const env={PILOT_PROXY_ENABLED:'1',PILOT_ORIGIN:'https://pilot.example.org',PILOT_UPSTREAM:'https://isolated-test.example.workers.dev'};
const owner='a'.repeat(43);
const request=(action='config',httpMethod='GET',more={})=>({httpMethod,headers:{Origin:env.PILOT_ORIGIN,'Content-Type':'application/json'},queryStringParameters:{action},body:JSON.stringify({owner}),...more});
const mock=()=>Response.json({protocol:2,mode:'pilot'});
test('disabled and production destinations are rejected before transport',async()=>{
 for(const bad of [{},{...env,PILOT_ORIGIN:'https://dmikir999.github.io'},{...env,PILOT_UPSTREAM:'https://mgpu-notify.mgpu-ioz231-dmikir999.workers.dev'},{...env,PILOT_UPSTREAM:'https://other.example.org'}]){
  assert.equal((await createHandler(bad,()=>assert.fail('unexpected transport'))(request())).statusCode,503);
 }
});
test('only allowlisted route and method, exact origin, no extra query',async()=>{
 const handle=createHandler(env,()=>assert.fail('unexpected transport'));
 for(const [req,status] of [[request('poll'),404],[request('metrics'),404],[request('test','POST'),404],
  [request('config','POST'),405],[request('config','GET',{headers:{Origin:'https://wrong.example'}}),403],
  [request('config','GET',{queryStringParameters:{action:'config',target:'https://example.com'}}),404],
  [request('sync','POST',{body:'x'.repeat(4097)}),400],[request('sync','POST',{body:'{}'}),400]]){
  assert.equal((await handle(req)).statusCode,status);
 }
 assert.equal((await handle(request('sync','OPTIONS'))).statusCode,204);
});
test('POST forwards only expected headers and exact configured upstream',async()=>{
 const handle=createHandler(env,(url,o)=>{
  assert.equal(url.href,env.PILOT_UPSTREAM+'/sync');
  assert.equal(o.redirect,'manual');assert.deepEqual(o.headers,{Origin:env.PILOT_ORIGIN,'Content-Type':'application/json'});
  assert.deepEqual(JSON.parse(o.body),{owner});return Response.json({seq:1});
 });
 const r=await handle(request('sync','POST',{headers:{Origin:env.PILOT_ORIGIN,'Content-Type':'application/json',Authorization:'secret',Cookie:'session'}}));
 assert.equal(r.statusCode,200);assert.deepEqual(JSON.parse(r.body),{seq:1});
});
test('upstream failure and redirect fail closed, status JSON is preserved',async()=>{
 for(const [transport,status] of [[()=>{throw Error('offline')},503],
  [()=>new Response(null,{status:302,headers:{Location:'https://evil.example'}}),502],
  [()=>new Response('html',{headers:{'content-type':'text/html'}}),502],
  [()=>Response.json({data:'x'.repeat(17000)}),502],
  [()=>Response.json({error:'gone'},{status:410}),410],[mock,200]]){
  assert.equal((await createHandler(env,transport)(request())).statusCode,status);
 }
});

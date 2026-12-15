// EXPERIMENT ONLY: never deploy against production or log request bodies.
// Yandex Cloud Functions HTTP event adapter, with injectable transport for local tests.
const production='mgpu-notify.mgpu-ioz231-dmikir999.workers.dev';
const routes={config:'GET',status:'POST',sync:'POST',remove:'POST'};
function endpoint(value){
 const u=new URL(value);
 if(u.protocol!=='https:'||u.port||u.username||u.password||u.search||u.hash||u.pathname!=='/')throw Error('configuration');
 return u;
}
export function createHandler(env={},transport=fetch){
 let origin,upstream;
 try{
  origin=endpoint(env.PILOT_ORIGIN);
  upstream=endpoint(env.PILOT_UPSTREAM);
  if(env.PILOT_PROXY_ENABLED!=='1'||origin.hostname==='dmikir999.github.io'||
     upstream.hostname===production||!upstream.hostname.endsWith('.workers.dev')||
     upstream.origin===origin.origin)throw Error('configuration');
 }catch{return async()=>({statusCode:503,headers:{'Cache-Control':'no-store'},body:'{"error":"disabled"}',isBase64Encoded:false})}
 return async event=>{
  const h=new Headers(event.headers||{});
  const cors={'Cache-Control':'no-store','Content-Type':'application/json','X-Content-Type-Options':'nosniff',
    'Access-Control-Allow-Origin':origin.origin,'Access-Control-Allow-Methods':'GET,POST,OPTIONS',
    'Access-Control-Allow-Headers':'Content-Type',Vary:'Origin'};
  const reply=(statusCode,data)=>({statusCode,headers:cors,body:JSON.stringify(data),isBase64Encoded:false});
  if(h.get('origin')!==origin.origin)return reply(403,{error:'origin'});
  const action=event.queryStringParameters?.action;
  if(typeof action!=='string'||!Object.hasOwn(routes,action)||Object.keys(event.queryStringParameters).length!==1)
   return reply(404,{error:'route'});
  const method=event.httpMethod;
  if(method==='OPTIONS')return {...reply(204,{}),body:''};
  if(method!==routes[action])return reply(405,{error:'method'});
  let body;
  if(method==='POST'){
   if(h.get('content-type')!=='application/json'||event.isBase64Encoded||typeof event.body!=='string'||
      Buffer.byteLength(event.body)>4096)return reply(400,{error:'body'});
   try{
    const value=JSON.parse(event.body);
    if(!value||typeof value!=='object'||Array.isArray(value)||!/^[-_a-zA-Z0-9]{43}$/.test(value.owner))
     return reply(400,{error:'body'});
    body=JSON.stringify(value);
   }catch{return reply(400,{error:'body'})}
  }
  try{
   const r=await transport(new URL('/'+action,upstream),{method,redirect:'manual',signal:AbortSignal.timeout(8000),
    headers:{Origin:origin.origin,...(method==='POST'?{'Content-Type':'application/json'}:{})},...(body?{body}:{})});
   if(r.status>=300&&r.status<400)return reply(502,{error:'upstream'});
   if(!r.headers.get('content-type')?.toLowerCase().startsWith('application/json'))return reply(502,{error:'upstream'});
   const reader=r.body?.getReader();
   if(!reader)return reply(502,{error:'upstream'});
   let size=0;const chunks=[];
   for(;;){
    const {value,done}=await reader.read();if(done)break;
    size+=value.byteLength;if(size>16384){await reader.cancel();return reply(502,{error:'upstream'})}
    chunks.push(Buffer.from(value));
   }
   const data=JSON.parse(Buffer.concat(chunks).toString('utf8'));
   // Only the isolated Worker is trusted for status. Never follow a redirect or forward cookies.
   return reply(r.status,data);
  }catch{return reply(503,{error:'unavailable'})}
 };
}
export const handler=createHandler(process.env);

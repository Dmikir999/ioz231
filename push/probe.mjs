// Disabled until the repository owner supplies a dispatch-only credential.
export async function tick(env,now){
 if(env.PROBE_ENABLED!=='1'||!env.IMPORT_TOKEN||Math.floor(now/60000)%3)return;
 const res=await fetch('https://api.github.com/repos/Dmikir999/ioz231/actions/workflows/update.yml/dispatches',{
  method:'POST',redirect:'manual',signal:AbortSignal.timeout(9000),
  headers:{Authorization:'Bearer '+env.IMPORT_TOKEN,'User-Agent':'MGPU-schedule','Content-Type':'application/json'},
  body:JSON.stringify({ref:'main',inputs:{probe:'true'}})});
 await env.DB.prepare("INSERT OR REPLACE INTO monitor(name,val) VALUES('probe',?)").bind(JSON.stringify({at:now,status:res.status})).run();
 if(!res.ok)throw Error('dispatch');
}

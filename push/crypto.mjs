// RFC 8291 (one aes128gcm record), RFC 8292. No application credentials in URLs.
const subtle=crypto.subtle, utf=s=>new TextEncoder().encode(s);
export const b64=a=>btoa(String.fromCharCode(...new Uint8Array(a))).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
export const bytes=s=>Uint8Array.from(atob(s.replaceAll('-','+').replaceAll('_','/')),c=>c.charCodeAt(0));
const join=(...parts)=>new Uint8Array(parts.flatMap(p=>Array.from(new Uint8Array(p))));
export async function hash(text){return b64(await subtle.digest('SHA-256',utf(text)))}
const curve={name:'ECDH',namedCurve:'P-256'};
export function endpoint(value){
 const url=new URL(value);
 if(url.protocol!=='https:'||url.port||url.username||url.password||url.hash||url.search||value!==url.href||
    !/^[A-Za-z0-9_:.~/-]{12,1500}$/.test(url.pathname)||url.pathname.includes('//'))throw Error('endpoint');
 const {hostname:h,pathname:p}=url;
 if((h==='fcm.googleapis.com'&&/^\/(fcm\/send|wp)\//.test(p))||
    (h==='updates.push.services.mozilla.com'&&p.startsWith('/wpush/'))||
    (h==='web.push.apple.com'&&p.startsWith('/'))||
    (/^([a-z0-9-]+\.)?notify\.windows\.com$/.test(h)&&p.startsWith('/w/')))return url;
 throw Error('provider');
}
export async function subscription(input){
 const url=endpoint(input.endpoint),{auth,p256dh}=input.keys;
 if(!/^[\w-]{22}$/.test(auth)||!/^[\w-]{87}$/.test(p256dh)||bytes(p256dh)[0]!==4)throw Error('key');
 await subtle.importKey('raw',bytes(p256dh),curve,false,[]);
 return {endpoint:url.href,keys:{auth,p256dh}};
}
async function derive(secret,salt,info,size){
 const key=await subtle.importKey('raw',secret,'HKDF',false,['deriveBits']);
 return subtle.deriveBits({name:'HKDF',hash:'SHA-256',salt,info},key,size*8);
}
export async function seal(keys,payload){
 const plain=utf(JSON.stringify(payload));
 if(plain.length>3600)throw Error('length');
 const client=bytes(keys.p256dh),peer=await subtle.importKey('raw',client,curve,false,[]);
 const pair=await subtle.generateKey(curve,true,['deriveBits']);
 const server=await subtle.exportKey('raw',pair.publicKey);
 const secret=await subtle.deriveBits({name:'ECDH',public:peer},pair.privateKey,256);
 const ikm=await derive(secret,bytes(keys.auth),join(utf('WebPush: info\0'),client,server),32);
 const salt=crypto.getRandomValues(new Uint8Array(16));
 const cek=await derive(ikm,salt,utf('Content-Encoding: aes128gcm\0'),16);
 const iv=await derive(ikm,salt,utf('Content-Encoding: nonce\0'),12);
 const key=await subtle.importKey('raw',cek,'AES-GCM',false,['encrypt']);
 const data=await subtle.encrypt({name:'AES-GCM',iv},key,join(plain,[2]));
 return join(salt,[0,0,16,0,65],server,data);
}
export async function send(env,sub,packet,ttl,transport=fetch){
 const url=endpoint(sub.endpoint);
 const key=await subtle.importKey('jwk',JSON.parse(env.VAPID),{name:'ECDSA',namedCurve:'P-256'},false,['sign']);
 const token=b64(utf('{"typ":"JWT","alg":"ES256"}'))+'.'+b64(utf(JSON.stringify({
  aud:url.origin,exp:Math.floor(Date.now()/1000)+3600,sub:'https://dmikir999.github.io/ioz231/'
 })));
 const sig=b64(await subtle.sign({name:'ECDSA',hash:'SHA-256'},key,utf(token)));
 const res=await transport(url.href,{method:'POST',redirect:'manual',signal:AbortSignal.timeout(9000),
  headers:{Authorization:'vapid t='+token+'.'+sig+', k='+env.PUBLIC_KEY,
   'Content-Type':'application/octet-stream','Content-Encoding':'aes128gcm',
   TTL:String(Math.min(86400,Math.max(0,Math.floor(ttl)))),Urgency:packet.urgent?'high':'normal',
   // Apple rejected the optional collapse topic with BadWebPushTopic.
   // Keep the notification tag inside the encrypted payload for local deduplication.
   ...(url.hostname==='web.push.apple.com'?{}:{Topic:packet.tag.slice(0,32)})},
  body:await seal(sub.keys,packet)});
 await res.body?.cancel();
 return {status:res.status,retry:res.headers.get('Retry-After')};
}

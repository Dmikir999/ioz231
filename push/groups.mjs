import {hash,subscription} from './crypto.mjs';
import {paths} from './events.mjs';

// A tombstone survives the last unsubscribe so late requests cannot resurrect it.
// The random token limits every statement in this D1 batch to the winning write.
export async function syncGroups(env,owner,data,reply){
 const {groups,seq,reset=[]}=data;
 if(!Array.isArray(reset)||reset.length>paths.size||reset.some(g=>!paths.has(g)))return reply(400);
 if(!Array.isArray(groups)||groups.length>paths.size||new Set(groups).size!==groups.length||
    groups.some(g=>!paths.has(g))||!Number.isSafeInteger(seq)||seq<1)return reply(400);
 const now=Date.now(),token=crypto.randomUUID();
 const stmt=(q,...args)=>env.DB.prepare(q).bind(...args);
 const guard='EXISTS(SELECT 1 FROM push_versions WHERE owner=? AND token=?)';
 const guarded=(q,...args)=>stmt(q+' AND '+guard,...args,owner,token);
 const versionSQL=`INSERT INTO push_versions SELECT ?,?,?,? WHERE `;
 const versionEnd=` ON CONFLICT(owner) DO UPDATE SET seq=excluded.seq,token=excluded.token,updated=excluded.updated
  WHERE push_versions.seq<excluded.seq`;
 const liveGone="name=? AND substr(val,1,43)=? AND CAST(substr(val,45) AS INTEGER)>?";
 const batch=[];
 let id;

 if(groups.length){
  let sub;
  try{sub=await subscription(data.subscription)}catch{return reply(400)}
  id=await hash(sub.endpoint);
  // This guard is part of the same serialized D1 transaction as the subscription write.
  batch.push(stmt(versionSQL+'NOT EXISTS(SELECT 1 FROM monitor WHERE '+liveGone+')'+versionEnd,
   owner,seq,token,now,'gone:'+owner,id,now));
  batch.push(stmt(`INSERT INTO subs(id,owner,subscription,grp,since,renewed,pilot)
   SELECT ?,?,?,'@v2',?,?,? WHERE ${guard}
   ON CONFLICT(owner) DO UPDATE SET id=excluded.id,subscription=excluded.subscription,
   grp='@v2',renewed=excluded.renewed,pilot=excluded.pilot,quiet=0,reviews=0`,
   id,owner,JSON.stringify(sub),now,now,Number(env.MODE!=='live'),owner,token));
  batch.push(guarded(`DELETE FROM memberships WHERE owner=? AND grp NOT IN (${groups.map(()=>'?').join(',')})`,owner,...groups));
  // An offline off/on cycle must not inherit the previous eligibility window.
  for(const g of reset)if(groups.includes(g))batch.push(guarded('DELETE FROM memberships WHERE owner=? AND grp=?',owner,g));
  for(const g of groups)batch.push(stmt(`INSERT OR IGNORE INTO memberships SELECT ?,?,? WHERE ${guard}`,owner,g,now,owner,token));
 }else{
  batch.push(stmt(versionSQL+'1'+versionEnd,owner,seq,token,now));
  batch.push(guarded('DELETE FROM subs WHERE owner=?',owner));
 }
 const [write]=await env.DB.batch(batch);
 if(!write.meta.changes){
  if(id&&await stmt('SELECT 1 FROM monitor WHERE '+liveGone,'gone:'+owner,id,now).first())return reply(410);
  return reply(409);
 }
 return status(env,owner,reply);
}
export async function status(env,owner,reply){
 const {results}=await env.DB.prepare(`SELECT v.seq,s.id,s.pilot,s.renewed,m.grp,m.since,substr(g.val,1,43) AS gone
  FROM (SELECT ? AS owner) d LEFT JOIN push_versions v USING(owner)
  LEFT JOIN subs s USING(owner) LEFT JOIN memberships m ON m.owner=d.owner
  LEFT JOIN monitor g ON g.name='gone:'||d.owner AND CAST(substr(g.val,45) AS INTEGER)>?`).bind(owner,Date.now()).all();
 const {seq,id,pilot,renewed,gone}=results[0];
 return reply(200,{seq:seq||0,id,pilot,renewed,gone:gone||null,groups:results.map(r=>r.grp).filter(Boolean),since:Object.fromEntries(results.filter(r=>r.grp).map(r=>[r.grp,r.since]))});
}

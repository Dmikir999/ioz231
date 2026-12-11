export const DEFAULT_GROUP='ИОЗ-231';
export const GROUPS=Object.freeze([
 Object.freeze({id:DEFAULT_GROUP,path:'./schedule.json'}),
 Object.freeze({id:'ИОЗ-232',path:'./schedules/ioz232.json'}),
 Object.freeze({id:'ИЯЗ-231',path:'./schedules/iyaz231.json'})
]);
const key='mgpu:selectedGroup:v1';
export const groupInfo=id=>GROUPS.find(g=>g.id===id);
export function readGroup(storage){try{const id=(storage??localStorage).getItem(key);return groupInfo(id)?id:null}catch{return null}}
export function saveGroup(id,storage){if(!groupInfo(id))return false;try{(storage??localStorage).setItem(key,id);return true}catch{return false}}
export function matchingGroups(query){const normalize=s=>String(s).normalize('NFKC').toUpperCase().replace(/[O0]/g,'О').replace(/3(?=2\d{2}$)/g,'З').replace(/[\s_‐‑–—−-]/g,'');return GROUPS.filter(g=>normalize(g.id).includes(normalize(query)))}

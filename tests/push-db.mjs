import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
export function database(){
 const db=new DatabaseSync(':memory:');
 db.exec(readFileSync('push/schema.sql','utf8'));
 db.exec(readFileSync('push/002-groups.sql','utf8'));
 function prepare(q,args=[]){
  const stmt=db.prepare(q);
  return {bind:(...v)=>prepare(q,v),first:()=>stmt.get(...args),all:()=>({results:stmt.all(...args)}),run:()=>({meta:stmt.run(...args)})};
 }
 function batch(ss){
  db.exec('BEGIN');
  try{const rows=ss.map(s=>s.run());db.exec('COMMIT');return rows}
  catch(error){db.exec('ROLLBACK');throw error}
 }
 return {db,DB:{prepare,batch}};
}

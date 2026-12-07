import test from 'node:test';
import assert from 'node:assert/strict';
import {loadAllPages} from './pageLoader.js';

test('history loads every page regardless of page size and reuses the server time boundary',async()=>{
 const calls=[];
 const result=await loadAllPages('/api/admin/audit?action=review.saved',async path=>{
  const params=new URLSearchParams(path.split('?')[1]),page=Number(params.get('page'));calls.push(params);
  return {total:3,snapshot_before:'2026-12-07T12:00:00+00:00',items:[{id:String(page)}]};
 });
 assert.equal(result.items.length,3);assert.equal(calls.length,3);
 assert.equal(calls[0].get('before'),null);
 assert.equal(calls[1].get('before'),'2026-12-07T12:00:00+00:00');
 assert.ok(calls.every(params=>params.get('action')==='review.saved'));
});

test('history rejects incomplete, duplicated or changing pages rather than returning mixed data',async()=>{
 for(const second of [{items:[],total:2},{items:[{id:'one'}],total:2},{items:[{id:'two'}],total:3}]){
  let page=0;
  await assert.rejects(loadAllPages('/api/activity',async()=>++page===1?{items:[{id:'one'}],total:2}:second),/Results changed/);
 }
});

test('company and run changes between pages are rejected even when totals match',async()=>{
 for(const changed of [{focus_company:'B',run_ids:['old']},{focus_company:'A',run_ids:['new']}]){
  let page=0;
  await assert.rejects(loadAllPages('/api/transfers',async()=>++page===1?
   {items:[{id:'one'}],total:2,focus_company:'A',run_ids:['old']}:
   {items:[{id:'two'}],total:2,...changed}),/Results changed/);
 }
});

test('navigation cancels pagination before requesting more stale pages',async()=>{
 let current=true,calls=0;
 const result=await loadAllPages('/api/transfers',async()=>{calls++;current=false;return {items:[{id:'one'}],total:2};},{isCurrent:()=>current});
 assert.equal(result,null);assert.equal(calls,1);
});

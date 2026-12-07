import test from 'node:test';
import assert from 'node:assert/strict';
import {bankMonthValues} from './bankChartData.js';

test('bank month aggregation preserves weighted counts, missing buckets and empty banks',()=>{
 const banks=[{account:'2496'},{account:'8208'}],months=[{month:'2026-04'},{month:'2026-05'}];
 const series=[['rulesApplied'],['awaitingProcessing']];
 const entries=[
  {source:{account:2496,date:'2026-04-01'},bucket:'rulesApplied',weight:3},
  {source:{account:'2496',date:'2026-04-02'},bucket:'awaitingProcessing'},
  {source:{account:'8208',date:'2026-05-01'},bucket:'awaitingProcessing',weight:7},
  {source:{account:'8208'},bucket:'rulesApplied'},
 ];
 const result=bankMonthValues(entries,banks,months,series);
 assert.equal(result[0][0].total,4);
 assert.deepEqual(result[0][0].counts,{rulesApplied:3,awaitingProcessing:1});
 assert.equal(result[0][1].total,0);
 assert.deepEqual(result[1][1].counts,{rulesApplied:0,awaitingProcessing:7});
 assert.equal(result.flat().reduce((sum,value)=>sum+value.total,0),11);
});

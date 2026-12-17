import test from 'node:test';
import assert from 'node:assert/strict';
import {nearbyEntries,simpleCapturedTransfer} from './postingFlow.js';

test('short QBO confirmation is limited to unambiguous same-company captured transfers',()=>{
 const plan={status:'preview',operations:[{action:'create-missing',entity_type:'Transfer',evidence:{complete:true,candidates:[]}}],statement_dates:[{date:'2026-04-30',bank_reference:'pending:out-1'},{date:'2026-04-30',bank_reference:'pending:in-1'}]};
 assert.equal(simpleCapturedTransfer(plan,{}),true);
 assert.equal(simpleCapturedTransfer({...plan,operations:[{...plan.operations[0],evidence:{complete:true,candidates:[{qbo_id:'7'}]}}]},{}),false);
 assert.equal(simpleCapturedTransfer({...plan,statement_dates:[plan.statement_dates[0],{date:'2026-05-01',bank_reference:'pending:in-1'}]},{}),false);
 assert.equal(simpleCapturedTransfer({...plan,statement_dates:[plan.statement_dates[0],{date:'2026-04-30',bank_reference:''}]},{}),false);
 assert.equal(simpleCapturedTransfer(plan,{groupReconciliation:{}}),false);
});

test('only similar transfers outside the matching window can be confirmed as different',()=>{
 const operation={action:'create-missing',entity_type:'Transfer',evidence:{complete:true,candidates:[],nearby:[{qbo_id:'7'}]}};
 assert.deepEqual(nearbyEntries({operations:[operation]}),[{qbo_id:'7'}]);
 assert.deepEqual(nearbyEntries({operations:[{...operation,evidence:{...operation.evidence,candidates:[{qbo_id:'8'}]}}]}),[]);
 assert.deepEqual(nearbyEntries({operations:[{...operation,evidence:{...operation.evidence,complete:false}}]}),[]);
 assert.deepEqual(nearbyEntries({confirmation_hash:'saved',operations:[operation]}),[]);
 assert.deepEqual(nearbyEntries(null),[]);
 assert.deepEqual(nearbyEntries({operations:[{evidence:{complete:true,candidates:[]}}]}),[]);
});

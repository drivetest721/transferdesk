import test from 'node:test';
import assert from 'node:assert/strict';
import {simpleCapturedTransfer} from './postingFlow.js';

test('short QBO confirmation is limited to unambiguous same-company captured transfers',()=>{
 const plan={status:'preview',operations:[{action:'create-missing',entity_type:'Transfer',evidence:{complete:true,candidates:[]}}],statement_dates:[{date:'2026-04-30',bank_reference:'pending:out-1'},{date:'2026-04-30',bank_reference:'pending:in-1'}]};
 assert.equal(simpleCapturedTransfer(plan,{}),true);
 assert.equal(simpleCapturedTransfer({...plan,operations:[{...plan.operations[0],evidence:{complete:true,candidates:[{qbo_id:'7'}]}}]},{}),false);
 assert.equal(simpleCapturedTransfer({...plan,statement_dates:[plan.statement_dates[0],{date:'2026-05-01',bank_reference:'pending:in-1'}]},{}),false);
 assert.equal(simpleCapturedTransfer({...plan,statement_dates:[plan.statement_dates[0],{date:'2026-04-30',bank_reference:''}]},{}),false);
 assert.equal(simpleCapturedTransfer(plan,{groupReconciliation:{}}),false);
});

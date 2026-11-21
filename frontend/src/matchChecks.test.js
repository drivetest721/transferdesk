import test from 'node:test';
import assert from 'node:assert/strict';
import {matchChecks} from './matchChecks.js';
const meta={origin:'Raw',direction_basis:'Signed raw amount',ownership_verified:true,duplicate_count:1,currency:'USD',categorized_evidence:false};
const row={company:'A',account:'5354',amount:-200,date:'2026-06-10',description:'Transfer to CHECKING xxx5504',currency:'USD',
 otherCompany:'A',otherAccount:'5504',otherAmount:200,otherDate:'2026-06-10',otherDescription:'Transfer from CHECKING xxx5354',matchStatus:'matched',
 provenance:{source:{...meta,bank_references:['5504']},counterpart:{...meta,bank_references:['5354']}}};
const state=(checks,id)=>checks.find(check=>check.id===id).state;

test('all checks remain visible and alternative date rules are not false failures',()=>{
 const exact=matchChecks(row);
 assert.equal(exact.length,13);
 assert.equal(state(exact,'same-date'),'pass');
 assert.equal(state(exact,'date-window'),'na');
 assert.equal(state(exact,'references'),'pass');
 assert.equal(state(exact,'currency'),'pass');
 assert.equal(state(exact,'coding'),'na');
 const delayed=matchChecks({...row,otherDate:'2026-06-12'});
 assert.equal(state(delayed,'same-date'),'na');
 assert.equal(state(delayed,'date-window'),'pass');
 assert.equal(state(matchChecks({...row,otherDate:'2026-06-13'}),'date-window'),'fail');
});

test('missing counterparts and conflicting evidence cannot be presented as successful checks',()=>{
 const missing=matchChecks({...row,otherAmount:null,matchStatus:'unresolved'});
 assert.equal(state(missing,'amount'),'fail');assert.equal(state(missing,'identity'),'fail');
 const wrong=matchChecks({...row,otherAccount:'5471'});
 assert.equal(state(wrong,'references'),'fail');
 assert.equal(state(matchChecks({...row,approvalBlocked:true,exceptionCodes:['EXC-1']}),'exceptions'),'fail');
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {rawSelectionWarnings,sizeLabel} from './rawFileSelection.js';
const file={name:'raw.csv',size:100},bank={id:'bank-a',company_code:'NGASW',effective_active:true,account_type:'Bank'};
test('raw upload requires a selected source bank and one file per bank',()=>{
 assert(rawSelectionWarnings([file],[],null,'NGASW').some(x=>x.includes('Choose an active bank')));
 assert(rawSelectionWarnings([file,file],[],bank,'NGASW').some(x=>x.includes('one file')));
 assert(rawSelectionWarnings([file],[{file,bank_account_id:bank.id}],bank,'NGASW').some(x=>x.includes('already has a file')));
 assert(rawSelectionWarnings([file],[],bank,'OTHER').length);
 assert.deepEqual(rawSelectionWarnings([file],[],bank,'NGASW'),[]);
 assert.deepEqual(rawSelectionWarnings([file],[{file,bank_account_id:'bank-other'}],bank,'NGASW'),[]);
 assert(sizeLabel(100).includes('100 bytes'));
});

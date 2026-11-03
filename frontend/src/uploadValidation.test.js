import test from 'node:test';
import assert from 'node:assert/strict';
import {uploadWarnings,MAX_FILE_BYTES,MAX_BATCH_BYTES} from './uploadValidation.js';
test('upload checks reject empty, unsupported and oversized selections',()=>{
 assert.match(uploadWarnings([{name:'empty.csv',size:0}]).join(' '),/empty/);
 assert.match(uploadWarnings([{name:'program.exe',size:10}]).join(' '),/CSV/);
 assert.match(uploadWarnings([{name:'big.xlsx',size:MAX_FILE_BYTES+1}]).join(' '),/30 MB/);
 assert.deepEqual(uploadWarnings([{name:'safe.CSV',size:MAX_FILE_BYTES}]),[]);
});
test('total size and count include files already queued',()=>{
 assert.match(uploadWarnings([{name:'new.csv',size:1}],[{name:'existing.csv',size:MAX_BATCH_BYTES}]).join(' '),/150 MB/);
 assert.match(uploadWarnings([{name:'new.csv',size:1}],Array.from({length:200},()=>({name:'a.csv',size:1}))).join(' '),/200 files/);
});

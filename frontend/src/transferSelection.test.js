import test from 'node:test';
import assert from 'node:assert/strict';
import {transferSelectionShortcut,selectReadyRows} from './transferSelection.js';
test('selection shortcuts use physical keys and ignore conflicting modifiers and repeats',()=>{
 assert.equal(transferSelectionShortcut({ctrlKey:true,altKey:true,code:'KeyA'}),'all-ready');
 assert.equal(transferSelectionShortcut({ctrlKey:true,altKey:true,code:'KeyX'}),'focused-ready');
 assert.equal(transferSelectionShortcut({ctrlKey:true,altKey:true,shiftKey:true,code:'KeyA'}),null);
 assert.equal(transferSelectionShortcut({ctrlKey:true,altKey:true,repeat:true,code:'KeyA'}),null);
});
test('selection is bounded to ready IDs and never approves or selects a non-ready focus row',()=>{
 const ids=['a','b'];
 assert.deepEqual([...selectReadyRows(new Set(),ids)],ids);
 assert.deepEqual([...selectReadyRows(new Set(ids),ids)],[]);
 assert.deepEqual([...selectReadyRows(new Set(['a']),ids,'b')],ids);
 assert.deepEqual([...selectReadyRows(new Set(['a']),ids,'missing')],['a']);
});

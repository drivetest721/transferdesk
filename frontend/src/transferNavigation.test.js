import test from 'node:test';
import assert from 'node:assert/strict';
import {adjacentTransfer,revealTransferRow} from './transferNavigation.js';

test('arrow navigation follows visible sorted rows and stops at page boundaries',()=>{
 const rows=['c','a','b'].map(id=>({dataset:{transferId:id}}));
 assert.equal(adjacentTransfer(rows,'a',1),rows[2]);
 assert.equal(adjacentTransfer(rows,'a',-1),rows[0]);
 assert.equal(adjacentTransfer(rows,'b',1),null);
 assert.equal(adjacentTransfer(rows,'hidden',1),null);
});

test('revealing a pinned transfer scrolls its table without moving document focus viewport',()=>{
 const viewport={scrollTop:0,getBoundingClientRect:()=>({top:100,bottom:500})};
 let options;
 const row={closest:()=>viewport,focus:value=>{options=value;},getBoundingClientRect:()=>({top:480,bottom:550})};
 revealTransferRow(row);
 assert.equal(viewport.scrollTop,50);
 assert.deepEqual(options,{preventScroll:true});
 row.getBoundingClientRect=()=>({top:120,bottom:160});
 revealTransferRow(row);
 assert.equal(viewport.scrollTop,22);
});

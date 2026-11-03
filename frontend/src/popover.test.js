import test from 'node:test';
import assert from 'node:assert/strict';
import {focusWithoutScroll,revealOption,popoverPosition} from './popover.js';

test('focus restoration explicitly prevents browser scrolling',()=>{
 let options;focusWithoutScroll({focus:value=>{options=value;}});
 assert.deepEqual(options,{preventScroll:true});focusWithoutScroll(null);
});
test('keyboard navigation scrolls only the option viewport',()=>{
 const viewport={scrollTop:200,clientTop:1,clientHeight:200,getBoundingClientRect:()=>({top:100})};
 const option={getBoundingClientRect:()=>({top:350,bottom:394}),scrollIntoView:()=>assert.fail('Must not scroll page ancestors')};
 revealOption(viewport,option);assert.equal(viewport.scrollTop,293);
 revealOption(viewport,{getBoundingClientRect:()=>({top:80,bottom:124})});assert.equal(viewport.scrollTop,272);
 revealOption(viewport,{getBoundingClientRect:()=>({top:130,bottom:174})});assert.equal(viewport.scrollTop,272);
});
test('menus flip above near the viewport bottom and stay within mobile width',()=>{
 const position=popoverPosition({top:650,bottom:694,left:300,width:160},{width:390,height:740});
 assert.equal(position.position,'fixed');assert.equal(position.bottom,96);
 assert.equal(position.left,132);assert.equal(position.width,250);
 assert.ok(position.maxHeight<=340);
});
test('menus below their trigger leave a gap without increasing document height',()=>{
 const position=popoverPosition({top:100,bottom:144,left:20,width:280},{width:1200,height:900});
 assert.equal(position.top,150);assert.equal(position.width,280);
 assert.equal(position.maxHeight,340);assert.equal(position.bottom,undefined);
});

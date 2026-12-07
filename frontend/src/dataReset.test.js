import test from 'node:test';
import assert from 'node:assert/strict';
import {watchDataReset} from './dataReset.js';

test('open tabs invalidate once per reset, preserving the baseline through network errors',async()=>{
 const values=['old','old',Error('offline'),'new','new','newer'];let next,resets=0;
 const request=async()=>{const value=values.shift();if(value instanceof Error)throw value;return {reset_at:value};};
 const stop=watchDataReset({request,onReset:()=>resets++,isVisible:()=>true,setTimer:fn=>{next=fn;},clearTimer:()=>{}});
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(resets,0);
 for(let i=0;i<5;i++)await next();
 assert.equal(resets,2);
 stop();
});

test('unmounted pages ignore a reset response that arrives late',async()=>{
 let resolve,resets=0,scheduled=0;
 const stop=watchDataReset({request:()=>new Promise(r=>{resolve=r;}),onReset:()=>resets++,isVisible:()=>true,setTimer:()=>scheduled++,clearTimer:()=>{}});
 stop();resolve({reset_at:'new'});
 await new Promise(r=>setImmediate(r));
 assert.equal(resets,0);assert.equal(scheduled,0);
});

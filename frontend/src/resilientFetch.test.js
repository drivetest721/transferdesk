import test from 'node:test';
import assert from 'node:assert/strict';
import {resilientFetch} from './resilientFetch.js';
const reply=(status,headers={})=>({status,headers:new Headers(headers)});
const wait=async()=>{};

test('reads retry brief outages and a busy server, then succeed',async()=>{
 const replies=[()=>{throw new TypeError('offline');},()=>reply(503,{'Retry-After':'2'}),()=>reply(200)];let calls=0;
 const response=await resilientFetch('/x',{},{wait,fetcher:async()=>replies[calls++]()});
 assert.equal(response.status,200);assert.equal(calls,3);
});
test('permanent errors are not retried',async()=>{
 for(const status of [400,401,404,500,503]){let calls=0;const response=await resilientFetch('/x',{},{wait,fetcher:async()=>{calls++;return reply(status);}});assert.equal(response.status,status);assert.equal(calls,1);}
});
test('writes are never repeated',async()=>{
 let calls=0;await assert.rejects(resilientFetch('/x',{method:'POST'},{wait,fetcher:async()=>{calls++;throw new TypeError('offline');}}));assert.equal(calls,1);
});
test('a stuck read ends with a clear timeout',async()=>{
 const fetcher=(url,{signal})=>new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(signal.reason)));
 await assert.rejects(resilientFetch('/x',{},{wait,fetcher,timeout:5}),{code:'timeout'});
});
test('a cancelled read is not retried',async()=>{
 const controller=new AbortController();let calls=0;
 const fetcher=(url,{signal})=>{calls++;return new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(signal.reason)));};
 const pending=resilientFetch('/x',{signal:controller.signal},{wait,fetcher});controller.abort();await assert.rejects(pending);assert.equal(calls,1);
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveApiBase} from './apiOrigin.js';
test('API uses the frontend origin for local and LAN proxy connections',()=>{
 for(const hostname of ['localhost','127.0.0.1','192.168.21.18']){
  const origin=`http://${hostname}:5185`;
  assert.equal(resolveApiBase('',true,{origin}),origin);
 }
 assert.equal(resolveApiBase('/',true,{}),'');
 assert.equal(resolveApiBase('https://api.example.com/',true,{}),'https://api.example.com');
 assert.equal(resolveApiBase('',false,{origin:'https://desk.example.com'}),'https://desk.example.com');
});

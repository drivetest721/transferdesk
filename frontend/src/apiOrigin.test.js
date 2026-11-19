import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveApiBase} from './apiOrigin.js';
test('development API retains localhost versus 127.0.0.1 for session cookies',()=>{
 for(const hostname of ['localhost','127.0.0.1'])assert.equal(resolveApiBase('',true,{protocol:'http:',hostname}),`http://${hostname}:8000`);
 assert.equal(resolveApiBase('https://api.example.com/',true,{}),'https://api.example.com');
 assert.equal(resolveApiBase('',false,{origin:'https://desk.example.com'}),'https://desk.example.com');
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {columnHelp,controlHelp} from './help.js';

test('column explanations distinguish financial evidence, permissions and alert status',()=>{
 assert.match(columnHelp('Transfers','Evidence'),/not a guarantee/);
 assert.match(columnHelp('Team','Status'),/cannot sign in/);
 assert.match(columnHelp('Notifications','Status'),/read receipt/);
 assert.match(columnHelp('Email deliveries','Status'),/separate from/);
 assert.match(columnHelp('Intercompany accounts','Companies'),/Due from\/to/);
});
test('button help explains effects without promising a QBO post or an email send',()=>{
 const button=text=>({hasAttribute:()=>false,closest:()=>null,getAttribute:()=>null,classList:{contains:()=>false},matches:()=>false,textContent:text});
 assert.match(controlHelp(button('Preview HTML email')),/No email is sent/);
 assert.match(controlHelp(button('Mark reviewed')),/does not post to QBO/);
 assert.match(controlHelp(button('Change role')),/sessions are ended/);
});

test('text inputs and textareas never open automatic tooltips',()=>{for(const type of ['input','textarea'])assert.equal(controlHelp({matches:selector=>selector==='input,textarea',hasAttribute:()=>true,getAttribute:()=>type}),'');});

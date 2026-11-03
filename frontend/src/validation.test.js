import test from 'node:test';
import assert from 'node:assert/strict';
import {notificationValidation,apiErrorMessage} from './validation.js';

test('notification preview rejects missing or invalid details before making a request',()=>{
 const form={name:'',recipients:'',subject:'Transfer Desk'};
 assert.match(notificationValidation(form),/rule name/);
 assert.match(notificationValidation({...form,name:'Rule',recipients:' ; , '}),/at least one email/);
 assert.match(notificationValidation({...form,name:'Rule',recipients:'bad-address'}),/valid email/);
 assert.equal(notificationValidation({...form,name:'Rule',recipients:'one@example.com; two@example.com'}),'');
});
test('API validation errors become readable field messages',()=>{
 assert.equal(apiErrorMessage({detail:[{type:'string_too_short',loc:['body','name']},{type:'too_short',loc:['body','recipients']}]},'Failed'),'Name: this field is required. Recipients: this field is required.');
 assert.equal(apiErrorMessage({detail:'Refresh before saving'},'Failed'),'Refresh before saving');
});

import {test} from 'node:test';
import assert from 'node:assert/strict';
import {keyboardShortcut} from './keyboardShortcuts.js';
test('navigation shortcuts use physical number keys despite modified keyboard characters',()=>{
 const routes=['dashboard','import','transfers','activity','settings/profile','notifications','transactions','qbo','changelog'];
 routes.forEach((route,i)=>{
  for(const prefix of ['Digit','Numpad'])assert.equal(keyboardShortcut({ctrlKey:true,altKey:true,code:prefix+(i+1),key:'!'}),route);
 });
 assert.equal(keyboardShortcut({ctrlKey:true,altKey:true,code:'KeyK',key:'˚'}),'help');
 assert.equal(keyboardShortcut({ctrlKey:true,altKey:true,key:'3'}),'transfers');
 assert.equal(keyboardShortcut({ctrlKey:true,altKey:true,code:'Digit0'}),'workflow');
 for(const event of [{ctrlKey:true},{altKey:true},{ctrlKey:true,altKey:true,shiftKey:true},{ctrlKey:true,altKey:true,repeat:true}])assert.equal(keyboardShortcut({...event,code:'Digit1'}),null);
});

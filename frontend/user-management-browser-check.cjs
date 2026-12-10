// Requires a fresh disposable backend/static frontend on 8012 and isolated Chrome
// on 9223. Never use these synthetic credentials with a production database.
const assert=require('assert');
(async()=>{
 const target=(await(await fetch('http://127.0.0.1:9223/json')).json()).find(t=>t.type==='page');
 const ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise(r=>ws.addEventListener('open',r,{once:true}));let sequence=0;const tasks=new Map(),exceptions=[];
 ws.onmessage=e=>{const v=JSON.parse(e.data);if(v.id){const task=tasks.get(v.id);tasks.delete(v.id);v.error?task.reject(Error(v.error.message)):task.resolve(v.result);}if(v.method==='Runtime.exceptionThrown')exceptions.push(v.params.exceptionDetails.exception?.description||v.params.exceptionDetails.text);};
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence;tasks.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}));});
 const ev=async expression=>{const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const tick=ms=>new Promise(r=>setTimeout(r,ms));
 async function wait(expression){for(let n=0;n<180;n++){if(await ev(expression))return;await tick(100);}throw Error('Timeout '+expression);}
 async function fill(label,value){await ev(`(()=>{const root=document.querySelector('dialog[open]')||document;const l=[...root.querySelectorAll('label')].find(e=>e.textContent.trim().startsWith(${JSON.stringify(label)}));const input=l?.querySelector('input,textarea');if(!input)throw Error('Missing field');const proto=input.tagName==='TEXTAREA'?HTMLTextAreaElement:HTMLInputElement;Object.getOwnPropertyDescriptor(proto.prototype,'value').set.call(input,${JSON.stringify(value)});input.dispatchEvent(new Event('input',{bubbles:true}));})()`);}
 async function click(text){await ev(`(()=>{const root=document.querySelector('dialog[open]')||document;const b=[...root.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(text)}&&!b.disabled);if(!b)throw Error('Missing enabled button '+${JSON.stringify(text)});b.click();})()`);await tick(80);}
 async function rowAction(action){await ev(`(()=>{const row=[...document.querySelectorAll('tbody tr')].find(r=>r.textContent.includes('QA Member'));const b=[...row.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(action)});if(!b||b.disabled)throw Error('Missing row action');b.click();})()`);await wait("!!document.querySelector('dialog[open]')");}
 async function save(){await click('Save');await wait("!document.querySelector('dialog[open]')");}
 async function choose(label,value){await ev(`(()=>{const root=document.querySelector('dialog[open]')||document;const l=[...root.querySelectorAll('label')].find(e=>e.textContent.trim().startsWith(${JSON.stringify(label)}));l.querySelector('[role=combobox]').click();})()`);await wait("!!document.querySelector('[role=listbox]')");await ev(`[...document.querySelectorAll('[role=option]')].find(o=>o.dataset.value===${JSON.stringify(value)}).click()`);await tick(100);}
 await send('Runtime.enable');await send('Network.enable');await send('Page.navigate',{url:'http://127.0.0.1:8012'});
 await wait("document.querySelector('h1')?.textContent==='Set up your administrator'");
 assert(await ev("(async()=>{const r=await fetch('/api/auth/setup-status');return (await r.json()).needs_setup;})()"),'Disposable fresh database required');
 const owner='QA-owner-private-password-123',initial='QA-member-temporary-password-123',reset='QA-member-reset-password-123',finalPassword='QA-member-own-password-123';
 await fill('Your name','QA Owner');await fill('Username','qa.owner');await fill('Password',owner);await fill('Confirm password',owner);await click('Create administrator');await wait("!!document.querySelector('.sidebar')");
 await ev("location.hash='settings/team'");await wait("document.querySelector('.team-page')?.textContent.includes('QA Owner')");
 await ev(`(()=>{const row=[...document.querySelectorAll('tbody tr')].find(r=>r.textContent.includes('QA Owner'));const b=[...row.querySelectorAll('button')].find(b=>b.textContent.trim()==='Edit details');b.click();})()`);await wait("!!document.querySelector('dialog[open]')");await choose('Role','developer');await click('Save');await wait("!!document.querySelector('.sidebar')");
 await ev("location.hash='settings/team'");await wait("document.querySelector('.team-page')?.textContent.includes('QA Owner')");
 await click('Add team member');await fill('Name','QA Member');await fill('Email','qa.member@example.test');await fill('Username','qa.member');await fill('Initial password',initial);await fill('Confirm initial password',initial);await save();await wait("document.querySelector('.team-page')?.textContent.includes('QA Member')");
 await rowAction('Edit details');await fill('Name','QA Member Edited');await save();
 await rowAction('Edit details');await choose('Role','viewer');await save();
 for(const action of ['Pause','Resume']){await rowAction(action);await fill('Reason','QA access change verification');await save();}
 await rowAction('Reset password');await fill('Temporary password',reset);await fill('Confirm temporary password',reset);await fill('Reason','QA requested password reset');await save();
 await rowAction('Archive');await fill('Reason','QA archive verification');await save();await choose('User status','archived');await wait("document.querySelector('.team-page tbody')?.textContent.includes('QA Member')");
 await rowAction('Restore');await fill('Reason','QA restore verification');await save();await choose('User status','current');await wait("document.querySelector('.team-page tbody')?.textContent.includes('QA Member')");await rowAction('Resume');await fill('Reason','QA access re-enabled');await save();
 console.log('PASS browser user create/read/edit, role change, pause/resume, password reset and archive/restore.');
 await click('Sign out');await wait("document.querySelector('h1')?.textContent==='Welcome back'");await fill('Username','qa.member');await fill('Password',reset);await click('Sign in');await wait("document.querySelector('h1')?.textContent==='Set your password'");
 await fill('Current password',reset);await fill('New password',finalPassword);await fill('Confirm new password',finalPassword);await click('Change password');await wait("document.querySelector('h1')?.textContent==='Welcome back'");assert(await ev("document.body.textContent.includes('Password changed')"));
 await fill('Username','qa.member');await fill('Password',finalPassword);await click('Sign in');await wait("!!document.querySelector('.sidebar')");
 assert(await ev("[...document.querySelectorAll('.sidebar button')].find(b=>b.textContent.includes('Import bank files')).hidden"));
 await click('Sign out');await wait("document.querySelector('h1')?.textContent==='Welcome back'");await fill('Username','qa.owner');await fill('Password',owner);await click('Sign in');await wait("!!document.querySelector('.sidebar')");
 const audit=await ev("(async()=>{const r=await fetch('/api/admin/audit');return (await r.json()).items;})()");for(const action of ['user.created','user.details_updated','user.role_changed','user.password_reset','user.archived','user.restored','auth.password_changed'])assert(audit.some(e=>e.action===action),'Missing audit '+action);
 assert(!JSON.stringify(audit).includes(reset)&&!JSON.stringify(audit).includes(finalPassword));
 console.log('PASS forced password change, re-authentication, Viewer access and secret-free user audit history.');
 await send('Network.setBlockedURLs',{urls:['http://127.0.0.1:8012/api/*']});await send('Page.reload');await wait("!!document.querySelector('.auth-connection-notice')");assert(await ev("document.querySelector('.auth-fields').disabled"));
 await send('Network.setBlockedURLs',{urls:[]});await click('Retry connection');await wait("!!document.querySelector('.sidebar')");assert.deepEqual(exceptions,[]);console.log('PASS unavailable connection notice, disabled sign-in, retry recovery and same-origin bundled frontend.');ws.close();
})().catch(e=>{console.error(e);process.exit(1);});

// Use after matching-cycle-browser-check.cjs, against its disposable API 8001,
// Vite 5174 and isolated Chrome 9223. No production data or external QBO access.
const assert=require('assert');
(async()=>{
 const tabs=await(await fetch('http://127.0.0.1:9223/json')).json();const socket=new WebSocket(tabs.find(t=>t.type==='page'&&t.url.startsWith('http://127.0.0.1:5174')).webSocketDebuggerUrl);
 await new Promise(r=>socket.addEventListener('open',r,{once:true}));let sequence=0;const tasks=new Map(),exceptions=[],failures=[],pending=new Set();
 socket.onmessage=e=>{const message=JSON.parse(e.data);if(message.id){const task=tasks.get(message.id);tasks.delete(message.id);message.error?task.reject(Error(message.error.message)):task.resolve(message.result);}
 if(message.method==='Runtime.exceptionThrown')exceptions.push(message.params.exceptionDetails.exception?.description||message.params.exceptionDetails.text);
 if(message.method==='Network.requestWillBeSent'&&['Fetch','XHR'].includes(message.params.type))pending.add(message.params.requestId);
 if(['Network.loadingFinished','Network.loadingFailed'].includes(message.method))pending.delete(message.params.requestId);
 if(message.method==='Network.responseReceived'&&message.params.response.url.includes('/api/')&&message.params.response.status>=400)failures.push({status:message.params.response.status,url:message.params.response.url.split('?')[0]});};
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence;tasks.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 const ev=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const tick=ms=>new Promise(r=>setTimeout(r,ms));
 async function settled(){await tick(350);for(let n=0;n<160;n++){if(!pending.size){await tick(180);if(!pending.size)return;}await tick(100);}throw Error('Requests did not settle');}
 const click=async text=>{assert(await ev(`(()=>{const root=[...document.querySelectorAll('dialog[open]')].at(-1)||document;const b=[...root.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(text)});if(!b||b.disabled)return false;b.click();return true;})()`),'Button unavailable: '+text);await settled();};
 const role=process.argv[2]||'manager';assert(['manager','viewer','reviewer','developer'].includes(role));
 if(role!=='manager'){
  await ev(`(async()=>{const api=async(path,body)=>{const r=await fetch('http://127.0.0.1:8001'+path,{credentials:'include',method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error('QA role sign-in failed');};await api('/api/auth/logout',{});await api('/api/auth/login',{username:'pages-'+${JSON.stringify(role)},password:'Disposable-pages-role-pass-123'});})()`);
  const origin=await ev('performance.timeOrigin');await send('Page.reload');for(let n=0;n<120;n++){if(await ev(`performance.timeOrigin!==${origin}&&!!document.querySelector('.sidebar')`))break;await tick(100);}await settled();
 }
 await send('Runtime.enable');await send('Network.enable');
 assert(await ev("!!document.querySelector('.sidebar')"),'Log into the disposable QA app first');
 const pages=[['dashboard','.dashboard-page'],...(role!=='viewer'?[['import','.import-panel']]:[]),['qbo','.qbo-live-page'],['transfers','.workflow-tabs'],['activity','.activity-log-page'],['settings/profile','.settings-workspace'],...(role!=='reviewer'?[['settings/companies','.administration'],['settings/team','.administration']]:[]),['settings/intercompany','.settings-workspace'],['settings/rules','.settings-workspace'],['settings/notifications',role==='reviewer'?'.settings-workspace':'.notification-center'],...(role!=='reviewer'?[['settings/audit','.administration']]:[]),...(role==='developer'?[['settings/logs','.administration']]:[]),['notifications','.notification-inbox-filters'],['workflow','.workflow-guide']];
 for(const [route,selector] of pages){await ev(`location.hash=${JSON.stringify(route)}`);await settled();assert(await ev(`!!document.querySelector(${JSON.stringify(selector)})`),'Page missing '+route);
 const errors=await ev("[...document.querySelectorAll('.error-message')].filter(e=>e.getClientRects().length).map(e=>e.textContent.trim()).filter(Boolean)");assert.deepEqual(errors,[],'Page error '+route);
 const box=await ev("(()=>{const box=[...document.querySelectorAll('main [role=combobox]')].find(e=>!e.disabled&&e.getClientRects().length);if(!box)return false;box.dataset.qaMenu='yes';box.click();return true;})()");if(box){await tick(80);await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape'});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape'});}
 console.log('PASS page and API loads:',route);
 if(route==='activity'){assert(await ev("document.querySelector('.activity-log-page tbody tr')?.textContent.includes('No activity')===false"),'Company activity unexpectedly empty');await ev("document.querySelector('.activity-main-row')?.click()");await settled();assert(await ev("!!document.querySelector('dialog[open]')"));await ev("document.querySelector('dialog[open] [aria-label=\"Close popup\"]').click()");await click('Refresh');}
 if(route==='settings/team'&&['manager','developer'].includes(role)){await click('Add team member');assert(await ev("!!document.querySelector('dialog[open] input')"));await ev("document.querySelector('dialog[open] [aria-label=\"Close popup\"]').click()");}
 if(route==='settings/notifications'&&['manager','developer'].includes(role)){await click('Create notification');assert(await ev("!!document.querySelector('dialog[open] input')"));await ev("document.querySelector('dialog[open] [aria-label=\"Close popup\"]').click()");}
 if(route==='workflow'){await click('Expand all');assert.equal(await ev("document.querySelectorAll('.workflow-guide-section[open]').length"),17);await click('Collapse all');assert.equal(await ev("document.querySelectorAll('.workflow-guide-section[open]').length"),0);}
 }
 assert.deepEqual(exceptions,[],'Browser exceptions');assert.deepEqual(failures,[],'Failed page API requests');console.log('PASS all accessible '+role+' pages, table selectors, activity details/refresh, permitted modals and guide controls.');socket.close();
})().catch(error=>{console.error(error);process.exit(1);});

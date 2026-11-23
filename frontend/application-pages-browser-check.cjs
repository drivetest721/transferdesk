// Used only by application-browser-check.cjs against its disposable workspace.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
 const tabs=await(await fetch('http://127.0.0.1:9223/json')).json(),socket=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise(r=>socket.addEventListener('open',r,{once:true}));
 let sequence=0;const tasks=new Map(),exceptions=[],failures=[],requests=new Set(),checks=[];
 socket.onmessage=event=>{const m=JSON.parse(event.data);if(m.id){const task=tasks.get(m.id);tasks.delete(m.id);if(task){clearTimeout(task.timer);m.error?task.reject(Error(m.error.message)):task.resolve(m.result);}}
  if(m.method==='Runtime.exceptionThrown')exceptions.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);
  if(m.method==='Network.requestWillBeSent'&&['Fetch','XHR'].includes(m.params.type))requests.add(m.params.requestId);
  if(['Network.loadingFinished','Network.loadingFailed'].includes(m.method))requests.delete(m.params.requestId);
  if(m.method==='Network.responseReceived'&&m.params.response.url.includes('/api/')&&m.params.response.status>=400)failures.push({url:m.params.response.url.split('?')[0],status:m.params.response.status});
 };
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence,timer=setTimeout(()=>reject(Error('CDP timeout: '+method)),20000);tasks.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});
 const ev=async expression=>{const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const pause=ms=>new Promise(r=>setTimeout(r,ms));
 async function wait(expression){for(let i=0;i<150;i++){if(await ev(expression))return;await pause(100);}throw Error('Timeout: '+expression);}
 async function settled(){await pause(250);for(let i=0;i<150;i++){if(!requests.size){await pause(150);if(!requests.size)return;}await pause(100);}throw Error('API requests did not finish');}
 async function click(text){await ev(`(()=>{const root=[...document.querySelectorAll('dialog[open]')].at(-1)||document;const b=[...root.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(text)}&&!b.disabled);if(!b)throw Error('Missing enabled button: '+${JSON.stringify(text)});b.click();})()`);await settled();}
 await send('Runtime.enable');await send('Network.enable');await send('Page.enable');
 await ev(`(async()=>{const r=await fetch('http://127.0.0.1:8001/api/registry',{credentials:'include'}),registry=await r.json();for(const role of ['viewer','reviewer','developer']){const response=await fetch('http://127.0.0.1:8001/api/admin/users',{credentials:'include',method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'pages-'+role,display_name:'UI QA '+role,password:'Disposable-pages-role-pass-123',role,team:{customer_ids:registry.customers.map(c=>c.id)}})});if(!response.ok)throw Error('Could not create QA role '+role+' '+await response.text());}})()`);
 const folder=path.resolve(__dirname,'../backend/data/application-pages-regression');fs.mkdirSync(folder,{recursive:true});
 for(const role of ['manager','viewer','reviewer','developer']){
  if(role!=='manager'){
   await ev(`(async()=>{await fetch('http://127.0.0.1:8001/api/auth/logout',{credentials:'include',method:'POST'});const response=await fetch('http://127.0.0.1:8001/api/auth/login',{credentials:'include',method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'pages-'+${JSON.stringify(role)},password:'Disposable-pages-role-pass-123'})});if(!response.ok)throw Error('Role login failed');})()`);
   await send('Page.navigate',{url:'http://127.0.0.1:5174/#dashboard'});await wait("!!document.querySelector('.sidebar')");await settled();
  }
  const pages=['dashboard',...(role!=='viewer'?['import']:[]),'qbo','transfers','transactions','activity','settings/profile',...(role!=='reviewer'?['settings/companies']:[]),'settings/team','settings/intercompany','settings/rules','settings/notifications',...(role!=='reviewer'?['settings/audit']:[]),...(role==='developer'?['settings/logs','workflow']:[]),'notifications','changelog'];
  for(const [mode,width,height] of [['desktop',1440,1000],['mobile',390,844]]){
   await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
   for(const route of pages){await ev(`location.hash=${JSON.stringify(route)}`);await settled();
    assert(await ev("!!document.querySelector('main')&&document.querySelector('main').textContent.trim().length>0"),'Blank page '+role+'/'+route);
    const visibleErrors=await ev("[...document.querySelectorAll('main .error-message')].filter(e=>e.getClientRects().length).map(e=>e.textContent.trim()).filter(Boolean)");assert.deepEqual(visibleErrors,[],'Page errors '+role+'/'+route);
    const overflow=await ev('document.documentElement.scrollWidth>innerWidth+2');assert.equal(overflow,false,'Page horizontal overflow '+role+'/'+mode+'/'+route);
    const combo=await ev("(()=>{const e=[...document.querySelectorAll('main [role=combobox]')].find(e=>!e.disabled&&e.getClientRects().length);if(!e)return false;e.click();return true;})()");if(combo){await pause(70);await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape'});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape'});}
    if(route==='transactions'){await ev("document.querySelector('.all-transactions-panel tbody tr')?.click()");await settled();if(await ev("!!document.querySelector('dialog[open]')")){assert(await ev("document.querySelector('dialog[open]').textContent.includes('Read only')"));await ev("document.querySelector('dialog[open] [aria-label=\"Close popup\"]').click()");}}
    if(route==='transfers'){await ev("document.querySelector('.transfer-list-row')?.click()");await settled();if(await ev("!!document.querySelector('dialog[open]')")){assert(await ev("!!document.querySelector('.transfer-side-drawer')"));await ev("document.querySelector('dialog[open] [aria-label=\"Close popup\"]').click()");}}
    if(route==='settings/team'&&['manager','developer'].includes(role)){await click('Add team member');assert(await ev("!!document.querySelector('dialog[open] input')"));await ev("document.querySelector('dialog[open] [aria-label=\"Close popup\"]').click()");}
    if(route==='workflow'){await click('Expand all');assert.equal(await ev("document.querySelectorAll('.workflow-guide-section[open]').length"),17);await click('Collapse all');}
    if(route==='dashboard'||route==='transfers'){const shot=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(folder,role+'-'+mode+'-'+route+'.png'),Buffer.from(shot.data,'base64'));}
    checks.push({role,mode,route});console.log('PASS page:',role,mode,route);
   }
  }
 }
 assert.deepEqual(exceptions,[],'Uncaught browser exceptions');assert.deepEqual(failures,[],'Failed API requests');
 fs.writeFileSync(path.join(folder,'results.json'),JSON.stringify({passed:true,checks,exceptions,failures},null,2));console.log('PASS '+checks.length+' role/viewport/page checks.');socket.close();
})().catch(error=>{console.error(error);process.exit(1);});

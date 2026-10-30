// Opt-in browser QA against the disposable MySQL test workspace on 8001/5174.
const fs=require('fs'),path=require('path'),assert=require('assert'),crypto=require('crypto');
async function main(){
 const tabs=await(await fetch('http://127.0.0.1:9223/json')).json();
 const socket=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise(resolve=>socket.addEventListener('open',resolve,{once:true}));
 let seq=0;const pending=new Map(),errors=[];
 socket.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(m.error):p.resolve(m.result);}if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{if(expression.startsWith('const '))expression='(()=>{'+expression+'})()';const result=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(result.exceptionDetails)throw new Error(JSON.stringify(result.exceptionDetails));return result.result.value;};
 const wait=async expression=>{for(let i=0;i<120;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,250));}throw new Error('Timeout: '+expression+'\n'+await evaluate('document.body.innerText'));};
 const click=label=>evaluate(`[...(document.querySelector('dialog[open]')||document).querySelectorAll('button')].find(b=>b.textContent.trim().endsWith(${JSON.stringify(label)})).click()`);
 const fill=async(label,value)=>{await evaluate(`(()=>{const root=document.querySelector('dialog[open]')||document;const label=[...root.querySelectorAll('label')].find(l=>l.firstChild.textContent.trim()===${JSON.stringify(label)});const input=label.querySelector('input,textarea,select');if(input.tagName==='SELECT'){input.value=${JSON.stringify(value)};input.dispatchEvent(new Event('change',{bubbles:true}));}else{const proto=input.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(proto,'value').set.call(input,${JSON.stringify(value)});input.dispatchEvent(new Event('input',{bubbles:true}));}})()`);};
 const folder=path.resolve(__dirname,'../backend/data/admin-browser-qa');fs.mkdirSync(folder,{recursive:true});
 const password='QA-'+crypto.randomBytes(18).toString('hex');
 await send('Runtime.enable');await send('Page.enable');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:'http://127.0.0.1:5174/'});await wait("!!document.querySelector('.auth-card form')");
 await fill('Your name','QA Administrator');await fill('Username','qa-admin');await fill('Password',password);await click('Create administrator');
 await wait("!!document.querySelector('.company-register')");
 async function addCompany(code,name){await click('Add company');await fill('Company code',code);await fill('Company name',name);await click('Save');await wait(`!document.querySelector('dialog[open]')&&document.querySelector('.company-accounts')?.innerText.includes(${JSON.stringify(name)})`);}
 async function addAccount(suffix){await click('Add bank account');await fill('Account name','Checking '+suffix);await fill('Bank name','QA Bank');await fill('Last four digits',suffix);await evaluate("document.querySelector('dialog input[type=checkbox]').click()");await click('Save');await wait(`!document.querySelector('dialog[open]')&&document.querySelector('.company-accounts')?.innerText.includes(${JSON.stringify(suffix)})`);}
 await addCompany('ALPHA','Alpha Holdings');await addAccount('1001');await addCompany('BRAVO','Bravo Stores');await addAccount('2002');
 await evaluate("[...document.querySelectorAll('.company-row')].find(b=>b.textContent.includes('Alpha Holdings')).click()");
 await evaluate("[...document.querySelectorAll('.company-accounts .link')].find(b=>b.textContent==='Pause').click()");await fill('Reason','Temporary bank review');await click('Pause');await wait("!document.querySelector('dialog[open]')&&document.querySelector('.company-accounts tbody')?.innerText.includes('Paused')");
 await click('Import bank files');await wait("!!document.querySelector('.import-panel')");
 fs.writeFileSync(path.join(folder,'alpha.csv'),'Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx2002,-200.00\n');
 fs.writeFileSync(path.join(folder,'bravo.csv'),'Date,Description,Amount\n2026-06-10,Transfer from CHECKING xxx1001,200.00\n');
 async function addFile(filename){const{root}=await send('DOM.getDocument');const{nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'input[type=file]'});await send('DOM.setFileInputFiles',{nodeId,files:[path.join(folder,filename)]});}
 await addFile('alpha.csv');await wait("!!document.querySelector('.registered-account')");assert(!(await evaluate("document.querySelector('.registered-account').textContent")).includes('1001'));
 await click('Administration');await wait("!!document.querySelector('.company-accounts')");await evaluate("[...document.querySelectorAll('.company-accounts .link')].find(b=>b.textContent==='Resume').click()");await fill('Reason','Review complete');await click('Resume');await wait("!document.querySelector('dialog[open]')&&document.querySelector('.company-accounts tbody')?.innerText.includes('Active')");
 await click('Pause company');await fill('Reason','Company pause check');await click('Pause');await wait("!document.querySelector('dialog[open]')&&document.querySelector('.company-accounts')?.innerText.includes('Company paused')");
 await click('Resume company');await fill('Reason','Resume company check');await click('Resume');await wait("!document.querySelector('dialog[open]')&&document.querySelector('.company-status-line')?.innerText.includes('Active')");
 await send('Page.captureScreenshot',{format:'png'}).then(r=>fs.writeFileSync(path.join(folder,'administration-desktop.png'),Buffer.from(r.data,'base64')));
 await click('Import bank files');await wait("!!document.querySelector('input[type=file]')");await addFile('alpha.csv');await wait("document.querySelectorAll('.registered-account').length===1");
 await evaluate("const s=document.querySelector('.registered-account');s.value=[...s.options].find(o=>o.textContent.includes('1001')).value;s.dispatchEvent(new Event('change',{bubbles:true}))");
 await evaluate("const s=document.querySelectorAll('.import-setup select')[0];s.value='BRAVO';s.dispatchEvent(new Event('change',{bubbles:true}))");await addFile('bravo.csv');await wait("document.querySelectorAll('.registered-account').length===2");
 await evaluate("const s=document.querySelectorAll('.registered-account')[1];s.value=[...s.options].find(o=>o.textContent.includes('2002')).value;s.dispatchEvent(new Event('change',{bubbles:true}))");await click('Find transfers');await wait("!!document.querySelector('.workflow-tabs')&&!document.querySelector('.guide[role=status]')");
 await evaluate("document.querySelectorAll('.workflow-tabs button')[1].click()");await wait("document.querySelector('tbody')?.innerText.includes('Matched pair')");await click('Review ›');await wait("!!document.querySelector('dialog[open]')");await click('Mark reviewed');await wait("!document.querySelector('dialog[open]')&&document.body.innerText.includes('Reviewed')");
 await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:folder});await click('Download Excel');await wait("document.querySelector('.toast')?.textContent.includes('Excel workbook downloaded')");
 await click('Administration');await click('Audit history');await wait("document.querySelector('.administration tbody')?.innerText.toLowerCase().includes('review')");assert((await evaluate("document.querySelector('.administration').innerText.toLowerCase()")).includes('company'));
 await send('Page.captureScreenshot',{format:'png'}).then(r=>fs.writeFileSync(path.join(folder,'audit-desktop.png'),Buffer.from(r.data,'base64')));
 await click('Companies & accounts');await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await send('Page.captureScreenshot',{format:'png'}).then(r=>fs.writeFileSync(path.join(folder,'administration-mobile.png'),Buffer.from(r.data,'base64')));
 assert.equal(errors.length,0,errors.join('\n'));
 fs.writeFileSync(path.join(folder,'check.json'),JSON.stringify({passed:true,uncaughtErrors:errors}));console.log('PASS: real MySQL browser setup, company/account creation, pause/resume, inactive-account exclusion, matching, saved review, Excel and audit screens.');socket.close();
}
main().catch(e=>{console.error(e);process.exit(1);});

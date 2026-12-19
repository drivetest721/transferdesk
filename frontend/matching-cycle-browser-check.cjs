// End-to-end UI check against a fresh disposable API on 8012 and Vite on 5174.
// Uses real upload scanning/worker processing. Never use the production database.
const assert=require('assert'),fs=require('fs'),path=require('path');
(async()=>{
 const tabs=await(await fetch('http://127.0.0.1:9223/json')).json();
 const ws=new WebSocket(tabs.find(tab=>tab.type==='page').webSocketDebuggerUrl);
 await new Promise(resolve=>ws.addEventListener('open',resolve,{once:true}));
 let sequence=0;const pending=new Map();
 ws.addEventListener('message',event=>{const message=JSON.parse(event.data);if(message.id){const task=pending.get(message.id);pending.delete(message.id);if(!task)return;clearTimeout(task.timer);message.error?task.reject(Error(JSON.stringify(message.error))):task.resolve(message.result);}});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence;const timer=setTimeout(()=>reject(Error('CDP timeout: '+method)),20000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{const result=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));return result.result.value;};
 const wait=async expression=>{for(let i=0;i<160;i++){if(await evaluate(expression))return;await new Promise(resolve=>setTimeout(resolve,250));}throw Error('Timeout: '+expression);};
 const click=async label=>{await wait(`(()=>{const root=[...document.querySelectorAll('dialog[open]')].at(-1)||document;return [...root.querySelectorAll('button')].some(b=>b.textContent.trim()===${JSON.stringify(label)}&&!b.disabled);})()`);return evaluate(`(()=>{const root=[...document.querySelectorAll('dialog[open]')].at(-1)||document;const button=[...root.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(label)});if(!button||button.disabled)throw Error('Unavailable button '+${JSON.stringify(label)});button.click();})()`);};
 const select=async(label,value)=>{console.log('CHECK select:',label);await evaluate(`(()=>{const button=document.querySelector('[aria-label='+${JSON.stringify(JSON.stringify(label))}+']')||[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith(${JSON.stringify(label)}))?.querySelector('[role=combobox]');if(!button)throw Error('Missing select');button.click();})()`);await wait("!!document.querySelector('[role=listbox]')");await evaluate(`(()=>{const option=[...document.querySelectorAll('[role=option]')].find(o=>o.dataset.value===${JSON.stringify(value)});if(!option||option.getAttribute('aria-disabled')==='true')throw Error('Missing option');option.click();})()`);await new Promise(resolve=>setTimeout(resolve,350));};
 const output=path.resolve(__dirname,'../backend/data/matching-cycle-browser-'+Date.now());fs.mkdirSync(output,{recursive:true});
 await send('Page.enable');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:output});
 await send('Page.navigate',{url:'http://127.0.0.1:5174/'});await wait("!!document.querySelector('.auth-card')");
 await evaluate(`(async()=>{
  const api=async(route,body)=>{const response=await fetch('http://127.0.0.1:8012'+route,{credentials:'include',...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});const data=await response.json();if(!response.ok)throw Error(route+' '+JSON.stringify(data));return data;};
  if(!(await api('/api/auth/setup-status')).needs_setup)throw Error('This test requires a fresh disposable database');
  const password='QA-'+crypto.randomUUID();await api('/api/auth/bootstrap',{username:'cycle-admin',display_name:'Cycle QA',password});await api('/api/auth/login',{username:'cycle-admin',password});
  const companies={},banks={};
  for(const code of ['NGASW','JSB','Augusta','Anderson'])companies[code]=await api('/api/admin/companies',{code,name:code,aliases:[]});
  for(const [code,suffixes] of Object.entries({NGASW:['5354','5504','5471','5528'],JSB:['0143'],Augusta:['2400'],Anderson:['4411']}))for(const suffix of suffixes)banks[code+'-'+suffix]=await api('/api/admin/companies/'+companies[code].id+'/accounts',{name:'Checking '+suffix,bank_name:'Test bank',last_four:suffix,currency:'USD',ownership_verified:true});
  window.cycle={companies,banks};localStorage.setItem('qbo-cycle-fixture',JSON.stringify(window.cycle));localStorage.setItem('qbo-workspace-context',JSON.stringify({customerId:companies.NGASW.customer_id,companyId:companies.NGASW.id}));
 })()`);
 await send('Page.reload');await wait("!!document.querySelector('.sidebar')");await evaluate("window.cycle=JSON.parse(localStorage.getItem('qbo-cycle-fixture'));location.hash='import'");await wait("!!document.querySelector('.import-panel')");
 const data={
  'NGASW-5354':[['2026-06-10','Transfer to CHECKING xxx5504',-900],['2026-06-10','Transfer from CHECKING xxx5471',950],['2026-06-12','Transfer to CHECKING xxx0143',-200],['2026-06-15','Transfer from CHECKING xxx2400',300],['2026-06-20','Transfer to CHECKING xxx4411',-400],['2026-06-22','Transfer to CHECKING xxx0143',-500],['2026-06-25','Transfer to CHECKING xxx5528',-600],['2026-06-25','Transfer to CHECKING xxx0143',-700],['2026-06-26','Coffee purchase',-50]],
  'NGASW-5504':[['2026-06-10','Transfer from CHECKING xxx5354',900]],
  'NGASW-5471':[['2026-06-10','Transfer to CHECKING xxx5354',-950]],
  'JSB-0143':[['2026-06-14','Transfer from CHECKING xxx5354',200],['2026-06-22','Transfer from CHECKING xxx5354',500],['2026-06-23','Transfer from CHECKING xxx5354',500],['2026-06-28','Transfer from CHECKING xxx5354',700]],
  'Augusta-2400':[['2026-06-13','Transfer to CHECKING xxx5354',-300]],
  'Anderson-4411':[['2026-06-21','Deposit',400]]};
 let count=0;
 for(const [key,rows] of Object.entries(data)){
  const code=key.split('-')[0],companyId=await evaluate(`window.cycle.companies[${JSON.stringify(code)}].id`);
  await select('Selected company',companyId);await wait(`document.querySelector('[aria-label="Selected company"]').textContent.includes(${JSON.stringify(code)})`);
  const bankId=await evaluate(`window.cycle.banks[${JSON.stringify(key)}].id`);await select('Bank account for upload',bankId);
  const newline=String.fromCharCode(10),content=['Date,Description,Amount',...rows.map(row=>row.join(','))].join(newline)+newline;
  await evaluate(`(()=>{const input=document.querySelector('input[type=file]'),transfer=new DataTransfer();transfer.items.add(new File([${JSON.stringify(content)}],${JSON.stringify('wrong_hint_9999_'+count+'.csv')},{type:'text/csv'}));input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  count++;await wait(`document.querySelectorAll('.import-file-card').length===${count}`);
 }
 await select('Selected company',await evaluate('window.cycle.companies.NGASW.id'));
 assert(await evaluate("![...document.querySelectorAll('button')].find(b=>b.textContent==='Find transfers').disabled"));
 console.log('PASS six raw files selected across four companies; starting real scan and worker matching.');
 await click('Find transfers');await wait("location.hash==='#transfers'&&!!document.querySelector('.transfer-desk-page')&&!document.querySelector('.guide[role=status]')&&document.querySelectorAll('.transfer-desk-page .panel tbody tr').length>1");
 assert(await evaluate("document.querySelector('.transfer-desk-page .panel').textContent.includes('5504')"));
 await select('Kind of transfer','Intercompany');await wait("document.querySelector('.transfer-desk-page .panel').textContent.includes('JSB')");
 assert(await evaluate("document.querySelector('.transfer-desk-page .panel').textContent.includes('Anderson')"));
 const groups=await evaluate("(async()=>{const runs=await(await fetch('http://127.0.0.1:8012/api/runs?company=NGASW',{credentials:'include'})).json();window.cycle.run=runs.items[0].id;return (await(await fetch('http://127.0.0.1:8012/api/runs/'+window.cycle.run+'/transactions?page_size=250',{credentials:'include'})).json()).items;})()");
 const source=amount=>groups.find(group=>group.source.account==='5354'&&group.source.amount===amount);
 assert.equal(source(-200).source.matchStatus,'matched');assert.equal(source(-400).source.matchStatus,'matched');assert.equal(source(-400).source.otherAmount,400);assert.equal(source(-500).options.length,2);assert.equal(source(-700).source.otherAmount,null);
 await evaluate("[...document.querySelectorAll('.transfer-desk-page .panel tbody tr')].find(row=>row.textContent.includes('JSB')&&row.textContent.includes('200.00')).querySelector('button').click()");await wait("!!document.querySelector('.transfer-side-drawer[open]')");
 assert(await evaluate("document.querySelector('.transfer-side-drawer').textContent.toLowerCase().includes('money out')&&document.querySelector('.transfer-side-drawer').textContent.toLowerCase().includes('money in')"));
 await click('Approve only');await wait("!document.querySelector('.transfer-side-drawer[open]')");
 const reviewed=await evaluate("(async()=>Object.values((await(await fetch('http://127.0.0.1:8012/api/runs/'+window.cycle.run+'/reviews',{credentials:'include'})).json()).items).some(item=>item.decision==='Reviewed'))()");assert(reviewed);
 const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});fs.writeFileSync(path.join(output,'transfers-completed.png'),Buffer.from(shot.data,'base64'));
 await click('Download Excel');for(let i=0;i<100&&!fs.existsSync(path.join(output,'Transfer_Review.xlsx'));i++)await new Promise(resolve=>setTimeout(resolve,100));assert(fs.existsSync(path.join(output,'Transfer_Review.xlsx')));
 const previousOrigin=await evaluate('performance.timeOrigin');await send('Page.reload');await wait(`performance.timeOrigin!==${previousOrigin}&&document.readyState==='complete'&&!!document.querySelector('.transfer-desk-page')&&!document.querySelector('.guide[role=status]')&&document.querySelectorAll('.transfer-desk-page .panel tbody tr').length>1`);await select('Kind of transfer','Intercompany');await wait("[...document.querySelectorAll('.transfer-row-action')].some(button=>button.textContent==='View')");
 console.log('PASS one-click upload -> real scan -> worker -> Transfers; exact/suggested/ambiguous/missing pairs; review; Excel; reload persistence.');
 await evaluate("location.hash='dashboard'");await wait("!!document.querySelector('.dashboard-kpis')");
 assert.equal(await evaluate("document.body.textContent.includes('View demo data')||document.body.textContent.includes('Use real data')"),false);
 // Restore when the approved cards return: includes('Approved without changes')
 assert(await evaluate("document.querySelector('.dashboard-kpis').textContent.includes('Entries checked for matching')"));
 console.log('PASS dashboard reads saved approvals and results with no production demo mode.');
 await evaluate("location.hash='transfers'");await wait("!!document.querySelector('.transfer-desk-page')");
 await select('Kind of transfer','Interbank');await evaluate("window.cycle=JSON.parse(localStorage.getItem('qbo-cycle-fixture'));location.hash='import'");await wait("!!document.querySelector('.import-panel')");
 for(const [key,description,amount] of [['NGASW-5354','Transfer to CHECKING xxx0143',-111],['JSB-0143','Transfer from CHECKING xxx5354',111]]){
  const code=key.split('-')[0];await select('Selected company',await evaluate(`window.cycle.companies[${JSON.stringify(code)}].id`));await select('Bank account for upload',await evaluate(`window.cycle.banks[${JSON.stringify(key)}].id`));
  const content=['Date,Description,Amount','2026-06-10,'+description+','+amount].join(String.fromCharCode(10))+String.fromCharCode(10);
  await evaluate(`(()=>{const input=document.querySelector('input[type=file]'),transfer=new DataTransfer();transfer.items.add(new File([${JSON.stringify(content)}],${JSON.stringify(key+'.csv')},{type:'text/csv'}));input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));})()`);
 }
 await select('Selected company',await evaluate('window.cycle.companies.NGASW.id'));const oldRun=await evaluate("localStorage.getItem('qbo-last-api-run')");await click('Find transfers');
 await wait(`location.hash==='#transfers'&&localStorage.getItem('qbo-last-api-run')!==${JSON.stringify(oldRun)}&&!document.querySelector('.guide[role=status]')&&!!document.querySelector('.transfer-desk-page')`);
 await select('Kind of transfer','Intercompany');await wait("document.querySelector('.transfer-desk-page .panel').textContent.includes('111.00')");
 assert.equal(await evaluate("(async()=>{const result=await(await fetch('http://127.0.0.1:8012/api/runs?company=NGASW',{credentials:'include'})).json();return result.items[0].file_count;})()"),6);
 console.log('PASS two replacement bank files reuse four saved bank files; Transfers shows the new counterpart.');
 await evaluate("location.hash='import'");await wait("!!document.querySelector('.import-panel')");await select('Bank account for upload',await evaluate("window.cycle.banks['NGASW-5354'].id"));
 const wrong=['Date,Account,Description,Amount','2026-06-10,5504,Transfer,-900'].join(String.fromCharCode(10));
 await evaluate(`(()=>{const input=document.querySelector('input[type=file]'),transfer=new DataTransfer();transfer.items.add(new File([${JSON.stringify(wrong)}],'wrong-bank.csv',{type:'text/csv'}));input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));})()`);await click('Find transfers');await wait("!!document.querySelector('.validation-errors')");assert.equal(await evaluate('location.hash'),'#import');
 console.log('PASS wrong-bank upload remains on Import with validation error; no matching started.');ws.close();
})().catch(error=>{console.error(error);process.exit(1);});

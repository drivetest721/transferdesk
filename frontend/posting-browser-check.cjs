// Isolated browser acceptance. Owns its Vite/headless Chrome processes and never
// connects to an application backend or QBO. Run: node posting-browser-check.cjs
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),net=require('node:net'),{spawn}=require('node:child_process');
const folder=path.resolve(__dirname,'../backend/data/posting-browser-regression');fs.mkdirSync(folder,{recursive:true});
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function free(port){await new Promise((resolve,reject)=>{const server=net.createServer();server.once('error',reject);server.listen(port,'127.0.0.1',()=>server.close(resolve));});}
async function ready(url){for(let i=0;i<120;i++){try{const r=await fetch(url);if(r.ok)return await r.json().catch(()=>null);}catch{}await delay(100);}throw Error('Service did not start: '+url);}
async function main(){
 await free(5186);await free(9225);
 const log=fs.openSync(path.join(folder,'vite.log'),'w');
 const dev=spawn(process.execPath,[path.join(__dirname,'node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5186','--strictPort'],{cwd:__dirname,stdio:['ignore',log,log],windowsHide:true});
 let browser,socket;const errors=[],checks=[];
 try{
  await ready('http://127.0.0.1:5186/qa/posting.html');
  browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--disable-gpu','--no-sandbox','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9225','--user-data-dir='+path.join(folder,'chrome-profile-'+Date.now()),'about:blank'],{stdio:'ignore',windowsHide:true});
  const tabs=await ready('http://127.0.0.1:9225/json');socket=new WebSocket(tabs.find(tab=>tab.type==='page').webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});setTimeout(()=>reject(Error('CDP socket did not open')),15000);});
  let sequence=0;const pending=new Map();
  socket.addEventListener('message',event=>{const message=JSON.parse(event.data);if(process.env.POSTING_CDP_DEBUG)console.log('CDP',JSON.stringify(message).slice(0,200));if(message.id){const task=pending.get(message.id);pending.delete(message.id);if(!task)return;clearTimeout(task.timeout);message.error?task.reject(message.error):task.resolve(message.result);}if(message.method==='Runtime.exceptionThrown')errors.push(message.params.exceptionDetails.exception?.description||message.params.exceptionDetails.text);});
  const send=(method,params={})=>new Promise((resolve,reject)=>{const seq=++sequence;const timeout=setTimeout(()=>{pending.delete(seq);reject(Error('CDP timeout: '+method));},15000);pending.set(seq,{resolve,reject,timeout});if(process.env.POSTING_CDP_DEBUG)console.log('SEND',seq,method);socket.send(JSON.stringify({id:seq,method,params}));});
  const evaluate=async expression=>{const result=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));return result.result.value;};
  async function wait(expression){for(let i=0;i<100;i++){if(await evaluate(expression))return;await delay(100);}throw Error('Timeout: '+expression);}
  const button=text=>`[...document.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(text)})`;
  async function click(text){assert.equal(await evaluate(`Boolean(${button(text)}&&!${button(text)}.disabled)`),true,text+' must be enabled');await evaluate(`${button(text)}.scrollIntoView({block:'center'});${button(text)}.click()`);await delay(80);}
  async function fill(expression,value){await evaluate(`(()=>{const element=${expression};Object.getOwnPropertyDescriptor(Object.getPrototypeOf(element),'value').set.call(element,${JSON.stringify(value)});element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));})()`);await delay(50);}
  async function checkbox(text){await evaluate(`(()=>{const label=[...document.querySelectorAll('label')].find(l=>l.textContent.includes(${JSON.stringify(text)}));label.scrollIntoView({block:'center'});label.querySelector('input').click();})()`);await delay(50);}
  await send('Runtime.enable');await send('Page.enable');
  for(const [mode,width,height,query] of [['desktop',1440,1000,''],['mobile',390,844,''],['guard-disabled',1100,900,'?guard=off']]){
   await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});await send('Page.navigate',{url:'http://127.0.0.1:5186/qa/posting.html'+query});await wait("document.body.textContent.includes('QuickBooks posting and receipts')");
   await click('Check QBO posting plan');await wait("document.querySelectorAll('[aria-label^=\"Bank reference for\"]').length===2");
   await fill("document.querySelectorAll('[aria-label^=\"Bank reference for\"]')[0]",'QA-BANK-OUT-1');await fill("document.querySelectorAll('[aria-label^=\"Bank reference for\"]')[1]",'QA-BANK-IN-1');
   const reason="[...document.querySelectorAll('label')].find(l=>l.textContent.trim()==='Accounting and identity review note').querySelector('textarea')";
   await fill(reason,'Verified the two real bank references and the complete ledger check.');await checkbox('I verified the bank references and identities');await checkbox('For each create');
   await click('Prepare final accounting preview');await wait("document.body.textContent.includes('Accounting status: ready')");
   assert.equal(await evaluate("!!document.querySelector('[aria-label^=\"Approved accounting effects\"]')"),true,'Financial effects table missing');
   assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+2'),'Page overflow at '+mode);
   if(mode==='guard-disabled'){
    assert.equal(await evaluate(`${button('Confirm and execute approved preview')}.disabled`),true);assert.equal(await evaluate('window.__postingFixture.writes'),0);checks.push(mode);continue;
   }
   const memo="[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Single Transfer memo (AV_)')).querySelector('textarea')";
   await fill(memo,'AV_Reviewed operating to reserve transfer');assert.equal(await evaluate(`${button('Confirm and execute approved preview')}.disabled`),true,'Unsaved edits must block execution');
   await click('Prepare final accounting preview');await wait(`${button('Confirm and execute approved preview')}&&!${button('Confirm and execute approved preview')}.disabled`);
   await click('Confirm and execute approved preview');await wait('document.querySelectorAll("dialog[open]").length===2');
   assert.equal(await evaluate('window.__postingFixture.writes'),0,'Opening confirmation must not execute');
   await click('Execute this saved preview');await wait("document.body.textContent.includes('Accounting status: posted')");
   assert.equal(await evaluate('document.querySelectorAll("dialog[open]").length'),1,'Confirmation dialog did not close');
   assert.equal(await evaluate('window.__postingFixture.writes'),1);assert.ok(await evaluate("document.body.textContent.includes('9001')"));
   await click('Refresh saved status');assert.equal(await evaluate('window.__postingFixture.writes'),1,'Refresh created another write');
   const screenshot=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(folder,mode+'.png'),Buffer.from(screenshot.data,'base64'));checks.push(mode);
  }
  await send('Page.navigate',{url:'http://127.0.0.1:5186/qa/posting.html?role=viewer'});await wait("document.body.textContent.includes('QuickBooks posting and receipts')");
  assert.equal(await evaluate(`${button('Check QBO posting plan')}.disabled`),true);assert.equal(await evaluate('window.__postingFixture.writes'),0);checks.push('viewer-read-only');
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(folder,'results.json'),JSON.stringify({passed:true,checks,errors},null,2));
  console.log('PASS: posting preview, immutable confirmation, nested dialogs, verified receipt, no duplicate refresh, mobile layout, write guard and Viewer restrictions.');
  await send('Browser.close').catch(()=>{});
 }finally{if(socket)socket.close();if(browser)browser.kill();dev.kill();fs.closeSync(log);}
}
main().catch(error=>{console.error(error);process.exitCode=1;});

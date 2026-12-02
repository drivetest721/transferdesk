// Isolated desktop/mobile UI check. Does not connect to the backend or QBO.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),net=require('node:net'),{spawn}=require('node:child_process');
const folder=path.resolve(__dirname,'../backend/data/settings-layout-qa');fs.mkdirSync(folder,{recursive:true});
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function free(port){await new Promise((resolve,reject)=>{const s=net.createServer();s.once('error',reject);s.listen(port,'127.0.0.1',()=>s.close(resolve));});}
async function ready(url){for(let n=0;n<100;n++){try{const r=await fetch(url);if(r.ok)return await r.json().catch(()=>null);}catch{}await delay(100);}throw Error('Service did not start');}
async function main(){
 await free(5191);await free(9236);
 const dev=spawn(process.execPath,[path.join(__dirname,'node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5191','--strictPort'],{cwd:__dirname,stdio:'ignore',windowsHide:true});
 let browser,socket;const errors=[],checks=[];
 try{
  await ready('http://127.0.0.1:5191/qa/settings-layout.html');
  browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--disable-gpu','--no-sandbox','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9236','--user-data-dir='+path.join(folder,'chrome-'+Date.now()),'about:blank'],{stdio:'ignore',windowsHide:true});
  const tabs=await ready('http://127.0.0.1:9236/json');socket=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});});
  let id=0;const pending=new Map();
  socket.addEventListener('message',event=>{const m=JSON.parse(event.data);if(m.id){const task=pending.get(m.id);pending.delete(m.id);if(task){clearTimeout(task.timer);m.error?task.reject(m.error):task.resolve(m.result);}}if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);});
  const send=(method,params={})=>new Promise((resolve,reject)=>{const n=++id,timer=setTimeout(()=>reject(Error('CDP timeout')),15000);pending.set(n,{resolve,reject,timer});socket.send(JSON.stringify({id:n,method,params}));});
  const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
  async function wait(expression){for(let n=0;n<80;n++){if(await evaluate(expression))return;await delay(100);}throw Error('UI did not render');}
  await send('Runtime.enable');await send('Page.enable');
  for(const width of [1440,768,390])for(const mode of ['disconnected','pending','connected','viewer']){
   await send('Emulation.setDeviceMetricsOverride',{width,height:1000,deviceScaleFactor:1,mobile:false});
   await send('Page.navigate',{url:'http://127.0.0.1:5191/qa/settings-layout.html?mode='+mode});
   await wait("!!document.querySelector('.authorization-actions')&&!!document.querySelector('[role=switch]')");
   assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'Horizontal overflow: '+width+'/'+mode);
   assert(await evaluate("[...document.querySelectorAll('.settings-card-heading')].every(header=>[...header.children].every(child=>child.getBoundingClientRect().bottom<=header.getBoundingClientRect().bottom+1))"),'Heading content escapes its layout: '+width+'/'+mode);
   const geometry=await evaluate(`(()=>{const buttons=[...document.querySelectorAll('.qbo-authorization button')].filter(b=>b.getBoundingClientRect().height);const rects=buttons.map(b=>{const r=b.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,text:b.textContent};});return rects.flatMap((a,i)=>rects.slice(i+1).map(b=>({a:a.text,b:b.text,x:Math.max(a.left,b.left)-Math.min(a.right,b.right),y:Math.max(a.top,b.top)-Math.min(a.bottom,b.bottom)})));})()`);
   assert(geometry.every(pair=>pair.x>=10||pair.y>=10),'Buttons crowd or overlap: '+width+'/'+mode+' '+JSON.stringify(geometry));
   if(mode==='viewer')assert(await evaluate("[...document.querySelectorAll('.authorization-actions button')].filter(b=>!b.textContent.includes('Refresh')).every(b=>b.disabled)"));
   if(mode==='pending'){
    assert(await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='Confirm QBO company').disabled"));
    await evaluate("document.querySelector('.settings-check-row input').click()");
    assert(await evaluate("![...document.querySelectorAll('button')].find(b=>b.textContent==='Confirm QBO company').disabled"));
   }
   const screenshot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});fs.writeFileSync(path.join(folder,width+'-'+mode+'.png'),Buffer.from(screenshot.data,'base64'));checks.push(width+'/'+mode);
  }
  for(const width of [1440,768,390])for(const mode of ['guide','capture']){
   await send('Emulation.setDeviceMetricsOverride',{width,height:1000,deviceScaleFactor:1,mobile:false});
   await send('Page.navigate',{url:'http://127.0.0.1:5191/qa/settings-layout.html?mode='+mode});
   await wait(mode==='guide'?"document.querySelectorAll('.setup-step').length===12":"document.querySelectorAll('.pending-sync-section tbody tr').length===1");
   assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'Overflow: '+width+'/'+mode);
   if(mode==='capture')assert(await evaluate("!['Passive capture ready for','Review captured pending rows','Observed recommendation type'].some(text=>document.body.textContent.includes(text))"),'Removed controls remain visible');
   if(mode==='guide'){
    assert(await evaluate("[...document.querySelectorAll('.setup-step-action')].every(button=>button.closest('summary'))"),'Guide actions must be in section headers');
    assert.equal(await evaluate("document.querySelectorAll('.setup-step[open]').length"),0);
    assert(await evaluate("document.querySelector('.setup-navigation').getBoundingClientRect().bottom<=document.querySelector('.setup-guide-sections').getBoundingClientRect().top"),'Guide navigation must be above the sections');
    await evaluate("document.querySelectorAll('.setup-index button')[2].click()");
    await wait("document.getElementById('setup-company').open");
    await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='Expand all').click()");
    await wait("document.querySelectorAll('.setup-step[open]').length===12");
    await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='Collapse all').click()");
    await wait("document.querySelectorAll('.setup-step[open]').length===0");
    assert(await evaluate("['Add a customer','Add each company','Register and verify bank accounts','Install and pair the Chrome extension'].every(text=>document.body.textContent.includes(text))"));
    await evaluate("(()=>{const input=document.querySelector('.setup-introduction input');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,'pairing expired');input.dispatchEvent(new Event('input',{bubbles:true}));})()");
    await wait("document.querySelectorAll('.setup-step').length===1&&document.querySelector('.setup-step').open");
   }
   const screenshot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(path.join(folder,width+'-'+mode+'.png'),Buffer.from(screenshot.data,'base64'));checks.push(width+'/'+mode);
  }
  for(const width of [1440,390])for(const mode of ['dashboard-pending','dashboard-complete']){
   await send('Emulation.setDeviceMetricsOverride',{width,height:1000,deviceScaleFactor:1,mobile:false});
   await send('Page.navigate',{url:'http://127.0.0.1:5191/qa/settings-layout.html?mode='+mode});
   await wait("!!document.querySelector('.static-bank-chart rect')&&document.body.textContent.includes('534')");
   const kpi=label=>evaluate(`(()=>{const card=[...document.querySelectorAll('.dashboard-kpi')].find(c=>c.querySelector('div>span')?.textContent===${JSON.stringify(label)});return card?.querySelector('strong')?.textContent;})()`);
   assert((await kpi('Without rules')).startsWith('184'));
   assert((await kpi('Rules applied')).startsWith('350'));
   assert((await kpi('Estimated manual time per entry')).startsWith('120s'));
   assert((await kpi('Entries checked for matching')).startsWith(mode==='dashboard-pending'?'0':'184'));
   if(mode==='dashboard-pending'){
    assert((await kpi('Awaiting processing')).startsWith('184'));
    assert(await evaluate("!!document.querySelector('.dashboard-matching-pending')&&!document.querySelector('.empty-chart-plot')"));
   }else assert(await evaluate("!!document.querySelector('.owner-insight-columns')"));
   assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'Dashboard overflow: '+width+'/'+mode);
   const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(path.join(folder,width+'-'+mode+'.png'),Buffer.from(shot.data,'base64'));checks.push(width+'/'+mode);
  }
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(folder,'results.json'),JSON.stringify({passed:true,checks},null,2));
  console.log('PASS: 22 layouts including live capture KPIs, bank charts, pending/completed matching, setup headers and permissions.');
  await send('Browser.close').catch(()=>{});
 }finally{socket?.close();browser?.kill();dev.kill();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

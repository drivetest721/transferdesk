// Run Vite on 5174 and an isolated Chrome debugging session on 9223 first.
// This fixture requires no backend or customer data.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
async function main(){
 const tabs=await(await fetch('http://127.0.0.1:9223/json')).json();
 const socket=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise(r=>socket.addEventListener('open',r,{once:true}));
 let id=0;const pending=new Map(),errors=[],checks=[];
 socket.addEventListener('message',event=>{const message=JSON.parse(event.data);if(message.id){const task=pending.get(message.id);pending.delete(message.id);message.error?task.reject(message.error):task.resolve(message.result);}if(message.method==='Runtime.exceptionThrown')errors.push(message.params.exceptionDetails.exception?.description||message.params.exceptionDetails.text);});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const seq=++id;pending.set(seq,{resolve,reject});socket.send(JSON.stringify({id:seq,method,params}));});
 const evaluate=async expression=>{const result=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));return result.result.value;};
 const tick=()=>new Promise(r=>setTimeout(r,100));
 async function wait(expression){for(let n=0;n<80;n++){if(await evaluate(expression))return;await tick();}throw Error('Timeout: '+expression);}
 async function click(selector){const rect=await evaluate(`(()=>{const r=document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};})()`);await send('Input.dispatchMouseEvent',{type:'mousePressed',button:'left',clickCount:1,...rect});await send('Input.dispatchMouseEvent',{type:'mouseReleased',button:'left',clickCount:1,...rect});await tick();}
 const key=async value=>{await send('Input.dispatchKeyEvent',{type:'keyDown',key:value});await send('Input.dispatchKeyEvent',{type:'keyUp',key:value});await tick();};
 const snapshot=()=>evaluate(`({x:window.scrollX,y:window.scrollY,nested:document.querySelector('.qa-scroller').scrollTop,dialog:document.querySelector('.drawer-body').scrollTop})`);
 async function stable(before,label){assert.deepEqual(await snapshot(),before,label+' moved a page/table/dialog scroll position');checks.push(label);}
 async function prepare(selector){await evaluate(`document.querySelector(${JSON.stringify(selector)}).scrollIntoView({block:'center',inline:'nearest'})`);await tick();}
 async function checkMenu(selector,label){
  const before=await snapshot();await click(selector);await wait("!!document.querySelector('[role=listbox]')");await stable(before,label+' open');
  const appearance=await evaluate(`(()=>{const p=document.querySelector('.custom-select-popup'),s=getComputedStyle(p),r=p.getBoundingClientRect();return {position:s.position,background:s.backgroundColor,overflow:s.overflow,z:Number(s.zIndex),left:r.left,right:r.right,top:r.top,bottom:r.bottom,w:innerWidth,h:innerHeight};})()`);
  assert.equal(appearance.position,'fixed');assert.equal(appearance.background,'rgb(255, 255, 255)');assert.equal(appearance.overflow,'hidden');assert.ok(appearance.z>=1000);assert.ok(appearance.left>=7&&appearance.right<=appearance.w-7&&appearance.top>=7&&appearance.bottom<=appearance.h-7,JSON.stringify(appearance));
  const search=await evaluate("!!document.querySelector('.custom-select-search input')");
  if(search){await key('End');await stable(before,label+' End');await key('Home');await stable(before,label+' Home');for(let n=0;n<12;n++)await key('ArrowDown');await stable(before,label+' Arrow navigation');assert.ok(await evaluate("document.querySelector('.custom-select-options').scrollTop>0"));}
  const option=await evaluate(`(()=>{const list=document.querySelector('.custom-select-options'),bounds=list.getBoundingClientRect();const option=[...list.children].find(o=>{const r=o.getBoundingClientRect();return r.top>=bounds.top&&r.bottom<=bounds.bottom});const r=option.getBoundingClientRect();return {x:r.left+15,y:r.top+10};})()`);
  await send('Input.dispatchMouseEvent',{type:'mouseMoved',...option});await tick();await stable(before,label+' hover');
  await key('Escape');await wait("!document.querySelector('[role=listbox]')");await stable(before,label+' Escape');
  await click(selector);await wait("!!document.querySelector('[role=listbox]')");await key('Enter');await wait("!document.querySelector('[role=listbox]')");await stable(before,label+' select');
 }
 const folder=path.resolve(__dirname,'../backend/data/control-regression');fs.mkdirSync(folder,{recursive:true});await send('Runtime.enable');await send('Page.enable');
 for(const [mode,width,height] of [['desktop',1440,1000],['mobile',390,844]]){
  await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});await send('Page.navigate',{url:'http://127.0.0.1:5174/qa/controls.html'});await wait("!!document.querySelector('[aria-label=\"Header menu\"]')");
  assert.equal(await evaluate("document.querySelectorAll('select').length"),0);
  await prepare('[aria-label="Filter column for Fixture"]');await checkMenu('[aria-label="Filter column for Fixture"]',mode+' table column');
  await click('[aria-label="Filter column for Fixture"]');await click('[role=option][data-value="2"]');await checkMenu('[aria-label="Filter value for Fixture"]',mode+' table values');
  const beforeButtons=await snapshot();await click('.table-sort');await stable(beforeButtons,mode+' sort button');await click('.table-controls .link');await stable(beforeButtons,mode+' reset button');
  await checkMenu('[aria-label="Header menu"]',mode+' sticky header');
  await prepare('[aria-label="Nested menu"]');await checkMenu('[aria-label="Nested menu"]',mode+' nested scroller');
  await prepare('#open-dialog');await click('#open-dialog');await wait("!!document.querySelector('dialog[open]')");await prepare('[aria-label="Dialog menu"]');await checkMenu('[aria-label="Dialog menu"]',mode+' dialog menu');
  await prepare('.calendar-toggle');const beforeCalendar=await snapshot();await click('.calendar-toggle');await wait("!!document.querySelector('.custom-date-popup')");await stable(beforeCalendar,mode+' calendar open');await checkMenu('[aria-label="Calendar year"]',mode+' nested calendar menu');await key('Escape');await wait("!document.querySelector('.custom-date-popup')");await stable(beforeCalendar,mode+' calendar Escape');
  assert.equal(await evaluate("document.querySelector('#submissions').textContent"),'0','A dropdown/button unexpectedly submitted its enclosing form');
  await click('.drawer-header .button');await prepare('[aria-label="Filter column for Fixture"]');await click('[aria-label="Filter column for Fixture"]');const screenshot=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(folder,mode+'.png'),Buffer.from(screenshot.data,'base64'));await key('Escape');
 }
 assert.deepEqual(errors,[]);fs.writeFileSync(path.join(folder,'results.json'),JSON.stringify({passed:true,checks},null,2));console.log('PASS: '+checks.length+' scroll/interaction checks across desktop and mobile; custom styles, viewport bounds, nested scrollers, calendar/dialog menus and no accidental form submissions.');socket.close();
}
main().catch(error=>{console.error(error);process.exit(1);});

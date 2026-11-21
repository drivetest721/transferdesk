import {backendUrl} from './config.mjs';
import {pageContext} from './page-context.mjs';
import {SyncController} from './sync-controller.mjs';
import {parseFixture} from './provider.mjs';

const PREFIX='/api/qbo/pending-observations';
const read=async key=>(await chrome.storage.session.get(key))[key];
const write=async(key,value)=>chrome.storage.session.set({[key]:value});
const revisions=new Map();
const passivePorts=new Map();
async function api(path,body){
 const config=await chrome.storage.session.get(['pendingToken','pendingBackend']);
 if(!config.pendingToken)throw Error('Pair the extension with the application first.');
 const base=backendUrl(config.pendingBackend||'http://localhost:8000');
 const response=await fetch(base+PREFIX+path,{method:body?'POST':'GET',credentials:'omit',redirect:'error',cache:'no-store',headers:{'Content-Type':'application/json','X-Transfer-Desk-Extension':chrome.runtime.getURL('').replace(/\/$/,''),Authorization:'Bearer '+config.pendingToken},...(body?{body:JSON.stringify(body)}:{})});
 const result=await response.json();if(!response.ok){if(response.status===401&&(await read('pendingToken'))===config.pendingToken)await chrome.storage.session.remove('pendingToken');throw Error(typeof result.detail==='string'?result.detail:'The local application rejected the observation. Check fields and permissions.');}return result;
}
async function setState(tabId,state){await write('tab:'+tabId,state);await chrome.action.setBadgeText({tabId,text:state.status==='ERROR'?'!':state.status==='PARTIAL'?'...':state.status==='SYNCED'?'OK':''});}
const shared=new SyncController({api,read:key=>read('sync:'+key),write:(key,value)=>write('sync:'+key,value)});
async function snapshot(message,sender,manual=false){
 if(!sender.tab||sender.frameId!==0||pageContext(sender.url||sender.tab.url).mode!=='mock')throw Error('Only the configured local mock Banking page can supply observations.');
 const tabId=sender.tab.id,revision=(revisions.get(tabId)||0)+1;revisions.set(tabId,revision);
 const event={url:sender.url||sender.tab.url,ready:message.ready===true,realm_id:typeof message.realm_id==='string'?message.realm_id.slice(0,40):'',qbo_bank_account_id:typeof message.qbo_bank_account_id==='string'?message.qbo_bank_account_id.slice(0,80):'',text:typeof message.text==='string'?message.text:'',fail_next:message.fail_next===true};
 if(!event.ready){await setState(tabId,{status:message.error?'ERROR':'WAITING FOR DATA',mode:'mock',error:message.error||'',realm_id:event.realm_id,qbo_bank_account_id:event.qbo_bank_account_id});return;}
 try{parseFixture(event.text);}catch(error){await setState(tabId,{status:'ERROR',mode:'mock',error:error.message});throw error;}
 await write('snapshot:'+tabId,event);
 const settings=await chrome.storage.local.get(['mockAutoSync','autoMatch']);
 if(!settings.mockAutoSync&&!manual){const paired=!!(await read('pendingToken'));await setState(tabId,{status:paired?'CONNECTED':'ERROR',mode:'mock',realm_id:event.realm_id,qbo_bank_account_id:event.qbo_bank_account_id,error:paired?'Automatic mock sync is paused. Enable it or use Sync Now.':'Pair the extension with the application first.'});return;}
 // Each per-tab controller owns its notification target; backend idempotency protects cross-tab retries.
 return shared.run(event,{manual,autoMatch:settings.autoMatch!==false,notify:state=>{if(revisions.get(tabId)===revision)setState(tabId,state).catch(()=>{});}});
}
async function detect(tabId,url,loading=false){
 const context=pageContext(url);
 if(context.mode==='mock'&&loading){revisions.set(tabId,(revisions.get(tabId)||0)+1);await chrome.storage.session.remove('snapshot:'+tabId);return setState(tabId,{mode:'mock',status:'WAITING FOR DATA'});}
 if(context.mode==='live-disabled'&&context.banking&&(await read('passive:'+tabId))){if(loading){await setState(tabId,{mode:'passive',status:'WAITING FOR DATA',error:'Refresh observed. Waiting for verified pending response pages.'});}return;}
 if(context.mode==='live-disabled'&&context.banking){await setState(tabId,{mode:'passive',status:'CONNECTED',error:'Passive observer is stopped. Open Inspect and start capture for the configured sandbox bank.'});return;}
 if(context.mode!=='mock'){if(await read('passive:'+tabId))await stopPassive(tabId);revisions.set(tabId,(revisions.get(tabId)||0)+1);await chrome.storage.session.remove('snapshot:'+tabId);return setState(tabId,{mode:context.mode,status:context.mode==='live-disabled'&&context.banking?'LIVE COLLECTION NOT AUTHORIZED':'WAITING FOR BANKING PAGE',error:context.mode==='live-disabled'?'Real QBO collection is disabled. No page data or credentials are accessed.':''});}
}
chrome.tabs.onUpdated.addListener((id,change,tab)=>{if(change.url||change.status==='loading')detect(id,change.url||tab.url,change.status==='loading').catch(()=>{});});
chrome.tabs.onActivated.addListener(async({tabId})=>{const tab=await chrome.tabs.get(tabId);if(pageContext(tab.url).mode!=='mock')await detect(tabId,tab.url);});
chrome.tabs.onRemoved.addListener(id=>{revisions.delete(id);stopPassive(id).catch(()=>{});chrome.storage.session.remove(['tab:'+id,'snapshot:'+id]);});
chrome.runtime.onMessage.addListener((message,sender,reply)=>{
 if(message.type==='MOCK_BANKING_SNAPSHOT'){snapshot(message,sender).then(value=>reply({ok:true,value})).catch(error=>reply({ok:false,error:error.message}));return true;}
 if(sender.tab&&!sender.url?.startsWith(chrome.runtime.getURL('')))return; // Only this extension's own UI can invoke controls.
 (async()=>{
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});if(!tab)return {status:'WAITING FOR BANKING PAGE'};
  if(message.type==='PASSIVE_START'){
   if(message.confirmed_pending_view!==true)throw Error('Confirm that Pending / For review is open with search/date filters cleared.');
   if(!pageContext(tab.url).banking||pageContext(tab.url).mode!=='live-disabled')throw Error('Open the QBO Banking / Pending page first.');
   const status=await api('/status'),scope=status.passive_capture;
   if(!scope?.ready)throw Error(scope?.reason||'Configure the authorized sandbox realm and bank in the backend first.');
   await write('passive:'+tab.id,scope);await configurePassive(tab.id);
   return await read('tab:'+tab.id);
  }
  if(message.type==='PASSIVE_STOP'){await stopPassive(tab.id);return {status:'CONNECTED',mode:'passive',error:'Passive response capture stopped.'};}
  if(message.type==='SYNC_PASSIVE_NOW'){
   if(!(await read('passive:'+tab.id)))throw Error('Start passive capture on this tab first.');
   const event=await read('passive-snapshot:'+tab.id);if(!event)throw Error('No verified pending response captured. Keep Inspect open and refresh QBO manually.');
   await syncPassive(tab.id,event,true);return await read('tab:'+tab.id);
  }
  if(message.type==='GET_BROWSER_STATUS'){if(pageContext(tab.url).mode!=='mock')await detect(tab.id,tab.url);return {...(await read('tab:'+tab.id)||{status:'WAITING FOR DATA',mode:'mock'}),passive_armed:!!(await read('passive:'+tab.id)),saved_capture:!!(await read('passive-snapshot:'+tab.id))};}
  if(message.type==='SYNC_MOCK_NOW'){
   if(pageContext(tab.url).mode!=='mock')throw Error('LIVE COLLECTION NOT AUTHORIZED. Open the local mock Banking page.');
   const event=await read('snapshot:'+tab.id);if(!event){await chrome.tabs.sendMessage(tab.id,{type:'COLLECT_MOCK_NOW'});return {status:'WAITING FOR DATA'};}
   await snapshot(event,{tab,url:tab.url,frameId:0},true);return await read('tab:'+tab.id);
  }
  if(message.type==='MOCK_SETTINGS_CHANGED'){if(pageContext(tab.url).mode==='mock')await chrome.tabs.sendMessage(tab.id,{type:'COLLECT_MOCK_NOW'});return {ok:true};}
  throw Error('Unsupported extension action');
 })().then(value=>reply({ok:true,value})).catch(error=>reply({ok:false,error:error.message}));return true;
});

async function configurePassive(tabId){
 const armed=await read('passive:'+tabId),port=passivePorts.get(tabId);if(!armed){port?.postMessage({type:'CONFIG',enabled:false});return;}
 const tab=await chrome.tabs.get(tabId),status=await api('/status'),scope=status.passive_capture;
 if(pageContext(tab.url).mode!=='live-disabled'||!pageContext(tab.url).banking||!scope?.ready||scope.realm_id!==armed.realm_id||scope.qbo_bank_account_id!==armed.qbo_bank_account_id){await stopPassive(tabId);throw Error('Passive source scope changed or is not enabled. Start a new verified capture.');}
 port?.postMessage({type:'CONFIG',enabled:true,scope});
 await setState(tabId,{status:port?'WAITING FOR DATA':'WAITING FOR DEVTOOLS',mode:'passive',realm_id:scope.realm_id,qbo_bank_account_id:scope.qbo_bank_account_id,error:port?'On Pending / For review, clear filters and refresh QBO manually. Only responses from this browsing session are read.':'Open Inspect / DevTools, then refresh QBO manually. No request will be issued by the extension.'});
}
async function stopPassive(tabId){await chrome.storage.session.remove(['passive:'+tabId,'passive-snapshot:'+tabId]);await setState(tabId,{status:'CONNECTED',mode:'passive',error:'Passive response capture stopped.'});}
async function syncPassive(tabId,event,manual=false){
 const armed=await read('passive:'+tabId);if(!armed||event.realm_id!==armed.realm_id||event.qbo_bank_account_id!==armed.qbo_bank_account_id)throw Error('Observed response does not belong to the armed sandbox scope.');
 const tab=await chrome.tabs.get(tabId),revision=(revisions.get(tabId)||0)+1;revisions.set(tabId,revision);
 const source={text:event.text,realm_id:event.realm_id,qbo_bank_account_id:event.qbo_bank_account_id,ready:true,mode:'passive',acquisition:'devtools-response',url:tab.url};
 parseFixture(source.text);await write('passive-snapshot:'+tabId,source);
 const settings=await chrome.storage.local.get('autoMatch');
 return shared.run(source,{manual,autoMatch:settings.autoMatch!==false,notify:state=>{if(revisions.get(tabId)===revision)setState(tabId,state).catch(()=>{});}});
}
chrome.runtime.onConnect.addListener(port=>{
 if(port.name!=='passive-qbo'||port.sender?.url!==chrome.runtime.getURL('devtools.html')){port.disconnect();return;}
 let tabId;
 port.onMessage.addListener(message=>{(async()=>{
  if(message.type==='HELLO'){
   if(!Number.isInteger(message.tab_id))throw Error('Invalid inspected tab');tabId=message.tab_id;passivePorts.set(tabId,port);await configurePassive(tabId);return;
  }
  if(tabId==null||passivePorts.get(tabId)!==port)throw Error('Unregistered DevTools observer');
  if(message.type==='NAVIGATED'){revisions.set(tabId,(revisions.get(tabId)||0)+1);await chrome.storage.session.remove('passive-snapshot:'+tabId);await configurePassive(tabId);return;}
  if(message.type==='CAPTURE_ERROR'){await stopPassive(tabId);await setState(tabId,{status:'ERROR',mode:'passive',error:String(message.error||'Response validation failed').slice(0,500)});return;}
  if(message.type==='CAPTURE')await syncPassive(tabId,message.event);
 })().catch(async error=>{if(tabId!=null){await stopPassive(tabId).catch(()=>{});await setState(tabId,{status:'ERROR',mode:'passive',error:error.message});}});});
 port.onDisconnect.addListener(()=>{if(tabId!=null&&passivePorts.get(tabId)===port){passivePorts.delete(tabId);revisions.set(tabId,(revisions.get(tabId)||0)+1);chrome.storage.session.remove('passive-snapshot:'+tabId);setState(tabId,{status:'WAITING FOR DEVTOOLS',mode:'passive',error:'Inspect closed or observer disconnected. Reopen Inspect and refresh manually.'}).catch(()=>{});}});
});

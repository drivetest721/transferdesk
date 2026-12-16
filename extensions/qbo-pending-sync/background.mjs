import {backendUrl} from './config.mjs';
import {pageContext,realmFromUrl,scopeAllows} from './page-context.mjs';
import {SyncController} from './sync-controller.mjs';
import {parseFixture} from './provider.mjs';

const PREFIX='/api/qbo/pending-observations';
const read=async key=>(await chrome.storage.session.get(key))[key];
const write=async(key,value)=>chrome.storage.session.set({[key]:value});
const revisions=new Map();
const passivePorts=new Map();
const pendingCaptures=new Map();
async function api(path,body){
 const config=await chrome.storage.session.get(['pendingToken','pendingBackend']);
 if(!config.pendingToken)throw Error('Pair the extension with the application first.');
 const base=backendUrl(config.pendingBackend||'https://transferdesk.accuvelocity.in');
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
 const settings=await chrome.storage.local.get(['mockAutoSync']);
 if(!settings.mockAutoSync&&!manual){const paired=!!(await read('pendingToken'));await setState(tabId,{status:paired?'CONNECTED':'ERROR',mode:'mock',realm_id:event.realm_id,qbo_bank_account_id:event.qbo_bank_account_id,error:paired?'Automatic mock sync is paused. Enable it or use Sync Now.':'Pair the extension with the application first.'});return;}
 // Each per-tab controller owns its notification target; backend idempotency protects cross-tab retries.
 return shared.run(event,{manual,autoMatch:true,notify:state=>{if(revisions.get(tabId)===revision)setState(tabId,state).catch(()=>{});}});
}
async function detect(tabId,url,loading=false){
 const context=pageContext(url);
 if(context.mode==='mock'&&loading){revisions.set(tabId,(revisions.get(tabId)||0)+1);await chrome.storage.session.remove('snapshot:'+tabId);return setState(tabId,{mode:'mock',status:'WAITING FOR DATA'});}
 if(context.mode==='live-disabled'&&context.banking&&(await read('passive:'+tabId))){if(loading){await setState(tabId,{mode:'passive',status:'WAITING FOR DATA',error:'Refresh observed. Waiting for verified pending response pages.'});}return;}
 if(context.mode==='live-disabled'&&context.banking){const previous=await read('tab:'+tabId)||{},realm=await read('realm:'+tabId);const retained=previous.realm_id===realm?previous:{};await setState(tabId,{...retained,mode:'passive',status:retained.status==='ERROR'?'ERROR':retained.complete?'SYNCED':'CONNECTED',error:retained.status==='ERROR'?retained.error:'Capture is stopped. Select Start capture.'});return;}
 if(context.mode!=='mock'){if(await read('passive:'+tabId))await stopPassive(tabId);revisions.set(tabId,(revisions.get(tabId)||0)+1);await chrome.storage.session.remove('snapshot:'+tabId);return setState(tabId,{mode:context.mode,status:context.mode==='live-disabled'&&context.banking?'LIVE COLLECTION NOT AUTHORIZED':'WAITING FOR BANKING PAGE',error:context.mode==='live-disabled'?'Real QBO collection is disabled. No page data or credentials are accessed.':''});}
}
async function trackRealm(tabId,url){
 // The QBO Company ID comes only from explicit URLs such as /app/switchCompany?companyId=...
 const realm=realmFromUrl(url);
 if(realm){if((await read('realm:'+tabId))!==realm){await write('realm:'+tabId,realm);await configurePassive(tabId).catch(()=>{});}return;}
 if(pageContext(url).mode!=='live-disabled')await chrome.storage.session.remove('realm:'+tabId);
}
chrome.tabs.onUpdated.addListener((id,change,tab)=>{if(change.url)trackRealm(id,change.url).catch(()=>{});if(change.url||change.status==='loading')detect(id,change.url||tab.url,change.status==='loading').catch(()=>{});});
chrome.tabs.onActivated.addListener(async({tabId})=>{const tab=await chrome.tabs.get(tabId);if(pageContext(tab.url).mode!=='mock')await detect(tabId,tab.url);});
chrome.tabs.onRemoved.addListener(id=>{revisions.delete(id);stopPassive(id).catch(()=>{});chrome.storage.session.remove(['tab:'+id,'snapshot:'+id,'realm:'+id,'unrecognized:'+id,'seen:'+id]);});
chrome.runtime.onMessage.addListener((message,sender,reply)=>{
 if(message.type==='MOCK_BANKING_SNAPSHOT'){snapshot(message,sender).then(value=>reply({ok:true,value})).catch(error=>reply({ok:false,error:error.message}));return true;}
 if(sender.tab&&!sender.url?.startsWith(chrome.runtime.getURL('')))return; // Only this extension's own UI can invoke controls.
 (async()=>{
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});if(!tab)return {status:'WAITING FOR BANKING PAGE'};
  if(message.type==='PASSIVE_START'){
   if(message.confirmed_pending_view!==true)throw Error('Confirm that Pending / For review is open with search/date filters cleared.');
   if(!pageContext(tab.url).banking||pageContext(tab.url).mode!=='live-disabled')throw Error('Open the QBO Banking / Pending page first.');
   const status=await api('/capture-context'),scope=status.passive_capture;
   if(!scope?.ready)throw Error(scope?.reason||'No company or bank is configured for capture. Add it to customers.json and run sync-config.');
   await write('passive:'+tab.id,{scopes:scope.scopes,reset_at:status.data_reset_at||''});await configurePassive(tab.id);
   return await read('tab:'+tab.id);
  }
  if(message.type==='PASSIVE_STOP'){await stopPassive(tab.id);return {status:'CONNECTED',mode:'passive',error:'Passive response capture stopped.'};}
  if(message.type==='SYNC_PASSIVE_NOW'){
   if(!(await read('passive:'+tab.id)))throw Error('Start passive capture on this tab first.');
   const event=await read('passive-snapshot:'+tab.id);if(!event)throw Error('No verified pending response captured yet. Open the For review list of the bank in QBO.');
   await syncPassive(tab.id,event,true);return await read('tab:'+tab.id);
  }
  if(message.type==='GET_BROWSER_STATUS'){
   if(pageContext(tab.url).mode!=='mock')await detect(tab.id,tab.url);
   const armed=await read('passive:'+tab.id),realm=await read('realm:'+tab.id)||null;
   const company=armed?.scopes?.find(s=>s.realm_id===realm);
   return {...(await read('tab:'+tab.id)||{status:'WAITING FOR DATA',mode:'mock'}),passive_armed:!!armed,saved_capture:!!(await read('passive-snapshot:'+tab.id)),
    tab_realm:realm,tab_company:company?.company||null,tab_company_configured:!!company,configured_companies:(armed?.scopes||[]).map(s=>({company:s.company,realm_id:s.realm_id,banks:s.banks.length})),
    unrecognized_paths:await read('unrecognized:'+tab.id)||[],seen_responses:await read('seen:'+tab.id)||[]};
  }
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
 const armed=await read('passive:'+tabId),port=passivePorts.get(tabId),realm=await read('realm:'+tabId)||null;
 if(!armed){port?.postMessage({type:'CONFIG',enabled:false,tab_realm:realm});return;}
 const tab=await chrome.tabs.get(tabId),status=await api('/capture-context'),scope=status.passive_capture;
 if((armed.reset_at||'')!==(status.data_reset_at||'')){await stopPassive(tabId);throw Error('Transaction data was reset. Pair the extension again and start a new capture.');}
 if(pageContext(tab.url).mode!=='live-disabled'||!scope?.ready){await stopPassive(tabId);throw Error(scope?.reason||'Capture scope is no longer available. Start a new capture.');}
 // Scopes are refreshed from the backend each time; removed banks stop being accepted.
 await write('passive:'+tabId,{scopes:scope.scopes,reset_at:armed.reset_at||''});
 port?.postMessage({type:'CONFIG',enabled:true,scopes:scope.scopes,tab_realm:realm});
 const company=scope.scopes.find(s=>s.realm_id===realm);
 const where=!realm?'Company not identified yet: open it through Switch company (URL shows companyId=...), then go to Banking.':!company?`Company ${realm} is not configured for capture.`:`Company ${company.company} (${realm}).`;
 await setState(tabId,{status:port?'WAITING FOR DATA':'WAITING FOR QBO PAGE',mode:'passive',company:company?.company,realm_id:realm||'',error:(port?'On For review, clear filters; rows already shown are saved, then page through with ›. ':'Refresh the QBO page once (F5) so the extension can read it. ')+where});
}
async function stopPassive(tabId){for(const [key,value] of pendingCaptures){if(key.startsWith(tabId+'|')){clearTimeout(value.timer);pendingCaptures.delete(key);}}const previous=await read('tab:'+tabId)||{};await chrome.storage.session.remove(['passive:'+tabId,'passive-snapshot:'+tabId]);await setState(tabId,{...previous,status:previous.complete?'SYNCED':'CONNECTED',mode:'passive',error:'Passive response capture stopped.'});}
async function syncPassive(tabId,event,manual=false){
 const armed=await read('passive:'+tabId);if(!armed||!scopeAllows(armed.scopes,event.realm_id,event.qbo_bank_account_id))throw Error('Observed response does not belong to a configured company and bank.');
 const status=await api('/capture-context');
 if((armed.reset_at||'')!==(status.data_reset_at||'')){await stopPassive(tabId);throw Error('Transaction data was reset. Pair the extension again and start a new capture.');}
 const tab=await chrome.tabs.get(tabId),revision=(revisions.get(tabId)||0)+1;revisions.set(tabId,revision);
 const source={text:event.text,realm_id:event.realm_id,qbo_bank_account_id:event.qbo_bank_account_id,ready:true,mode:'passive',acquisition:'page-response',url:tab.url};
 parseFixture(source.text);await write('passive-snapshot:'+tabId,source);
 // Complete captures start matching according to the saved company setting.
 return shared.run(source,{manual,autoMatch:true,notify:state=>{if(revisions.get(tabId)===revision)setState(tabId,state).catch(()=>{});}});
}
// Each QBO page (top frame) connects from qbo-capture.js; no DevTools needed.
chrome.runtime.onConnect.addListener(port=>{
 const sender=port.sender;
 if(port.name!=='passive-qbo-page'||sender?.id!==chrome.runtime.id||!sender.tab||sender.frameId!==0||pageContext(sender.url||'').mode!=='live-disabled'){port.disconnect();return;}
 const tabId=sender.tab.id;passivePorts.set(tabId,port);
 port.onMessage.addListener(message=>{(async()=>{
  if(passivePorts.get(tabId)!==port)throw Error('Unregistered QBO page observer');
  if(message.type==='HELLO'){
   if(/^\d{1,40}$/.test(String(message.realm||'')))await write('realm:'+tabId,message.realm);
   // Answer at once from the saved scope so early QBO responses are not missed; then refresh it.
   const armed=await read('passive:'+tabId),realm=await read('realm:'+tabId)||null;
   port.postMessage(armed?{type:'CONFIG',enabled:true,scopes:armed.scopes,tab_realm:realm}:{type:'CONFIG',enabled:false,tab_realm:realm});
   await configurePassive(tabId);return;
  }
  if(message.type==='REALM'){if(/^\d{1,40}$/.test(String(message.realm||''))&&(await read('realm:'+tabId))!==message.realm){await write('realm:'+tabId,message.realm);await configurePassive(tabId);}return;}
  if(message.type==='SEEN'){const s=message.summary||{};const line=[s.kind||'?',s.note||'',s.rows!=null?s.rows+' rows':'',s.params?.length?'url params: '+s.params.join(', '):'',s.top_keys?.length?'keys: '+s.top_keys.join(', '):'',s.data_keys?.length?'data keys: '+s.data_keys.join(', '):'',s.arrays?.length?'arrays: '+s.arrays.join(', '):'',s.row_keys?.length?'row keys: '+s.row_keys.join(', '):''].filter(Boolean).join(' | ').slice(0,1500);const list=(await read('seen:'+tabId)||[]).slice(-19);await write('seen:'+tabId,[...list,new Date().toLocaleTimeString()+'  '+line]);return;}
  if(message.type==='UNRECOGNIZED'){const list=await read('unrecognized:'+tabId)||[];const path=String(message.path||'').slice(0,200);if(path&&!list.includes(path)&&list.length<10)await write('unrecognized:'+tabId,[...list,path]);return;}
  if(message.type==='CAPTURE_ERROR'){await stopPassive(tabId);await setState(tabId,{status:'ERROR',mode:'passive',error:String(message.error||'Response validation failed').slice(0,500)});return;}
  if(message.type==='CAPTURE'){
   // Each event contains the whole sweep so far. Supersede unsent partial
   // snapshots instead of uploading every page while the user pages quickly.
   const key=tabId+'|'+message.event.realm_id+'|'+message.event.qbo_bank_account_id;
   const prior=pendingCaptures.get(key);
   if(prior)clearTimeout(prior.timer);
   const timer=setTimeout(()=>{
    pendingCaptures.delete(key);
    syncPassive(tabId,message.event).catch(async error=>{
     await setState(tabId,{status:'ERROR',mode:'passive',error:error.message}).catch(()=>{});
    });
   },message.event.complete?100:400);
   pendingCaptures.set(key,{timer});
  }
 })().catch(async error=>{await stopPassive(tabId).catch(()=>{});await setState(tabId,{status:'ERROR',mode:'passive',error:error.message}).catch(()=>{});});});
 // A reload or navigation disconnects the old page; the new page connects again.
 port.onDisconnect.addListener(()=>{if(passivePorts.get(tabId)===port)passivePorts.delete(tabId);});
});

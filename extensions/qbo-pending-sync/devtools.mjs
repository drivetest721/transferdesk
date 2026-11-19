import {PassivePages,responseKind} from './passive-provider.mjs';

let port,collector=null,generation=0;
function connect(){
 port=chrome.runtime.connect({name:'passive-qbo'});
 port.onMessage.addListener(message=>{if(message.type==='CONFIG'){if(message.enabled&&collector&&collector.scope.realm_id===message.scope.realm_id&&collector.scope.qbo_bank_account_id===message.scope.qbo_bank_account_id)return;generation++;collector=message.enabled?new PassivePages(message.scope):null;}});
 port.onDisconnect.addListener(()=>{collector=null;generation++;setTimeout(connect,1000);});
 port.postMessage({type:'HELLO',tab_id:chrome.devtools.inspectedWindow.tabId});
}
connect();
chrome.devtools.network.onNavigated.addListener(()=>{generation++;collector?.reset();try{port.postMessage({type:'NAVIGATED'});}catch{connect();}});
chrome.devtools.network.onRequestFinished.addListener(request=>{
 if(!collector||!responseKind(request.request?.url)||!['GET','POST'].includes(request.request?.method)||request.response?.status!==200)return;
 const mime=request.response?.content?.mimeType||'';if(!/json/i.test(mime))return;
 if(request.response.content.size>1024*1024){port.postMessage({type:'CAPTURE_ERROR',error:'Observed response exceeds 1 MB; no complete capture was declared.'});return;}
 const current=generation,active=collector,url=request.request.url;
 // getContent reads the browser's finished response. It does not issue/replay it.
 request.getContent((body,encoding)=>{
  if(current!==generation||active!==collector)return;
  try{
   if(chrome.runtime.lastError)throw Error('Chrome could not read the completed response. Refresh manually.');
   if(encoding==='base64')body=new TextDecoder().decode(Uint8Array.from(atob(body),c=>c.charCodeAt(0)));
   const event=active.accept(body,url);if(event)port.postMessage({type:'CAPTURE',event});
  }catch(error){collector=null;generation++;port.postMessage({type:'CAPTURE_ERROR',error:error.message});}
 });
});

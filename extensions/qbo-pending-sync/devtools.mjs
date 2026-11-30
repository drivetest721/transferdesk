import {PassivePages,responseKind,unrecognizedBankingPath,describeResponse} from './passive-provider.mjs';
import {realmFromUrl} from './page-context.mjs';

const RESPONSE_MAX=16*1024*1024;
let port,collector=null,generation=0,scopeKey='',tabRealm=null;
const reported=new Set();
function connect(){
 port=chrome.runtime.connect({name:'passive-qbo'});
 port.onMessage.addListener(message=>{
  if(message.type!=='CONFIG')return;
  if(message.tab_realm!==undefined)tabRealm=message.tab_realm||null;
  const key=message.enabled?JSON.stringify(message.scopes||[]):'';
  if(message.enabled&&collector&&key===scopeKey)return; // Keep accumulated pages when only the tab realm is refreshed.
  generation++;scopeKey=key;collector=message.enabled?new PassivePages(message.scopes||[]):null;
 });
 port.onDisconnect.addListener(()=>{collector=null;generation++;setTimeout(connect,1000);});
 port.postMessage({type:'HELLO',tab_id:chrome.devtools.inspectedWindow.tabId});
}
connect();
chrome.devtools.network.onNavigated.addListener(url=>{
 generation++;collector?.reset();
 // Leaving QBO (sign-out, Intuit sign-in, company picker) forgets the company.
 let onQbo=false;try{const u=new URL(url);onQbo=u.protocol==='https:'&&(u.hostname==='qbo.intuit.com'||u.hostname.endsWith('.qbo.intuit.com'));}catch{}
 const realm=realmFromUrl(url);if(realm)tabRealm=realm;else if(!onQbo)tabRealm=null;
 try{port.postMessage({type:'NAVIGATED',realm,left_qbo:!onQbo});}catch{connect();}
});
chrome.devtools.network.onRequestFinished.addListener(request=>{
 const url=request.request?.url;
 // Learn the active company only from explicit companyId/realmId values in QBO URLs.
 const seen=realmFromUrl(url);
 if(seen&&seen!==tabRealm){tabRealm=seen;try{port.postMessage({type:'REALM',realm:seen});}catch{}}
 if(!collector)return;
 const mime=request.response?.content?.mimeType||'';
 if(!responseKind(url)){
  const path=/json/i.test(mime)&&unrecognizedBankingPath(url);
  if(path&&!reported.has(path)){reported.add(path);try{port.postMessage({type:'UNRECOGNIZED',path});}catch{}}
  return;
 }
 if(!['GET','POST'].includes(request.request?.method)||request.response?.status!==200||!/json/i.test(mime)){try{port.postMessage({type:'SEEN',summary:{kind:responseKind(url),note:`skipped: method ${request.request?.method}, status ${request.response?.status}, type ${mime||'none'}`}});}catch{}return;}
 if(request.response.content.size>RESPONSE_MAX){port.postMessage({type:'CAPTURE_ERROR',error:'Observed response exceeds 16 MB; no complete capture was declared.'});return;}
 const current=generation,active=collector,realm=tabRealm;
 // getContent reads the browser's finished response. It does not issue/replay it.
 request.getContent((body,encoding)=>{
  if(current!==generation||active!==collector)return;
  try{
   if(chrome.runtime.lastError)throw Error('Chrome could not read the completed response. Refresh manually.');
   if(encoding==='base64')body=new TextDecoder().decode(Uint8Array.from(atob(body),c=>c.charCodeAt(0)));
   try{port.postMessage({type:'SEEN',summary:describeResponse(responseKind(url),body,url)});}catch{}
   const event=active.accept(body,url,{tabRealm:realm});if(event)port.postMessage({type:'CAPTURE',event});
  }catch(error){collector=null;generation++;scopeKey='';port.postMessage({type:'CAPTURE_ERROR',error:error.message});}
 });
});

import {PassivePages,responseKind,unrecognizedBankingPath,describeResponse} from './passive-provider.mjs';
import {realmFromUrl} from './page-context.mjs';
export {realmFromUrl};

export const RESPONSE_MAX=16*1024*1024;
const KEEP=40; // Responses this page already loaded, replayed when capture starts.

// Turns QBO responses copied from the user's own page into capture events.
// post(message) sends REALM / UNRECOGNIZED / SEEN / CAPTURE / CAPTURE_ERROR to the
// background worker. Nothing is sent before capture is started, except the
// company ID seen in QBO URLs and unrecognized banking paths (no values).
export function createObserver(post){
 let collector=null,scopeKey='',tabRealm=null;
 const reported=new Set(),loaded=[];
 function stop(error){collector=null;scopeKey='';post({type:'CAPTURE_ERROR',error});}
 function capture(r){
  if(!['GET','POST'].includes(r.method)||r.status!==200||!/json/i.test(r.mime||'')){post({type:'SEEN',summary:{kind:responseKind(r.url),note:`skipped: method ${r.method}, status ${r.status}, type ${r.mime||'none'}`}});return;}
  if(typeof r.body!=='string'){if(r.note==='too large')stop('Observed response exceeds 16 MB; no complete capture was declared.');else post({type:'SEEN',summary:{kind:responseKind(r.url),note:r.note||'body not readable'}});return;}
  if(r.body.length>RESPONSE_MAX){stop('Observed response exceeds 16 MB; no complete capture was declared.');return;}
  try{
   post({type:'SEEN',summary:describeResponse(responseKind(r.url),r.body,r.url)});
   const event=collector.accept(r.body,r.url,{tabRealm:r.realm??tabRealm});if(event)post({type:'CAPTURE',event});
  }catch(error){stop(error.message);}
 }
 return {
  config(message){
   if(message.tab_realm!==undefined)tabRealm=message.tab_realm||tabRealm;
   const key=message.enabled?JSON.stringify(message.scopes||[]):'';
   if(message.enabled&&collector&&key===scopeKey)return; // Keep accumulated pages when only the realm is refreshed.
   scopeKey=key;collector=message.enabled?new PassivePages(message.scopes||[]):null;
   // Starting capture also saves what the page already shows, so no refresh is needed.
   if(collector)for(const r of loaded){if(!collector)break;capture(r);}
  },
  reset(){collector=null;scopeKey='';},
  response(r){
   if(!r||typeof r.url!=='string')return;
   const seen=realmFromUrl(r.url);
   if(seen&&seen!==tabRealm){tabRealm=seen;post({type:'REALM',realm:seen});}
   if(!responseKind(r.url)){
    const path=/json/i.test(r.mime||'')&&unrecognizedBankingPath(r.url);
    if(collector&&path&&!reported.has(path)){reported.add(path);post({type:'UNRECOGNIZED',path});}
    return;
   }
   const entry={...r,realm:tabRealm};
   loaded.push(entry);if(loaded.length>KEEP)loaded.shift();
   if(collector)capture(entry);
  },
 };
}

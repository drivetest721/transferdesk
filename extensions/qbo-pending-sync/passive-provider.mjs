import {FixtureProvider,parseFixture,PASSIVE_MAX} from './provider.mjs';
import {isQboHost} from './page-context.mjs';

export const MAX_ROWS=2000;
export const SWEEP_WINDOW_MS=15*60*1000; // Time allowed to page through one bank's list.

export function responseKind(raw){
 try{const url=new URL(raw);if(!isQboHost(url))return null;
  // Observed live: /api/neo/v1/company/{realm}/olb/ng/getTransactions (27 Nov 2026).
  return (url.pathname.match(/^\/api\/neo\/v1\/company\/\d{1,40}\/olb\/ng\/(getTransactions|getInitialData)\/?$/)
   ||url.pathname.match(/^\/ats\/v1\/(?:[A-Za-z0-9_-]+\/)*banking\/(getTransactions|getInitialData)\/?$/))?.[1]||null;
 }catch{return null;}
}
// QBO JSON responses that look banking-related but are not allowlisted. Only the
// path is reported (no query, no body) so an adapter can be added deliberately.
export function unrecognizedBankingPath(raw){
 try{const url=new URL(raw);if(!isQboHost(url)||responseKind(raw))return null;
  return /bank|transaction|olb|feed/i.test(url.pathname)?url.pathname.slice(0,200):null;}catch{return null;}
}
// Structure-only summary of an allowlisted response for the popup: endpoint,
// row count and key NAMES. Never values, so no transaction data is displayed.
export function describeResponse(kind,text,rawUrl=''){
 let raw;try{raw=JSON.parse(text);}catch{return {kind,note:'not JSON'};}
 const data=raw&&typeof raw==='object'&&raw.data&&typeof raw.data==='object'?raw.data:raw;
 const rows=Array.isArray(data?.transactions)?data.transactions:Array.isArray(data?.items)?data.items:null;
 const arrays=Object.entries(data||{}).filter(([,v])=>Array.isArray(v)).map(([k,v])=>k+'['+v.length+']');
 let params=[];try{params=[...new URL(rawUrl).searchParams.keys()].slice(0,20);}catch{}
 return {kind,params,top_keys:Object.keys(raw||{}).slice(0,25),data_keys:data!==raw?Object.keys(data||{}).slice(0,25):[],arrays:arrays.slice(0,10),rows:rows?rows.length:null,row_keys:rows&&rows[0]&&typeof rows[0]==='object'?Object.keys(rows[0]).slice(0,40):[]};
}
const keyList=value=>Object.keys(value||{}).slice(0,40).join(', ')||'(none)';

function responseRealm(raw,data,url){
 const realms=[raw.realmId,data.realmId,raw.realm_id,data.realm_id,raw.companyRealmId,data.companyRealmId,raw.companyId,data.companyId,
  url.searchParams.get('realmId'),url.searchParams.get('realm_id'),url.searchParams.get('companyId'),url.pathname.match(/^\/api\/neo\/v1\/company\/(\d{1,40})\//)?.[1]].filter(v=>v!=null&&v!=='').map(String);
 if(new Set(realms).size>1)throw Error('The observed response names more than one company. Capture stopped; no company was guessed.');
 return realms[0]??null;
}

// Accumulates only response bodies already delivered to the human-driven page.
// No fetch, request replay, headers, cookies, script injection or browser commands.
// scopes: [{realm_id, banks:[{qbo_bank_account_id, currency}]}] from the backend
// configuration. One independent page sweep is kept per (company, bank).
export class PassivePages{
 constructor(scopes,{clock=()=>Date.now()}={}){this.scopes=Array.isArray(scopes)?scopes:[scopes];this.clock=clock;this.sweeps=new Map();}
 reset(){this.sweeps.clear();}
 scope(realm){return this.scopes.find(s=>s.realm_id===realm);}
 accept(text,rawUrl,{tabRealm=null}={}){
  const kind=responseKind(rawUrl);if(!kind)throw Error('Response endpoint is not allowlisted');
  const raw=parseFixture(text,PASSIVE_MAX),data=raw.data&&typeof raw.data==='object'?raw.data:raw,url=new URL(rawUrl);
  const observed=responseRealm(raw,data,url);
  if(observed&&tabRealm&&observed!==tabRealm)throw Error(`The response belongs to company ${observed}, but this tab was opened for company ${tabRealm}. Capture stopped.`);
  const realm=observed||tabRealm;
  if(kind==='getInitialData')return null;
  // QBO also issues filtered calls (e.g. txnFilter=READY_TO_POST) on the same
  // page. They are subsets, never the full pending list: ignore them entirely so
  // they cannot restart or complete a bank's sweep.
  const review=url.searchParams.get('reviewState');
  if(url.searchParams.get('txnFilter')||review&&review.toUpperCase()!=='PENDING')return null;
  if(!realm)throw Error('The QBO company could not be identified. Open it through Switch company (the URL shows companyId=...), then refresh Banking.');
  const scope=this.scope(realm);
  if(!scope)throw Error(`Company ${realm} is not configured for capture. Add it to customers.json and run sync-config.`);
  const rows=data.transactions??data.items;
  if(!Array.isArray(rows))throw Error(`Unsupported getTransactions response: no transactions/items array. Top-level keys: ${keyList(data)}.`);
  const bankIds=[url.searchParams.get('accountId'),data.qboAccountId,data.accountId,data.bankAccountId,...rows.map(r=>r.qboAccountId??r.accountId??r.bankAccountId)].filter(v=>v!=null&&v!=='').map(String);
  if(!bankIds.length&&!rows.length)return null; // An empty page names no bank; nothing to accumulate.
  if(new Set(bankIds).size!==1)throw Error('The observed page mixes or omits QBO bank accounts. Capture stopped.');
  const bank=bankIds[0];
  if(!scope.banks.some(b=>b.qbo_bank_account_id===bank))throw Error(`QBO account ${bank} of company ${realm} is not mapped. Add it to customers.json and run sync-config.`);
  const total=data.totalTransactionsCount??data.totalCount??data.total;
  if(!Number.isInteger(total)||total<0)throw Error(`Declared total is missing, so coverage cannot be verified. Top-level keys: ${keyList(data)}.`);
  if(total>MAX_ROWS)throw Error(`Declared total ${total} exceeds the ${MAX_ROWS}-row limit per bank. Capture is not complete.`);
  // QBO pages the list (50 rows per response) without stating page offsets, so
  // coverage is proven by identity: the sweep is complete when the distinct
  // QBO pending IDs received equal totalTransactionsCount. Page order and
  // repeats (scrolling back, refresh) do not matter.
  const key=realm+'|'+bank;let sweep=this.sweeps.get(key);
  const fresh=()=>({started:this.clock(),total:null,rows:new Map(),filtered:false});
  if(!sweep)this.sweeps.set(key,sweep=fresh());
  if(this.clock()-sweep.started>SWEEP_WINDOW_MS)this.sweeps.set(key,sweep=fresh());
  // A changed total means the pending list itself changed: start over.
  if(sweep.total!==null&&sweep.total!==total)this.sweeps.set(key,sweep=fresh());
  sweep.total=total;
  sweep.filtered ||= ['search','searchText','query','dateFrom','dateTo','fromDate','toDate'].some(k=>url.searchParams.get(k));
  const ids=new Set();
  for(const row of rows){
   const id=String(row.id??row.pendingId??row.source_pending_id??'');
   if(!/^[A-Za-z0-9:_.-]{1,128}$/.test(id))throw Error('An observed transaction lacks a valid pending identifier.');
   if(/^(POSTED|ADDED|EXCLUDED|DELETED)$/i.test(String(row.txnPostStatus||'')))throw Error('Response contains non-pending records. No posting state was inferred.');
   if(ids.has(id))throw Error('One QBO response repeats a pending identifier. Capture stopped; no duplicate was silently removed.');
   ids.add(id);sweep.rows.set(id,row); // The latest observation of an ID wins.
  }
  if(sweep.rows.size>total)throw Error(`Received ${sweep.rows.size} distinct pending IDs but QBO declares ${total}. Refresh to start a new capture.`);
  const complete=!sweep.filtered&&sweep.rows.size===total;
  const snapshot={realmId:realm,qboAccountId:bank,totalTransactionsCount:total,offset:0,hasMore:!complete,paginationGaps:!complete,capturedAt:new Date(this.clock()).toISOString(),transactions:[...sweep.rows.values()]};
  const encoded=JSON.stringify(snapshot);if(new TextEncoder().encode(encoded).length>PASSIVE_MAX)throw Error('Accumulated capture exceeds 16 MB. Capture is not complete.');
  return {text:encoded,realm_id:realm,qbo_bank_account_id:bank,ready:true,mode:'passive',acquisition:'devtools-response',complete,realm_source:observed?'response':'tab'};
 }
}

export class PassiveBrowserProvider extends FixtureProvider{
 maxBytes=PASSIVE_MAX;
 async collect_pending(text,context){
  const payload=await super.collect_pending(text,context);
  for(const row of payload.rows){row.currency ||= context.currency||'';if(!/^[A-Z]{3}$/.test(row.currency))throw Error('Currency must be observed or verified in the mapped bank configuration.');}
  return {...payload,capture_method:'PASSIVE_QBO_BROWSER',pending_view_confirmed:true};
 }
}

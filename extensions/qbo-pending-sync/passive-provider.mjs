import {FixtureProvider,parseFixture} from './provider.mjs';

export function responseKind(raw){
 try{const url=new URL(raw);if(url.protocol!=='https:'||!(url.hostname==='qbo.intuit.com'||url.hostname.endsWith('.qbo.intuit.com')))return null;
  return url.pathname.match(/^\/ats\/v1\/(?:[A-Za-z0-9_-]+\/)*banking\/(getTransactions|getInitialData)\/?$/)?.[1]||null;
 }catch{return null;}
}
function identity(raw,url,allowMissing=false){
 const data=raw.data&&typeof raw.data==='object'?raw.data:raw,u=new URL(url);
 const realms=[raw.realmId,data.realmId,raw.realm_id,data.realm_id,raw.companyRealmId,data.companyRealmId,u.searchParams.get('realmId'),u.searchParams.get('realm_id')].filter(v=>v!=null&&v!=='').map(String);
 if(!realms.length&&allowMissing)return {data,realm:null,url:u};
 if(new Set(realms).size!==1)throw Error('A single active Realm ID could not be verified from the observed response. No company was guessed.');
 return {data,realm:realms[0],url:u};
}

// Accumulates only response bodies already delivered to the human-driven page.
// No fetch, request replay, headers, cookies, script injection or browser commands.
export class PassivePages{
 constructor(scope,{clock=()=>Date.now()}={}){this.scope=scope;this.clock=clock;this.reset();}
 reset(){this.started=this.clock();this.total=null;this.positions=new Map();this.ids=new Map();this.bank=null;this.filtered=false;}
 accept(text,rawUrl){
  const kind=responseKind(rawUrl);if(!kind)throw Error('Response endpoint is not allowlisted');
  const raw=parseFixture(text),{data,realm,url}=identity(raw,rawUrl,kind==='getInitialData');
  if(realm===null)return null;
  if(realm!==this.scope.realm_id){this.reset();throw Error('Observed Realm ID differs from the authorized sandbox company. Capture stopped.');}
  if(kind==='getInitialData')return null;
  const rows=data.transactions??data.items;if(!Array.isArray(rows))throw Error('Observed response has no supported transactions/items array.');
  const bankIds=[data.qboAccountId,data.accountId,data.bankAccountId,...rows.map(r=>r.qboAccountId??r.accountId??r.bankAccountId)].filter(v=>v!=null&&v!=='').map(String);
  if(new Set(bankIds).size!==1||bankIds[0]!==this.scope.qbo_bank_account_id){this.reset();throw Error('Observed QBO bank is missing, ambiguous or outside the authorized sandbox bank. Capture stopped.');}
  const total=data.totalTransactionsCount;if(!Number.isInteger(total)||total<0||total>2000)throw Error('Declared total is missing or exceeds the 2,000-row ingestion limit. Capture is not complete.');
  let offset=data.offset??data.pageStart??url.searchParams.get('offset')??url.searchParams.get('pageStart');
  if(offset==null&&rows.length===total)offset=0;
  if(offset==null||!/^\d+$/.test(String(offset)))throw Error('Page offset is missing. Coverage cannot be verified; no complete snapshot was declared.');
  offset=Number(offset);if(offset+rows.length>total)throw Error('Observed page range exceeds declared total.');
  if(this.clock()-this.started>120000){this.reset();if(offset!==0)throw Error('Capture window expired. Refresh manually and start from the first page.');}
  // A first-page response starts a fresh sweep, including an SPA refresh.
  if(this.total!==null&&(this.total!==total||offset===0&&this.positions.has(0)))this.reset();
  this.total=total;this.bank=bankIds[0];
  this.filtered ||= ['search','searchText','query','dateFrom','dateTo','fromDate','toDate'].some(k=>url.searchParams.get(k));
  for(let i=0;i<rows.length;i++){
   const row=rows[i],id=String(row.id??row.pendingId??row.source_pending_id??'');
   if(!/^[A-Za-z0-9:_.-]{1,128}$/.test(id))throw Error('An observed transaction lacks a valid pending identifier.');
   if(/^(POSTED|ADDED|EXCLUDED|DELETED)$/i.test(String(row.txnPostStatus||'')))throw Error('Response contains non-pending records. No posting state was inferred.');
   if(this.ids.has(id)&&this.ids.get(id)!==offset+i)throw Error('Pending identifier repeated at different page positions. Refresh the capture; no duplicate was silently removed.');
   const prior=this.positions.get(offset+i);if(prior&&String(prior.id??prior.pendingId??prior.source_pending_id)!==id)throw Error('Page contents changed during collection. Refresh and start a new sweep.');
   this.ids.set(id,offset+i);this.positions.set(offset+i,row);
  }
  let complete=!this.filtered&&this.positions.size===total&&this.ids.size===total;
  for(let i=0;complete&&i<total;i++)if(!this.positions.has(i))complete=false;
  const snapshot={realmId:realm,qboAccountId:this.bank,totalTransactionsCount:total,offset:0,hasMore:!complete,paginationGaps:!complete,capturedAt:new Date(this.clock()).toISOString(),transactions:[...this.positions].sort((a,b)=>a[0]-b[0]).map(([,r])=>r)};
  const encoded=JSON.stringify(snapshot);if(new TextEncoder().encode(encoded).length>1024*1024)throw Error('Accumulated capture exceeds 1 MB. Capture is not complete.');
  return {text:encoded,realm_id:realm,qbo_bank_account_id:this.bank,ready:true,mode:'passive',acquisition:'devtools-response',complete};
 }
}

export class PassiveBrowserProvider extends FixtureProvider{
 async collect_pending(text,context){
  const payload=await super.collect_pending(text,context);
  for(const row of payload.rows){row.currency ||= context.currency||'';if(!/^[A-Z]{3}$/.test(row.currency))throw Error('Currency must be observed or verified in the mapped bank configuration.');}
  return {...payload,capture_method:'PASSIVE_QBO_BROWSER',pending_view_confirmed:true};
 }
}

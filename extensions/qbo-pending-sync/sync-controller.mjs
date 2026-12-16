import {MockBrowserProvider} from './provider.mjs';
import {PassiveBrowserProvider} from './passive-provider.mjs';
import {pageContext,selectMapping,scopeAllows} from './page-context.mjs';

function canonical(value){if(Array.isArray(value))return value.map(canonical);if(value&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));return value;}
export async function fingerprint(payload){
 const value={company:payload.company_id,realm:payload.realm_id,bank:payload.qbo_bank_account_id,rows:[...payload.rows].sort((a,b)=>a.source_pending_id.localeCompare(b.source_pending_id)),declared:payload.declared_total,offset:payload.page_start,more:payload.has_more,gaps:payload.pagination_gaps};
 const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(canonical(value))));
 return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
}

export class SyncController{
 constructor({api,read,write,notify=()=>{},clock=()=>Date.now()}){Object.assign(this,{api,read,write,notify,clock});this.queues=new Map();}
 run(event,{manual=false,autoMatch=true,notify=this.notify}={}){
  const key=JSON.stringify([event.mode||'mock',event.realm_id,event.qbo_bank_account_id]);
  const pending=(this.queues.get(key)||Promise.resolve()).catch(()=>{}).then(()=>this.sync(key,event,{manual,autoMatch,notify}));
  this.queues.set(key,pending);pending.finally(()=>{if(this.queues.get(key)===pending)this.queues.delete(key);}).catch(()=>{});return pending;
 }
 async sync(key,event,{manual,autoMatch,notify}){
  const passive=event.mode==='passive'&&event.acquisition==='page-response',mode=passive?'passive':'mock',captureMethod=passive?'PASSIVE_QBO_BROWSER':'MOCK_BROWSER';
  if(passive?pageContext(event.url).mode!=='live-disabled'||!pageContext(event.url).banking:pageContext(event.url).mode!=='mock')throw Error('LIVE COLLECTION NOT AUTHORIZED');
  if(!event.ready){notify({status:'WAITING FOR DATA',mode});return;}
  let record=await this.read(key)||{};
  try{
   const status=await this.api(passive?'/capture-context':'/status');
   const resetAt=status.data_reset_at||'';
   if((record.reset_at||'')!==resetAt)record={};
   if(passive&&(!status.passive_capture?.ready||!scopeAllows(status.passive_capture.scopes,event.realm_id,event.qbo_bank_account_id)))throw Error(`Company ${event.realm_id} / QBO account ${event.qbo_bank_account_id} is not configured for capture.`);
   if(!passive&&!status.mock_browser_enabled)throw Error('Enable QBO_PENDING_MOCK_ENABLED on the local test backend first.');
   const mapping=selectMapping(status.items,event.realm_id,event.qbo_bank_account_id);
   const payload=await new (passive?PassiveBrowserProvider:MockBrowserProvider)().collect_pending(event.text,{company_id:mapping.company_id,realm_id:mapping.realm_id,qbo_bank_account_id:mapping.qbo_bank_account_id,currency:mapping.currency});
   payload.rows.sort((a,b)=>a.source_pending_id.localeCompare(b.source_pending_id));
   const hash=await fingerprint(payload),same=record.fingerprint===hash;
   const fresh=same&&record.synced_at&&this.clock()-record.synced_at<60000;
   if(fresh&&!manual&&!record.match_error&&!event.fail_next){const skipped={...record.result,inserted:0,updated:0,unchanged:record.result.observed,duplicate_capture_prevented:true};notify({...skipped,status:record.result.complete?'SYNCED':'PARTIAL',mode,company:mapping.company,bank:mapping.bank,realm_id:mapping.realm_id,qbo_bank_account_id:mapping.qbo_bank_account_id,last_sync:new Date(record.synced_at).toISOString()});return skipped;}
   const batch=record.pending_hash===hash&&record.pending?{...payload,...record.pending}:payload;
   if(new TextEncoder().encode(JSON.stringify(batch)).length>4*1024*1024)throw Error('Normalized capture exceeds the local API limit of 4 MB.');
   const {batch_id,captured_at,source_file_digest}=batch;
   record={...record,reset_at:resetAt,pending:{batch_id,captured_at,source_file_digest},pending_hash:hash};await this.write(key,record);
   notify({status:'SYNCING',mode,company:mapping.company,bank:mapping.bank,realm_id:mapping.realm_id,qbo_bank_account_id:mapping.qbo_bank_account_id,currency:mapping.currency});
   if(event.fail_next&&!manual)throw Error('Simulated mock transport failure. Use Sync Now to retry the same batch.');
   const result=await this.api('/import',batch);
   record={fingerprint:hash,result,synced_at:this.clock(),match_error:false,reset_at:resetAt};await this.write(key,record);
   const summary={...result,status:result.complete?'SYNCED':'PARTIAL',mode,company:mapping.company,bank:mapping.bank,realm_id:mapping.realm_id,qbo_bank_account_id:mapping.qbo_bank_account_id,last_sync:new Date(record.synced_at).toISOString()};
   notify(summary);
   // Automatic processing waits for complete captures and respects saved company settings.
   if(autoMatch&&!passive&&result.observed>0&&result.complete){
    try{
     const refreshed=await this.api('/status');
     const companyIds=[...new Set([mapping.company_id,...refreshed.items.filter(m=>m.customer_id===mapping.customer_id&&m.capture_method===captureMethod&&m.complete&&!m.stale&&m.observed>0).map(m=>m.company_id)])];
     const runs=[];for(const company_id of companyIds){
      if(['queued','running','completed'].includes(refreshed.processing_states?.[company_id]?.status))continue;
      runs.push(await this.api('/match',{company_id,automatic:true,capture_method:captureMethod}));
     }
     summary.match_runs=runs;record.result={...result,match_runs:runs};await this.write(key,record);notify(summary);
    }catch(error){record.match_error=true;await this.write(key,record);notify({...summary,status:'ERROR',stage:'matching',error:'Observations saved, but matching could not start: '+error.message});}
   }
   return result;
  }catch(error){notify({status:'ERROR',mode,realm_id:event.realm_id,qbo_bank_account_id:event.qbo_bank_account_id,error:error.message});throw error;}
 }
}

// Acquisition is limited to user-selected JSON and explicitly labelled local mock pages.
export class PendingObservationProvider{
 get_company_accounts(){throw Error('Provider not implemented');}
 collect_pending(){throw Error('Provider not implemented');}
}
const MAX=16*1024*1024; // Raw QBO exports carry ~3 KB per row; normalized payloads stay far smaller.
export const PASSIVE_MAX=16*1024*1024; // Accumulated raw QBO pages (rows are ~3 KB each).
export function safe(value,depth=0){
 if(depth>12)throw Error('JSON nesting is too deep.');
 if(value&&typeof value==='object')for(const [key,item] of Object.entries(value)){
  if(/cookie|authorization|csrf|password|secret|access.?token|refresh.?token|api.?key|__proto__|constructor/i.test(key))throw Error('Remove authentication or browser-secret fields before importing.');
  safe(item,depth+1);
 }
}
export function parseFixture(text,max=MAX){
 if(new TextEncoder().encode(text).length>max)throw Error(`JSON exceeds ${Math.round(max/1024/1024)} MB.`);
 let value;try{value=JSON.parse(text);}catch{throw Error('File is not valid JSON.');}
 safe(value);if(!value||Array.isArray(value)||typeof value!=='object')throw Error('Expected a JSON object.');return value;
}
const str=(v,max=128)=>{if(v==null)return '';if(typeof v!=='string'&&typeof v!=='number')throw Error('Expected a text or identifier field.');const text=String(v);if(text.length>max)throw Error('A source field exceeds its length limit.');return text;};
const bool=v=>{if(v==null)return false;if(typeof v!=='boolean')throw Error('Flags must be true or false.');return v;};
function unwrap(value){return value.data&&typeof value.data==='object'?value.data:value;}
export class FixtureProvider extends PendingObservationProvider{
 get_company_accounts(metadata){const value=unwrap(metadata);const accounts=value.accounts??value.bankAccounts;if(!Array.isArray(accounts))throw Error('Metadata must contain an accounts array.');return accounts;}
 async collect_pending(text,context,metadataText=''){
  const original=parseFixture(text,this.maxBytes??MAX),value=unwrap(original);
  if((original.realmId??value.realmId)&&str(original.realmId??value.realmId)!==context.realm_id)throw Error('Fixture realm differs from the selected company.');
  const account=value.qboAccountId??value.accountId??value.bankAccountId;
  if(account!=null&&str(account)!==context.qbo_bank_account_id)throw Error('Fixture bank differs from the selected bank.');
  const source=value.transactions??value.items;
  if(!Array.isArray(source)||source.length>2000)throw Error('Expected transactions/items array with at most 2,000 rows.');
  let declared=value.totalTransactionsCount??null;
  if(metadataText){
   const metadata=parseFixture(metadataText),unwrapped=unwrap(metadata);
   if((metadata.realmId??unwrapped.realmId)&&str(metadata.realmId??unwrapped.realmId)!==context.realm_id)throw Error('Account metadata belongs to a different realm.');
   const found=this.get_company_accounts(metadata).filter(a=>str(a.id??a.accountId)===context.qbo_bank_account_id);
   if(found.length!==1)throw Error('Metadata must identify the selected account exactly once.');
   if(declared==null)declared=found[0].numTxnToReview??null;
  }
  if(declared!=null&&(!Number.isInteger(declared)||declared<0||declared>1000000))throw Error('Invalid declared transaction count.');
  const ids=new Set();
  const rows=source.map(row=>{
   const id=str(row.id??row.pendingId??row.source_pending_id);
   if(!/^[A-Za-z0-9:_.-]{1,128}$/.test(id)||ids.has(id))throw Error('Each pending row needs a distinct source ID. Equal amounts with different IDs remain distinct.');ids.add(id);
   const bankId=str(row.qboAccountId??row.accountId??row.bankAccountId??account??'');
   if(bankId&&bankId!==context.qbo_bank_account_id)throw Error('A transaction belongs to another bank.');
   const amount=str(row.amount??row.txnAmount,24);
   if(!/^-?\d{1,14}(?:\.\d{1,2})?$/.test(amount)||Number(amount)===0)throw Error('Use a nonzero signed amount with at most two decimal places.');
   const originalDay=row.olbTxnDate??row.txnDate??row.date;
   const sourceDay=str(originalDay,80),day=normalizeDate(originalDay);
   const description=str(row.origDescription??row.description,2000);if(!description.trim())throw Error('Original bank description is required.');
   const links=row.linkedTxns??[];if(!Array.isArray(links)||links.length>50)throw Error('Invalid linked transaction identifiers.');
   return {source_pending_id:id,qbo_bank_account_id:bankId,olb_txn_id:str(row.olbTxnId),olb_account_id:str(row.olbAccountId),txn_date:day,amount,currency:str(row.currency??row.addAsQboTxn?.currencyType?.isoCode,3),orig_description:description,display_description:str(row.description??row.displayDescription,2000),accept_type:str(row.acceptType,40),transfer_flag:bool(row.transfer??row.transferFlag),credit_card_payment:bool(row.creditCardPayment),category_id:str(row.categoryId??row.addAsQboTxn?.details?.[0]?.categoryId),rule_id:str(row.ruleId),rule_name:str(row.ruleName,200),category_source:str(row.categorySource,80),suggestion_confidence:str(row.suggestionConfidence,80),txn_post_status:str(row.txnPostStatus,80),assessment_status:status(row.assessmentStatus),linked_txns:links.map(v=>str(v&&typeof v==='object'?v.id??v.Id??v.TxnId??v.txnId:v)),linked_txn_details:links.filter(v=>v&&typeof v==='object'),olb_txn_date:sourceDay,olb_txn_create_date:str(row.olbTxnCreateDate,80),open_balance:row.openBalance==null?null:money(row.openBalance,true),add_as_qbo_txn:normalizeAdd(row.addAsQboTxn),match_transactions_map:boundedObject(row.matchTransactionsMap),txn_post_status_explanation:str(row.txnPostStatusExplanation,2000),enrichment_status:status(row.enrichmentStatus)};
  });
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))),v=>v.toString(16).padStart(2,'0')).join('');
  // Send only the identity fields: the backend schema rejects anything else (e.g. the bank currency used above).
  return {company_id:context.company_id,realm_id:context.realm_id,qbo_bank_account_id:context.qbo_bank_account_id,batch_id:crypto.randomUUID(),captured_at:value.capturedAt??original.capturedAt??new Date().toISOString(),capture_method:'USER_SUPPLIED_QBO_JSON',source_file_digest:hash,declared_total:declared,observed_item_count:rows.length,page_start:value.offset??value.pageStart??0,has_more:bool(value.hasMore),pagination_gaps:bool(value.paginationGaps),rows};
 }
}
export function createProvider(kind='fixture'){if(kind==='fixture')return new FixtureProvider();if(kind==='mock')return new MockBrowserProvider();if(kind==='future')return new FutureAuthorizedQBOProvider();throw Error('Live QBO capture is disabled pending authorization and technical review.');}

export function normalizeDate(value){
 let source=String(value??''),day;
 if(typeof value==='number'&&Number.isSafeInteger(value))day=new Date(value<1e11?value*1000:value).toISOString().slice(0,10);
 else {if(!/^\d{4}-\d{2}-\d{2}(?:$|T)/.test(source))throw Error('Transaction date must be an ISO date/timestamp or a Unix timestamp.');day=source.slice(0,10);if(source.length>10&&!Number.isFinite(Date.parse(source)))throw Error('Invalid source timestamp.');}
 if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!Number.isFinite(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day)throw Error('Invalid transaction date.');return day;
}
// QBO sends assessmentStatus as [{key,status,value}] and enrichmentStatus as an object.
function status(value){if(value==null)return '';if(typeof value==='string'){if(value.length>80)throw Error('A status field exceeds its length limit.');return value;}if(typeof value!=='object')throw Error('Invalid status field.');return boundedObject(Array.isArray(value)?{items:value}:value)&&value;}
function money(value,zero=false){const text=str(value,24);if(!/^-?\d{1,14}(?:\.\d{1,2})?$/.test(text)||!zero&&Number(text)===0)throw Error('Invalid signed financial amount.');return text;}
function boundedObject(value){if(value==null)return {};if(typeof value!=='object'||Array.isArray(value)||JSON.stringify(value).length>20000)throw Error('Invalid structured transaction evidence.');safe(value);return value;}
function normalizeAdd(value){if(value==null)return {};boundedObject(value);const details=value.details??[];if(!Array.isArray(details)||details.length>50)throw Error('Invalid addAsQboTxn details.');return {txnFdmName:str(value.txnFdmName,80),currency:str(value.currencyType?.isoCode,3),details:details.map(d=>Object.fromEntries(['categoryId','amount','description','classId','customerId'].filter(k=>d[k]!=null).map(k=>[k,d[k]])))};}
export class MockBrowserProvider extends FixtureProvider{
 async collect_pending(text,context){const raw=unwrap(parseFixture(text));if(!raw.realmId||!(raw.qboAccountId??raw.accountId??raw.bankAccountId))throw Error('Mock page must explicitly identify its realm and QBO bank account.');const payload=await super.collect_pending(text,context);return {...payload,capture_method:'MOCK_BROWSER'};}
}
export class FutureAuthorizedQBOProvider extends PendingObservationProvider{
 get_company_accounts(){throw Error('LIVE COLLECTION NOT AUTHORIZED');}
 collect_pending(){throw Error('LIVE COLLECTION NOT AUTHORIZED');}
}

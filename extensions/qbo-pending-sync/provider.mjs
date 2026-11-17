// Only offline fixture acquisition is implemented. No browser or QBO access.
export class PendingObservationProvider{
 get_company_accounts(){throw Error('Provider not implemented');}
 collect_pending(){throw Error('Provider not implemented');}
}
const MAX=1024*1024;
function safe(value,depth=0){
 if(depth>12)throw Error('JSON nesting is too deep.');
 if(value&&typeof value==='object')for(const [key,item] of Object.entries(value)){
  if(/cookie|authorization|csrf|password|secret|access.?token|refresh.?token|api.?key|__proto__|constructor/i.test(key))throw Error('Remove authentication or browser-secret fields before importing.');
  safe(item,depth+1);
 }
}
export function parseFixture(text){
 if(new TextEncoder().encode(text).length>MAX)throw Error('JSON file exceeds 1 MB.');
 let value;try{value=JSON.parse(text);}catch{throw Error('File is not valid JSON.');}
 safe(value);if(!value||Array.isArray(value)||typeof value!=='object')throw Error('Expected a JSON object.');return value;
}
const str=(v,max=128)=>{if(v==null)return '';if(typeof v!=='string'&&typeof v!=='number')throw Error('Expected a text or identifier field.');const text=String(v);if(text.length>max)throw Error('A source field exceeds its length limit.');return text;};
const bool=v=>{if(v==null)return false;if(typeof v!=='boolean')throw Error('Flags must be true or false.');return v;};
function unwrap(value){return value.data&&typeof value.data==='object'?value.data:value;}
export class FixtureProvider extends PendingObservationProvider{
 get_company_accounts(metadata){const value=unwrap(metadata);const accounts=value.accounts??value.bankAccounts;if(!Array.isArray(accounts))throw Error('Metadata must contain an accounts array.');return accounts;}
 async collect_pending(text,context,metadataText=''){
  const original=parseFixture(text),value=unwrap(original);
  if((original.realmId??value.realmId)&&str(original.realmId??value.realmId)!==context.realm_id)throw Error('Fixture realm differs from the selected company.');
  const account=value.accountId??value.bankAccountId;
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
   const bankId=str(row.accountId??row.bankAccountId??account??'');
   if(bankId&&bankId!==context.qbo_bank_account_id)throw Error('A transaction belongs to another bank.');
   const amount=str(row.amount??row.txnAmount,24);
   if(!/^-?\d{1,14}(?:\.\d{1,2})?$/.test(amount)||Number(amount)===0)throw Error('Use a nonzero signed amount with at most two decimal places.');
   const day=str(row.txnDate??row.date,10);if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||Number.isNaN(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day)throw Error('Dates must be valid YYYY-MM-DD values.');
   const description=str(row.origDescription??row.description,2000);if(!description.trim())throw Error('Original bank description is required.');
   const links=row.linkedTxns??[];if(!Array.isArray(links)||links.length>50)throw Error('Invalid linked transaction identifiers.');
   return {source_pending_id:id,qbo_bank_account_id:bankId,olb_txn_id:str(row.olbTxnId),olb_account_id:str(row.olbAccountId),txn_date:day,amount,currency:str(row.currency,3),orig_description:description,display_description:str(row.displayDescription,2000),accept_type:str(row.acceptType,40),transfer_flag:bool(row.transferFlag),credit_card_payment:bool(row.creditCardPayment),category_id:str(row.categoryId),rule_id:str(row.ruleId),rule_name:str(row.ruleName,200),category_source:str(row.categorySource,80),suggestion_confidence:str(row.suggestionConfidence,80),txn_post_status:str(row.txnPostStatus,80),assessment_status:str(row.assessmentStatus,80),linked_txns:links.map(v=>str(typeof v==='object'?v.id:v))};
  });
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))),v=>v.toString(16).padStart(2,'0')).join('');
  return {...context,batch_id:crypto.randomUUID(),captured_at:value.capturedAt??original.capturedAt??new Date().toISOString(),capture_method:'USER_SUPPLIED_QBO_JSON',source_file_digest:hash,declared_total:declared,observed_item_count:rows.length,page_start:value.offset??value.pageStart??0,has_more:bool(value.hasMore),pagination_gaps:bool(value.paginationGaps),rows};
 }
}
export function createProvider(kind='fixture'){if(kind!=='fixture')throw Error('Live QBO capture is disabled pending authorization and technical review.');return new FixtureProvider();}

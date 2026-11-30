export function isQboHost(url){return url.protocol==='https:'&&(url.hostname==='qbo.intuit.com'||url.hostname.endsWith('.qbo.intuit.com'));}

export function pageContext(raw){
 try{
  const url=new URL(raw);
  if(url.protocol==='http:'&&['localhost','127.0.0.1'].includes(url.hostname)&&url.port==='8000'&&url.pathname.startsWith('/__qbo_mock__/'))return {mode:'mock',banking:true};
  if(isQboHost(url)){
   return {mode:'live-disabled',banking:/^\/app\/(banking|banktransactions|bank-transactions)(?:\/|$)/i.test(url.pathname)};
  }
 }catch{}
 return {mode:'none',banking:false};
}

// The QBO Company ID (Realm ID) when a QBO URL carries it explicitly, e.g.
// https://qbo.intuit.com/app/switchCompany?companyId=9341458768594076
// Only explicit companyId/realmId query values on QBO hosts are used.
export function realmFromUrl(raw){
 try{
  const url=new URL(raw);if(!isQboHost(url))return null;
  const values=[...['companyId','realmId','realm_id'].map(k=>url.searchParams.get(k)),url.pathname.match(/^\/api\/neo\/v1\/company\/(\d{1,40})\//)?.[1]].filter(Boolean);
  if(!values.length||new Set(values).size!==1||!/^\d{1,40}$/.test(values[0]))return null;
  return values[0];
 }catch{return null;}
}

export function selectMapping(items,realm,bank){
 if(!realm||!bank)throw Error('Identify the company realm and QBO bank account before synchronizing.');
 const found=items.filter(m=>m.realm_id===realm&&m.qbo_bank_account_id===bank);
 if(found.length!==1)throw Error(`Company ${realm} / QBO account ${bank} is not mapped. Add it to the customer configuration (customers.json) and sync.`);
 return found[0];
}

export function scopeAllows(scopes,realm,bank){
 return (scopes||[]).some(s=>s.realm_id===realm&&(bank==null||s.banks.some(b=>b.qbo_bank_account_id===bank)));
}

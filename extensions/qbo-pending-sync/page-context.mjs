export function pageContext(raw){
 try{
  const url=new URL(raw);
  if(url.protocol==='http:'&&['localhost','127.0.0.1'].includes(url.hostname)&&url.port==='8000'&&url.pathname.startsWith('/__qbo_mock__/'))return {mode:'mock',banking:true};
  if(url.protocol==='https:'&&(url.hostname==='qbo.intuit.com'||url.hostname.endsWith('.qbo.intuit.com'))){
   return {mode:'live-disabled',banking:/^\/app\/(banking|banktransactions|bank-transactions)(?:\/|$)/i.test(url.pathname)};
  }
 }catch{}
 return {mode:'none',banking:false};
}

export function selectMapping(items,realm,bank){
 if(!realm||!bank)throw Error('Identify the company realm and QBO bank account before synchronizing.');
 const found=items.filter(m=>m.realm_id===realm&&m.qbo_bank_account_id===bank);
 if(found.length!==1)throw Error('A Manager must map this exact realm and QBO account ID. No default company or bank was selected.');
 return found[0];
}

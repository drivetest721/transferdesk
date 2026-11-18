export function formatMoney(value,currency='',{signed=false,absolute=false}={}){
 if(value==null||value===''||!Number.isFinite(Number(value)))return 'Not available';
 const number=Number(value),amount=Math.abs(number);
 const options={minimumFractionDigits:2,maximumFractionDigits:2,useGrouping:true};
 if(/^[A-Z]{3}$/.test(currency))Object.assign(options,{style:'currency',currency,currencyDisplay:'symbol'});
 const formatted=new Intl.NumberFormat('en-US',options).format(amount);
 return (absolute?'':number<0?'\u2212':signed?'+':'')+formatted;
}

export function transactionCurrency(row,registry,counterpart=false){
 const company=counterpart?row.otherCompany:row.company,account=counterpart?row.otherAccount:row.account;
 const currencies=[...new Set((registry?.accounts||[]).filter(a=>a.company_code===company&&String(a.last_four)===String(account)).map(a=>a.currency).filter(Boolean))];
 return currencies.length===1?currencies[0]:(counterpart?row.otherCurrency:row.currency)||'';
}

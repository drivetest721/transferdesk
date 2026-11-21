export function filterDashboardDates(groups,unclassified,{from='',to=''}={}){
 const contains=row=>{const value=row.date?.slice(0,10);return (!from&&!to)||!!value&&(!from||value>=from)&&(!to||value<=to);};
 return {groups:groups.filter(g=>contains(g.source)),unclassified:unclassified.filter(contains)};
}
const usable=value=>typeof value==='string'&&value.trim()&&!/^(not specified|not set|unknown|n\/a)$/i.test(value.trim());
export function dashboardBankLabel(account,registry,companyCode,allCompanies=false){
 const [code,suffix]=allCompanies?account.split(' / '):[companyCode,String(account)];
 const bank=registry?.accounts?.find(a=>a.company_code===code&&String(a.last_four)===suffix);
 const details=typeof bank?.details==='string'?(()=>{try{return JSON.parse(bank.details);}catch{return {};}})():bank?.details||{};
 const name=[bank?.pseudoname,details.pseudoname,bank?.bank_name,details.bank_name,bank?.name].find(usable);
 return [allCompanies?code:null,name||'Bank account',suffix].filter(Boolean).join(' / ');
}

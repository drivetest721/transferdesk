export const postingDescription=value=>'AV_'+String(value||'').replace(/^(?:AV_\s*)+/i,'');

export function accountingEntry(row,registry,pairs=[]){
 if(!row||row.otherAmount==null||!row.otherCompany||!row.otherAccount)return {lines:[],issues:['A counterpart bank transaction is required to preview the entry.']};
 const cents=value=>Math.round(Number(value)*100),amount=cents(row.amount),other=cents(row.otherAmount);
 if(!Number.isFinite(amount)||!Number.isFinite(other)||amount===0||amount!==-other)return {lines:[],issues:['The bank amounts must be equal and opposite before an entry can be previewed.']};
 const company=code=>registry.companies.find(c=>c.code===code);
 const bank=(code,account)=>registry.accounts.filter(a=>a.company_code===code&&String(a.last_four)===String(account));
 const source=company(row.company),target=company(row.otherCompany),sourceBanks=bank(row.company,row.account),targetBanks=bank(row.otherCompany,row.otherAccount);
 const issues=[];
 if(!source||!target||sourceBanks.length!==1||targetBanks.length!==1)return {lines:[],issues:['Both bank accounts must be uniquely identified in the company registry.']};
 const a=sourceBanks[0],b=targetBanks[0],currency=a.currency||b.currency||'';
 if(a.currency&&b.currency&&a.currency!==b.currency)return {lines:[],issues:['The banks have different currencies. A currency conversion entry must be prepared separately.']};
 if(!a.currency||!b.currency)issues.push('Currency is not configured for both banks; verify it before using this preview.');
 const companyName=c=>c.pseudoname||c.name||c.code,bankName=b=>`${b.pseudoname||b.name} - ${b.last_four}`;
 const line=(c,account,signed,description=c.id===source.id?row.description:row.otherDescription)=>({company:companyName(c),account,description:description||'',debit:signed>0?Math.abs(signed)/100:0,credit:signed<0?Math.abs(signed)/100:0,currency});
 if(source.id===target.id)return {lines:[line(source,bankName(a),amount,row.description),line(target,bankName(b),other,row.otherDescription)],issues};
 if(source.customer_id!==target.customer_id)return {lines:[],issues:['The companies belong to different customers; verify the selected pair.']};
 const pair=pairs.find(p=>p.company_a===source.id&&p.company_b===target.id||p.company_b===source.id&&p.company_a===target.id);
 const sourceLabel=pair?.[pair.company_a===source.id?'account_a':'account_b'],targetLabel=pair?.[pair.company_a===target.id?'account_a':'account_b'];
 if(!sourceLabel?.trim())issues.push(`Configure the intercompany account used by ${companyName(source)} with ${companyName(target)} in Settings.`);
 if(!targetLabel?.trim())issues.push(`Configure the intercompany account used by ${companyName(target)} with ${companyName(source)} in Settings.`);
 return {lines:[line(source,sourceLabel?.trim()||'Intercompany account not configured',-amount),line(source,bankName(a),amount),line(target,bankName(b),other),line(target,targetLabel?.trim()||'Intercompany account not configured',-other)],issues};
}

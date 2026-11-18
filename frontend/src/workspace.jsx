import FieldLabel from './FieldLabel.jsx';
import CustomSelect from './CustomSelect.jsx';
import React,{useEffect,useMemo,useState} from 'react';
export const companyLabel=c=>c?.pseudoname||c?.name||c?.code||'Choose company';
export const customerLabel=c=>c?.pseudoname||c?.name||'Choose customer';
function saved(){try{return JSON.parse(localStorage.getItem('qbo-workspace-context')||'{}');}catch{return {};}}
export function useWorkspace(registry){
 const [selection,setSelection]=useState(saved);
 const customers=registry.customers||[];
 const customer=customers.find(c=>c.id===selection.customerId)||customers[0];
 const companies=registry.companies.filter(c=>c.customer_id===customer?.id);
 const company=companies.find(c=>c.id===selection.companyId)||companies[0];
 useEffect(()=>{if(customer&&(selection.customerId!==customer.id||selection.companyId!==company?.id))setSelection({customerId:customer.id,companyId:company?.id||''});},[registry,customer?.id,company?.id]);
 useEffect(()=>{try{localStorage.setItem('qbo-workspace-context',JSON.stringify(selection));}catch{}},[selection]);
 const scoped=useMemo(()=>({...registry,companies,accounts:registry.accounts.filter(a=>a.customer_id===customer?.id)}),[registry,customer?.id,selection.companyId]);
 return {customer,company,customers,companies,registry:scoped,sync:(customerId,companyId)=>setSelection({customerId,companyId})};
}
export function WorkspaceBar({scope,onChange,allowAllCompanies=false,allCompanies=false}){return <div className="workspace-context" style={{ paddingTop: "5px", paddingBottom: "5px" }}><label><FieldLabel text="Customer"/><CustomSelect aria-label="Selected customer" value={scope.customer?.id||''} onChange={e=>onChange(e.target.value,null)}>{!scope.customers.length&&<option value="">No customers yet</option>}{scope.customers.map(c=><option key={c.id} value={c.id}>{customerLabel(c)}{c.status!=='active'?' (inactive)':''}</option>)}</CustomSelect></label><label><FieldLabel text="Company"/><CustomSelect aria-label="Selected company" value={allowAllCompanies&&allCompanies?'__all__':scope.company?.id||''} onChange={e=>onChange(scope.customer.id,e.target.value)}>{allowAllCompanies&&scope.companies.length>0&&<option value="__all__">All Companies</option>}{!scope.companies.length&&<option value="">No companies yet</option>}{scope.companies.map(c=><option key={c.id} value={c.id}>{companyLabel(c)}{c.status!=='active'?' (inactive)':''}</option>)}</CustomSelect></label></div>;}

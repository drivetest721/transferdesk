import React,{useEffect,useState} from 'react';
import {request,post} from './api.js';
import CustomSelect from './CustomSelect.jsx';
import Toggle from './Toggle.jsx';
import QboTokenConnection from './QboTokenConnection.jsx';

const BASE='/api/qbo/pending-observations/processing-settings';
export default function ProcessingSettings({registry,customerId,companyId,canEdit}){
 const companies=registry.companies.filter(c=>(!customerId||c.customer_id===customerId)&&c.status==='active');
 const [selected,setSelected]=useState(companyId||companies[0]?.id||''),[saved,setSaved]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const company=companies.find(c=>c.id===selected)||companies[0];
 useEffect(()=>{setSelected(companyId||'');},[companyId,customerId]);
 useEffect(()=>{let active=true;setSaved(null);setError('');if(company)request(BASE+'?'+new URLSearchParams({company_id:company.id})).then(value=>{if(active)setSaved(value);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[company?.id]);
 async function change(automatic){setBusy(true);setError('');try{setSaved(await post(BASE,{company_id:company.id,automatic,expected_version:saved.version}));}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <section className="panel settings-panel"><h2>Automatic transaction processing</h2><p>Choose whether complete pending captures start interbank and intercompany matching automatically. Rule-applied transactions bypass matching. Manual processing remains available on Fetch from QBO.</p>{!companies.length?<p>No active companies available.</p>:<><label>Company<CustomSelect value={company.id} disabled={busy} onChange={e=>setSelected(e.target.value)}>{companies.map(c=><option key={c.id} value={c.id}>{c.name||c.code}</option>)}</CustomSelect></label>{saved&&<Toggle title="Automatically process complete captures" description="Applies to the selected company. Changes are saved immediately. This does not post entries to QuickBooks." checked={saved.value.automatic} disabled={!canEdit||busy} onChange={change}/>}</>}{error&&<p className="error-message" role="alert">{error}</p>}{company&&<QboTokenConnection key={company.id} company={company} canEdit={canEdit}/>}</section>;
}

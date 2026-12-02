import React,{useEffect,useState} from 'react';
import {request,post} from './api.js';
import CustomSelect from './CustomSelect.jsx';
import Toggle from './Toggle.jsx';
import QboTokenConnection from './QboTokenConnection.jsx';
import './processingSettings.css';

const BASE='/api/qbo/pending-observations/processing-settings';
export default function ProcessingSettings({registry,customerId,companyId,canEdit}){
 const companies=registry.companies.filter(c=>(!customerId||c.customer_id===customerId)&&c.status==='active');
 const [selected,setSelected]=useState(companyId||companies[0]?.id||''),[saved,setSaved]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const company=companies.find(c=>c.id===selected)||companies[0];
 useEffect(()=>{setSelected(companyId||'');},[companyId,customerId]);
 useEffect(()=>{let active=true;setSaved(null);setError('');if(company)request(BASE+'?'+new URLSearchParams({company_id:company.id})).then(value=>{if(active)setSaved(value);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[company?.id]);
 async function change(automatic){setBusy(true);setError('');try{setSaved(await post(BASE,{company_id:company.id,automatic,expected_version:saved.version}));}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <div className="processing-settings-stack">
  <section className="panel settings-panel processing-preferences" aria-labelledby="processing-preferences-heading">
   <header className="settings-card-heading"><div><h2 id="processing-preferences-heading">Automatic transaction processing</h2><p>Choose how captured transactions are processed for each company.</p></div></header>
   {!companies.length?<p>No active companies available.</p>:<>
    <div className="processing-company-field"><label htmlFor="processing-company">Company</label><CustomSelect id="processing-company" aria-label="Company for processing preferences" value={company.id} disabled={busy} onChange={e=>setSelected(e.target.value)}>{companies.map(c=><option key={c.id} value={c.id}>{c.name||c.code}</option>)}</CustomSelect></div>
    {saved&&<Toggle title="Automatically process complete captures" description="Start interbank and intercompany matching after a complete capture. Rule-applied transactions are excluded. Changes save immediately." checked={saved.value.automatic} disabled={!canEdit||busy} onChange={change}/>}
    <p className="settings-card-footnote">Manual processing is available on Fetch from QBO. Processing does not post entries to QuickBooks.</p>
   </>}
   {error&&<p className="error-message" role="alert">{error}</p>}
  </section>
  {company&&<QboTokenConnection key={company.id} company={company} canEdit={canEdit}/>}
 </div>;
}

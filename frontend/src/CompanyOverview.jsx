import React from 'react';
import QboConnectionSummary from './QboConnectionSummary.jsx';
import {companyLabel} from './workspace.jsx';
import {cardAccent} from './cardAccent.js';

export default function CompanyOverview({registry,purpose,onSelect}){
 const qbo=purpose==='qbo',ids=registry.companies.map(c=>c.id);
 return <section className="company-overview"><p className="company-overview-note">{qbo?'Choose a company to manage its QuickBooks connection and bank accounts.':'Choose the company whose bank files you want to import. Each file stays attached to its selected company and bank.'}</p><div className="company-overview-grid">{registry.companies.map(company=>{const banks=registry.accounts.filter(a=>a.company_id===company.id&&a.account_type==='Bank');return <article className="panel company-overview-card" style={cardAccent(company.id,ids)} key={company.id}><div className="company-overview-heading"><h2>{companyLabel(company)}</h2><span className={'badge '+(company.status==='active'?'matched':'missing')}>{company.status==='active'?'Active':'Inactive'}</span></div><p>{banks.length} bank account{banks.length===1?'':'s'}</p>{qbo&&<QboConnectionSummary company={company} bankCount={banks.length} hideAction/>}<div className="admin-actions"><button className="button primary" disabled={!qbo&&company.status!=='active'} onClick={()=>onSelect(company)}>{qbo?'Open QBO connection':'Import bank files'}</button></div></article>;})}</div>{!registry.companies.length&&<div className="panel dashboard-empty">No companies are registered for this customer.</div>}</section>;
}

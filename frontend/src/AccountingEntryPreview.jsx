import {formatMoney} from './currency.js';
import React,{useEffect,useState} from 'react';
import {request} from './api.js';
import {accountingEntry} from './accountingEntry.js';
import SmartTable from './SmartTable.jsx';

export default function AccountingEntryPreview({row,registry}){
 const [settings,setSettings]=useState({pairs:[],loading:true,error:''});
 useEffect(()=>{let active=true;setSettings({pairs:[],loading:true,error:''});request('/api/settings/intercompany-accounts').then(data=>{if(active)setSettings({pairs:data.value,loading:false,error:''});}).catch(()=>{if(active)setSettings({pairs:[],loading:false,error:'Saved intercompany accounts could not be loaded. Retry by reopening this transfer.'});});return()=>{active=false;};},[row.company,row.otherCompany]);
 const entry=accountingEntry(row,registry,settings.pairs);
 const number=(value,currency)=>value?formatMoney(value,currency):'';
 return <details className="accounting-entry-preview" open><summary>Proposed QuickBooks accounting entry</summary><div className="accounting-entry-body"><p className="muted">Preview only. No entry is posted to QuickBooks. Suggested pairs still require verification; existing QBO entries must be checked to avoid recording a duplicate.</p>{settings.loading?<p role="status">Loading saved account mappings...</p>:<>{settings.error&&<p className="error-message" role="alert">{settings.error}</p>}{entry.issues.length>0&&<ul className="entry-preview-warnings">{entry.issues.map(issue=><li key={issue}>{issue}</li>)}</ul>}{entry.lines.length>0&&<SmartTable label="Proposed accounting entry" collapsibleFilters><thead><tr><th>Company</th><th>Account</th><th>Currency</th><th className="number">Debit</th><th className="number">Credit</th></tr></thead><tbody>{entry.lines.map((line,index)=><tr key={index}><td>{line.company}</td><td>{line.account}</td><td>{line.currency||'Not supplied'}</td><td className="number" data-sort-value={line.debit}>{number(line.debit,line.currency)}</td><td className="number" data-sort-value={line.credit}>{number(line.credit,line.currency)}</td></tr>)}</tbody></SmartTable>}</>}</div></details>;
}

import AppIcon from './AppIcon.jsx';
import {dateTime,dateValue} from './time.js';
import ModalCard from './ModalCard.jsx';
import TeamPanel from './TeamPanel.jsx';
import React,{useEffect,useState} from 'react';
import {allPages} from './api.js';
import CompanyAdministration from './CompanyAdministration.jsx';
import NotificationCenter from './NotificationCenter.jsx';
import CollapsiblePanel from './CollapsiblePanel.jsx';
import SmartTable from './SmartTable.jsx';
function ChangeDetails({value}){if(value==null)return <span>Not specified</span>;if(typeof value!=='object')return <span>{typeof value==='boolean'?(value?'Yes':'No'):String(dateValue(value))}</span>;if(Array.isArray(value))return <div>{value.map((item,i)=><div key={i}><ChangeDetails value={item}/></div>)}</div>;return <dl>{Object.entries(value).filter(([key])=>!['id','version','created','updated','company_id','run_id','candidate_id','source_id','counterpart_id'].includes(key)).map(([key,item])=><React.Fragment key={key}><dt>{key.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase())}</dt><dd><ChangeDetails value={item}/></dd></React.Fragment>)}</dl>;}

export default function AdminPanel({registry,fullRegistry,onRefresh,user,section='companies',customerId,companyId,onSelectCustomer,onSelectCompany,onUserUpdated,readOnly=false}){
 const [audit,setAudit]=useState([]),[logs,setLogs]=useState([]),[error,setError]=useState(''),[selectedAudit,setSelectedAudit]=useState(null);
 const tabs=[['companies','Companies & accounts'],['team','Team'],['audit','Audit history'],...(user.role==='developer'?[['logs','Request logs']]:[]),['notifications','Notifications']];
 const tab=tabs.some(([key])=>key===section)?section:'companies';
 async function load(){setError('');try{if(tab==='audit')setAudit((await allPages('/api/admin/audit')).items);if(tab==='logs')setLogs((await allPages('/api/admin/request-logs')).items);}catch(e){setError(e.message);}}
 useEffect(()=>{load();},[tab]);
 return <section className="administration">{error&&<div className="error-message" role="alert">{error}</div>}
 {tab==='companies'&&<CompanyAdministration readOnly={readOnly} registry={registry} fullRegistry={fullRegistry} onRefresh={onRefresh} customerId={customerId} companyId={companyId} onSelectCustomer={onSelectCustomer} onSelectCompany={onSelectCompany}/>}
 {tab==='notifications'&&<NotificationCenter readOnly={readOnly} registry={registry} customerId={customerId} companyId={companyId}/>}
 {tab==='team'&&<TeamPanel readOnly={readOnly||!['manager','developer'].includes(user.role)} user={user} onUserUpdated={onUserUpdated}/>}
 {tab==='audit'&&<CollapsiblePanel title="Audit history"><button className="button" onClick={load} aria-label="Refresh" data-tooltip="Refresh"><AppIcon name="refresh" size={18}/></button><SmartTable label="Audit history"><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Result</th><th>Details</th></tr></thead><tbody>{audit.map(item=><tr key={item.id}><td data-sort-value={item.time}>{dateTime(item.time)}</td><td>{item.actor_name}</td><td>{item.action.replaceAll('_',' ').replaceAll('.',' ')}</td><td>{item.outcome}</td><td><button type="button" className="link" onClick={()=>setSelectedAudit(item)}>View change</button></td></tr>)}</tbody></SmartTable></CollapsiblePanel>}
 {tab==='logs'&&<CollapsiblePanel title="Developer's logs"><button className="button" onClick={load} aria-label="Refresh" data-tooltip="Refresh"><AppIcon name="refresh" size={18}/></button><SmartTable label="Request logs"><thead><tr><th>When</th><th>Method</th><th>Route</th><th>Status</th><th>Duration (ms)</th><th>Reference</th></tr></thead><tbody>{logs.map(log=><tr key={log.id}><td data-sort-value={log.time}>{dateTime(log.time)}</td><td>{log.method}</td><td>{log.route}</td><td>{log.status}</td><td>{log.duration_ms}</td><td>{log.id}</td></tr>)}</tbody></SmartTable></CollapsiblePanel>}
 {selectedAudit&&<ModalCard title="Audit change" onClose={()=>setSelectedAudit(null)}><div className="audit-detail"><p><b>When:</b> {dateTime(selectedAudit.time)}</p><p><b>Who:</b> {selectedAudit.actor_name}</p>{selectedAudit.before_data&&<><b>Before</b><ChangeDetails value={selectedAudit.before_data}/></>}{selectedAudit.after_data&&<><b>After</b><ChangeDetails value={selectedAudit.after_data}/></>}{selectedAudit.details&&<ChangeDetails value={selectedAudit.details}/>}<small>Request reference: {selectedAudit.request_id||'Background operation'}</small></div></ModalCard>}
 </section>;
}

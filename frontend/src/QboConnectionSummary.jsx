import React,{useEffect,useState} from 'react';
import {request} from './api.js';
import {dateTime} from './time.js';

export default function QboConnectionSummary({company,bankCount,hideAction=false}){
 const [state,setState]=useState(null),[error,setError]=useState('');
 useEffect(()=>{let active=true;request('/api/qbo/companies/'+company.id).then(data=>{if(active)setState(data);}).catch(()=>{if(active)setError('Connection status could not be checked. Open Fetch from QBO to retry.');});return()=>{active=false;};},[company.id]);
 const connection=state?.connection,connected=connection?.status==='connected',last=state?.history.find(item=>item.status==='completed');
 return <details className="company-connection"><summary><span className="qbo-connection-mark">QBO</span><div><b>QuickBooks Online</b><small>Company connection</small></div><span className={'badge '+(connected?'matched':connection?'suggested':'missing')}>{error?'Status unavailable':!state?'Checking...':connected?'Connected':connection?'Awaiting confirmation':'Not connected'}</span></summary>{error&&<p role="alert">{error}</p>}<dl className="metadata-grid"><div><dt>Data source</dt><dd>{connected?'QBO recorded-book reads and manual raw imports':'Manual raw imports'}</dd></div><div><dt>Last completed QBO fetch</dt><dd>{last?dateTime(last.created):'No completed fetch'}</dd></div><div><dt>QBO company ID</dt><dd>{connection?.realm_id||company.details?.qbo_realm_id||'Not supplied'}</dd></div><div><dt>Registered bank accounts</dt><dd>{bankCount}</dd></div></dl><p>Manage authorization and bank mappings on Fetch from QBO. Pending bank feeds are not exposed by the Accounting API; no QBO posting is enabled.</p>{!hideAction&&<div className="admin-actions"><button className="button" onClick={()=>{window.location.hash='qbo';}}>Open QBO connection</button></div>}</details>;
}

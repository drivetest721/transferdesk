import React,{useEffect,useState} from 'react';
import {request} from './api.js';
import {dateTime} from './time.js';
const number=value=>(value||0).toLocaleString('en-US');
const mb=value=>value.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+' MB';
export default function StorageSummary(){
 const [data,setData]=useState(null),[error,setError]=useState('');
 useEffect(()=>{let active=true;request('/api/storage-metrics').then(r=>{if(active)setData(r);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[]);
 return <section className="panel storage-summary"><header className="storage-summary-header"><h2>Workspace storage</h2></header>{error?<p role="alert">{error}</p>:!data?<p role="status">Measuring storage...</p>:<><dl className={'storage-metrics'+(data.restricted?' restricted':'')}>{!data.restricted&&<div className="storage-metric-card"><dt>Allocated database space</dt><dd>{mb(data.database_bytes/1048576)}</dd><small>Includes reusable empty space; deletion may not reduce this figure.</small></div>}<div className="storage-metric-card"><dt>Planning estimate per 1,000 transfers</dt><dd>{mb(data.estimated_mb_per_1000)}</dd><small>Planning budget, not measured usage.</small></div></dl>{data.restricted?<p className="muted">Workspace database figures are available to Managers and Developers.</p>:<dl className="storage-record-counts"><div><dt>Activity and history</dt><dd>{number(data.activity_entries)} records</dd></div><div><dt>Application requests</dt><dd>{number(data.request_log_entries)} records</dd></div><div><dt>Transfer entries</dt><dd>{number(data.transfer_entries)}</dd></div></dl>}<details className="storage-assumptions"><summary>How the estimate is calculated</summary><div><p>{data.basis}</p>{!data.restricted&&<p>New application requests create new logs after a reset.</p>}</div></details>{data.measured_at&&<footer className="storage-summary-footer">Measured {dateTime(data.measured_at)}</footer>}</>}</section>;
}

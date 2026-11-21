import React,{useEffect,useState} from 'react';
import {request} from './api.js';
import {date,money} from './review.js';
import {dateTime} from './time.js';
import {activityLabel} from './transferPresentation.js';

export default function SimilarPastTransactions({runId,row,profile}){
 const [open,setOpen]=useState(false),[items,setItems]=useState([]),[loading,setLoading]=useState(false),[error,setError]=useState('');
 useEffect(()=>{
  setItems([]);setError('');if(!open)return;
  let active=true;const controller=new AbortController();setLoading(true);
  request(`/api/runs/${runId}/transactions/${row.sourceId}/similar-history?`+new URLSearchParams({candidate_id:row.id}),{signal:controller.signal})
   .then(data=>{if(active)setItems(data.items);}).catch(error=>{if(active)setError(error.message);}).finally(()=>{if(active)setLoading(false);});
  return()=>{active=false;controller.abort();};
 },[open,runId,row.sourceId,row.id]);
 return <details className="transfer-history similar-past-transactions" onToggle={event=>setOpen(event.currentTarget.open)}><summary>Similar past transactions</summary><div><p className="muted">Earlier saved entries from this company and bank. These provide context and do not approve the current transaction.</p>{loading&&<p role="status">Loading saved transaction history…</p>}{error&&<p role="alert" className="error-message">{error}</p>}{!loading&&!error&&!items.length&&<p>No similar earlier transactions found in saved matching history.</p>}<ol>{items.map(item=><li key={item.id}><div className="similar-past-heading"><strong>{date(item.date,profile?.date_format)}</strong><strong>{money(item.amount,item.currency)}</strong></div><p>{item.company} · {item.account}{item.otherAccount&&<> → {item.otherCompany} · {item.otherAccount}</>}</p><p>{item.description}</p><span className="similar-past-status">{activityLabel(item.status)}</span><small>{item.reasons.join(' · ')}</small>{item.reviewed_at&&<small>Review saved {dateTime(item.reviewed_at,profile?.timezone)}</small>}{item.note&&<p className="similar-past-note">{item.note}</p>}</li>)}</ol></div></details>;
}

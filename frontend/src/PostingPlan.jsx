import React,{useEffect,useRef,useState} from 'react';
import {post} from './api.js';
import {decisionFor} from './transferPresentation.js';
import {formatMoney} from './currency.js';
import {dateTime} from './time.js';

const actions={'link-existing':'Existing entry found — confirm identity','create-missing':'New Transfer proposed',blocked:'Posting blocked'};

export default function PostingPlan({group,row,decisions,runId,allowed,profile}){
 const review=decisionFor(group,decisions),[plan,setPlan]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const generation=useRef(0);
 useEffect(()=>{generation.current++;setPlan(null);setError('');setBusy(false);return()=>{generation.current++;};},[runId,group.id,row.id,review?.version]);
 const approved=review?.decision==='Reviewed'&&(review.candidate_id===row.id||review.source_id===row.counterpartId&&review.counterpart_id===row.sourceId);
 async function check(){
  const ticket=++generation.current;setBusy(true);setError('');setPlan(null);
  try{const result=await post('/api/qbo/posting-plans',{run_id:runId,transaction_id:review.source_id,candidate_id:review.candidate_id,expected_version:review.version});if(ticket===generation.current)setPlan(result);}
  catch(e){if(ticket===generation.current)setError(e.message);}
  finally{if(ticket===generation.current)setBusy(false);}
 }
 return <details className="accounting-entry-preview" open><summary>QuickBooks posting check</summary><div className="accounting-entry-body">
  <p>Check current QuickBooks books before recording this transfer. Preparing a plan saves the check locally and does not post an entry.</p>
  {!approved&&<p>Approve the selected bank pair first, then check its saved accounting descriptions against QuickBooks.</p>}
  <div className="admin-actions"><button type="button" className="button" disabled={!allowed||!approved||busy||!!row.groupReconciliation} onClick={check}>{busy?'Checking QuickBooks...':'Check QBO posting plan'}</button></div>
  {row.groupReconciliation&&<p>Group posting requires an approved accounting representation and is not available yet.</p>}
  {error&&<p className="error-message" role="alert">{error}</p>}
  {plan&&<div aria-live="polite"><p><b>{plan.status==='blocked'?'Posting needs attention':'Posting preview prepared'}</b> · Checked {dateTime(plan.checked_at,profile?.timezone)}</p>
   {plan.operations.map(operation=><section key={operation.company_id}><h3>{operation.company}: {actions[operation.action]||operation.action}</h3>
    <p>QBO {operation.environment} · Company ID {operation.realm_id}. {operation.evidence.complete?'Required ledger queries completed.':'Ledger check incomplete; absence has not been established.'}</p>
    {operation.blockers.length>0&&<ul>{operation.blockers.map(text=><li key={text}>{text}</li>)}</ul>}
    {operation.existing_entry&&<p>Existing {operation.existing_entry.entity_type} #{operation.existing_entry.qbo_id}. This preview has not linked or changed it.</p>}
    {operation.payload&&<dl className="metadata-grid"><div><dt>Entity</dt><dd>One same-company Transfer</dd></div><div><dt>Accounting date</dt><dd>{operation.payload.TxnDate||'Requires accountant selection'}</dd></div><div><dt>Amount</dt><dd>{formatMoney(Number(operation.payload.Amount),operation.payload.CurrencyRef.value)}</dd></div><div><dt>From QBO bank</dt><dd>{operation.payload.FromAccountRef.value}</dd></div><div><dt>To QBO bank</dt><dd>{operation.payload.ToAccountRef.value}</dd></div><div><dt>Single Transfer memo</dt><dd>{operation.payload.PrivateNote||'No saved memo'}</dd></div></dl>}
    {operation.evidence.candidates.length>0&&<details><summary>Possible existing entries ({operation.evidence.candidates.length})</summary><ul>{operation.evidence.candidates.map(c=><li key={c.entity_type+':'+c.qbo_id}>{c.entity_type} #{c.qbo_id} · {c.date} · {c.accounting_effect_matches?'Both bank effects match; identity confirmation required':'Accounting review required'}</li>)}</ul></details>}
   </section>)}
   <p>Accounting posting is not enabled yet. Downloaded bank-feed items still need matching inside QuickBooks.</p>
  </div>}
 </div></details>;
}

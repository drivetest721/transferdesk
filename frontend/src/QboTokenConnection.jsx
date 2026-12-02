import React,{useEffect,useState,useRef} from 'react';
import {request,post} from './api.js';
import {dateTime} from './time.js';

export default function QboTokenConnection({company,canEdit}){
 const [state,setState]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[confirmed,setConfirmed]=useState(false);
 const base='/api/qbo/companies/'+company.id;
 const popup=useRef(null);
 async function load(){setState(await request(base));}
 useEffect(()=>{let active=true;setState(null);setError('');setConfirmed(false);request(base).then(value=>{if(active)setState(value);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[base]);
 useEffect(()=>{const refresh=()=>load().catch(e=>setError(e.message));window.addEventListener('focus',refresh);return()=>window.removeEventListener('focus',refresh);},[base]);
 async function action(fn){setBusy(true);setError('');try{await fn();await load();setConfirmed(false);}catch(e){setError(e.message);}finally{setBusy(false);}}
 const connection=state?.connection,pending=connection?.status==='awaiting_confirmation';
 async function authorize(){popup.current=window.open('about:blank','qbo-settings-authorization','popup,width=650,height=780');if(!popup.current){setError('Allow the Intuit sign-in popup and try again.');return;}await action(async()=>{try{const result=await post(base+'/authorize',{});popup.current.location.href=result.authorization_url;}catch(e){popup.current.close();throw e;}});}
 return <section className="panel settings-panel qbo-authorization" aria-labelledby="qbo-authorization-heading">
  <header className="settings-card-heading"><div><h2 id="qbo-authorization-heading">QuickBooks connection</h2><p>Authorization for {company.name||company.code}. Saved credentials stay encrypted and renew automatically.</p></div><span className={'badge '+(connection?.status==='connected'?'matched':'suggested')}>{connection?.status==='connected'?'Connected':pending?'Confirm company':connection?.status==='awaiting_verification'?'Verification needed':'Not connected'}</span></header>
  {connection&&<dl className="authorization-facts"><div><dt>QuickBooks company</dt><dd>{connection.company_info?.CompanyName||'Identity pending'}</dd></div><div><dt>Environment</dt><dd>{connection.environment}</dd></div><div><dt>Authorization status</dt><dd>{connection.token_status||'Unknown'}</dd></div><div><dt>Access expires</dt><dd>{connection.expires_at?dateTime(connection.expires_at):'Unknown'}</dd></div></dl>}
  {error&&<p className="error-message" role="alert">{error}</p>}
  {pending&&<div className="authorization-confirmation"><label className="settings-check-row"><input type="checkbox" disabled={!canEdit||busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/><span>I confirm that {connection.company_info?.CompanyName||'this QuickBooks company'} (realm {connection.realm_id}) belongs to {company.name||company.code}.</span></label></div>}
  <div className="admin-actions authorization-actions">
   <button type="button" className="button" disabled={busy} onClick={()=>action(load)}>Refresh authorization status</button>
   {(!connection||connection.status==='disconnected')&&<button type="button" className="button" disabled={!canEdit||busy||!state?.setup.ready} onClick={authorize}>Connect QuickBooks</button>}
   {!['connected','awaiting_confirmation'].includes(connection?.status)&&<button type="button" className="button primary" disabled={!canEdit||busy} onClick={()=>action(()=>post(base+'/import-tokens',{}))}>Import configured tokens</button>}
   {pending&&<button type="button" className="button primary" disabled={!canEdit||busy||!confirmed} onClick={()=>action(()=>post(base+'/confirm',{realm_id:connection.realm_id}))}>Confirm QBO company</button>}
  </div>
  {connection&&connection.status!=='disconnected'&&<div className="authorization-management"><p>Disconnect only when changing or renewing this company's authorization.</p><button type="button" className="button" disabled={!canEdit||busy} onClick={()=>{if(window.confirm('Revoke this QBO authorization? Reconnect the same company afterwards. Saved bank links may need to be synced again.'))action(()=>post(base+'/disconnect',{}));}}>Disconnect authorization</button></div>}
  <p className="settings-card-footnote">Posting requires a separately approved accounting preview. Extension capture uses its paired session.</p>
 </section>;
}

import '../src/styles.css';
import '../src/pages.css';
import '../src/workspace.css';
import React from 'react';
import {createRoot} from 'react-dom/client';
import ProcessingSettings from '../src/ProcessingSettings.jsx';
import SetupGuide from '../src/SetupGuide.jsx';
import Dashboard from '../src/Dashboard.jsx';
import PendingSyncPanel from '../src/PendingSyncPanel.jsx';
import '../src/pageLayout.css';

// Isolated layout fixture. All requests stay in this in-memory mock.
const params=new URLSearchParams(location.search),mode=params.get('mode')||'disconnected';
const company={id:'qa-company',code:'QA',name:'Example company with a longer registered business name',customer_id:'qa-customer',status:'active'};
let connected=mode==='connected',pending=mode==='pending';
window.fetch=async(raw,options={})=>{
 const url=new URL(raw,location.origin),path=url.pathname;
 let data;
 if(path==='/api/preferences')data={dashboard_benchmarks:{manualSeconds:120,reviewSeconds:20},version:1};
 else if(path==='/api/storage-metrics')data={restricted:true,estimated_mb_per_1000:20.51};
 else if(path==='/api/runs')data={items:[{id:'qa-run',status:'completed',created:'2026-12-01T12:00:00Z'}]};
 else if(path==='/api/runs/qa-run')data={id:'qa-run',status:'completed',summary:{timing:{processing_seconds:12},focus_rows:534}};
 else if(path.endsWith('/reviews'))data={items:{},history:[]};
 else if(path.endsWith('/unclassified'))data={items:[]};
 else if(path.endsWith('/transactions')){const groups=Array.from({length:534},(_,i)=>{const source={id:'candidate-'+i,sourceId:'row-'+i,counterpartId:null,company:'QA',account:'1234',date:i<300?'2026-06-10':'2026-07-10',kind:'Unclassified',amount:-1,description:'Bank movement',matchStatus:'unresolved',score:0,rulesApplied:i<350};return {id:source.sourceId,source,options:[source]};});const page=Number(url.searchParams.get('page')||1);data={items:groups.slice((page-1)*250,page*250),total:534,focus_company:'QA'};}
 else if(path.endsWith('/pending-observations/status'))data={user:{role:'manager'},passive_capture:{ready:true,reason:'Passive capture ready for 1 company'},processing_states:{},items:[{id:'qa-bank',company_id:company.id,customer_id:company.customer_id,company:'QA',account:'1234',realm_id:'123456789',qbo_bank_account_id:'35',source:'AV extension',observed:12,declared:12,complete:true,stale:false,retained_observations:12,rules_applied:4,without_rules:8,error_count:0,accept_types:{ADD:12},rows:[],as_of:'2026-12-01T12:00:00Z',coverage:'All declared rows received',inserted:12,updated:0,unchanged:0}]};
 else if(path.endsWith('/processing-settings'))data={value:{automatic:true},version:1};
 else if(path.endsWith('/import-tokens')){pending=true;data={imported:true};}
 else if(path.endsWith('/confirm')){pending=false;connected=true;data={status:'connected'};}
 else data={setup:{ready:true},connection:connected||pending?{status:connected?'connected':'awaiting_confirmation',realm_id:'123456789',environment:'sandbox',company_info:{CompanyName:'Example QuickBooks company'},token_status:'valid',expires_at:'2026-12-01T18:00:00Z'}:null};
 if(mode.startsWith('dashboard')&&path.endsWith('/pending-observations/status')){
  data.items[0]={...data.items[0],observed:534,declared:534,rules_applied:350,without_rules:184,daily_counts:{'2026-06-10':{total:300,rules_applied:200},'2026-07-10':{total:234,rules_applied:150}}};
  data.processing_states={[company.id]:{status:mode==='dashboard-complete'?'completed':'not_processed',run_id:mode==='dashboard-complete'?'qa-run':null}};
 }
 return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}});
};
createRoot(document.getElementById('root')).render(<main className="settings-workspace" style={{maxWidth:1120,margin:'0 auto',padding:24}}><div className="settings-content">{mode.startsWith('dashboard')?<Dashboard company={company} customerId={company.customer_id} registry={{companies:[company],accounts:[{company_code:'QA',last_four:'1234',name:'Checking'}]}} profile={{role:'manager'}}/>:mode==='guide'?<SetupGuide/>:mode==='capture'?<PendingSyncPanel company="QA" registry={{companies:[company],accounts:[]}} isAdmin/>:<ProcessingSettings registry={{companies:[company]}} customerId="qa-customer" companyId="qa-company" canEdit={mode!=='viewer'}/>}</div></main>);

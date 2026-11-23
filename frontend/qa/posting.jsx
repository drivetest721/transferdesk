// Development-only UI fixture. Every API request is intercepted; no customer
// database, Intuit connection or real accounting operation is used.
import React from 'react';
import {createRoot} from 'react-dom/client';
import PostingPlan from '../src/PostingPlan.jsx';
import ModalCard from '../src/ModalCard.jsx';
import '../src/styles.css';
import '../src/pages.css';
import '../src/transferDesk.css';

const co='a'.repeat(32),id='b'.repeat(64),parameters=new URLSearchParams(location.search),enabled=parameters.get('guard')!=='off',manager=parameters.get('role')!=='viewer';
const source={id:'candidate-qa',sourceId:'source-qa',counterpartId:'other-qa',company:'QA',account:'5504',date:'2026-06-10',amount:-900,otherCompany:'QA',otherAccount:'5354',otherDate:'2026-06-10',otherAmount:900,matchStatus:'matched',score:.99,kind:'Interbank'};
const group={id:source.sourceId,source,options:[source]},reviews={[group.id]:{run_id:'run-qa',source_id:source.sourceId,counterpart_id:source.counterpartId,candidate_id:source.id,decision:'Reviewed',version:1}};
let plan=null;window.__postingFixture={calls:[],writes:0,updates:0};
const initial=()=>({id,run_id:'run-qa',source_id:source.sourceId,candidate_id:source.id,revision:1,approval_version:1,approval_current:true,status:'preview',checked_at:'2026-11-21T08:00:00Z',write_enabled:enabled,execution_allowed:enabled,
 statement_dates:[{source_id:source.sourceId,company_id:co,company:'QA',account:'5504',date:source.date},{source_id:source.counterpartId,company_id:co,company:'QA',account:'5354',date:source.date}],
 operations:[{company_id:co,company:'QA',environment:'sandbox',realm_id:'123456',entity_type:'Transfer',action:'create-missing',status:'planned',blockers:[],evidence:{complete:true,candidates:[],account_labels:{31:'Operating bank',32:'Reserve bank'}},
 payload:{TxnDate:source.date,Amount:'900',CurrencyRef:{value:'USD'},FromAccountRef:{value:'31'},ToAccountRef:{value:'32'},PrivateNote:'AV_QA bank transfer'}}]});
const originalFetch=window.fetch.bind(window);
window.fetch=async(input,options={})=>{
 const url=new URL(typeof input==='string'?input:input.url,location.href),method=options.method||'GET';
 if(!url.pathname.startsWith('/api/'))return originalFetch(input,options);
 window.__postingFixture.calls.push({path:url.pathname,method});
 const reply=(data,status=200)=>Promise.resolve(new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}}));
 if(url.pathname==='/api/qbo/posting-plans'&&method==='GET')return reply({plan});
 if(url.pathname==='/api/qbo/posting-plans'&&method==='POST'){plan=initial();return reply(plan);}
 if(url.pathname===`/api/qbo/posting-plans/${id}`&&method==='GET')return reply(plan);
 if(url.pathname===`/api/qbo/posting-plans/${id}/configure`){
  const body=JSON.parse(options.body);
  if(!body.identities_confirmed||!body.absence_confirmed||body.reason.length<10||!body.source_references[source.sourceId]||!body.source_references[source.counterpartId])return reply({detail:'Required review information missing'},409);
  plan={...plan,revision:plan.revision+1,status:'ready',confirmation_hash:String.fromCharCode(96+plan.revision+1).repeat(64),reason:body.reason,
   statement_dates:plan.statement_dates.map(s=>({...s,bank_reference:body.source_references[s.source_id]})),
   operations:plan.operations.map(o=>({...o,id:'c'.repeat(32),action:'create',accounting_date:source.date,currency:'USD',expected_effects:{31:-90000,32:90000},payload:{...o.payload,PrivateNote:body.memo||o.payload.PrivateNote}}))};
  return reply(plan);
 }
 if(url.pathname===`/api/qbo/posting-plans/${id}/execute`){
  const body=JSON.parse(options.body);
  if(!enabled||body.expected_revision!==plan.revision||body.confirmation_hash!==plan.confirmation_hash)return reply({detail:'Write guard or confirmation rejected'},403);
  if(plan.status!=='posted')window.__postingFixture.writes++;
  plan={...plan,status:'posted',executable:false,operations:plan.operations.map(o=>({...o,status:'confirmed',receipt:{qbo_id:'9001',kind:'create',verified_at:'2026-11-21T08:01:00Z',effects:o.expected_effects}}))};return reply(plan);
 }
 return reply({detail:'No live API is available in this isolated fixture'},404);
};
createRoot(document.getElementById('root')).render(<ModalCard title="Isolated transfer review" onClose={()=>{}}><PostingPlan group={group} row={source} decisions={reviews} runId="run-qa" allowed={manager} canManage={manager} profile={{timezone:'Asia/Kolkata'}} onChanged={()=>{window.__postingFixture.updates++;}}/></ModalCard>);

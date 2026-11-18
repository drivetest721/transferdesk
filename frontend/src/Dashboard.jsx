import StorageSummary from './StorageSummary.jsx';
import {scopeDashboardData,scopeBankChart} from './scopeDashboard.js';
import {BankMonthChart,MatchingOutcomeChart} from './OwnerCharts.jsx';
import React,{useEffect,useMemo,useState} from 'react';
import {request,post} from './api.js';
import {referenceOutcomes} from './dashboard.js';
import {processingMetrics,percentage,timeEstimate} from './processingMetrics.js';
import {InfoButton} from './Tooltips.jsx';
import CustomSelect from './CustomSelect.jsx';
import FieldLabel from './FieldLabel.jsx';
import ExampleText from './ExampleText.jsx';
import {date} from './review.js';
import {dateTime} from './time.js';
import './dashboard.css';

const count=value=>value.toLocaleString('en-US');
const monthLabel=value=>new Date(value+'-01T12:00:00').toLocaleDateString('en-US',{month:'short',year:'numeric'});
function Heading({title,help}){return <div className="dashboard-heading"><h2>{title}</h2><InfoButton label={title} text={help}/></div>;}
function Kpi({label,value,percent,help,caption,tone='neutral'}){return <article className={'dashboard-kpi '+tone}><div><span>{label}</span><InfoButton label={label} text={help}/></div><strong>{value}<span className="kpi-percentage"> ({percent==null?'--':percent+'%'})</span></strong><small>{caption}</small></article>;}
const seconds=value=>value==null?'Not recorded':value<1?value.toFixed(3)+'s':value.toFixed(1).replace(/\.0$/,'')+'s';
const elapsed=value=>value==null?'Not available':Math.abs(value)>=3600?(value/3600).toFixed(1)+'h':Math.abs(value)>=60?(value/60).toFixed(1)+'min':seconds(value);


export default function Dashboard({company,allCompanies=false,customerId,registry,profile,onImport,canImport}){
 const [bench,setBench]=useState({}),[benchVersion,setBenchVersion]=useState(0),[benchError,setBenchError]=useState(''),[benchSaving,setBenchSaving]=useState(false);
 useEffect(()=>{let active=true;request('/api/preferences').then(value=>{if(active){setBench(value.dashboard_benchmarks||{});setBenchVersion(value.version);}}).catch(e=>{if(active)setBenchError(e.message);});return()=>{active=false;};},[]);
 const [state,setState]=useState({loading:true,groups:[],reviews:{},run:null,unclassified:[],latest:null}),[error,setError]=useState(''),[revision,setRevision]=useState(0),[month,setMonth]=useState(''),[selectedRun,setSelectedRun]=useState('');
 useEffect(()=>{setMonth('');setSelectedRun('');},[company?.id,customerId,allCompanies]);
 useEffect(()=>{let cancelled=false;setError('');setState({loading:true,groups:[],reviews:{},run:null,unclassified:[],latest:null});
  async function load(){try{
   if(allCompanies&&customerId){
    const items=[];let data;let before;
    for(let page=1;;page++){data=await request('/api/transfers?'+new URLSearchParams({customer_id:customerId,page,page_size:250,...(before?{before}:{})}));if(cancelled)return;before=data.snapshot_before;items.push(...data.items);if(items.length>=data.total)break;}
    const normalized=scopeDashboardData({...data,items});
    const run=data.run_ids.length?{id:'all-companies',created:data.latest_created,status:'completed',summary:{timing:data.timing}}:null;
    if(!cancelled)setState({loading:false,...normalized,run,latest:run,runs:[]});return;
   }
   if(!company?.code){if(!cancelled)setState(s=>({...s,loading:false}));return;}
   const base='/api/runs?'+new URLSearchParams({company:company.code,customer_id:customerId||''});
   const [recent,list]=await Promise.all([request(base),request(base+'&status=completed')]);
   const latest=recent.items[0],completed=list.items.find(run=>run.id===selectedRun)||list.items[0];
   if(!completed){if(!cancelled)setState(s=>({...s,loading:false,latest}));return;}
   const [run,reviewResult,unclassified]=await Promise.all([request('/api/runs/'+completed.id),request('/api/runs/'+completed.id+'/reviews'),request('/api/runs/'+completed.id+'/unclassified')]);
   const groups=[];
   for(let page=1;;page++){const result=await request(`/api/runs/${completed.id}/transactions?page=${page}&page_size=250`);if(cancelled)return;if(result.focus_company!==company.code)throw new Error('The result belongs to a different company. Refresh the dashboard.');groups.push(...result.items);if(groups.length>=result.total)break;}
   if(!cancelled)setState({loading:false,groups,reviews:reviewResult.items,history:reviewResult.history||[],run,unclassified:unclassified.items,latest,runs:list.items});
  }catch(e){if(!cancelled){setError(e.message);setState(s=>({...s,loading:false}));}}}
  load();return()=>{cancelled=true;};
 },[company?.id,customerId,revision,selectedRun,allCompanies]);
 const all=useMemo(()=>processingMetrics(state.groups,state.reviews,state.unclassified,'',state.history),[state.groups,state.reviews,state.unclassified,state.history]);
 const metrics=useMemo(()=>processingMetrics(state.groups,state.reviews,state.unclassified,month,state.history),[state.groups,state.reviews,state.unclassified,month,state.history]);
 const manualValue=bench.manualSeconds??'',reviewValue=bench.reviewSeconds??'';
 const manualSeconds=manualValue===''?NaN:Number(manualValue),reviewSeconds=reviewValue===''?NaN:Number(reviewValue);
 const time=timeEstimate(metrics,all,state.run?.summary?.timing,manualSeconds,reviewSeconds);
 function benchmark(key,value){setBench(previous=>({...previous,[key]:value}));}
 async function saveBenchmarks(){setBenchSaving(true);setBenchError('');try{const saved=await post('/api/preferences/dashboard-benchmarks',{manualSeconds:manualValue===''?null:Number(manualValue),reviewSeconds:reviewValue===''?null:Number(reviewValue),expected_version:benchVersion});setBench(saved.dashboard_benchmarks||{});setBenchVersion(saved.version);}catch(e){setBenchError(e.message);}finally{setBenchSaving(false);}}
 const dates=metrics.entries.map(e=>e.source.date).filter(Boolean).sort();
 if(state.loading)return <section className="panel dashboard-empty" role="status">Loading the latest completed matching run...</section>;
 if(error)return <section className="error-message" role="alert">{error}<div className="admin-actions"><button className="button" onClick={()=>setRevision(r=>r+1)}>Retry</button></div></section>;
 if(!state.run)return <div className="dashboard-page dashboard-no-results"><section className="panel dashboard-empty dashboard-empty-state"><div className="dashboard-empty-copy"><span className="dashboard-empty-label">MATCHING OVERVIEW</span><h2>{state.latest?.status==='failed'?'The latest matching run needs attention':'Your transfer overview starts here'}</h2><p>{state.latest?`Latest run: ${state.latest.status}. Insights will appear when a matching run completes.`:'Import bank files and complete matching to see existing mappings, new matching work and accountant approvals.'}</p></div><div className="dashboard-empty-actions">{canImport&&<button type="button" className="button primary" onClick={onImport}>Import bank files</button>}<button type="button" className="button" onClick={()=>setRevision(r=>r+1)}>Refresh</button></div></section><StorageSummary/></div>;
 const cards=[
  ['Total transactions',metrics.total,'Distinct transfer-related source entries for the selected company and month, including entries needing classification. Ordinary non-transfer bank payments are outside this dashboard.','Transfer entries in this selection','neutral'],
  ['Already mapped',metrics.counts.existing,'Existing QBO mappings corroborated by the engine. Excluded from new matching work and time-saved credits.','Existing mapping retained','neutral'],
  ['Processed by this tool',metrics.processed,'Transfer entries examined for new matching work: total minus already mapped. Includes successful matches, suggestions and manual cases; processed does not mean successfully matched.','New matching work examined','neutral'],
  ['Engine matches to check',metrics.counts.enginePending,'New engine matches awaiting accountant acceptance, with no unresolved review or coding conflict.','Pair found; accountant check pending','neutral'],
  ['Approved without changes',metrics.counts.approvedUnchanged,'New engine matches accepted by an accountant with the same counterpart and no recorded rejection or different selection. Existing QBO mappings are excluded.','Engine match accepted unchanged','green'],
  ['Approved with human input',metrics.counts.approvedWithInput,'New work accepted after selecting a suggestion, changing or rejecting a match. Existing QBO mappings are excluded.','Suggestion selected or match revised','green'],
  ['Manual work required',metrics.counts.manual,'New work not approved and not ready as an engine match. Includes unmatched entries, uncertain suggestions, classification, coding conflicts and held or rejected candidates.','Algorithm has not completed this match','amber'],
  ...(metrics.counts.approvalUnknown?[['Approval details unavailable',metrics.counts.approvalUnknown,'Approved entries lacking saved candidate/counterpart provenance. These cannot be classified as unchanged or human-modified.','Historical approval selection not recorded','amber']]:[]),
 ];
 const chart=allCompanies?scopeBankChart(metrics.entries):metrics;
 const bankLabel=account=>{if(allCompanies){const [code,suffix]=account.split(' / ');const bank=registry.accounts.find(a=>a.company_code===code&&String(a.last_four)===suffix);return code+' / '+(bank?.bank_name||'Bank')+' / '+suffix;}const bank=registry?.accounts?.find(a=>a.company_code===company?.code&&String(a.last_four)===account);return (bank?.bank_name||'Account')+' / '+account;};
 return <div className="dashboard-page owner-dashboard processing-dashboard">
  <div className="dashboard-toolbar"><div><b>{allCompanies?'All Companies':company?.pseudoname||company?.name||'Selected company'}</b><span>{dates.length?`${date(dates[0],profile?.date_format)} - ${date(dates.at(-1),profile?.date_format)}`:'No entries in this selection'}</span></div><div className="dashboard-tools">{!allCompanies&&<label><FieldLabel text="Matching run"/><CustomSelect value={state.run.id} onChange={e=>{setMonth('');setSelectedRun(e.target.value);}}>{state.runs.map((run,index)=><option key={run.id} value={run.id}>{dateTime(run.created,profile?.timezone)}{run.file_count!=null?' | '+run.file_count+' files':''}{index===0?' | Latest':''}</option>)}</CustomSelect></label>}{allCompanies&&<span className="dashboard-scope-note">Latest completed result per company</span>}<label><FieldLabel text="Transaction month"/><CustomSelect value={month} onChange={e=>setMonth(e.target.value)}><option value="">All imported months</option>{all.months.map(m=><option key={m.month} value={m.month}>{monthLabel(m.month)}</option>)}</CustomSelect></label><button className="button" onClick={()=>setRevision(r=>r+1)}>Refresh</button></div></div>
  {!selectedRun&&state.latest?.id!==state.run.id&&<div className="page-note page-note-warning">A newer run is {state.latest?.status}. The completed snapshot remains selected.</div>}
  <div className={'dashboard-kpis'+(metrics.counts.approvalUnknown?' has-unknown':'')}>{cards.map(([label,value,help,caption,tone])=><Kpi key={label} label={label} value={count(value)} percent={percentage(value,metrics.total)} help={help} caption={caption} tone={tone}/>)}</div>
  {/* <div className="dashboard-reconciliation"><b>{count(metrics.total)} total = {count(metrics.counts.existing)} already mapped + {count(metrics.processed)} processed for new matching.</b>
  <span>New work = {count(metrics.counts.approvedUnchanged)} approved unchanged + {count(metrics.counts.approvedWithInput)} approved with input + {count(metrics.counts.enginePending)} engine matches to check + {count(metrics.counts.manual)} manual cases{metrics.counts.approvalUnknown?' + '+count(metrics.counts.approvalUnknown)+' approvals without selection details':''}.</span>
  </div> */}
  <section className="panel dashboard-timing"><Heading title="Time per transaction and estimated savings" help="Manual and review times are editable benchmarks, not measured staff activity. Tool runtime is measured for new runs; older runs without timing remain Not recorded. Savings credit only new engine matches approved unchanged, and deduct estimated review time plus the selected share of total tool runtime."/>
   <div className="dashboard-time-kpis"><Kpi label="Manual matching / transaction" value={Number.isFinite(manualSeconds)&&manualSeconds>0?seconds(manualSeconds):'Set benchmark'} percent={manualSeconds>0?'100':null} help="Your benchmark for completing one transfer match manually. No manual work stopwatch is currently recorded." caption={'User-supplied benchmark - editable below'}/><Kpi label="Tool + review / transaction" value={time.assisted!=null?seconds(time.assisted):'Not recorded'} percent={time.assisted!=null?percentage(time.assisted,manualSeconds):null} help="Whole-run loading/evidence/matching runtime divided by new-work entries, plus your review-time benchmark. This is an assisted-time estimate, not observed human review time." caption={`Tool average: ${seconds(time.perEntry)}; review benchmark: ${Number.isFinite(reviewSeconds)?seconds(reviewSeconds):'not set'}`}/><Kpi label={time.saved!=null&&time.saved<0?'Estimated extra time':'Estimated time saved'} value={elapsed(time.saved!=null&&time.saved<0?-time.saved:time.saved)} percent={time.savedPercent!=null?Math.abs(time.savedPercent).toFixed(1):null} help="Credits only approved unchanged new matches. Formula: approved unchanged x (manual benchmark - review benchmark) minus tool runtime allocated to all new work in the selected period. No credit is given to existing mappings or unresolved manual work." caption={time.saved!=null?`Estimated against manual work for ${count(time.credited)} unchanged approvals`:'Needs recorded runtime, both benchmarks and an unchanged approval'} tone={time.saved!=null&&time.saved>=0?'green':'neutral'}/></div>
   <details className="time-assumptions"><summary>Set time benchmarks and see the calculation</summary><div className="settings-form-grid"><label><FieldLabel text="Manual matching benchmark (seconds)"/><input type="number" min="1" max="86400" step="1" disabled={profile?.role==='viewer'} value={manualValue} onChange={e=>benchmark('manualSeconds',e.target.value)} placeholder="Example: 120"/></label><label><FieldLabel text="Review benchmark with the tool (seconds)"/><input type="number" min="0" max="86400" step="1" disabled={profile?.role==='viewer'} value={reviewValue} onChange={e=>benchmark('reviewSeconds',e.target.value)} placeholder="Example: 20"/></label></div>{benchError&&<p role="alert" className="error-message">{benchError}</p>}<div className="admin-actions"><button className="button" disabled={benchSaving||profile?.role==='viewer'} onClick={saveBenchmarks}>{benchSaving?'Saving...':'Save benchmarks'}</button></div><p><ExampleText>Example: 120 seconds manually and 20 seconds for review means 100 seconds saved per unchanged approval before deducting tool runtime.</ExampleText></p><p>Tool average = the entire recorded run time divided by new-work entries in that run. Selected-month estimates allocate that average to the selected entries. Upload, virus scanning and queue wait are excluded. Human review is estimated from your benchmark. Existing mappings, changed approvals and unresolved cases receive no time-saved credit.</p><p>{state.run.summary?.timing?'Runtime is recorded for this run. Benchmarks are your assumptions, saved to your database profile.':'This older run has no recorded runtime. Run matching again to measure it; queue timestamps are not substituted.'}</p></details>
  </section>
  <section className="panel dashboard-chart dashboard-bank-wide"><Heading title="Monthly activity by bank" help="Each bank/month column stacks already-mapped entries, approvals, engine matches awaiting checks and manual work. Hatching distinguishes existing mappings and manual cases. Totals appear above each column; hover or keyboard focus shows the breakdown. This replaces the duplicated bank-by-month table."/>{allCompanies&&<p className="muted">Both bank sides are shown; one transfer can contribute an entry to each bank.</p>}<BankMonthChart entries={chart.entries} banks={chart.banks} months={chart.months} bankLabel={bankLabel}/></section>
  <div className="owner-analysis-grid"><section className="panel dashboard-chart"><Heading title="Interbank and intercompany matching" help="Engine outcomes for new work only, excluding existing QBO mappings. Needs-classification entries are shown separately. These are static bars with detailed hovers."/><MatchingOutcomeChart groups={metrics.types} label="Engine matching outcomes for new transfer work"/></section><section className="panel dashboard-chart"><Heading title="Matching with bank-account references" help="Engine outcomes for new work with or without an explicit masked bank-account reference. A reference is evidence, not proof of accuracy. Existing mappings are excluded."/><MatchingOutcomeChart groups={referenceOutcomes(metrics.workEntries)} label="New matching work with and without account references"/></section></div>
 <StorageSummary/>
 </div>;
}

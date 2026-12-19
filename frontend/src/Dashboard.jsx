import AppIcon from './AppIcon.jsx';
import TransferDateRange from './TransferDateRange.jsx';
import {dashboardBankLabel,filterDashboardDates} from './dashboardFilters.js';
import StorageSummary from './StorageSummary.jsx';
import {scopeDashboardData,scopeBankChart} from './scopeDashboard.js';
import {BankMonthChart,MatchingOutcomeChart} from './OwnerCharts.jsx';
import React,{useEffect,useMemo,useRef,useState} from 'react';
import {request,post,allPages} from './api.js';
import {referenceOutcomes} from './dashboard.js';
import {transferLabels} from './transferPresentation.js';
import {processingMetrics,processingLabels,percentage,timeEstimate,captureMetrics,captureActivity,visibleChartActivity,CAPTURE_SERIES} from './processingMetrics.js';
import {InfoButton} from './Tooltips.jsx';
import CustomSelect from './CustomSelect.jsx';
import FieldLabel from './FieldLabel.jsx';
import ExampleText from './ExampleText.jsx';
import {date} from './review.js';
import {dateTime} from './time.js';
import './dashboard.css';

const count=value=>value.toLocaleString('en-US');
function Heading({title,help}){return <div className="dashboard-heading"><h2>{title}</h2><InfoButton label={title} text={help}/></div>;}
function Kpi({label,value,percent,help,caption,tone='neutral'}){return <article className={'dashboard-kpi '+tone}><div><span>{label}</span><InfoButton label={label} text={help}/></div><strong>{value}{percent!=null&&<span className="kpi-percentage"> ({percent}%)</span>}</strong><small>{caption}</small></article>;}
const seconds=value=>value==null?'Not recorded':value<1?value.toFixed(3)+'s':value.toFixed(1).replace(/\.0$/,'')+'s';
const elapsed=value=>value==null?'Not available':Math.abs(value)>=3600?(value/3600).toFixed(1)+'h':Math.abs(value)>=60?(value/60).toFixed(1)+'min':seconds(value);


// Only this customer's captures, without the captured rows the charts never use.
const captureUrl=customerId=>'/api/qbo/pending-observations/status?'+new URLSearchParams({customer_id:customerId||'',include_rows:'false'});
export default function Dashboard({company,allCompanies=false,customerId,registry,profile}){
 const [captures,setCaptures]=useState([]),[captureError,setCaptureError]=useState(''),[captureProcessing,setCaptureProcessing]=useState({});
 const [bench,setBench]=useState({}),[benchVersion,setBenchVersion]=useState(0),[benchError,setBenchError]=useState(''),[benchSaving,setBenchSaving]=useState(false);
 /* Savings benchmarks are disabled with the timing section.
 useEffect(()=>{let active=true;request('/api/preferences').then(value=>{if(active){setBench(value.dashboard_benchmarks||{});setBenchVersion(value.version);}}).catch(e=>{if(active)setBenchError(e.message);});return()=>{active=false;};},[]);
 */
 const refreshAttempt=useRef('');
 const [state,setState]=useState({loading:true,groups:[],reviews:{},run:null,unclassified:[],latest:null,runs:[]}),[error,setError]=useState(''),[revision,setRevision]=useState(0),[selectedRun,setSelectedRun]=useState(''),[range,setRange]=useState({from:'',to:''});
 useEffect(()=>{refreshAttempt.current='';setSelectedRun('');setRange({from:'',to:''});},[company?.id,customerId,allCompanies]);
 useEffect(()=>{let cancelled=false;setError('');setState({loading:true,groups:[],reviews:{},run:null,unclassified:[],latest:null,runs:[]});
  async function load(){try{
   if(allCompanies&&customerId){
    const data=await allPages('/api/transfers?'+new URLSearchParams({customer_id:customerId,entry_basis:'sources',include_rules:'true',page_size:5000}),{isCurrent:()=>!cancelled});
    if(!data)return;
    const items=data.items;
    const normalized=scopeDashboardData({...data,items});
    const run=data.run_ids.length?{id:'all-companies',created:data.latest_created,status:'completed',summary:{timing:data.timing},run_ids:data.run_ids}:null;
    if(!cancelled)setState({loading:false,...normalized,run,latest:run,runs:[]});return;
   }
   if(!company?.code){if(!cancelled)setState(s=>({...s,loading:false}));return;}
   const base='/api/runs?'+new URLSearchParams({company:company.code,customer_id:customerId||''});
   const [recent,list,capture]=await Promise.all([request(base),request(base+'&status=completed'),request(captureUrl(customerId))]);
   if(!cancelled){setCaptures(capture.items);setCaptureProcessing(capture.processing_states||{});setCaptureError('');}
   const latest=recent.items[0],active=capture.items.some(i=>i.company_id===company.id&&i.observed!=null)?capture.processing_states?.[company.id]:null;
   const completed=selectedRun?list.items.find(run=>run.id===selectedRun):active?(active.status==='completed'?(list.items.find(run=>run.id===active.run_id)||{id:active.run_id}):null):list.items[0];
   if(!completed){if(!cancelled)setState(s=>({...s,loading:false,latest,runs:list.items}));return;}
   const [run,reviewResult,unclassified]=await Promise.all([request('/api/runs/'+completed.id),request('/api/runs/'+completed.id+'/reviews'),request('/api/runs/'+completed.id+'/unclassified')]);
   const result=await allPages(`/api/runs/${completed.id}/transactions?page_size=5000&include_rules=true`,{isCurrent:()=>!cancelled});
   if(!result)return;
   if(result.focus_company!==company.code)throw new Error('The result belongs to a different company. Refresh the dashboard.');
   const groups=result.items;
   if(!cancelled)setState({loading:false,groups,reviews:reviewResult.items,history:reviewResult.history||[],run,unclassified:unclassified.items,latest,runs:list.items.some(r=>r.id===run.id)?list.items:[run,...list.items]});
  }catch(e){if(!cancelled){setError(e.message);setState(s=>({...s,loading:false}));}}}
  load();return()=>{cancelled=true;};
 },[company?.id,customerId,revision,selectedRun,allCompanies]);
 useEffect(()=>{let active=true,inFlight=false;setCaptures([]);setCaptureError('');
  async function loadCaptures(){if(inFlight||document.hidden)return;inFlight=true;try{const result=await request(captureUrl(customerId));if(active){setCaptures(result.items);setCaptureProcessing(result.processing_states||{});setCaptureError('');}}catch(e){if(active)setCaptureError(e.message);/* Keep the last good counts on screen. */}finally{inFlight=false;}}
  if(allCompanies)loadCaptures();const timer=setInterval(loadCaptures,30000);return()=>{active=false;clearInterval(timer);};
 },[company?.id,customerId,revision,allCompanies]);
 const currentCaptures=captures.filter(i=>(allCompanies?i.customer_id===customerId:i.company_id===company?.id)&&i.observed!=null);
 const liveCounts=!selectedRun&&currentCaptures.length>0;
 const staleCapture=liveCounts&&!allCompanies&&(captureProcessing[company?.id]?.status!=='completed'||captureProcessing[company?.id]?.run_id!==state.run?.id);
 useEffect(()=>{if(selectedRun||state.loading)return;const missing=allCompanies?currentCaptures.some(i=>captureProcessing[i.company_id]?.status==='completed'&&!state.run?.run_ids?.includes(captureProcessing[i.company_id]?.run_id)):captureProcessing[company?.id]?.status==='completed'&&captureProcessing[company?.id]?.run_id!==state.run?.id;const target=JSON.stringify([company?.id,allCompanies,captureProcessing]);if(missing&&refreshAttempt.current!==target){refreshAttempt.current=target;setRevision(r=>r+1);}},[captureProcessing,company?.id,state.run,state.loading,allCompanies,selectedRun]);
 // Timing-only metrics are disabled with the savings section.
 // const all=useMemo(()=>processingMetrics(staleCapture?[]:state.groups,state.reviews,staleCapture?[]:state.unclassified,'',state.history),[state.groups,state.reviews,state.unclassified,state.history,staleCapture]);
 const metrics=useMemo(()=>{const filtered=filterDashboardDates(staleCapture?[]:state.groups,staleCapture?[]:state.unclassified,range);return processingMetrics(filtered.groups,state.reviews,filtered.unclassified,'',state.history);},[state.groups,state.reviews,state.unclassified,range,state.history,staleCapture]);
 const retainCompleteCounts=liveCounts&&currentCaptures.some(i=>i.complete===false)&&(allCompanies?currentCaptures.every(i=>captureProcessing[i.company_id]?.status==='completed'):!staleCapture);
 const received=liveCounts&&!retainCompleteCounts?captureMetrics(currentCaptures,range):{total:metrics.total,rulesApplied:metrics.counts.rulesApplied,withoutRules:metrics.withoutRules};
 const awaitingProcessing=liveCounts?Math.max(0,received.withoutRules-metrics.processed-metrics.counts.existing-metrics.counts.excluded):0;
 const usingCaptureActivity=liveCounts&&!retainCompleteCounts&&(staleCapture||metrics.total<received.total);
 const manualValue=bench.manualSeconds??'',reviewValue=bench.reviewSeconds??'';
 const manualSeconds=manualValue===''?NaN:Number(manualValue),reviewSeconds=reviewValue===''?NaN:Number(reviewValue);
 // const time=timeEstimate(metrics,all,state.run?.summary?.timing,manualSeconds,reviewSeconds);
 function benchmark(key,value){setBench(previous=>({...previous,[key]:value}));}
 async function saveBenchmarks(){setBenchSaving(true);setBenchError('');try{const saved=await post('/api/preferences/dashboard-benchmarks',{manualSeconds:manualValue===''?null:Number(manualValue),reviewSeconds:reviewValue===''?null:Number(reviewValue),expected_version:benchVersion});setBench(saved.dashboard_benchmarks||{});setBenchVersion(saved.version);}catch(e){setBenchError(e.message);}finally{setBenchSaving(false);}}
 const dates=(metrics.entries.length?metrics.entries.map(e=>e.source.date):liveCounts?currentCaptures.flatMap(i=>Object.keys(i.daily_counts||{})).filter(day=>(!range.from||day>=range.from)&&(!range.to||day<=range.to)):[]).filter(Boolean).sort();
 if(state.loading)return <section className="panel dashboard-empty" role="status">Loading the latest completed matching run...</section>;
 if(error)return <section className="error-message" role="alert">{error}<div className="admin-actions"><button className="button" onClick={()=>setRevision(r=>r+1)}>Retry</button></div></section>;

 const cards=[
  ['Total received',received.total,liveCounts?'Observed rows in the latest capture per bank within the selected dates. Partial captures count only observed rows.':'Distinct source bank entries in the selected completed snapshots and dates. Both actual bank legs count when present.',retainCompleteCounts?'Last complete capture; new sweep incomplete':liveCounts?'Latest captured bank entries':'Bank entries in the selected dates','neutral'],
  // Temporarily hidden. Restore when requested:
  // [processingLabels.posted,metrics.counts.posted,'Accounting operations completed with verified QBO receipts. Existing linked entries are counted separately.','Verified in QuickBooks','green'],
  [processingLabels.partial,metrics.counts.partial,'A company operation remains unfinished or uncertain. Confirmed operations are preserved and are not posted again.','Review the unfinished posting','amber'],
  [processingLabels.excluded,metrics.counts.excluded,'Entries explicitly excluded by an accountant. Retained in the source total and excluded from new matching work.','Excluded from transfer matching','neutral'],
  [processingLabels.rulesApplied,received.rulesApplied,'Captured entries with QBO rule evidence. Retained in total received and bypassed by both matching stages. Rule evidence does not confirm posting.','Bypassed interbank and intercompany matching','neutral'],
  ['Without rules',received.withoutRules,'Total received minus rule-applied entries. These entries follow the matching workflow and existing accounting safeguards.','Eligible for processing checks','neutral'],
  ...(awaitingProcessing?[["Awaiting processing",awaitingProcessing,'Captured entries without rules not yet included in current completed results.','Open Fetch from QBO to process these entries','amber']]:[]),
  ['Entries checked for matching',metrics.processed,'Transfer entries examined for new matching work: total minus rule-applied entries, entries already recorded in QuickBooks and entries explicitly marked Not a transfer. Includes successful matches, suggestions and manual cases; processed does not mean successfully matched.','Excludes existing entries and non-transfers','neutral'],
  [processingLabels.enginePending,metrics.counts.enginePending,'New engine matches awaiting accountant acceptance, with no unresolved review or coding conflict.','Matching pair found; approval needed','neutral'],
  // Temporarily hidden. Restore when requested:
  // [processingLabels.approvedUnchanged,metrics.counts.approvedUnchanged,'New engine matches accepted by an accountant with the same counterpart and no recorded rejection or different selection. Existing QBO mappings are excluded.','Suggested match approved as shown','green'],
  // Temporarily hidden. Restore when requested:
  // [processingLabels.approvedWithInput,metrics.counts.approvedWithInput,'New work accepted after selecting a suggestion, changing or rejecting a match. Existing QBO mappings are excluded.','Matching choice or entry details changed','green'],
  [transferLabels.suggested,metrics.counts.suggestions,'Candidates scoring at least 75% that still need verification, including bank exceptions.','Compare the suggested entries','amber'],
   [transferLabels.low_review,metrics.counts.limited,'Candidates below 75%, unidentified entries and transactions without a counterpart.','More evidence may identify these entries','amber'],
   [processingLabels.manual,metrics.counts.manual,'Entries explicitly held by an accountant. Engine suggestions are counted separately.','Accountant requested follow-up','amber'],
  // Temporarily hidden. Restore when requested:
  // ...(metrics.counts.approvalUnknown?[[processingLabels.approvalUnknown,metrics.counts.approvalUnknown,'Approved entries lacking saved candidate/counterpart provenance. These cannot be classified as unchanged or human-modified.','Historical approval selection not recorded','amber']]:[]),
 ];
 // Approved and Posted are temporarily hidden from this chart. Restore when requested:
 // const chart=usingCaptureActivity?captureActivity(currentCaptures,range,allCompanies):allCompanies?scopeBankChart(metrics.entries):metrics;
 const chart=usingCaptureActivity?captureActivity(currentCaptures,range,allCompanies):visibleChartActivity(allCompanies?scopeBankChart(metrics.entries):metrics);
 const bankLabel=account=>dashboardBankLabel(account,registry,company?.code,allCompanies);
 return <div className="dashboard-page owner-dashboard processing-dashboard">
  <div className="dashboard-toolbar"><div><b>{allCompanies?'All Companies':company?.pseudoname||company?.name||'Selected company'}</b><span>{dates.length?`${date(dates[0],profile?.date_format)} - ${date(dates.at(-1),profile?.date_format)}`:'No entries in this selection'}</span></div><div className="dashboard-tools">{!allCompanies&&<label><FieldLabel text="Matching result"/><CustomSelect disabled={!state.runs?.length} value={selectedRun||state.run?.id||''} onChange={e=>{setSelectedRun(e.target.value);}}>{!state.run&&<option value="">{'\u2014'}</option>}{(state.runs||[]).map((run,index)=><option key={run.id} value={run.id}>{dateTime(run.created,profile?.timezone)}{run.file_count!=null?' | '+run.file_count+' files':''}{index===0?' | Latest':''}</option>)}</CustomSelect></label>}{allCompanies&&<span className="dashboard-scope-note">Latest completed result per company</span>}<TransferDateRange from={range.from} to={range.to} onChange={(from,to)=>setRange({from,to})}/><button className="button" onClick={()=>setRevision(r=>r+1)} aria-label="Refresh" data-tooltip="Refresh"><AppIcon name="refresh" size={18}/></button></div></div>
  {state.run&&state.latest&&!selectedRun&&state.latest.id!==state.run.id&&<div className="page-note page-note-warning">A newer run is {state.latest?.status}. The completed snapshot remains selected.</div>}
  {captureError&&<p className="page-note" role="alert">Capture counts could not be refreshed: {captureError}. Showing the last available counts; this retries automatically.</p>}
  <p className="page-note">{count(received.total)} total received = {count(received.rulesApplied)} rules applied + {count(received.withoutRules)} without rules. {liveCounts?(staleCapture?'Latest captured transactions await processing. Earlier matching results are hidden. Process transactions on Fetch from QBO to update the matching KPIs.':'Matching results include only transactions without rules from the current processed capture.'):'Counts follow the selected completed result and dates.'}</p>
  <div className={'dashboard-kpis'/* +(metrics.counts.approvalUnknown?' has-unknown':'') */}>{cards.map(([label,value,help,caption,tone])=><Kpi key={label} label={label} value={count(value)} percent={percentage(value,liveCounts?received.total:metrics.total)} help={help} caption={caption} tone={tone}/>)}</div>
  {/* <div className="dashboard-reconciliation"><b>{count(metrics.total)} total = {count(metrics.counts.existing)} entries already recorded in QuickBooks + {count(metrics.processed)} processed for new matching.</b>
  <span>New work = {count(metrics.counts.approvedUnchanged)} approved unchanged + {count(metrics.counts.approvedWithInput)} approved with input + {count(metrics.counts.enginePending)} engine matches to check + {count(metrics.counts.manual)} manual cases{metrics.counts.approvalUnknown?' + '+count(metrics.counts.approvalUnknown)+' approvals without selection details':''}.</span>
  </div> */}
  {awaitingProcessing>0&&<div className="dashboard-processing-callout"><div><b>{count(awaitingProcessing)} transactions are ready to process</b><p>Rule-applied entries are excluded. Open Fetch from QBO and select Process transactions to update matching results.</p></div><a className="button primary" href="#qbo">Open processing</a></div>}
  {/* <section className="panel dashboard-timing"><Heading title="Time per transaction and estimated savings" help="Manual and review times are editable benchmarks, not measured staff activity. Tool runtime is measured for new runs; older runs without timing remain Not recorded. Savings credit only new engine matches approved unchanged, and deduct estimated review time plus the selected share of total tool runtime."/>
   <div className="dashboard-time-kpis"><Kpi label="Estimated manual time per entry" value={Number.isFinite(manualSeconds)&&manualSeconds>0?seconds(manualSeconds):'\u2014'} percent={manualSeconds>0?'100':null} help="Your benchmark for completing one transfer match manually. No manual work stopwatch is currently recorded." caption={'User-supplied benchmark - editable below'}/><Kpi label="Estimated tool + review time per entry" value={time.assisted!=null?seconds(time.assisted):'\u2014'} percent={time.assisted!=null?percentage(time.assisted,manualSeconds):null} help="Whole-run loading/evidence/matching runtime divided by new-work entries, plus your review-time benchmark. This is an assisted-time estimate, not observed human review time." caption={`Tool average: ${seconds(time.perEntry)}; review benchmark: ${Number.isFinite(reviewSeconds)?seconds(reviewSeconds):'not set'}`}/><Kpi label={time.saved!=null&&time.saved<0?'Estimated extra time':'Estimated time saved'} value={time.saved==null?'\u2014':elapsed(time.saved<0?-time.saved:time.saved)} percent={time.savedPercent!=null?Math.abs(time.savedPercent).toFixed(1):null} help="Credits only approved unchanged new matches. Formula: approved unchanged x (manual benchmark - review benchmark) minus tool runtime allocated to all new work in the selected period. No credit is given to existing mappings or unresolved manual work." caption={time.saved!=null?`Estimated against manual work for ${count(time.credited)} unchanged approvals`:'Needs recorded runtime, both benchmarks and an unchanged approval'} tone={time.saved!=null&&time.saved>=0?'green':'neutral'}/></div>
   <details className="time-assumptions"><summary>Set estimated times and see the calculation</summary><div className="settings-form-grid"><label><FieldLabel text="Estimated manual time per entry (seconds)"/><input type="number" min="1" max="86400" step="1" disabled={profile?.role==='viewer'} value={manualValue} onChange={e=>benchmark('manualSeconds',e.target.value)} placeholder="Example: 120"/></label><label><FieldLabel text="Estimated review time per entry (seconds)"/><input type="number" min="0" max="86400" step="1" disabled={profile?.role==='viewer'} value={reviewValue} onChange={e=>benchmark('reviewSeconds',e.target.value)} placeholder="Example: 20"/></label></div>{benchError&&<p role="alert" className="error-message">{benchError}</p>}<div className="admin-actions"><button className="button" disabled={benchSaving||profile?.role==='viewer'} onClick={saveBenchmarks}>{benchSaving?'Saving...':'Save estimated times'}</button></div><p><ExampleText>Example: 120 seconds manually and 20 seconds for review means 100 seconds saved per unchanged approval before deducting tool runtime.</ExampleText></p><p>Tool average = the entire recorded run time divided by new-work entries in that run. Selected-month estimates allocate that average to the selected entries. Upload, virus scanning and queue wait are excluded. Human review is estimated from your benchmark. Existing mappings, changed approvals and unresolved cases receive no time-saved credit.</p><p>{state.run?.summary?.timing?'Runtime is recorded for this run. Benchmarks are your assumptions, saved to your database profile.':state.run?'This older run has no recorded runtime. Run matching again to measure it; queue timestamps are not substituted.':'Runtime is recorded when matching completes.'}</p></details>
  </section> */}
  <section className="panel dashboard-chart dashboard-bank-wide"><Heading title="Monthly activity by bank" help={usingCaptureActivity?'Captured source entries by transaction month and bank, split into Rules applied and Without rules. Receipt counts do not imply processing or posting.':'Source entries by month and bank, stacked by current processing and review status.'}/>{allCompanies&&<p className="muted">Charts and tiles use the same selected source entries and dates. A transfer contributes both bank sides when both are present in the selected results.</p>}<BankMonthChart entries={chart.entries} banks={chart.banks} months={chart.months} bankLabel={bankLabel} series={usingCaptureActivity?CAPTURE_SERIES:undefined}/></section>
  {metrics.workEntries.length?(<div className="owner-analysis-grid"><section className="panel dashboard-chart"><Heading title="Matching results by transfer type" help="Engine outcomes for new work only, excluding existing QBO mappings. Entries with unidentified classification appear in their own bar and remain No match found in Transfers. These are static bars with detailed hovers."/><MatchingOutcomeChart groups={metrics.types} label="Engine matching outcomes for new transfer work"/></section><section className="panel dashboard-chart"><Heading title="Matching results by bank details in the description" help="Engine outcomes for new work with or without an explicit masked bank-account reference. A reference is evidence, not proof of accuracy. Existing mappings are excluded."/><MatchingOutcomeChart groups={referenceOutcomes(metrics.workEntries)} label="New matching work with and without account references"/></section></div>):<section className="panel dashboard-matching-pending" role="status"><div><h2>{awaitingProcessing?'Matching is awaiting processing':'No matching results in this selection'}</h2><p>{awaitingProcessing?`${count(awaitingProcessing)} captured transactions without rules await processing. Bank activity is already shown above. Matching outcomes and measured processing time appear after the current run completes.`:'Capture and process eligible transactions, or adjust the date filter to see matching outcomes.'}</p></div><a className="button primary" href="#qbo">Open processing</a></section>}
 <StorageSummary/>
 </div>;
}

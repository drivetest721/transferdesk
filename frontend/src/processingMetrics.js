import {ownerMetrics,matchState} from './dashboard.js';
import {category} from './review.js';
import {transferLabels} from './transferPresentation.js';

export const PROCESS_SERIES=[
 ['rulesApplied','Rules applied','#8847b5'],
 ['existing',transferLabels.existing,'#8796a4'],
 ['posted',transferLabels.posted,'#126477'],
 ['partial',transferLabels.partial,'#aa4c13'],
 ['excluded',transferLabels.excluded,'#505050'],
 ['approvedUnchanged','Approved without changes','#318b4b'],
 ['approvedWithInput','Approved after changes','#298c91'],
 ['enginePending',transferLabels.ready,'#347fb1'],
 ['suggestions',transferLabels.suggested,'#d4a236'],
 ['limited',transferLabels.low_review,'#cf7864'],
 ['manual',transferLabels.held,'#9472ad'],
 ['approvalUnknown','Approval details unavailable','#b83d79'],
];
export const processingLabels=Object.fromEntries(PROCESS_SERIES.map(([key,label])=>[key,label]));

export function captureMetrics(items,range={}){
 let total=0,rulesApplied=0;
 for(const item of items)for(const [day,counts] of Object.entries(item.daily_counts||{})){
  if(range.from&&day<range.from||range.to&&day>range.to)continue;
  total+=counts.total;rulesApplied+=counts.rules_applied;
 }
 return {total,rulesApplied,withoutRules:total-rulesApplied};
}

export const CAPTURE_SERIES=[['rulesApplied','Rules applied','#8847b5'],['awaitingProcessing','Without rules','#e08024']];
export function captureActivity(items,range={},allCompanies=false){
 const entries=[];
 for(const item of items)for(const [day,counts] of Object.entries(item.daily_counts||{})){
  if(range.from&&day<range.from||range.to&&day>range.to)continue;
  const account=allCompanies?item.company+' / '+item.account:item.account;
  for(const [bucket,weight] of [['rulesApplied',counts.rules_applied],['awaitingProcessing',counts.total-counts.rules_applied]]){
   if(weight)entries.push({source:{account,company:item.company,date:day},bucket,weight});
  }
 }
 const banks=[...new Set(entries.map(e=>e.source.account))].sort().map(account=>({account,total:entries.filter(e=>e.source.account===account).reduce((n,e)=>n+e.weight,0)}));
 const months=[...new Set(entries.map(e=>e.source.date.slice(0,7)))].sort().map(month=>({month,total:entries.filter(e=>e.source.date.startsWith(month)).reduce((n,e)=>n+e.weight,0)}));
 return {entries,banks,months};
}

// Temporarily hidden from the monthly chart; the dashboard counts still include them.
// To restore them, empty this list: export const HIDDEN_CHART_BUCKETS=[];
export const HIDDEN_CHART_BUCKETS=['posted','approvedUnchanged','approvedWithInput','approvalUnknown'];
export function visibleChartActivity(chart){
 const entries=chart.entries.filter(e=>!HIDDEN_CHART_BUCKETS.includes(e.bucket));
 const count=matches=>entries.filter(matches).length;
 return {entries,
  banks:chart.banks.map(b=>({...b,total:count(e=>String(e.source.account||'Unknown')===b.account)})).filter(b=>b.total),
  months:chart.months.map(m=>({...m,total:count(e=>e.source.date?.startsWith(m.month))})).filter(m=>m.total)};
}

export const isAlreadyMapped=row=>(row.qboPosting?.source_status||row.qboPosting?.status)==='linked'&&row.qboPosting.receipts?.length>0||row.existingMapped===true||/^Existing QBO match corroborated/i.test(row.originalStatus||row.status||'');

export function processingMetrics(groups,reviews={},unclassified=[],month='',history=[]){
 const base=ownerMetrics(groups,reviews,month,history),seen=new Set(),entries=[];let postedUnchanged=0;
 for(const entry of base.entries){if(seen.has(entry.id))continue;seen.add(entry.id);
  const approval=ownerMetrics([entry],reviews,'',history);
  const originalPosting=entry.source.qboPosting,posting=originalPosting&&{...originalPosting,status:originalPosting.source_status||originalPosting.status};
  const bucket=entry.source.rulesApplied===true?'rulesApplied':posting?.status==='posted'&&posting.receipts?.length?'posted':['partial','uncertain','executing'].includes(posting?.status)?'partial':entry.decision==='Not a transfer'?'excluded':isAlreadyMapped(entry.source)?'existing':entry.decision==='Reviewed'?(approval.approvedUnchanged?'approvedUnchanged':approval.approvedWithHumanInput?'approvedWithInput':'approvalUnknown'):['Held for review','Check again later','Manual Processing'].includes(entry.decision)?'manual':entry.decision==='Candidate rejected'?'limited':entry.state==='matched'&&!entry.conflict?'enginePending':['matched','suggested'].includes(category(entry.source))?'suggestions':'limited';
  if(bucket==='posted'&&approval.approvedUnchanged)postedUnchanged++;
  entries.push({...entry,bucket});
 }
 for(const row of unclassified){if(seen.has(row.id)||month&&!row.date?.startsWith(month))continue;seen.add(row.id);entries.push({id:row.id,source:{...row,kind:'Needs classification',matchStatus:'unresolved'},options:[],state:'missing',decision:'',bucket:'limited'});}
 const counts=Object.fromEntries(PROCESS_SERIES.map(([key])=>[key,entries.filter(e=>e.bucket===key).length]));
 const months=[...new Set(entries.map(e=>e.source.date?.slice(0,7)).filter(Boolean))].sort().map(month=>({month,total:entries.filter(e=>e.source.date?.startsWith(month)).length}));
 const banks=[...new Set(entries.map(e=>String(e.source.account||'Unknown')))].sort().map(account=>({account,total:entries.filter(e=>String(e.source.account||'Unknown')===account).length}));
 const workEntries=entries.filter(e=>!['rulesApplied','existing','excluded'].includes(e.bucket));
 const types=['Interbank','Intercompany','Needs classification','Unclassified'].map(kind=>{const selected=workEntries.filter(e=>e.source.kind===kind);return {key:kind,label:({'Interbank':'Between own bank accounts','Intercompany':'Between companies','Needs classification':'Transfer type needs review','Unclassified':'Transfer type not identified'})[kind]||kind,total:selected.length,...Object.fromEntries(['matched','suggested','missing'].map(state=>[state,selected.filter(e=>matchState(e.source)===state).length]))};}).filter(g=>g.total);
 return {entries,counts,total:entries.length,withoutRules:entries.length-counts.rulesApplied,processed:workEntries.length,postedUnchanged,banks,months,types,workEntries};
}

export const percentage=(count,total)=>total?(count/total*100).toFixed(1).replace(/\.0$/,''):'0';

export function timeEstimate(metrics,allMetrics,timing,manualSeconds,reviewSeconds){
 const recorded=typeof timing?.processing_seconds==='number'&&Number.isFinite(timing.processing_seconds)&&timing.processing_seconds>=0;
 const perEntry=recorded&&allMetrics.processed>0?timing.processing_seconds/allMetrics.processed:null;
 const valid=Number.isFinite(manualSeconds)&&manualSeconds>0&&Number.isFinite(reviewSeconds)&&reviewSeconds>=0;
 const credited=metrics.counts.approvedUnchanged+(metrics.postedUnchanged||0);
 const manualTotal=valid?credited*manualSeconds:null;
 const saved=valid&&perEntry!=null&&credited>0?manualTotal-credited*reviewSeconds-perEntry*metrics.processed:null;
 return {perEntry,assisted:valid&&perEntry!=null?perEntry+reviewSeconds:null,credited,manualTotal,saved,savedPercent:saved!=null?saved/manualTotal*100:null};
}

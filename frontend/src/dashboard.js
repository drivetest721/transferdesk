import {category,reference} from './review.js';
import {decisionFor} from './transferPresentation.js';
export const STATUS_KEYS=['matched','suggested','missing'];
export const STATUS_LABELS={matched:'Match found',suggested:'Suggestions',missing:'No matching bank entry'};
export function matchState(row){const state=category(row);return state==='low_review'?'suggested':state==='manual'?'missing':state;}

export function dashboardMetrics(groups,reviews={},month=''){
 const seen=new Set(),entries=[];
 for(const group of groups){const row=group.source,key=JSON.stringify([row.kind,group.id]);if(seen.has(key)||month&&!row.date?.startsWith(month))continue;seen.add(key);
  const prior=decisionFor(group,reviews),review=reviews[group.id]||prior&&{...prior,candidate_id:row.id,counterpart_id:row.counterpartId};
  const decision=review?.decision||'',state=matchState(row),conflict=/^Conflict:/i.test(row.coding||'');
  entries.push({...group,review,state,decision,conflict,attention:decision!=='Reviewed'&&(state!=='matched'||conflict||['Held for review','Candidate rejected'].includes(decision))});
 }
 const counts={matched:0,suggested:0,missing:0},byAccount=new Map(),byMonth=new Map(),byCounterparty=new Map();let reviewed=0,attention=0,conflicts=0;
 for(const entry of entries){const r=entry.source;counts[entry.state]++;reviewed+=Number(entry.decision==='Reviewed');attention+=Number(entry.attention);conflicts+=Number(entry.conflict);
  const account=String(r.account||'Unknown');if(!byAccount.has(account))byAccount.set(account,{account,total:0,attention:0,matched:0,suggested:0,missing:0});const bank=byAccount.get(account);bank.total++;bank[entry.state]++;bank.attention+=Number(entry.attention);
  if(r.kind==='Intercompany'){const company=r.otherCompany||'Company not identified';if(!byCounterparty.has(company))byCounterparty.set(company,{company,total:0,attention:0,matched:0,suggested:0,missing:0});const related=byCounterparty.get(company);related.total++;related[entry.state]++;related.attention+=Number(entry.attention);}
  const key=r.date?.slice(0,7);if(key){if(!byMonth.has(key))byMonth.set(key,{month:key,matched:0,suggested:0,missing:0,total:0});const m=byMonth.get(key);m[entry.state]++;m.total++;}
 }
 const queue=entries.filter(e=>e.attention).sort((a,b)=>Number(b.conflict)-Number(a.conflict)||Number(b.state==='missing')-Number(a.state==='missing')||(a.source.date||'').localeCompare(b.source.date||'')||Math.abs(b.source.amount||0)-Math.abs(a.source.amount||0));
 return {counterparties:[...byCounterparty.values()].sort((a,b)=>b.attention-a.attention||a.company.localeCompare(b.company)),entries,total:entries.length,counts,reviewed,attention,conflicts,queue,accounts:[...byAccount.values()].sort((a,b)=>b.attention-a.attention||a.account.localeCompare(b.account)),months:[...byMonth.values()].sort((a,b)=>a.month.localeCompare(b.month)),types:['Interbank','Intercompany'].map(kind=>({kind,total:entries.filter(e=>e.source.kind===kind).length,...Object.fromEntries(STATUS_KEYS.map(state=>[state,entries.filter(e=>e.source.kind===kind&&e.state===state).length]))}))};
}

export function ownerMetrics(groups,reviews={},month='',history=[]){
 const base=dashboardMetrics(groups,reviews,month),banks=new Map();let ready=0,investigate=0;
 for(const entry of base.entries){
  const r=entry.source,account=String(r.account||'Unknown');
  if(!banks.has(account))banks.set(account,{account,total:0,pending:0,months:{}});
  const bank=banks.get(account);bank.total++;const m=r.date?.slice(0,7);if(m)bank.months[m]=(bank.months[m]||0)+1;
  if(entry.decision!=='Reviewed'){bank.pending++;if(entry.state==='matched'&&!entry.attention)ready++;else investigate++;}
 }
 let approvedUnchanged=0,approvedWithHumanInput=0,approvalUnclassified=0;
 for(const entry of base.entries){
  if(entry.decision!=='Reviewed')continue;
  const review=entry.review,accepted=entry.options.find(row=>row.matchStatus==='matched'&&row.counterpartId);
  if(!review?.candidate_id&&!review?.counterpart_id){approvalUnclassified++;continue;}
  const samePair=accepted&&(review.counterpart_id?review.counterpart_id===accepted.counterpartId:review.candidate_id===accepted.id);
  const changedBefore=review.entry_descriptions_edited||entry.source.qboPosting?.human_input||history.some(item=>{
   if(entry.run_id&&item.run_id&&entry.run_id!==item.run_id)return false;
   const ownId=entry.source.sourceId||entry.id,otherId=entry.source.counterpartId;
   const own=[entry.id,ownId,entry.run_id&&entry.run_id+':'+ownId].includes(item.source_id);
   const reciprocal=otherId&&[otherId,entry.run_id&&entry.run_id+':'+otherId].includes(item.source_id);
   if(!own&&!reciprocal)return false;
   const expectedOther=reciprocal?ownId:accepted?.counterpartId;
   return item.entry_descriptions_edited||item.decision==='Candidate rejected'||(expectedOther&&item.counterpart_id&&item.counterpart_id!==expectedOther);
  });
  if((samePair||entry.source.groupReconciliation&&review?.candidate_id===entry.source.id)&&!changedBefore)approvedUnchanged++;else approvedWithHumanInput++;
 }
 return {...base,approvedUnchanged,approvedWithHumanInput,approvalUnclassified,pending:base.total-base.reviewed,ready,investigate,banks:[...banks.values()].sort((a,b)=>b.pending-a.pending||a.account.localeCompare(b.account))};
}

export function hasBankReference(row){return reference(row)!==null;}
export function referenceOutcomes(entries){
 return [{key:'referenced',label:'Bank account named in description'},{key:'unreferenced',label:'No bank account named in description'}].map(group=>{
  const selected=entries.filter(e=>hasBankReference(e.source)===(group.key==='referenced'));
  return {...group,total:selected.length,...Object.fromEntries(STATUS_KEYS.map(key=>[key,selected.filter(e=>e.state===key).length]))};
 });
}


import {decisionFor} from './transferPresentation.js';

export function scopeDashboardData(data){
 const reviews={...data.reviews},history=[...(data.history||[])];
 const groups=data.items.map(group=>{
  const prior=decisionFor(group,reviews);
  if(prior&&!reviews[group.id]){
   reviews[group.id]={...prior,candidate_id:group.source.id,counterpart_id:group.source.counterpartId};
   const mirrored=group.run_id+':'+prior.source_id;
   history.push(...history.filter(item=>item.source_id===mirrored).map(item=>({...item,source_id:group.id})));
  }
  return {...group,source:{...group.source,rawAccount:group.source.account,account:group.source.company+' / '+group.source.account}};
 });
 return {groups,reviews,history,unclassified:(data.unclassified||[]).map(r=>({...r,rawAccount:r.account,account:r.company+' / '+r.account}))};
}

export function scopeBankChart(entries){
 const seen=new Set(),rows=[];
 for(const entry of entries){
  const r=entry.source,key=r.sourceId||entry.id;
  if(!seen.has(key)){seen.add(key);rows.push(entry);}
  const paired=r.matchStatus==='matched'||entry.decision==='Reviewed'||r.existingMapped===true;
  if(paired&&r.counterpartId&&r.otherDate&&r.otherAmount!=null&&!seen.has(r.counterpartId)){
   seen.add(r.counterpartId);rows.push({...entry,id:entry.id+':counterpart',source:{...r,company:r.otherCompany,account:r.otherCompany+' / '+r.otherAccount,date:r.otherDate,amount:r.otherAmount}});
  }
 }
 const banks=[...new Set(rows.map(r=>r.source.account))].sort().map(account=>({account,total:rows.filter(r=>r.source.account===account).length}));
 const months=[...new Set(rows.map(r=>r.source.date?.slice(0,7)).filter(Boolean))].sort().map(month=>({month,total:rows.filter(r=>r.source.date?.startsWith(month)).length}));
 return {entries:rows,banks,months};
}

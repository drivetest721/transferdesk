export function activityOrigin(event){
 if(['human','algorithm'].includes(event.origin))return event.origin;
 return /^(automatic matching|algorithm|system|worker|scheduler)$/i.test(event.actor||'')||/^Matching (started|completed|failed)$/i.test(event.action||'')?'algorithm':'human';
}

export function transactionChanged(event){
 if(event.entry_descriptions_edited)return true;
 const transaction=event.transaction;
 const fields=['amount','cents','date','account','company','description','counterpartId','counterpart_id','candidate_id','currency','otherAccount','otherCompany','otherAmount','otherDate'];
 if(event.before&&event.after&&fields.some(key=>key in event.before&&key in event.after&&JSON.stringify(event.before[key])!==JSON.stringify(event.after[key])))return true;
 return !!transaction&&/candidate rejected|not a match|reassign|correct|transaction.*(?:changed|updated|edited)|undo|undone/i.test(event.action||'');
}

export const changeFlagLabel=event=>event.entry_descriptions_edited?'Proposed description edited':'Transaction changed';

export function annotateActivityChanges(items){
 const previous=new Map(),annotated=new Map();
 const ordered=items.map((event,index)=>({event,index})).sort((a,b)=>(a.event.time||'').localeCompare(b.event.time||'')||a.index-b.index);
 for(const {event} of ordered){
  if(!event.transaction||!/^(Reviewed|Approved)$/i.test(event.action||''))continue;
  const key=JSON.stringify([event.run_id,event.transaction_id||event.transaction.sourceId]);
  const prior=previous.get(key);
  if(prior&&['counterpartId','otherCompany','otherAccount'].some(field=>prior[field]!==event.transaction[field])){
   annotated.set(event,{...event,before:prior,after:event.transaction});
  }
  previous.set(key,event.transaction);
 }
 return items.map(event=>annotated.get(event)||event);
}

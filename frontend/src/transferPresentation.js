import {formatMoney} from './currency.js';
import {category} from './review.js';
import {cardAccent} from './cardAccent.js';

export function companyColor(code,registry){
 const company=registry.companies.find(c=>c.code===code);
 return cardAccent(company?.id||code,registry.companies.map(c=>c.id))['--card-accent'];
}

export function decisionFor(group,decisions){
 if(decisions[group.id])return decisions[group.id];
 const row=group.source;
 return Object.values(decisions).find(d=>(!group.run_id||d.run_id===group.run_id)&&d.source_id===row.counterpartId&&d.counterpart_id===row.sourceId);
}
export function transferState(group,decisions){
 const decision=decisionFor(group,decisions)?.decision;
 if(decision==='Not a transfer')return 'excluded';
 if(decision==='Candidate rejected')return 'missing';
 if(['Held for review','Check again later'].includes(decision))return 'suggested';
 if(group.source.existingMapped===true)return 'posted';
 if(decision==='Reviewed')return 'approved';
 const engine=group.source.matchStatus;
 if(['account_identified_missing_transaction','unresolved','missing'].includes(engine))return 'missing';
 if(engine==='matched'||engine==='suggested')return engine;
 return category(group.source);
}
export const transferLabels={ready:'Ready to Post',matched:'Ready to Post',suggested:'Needs review',missing:'No match found',approved:'Approved',posted:'Posted',excluded:'Not a transfer'};
export function inTransferView(group,decisions,view){const state=transferState(group,decisions);return view==='all'?state!=='excluded':view==='approved'?decisionFor(group,decisions)?.decision==='Reviewed':view==='ready'?['matched','approved'].includes(state):state===view;}
export function uniqueTransferGroups(groups){
 const seen=new Set();return groups.filter(group=>{const row=group.source;const key=row.matchStatus==='matched'&&row.counterpartId?JSON.stringify([row.sourceId,row.counterpartId].sort()):JSON.stringify([row.sourceId||group.id]);if(seen.has(key))return false;seen.add(key);return true;});
}
export const activityLabel=value=>({'Reviewed':'Approved','Candidate rejected':'Not a match','Held for review':'Held for review'}[value]||value);
export function transferLegs(row){
 const source={company:row.company,account:row.account,date:row.date,amount:row.amount,description:row.description};
 const counterpart=row.otherAmount==null?null:{company:row.otherCompany,account:row.otherAccount,date:row.otherDate,amount:row.otherAmount,description:row.otherDescription};
 return {out:source.amount<0?source:counterpart,in:source.amount>0?source:counterpart};
}
export function absoluteMoney(amount){return Math.abs(amount||0).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}
export function currencyTotals(groups,registry){
 const totals=new Map();
 for(const {source} of groups){
  const bank=registry.accounts.find(a=>a.company_code===source.company&&String(a.last_four)===String(source.account));
  const currency=bank?.currency||source.currency||'';
  totals.set(currency,(totals.get(currency)||0)+Math.abs(Math.round(source.amount*100)));
 }
 return [...totals].map(([currency,cents])=>`${formatMoney(cents/100,currency)}${currency?'':' (currency not set)'}`).join(' / ')||'No amounts';
}

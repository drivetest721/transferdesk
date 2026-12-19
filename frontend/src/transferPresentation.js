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
 if(!row.sourceId||!row.counterpartId)return undefined;
 return Object.values(decisions).find(d=>(!group.run_id||d.run_id===group.run_id)&&d.source_id===row.counterpartId&&d.counterpart_id===row.sourceId);
}
export function transferState(group,decisions){
 const posting=group.source.qboPosting;
 if(posting?.status==='posted'&&posting.receipts?.length)return 'posted';
 if(posting?.status==='linked'&&posting.receipts?.length)return 'existing';
 if(['ready','partial','uncertain','executing','failed','stale'].includes(posting?.status))return 'partial';
 const decision=decisionFor(group,decisions)?.decision;
 if(decision==='Not a transfer')return 'excluded';
 if(decision==='Candidate rejected')return 'missing';
 if(['Held for review','Check again later','Manual Processing'].includes(decision))return 'held';
 if(decision==='Reviewed')return 'approved';
 if(group.source.existingMapped===true)return 'existing';
 return category(group.source);
}
// Temporarily hidden: approved, posted and held. Restore the full list when requested:
// export const TRANSFER_TILE_ORDER=['ready','approved','posted','suggested','held','low_review'];
export const TRANSFER_TILE_ORDER=['ready','suggested','low_review'];
export const transferLabels={partial:'QBO posting needs attention',ready:'Ready for approval',matched:'Ready for approval',suggested:'Needs review',low_review:'Manual action needed',held:'Held for review (held for > 3 working days)',manual:'Held for review (held for > 3 working days)',missing:'No matching bank entry',approved:'Approved but not posted',posted:'Posted to QBO',existing:'Existing QBO entry verified',excluded:'Not a transfer'};
// The status shown on a Transfers row or drawer title; '' means it is hidden for now.
// An unfinished QBO posting stays visible so that it can still be recovered.
// To restore every status, return transferLabels[state].
export function visibleStateLabel(state){
 if(state==='missing')return transferLabels.low_review; // Counted in the same tile.
 return ['matched','suggested','low_review','partial'].includes(state)?transferLabels[state]:'';
}
// Saved landing views and older links may name a view that is no longer offered.
export function offeredView(status){
 const view={matched:'ready',missing:'low_review'}[status]||status;
 return TRANSFER_TILE_ORDER.includes(view)?view:'all';
}
export const transferTileDescriptions={ready:'High Confidence 95% +',suggested:'Low Confidence 75% to 95%',low_review:'No Confidence Less than 75%'};
export function qboPostingLabel(posting){
 if(!posting)return 'Not posted to QBO';
 return {posted:'Posted to QBO',linked:'Existing QBO entry verified',executing:'Posting to QBO…',uncertain:'QBO result needs verification',partial:'QBO posting needs attention',failed:'QBO posting failed',ready:'QBO post prepared',stale:'QBO post needs a fresh check',preview:'QBO post preview'}[posting.status]||'Not posted to QBO';
}
export function inTransferView(group,decisions,view){if(group.source.rulesApplied)return false;const state=transferState(group,decisions);return view==='all'?state!=='excluded':view==='approved'?state==='approved':view==='ready'?state==='matched':view==='low_review'?['low_review','missing'].includes(state):view==='manual'?state==='held':state===view;}
export function uniqueTransferGroups(groups){
 const seen=new Set();return groups.filter(group=>{const row=group.source;const key=row.matchStatus==='matched'&&row.counterpartId?JSON.stringify([row.sourceId,row.counterpartId].sort()):JSON.stringify([row.sourceId||group.id]);if(seen.has(key))return false;seen.add(key);return true;});
}
export const activityLabel=value=>({'Reviewed':'Approved','Candidate rejected':'Manual Processing','Held for review':'Held for review'}[value]||value);
// Two companies can own banks ending in the same four digits, so a bank filter
// across companies carries COMPANY|digits. The server export accepts the same value.
export function matchesAccount(row,account){const cut=account.lastIndexOf('|');return String(row.account)===account.slice(cut+1)&&(cut<0||row.company===account.slice(0,cut));}
export function accountOptions(groups,registry){
 const qualified=new Set(groups.map(g=>g.source.company)).size>1,options=new Map();
 for(const {source} of groups){
  const value=qualified?source.company+'|'+source.account:String(source.account);if(options.has(value))continue;
  const bank=registry.accounts.find(a=>a.company_code===source.company&&String(a.last_four)===String(source.account));
  options.set(value,[qualified?source.company:null,bank?.pseudoname||bank?.name,source.account].filter(Boolean).join(' / '));
 }
 return [...options].map(([value,label])=>({value,label})).sort((a,b)=>a.label.localeCompare(b.label));
}
// Amounts match as stored or as displayed: 1500, 1500.00 and 1,500.00.
export function transferMatchesQuery(group,query){
 const wanted=query.trim().toLowerCase();if(!wanted)return true;
 return group.options.some(r=>[r.company,r.account,r.otherCompany,r.otherAccount,r.description,r.otherDescription,r.amount==null?'':Number(r.amount).toFixed(2)+' '+(r.amount<0?'-':'')+absoluteMoney(r.amount)].join(' ').toLowerCase().includes(wanted));
}
export function transferLegs(row){
 const source={company:row.company,account:row.account,date:row.date,amount:row.amount,description:row.description};
 if(row.groupReconciliation){const group=row.groupReconciliation,opposite=row.amount<0?group.incoming:group.outgoing;const summary={company:opposite[0].company,account:`Group (${opposite.length} entries)`,date:opposite[0].date,amount:row.amount<0?group.total:-group.total,description:'Balanced group; no individual row assignment'};return row.amount<0?{out:source,in:summary}:{out:summary,in:source};}
 const counterpart=row.otherAmount==null?null:{company:row.otherCompany,account:row.otherAccount,date:row.otherDate,amount:row.otherAmount,description:row.otherDescription};
 return {out:source.amount<0?source:counterpart,in:source.amount>0?source:counterpart};
}
// The row the Transfers table shows: the reviewed candidate, otherwise the engine's first choice.
export function shownRow(group,decisions){return group.options.find(r=>r.id===decisions[group.id]?.candidate_id)||group.source;}
// From is the company money leaves, To the company receiving it. The server export applies the same rule.
export function matchesCompanies(row,from,to){const legs=transferLegs(row);return (!from||legs.out?.company===from)&&(!to||legs.in?.company===to);}
export function companyOptions(groups,decisions,registry,side){
 const codes=new Set(groups.map(g=>transferLegs(shownRow(g,decisions))[side]?.company).filter(Boolean));
 return [...codes].map(code=>({value:code,label:registry.companies.find(c=>c.code===code)?.pseudoname||code})).sort((a,b)=>a.label.localeCompare(b.label));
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

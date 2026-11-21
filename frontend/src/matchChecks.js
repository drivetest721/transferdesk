import {reference} from './review.js';

export function matchChecks(row,registry={accounts:[]}){
 const group=row.groupReconciliation;
 const source={...row,sourceId:row.sourceId,meta:row.provenance?.source||{}};
 const other=row.otherAmount==null?null:{company:row.otherCompany,account:row.otherAccount,date:row.otherDate,
  amount:row.otherAmount,description:row.otherDescription,currency:row.provenance?.counterpart?.currency||'',meta:row.provenance?.counterpart||{}};
 const legs=group?[...group.outgoing,...group.incoming].map(leg=>({...leg,meta:leg.provenance||{}})):[source,...(other?[other]:[])];
 const complete=!!group||!!other;
 const gap=complete?(group?Math.max(...legs.map(leg=>Date.parse(leg.date)))-Math.min(...legs.map(leg=>Date.parse(leg.date))):Math.abs(Date.parse(row.date)-Date.parse(other.date)))/86400000:null;
 const cents=value=>Math.round(Number(value)*100);
 const references=leg=>leg.meta.bank_references??(reference(leg)?[reference(leg)]:[]);
 const hasReferences=legs.some(leg=>references(leg).length);
 const referencesAgree=complete&&legs.every(leg=>!leg.meta.reference_direction_conflict&&(!references(leg).length||legs.filter(partner=>partner.amount*leg.amount<0).every(partner=>references(leg).includes(String(partner.account)))));
 const ownership=legs.map(leg=>leg.meta.ownership_verified??registry.accounts?.find(bank=>bank.company_code===leg.company&&String(bank.last_four)===String(leg.account))?.ownership_verified);
 const currencies=legs.map(leg=>leg.currency||leg.meta.currency||'');
 const duplicates=legs.map(leg=>leg.meta.duplicate_count);
 const origins=legs.map(leg=>leg.meta.origin);
 const identity=['matched','group_matched'].includes(row.originalMatchStatus||row.matchStatus);
 const codingConflict=/^Conflict:/i.test(row.coding||'');
 const check=(id,label,state,detail)=>({id,label,state,detail});
 return [
  check('amount',group?'Withdrawal and receipt totals balance':'Exactly equal bank amounts',complete&&(group?legs.reduce((sum,leg)=>sum+cents(leg.amount),0)===0:Math.abs(cents(row.amount))===Math.abs(cents(other.amount)))?'pass':'fail',complete?'Compared in exact cents.':'Counterpart amount is unavailable.'),
  check('direction',group?'Money-out and money-in counts agree':'One money out and one money in',complete&&(group?group.outgoing.length===group.incoming.length:row.amount*other.amount<0)?'pass':'fail',group?'Every member belongs to one side of the balanced group.':complete?'Compared both signed amounts.':'Counterpart direction is unavailable.'),
  check('same-date','Date option: same calendar day',gap===0?'pass':'na',gap===0?'Both bank sides have the same date.':'The same-day option does not apply; see the date-window option.'),
  check('date-window','Date option: one or two calendar days apart',gap===0?'na':gap!=null&&gap>0&&gap<=2?'pass':'fail',gap===0?'Not applicable because the same-day option passed.':gap==null?'Counterpart date is unavailable.':`${gap} calendar day(s) apart; the maximum is two.`),
  check('references','Description bank references agree',!hasReferences?'na':referencesAgree?'pass':'fail',!hasReferences?'No recognized account reference is supplied.':referencesAgree?'References identify the proposed opposite bank account(s).':'A referenced bank, direction or counterpart is missing or conflicting.'),
  check('ownership','Bank ownership verified',!complete?'na':ownership.every(value=>value===true)?'pass':ownership.some(value=>value===false)?'fail':'na','Uses saved ownership evidence for both bank sides.'),
  check('currency','Declared currencies agree',!complete||currencies.some(value=>!value)?'na':new Set(currencies).size===1?'pass':'fail',currencies.some(value=>!value)?'Currency is not supplied for every bank entry; verify it.':'No currency conversion is assumed.'),
  check('transfer-evidence','Transfer evidence supports the bank movement',!complete?'na':hasReferences||legs.every(leg=>leg.meta.transfer_evidence??/\btransfer\b|due\s*to\s*\/\s*from/i.test(leg.description||''))?'pass':'fail','Bank references or supported transfer wording on both sides distinguish a transfer from unrelated equal-amount payments.'),
  check('identity',group?'Balanced group membership identified':'Unique mutual counterpart identified',identity?'pass':'fail',group?'The group is identified without inventing individual row links.':identity?'Both bank entries uniquely support this identity.':'A unique eligible counterpart has not been established.'),
  check('observations','No unresolved overlapping-export observations',!complete||duplicates.some(value=>value==null)?'na':duplicates.every(value=>value===1)?'pass':'fail','Equal-looking physical rows can be legitimate separate entries; overlapping exports need verification.'),
  check('raw-direction','Explicit direction from raw bank entries',!complete||origins.some(value=>!value)||legs.some(leg=>!leg.meta.direction_basis)?'na':legs.every(leg=>leg.meta.origin==='Raw'&&!/inferred/i.test(leg.meta.direction_basis||''))?'pass':'fail','Categorized-only or inferred directions require additional review.'),
  check('coding','Prior coding agrees — separate accounting check',codingConflict?'fail':legs.some(leg=>leg.meta.categorized_evidence)||row.existingMapped?'pass':'na',codingConflict?'Prior coding conflicts with bank evidence; correction is separate from identifying the bank movement.':'Only assessed when categorized evidence is available.'),
  check('exceptions','No unresolved bank-pair exception',!row.exceptionCodes?.length?'na':row.approvalBlocked||row.managerRequired||row.originalMatchStatus&&row.matchStatus!==row.originalMatchStatus?'fail':'pass',row.exceptionCodes?.length?row.exceptionCodes.join(', '):'No bank-pair exception applies to this entry.'),
 ];
}

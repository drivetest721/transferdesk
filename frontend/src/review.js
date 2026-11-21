import {formatMoney} from './currency.js';
import {dateOnly} from './time.js';
export const category=r=>{
 const engine=r.matchStatus||(/suggested/i.test(r.status)?'suggested':/missing|no valid|unresolved/i.test(r.status)?'missing':'matched');
 if(['account_identified_missing_transaction','unresolved','missing'].includes(engine))return 'missing';
 const score=Math.round(Number(r.score||0)*1e8)/1e6;
 if(score<75)return 'low_review';
 return score>=95&&['matched','group_matched'].includes(engine)&&!r.approvalBlocked&&!r.managerRequired?'matched':'suggested';
};
export const tone=r=>r.score>=.95?'green':r.score<.75?'red':'yellow';
export const reference=r=>r.description?.match(/\b(?:transfer\s+(?:to|from)|checking|savings|account|acct)\b[^;\n]{0,160}?(?:x{2,}|\*{2,})\s*(\d{4})(?!\d)/i)?.[1]||r.description?.match(/\b(?:account|acct)(?:\s+(?:number|no\.?))?\s*(?:ending\s+(?:in\s+)?|[#:]\s*)(\d{4})(?!\d)/i)?.[1]||null;
export const money=(n,currency='')=>formatMoney(n,currency,{signed:true});
export const date=dateOnly;
export function groupRows(rows){const map=new Map();for(const r of rows){const key=r.sourceId?JSON.stringify([r.kind,r.sourceId]):JSON.stringify([r.kind,r.date,r.company,r.account,r.description,r.amount]);if(!map.has(key))map.set(key,{id:r.sourceId||r.id,source:r,options:[]});map.get(key).options.push(r);}return [...map.values()];}
export function filterRows(groups,{kind,status='all',query='',account='',month=''}){return groups.filter(g=>g.source.kind===kind&&(status==='all'||category(g.source)===status)&&(!account||g.source.account===account)&&(!month||g.source.date.startsWith(month))&&(!query||g.options.some(r=>[r.description,r.otherDescription,r.account,r.otherAccount,r.otherCompany,r.amount].join(' ').toLowerCase().includes(query.toLowerCase()))));}

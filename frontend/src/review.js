import {dateOnly} from './time.js';
export const category=r=>/suggested/i.test(r.status)?'suggested':/missing|no valid/i.test(r.status)?'missing':'matched';
export const tone=r=>r.score>.85?'green':r.score<.5?'red':'yellow';
export const reference=r=>r.description?.match(/x{3}(\d{4})/i)?.[1]||null;
export const money=n=>n==null?'Not available':`${n<0?'−':'+'}${Math.abs(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}`;
export const date=dateOnly;
export function groupRows(rows){const map=new Map();for(const r of rows){const key=r.sourceId?JSON.stringify([r.kind,r.sourceId]):JSON.stringify([r.kind,r.date,r.company,r.account,r.description,r.amount]);if(!map.has(key))map.set(key,{id:r.sourceId||r.id,source:r,options:[]});map.get(key).options.push(r);}return [...map.values()];}
export function filterRows(groups,{kind,status='all',query='',account='',month=''}){return groups.filter(g=>g.source.kind===kind&&(status==='all'||category(g.source)===status)&&(!account||g.source.account===account)&&(!month||g.source.date.startsWith(month))&&(!query||g.options.some(r=>[r.description,r.otherDescription,r.account,r.otherAccount,r.otherCompany,r.amount].join(' ').toLowerCase().includes(query.toLowerCase()))));}

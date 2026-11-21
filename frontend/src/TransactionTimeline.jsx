import React from 'react';
import {dateTime} from './time.js';
import {activityLabel} from './transferPresentation.js';
import {activityOrigin,transactionChanged,annotateActivityChanges,changeFlagLabel} from './activityPresentation.js';
import AppIcon from './AppIcon.jsx';

export default function TransactionTimeline({items=[],timezone}){
 if(!items.length)return <p className="muted">No recorded activity.</p>;
 const events=annotateActivityChanges(items);
 return <div className="transaction-timeline">{[['human','Accountant activity','person'],['algorithm','Algorithm activity','algorithm']].map(([origin,title,icon])=>{
  const entries=events.filter(item=>activityOrigin(item)===origin);
  return <details className={'timeline-section timeline-'+origin} key={origin} aria-label={title} open={origin==='human'}><summary><AppIcon name={icon} size={20}/><span>{title}</span><span className="timeline-chevron" aria-hidden="true"/></summary>{!entries.length?<p className="timeline-empty">No {origin==='human'?'accountant':'algorithm'} activity recorded.</p>:<ol>{entries.map((item,index)=><li key={item.id} className={transactionChanged(item)?'timeline-event timeline-event-changed':'timeline-event'}><span className="timeline-number" aria-label={'Activity '+(index+1)}>{index+1}</span><div><div className="timeline-event-meta"><time>{dateTime(item.time,timezone)}</time><span>{item.actor||'Unknown actor'}</span></div><strong>{activityLabel(item.action)}</strong>{transactionChanged(item)&&<span className="timeline-change-flag">{changeFlagLabel(item)}</span>}{item.note&&<p>{item.note}</p>}{item.entry_descriptions_edited&&<details className="timeline-entry-descriptions"><summary>Saved entry descriptions</summary><dl>{Object.entries(item.entry_descriptions||{}).map(([index,text])=><div key={index}><dt>Line {Number(index)+1}</dt><dd>{text}</dd></div>)}</dl></details>}</div></li>)}</ol>}</details>;
 })}</div>;
}

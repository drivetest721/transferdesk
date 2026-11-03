export const share=(value,total)=>total?(value/total*100).toFixed(1)+'%':'0.0%';
export function bankTooltip(entries,account,month,label,monthLabel,monthTotal){
 const selected=entries.filter(entry=>String(entry.source.account)===String(account)&&entry.source.date?.startsWith(month));
 const verified=selected.filter(entry=>entry.decision==='Reviewed').length;
 return {title:label,rows:[['Transaction month',monthLabel],['Processed entries',selected.length],['Accountant verified',verified],['Awaiting verification',selected.length-verified],['Engine matched',selected.filter(e=>e.state==='matched').length],['Suggested',selected.filter(e=>e.state==='suggested').length],['Counterpart missing',selected.filter(e=>e.state==='missing').length],['Share of month',share(selected.length,monthTotal)]],hint:'Select to view these transactions.'};
}
export function outcomeTooltip(group,key,names,selectedTotal){
 return {title:group.label,rows:[['Matching outcome',names[key]],['Entries in this outcome',group[key]],['Total entries in category',group.total],['Share of category',share(group[key],group.total)],['Share of selected entries',share(group[key],selectedTotal)],['Engine matched',group.matched],['Suggested',group.suggested],['Counterpart missing',group.missing]],hint:'Select this segment to inspect its transactions. An engine match is not accountant verification.'};
}

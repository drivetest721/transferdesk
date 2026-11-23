export const share=(value,total)=>total?(value/total*100).toFixed(1)+'%':'0.0%';
export function bankTooltip(entries,account,month,label,monthLabel,monthTotal){
 const selected=entries.filter(entry=>String(entry.source.account)===String(account)&&entry.source.date?.startsWith(month));
 const verified=selected.filter(entry=>entry.decision==='Reviewed').length;
 return {title:label,rows:[['Transaction month',monthLabel],['Processed entries',selected.length],['Accountant verified',verified],['Awaiting verification',selected.length-verified],['Match found',selected.filter(e=>e.state==='matched').length],['Possible match',selected.filter(e=>e.state==='suggested').length],['No matching bank entry',selected.filter(e=>e.state==='missing').length],['Share of month',share(selected.length,monthTotal)]],hint:'Counts for the selected bank and month.'};
}
export function outcomeTooltip(group,key,names,selectedTotal){
 return {title:group.label,rows:[['Matching outcome',names[key]],['Entries in this outcome',group[key]],['Total entries in category',group.total],['Share of category',share(group[key],group.total)],['Share of selected entries',share(group[key],selectedTotal)],['Match found',group.matched],['Possible match',group.suggested],['No matching bank entry',group.missing]],hint:'Engine matching results for new work only. An engine match is not accountant verification.'};
}

import {bankMonthValues} from './bankChartData.js';
import {outcomeTooltip,share} from './chartTooltip.js';
import {PROCESS_SERIES,percentage} from './processingMetrics.js';
import React,{useId,useLayoutEffect,useMemo,useRef,useState} from 'react';
function useChartWidth(minimum,active=true){const ref=useRef(null),[width,setWidth]=useState(minimum);useLayoutEffect(()=>{if(!ref.current)return;const measure=()=>setWidth(Math.max(minimum,Math.round(ref.current.clientWidth)));measure();const observer=new ResizeObserver(measure);observer.observe(ref.current);return()=>observer.disconnect();},[minimum,active]);return [ref,width];}
const monthName=value=>new Date(value+'-01T12:00:00').toLocaleDateString('en-US',{month:'short',year:'numeric'});

function EmptyChart({label,height=260}){return <div className="dashboard-no-data" role="status"><b>No data for this selection</b><p>Capture bank transactions to see activity. Matching results appear after processing entries without rules.</p></div>;}


export function BankMonthChart({banks,months,bankLabel,entries=[],series=PROCESS_SERIES}){
 const [plotRef,available]=useChartWidth(620,!!banks.length&&!!months.length),prefix=useId().replace(/:/g,'');
 const values=useMemo(()=>bankMonthValues(entries,banks,months,series),[entries,banks,months,series]);
 if(!banks.length||!months.length)return <EmptyChart label="Monthly activity by bank" height={340}/>;
 const width=Math.max(available,months.length*banks.length*48+80),height=340,left=44,right=16,top=26,bottom=72,plotHeight=height-top-bottom,plotWidth=width-left-right;

 const maximum=Math.max(1,...values.flat().map(value=>value.total)),step=Math.max(1,Math.ceil(maximum/4)),ceiling=step*4,groupWidth=plotWidth/months.length,barWidth=Math.min(40,(groupWidth-24)/banks.length);
 const pattern=key=>['existing','manual'].includes(key)?`url(#${prefix}-${key})`:series.find(s=>s[0]===key)[2];
 return <><div className="owner-bank-legend processing-legend">{series.filter(([key])=>entries.some(e=>e.bucket===key)).map(([key,label,color])=><span key={key}><i style={{background:['existing','manual'].includes(key)?`repeating-linear-gradient(45deg,${color},${color} 3px,#ffffff99 3px,#ffffff99 5px)`:color}}/>{label}</span>)}</div><div className="bank-name-key">{banks.map(bank=><span key={bank.account}>{bankLabel(bank.account)}</span>)}</div>
 <div ref={plotRef} className="owner-columns-scroll"><svg className="owner-month-columns static-bank-chart" viewBox={`0 0 ${width} ${height}`} style={{minWidth:width}} role="img" aria-label="Monthly source bank entries by bank, stacked by existing mapping, approval and manual-work status. Hover or focus a bar for counts."><defs>{series.filter(([key])=>['existing','manual'].includes(key)).map(([key,,color])=><pattern key={key} id={prefix+'-'+key} width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill={color}/><line x1="0" y1="0" x2="0" y2="7" stroke="white" strokeOpacity=".55" strokeWidth="2"/></pattern>)}</defs>
 {Array.from({length:5},(_,i)=>{const y=top+plotHeight-i*step/ceiling*plotHeight;return <g key={i}><line x1={left} x2={width-right} y1={y} y2={y} stroke="#e5ecef"/><text x={left-10} y={y+4} textAnchor="end">{i*step}</text></g>;})}
 {months.map((m,index)=>{const groupLeft=left+groupWidth*index+(groupWidth-banks.length*barWidth)/2;return <g key={m.month}><text x={left+groupWidth*(index+.5)} y={height-12} textAnchor="middle">{monthName(m.month)}</text>{values[index].map(({bank,total,counts},j)=>{const x=groupLeft+j*barWidth;let previous=0;const tooltip={title:bankLabel(bank.account),rows:[['Transaction month',monthName(m.month)],['Total source bank entries',total],...series.filter(([key])=>counts[key]).map(([key,label])=>[label,`${counts[key]} (${percentage(counts[key],total)}%)`]),['Share of month',share(total,m.total)]],hint:'Static stacked bars. Counts are distinct source entries; both bank legs may be present.'};return <g key={bank.account} className="static-chart-column" tabIndex={total?0:-1} aria-label={`${bankLabel(bank.account)}, ${monthName(m.month)}: ${total} transactions`} data-chart-tooltip={JSON.stringify(tooltip)}>{series.map(([key])=>{const value=counts[key],h=value/ceiling*plotHeight,y=top+plotHeight-(previous+value)/ceiling*plotHeight;previous+=value;return value>0?<rect key={key} x={x+3} y={y} width={Math.max(4,barWidth-6)} height={h} fill={pattern(key)}/>:null;})}{total>0&&<text x={x+barWidth/2} y={top+plotHeight-total/ceiling*plotHeight-7} textAnchor="middle" className="owner-bar-value">{total}</text>}<text x={x+barWidth/2} y={top+plotHeight+20} textAnchor="middle" className="bank-account-axis">{bank.account}</text></g>;})}</g>;})}
 </svg></div></>;
 /* Drill-down is intentionally disabled for now:
    onClick={() => onSelect({account:bank.account,month:m.month})}
    onKeyDown={e => { if (e.key==='Enter') onSelect({account:bank.account,month:m.month}); }}
 */
}

export function MatchingOutcomeChart({groups,label}){
 const [plotRef,available]=useChartWidth(470,groups.some(group=>group.total>0));
 const keys=['matched','suggested','missing'],names={matched:'Match found',suggested:'Possible match',missing:'No matching bank entry'},palette={matched:'#368d54',suggested:'#d6a53c',missing:'#ca7770'};
 if(!groups.some(group=>group.total>0))return <EmptyChart label={label}/>;
 const width=available,height=260,left=40,top=30,bottom=58,plotHeight=height-top-bottom,step=Math.max(1,Math.ceil(Math.max(1,...groups.map(g=>g.total))/4)),maximum=step*4,spacing=(width-left-20)/groups.length;
 return <><div className="owner-bank-legend">{keys.map(key=><span key={key}><i style={{background:palette[key]}}/>{names[key]}</span>)}</div><div ref={plotRef} className="owner-insight-chart-scroll"><svg className="owner-insight-columns" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>{Array.from({length:5},(_,i)=>{const y=top+plotHeight-i*step/maximum*plotHeight;return <g key={i}><line x1={left} x2={width-20} y1={y} y2={y} stroke="#e4ebee"/><text x={left-9} y={y+4} textAnchor="end">{i*step}</text></g>;})}{groups.map((group,i)=>{const x=left+spacing*(i+.5);let previous=0;return <g key={group.key}><text x={x} y={top+plotHeight-group.total/maximum*plotHeight-9} textAnchor="middle" className="owner-insight-value">{group.total}</text>{keys.map(key=>{const h=group[key]/maximum*plotHeight,y=top+plotHeight-(previous+group[key])/maximum*plotHeight;previous+=group[key];return <g key={key} className="static-chart-column" data-chart-tooltip={JSON.stringify(outcomeTooltip(group,key,names,groups.reduce((total,g)=>total+g.total,0)))} tabIndex={group[key]?0:-1} aria-label={`${group.label}: ${group[key]} ${names[key]}`}><rect x={x-34} y={y} width="68" height={h} fill={palette[key]}/>{h>25&&<text x={x} y={y+h/2+5} textAnchor="middle" style={{fill:'#fff',fontWeight:600}}>{group[key]}</text>}</g>;})}<text x={x} y={height-22} textAnchor="middle">{group.label}</text></g>;})}</svg></div></>;
 /* Drill-down is intentionally disabled for now:
    onClick={() => onSelect(group.key,key)}
    onKeyDown={e => { if(e.key==='Enter') onSelect(group.key,key); }}
 */
}

/* Accountant verification chart removed from the dashboard. Retained for a future layout:
export function ReviewWorkChart({ready,investigate,onSelect}){
 const total=ready+investigate,parts=[{key:'ready',name:'Ready to check',value:ready,color:'#3a9291'},{key:'investigate',name:'Manual matching checks',value:investigate,color:'#d6a33b'}];
 const tooltip=part=>JSON.stringify({title:part.name,rows:[['Entries',part.value],['Share of unverified entries',share(part.value,total)],['Total unverified entries',total],['Verification status','Not yet verified'],['Matching check',part.key==='ready'?'Engine matched; no unresolved review flag':'Candidate comparison, missing counterpart or coding/review conflict']],hint:'Select to inspect these entries. No QBO posting is performed.'});
 return <div className="owner-donut-layout"><div className="owner-work-donut"><svg viewBox="0 0 200 200" role="group" aria-label={`${ready} ready to check; ${investigate} need investigation`}><circle cx="100" cy="100" r="75" stroke="#edf1f3" strokeWidth="25" fill="none"/>{parts.map((part,i)=><circle key={part.key} className="owner-donut-segment" role="button" tabIndex={part.value?0:-1} aria-label={part.name+': '+part.value+' entries'} data-chart-tooltip={tooltip(part)} onClick={()=>part.value&&onSelect({work:part.key})} onKeyDown={e=>{if(part.value&&['Enter',' '].includes(e.key)){e.preventDefault();onSelect({work:part.key});}}} cx="100" cy="100" r="75" fill="none" stroke={part.color} strokeWidth="25" pathLength="100" strokeDasharray={`${total?part.value/total*100:0} ${total?100-part.value/total*100:100}`} strokeDashoffset={i&&total?-ready/total*100:0} transform="rotate(-90 100 100)"/>)}</svg><div><strong>{total?Math.round(ready/total*100)+'%':'—'}</strong><span>ready to check</span></div></div><div className="owner-donut-key">{parts.map(part=><button key={part.key} type="button" data-chart-tooltip={tooltip(part)} onClick={()=>onSelect({work:part.key})} data-tooltip={`${part.value} entries ${part.name.toLowerCase()}. Open their details.`}><span><i style={{background:part.color}}/>{part.name}</span><strong>{part.value.toLocaleString()}</strong><small>{total?Math.round(part.value/total*100):0}% of unverified entries</small></button>)}</div></div>;
}


*/

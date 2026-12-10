import {InfoButton} from './Tooltips.jsx';
import {columnHelp} from './help.js';
import CustomSelect from './CustomSelect.jsx';
import React,{Children,isValidElement,useMemo,useState,useRef,useLayoutEffect,useEffect} from 'react';

export function cellText(node){
 if(node==null||typeof node==='boolean')return '';
 if(Array.isArray(node))return node.map(cellText).join(' ');
 if(!isValidElement(node))return String(node);
 const p=node.props;
 if(p['data-sort-value']!=null)return String(p['data-sort-value']);
 if(p.value!=null)return String(p.value);
 if(p.row)return String(p.row.score??'');
 return cellText(p.children);
}
function cells(row){if(row?.type===React.Fragment)return cells(Children.toArray(row.props.children)[0]);return Children.toArray(row?.props?.children);}
function serialRow(row,number,detail=false){
 if(!isValidElement(row))return row;
 if(row.type===React.Fragment)return React.cloneElement(row,{},Children.toArray(row.props.children).map((child,index)=>serialRow(child,number,index>0)));
 const content=Children.toArray(row.props.children);
 if(detail&&content.length===1&&content[0]?.props?.colSpan)return React.cloneElement(row,{},React.cloneElement(content[0],{colSpan:Number(content[0].props.colSpan)+1}));
 return React.cloneElement(row,{},<td className="serial-number" key="serial-number">{detail?'':number}</td>,...content);
}
export default function SmartTable({children,label='Table',pageSize=25,paginationPosition='bottom',limitScroll=true,resetPageKey,toolbar,tableSummary,showRecordCount=true,showColumnFilters=true,searchable=true,collapsibleFilters=false,emptyMessage='No rows match these filters.',remote,...props}){
 const [query,setQuery]=useState(''),[column,setColumn]=useState(''),[term,setTerm]=useState(''),[sort,setSort]=useState({index:-1,direction:1}),[page,setPage]=useState(0);
 useEffect(()=>{setPage(0);},[resetPageKey]);
 const parts=Children.toArray(children),head=parts.find(p=>p.type==='thead'),body=parts.find(p=>p.type==='tbody');
 const headers=Children.toArray(Children.toArray(head?.props.children)[0]?.props.children),rows=Children.toArray(body?.props.children);
 const choices=column===''?[]:[...new Set(rows.map(r=>cellText(cells(r)[Number(column)])))].filter(Boolean).sort((a,b)=>a.localeCompare(b,undefined,{numeric:true}));
 const categorical=!remote&&choices.length>0&&choices.length<=30&&choices.every(v=>v.length<=80)&&!['Details','Actions'].includes(cellText(headers[Number(column)]));
 const processed=useMemo(()=>{
  if(remote)return rows.map((row,index)=>({row,index}));
  const result=rows.map((row,index)=>({row,index,values:cells(row).map(cellText)})).filter(r=>(!query||r.values.join(' ').toLowerCase().includes(query.toLowerCase()))&&(!term||column===''||(categorical?String(r.values[Number(column)]||'').toLowerCase()===term.toLowerCase():String(r.values[Number(column)]||'').toLowerCase().includes(term.toLowerCase()))));
  if(sort.index>=0)result.sort((a,b)=>{const x=a.values[sort.index]||'',y=b.values[sort.index]||'';const numeric=v=>v.trim()!==''&&Number.isFinite(Number(v));return (numeric(x)&&numeric(y)?Number(x)-Number(y):x.localeCompare(y,undefined,{numeric:true,sensitivity:'base'}))*sort.direction||a.index-b.index;});
  return result;
 },[rows,query,column,term,sort,!!remote]);
 useEffect(()=>{if(!remote)return;const timer=setTimeout(()=>remote.onChange({page:page+1,query,column,term,sort}),200);return()=>clearTimeout(timer);},[page,query,column,term,sort,remote?.onChange]);
 const scrollRef=useRef(null),[scrollHeight,setScrollHeight]=useState(null);
 const total=remote?remote.total:processed.length,current=remote?page:Math.min(page,Math.max(0,Math.ceil(total/pageSize)-1));
 useLayoutEffect(()=>{if(scrollRef.current)scrollRef.current.scrollTop=0;},[current]);
 useLayoutEffect(()=>{
  const container=scrollRef.current;if(!container)return;
  function measure(){const visible=[...container.querySelectorAll('tbody>tr')];if(!limitScroll||processed.length<=10||visible.length<=10){setScrollHeight(null);return;}const header=container.querySelector('thead').getBoundingClientRect().height;setScrollHeight(Math.min(header+visible.slice(0,10).reduce((height,row)=>height+row.getBoundingClientRect().height,0)+2,window.innerHeight*.7));}
  measure();const observer=new ResizeObserver(measure);observer.observe(container.querySelector('table'));window.addEventListener('resize',measure);return()=>{observer.disconnect();window.removeEventListener('resize',measure);};
 },[current,processed.length,rows,limitScroll]);
 function reset(fn){fn();setPage(0);}
 const controls=(<div className="table-controls" role="search" aria-label={label+' controls'}>{searchable&&<input type="search" aria-label={'Search '+label} placeholder="Search this table" value={query} onChange={e=>reset(()=>setQuery(e.target.value))}/>}<CustomSelect disabled={!headers.some(header=>cellText(header))} aria-label={'Filter column for '+label} value={column} onChange={e=>reset(()=>{setColumn(e.target.value);setTerm('');})}><option value="">Filter by column</option>{headers.map((h,i)=>cellText(h)&&<option key={i} value={i}>{cellText(h)}</option>)}</CustomSelect>{categorical?<CustomSelect aria-label={'Filter value for '+label} value={term} onChange={e=>reset(()=>setTerm(e.target.value))}><option value="">All values</option>{choices.map(v=><option key={v} value={v}>{v}</option>)}</CustomSelect>:<input aria-label={'Filter value for '+label} placeholder={column===''?'Choose a column first':'Filter value'} disabled={column===''} value={term} onChange={e=>reset(()=>setTerm(e.target.value))}/>}<button type="button" className="button table-reset" onClick={()=>{setQuery('');setTerm('');setColumn('');setSort({index:-1,direction:1});setPage(0);}}>Reset table</button></div>);
 const pageCount=Math.max(1,Math.ceil(total/pageSize));
 const pagination=<div className="pagination qbo-pagination">{showRecordCount&&<span>{total?current*pageSize+1:0}-{Math.min((current+1)*pageSize,total)} of {total}</span>}<div><button type="button" aria-label="Previous page" disabled={current===0||remote?.loading} onClick={()=>setPage(current-1)}>Previous</button><label>Page <input type="number" aria-label={label+' page number'} min={1} max={pageCount} value={current+1} onChange={e=>{const next=Number(e.target.value);if(Number.isInteger(next)&&next>=1&&next<=pageCount)setPage(next-1);}}/> of {pageCount}</label><button type="button" aria-label="Next page" disabled={(current+1)*pageSize>=total||remote?.loading} onClick={()=>setPage(current+1)}>Next</button></div></div>;
 return <div className="smart-table">{toolbar&&<div className="unified-table-toolbar">{toolbar}</div>}{paginationPosition==='top'&&<div className="table-summary-toolbar">{tableSummary}{pagination}</div>}{showColumnFilters&&(collapsibleFilters?<details className="table-filter-details"><summary>Column filters{(column!==''||query)&&<span className="table-filter-count">{Number(column!=='')+Number(!!query)}</span>}</summary>{controls}</details>:controls)}<div ref={scrollRef} className={'table-scroll'+(scrollHeight?' table-scroll-limited':'')} style={scrollHeight?{maxHeight:scrollHeight}:undefined} tabIndex={scrollHeight?0:undefined} role={scrollHeight?'region':undefined} aria-label={scrollHeight?label+' scrollable rows':undefined}><table {...props}><thead><tr><th className="serial-number" scope="col"><div className="table-heading"><span>Sr no</span><InfoButton label="Sr no" text="Sequential row number in the current filtered and sorted view. Numbering continues across pages; this is not a transaction identifier."/></div></th>{headers.map((h,i)=>React.cloneElement(h,{key:h.key||i,'aria-sort':sort.index===i?(sort.direction===1?'ascending':'descending'):'none'},cellText(h)?<div className="table-heading"><button type="button" className="table-sort" onClick={()=>reset(()=>setSort({index:i,direction:sort.index===i?-sort.direction:1}))}>{h.props.children}<span aria-hidden="true"> {sort.index===i?(sort.direction===1?'↑':'↓'):'↕'}</span></button><InfoButton label={cellText(h)} text={h.props['data-help']||columnHelp(label,cellText(h))}/></div>:<InfoButton label="Actions" text={columnHelp(label,'Actions')}/>))}</tr></thead><tbody>{processed.length?(remote?processed:processed.slice(current*pageSize,(current+1)*pageSize)).map((r,index)=>serialRow(r.row,current*pageSize+index+1)):<tr className="table-empty-row"><td colSpan={Math.max(1,headers.length)+1}><p role="status">{emptyMessage}</p></td></tr>}</tbody></table></div>{paginationPosition==='bottom'&&processed.length>0&&pagination}</div>;
}

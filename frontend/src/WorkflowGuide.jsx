import React,{useMemo,useRef,useState} from 'react';
import {workflowGuide} from './workflowGuide.js';
import './workflowGuide.css';

export default function WorkflowGuide(){
 const [query,setQuery]=useState('');const root=useRef(null);
 const sections=useMemo(()=>workflowGuide.filter(s=>JSON.stringify(s).toLowerCase().includes(query.trim().toLowerCase())),[query]);
 function showAll(open){root.current?.querySelectorAll('details').forEach(d=>{d.open=open;});}
 function jump(id){const section=document.getElementById('workflow-'+id);if(section){section.open=true;section.scrollIntoView({behavior:'smooth',block:'start'});section.querySelector('summary')?.focus({preventScroll:true});}}
 return <div className="workflow-guide" ref={root}>
  <div className="page-note"><b>How the current application works</b><p>Read from Dashboard through file selection, saved comparison sources, matching, review and onboarding. All amounts and counts in examples are illustrative; they are not your actual results. This page is read-only.</p></div>
  <div className="workflow-guide-tools"><label>Find a topic<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Example: one file, approved, new company, time saved"/></label><div className="admin-actions"><button className="button" onClick={()=>showAll(true)}>Expand all</button><button className="button" onClick={()=>showAll(false)}>Collapse all</button><button className="button" onClick={()=>{showAll(true);window.print();}}>Print guide</button></div></div>
  <nav className="workflow-guide-index" aria-label="Workflow guide topics">{sections.map(s=><button key={s.id} className="link" onClick={()=>jump(s.id)}>{s.title}</button>)}</nav>
  {!sections.length&&<p role="status">No guide topics match. Try “bank”, “total” or “pending”.</p>}
  <div className="workflow-guide-flow" aria-label="File workflow"><span>Choose company &amp; bank</span><span aria-hidden="true">→</span><span>Upload &amp; validate</span><span aria-hidden="true">→</span><span>Add saved bank sources</span><span aria-hidden="true">→</span><span>Match &amp; review</span><span aria-hidden="true">→</span><span>Dashboard &amp; Excel</span></div>
  {sections.map(section=><details className="panel workflow-guide-section" id={'workflow-'+section.id} key={section.id} open={['dashboard','tiles','one-file'].includes(section.id)}>
   <summary>{section.title}</summary><div className="workflow-guide-body">
    {section.paragraphs?.map((p,i)=><p key={i}>{p}</p>)}
    {section.steps&&<ol>{section.steps.map((step,i)=><li key={i}>{step}</li>)}</ol>}
    {section.table&&<div className="workflow-guide-table" tabIndex={0} role="region" aria-label={section.title+' explanation table'}><table><thead><tr>{section.table.headers.map(h=><th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>{section.table.rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>)}</tbody></table></div>}
    {section.example&&<p className="workflow-guide-example"><strong>{section.example}</strong></p>}
   </div>
  </details>)}
 </div>;
}

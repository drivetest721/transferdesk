import React,{useState} from 'react';
import {setupSections} from './setupGuide.js';
import './setupGuide.css';

export default function SetupGuide(){
 const [query,setQuery]=useState(''),[expanded,setExpanded]=useState({});
 const searching=Boolean(query.trim());
 const sections=setupSections.filter(s=>[s.title,s.location,...s.steps,s.check].join(' ').toLowerCase().includes(query.toLowerCase()));
 function openStep(id){setQuery('');setExpanded(previous=>({...previous,[id]:true}));requestAnimationFrame(()=>document.getElementById('setup-'+id)?.scrollIntoView({behavior:'smooth',block:'start'}));}
 return <div className="setup-guide">
  <section className="panel setup-introduction"><div><h2>Set up your workspace</h2><p>Follow these portal steps for your first customer, company and bank. Managers handle company connections; reviewers capture and review assigned transactions.</p><p className="setup-sequence">Sign in / Customer / Company / Bank / Access / Extension / Capture / Process / Review / QBO connection</p></div><label>Find a setup step<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search customer, bank, pairing or QuickBooks"/></label></section>
  <div className="setup-guide-layout">
   <section className="panel setup-navigation"><div className="setup-navigation-heading"><h2>Setup steps</h2><div className="admin-actions"><button type="button" className="button" onClick={()=>{setQuery('');setExpanded(Object.fromEntries(setupSections.map(s=>[s.id,true])));}}>Expand all</button><button type="button" className="button" onClick={()=>{setQuery('');setExpanded({});}}>Collapse all</button></div></div><nav className="setup-index" aria-label="Setup steps">{setupSections.map((s,index)=><button type="button" key={s.id} aria-controls={'setup-'+s.id} aria-expanded={Boolean(expanded[s.id])||searching&&sections.includes(s)} onClick={()=>openStep(s.id)}><span>{String(index+1).padStart(2,'0')}</span>{s.title}</button>)}</nav></section>
   <div className="setup-guide-sections">{sections.map(s=><details key={s.id} id={'setup-'+s.id} className="panel setup-step" open={searching||Boolean(expanded[s.id])} onToggle={e=>{if(searching)return;const open=e.currentTarget.open;setExpanded(previous=>Boolean(previous[s.id])===open?previous:{...previous,[s.id]:open});}}><summary className="setup-step-heading"><span className="setup-step-number">{String(setupSections.indexOf(s)+1).padStart(2,'0')}</span><div><h2>{s.title}</h2><p>{s.location}</p></div>{s.href&&<a className="button setup-step-action" href={s.href} onClick={e=>e.stopPropagation()}>Open {s.href==='#qbo'?'Fetch from QBO':s.href==='#transfers'?'Transfers':'Settings'}</a>}<span className="setup-step-chevron" aria-hidden="true">&#8250;</span></summary><div className="setup-step-body"><ol>{s.steps.map((text,index)=><li key={index}>{text}</li>)}</ol><div className="setup-step-check"><b>Before continuing</b><p>{s.check}</p></div></div></details>)}{!sections.length&&<p className="panel">No setup steps match your search.</p>}</div>
  </div>
 </div>;
}

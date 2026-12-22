import React,{useEffect,useRef,useState} from 'react';
import {setupSections} from './setupGuide.js';
import {request,API_BASE} from './api.js';
import './setupGuide.css';

// Videos in setup-step order: a video first used by an earlier step is listed first.
function orderedVideos(items){
 const rank=id=>{const index=setupSections.findIndex(s=>s.video===id);return index<0?setupSections.length:index;};
 return [...items].sort((a,b)=>rank(a.id)-rank(b.id)||a.title.localeCompare(b.title));
}

function VideoWalkthroughs({videos,selected,onSelect,playerRef}){
 const current=videos.find(v=>v.id===selected)||videos[0];
 // Same-origin in development (Vite proxy) and production; a separate API origin needs credentialed CORS.
 const crossOrigin=API_BASE!==window.location.origin?'use-credentials':undefined;
 const steps=id=>setupSections.filter(s=>s.video===id).map(s=>String(setupSections.indexOf(s)+1).padStart(2,'0'));
 return <section className="panel setup-videos" id="setup-videos" aria-labelledby="setup-videos-title">
  <div className="setup-videos-heading"><h2 id="setup-videos-title">Video walkthroughs</h2><p>Watch a step being completed in the portal, then follow the written steps below.</p></div>
  <div className="setup-videos-layout">
   <div className="setup-video-player">
    <video ref={playerRef} key={current.id} controls preload="metadata" playsInline crossOrigin={crossOrigin} aria-label={current.title+' walkthrough video'}>
     <source src={`${API_BASE}/api/help/videos/${encodeURIComponent(current.id)}`} type={current.type}/>
     Your browser cannot play this video.
    </video>
    <p className="setup-video-caption"><b>{current.title}</b>{steps(current.id).length>0&&<> · Setup steps {steps(current.id).join(', ')}</>}</p>
   </div>
   {videos.length>1&&<ul className="setup-video-list" aria-label="Choose a video">{videos.map(v=><li key={v.id}><button type="button" className="button" aria-pressed={v.id===current.id} onClick={()=>onSelect(v.id,false)}><span className="setup-video-icon" aria-hidden="true">&#9654;</span><span>{v.title}{steps(v.id).length>0&&<small>Steps {steps(v.id).join(', ')}</small>}</span></button></li>)}</ul>}
  </div>
 </section>;
}

export default function SetupGuide(){
 const [query,setQuery]=useState(''),[expanded,setExpanded]=useState({});
 const [videos,setVideos]=useState([]),[selectedVideo,setSelectedVideo]=useState('');
 const player=useRef(null);
 useEffect(()=>{let live=true;request('/api/help/videos').then(data=>{if(live)setVideos(orderedVideos(data.items||[]));}).catch(()=>{});return()=>{live=false;};},[]);
 const available=new Set(videos.map(v=>v.id));
 const searching=Boolean(query.trim());
 const sections=setupSections.filter(s=>[s.title,s.location,...s.steps,s.check].join(' ').toLowerCase().includes(query.toLowerCase()));
 function openStep(id){setQuery('');setExpanded(previous=>({...previous,[id]:true}));requestAnimationFrame(()=>document.getElementById('setup-'+id)?.scrollIntoView({behavior:'smooth',block:'start'}));}
 function watch(id,scroll=true){
  setSelectedVideo(id);
  if(scroll)requestAnimationFrame(()=>document.getElementById('setup-videos')?.scrollIntoView({behavior:'smooth',block:'start'}));
  requestAnimationFrame(()=>player.current?.focus());
 }
 const videoTitle=id=>videos.find(v=>v.id===id)?.title;
 return <div className="setup-guide">
  <section className="panel setup-introduction"><div><h2>Set up your workspace</h2><p>Follow these portal steps for your first customer, company and bank. Managers handle company connections; reviewers capture and review assigned transactions.</p><p className="setup-sequence">Sign in / Customer / Company / Bank / Access / Extension / Capture / Process / Review / QBO connection</p></div><label>Find a setup step<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search customer, bank, pairing or QuickBooks"/></label></section>
  {videos.length>0&&<VideoWalkthroughs videos={videos} selected={selectedVideo} onSelect={watch} playerRef={player}/>}
  <div className="setup-guide-layout">
   <section className="panel setup-navigation"><div className="setup-navigation-heading"><h2>Setup steps</h2><div className="admin-actions"><button type="button" className="button" onClick={()=>{setQuery('');setExpanded(Object.fromEntries(setupSections.map(s=>[s.id,true])));}}>Expand all</button><button type="button" className="button" onClick={()=>{setQuery('');setExpanded({});}}>Collapse all</button></div></div><nav className="setup-index" aria-label="Setup steps">{setupSections.map((s,index)=><button type="button" key={s.id} aria-controls={'setup-'+s.id} aria-expanded={Boolean(expanded[s.id])||searching&&sections.includes(s)} onClick={()=>openStep(s.id)}><span>{String(index+1).padStart(2,'0')}</span>{s.title}</button>)}</nav></section>
   <div className="setup-guide-sections">{sections.map(s=><details key={s.id} id={'setup-'+s.id} className="panel setup-step" open={searching||Boolean(expanded[s.id])} onToggle={e=>{if(searching)return;const open=e.currentTarget.open;setExpanded(previous=>Boolean(previous[s.id])===open?previous:{...previous,[s.id]:open});}}><summary className="setup-step-heading"><span className="setup-step-number">{String(setupSections.indexOf(s)+1).padStart(2,'0')}</span><div><h2>{s.title}</h2><p>{s.location}</p></div>{s.href&&<a className="button setup-step-action" href={s.href} onClick={e=>e.stopPropagation()}>Open {s.href==='#qbo'?'Fetch from QBO':s.href==='#transfers'?'Transfers':'Settings'}</a>}<span className="setup-step-chevron" aria-hidden="true">&#8250;</span></summary><div className="setup-step-body">{available.has(s.video)&&<button type="button" className="button setup-step-video" onClick={()=>watch(s.video)}><span aria-hidden="true">&#9654;</span> Watch video: {videoTitle(s.video)}</button>}<ol>{s.steps.map((text,index)=><li key={index}>{text}</li>)}</ol><div className="setup-step-check"><b>Before continuing</b><p>{s.check}</p></div></div></details>)}{!sections.length&&<p className="panel">No setup steps match your search.</p>}</div>
  </div>
 </div>;
}

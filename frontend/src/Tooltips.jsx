import ExampleText from './ExampleText.jsx';
import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {controlHelp} from './help.js';

export function InfoButton({text,label}){
 return <button type="button" className="info-button" aria-label={'About '+label} data-tooltip={text} onClick={e=>{e.preventDefault();e.stopPropagation();window.dispatchEvent(new CustomEvent('transferdesk-tooltip',{detail:e.currentTarget}));}}><svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="3" r=".8" fill="currentColor"/><path d="M6 5v4" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"/></svg></button>;
}

export default function Tooltips(){
 const [active,setActive]=useState(null),[position,setPosition]=useState(null);
 const popup=useRef(null),pinned=useRef(null),timer=useRef(null),current=useRef(null);
 function close(){clearTimeout(timer.current);pinned.current=null;setActive(null);}
 useEffect(()=>{
  function show(target){if(target.matches('input,textarea')){close();return;}let chart=null;try{chart=JSON.parse(target.getAttribute('data-chart-tooltip')||'null');}catch{}const text=controlHelp(target);if(chart||text)setActive({target,text,chart});}
  function enter(e){const target=e.target.closest?.('button,input:not([type=hidden]),textarea,[data-tooltip],[data-chart-tooltip]');if(!target||pinned.current||target===current.current?.target)return;clearTimeout(timer.current);timer.current=setTimeout(()=>show(target),350);}
  function leave(e){if(popup.current?.contains(e.target)&&!popup.current?.contains(e.relatedTarget)&&!current.current?.target.contains(e.relatedTarget)){if(!pinned.current)close();return;}const target=e.target.closest?.('button,input,textarea,[data-tooltip],[data-chart-tooltip]');if(!target||target.contains(e.relatedTarget)||popup.current?.contains(e.relatedTarget)||pinned.current)return;clearTimeout(timer.current);setActive(null);}
  function focus(e){const target=e.target.closest?.('button,input:not([type=hidden]),textarea,[data-tooltip],[data-chart-tooltip]');if(target){clearTimeout(timer.current);show(target);}}
  function blur(e){if(!popup.current?.contains(e.relatedTarget))close();}
  function clickInfo(e){clearTimeout(timer.current);const target=e.detail;if(pinned.current===target){close();return;}pinned.current=target;show(target);}
  function outside(e){if(pinned.current&&!pinned.current.contains(e.target)&&!popup.current?.contains(e.target))close();}
  function escape(e){if(e.key==='Escape'&&current.current){const info=current.current.target.classList.contains('info-button');close();if(info){e.preventDefault();e.stopPropagation();}}}
  document.addEventListener('pointerover',enter);document.addEventListener('pointerout',leave);document.addEventListener('focusin',focus);document.addEventListener('focusout',blur);document.addEventListener('pointerdown',outside);document.addEventListener('keydown',escape,true);
  window.addEventListener('transferdesk-tooltip',clickInfo);window.addEventListener('resize',close);window.addEventListener('scroll',close,true);document.addEventListener('close',close,true);
  return()=>{clearTimeout(timer.current);document.removeEventListener('pointerover',enter);document.removeEventListener('pointerout',leave);document.removeEventListener('focusin',focus);document.removeEventListener('focusout',blur);document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape,true);window.removeEventListener('transferdesk-tooltip',clickInfo);window.removeEventListener('resize',close);window.removeEventListener('scroll',close,true);document.removeEventListener('close',close,true);};
 },[]);
 useLayoutEffect(()=>{
  current.current=active;setPosition(null);
  if(!active)return;
  const target=active.target,previous=target.getAttribute('aria-describedby');
  target.setAttribute('aria-describedby',[previous,'app-help-tooltip'].filter(Boolean).join(' '));
  const anchor=target.classList.contains('info-button')?target.closest('.field-label')||target:target;
  const rect=anchor.getBoundingClientRect(),width=Math.min(320,window.innerWidth-24),height=(popup.current?.scrollHeight||98)+2;
  const left=Math.max(12,Math.min(rect.left,window.innerWidth-width-12));
  const above=rect.top-20,below=window.innerHeight-rect.bottom-20;
  const preferBelow=!!target.closest('.context-header');
  const useBelow=preferBelow?(below>=height||below>above):(above<height&&below>above);
  const maxHeight=Math.max(36,Math.min(height,useBelow?below:above));
  const top=Math.max(12,Math.min(useBelow?rect.bottom+8:rect.top-maxHeight-8,window.innerHeight-maxHeight-12));
  setPosition({left,top,width,maxHeight});
  return()=>{if(previous)target.setAttribute('aria-describedby',previous);else target.removeAttribute('aria-describedby');};
 },[active]);
 if(!active||!active.target.isConnected)return null;
 return createPortal(<div id="app-help-tooltip" role="tooltip" ref={popup} className="app-help-tooltip" style={{...position,visibility:position?'visible':'hidden'}}>{active.chart?<><strong className="chart-tooltip-title">{active.chart.title}</strong><dl className="chart-tooltip-values">{active.chart.rows.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{typeof value==='number'?value.toLocaleString('en-US'):value}</dd></div>)}</dl><p className="chart-tooltip-hint">{active.chart.hint}</p></>:<ExampleText>{active.text}</ExampleText>}</div>,active.target.closest('dialog[open]')||document.body);
}

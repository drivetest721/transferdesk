import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import CustomSelect from './CustomSelect.jsx';
import DateInput from './DateInput.jsx';
import useAnchoredPopover from './useAnchoredPopover.js';
import {date} from './review.js';
import {focusWithoutScroll} from './popover.js';

const iso=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const monthName=d=>d.toLocaleDateString('en-US',{month:'long',year:'numeric'});
export default function TransferDateRange({from,to,onChange}){
 const anchor=useRef(null),popup=useRef(null),[open,setOpen]=useState(false),[start,setStart]=useState(''),[end,setEnd]=useState(''),[cursor,setCursor]=useState(new Date()),[view,setView]=useState('days');
 const position=useAnchoredPopover(open,anchor,popup,{width:740,height:570});
 function close(){setOpen(false);focusWithoutScroll(anchor.current);}
 function show(){setStart(from);setEnd(to);setCursor(from?new Date(from+'T12:00:00'):new Date());setOpen(true);}
 useEffect(()=>{if(!open)return;function outside(e){if(popup.current?.contains(e.target)||anchor.current?.contains(e.target)||e.target.closest?.('.custom-select-popup,.custom-date-popup'))return;close();}document.addEventListener('pointerdown',outside);return()=>document.removeEventListener('pointerdown',outside);},[open]);
 useEffect(()=>{if(open&&position)popup.current?.focus({preventScroll:true});},[open,!!position]);
 function pick(value,month=false){
  if(!start||end){setStart(value);setEnd('');}
  else {let a=start,b=value;if(b<a)[a,b]=[b,a];if(month){const d=new Date(b+'T12:00:00');b=iso(new Date(d.getFullYear(),d.getMonth()+1,0));}setStart(a);setEnd(b);}
 }
 function preset(name){const now=new Date(),y=now.getFullYear(),m=now.getMonth(),quarter=Math.floor(m/3)*3;let a,b;
  if(name==='Today')a=b=iso(now);
  if(name==='This month'){a=iso(new Date(y,m,1));b=iso(new Date(y,m+1,0));}
  if(name==='Last month'){a=iso(new Date(y,m-1,1));b=iso(new Date(y,m,0));}
  if(name==='This quarter'){a=iso(new Date(y,quarter,1));b=iso(new Date(y,quarter+3,0));}
  if(name==='Last quarter'){a=iso(new Date(y,quarter-3,1));b=iso(new Date(y,quarter,0));}
  if(name==='Year to date'){a=iso(new Date(y,0,1));b=iso(now);}
  if(name==='Last year'){a=iso(new Date(y-1,0,1));b=iso(new Date(y-1,11,31));}
  if(name==='All dates')a=b='';
  setStart(a);setEnd(b);if(a)setCursor(new Date(a+'T12:00:00'));
 }
 function calendar(offset){const first=new Date(cursor.getFullYear(),cursor.getMonth()+offset,1),y=first.getFullYear(),m=first.getMonth(),days=new Date(y,m+1,0).getDate();return <section className="transfer-range-calendar" key={offset}><h3>{monthName(first)}</h3><div className="transfer-range-days">{['Su','Mo','Tu','We','Th','Fr','Sa'].map(day=><span key={day}>{day}</span>)}{Array.from({length:first.getDay()},(_,i)=><span key={'blank'+i}/>)}{Array.from({length:days},(_,i)=>{const value=iso(new Date(y,m,i+1));return <button type="button" key={value} className={(value===start||value===end?'edge ':'')+(start&&end&&value>start&&value<end?'in-range':'')} aria-label={date(value)} aria-pressed={value===start||value===end} onClick={()=>pick(value)} onKeyDown={e=>{const move={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7}[e.key];if(move){e.preventDefault();const target=new Date(y,m,i+1+move);if(target.getMonth()!==m)setCursor(new Date(target.getFullYear(),target.getMonth(),1));requestAnimationFrame(()=>popup.current?.querySelector(`[aria-label="${date(iso(target))}"]`)?.focus({preventScroll:true}));}}}>{i+1}</button>;})}</div></section>;}
 return <><button ref={anchor} type="button" className="button" aria-haspopup="dialog" aria-expanded={open} onClick={()=>open?close():show()}>{from||to?`${from?date(from):'Any start'} to ${to?date(to):'Any end'}`:'All dates'} <span aria-hidden="true">▾</span></button>{open&&createPortal(<div ref={popup} tabIndex={-1} role="dialog" aria-label="Choose transfer dates" className="transfer-range-popup" style={position||{visibility:'hidden'}} onKeyDown={e=>{if(e.key==='Escape'&&!e.defaultPrevented){e.preventDefault();e.stopPropagation();close();}}}><aside>{['Today','This month','Last month','This quarter','Last quarter','Year to date','Last year','All dates'].map(name=><button type="button" key={name} onClick={()=>preset(name)}>{name}</button>)}</aside><div className="transfer-range-main"><div className="transfer-range-navigation"><button className="button" aria-label="Previous calendar period" onClick={()=>setCursor(new Date(cursor.getFullYear()-(view==='months'?1:0),cursor.getMonth()-(view==='days'?1:0),1))}>‹</button><CustomSelect aria-label="Range month" value={cursor.getMonth()} onChange={e=>setCursor(new Date(cursor.getFullYear(),Number(e.target.value),1))}>{Array.from({length:12},(_,i)=><option key={i} value={i}>{new Date(2026,i,1).toLocaleDateString('en-US',{month:'short'})}</option>)}</CustomSelect><CustomSelect aria-label="Range year" value={cursor.getFullYear()} onChange={e=>setCursor(new Date(Number(e.target.value),cursor.getMonth(),1))}>{Array.from({length:151},(_,i)=>new Date().getFullYear()-100+i).map(y=><option key={y} value={y}>{y}</option>)}</CustomSelect><button className="button" aria-label="Next calendar period" onClick={()=>setCursor(new Date(cursor.getFullYear()+(view==='months'?1:0),cursor.getMonth()+(view==='days'?1:0),1))}>›</button></div><div className="transfer-range-view"><button className={'button '+(view==='days'?'primary':'')} onClick={()=>setView('days')}>Days</button><button className={'button '+(view==='months'?'primary':'')} onClick={()=>setView('months')}>Months</button></div>{view==='days'?<div className="transfer-range-calendars">{calendar(0)}{calendar(1)}</div>:<div className="transfer-range-months">{Array.from({length:12},(_,i)=>{const value=iso(new Date(cursor.getFullYear(),i,1));return <button type="button" key={i} className="button" onClick={()=>pick(value,true)}>{new Date(cursor.getFullYear(),i,1).toLocaleDateString('en-US',{month:'short'})}</button>;})}</div>}<p className="transfer-range-hint">Choose a start {view==='months'?'month':'date'}, then an end {view==='months'?'month':'date'}.</p><div className="transfer-range-inputs"><label>From<DateInput aria-label="Range start date" value={start} onChange={e=>setStart(e.target.value)}/></label><label>To<DateInput aria-label="Range end date" value={end} onChange={e=>setEnd(e.target.value)}/></label></div>{start&&end&&start>end&&<p role="alert">Start date must be before end date.</p>}<div className="admin-form-actions"><button className="button" onClick={close}>Cancel</button><button className="button primary" disabled={!!(start&&end&&start>end)} onClick={()=>{let last=end||start;if(view==='months'&&start&&!end){const d=new Date(start+'T12:00:00');last=iso(new Date(d.getFullYear(),d.getMonth()+1,0));}onChange(start,last);close();}}>Apply</button></div></div></div>,document.body)}</>;
}

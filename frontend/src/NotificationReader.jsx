import React,{useEffect,useRef,useState} from 'react';
import ModalCard from './ModalCard.jsx';
import {request,post} from './api.js';
import {dateTime} from './time.js';

export default function NotificationReader({items,initialId,onClose,onRefresh,timezone}){
 const [id,setId]=useState(initialId),[detail,setDetail]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const [frameHeight,setFrameHeight]=useState(300),frameCleanup=useRef(null),keyboard=useRef(null);
 useEffect(()=>()=>frameCleanup.current?.(),[]);
 const index=items.findIndex(item=>item.id===id);
 useEffect(()=>{let cancelled=false;setDetail(null);setError('');setBusy(true);async function load(){try{const next=await request('/api/notifications/'+id);if(!next.read_at){await post('/api/notifications/'+id+'/read',{});next.read_at=new Date().toISOString();await onRefresh();}if(!cancelled)setDetail(next);}catch(e){if(!cancelled)setError(e.message);}finally{if(!cancelled)setBusy(false);}}load();return()=>{cancelled=true;};},[id]);
 async function action(kind){setBusy(true);setError('');try{await post('/api/notifications/'+id+'/'+kind,{});setDetail(await request('/api/notifications/'+id));await onRefresh();}catch(e){setError(e.message);}finally{setBusy(false);}}
 function move(delta){const item=items[index+delta];if(item&&!busy)setId(item.id);}
 function handleKey(e){
  if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.target?.closest?.('input,textarea,select,[contenteditable="true"]'))return;
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();e.stopPropagation();move(e.key==='ArrowLeft'?-1:1);}
 }
 keyboard.current=e=>{if(e.key==='Escape'){e.preventDefault();onClose();}else handleKey(e);};
 function frameLoaded(e){
  frameCleanup.current?.();
  e.currentTarget.closest('dialog')?.scrollTo({top:0});
  const doc=e.currentTarget.contentDocument;
  if(!doc?.body)return;
  const style=doc.createElement('style');
  style.textContent='html,body{height:auto!important;min-height:0!important;overflow:hidden!important}body{margin:0!important}table{max-width:100%!important}td,th{overflow-wrap:anywhere}';
  doc.head.appendChild(style);
  const resize=()=>setFrameHeight(Math.ceil(doc.body.getBoundingClientRect().height)+2);
  const key=e=>keyboard.current?.(e);
  doc.addEventListener('keydown',key);
  const observer=new ResizeObserver(resize);observer.observe(doc.body);resize();
  frameCleanup.current=()=>{observer.disconnect();doc.removeEventListener('keydown',key);};
 }
 return <ModalCard className="notification-reader" onKeyDown={handleKey} title={detail?.subject||'Notification'} onClose={onClose}>
  <div className="notification-reader-nav"><button type="button" className="button" aria-label="Previous notification" disabled={busy||index<=0} onClick={()=>move(-1)}>&#8592; Previous</button><button type="button" className="button" aria-label="Next notification" disabled={busy||index<0||index>=items.length-1} onClick={()=>move(1)}>Next &#8594;</button><span aria-live="polite">{index+1} of {items.length}</span></div>
  <p className="notification-keyboard-hint">Use Left / Right arrow keys for previous / next. Tab moves between controls; Esc closes.</p>
  {error&&<p className="error-message" role="alert">{error}</p>}{!detail&&!error&&<p role="status">Loading notification...</p>}
  {detail&&<><p className="muted">{dateTime(detail.created,timezone)} | {detail.read_at?'Read':'Unread'}{detail.archived_at?' | Archived':''}</p><div className="admin-actions"><button type="button" className="button" disabled={busy} onClick={()=>action(detail.read_at?'unread':'read')}>{detail.read_at?'Mark unread':'Mark read'}</button><button type="button" className="button" disabled={busy} onClick={()=>action(detail.archived_at?'unarchive':'archive')}>{detail.archived_at?'Restore to inbox':'Archive'}</button></div><iframe key={detail.id} className="notification-html" title="Received notification" sandbox="allow-same-origin" style={{height:frameHeight}} onLoad={frameLoaded} srcDoc={detail.html_body}/></>}
 </ModalCard>;
}

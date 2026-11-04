import React,{useEffect,useState} from 'react';
import ModalCard from './ModalCard.jsx';
import {request,post} from './api.js';
import {dateTime} from './time.js';

export default function NotificationReader({items,initialId,onClose,onRefresh,timezone}){
 const [id,setId]=useState(initialId),[detail,setDetail]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const index=items.findIndex(item=>item.id===id);
 useEffect(()=>{let cancelled=false;setDetail(null);setError('');setBusy(true);async function load(){try{const next=await request('/api/notifications/'+id);if(!next.read_at){await post('/api/notifications/'+id+'/read',{});next.read_at=new Date().toISOString();await onRefresh();}if(!cancelled)setDetail(next);}catch(e){if(!cancelled)setError(e.message);}finally{if(!cancelled)setBusy(false);}}load();return()=>{cancelled=true;};},[id]);
 async function action(kind){setBusy(true);setError('');try{await post('/api/notifications/'+id+'/'+kind,{});setDetail(await request('/api/notifications/'+id));await onRefresh();}catch(e){setError(e.message);}finally{setBusy(false);}}
 function move(delta){const item=items[index+delta];if(item&&!busy)setId(item.id);}
 return <ModalCard className="notification-reader" title={detail?.subject||'Notification'} onClose={onClose}>
  <div className="notification-reader-nav"><button type="button" className="button" aria-label="Previous notification" disabled={busy||index<=0} onClick={()=>move(-1)}>&#8592; Previous</button><button type="button" className="button" aria-label="Next notification" disabled={busy||index<0||index>=items.length-1} onClick={()=>move(1)}>Next &#8594;</button><span>{index+1} of {items.length}</span></div>
  {error&&<p className="error-message" role="alert">{error}</p>}{!detail&&!error&&<p role="status">Loading notification...</p>}
  {detail&&<><p className="muted">{dateTime(detail.created,timezone)} | {detail.read_at?'Read':'Unread'}{detail.archived_at?' | Archived':''}</p><div className="admin-actions"><button type="button" className="button" disabled={busy} onClick={()=>action(detail.read_at?'unread':'read')}>{detail.read_at?'Mark unread':'Mark read'}</button><button type="button" className="button" disabled={busy} onClick={()=>action(detail.archived_at?'unarchive':'archive')}>{detail.archived_at?'Restore to inbox':'Archive'}</button></div><iframe key={detail.id} className="notification-html" title="Received notification" sandbox="" srcDoc={detail.html_body}/></>}
 </ModalCard>;
}

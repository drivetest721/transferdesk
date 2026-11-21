import AppIcon from './AppIcon.jsx';
import React,{useEffect,useState} from 'react';
import SmartTable from './SmartTable.jsx';
import PageNote from './PageNote.jsx';
import FieldLabel from './FieldLabel.jsx';
import CustomSelect from './CustomSelect.jsx';
import NotificationReader from './NotificationReader.jsx';
import {post,request} from './api.js';
import {dateTime} from './time.js';

export default function NotificationsInbox({inbox,onRefresh,timezone}){
 const [reader,setReader]=useState(null),[error,setError]=useState(''),[folder,setFolder]=useState('inbox'),[readFilter,setReadFilter]=useState('all'),[archived,setArchived]=useState({items:[],unread:0});
 async function refresh(){setError('');try{await onRefresh();if(folder==='archived')setArchived(await request('/api/notifications?archived=true'));}catch(e){setError(e.message);}}
 useEffect(()=>{if(folder==='archived')request('/api/notifications?archived=true').then(setArchived).catch(e=>setError(e.message));},[folder]);
 const current=folder==='archived'?archived:inbox;
 const visible=current.items.filter(item=>readFilter==='all'||(readFilter==='read')===!!item.read_at);
 async function action(item,kind){setError('');try{await post('/api/notifications/'+item.id+'/'+kind,{});await refresh();}catch(e){setError(e.message);}}
 return <section><PageNote title="Your notifications">Notifications from this month and last month appear here (Asia/Kolkata calendar). Older records are kept in storage but hidden from this portal. Archive clears a notice from your inbox; you can find it under Archived within this same two-month window.</PageNote>{error&&<p className="error-message" role="alert">{error}</p>}
 <div className="notification-inbox-filters"><label><FieldLabel text="Notification folder"/><CustomSelect value={folder} onChange={e=>setFolder(e.target.value)}><option value="inbox">Inbox</option><option value="archived">Archived</option></CustomSelect></label><label><FieldLabel text="Read status"/><CustomSelect value={readFilter} onChange={e=>setReadFilter(e.target.value)}><option value="all">All notifications</option><option value="unread">Unread</option><option value="read">Read</option></CustomSelect></label><button type="button" className="button" onClick={refresh} aria-label="Refresh" data-tooltip="Refresh"><AppIcon name="refresh" size={18}/></button><span>{current.unread} unread</span></div>
 <SmartTable label="Notifications" emptyMessage="No notifications in this folder and date range."><thead><tr><th>When</th><th>Notification</th><th>Status</th><th>Actions</th></tr></thead><tbody>{visible.map(item=><tr key={item.id}><td data-sort-value={item.created}>{dateTime(item.created,timezone)}</td><td><b>{item.subject}</b></td><td><span className={'badge '+(item.read_at?'matched':'suggested')}>{item.read_at?'Read':'Unread'}</span></td><td><div className="admin-actions"><button type="button" className="link" onClick={()=>setReader({items:[...visible],id:item.id})}>View notification</button><button type="button" className="link" onClick={()=>action(item,item.read_at?'unread':'read')}>{item.read_at?'Mark unread':'Mark read'}</button><button type="button" className="link" onClick={()=>action(item,folder==='archived'?'unarchive':'archive')}>{folder==='archived'?'Restore to inbox':'Archive'}</button></div></td></tr>)}</tbody></SmartTable>
 {reader&&<NotificationReader items={reader.items} initialId={reader.id} timezone={timezone} onRefresh={refresh} onClose={()=>setReader(null)}/>}</section>;
}

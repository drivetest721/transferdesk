import React,{useState} from 'react';
import SmartTable from './SmartTable.jsx';
import ModalCard from './ModalCard.jsx';
import PageNote from './PageNote.jsx';
import {post,request} from './api.js';
import {dateTime} from './time.js';

export default function NotificationsInbox({inbox,onRefresh,timezone}){
 const [selected,setSelected]=useState(null),[error,setError]=useState('');
 async function open(item){setError('');try{const detail=await request('/api/notifications/'+item.id);setSelected(detail);if(!item.read_at){await post('/api/notifications/'+item.id+'/read',{});await onRefresh();}}catch(e){setError(e.message);}}
 return <section><PageNote title="Your notifications">Alerts addressed to your profile email appear here, even while email delivery is waiting or fails.</PageNote>{error&&<p className="error-message" role="alert">{error}</p>}<div className="inbox-heading"><span>{inbox.unread} unread</span><button className="button" onClick={onRefresh}>Refresh</button></div><SmartTable label="Notifications" emptyMessage="No notifications for your email yet."><thead><tr><th>When</th><th>Notification</th><th>Status</th><th>Actions</th></tr></thead><tbody>{inbox.items.map(item=><tr key={item.id}><td data-sort-value={item.created}>{dateTime(item.created,timezone)}</td><td><b>{item.subject}</b></td><td><span className={'badge '+(item.read_at?'matched':'suggested')}>{item.read_at?'Read':'Unread'}</span></td><td><button className="link" onClick={()=>open(item)}>View notification</button></td></tr>)}</tbody></SmartTable>{selected&&<ModalCard title={selected.subject} onClose={()=>setSelected(null)}><p className="muted">{dateTime(selected.created,timezone)}</p><iframe key={selected.id} className="notification-html" title="Received notification" sandbox="" srcDoc={selected.html_body}/></ModalCard>}</section>;
}

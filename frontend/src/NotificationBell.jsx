import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import AppIcon from './AppIcon.jsx';
import useAnchoredPopover from './useAnchoredPopover.js';
import NotificationReader from './NotificationReader.jsx';
import {dateTime} from './time.js';

export default function NotificationBell({inbox,onRefresh,onViewAll,timezone}){
 const [open,setOpen]=useState(false),[reader,setReader]=useState(null),anchor=useRef(null),popup=useRef(null);
 const position=useAnchoredPopover(open,anchor,popup,{width:400,height:440});
 useEffect(()=>{if(!open)return;const frame=requestAnimationFrame(()=>popup.current?.querySelector('button')?.focus({preventScroll:true}));function outside(e){if(!anchor.current?.contains(e.target)&&!popup.current?.contains(e.target))setOpen(false);}function keyboard(e){if(e.key==='Escape'){e.preventDefault();setOpen(false);anchor.current?.focus({preventScroll:true});}}
 document.addEventListener('pointerdown',outside);document.addEventListener('keydown',keyboard);return()=>{cancelAnimationFrame(frame);document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',keyboard);};},[open]);
 return <><button ref={anchor} type="button" className="notification-bell" aria-label={'Notifications, '+inbox.unread+' unread'} aria-haspopup="dialog" aria-expanded={open} aria-controls={open?'notification-preview-panel':undefined} onClick={()=>{if(!open)onRefresh();setOpen(v=>!v);}}><AppIcon name="bell"/>{inbox.unread>0&&<span>{inbox.unread>99?'99+':inbox.unread}</span>}</button>
 {open&&createPortal(<section ref={popup} id="notification-preview-panel" className="notification-popover" role="dialog" aria-label="Recent notifications" style={position||{position:'fixed',visibility:'hidden'}}><div className="notification-popover-heading"><b>Notifications</b><span>{inbox.unread} unread</span><button type="button" className="close" aria-label="Close notification preview" onClick={()=>{setOpen(false);anchor.current?.focus({preventScroll:true});}}>&#215;</button></div><p>Current and previous month</p><div className="notification-preview-list">{inbox.items.slice(0,5).map(item=><button type="button" key={item.id} className={item.read_at?'':'unread'} onClick={()=>{setReader({items:[...inbox.items],id:item.id});setOpen(false);}}><b>{item.subject}</b><small>{dateTime(item.created,timezone)} | {item.read_at?'Read':'Unread'}</small></button>)}{!inbox.items.length&&<p>No recent notifications.</p>}</div><button type="button" className="button" onClick={()=>{setOpen(false);onViewAll();}}>View all notifications</button></section>,document.body)}
 {reader&&<NotificationReader items={reader.items} initialId={reader.id} timezone={timezone} onRefresh={onRefresh} onClose={()=>{setReader(null);anchor.current?.focus({preventScroll:true});}}/>}</>;
}

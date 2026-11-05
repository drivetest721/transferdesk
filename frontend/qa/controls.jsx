import KeyboardAccess from '../src/KeyboardAccess.jsx';
import {useNavigation} from '../src/navigation.js';
import ImportPanel from '../src/ImportPanel.jsx';
import NotificationsInbox from '../src/NotificationsInbox.jsx';
import AdminPanel from '../src/AdminPanel.jsx';
import ActivityLog from '../src/ActivityLog.jsx';
import TeamPanel from '../src/TeamPanel.jsx';
import NotificationCenter from '../src/NotificationCenter.jsx';
import NotificationReader from '../src/NotificationReader.jsx';
import Dashboard from '../src/Dashboard.jsx';
import Tooltips from '../src/Tooltips.jsx';
import '../src/workspace.css';
// Development-only fixture for long pages, nested scrolling and dialog popovers.
import React,{useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import CustomSelect from '../src/CustomSelect.jsx';
import SmartTable from '../src/SmartTable.jsx';
import DateInput from '../src/DateInput.jsx';
import '../src/styles.css';
import '../src/pages.css';

function Fixture(){
 const [value,setValue]=useState('Item 79'),[submitted,setSubmitted]=useState(0),[date,setDate]=useState('2026-10-30');const dialog=useRef(null);
 const options=Array.from({length:80},(_,i)=><option key={i}>Item {i}</option>);
 return <div style={{padding:24}}><header style={{position:'sticky',top:0,zIndex:10,background:'white',padding:16,border:'1px solid #ddd'}}><CustomSelect aria-label="Header menu" value={value} onChange={e=>setValue(e.target.value)}>{options}</CustomSelect></header><h1>Control regression fixture</h1><p>Submitted: <output id="submissions">{submitted}</output></p><form onSubmit={e=>{e.preventDefault();setSubmitted(n=>n+1);}}><div style={{height:500}}/><div id="table-controls"><SmartTable label="Fixture"><thead><tr><th>When</th><th>Who</th><th>Status</th></tr></thead><tbody>{Array.from({length:80},(_,i)=><tr key={i}><td>2026-10-{String(i%30+1).padStart(2,'0')}</td><td>Person {i}</td><td>{i%2?'Active':'Paused'}</td></tr>)}</tbody></SmartTable></div><div style={{height:500}}/><div className="qa-scroller" style={{height:260,overflow:'auto',border:'1px solid #ccc',padding:16}}><div style={{height:250}}/><label>Nested menu<CustomSelect aria-label="Nested menu" value={value} onChange={e=>setValue(e.target.value)}>{options}</CustomSelect></label><div style={{height:400}}/></div><button type="button" id="open-dialog" className="button" onClick={()=>dialog.current.showModal()}>Open dialog</button><button type="submit" className="button">Submit fixture</button><div style={{height:700}}/></form><dialog ref={dialog} className="admin-dialog" style={{width:700,maxWidth:'95vw'}}><div className="drawer-header"><h2>Dialog controls</h2><button type="button" className="button" onClick={()=>dialog.current.close()}>Close dialog</button></div><div className="drawer-body" style={{height:460,overflow:'auto'}}><div style={{height:260}}/><CustomSelect aria-label="Dialog menu" value={value} onChange={e=>setValue(e.target.value)}>{options}</CustomSelect><DateInput value={date} onChange={e=>setDate(e.target.value)}/><div style={{height:600}}/></div></dialog></div>;
}
function NotificationFixture(){
 const [open,setOpen]=useState(true);
 const items=[{id:'qa-first'},{id:'qa-second'},{id:'qa-third'}];
 window.fetch=async url=>new Response(JSON.stringify({id:String(url).split('/').at(-1),subject:'Notification '+String(url).split('/').at(-1),created:'2026-11-04T09:00:00Z',read_at:'2026-11-04T09:00:00Z',html_body:'<html><body><div style="padding:32px;background:#f2f7f2"><h1>Notification details</h1>'+Array.from({length:35},(_,i)=>'<p>Detail row '+(i+1)+'</p>').join('')+'<p id="notification-end">Final notification detail</p></div></body></html>'}),{headers:{'Content-Type':'application/json'}});
 return <main>{open?<NotificationReader items={items} initialId="qa-second" onClose={()=>setOpen(false)} onRefresh={async()=>{}}/>:<p>Notification closed</p>}</main>;
}
function DateTablesFixture(){
 const stamp='2026-11-04T05:55:00Z',items=[{id:'date-qa',created:stamp,subject:'Login',read_at:stamp}];
 const registry={companies:[],customers:[],accounts:[]},user={id:'qa',role:'developer'};
 window.fetch=async raw=>{
  const url=new URL(raw),path=url.pathname;
  let data={items:[],total:0};
  if(path==='/api/admin/audit')data={items:[{id:'audit',time:stamp,actor_name:'QA',action:'auth.login',outcome:'success'}],total:1};
  if(path==='/api/admin/request-logs')data={items:[{id:'request',time:stamp,method:'GET',route:'/api/notifications',status:200,duration_ms:2}],total:1};
  if(path==='/api/admin/users')data={items:[{id:'qa',display_name:'QA reviewer',username:'qa',role:'viewer',status:'active',team:{assignment_mode:'all',posting_mode:'none'},last_sign_in:stamp}]};
  if(path==='/api/registry')data=registry;
  if(path==='/api/activity')data={items:[{id:'activity',time:stamp,actor:'QA',action:'Signed in',to_status:'success'}],total:1,options:{people:[],actions:[]}};
  if(path==='/api/admin/notifications')data={items:[],events:{},metrics:{},delivery:{configured:false}};
  if(path==='/api/admin/notifications/deliveries')data={items:[{id:'delivery',created:stamp,recipient_key:'qa@example.test',subject:'Login',status:'sent',attempts:1}],total:1};
  return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}});
 };
 return <main style={{padding:24}}><div data-date-check="notifications"><NotificationsInbox inbox={{items,unread:0}} onRefresh={async()=>{}}/></div><div data-date-check="audit"><AdminPanel user={user} registry={registry} section="audit"/></div><div data-date-check="requests"><AdminPanel user={user} registry={registry} section="logs"/></div><div data-date-check="team"><TeamPanel user={user}/></div><div data-date-check="activity"><ActivityLog registry={registry}/></div><div data-date-check="deliveries"><NotificationCenter registry={registry}/></div></main>;
}
function ImportFixture(){
 window.fetch=async()=>new Response(JSON.stringify({id:'qa-import',status:'validated',focus_company:'QA',summary:{imported_rows:2},files:[{bank_account_id:'bank-qa',row_count:2,first_date:'2026-11-03',last_date:'2026-11-04',security_scan:{status:'clean'}}]}),{headers:{'Content-Type':'application/json'}});
 return <main style={{padding:24}}><ImportPanel selectedCompany="QA" registry={{companies:[{id:'company-qa',code:'QA',status:'active'}],accounts:[{id:'bank-qa',company_code:'QA',last_four:'0143',name:'Checking',bank_name:'QA bank',account_type:'Bank',effective_active:true}]}} onStart={()=>{}}/></main>;
}
function ShortcutFixture(){const route=useNavigation();return <><KeyboardAccess/><main><h1>{route.view}</h1><input placeholder="Example input"/><button onClick={()=>document.getElementById('shortcut-protected').showModal()}>Edit record</button><dialog id="shortcut-protected"><button onClick={()=>document.getElementById('shortcut-protected').close()}>Close edit</button></dialog></main></>;}
createRoot(document.getElementById('root')).render(<><Tooltips/>{new URLSearchParams(location.search).get('view')==='shortcuts'?<ShortcutFixture/>:new URLSearchParams(location.search).get('view')==='import'?<ImportFixture/>:new URLSearchParams(location.search).get('view')==='date-tables'?<DateTablesFixture/>:new URLSearchParams(location.search).get('view')==='notifications'?<NotificationFixture/>:new URLSearchParams(location.search).get('view')==='dashboard'?<main style={{padding:24}}><Dashboard company={{id:'demo',code:'NGASW',name:'NGASW'}} customerId="demo" registry={{accounts:[]}} profile={{timezone:'Asia/Kolkata'}} canImport={false} onReview={()=>{throw new Error('Demo must not open a real review');}} onImport={()=>{}}/></main>:<Fixture/>}</>);

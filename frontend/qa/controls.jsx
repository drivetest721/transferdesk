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
createRoot(document.getElementById('root')).render(<><Tooltips/>{new URLSearchParams(location.search).get('view')==='dashboard'?<main style={{padding:24}}><Dashboard company={{id:'demo',code:'NGASW',name:'NGASW'}} customerId="demo" registry={{accounts:[]}} profile={{timezone:'Asia/Kolkata'}} canImport={false} onReview={()=>{throw new Error('Demo must not open a real review');}} onImport={()=>{}}/></main>:<Fixture/>}</>);

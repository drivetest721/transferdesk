import React,{useCallback,useEffect,useState} from 'react';
import ModalCard from './ModalCard.jsx';
import {request,post} from './api.js';
import SmartTable from './SmartTable.jsx';
import {dateOnly,dateTime} from './time.js';
import {formatMoney} from './currency.js';
export default function AllTransactions({customerId,company,profile}){
 const [items,setItems]=useState([]),[error,setError]=useState(''),[loading,setLoading]=useState(true),[selected,setSelected]=useState(null);
 const [total,setTotal]=useState(0),[params,setParams]=useState({page:1,query:'',column:'',term:'',sort:{index:-1,direction:1}});
 const changeTable=useCallback(next=>setParams(old=>JSON.stringify(old)===JSON.stringify(next)?old:next),[]);
 useEffect(()=>{let active=true;const controller=new AbortController();setLoading(true);setItems([]);setError('');
 const fields=['date','company','account','description','direction','amount','flag','filename','uploaded'];
 const search=new URLSearchParams({customer_id:customerId||'',company:company||'',page:params.page,page_size:25,query:params.query,column:params.column===''?'':fields[Number(params.column)],value:params.term,sort:fields[params.sort.index]||'date',descending:String(params.sort.index<0||params.sort.direction===-1)});
 request('/api/transactions?'+search,{signal:controller.signal}).then(data=>{if(active){setItems(data.items);setTotal(data.total);}}).catch(e=>{if(active)setError(e.message);}).finally(()=>{if(active)setLoading(false);});
 return()=>{active=false;controller.abort();};},[customerId,company,params]);

 async function open(row){setSelected(row);try{await post('/api/transactions/'+row.id+'/opened',{});setItems(old=>old.map(r=>r.id===row.id?{...r,isNew:false}:r));}catch(e){setError(e.message);}}
 return <section className="panel all-transactions-panel"><div className="page-note">Read-only register of uploaded bank transactions, including entries that are not transfers. Repeated source entries are shown once. Use Transfers for matching and approval.</div>{error&&<p role="alert" className="error-message">{error}</p>}<SmartTable key={(customerId||'')+':'+(company||'')} remote={{total,loading,onChange:changeTable}} label="All transactions" pageSize={25} paginationPosition="top" showRecordCount={false} emptyMessage={loading?'Loading transactions...':'No bank transactions have been imported.'}><thead><tr><th>Date</th><th>Company</th><th>Bank account</th><th>Description</th><th>Money in / out</th><th>Amount</th><th>Flag</th><th>Source file</th><th>Uploaded</th></tr></thead><tbody>{items.map(r=><tr key={r.id} tabIndex={0} onClick={()=>open(r)} onKeyDown={e=>{if(e.target===e.currentTarget&&['Enter',' '].includes(e.key)){e.preventDefault();open(r);}}}><td data-sort-value={r.date}>{dateOnly(r.date,profile?.date_format)}</td><td>{r.company}</td><td>{r.account}</td><td>{r.description}</td><td>{r.amount<0?'Money out':'Money in'}</td><td data-sort-value={r.amount}>{formatMoney(r.amount,r.currency,{signed:true})}</td><td>{r.flag&&<span className="badge matched">{r.flag}</span>}{r.isNew&&<span className="new-transaction-tag">New</span>}</td><td>{r.filename}</td><td>{r.uploaded?dateTime(r.uploaded,profile?.timezone):'Earlier import'}</td></tr>)}</tbody></SmartTable>{selected&&<ModalCard className="transaction-readonly-dialog" title="Bank transaction - Read only" onClose={()=>setSelected(null)}><dl className="metadata-grid">{[['Company',selected.company],['Bank account',selected.account],['Date',dateOnly(selected.date,profile?.date_format)],['Amount',formatMoney(selected.amount,selected.currency)],['Description',selected.description],['Source file',selected.filename],['Flag',selected.flag||'Not approved']].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl></ModalCard>}</section>;
}

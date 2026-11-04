import CompanyPeriod from './CompanyPeriod.jsx';
import {uploadWarnings} from './uploadValidation.js';
import WarningToast from './WarningToast.jsx';
import FieldLabel from './FieldLabel.jsx';
import CustomSelect from './CustomSelect.jsx';
import SmartTable from './SmartTable.jsx';
﻿import React,{useEffect,useRef,useState} from 'react';
import {request} from './api.js';

export default function ImportPanel({onStart,busy,registry,isAdmin,onAdmin,selectedCompany}) {
  const company=selectedCompany||'';
  const focus=company;
  const [role,setRole]=useState('raw');
  const [period,setPeriod]=useState(null);
  const selected=registry.companies.find(c=>c.code===company);
  const [files,setFiles]=useState([]);
  const [batch,setBatch]=useState(null);
  const [error,setError]=useState('');
  const [warnings,setWarnings]=useState([]);
  const [uploading,setUploading]=useState(false);
  const [dragging,setDragging]=useState(false);
  const picker=useRef(null);
  const companies=registry.companies.filter(c=>c.status==='active'&&c.customer_active!==false);
  const activeCodes=new Set(companies.map(c=>c.code));
  const accounts=registry.accounts.filter(a=>a.effective_active);
  useEffect(()=>{setBatch(null);setError('');},[company]);
  function addFiles(selected) {
    const incoming=Array.from(selected),issues=uploadWarnings(incoming,files.map(item=>item.file));
    if(issues.length){setWarnings(issues);return;}
    setWarnings([]);
    const additions=Array.from(selected).map(file=>({file,company,role,bank_account_id:null,account:null,account_type:'Bank',currency:'',ownership_verified:false}));
    setFiles(items=>[...items,...additions]);setBatch(null);setError('');
  }
  function update(index,key,value) {
    const selected=accounts.find(a=>a.id===value);
    setFiles(items=>items.map((f,i)=>i===index?{...f,bank_account_id:value||null,account:selected?.last_four||null,account_type:selected?.account_type||'Bank',currency:selected?.currency||'',ownership_verified:selected?.ownership_verified||false}:f));
    setBatch(null);
  }
  async function findTransfers() {
    const issues=uploadWarnings(files.map(item=>item.file));if(issues.length){setWarnings(issues);return;}
    setUploading(true);setError('');setBatch(null);
    try {
      const form=new FormData();
      form.append('manifest',JSON.stringify({focus_company:focus,files:files.map(({file,...meta})=>({...meta,account:meta.account||null}))}));
      files.forEach(f=>form.append('files',f.file));
      const result=await request('/api/imports',{method:'POST',body:form});
      setBatch(result);
      if(result.status==='validated')onStart(result);
    } catch(e) {setWarnings([e.message]);}
    finally {setUploading(false);}
  }
  if(!companies.length)return <section className="panel empty"><h2>No active companies</h2><p>{isAdmin?'Add a company and its bank accounts before importing.':'Ask your manager to add or resume a company.'}</p>{isAdmin&&<button className="button primary" onClick={onAdmin}>Manage companies</button>}</section>;
  if(!activeCodes.has(company))return <section className="panel empty"><h2>Select an active company</h2><p>Use the company selector in the header to choose an active company before adding files.</p></section>;
  return <section className="panel import-panel"><WarningToast messages={warnings} onClose={()=>setWarnings([])}/>
    <details className="import-guidance"><summary>Which files should I add?</summary><div><ul><li>The header company owns newly added files and is reviewed when you select Find transfers. Switch the header to add counterpart files; queued files keep their original company.</li><li>Files are virus-checked on the server before processing. Uploads are blocked if the scanner cannot complete.</li><li>Add <b>raw transactions</b> for every company you want to check.</li><li>Categorized transactions and the chart of accounts help verify the matching entries.</li><li>Choose an account registered for the company. <b>Paused companies and accounts cannot be used.</b></li><li><b>Up to 30 MB per file and 150 MB in total. Your administrator manages account ownership and currency in Settings.</b></li></ul></div></details>
    <CompanyPeriod key={selected?.id} company={selected} compact onStatus={setPeriod}/>
    <fieldset className="import-fields" disabled={uploading||busy}>
      <div className="import-setup">

        <label><FieldLabel text="File type"/><CustomSelect value={role} onChange={e=>setRole(e.target.value)}><option value="raw">Raw transactions</option><option value="categorized">Categorized transactions</option><option value="coa">Chart of accounts</option></CustomSelect></label>
      </div>
      <div className={`drop-area ${dragging?'dragging':''}`} onDragOver={e=>{e.preventDefault();if(!busy&&!uploading)setDragging(true);}} onDragLeave={()=>setDragging(false)} onDrop={e=>{e.preventDefault();setDragging(false);if(!busy&&!uploading)addFiles(e.dataTransfer.files);}}>
        <div className="upload-symbol" aria-hidden="true">+</div><div className="upload-copy"><h3>Drop your {company} files here</h3><p>Excel or CSV files</p></div>
        <button className="button" type="button" onClick={()=>picker.current.click()}>Browse files</button>
        <input ref={picker} type="file" hidden multiple accept=".csv,.xlsx,.xls" onChange={e=>{addFiles(e.target.files);e.target.value='';}}/>
      </div>
      {files.length>0&&<div className="selected-files"><h3>{files.length} {files.length===1?'file':'files'} added</h3><SmartTable label="Import files"><thead><tr><th>File</th><th>Company</th><th>Contents</th><th>Bank account</th><th/></tr></thead><tbody>{files.map((f,i)=><tr key={i}>
        <td><strong className="file-name">{f.file.name}</strong></td>
        <td>{f.company}</td><td>{f.role==='coa'?'Chart of accounts':f.role==='categorized'?'Categorized':'Raw transactions'}</td><td>{f.role!=='coa'?<CustomSelect className="registered-account" aria-label={`Bank account for ${f.file.name}`} value={f.bank_account_id||''} onChange={e=>update(i,'bank_account_id',e.target.value)}><option value="">Choose bank account</option>{accounts.filter(a=>a.company_code===f.company).map(a=><option key={a.id} value={a.id}>{a.name} ? {a.last_four}</option>)}</CustomSelect>:<span className="muted">Not needed</span>}</td>
        <td><button className="link danger" onClick={()=>{setFiles(items=>items.filter((_,n)=>n!==i));setBatch(null);}}>Remove</button></td>
      </tr>)}</tbody></SmartTable></div>}
      
      {error&&<p className="error-message" role="alert">{error}</p>}
      {batch?.status==='invalid'&&<div className="validation-errors" role="alert"><h3>Some files need your attention</h3>{batch.errors.map((e,i)=><p key={i}><b>{e.filename} {e.row?`- Row ${e.row}`:''}</b> - {e.error}</p>)}</div>}
      <div className="import-actions"><span>{files.length?`${files.length} files ready to check`:'Add files to get started'}</span><button className="button primary" disabled={period?.matching_allowed===false||!activeCodes.has(focus)||!files.length||uploading||busy||files.some(f=>!activeCodes.has(f.company)||(f.role!=='coa'&&!accounts.some(a=>a.id===f.bank_account_id&&a.company_code===f.company)))} onClick={findTransfers}>{uploading?'Uploading and scanning files...':'Find transfers'}</button></div>
    </fieldset>
  </section>;
}

import {useEffect,useRef,useState} from 'react';
import {request,post} from './api.js';

function savedRun(){try{return localStorage.getItem('qbo-last-api-run')||'';}catch{return '';}}
export function useReconciliation(){
 const [run,setRun]=useState(null),[groups,setGroups]=useState([]),[decisions,setDecisions]=useState({}),[data,setData]=useState({focus_company:'',companies:[],source:'No files imported'}),[error,setError]=useState(''),[busy,setBusy]=useState(false),[unclassified,setUnclassified]=useState([]);
 const mounted=useRef(true),generation=useRef(0),lastBatch=useRef(null);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 function applyReviews(records,items){const mapped={};for(const [id,d] of Object.entries(records)){const source=items.find(g=>g.id===id)?.source||{};mapped[id]={...d,candidateId:d.candidate_id,date:source.date,account:source.account,amount:source.amount,counterpartAccount:items.flatMap(g=>g.options).find(r=>r.id===d.candidate_id)?.otherAccount};}setDecisions(mapped);}
 async function loadReviews(runId,items=groups,ticket=generation.current){const reviews=await request(`/api/runs/${runId}/reviews`);if(mounted.current&&ticket===generation.current)applyReviews(reviews.items,items);}
 async function loadResult(id,ticket){const items=[];let metadata;for(let page=1;;page++){const result=await request(`/api/runs/${id}/transactions?page=${page}&page_size=250`);items.push(...result.items);metadata=result;if(items.length>=result.total)break;}const unresolved=await request(`/api/runs/${id}/unclassified`);if(!mounted.current||ticket!==generation.current)return;setGroups(items);setData(metadata);setUnclassified(unresolved.items);await loadReviews(id,items,ticket);}
 async function follow(id,ticket=++generation.current){if(!mounted.current||ticket!==generation.current)return;setBusy(true);setError('');try{for(;;){const state=await request(`/api/runs/${id}`);if(!mounted.current||ticket!==generation.current)return;setRun(state);if(state.status==='completed'){await loadResult(id,ticket);break;}if(state.status==='failed')throw new Error(state.error||'Matching failed. Please check your files and retry.');await new Promise(resolve=>setTimeout(resolve,800));}}catch(e){if(mounted.current&&ticket===generation.current){if(e.status===404){try{localStorage.removeItem('qbo-last-api-run');}catch{}setRun(null);setGroups([]);setDecisions({});setUnclassified([]);setData({focus_company:'',companies:[],source:'No files imported'});}else setError(e.message);}}finally{if(mounted.current&&ticket===generation.current)setBusy(false);}}
 useEffect(()=>{const id=savedRun();if(id)follow(id);},[]);
 async function start(batch){
  lastBatch.current=batch;const ticket=++generation.current;setRun(null);setGroups([]);setDecisions({});setUnclassified([]);
  setData({focus_company:batch.focus_company||'',companies:[...new Set((batch.files||[]).map(file=>file.company))],source:'Uploaded bank exports'});
  setBusy(true);setError('');
  try{const result=await post('/api/runs',{import_id:batch.id});if(!mounted.current||ticket!==generation.current)return;
   try{localStorage.setItem('qbo-last-api-run',result.id);}catch{}await follow(result.id,ticket);
  }catch(e){if(mounted.current&&ticket===generation.current){setError(e.message);setBusy(false);}}
 }

 async function review(group,candidate,decision,note){try{const record=await post(`/api/runs/${run.id}/reviews`,{transaction_id:group.id,candidate_id:candidate.id,decision,note,expected_version:decisions[group.id]?.version||0});applyReviews({...Object.fromEntries(Object.entries(decisions).map(([id,d])=>[id,d])),[group.id]:record},groups);return record;}catch(e){await loadReviews(run.id);throw e;}}
 function clear(){lastBatch.current=null;generation.current++;setRun(null);setGroups([]);setDecisions({});setUnclassified([]);setBusy(false);setError('');setData({focus_company:'',companies:[],source:'No files imported'});}
 async function selectCompany(code,customerId){clear();const ticket=generation.current;try{try{localStorage.removeItem('qbo-last-api-run');}catch{}if(!code)return;const result=await request('/api/runs?'+new URLSearchParams({company:code,customer_id:customerId||''}));if(ticket!==generation.current)return;const latest=result.items.find(r=>r.status==='completed');if(latest){try{localStorage.setItem('qbo-last-api-run',latest.id);}catch{}await follow(latest.id);}}catch(e){if(ticket===generation.current)setError(e.message);}}
 async function retry(){if(run?.status==='failed'){try{await start(await request('/api/imports/'+run.import_id));}catch(e){setError(e.message);}}else if(run)await follow(run.id);else if(lastBatch.current)await start(lastBatch.current);}
 return {run,groups,data,decisions,error,busy,unclassified,start,review,openRun:follow,clear,selectCompany,retry};
}

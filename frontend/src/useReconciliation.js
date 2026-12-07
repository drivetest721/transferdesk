import {useEffect,useRef,useState} from 'react';
import {request,post} from './api.js';
import {uniqueTransferGroups} from './transferPresentation.js';

export function useReconciliation(){
 const [run,setRun]=useState(null),[groups,setGroups]=useState([]),[decisions,setDecisions]=useState({}),[data,setData]=useState({focus_company:'',companies:[],source:'No files imported'}),[error,setError]=useState(''),[busy,setBusy]=useState(false),[unclassified,setUnclassified]=useState([]);
 const mounted=useRef(true),generation=useRef(0),lastBatch=useRef(null),scopeSelection=useRef(null);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 function applyReviews(records,items){
  const sources=new Map(items.map(g=>[g.id,g.source]));
  const candidates=new Map();for(const group of items)for(const row of group.options)if(!candidates.has(row.id))candidates.set(row.id,row);
  const mapped={};for(const [id,d] of Object.entries(records)){const source=sources.get(id)||{};mapped[id]={...d,candidateId:d.candidate_id,date:source.date,account:source.account,amount:source.amount,counterpartAccount:candidates.get(d.candidate_id)?.otherAccount};}setDecisions(mapped);
 }
 async function loadReviews(runId,items=groups,ticket=generation.current){const reviews=await request(`/api/runs/${runId}/reviews`);if(mounted.current&&ticket===generation.current)applyReviews(reviews.items,items);}
 async function loadResult(id,ticket){const items=[];let metadata;for(let page=1;;page++){const result=await request(`/api/runs/${id}/transactions?page=${page}&page_size=500`);if(!mounted.current||ticket!==generation.current)return;items.push(...result.items);metadata=result;if(items.length>=result.total)break;}const unresolved=await request(`/api/runs/${id}/unclassified`);if(!mounted.current||ticket!==generation.current)return;setGroups(uniqueTransferGroups(items).map(g=>({...g,run_id:id,transaction_id:g.id})));setData(metadata);setUnclassified(unresolved.items);await loadReviews(id,items,ticket);return metadata;}
 async function follow(id,ticket=++generation.current){scopeSelection.current=null;if(!mounted.current||ticket!==generation.current)return;setBusy(true);setError('');try{for(;;){const state=await request(`/api/runs/${id}`);if(!mounted.current||ticket!==generation.current)return;setRun(state);if(state.status==='completed'){return await loadResult(id,ticket);}if(state.status==='failed')throw new Error(state.error||'Matching failed. Please check your files and retry.');await new Promise(resolve=>setTimeout(resolve,800));}}catch(e){if(mounted.current&&ticket===generation.current){if(e.status===404){try{localStorage.removeItem('qbo-last-api-run');}catch{}setRun(null);setGroups([]);setDecisions({});setUnclassified([]);setData({focus_company:'',companies:[],source:'No files imported'});}else setError(e.message);}}finally{if(mounted.current&&ticket===generation.current)setBusy(false);}}
 async function start(batch){
  scopeSelection.current=null;lastBatch.current=batch;const ticket=++generation.current;setRun(null);setGroups([]);setDecisions({});setUnclassified([]);
  setData({focus_company:batch.focus_company||'',companies:[...new Set((batch.files||[]).map(file=>file.company))],source:'Uploaded bank exports'});
  setBusy(true);setError('');
  try{const result=await post('/api/runs',{import_id:batch.id});if(!mounted.current||ticket!==generation.current)return;
   try{localStorage.setItem('qbo-last-api-run',result.id);}catch{}await follow(result.id,ticket);
  }catch(e){if(mounted.current&&ticket===generation.current){setError(e.message);setBusy(false);}}
 }

 async function review(group,candidate,decision,note,entryDescriptions){
  const ticket=generation.current,runId=group.run_id||run.id,sourceId=group.transaction_id||group.id;
  try{const record=await post(`/api/runs/${runId}/reviews`,{transaction_id:sourceId,candidate_id:candidate.id,decision,note,entry_descriptions:entryDescriptions,expected_version:decisions[group.id]?.version||0});if(!mounted.current||ticket!==generation.current)return record;setDecisions(current=>{const next={...current,[group.id]:{...record,candidateId:record.candidate_id}};for(const related of record.group_records||[]){const target=groups.find(g=>(g.run_id||run.id)===runId&&g.source.sourceId===related.source_id);if(target)next[target.id]={...related,candidateId:related.candidate_id};}return next;});return record;}
  catch(e){if(!mounted.current||ticket!==generation.current)throw e;if(e.status===404){clear();throw e;}if(run?.is_scope)await selectCompany(run.scope.company,run.scope.customer_id);else await loadReviews(runId);throw e;}
 }

 function clear(){scopeSelection.current=null;lastBatch.current=null;generation.current++;setRun(null);setGroups([]);setDecisions({});setUnclassified([]);setBusy(false);setError('');setData({focus_company:'',companies:[],source:'No files imported'});}
 async function selectCompany(code,customerId){
  const selection={company:code||'',customer_id:customerId||''},key=JSON.stringify(selection),ticket=++generation.current;
  if(!customerId){clear();return;}
  if(scopeSelection.current!==key){setRun(null);setGroups([]);setDecisions({});setUnclassified([]);}
  scopeSelection.current=key;setBusy(true);setError('');
  try{
   const items=[];let metadata;let before;
   for(let page=1;;page++){const result=await request('/api/transfers?'+new URLSearchParams({...selection,page,page_size:500,...(before?{before}:{})}));if(!mounted.current||ticket!==generation.current)return;before=result.snapshot_before;items.push(...result.items);metadata=result;if(items.length>=result.total)break;}
   if(!mounted.current||ticket!==generation.current)return;
   setGroups(items);setData(metadata);setUnclassified(metadata.unclassified||[]);applyReviews(metadata.reviews,items);
   setRun({id:'scope:'+customerId+':'+(code||'all'),status:'completed',is_scope:true,scope:selection,run_ids:metadata.run_ids,summary:metadata.summary});
  }catch(e){if(mounted.current&&ticket===generation.current)setError(e.message);}
  finally{if(mounted.current&&ticket===generation.current)setBusy(false);}
 }

 async function retry(){if(run?.status==='failed'){try{await start(await request('/api/imports/'+run.import_id));}catch(e){setError(e.message);}}else if(run?.is_scope)await selectCompany(run.scope.company,run.scope.customer_id);else if(run)await follow(run.id);else if(scopeSelection.current){const selected=JSON.parse(scopeSelection.current);await selectCompany(selected.company,selected.customer_id);}else if(lastBatch.current)await start(lastBatch.current);}
 async function markOpened(group,candidate=group.source){const ticket=generation.current;const result=await post('/api/transactions/opened',{run_id:group.run_id||run.id,candidate_id:candidate.id});if(!mounted.current||ticket!==generation.current)return result;setGroups(current=>current.map(g=>({...g,source:{...g.source,isNew:result.opened_ids.includes(g.source.sourceId)?false:g.source.isNew},options:g.options.map(r=>({...r,isNew:result.opened_ids.includes(r.sourceId)?false:r.isNew}))})));return result;}
 return {markOpened,run,groups,data,decisions,error,busy,unclassified,start,review,openRun:follow,clear,selectCompany,retry};
}

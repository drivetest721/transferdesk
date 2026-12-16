import {loadAllPages} from './pageLoader.js';
import {apiErrorMessage} from './validation.js';
import {resolveApiBase} from './apiOrigin.js';
import {resilientFetch} from './resilientFetch.js';
export const API_BASE=resolveApiBase(import.meta.env.VITE_API_BASE_URL,import.meta.env.DEV,window.location);
const BASE=API_BASE;
export async function request(path,options={}){
 let response;try{response=await resilientFetch(BASE+path,{credentials:'include',...options});}catch(error){if(error.code==='timeout')throw error;const failure=new Error('Cannot connect to Transfer Desk. Check the application connection and try again.');failure.code='service_unavailable';throw failure;}
 if(!response.ok){if(response.status===401&&!path.endsWith('/auth/login'))window.dispatchEvent(new Event('transferdesk-session-expired'));let message=`Request failed (${response.status})`;try{const error=await response.json();message=apiErrorMessage(error,message);}catch{}const failure=new Error(message);failure.status=response.status;throw failure;}
 return response.json();
}
export const post=(path,payload)=>request(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
export const allPages=(path,options)=>loadAllPages(path,request,options);
export async function downloadFile(path,name){const response=await fetch(BASE+path,{credentials:'include'});if(!response.ok)throw new Error('The template file could not be downloaded.');const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export async function downloadRun(runId,filters,decisionsOnly){
 const params=new URLSearchParams(decisionsOnly?{decisions_only:'true'}:Object.fromEntries(Object.entries(filters).filter(([,v])=>v)));
 const response=await fetch(`${BASE}${runId.startsWith('scope:')?'/api/transfers/export.xlsx':'/api/runs/'+runId+'/export.xlsx'}?${params}`,{credentials:'include'});
 if(!response.ok){if(response.status===401)window.dispatchEvent(new Event('transferdesk-session-expired'));throw new Error('The Excel workbook could not be downloaded. Please try again.');}
 const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;
 a.download=decisionsOnly?'Transfer_Review_Decisions.xlsx':'Transfer_Review.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

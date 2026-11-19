import {backendUrl} from './config.mjs';
import {createProvider} from './provider.mjs';
const $=id=>document.getElementById(id),PREFIX='/api/qbo/pending-observations';
let token='',items=[],company='',bank='',payload=null,busy=false;
const message=(text,error=false)=>{$('result').textContent=text;$('result').className=error?'error':'';};
function selector(id,values,selected,onChange){
 const root=$(id);root.replaceChildren();const trigger=document.createElement('button');trigger.type='button';trigger.setAttribute('role','combobox');trigger.setAttribute('aria-labelledby',id+'-label');trigger.setAttribute('aria-expanded','false');trigger.textContent=values.find(v=>v.value===selected)?.label||'Choose an option';root.append(trigger);
 const menu=document.createElement('div');menu.className='options';menu.setAttribute('role','listbox');menu.hidden=true;root.append(menu);
 values.forEach((value,index)=>{const option=document.createElement('button');option.type='button';option.setAttribute('role','option');option.setAttribute('aria-selected',value.value===selected?'true':'false');option.textContent=value.label;option.onclick=()=>{menu.hidden=true;trigger.setAttribute('aria-expanded','false');onChange(value.value);};option.onkeydown=e=>{if(e.key==='Escape'){menu.hidden=true;trigger.focus();}if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();menu.children[(index+(e.key==='ArrowDown'?1:values.length-1))%values.length]?.focus();}};menu.append(option);});
 trigger.onclick=()=>{menu.hidden=!menu.hidden;trigger.setAttribute('aria-expanded',String(!menu.hidden));if(!menu.hidden)menu.querySelector('button')?.focus();};trigger.onkeydown=e=>{if(e.key==='ArrowDown'){e.preventDefault();trigger.click();}};root.onfocusout=()=>setTimeout(()=>{if(!root.contains(document.activeElement)){menu.hidden=true;trigger.setAttribute('aria-expanded','false');}},0);
}
function render(){
 const companies=[...new Map(items.map(i=>[i.company_id,{value:i.company_id,label:i.company+' / '+i.realm_id}])).values()];
 if(!companies.some(c=>c.value===company))company=companies[0]?.value||'';
 const banks=items.filter(i=>i.company_id===company);if(!banks.some(i=>i.id===bank))bank=banks[0]?.id||'';
 selector('company',companies,company,v=>{company=v;bank='';payload=null;render();});selector('bank',banks.map(i=>({value:i.id,label:i.account+' / '+i.bank+' (QBO '+i.qbo_bank_account_id+')'})),bank,v=>{bank=v;payload=null;render();});$('sync').disabled=busy||!token||!bank||!$('fixture').files.length;
}
async function api(path,body,authenticated=true){
 const base=backendUrl($('backend').value);const response=await fetch(base+PREFIX+path,{method:body?'POST':'GET',credentials:'omit',redirect:'error',cache:'no-store',headers:{'X-Transfer-Desk-Extension':chrome.runtime.getURL('').replace(/\/$/,''),...(body?{'Content-Type':'application/json'}:{}),...(authenticated?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});
 const value=await response.json();if(!response.ok)throw Error(typeof value.detail==='string'?value.detail:'Request rejected. Check the source fields and application permissions.');return value;
}
async function check(){const value=await api('/status');items=value.items;$('user').textContent=value.user.display_name+' / '+value.user.role+' — paired';render();message('Local application connection ready. Passive response capture uses its separate Start/Stop controls.');}
async function task(fn){if(busy)return;busy=true;render();try{await fn();}catch(e){message(e.message,true);}finally{busy=false;render();}}
$('origin').textContent='Register this extension origin on the backend: '+chrome.runtime.getURL('').replace(/\/$/,'');
$('pair').onclick=()=>task(async()=>{const base=backendUrl($('backend').value);const result=await api('/exchange',{code:$('code').value},false);token=result.access_token;$('code').value='';await chrome.storage.session.set({pendingToken:token,pendingBackend:base});await check();});
$('check').onclick=()=>task(check);
$('disconnect').onclick=()=>task(async()=>{try{if(token)await api('/disconnect',{});}finally{token='';items=[];payload=null;await chrome.storage.session.remove(['pendingToken','pendingBackend']);$('user').textContent='Not paired';}message('Paired access revoked and extension credential removed.');});
for(const id of ['fixture','metadata'])$(id).onchange=()=>{payload=null;message('');render();};
$('backend').onchange=()=>{token='';items=[];payload=null;chrome.storage.session.remove(['pendingToken','pendingBackend']);render();};
$('sync').onclick=()=>task(async()=>{
 const selected=items.find(i=>i.id===bank);if(!selected)throw Error('Choose a mapped bank.');
 const file=$('fixture').files[0],metadata=$('metadata').files[0];if(!file||file.size>1024*1024||metadata?.size>1024*1024)throw Error('Choose JSON files no larger than 1 MB each.');
 if(!payload)payload=await createProvider().collect_pending(await file.text(),{company_id:selected.company_id,realm_id:selected.realm_id,qbo_bank_account_id:selected.qbo_bank_account_id},metadata?await metadata.text():'');
 const result=await api('/import',payload);message(`Inserted ${result.inserted}; unchanged ${result.unchanged}; updated ${result.updated}; rejected ${result.rejected}; ambiguous ${result.ambiguous}. ${result.observed}/${result.declared??'unknown'} rows. ${result.complete?'Declared complete':'INCOMPLETE'}. ${result.reason} Open Import bank files in Transfer Desk to run matching.`);
});
const saved=await chrome.storage.session.get(['pendingToken','pendingBackend']);token=saved.pendingToken||'';if(saved.pendingBackend)$('backend').value=saved.pendingBackend;render();if(token)task(check);

async function browserAction(type,details={}){const result=await chrome.runtime.sendMessage({type,...details});if(!result?.ok)throw Error(result?.error||'Background worker is unavailable. Reload the extension.');return result.value;}
async function browserStatus(){
 try{const saved=await chrome.storage.session.get('pendingToken');if(token!==(saved.pendingToken||'')){token=saved.pendingToken||'';render();}const state=await browserAction('GET_BROWSER_STATUS');$('browser-status').textContent=state.status;$('browser-page').textContent=state.mode==='mock'?'Local mock Banking page':state.mode==='passive'?'QBO Banking page / passive observer':state.status==='LIVE COLLECTION NOT AUTHORIZED'?'QBO Banking page (URL detection only)':state.mode==='live-disabled'?'QBO page, waiting for Banking':'Not detected';$('browser-mode').textContent=state.mode==='mock'?'MOCK BROWSER (not live QBO)':state.mode==='passive'?'PASSIVE QBO RESPONSE (human-driven browsing)':state.mode==='live-disabled'?'Live QBO collector disabled':'No Banking page';$('browser-local').textContent=token?'Paired application session':'Not paired';$('browser-company').textContent=[state.company,state.realm_id].filter(Boolean).join(' / ')||'Not identified';$('browser-bank').textContent=[state.bank,state.qbo_bank_account_id].filter(Boolean).join(' / ')||'Not identified';$('browser-time').textContent=state.last_sync?new Date(state.last_sync).toLocaleString('en-US',{weekday:'short',year:'numeric',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true}):'Not synced';$('browser-rows').textContent=state.observed==null?'Unknown':state.observed+' / '+(state.declared??'unknown');$('browser-changes').textContent=state.inserted==null?'Unknown':state.inserted+' / '+state.updated;$('browser-duplicates').textContent=state.unchanged==null?'Unknown':state.unchanged+(state.duplicate_capture_prevented?' (repeated capture skipped)':'');$('browser-coverage').textContent=state.complete==null?'Unknown':state.complete?'Declared complete':'PARTIAL - '+state.reason;$('browser-matching').textContent=state.match_runs?.length?state.match_runs.length+' run(s) queued or reused':'Not started';$('browser-error').textContent=state.error||'';$('browser-sync').disabled=!token||state.mode!=='mock'||state.status==='SYNCING';}catch(e){$('browser-error').textContent=e.message;}
}
const preferences=await chrome.storage.local.get(['mockAutoSync','autoMatch']);$('mock-auto').checked=!!preferences.mockAutoSync;$('auto-match').checked=preferences.autoMatch!==false;
for(const id of ['mock-auto','auto-match'])$(id).onchange=async()=>{await chrome.storage.local.set({mockAutoSync:$('mock-auto').checked,autoMatch:$('auto-match').checked});try{await browserAction('MOCK_SETTINGS_CHANGED');}catch(e){$('browser-error').textContent=e.message;}browserStatus();};
$('browser-sync').onclick=async()=>{try{$('browser-sync').disabled=true;await browserAction('SYNC_MOCK_NOW');}catch(e){$('browser-error').textContent=e.message;}await browserStatus();};
browserStatus();setInterval(browserStatus,2000);

for(const [id,type] of [['passive-start','PASSIVE_START'],['passive-stop','PASSIVE_STOP'],['passive-retry','SYNC_PASSIVE_NOW']])$(id).onclick=async()=>{try{if(type==='PASSIVE_START'&&!$('pending-view').checked)throw Error('Confirm the pending view and cleared filters first.');$(id).disabled=true;await browserAction(type,{confirmed_pending_view:$('pending-view').checked});}catch(e){$('browser-error').textContent=e.message;}finally{$(id).disabled=false;}};

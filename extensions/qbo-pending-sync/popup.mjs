import {backendUrl,needsPermission} from './config.mjs';
const $=id=>document.getElementById(id),PREFIX='/api/qbo/pending-observations',PAGE_SIZE=50;
let token='',busy=false,browserState={},banks=[],lastSaved=null;

const message=(text,error=false)=>{const el=$('feedback');el.textContent=text||'';el.hidden=!text;el.dataset.tone=error?'error':'info';el.setAttribute('role',error?'alert':'status');};
async function api(path,body,authenticated=true){
 const base=backendUrl($('backend').value);
 const response=await fetch(base+PREFIX+path,{method:body?'POST':'GET',credentials:'omit',redirect:'error',cache:'no-store',headers:{'X-Transfer-Desk-Extension':chrome.runtime.getURL('').replace(/\/$/,''),...(body?{'Content-Type':'application/json'}:{}),...(authenticated?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});
 const value=await response.json();if(!response.ok)throw Error(typeof value.detail==='string'?value.detail:'Request rejected. Check the application permissions.');return value;
}
async function task(fn){if(busy)return;busy=true;render();try{await fn();}catch(e){message(e.message,true);}finally{busy=false;render();}}
async function browserAction(type,details={}){const result=await chrome.runtime.sendMessage({type,...details});if(!result?.ok)throw Error(result?.error||'Background worker is unavailable. Reload the extension.');return result.value;}
const when=value=>new Date(value).toLocaleString('en-US',{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',hour12:true});

// ---- Banks saved in AccuVelocity ----------------------------------------------
async function loadBanks(){
 if(!token)return;
 const value=await api('/status');banks=value.items||[];
 $('user').textContent=value.user.display_name+' / '+value.user.role;
 renderBanks();
}
function emptyRow(text){const li=document.createElement('li');li.className='empty-row';li.textContent=text;return li;}
function renderBanks(){
 const list=$('bank-list'),realm=browserState.tab_realm;
 const shown=realm?banks.filter(b=>b.realm_id===realm):banks;
 $('banks-title').textContent=realm&&shown[0]?.company?`Banks of ${shown[0].company}`:'Banks in AccuVelocity';
 list.replaceChildren();
 if(!token){list.append(emptyRow('Pair the extension to see your banks.'));return;}
 if(!shown.length){list.append(emptyRow(realm?`Company ${realm} has no banks configured. Add them to customers.json and run sync-config.`:'No banks are configured for capture.'));return;}
 const current=browserState.qbo_bank_account_id;
 for(const b of [...shown].sort((x,y)=>String(x.account).localeCompare(String(y.account)))){
  const li=document.createElement('li');li.className='bank-row'+(b.realm_id===realm&&b.qbo_bank_account_id===current?' current':'');
  const name=document.createElement('div');name.className='bank-name';
  const strong=document.createElement('strong');strong.textContent=`${b.account} · ${b.bank}`;
  const small=document.createElement('small');small.textContent=`QBO account ${b.qbo_bank_account_id}`+(b.as_of?' · saved '+when(b.as_of):'');
  name.append(strong,small);
  const [tone,text]=b.observed==null?['none','Not captured']:b.stale?['warn','Older than 24 h']:b.complete?['ok',`Complete · ${b.observed}`]:['warn',`Partial · ${b.observed} of ${b.declared??'?'}`];
  const chip=document.createElement('span');chip.className='chip '+tone;chip.textContent=b.no_new_transactions?'No new transactions / '+b.observed+' saved':text;
  li.append(name,chip);list.append(li);
 }
}

// ---- This QBO page -------------------------------------------------------------
const onQbo=s=>s.mode==='passive'||s.mode==='live-disabled';
const noNew=s=>s.inserted===0&&s.updated===0&&s.unchanged>0;
function title(s){
 if(!onQbo(s))return 'Open QBO Bank transactions';
 if(s.status==='ERROR')return 'Capture needs attention';
 if(noNew(s))return s.complete?'No new transactions':'No new rows on received pages';
 if(!s.passive_armed)return 'Ready to capture';
 if(s.observed==null)return 'Waiting for QBO';
 if(s.status==='SYNCING')return 'Saving to AccuVelocity…';
 return s.complete?'Bank complete':'Capturing: keep paging';
}
function nextStep(s){
 if(!token)return 'Pair the extension first (above).';
 if(!onQbo(s))return 'Open QBO → Transactions → Bank transactions → Pending.';
 if(s.status==='ERROR')return 'Fix the message above, then Start capture again.';
 if(noNew(s))return s.complete?'No new transactions or changes found. Existing transactions, mappings and reviews were retained. You can check another bank or refresh QBO later.':'The rows received so far are already saved. Existing mappings and reviews are retained. Keep paging to check the remaining transactions.';
 if(!s.tab_realm)return 'Open the company through Switch company in QBO so it can be identified.';
 if(!s.passive_armed)return 'Tick the box below and select Start capture. Rows already on screen are saved.';
 if(s.observed==null)return s.status==='WAITING FOR QBO PAGE'?'Press F5 once on the QBO page (needed only after installing or reloading the extension).':'Open the For review list of a bank in QBO. Rows appear here as QBO loads them.';
 if(s.complete)return 'Complete ✓ All rows are saved in AccuVelocity. Next: pick another bank in QBO\'s account list and stay on Pending.';
 const left=Math.max(0,(s.declared??0)-s.observed),pages=Math.ceil(left/PAGE_SIZE);
 return `Open QBO's next page (›). ${left} row${left===1?'':'s'} left, about ${pages} page${pages===1?'':'s'}. Each page is saved as it loads.`;
}
async function browserStatus(){
 try{
  const saved=await chrome.storage.session.get('pendingToken');
  if(token!==(saved.pendingToken||'')){token=saved.pendingToken||'';if(token)loadBanks().catch(()=>{});}
  const s=await browserAction('GET_BROWSER_STATUS');browserState=s;
  $('browser-status').textContent=title(s);
  $('session-card').dataset.tone=s.status==='ERROR'?'error':s.complete?'success':s.passive_armed?'active':'waiting';
  $('browser-mode').textContent=s.passive_armed?'Capturing':onQbo(s)?'QBO page':'No QBO page';
  $('browser-company').textContent=s.tab_realm?(s.tab_company?`${s.tab_company} (${s.tab_realm})`:`${s.tab_realm}${s.passive_armed?' – not configured':''}`):'Not identified';
  $('browser-bank').textContent=s.bank?`${s.bank} · QBO ${s.qbo_bank_account_id}`:s.qbo_bank_account_id?`QBO account ${s.qbo_bank_account_id}`:'Not identified';
  const got=s.observed??0,total=s.declared;
  $('browser-rows').textContent=s.observed==null?'0 of –':`${got} of ${total??'?'}`;
  $('progress-bar').style.width=(total?Math.min(100,Math.round(got/total*100)):0)+'%';
  $('progress-bar').dataset.done=String(!!s.complete);
  $('next-step').textContent=nextStep(s);
  const err=$('browser-error');err.textContent=s.status==='ERROR'?(s.error||'Capture stopped.'):'';err.hidden=s.status!=='ERROR';err.dataset.tone='error';
  $('browser-local').textContent=token?'Paired application session':'Not paired';
  $('browser-time').textContent=s.last_sync?when(s.last_sync):'Not saved';
  $('browser-coverage').textContent=s.complete==null?'Not captured':s.complete?'Complete: every pending row QBO declared was received':'Partial: more pages to load';
  $('browser-seen').textContent=s.seen_responses?.length?s.seen_responses.join('\n\n'):'None yet.';
  $('browser-unrecognized').textContent=s.unrecognized_paths?.length?s.unrecognized_paths.join('\n'):'None';
  // Reload the saved-bank list whenever a new save lands.
  if(token&&s.last_sync&&s.last_sync!==lastSaved){lastSaved=s.last_sync;loadBanks().catch(()=>{});}else renderBanks();
  render();
 }catch(e){message(e.message,true);}
}

// ---- Controls --------------------------------------------------------------------
function render(){
 const paired=!!token,s=browserState,armed=!!s.passive_armed;
 $('pair-card').hidden=paired;
 $('pairing-badge').textContent=paired?'Paired':'Not paired';$('pairing-badge').dataset.paired=String(paired);
 $('pair').disabled=busy||!$('code').value.trim();
 $('check').disabled=busy||!paired;$('disconnect').disabled=busy||!paired;
 $('pending-view').disabled=armed;
 $('passive-start').disabled=busy||!paired||!onQbo(s)||armed||!$('pending-view').checked;
 $('passive-start').lastChild.textContent=armed?'Capturing…':'Start capture';
 $('passive-stop').disabled=busy||!paired||!armed;
 $('passive-retry').disabled=busy||!paired||!s.saved_capture;
}
$('origin').textContent=chrome.runtime.getURL('').replace(/\/$/,'');
$('pair').onclick=()=>task(async()=>{
 const base=backendUrl($('backend').value);
 // The one-time host permission must be requested inside the click.
 if(needsPermission(base)&&!(await chrome.permissions.request({origins:[base+'/*']})))throw Error('Chrome access to '+base+' was not allowed. Pairing needs it to reach your server.');
 const result=await api('/exchange',{code:$('code').value},false);token=result.access_token;$('code').value='';
 await chrome.storage.session.set({pendingToken:token,pendingBackend:base});message('');await loadBanks();
});
$('check').onclick=()=>task(loadBanks);
$('disconnect').onclick=()=>task(async()=>{try{if(token)await api('/disconnect',{});}finally{token='';banks=[];await chrome.storage.session.remove(['pendingToken','pendingBackend']);$('user').textContent='Not paired';renderBanks();}message('Disconnected. Pair again to continue capturing.');});
$('backend').onchange=()=>{token='';banks=[];chrome.storage.session.remove(['pendingToken','pendingBackend']);render();renderBanks();};
$('open-app').onclick=()=>{try{chrome.tabs.create({url:backendUrl($('backend').value)+'/'});}catch(e){message(e.message,true);}};
for(const [id,type] of [['passive-start','PASSIVE_START'],['passive-stop','PASSIVE_STOP'],['passive-retry','SYNC_PASSIVE_NOW']])$(id).onclick=async()=>{
 try{if(type==='PASSIVE_START'&&!$('pending-view').checked)throw Error('Confirm the Pending view first.');$(id).disabled=true;await browserAction(type,{confirmed_pending_view:$('pending-view').checked});message('');}
 catch(e){message(e.message,true);}finally{await browserStatus();}
};
$('pending-view').onchange=render;
$('code').oninput=render;
$('code').onkeydown=event=>{if(event.key==='Enter'&&!$('pair').disabled){event.preventDefault();$('pair').click();}};

browserStatus();setInterval(browserStatus,2000);
const saved=await chrome.storage.session.get(['pendingToken','pendingBackend']);token=saved.pendingToken||'';if(saved.pendingBackend)$('backend').value=saved.pendingBackend;
render();if(token)loadBanks().catch(e=>message(e.message,true));

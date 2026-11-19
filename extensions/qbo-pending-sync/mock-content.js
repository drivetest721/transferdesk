// Runs only on the explicitly named localhost mock path. Never on Intuit pages.
(()=>{
 let timer,last='',force=false;
 function emit(){
  const root=document.querySelector('[data-av-mock="1"]'),source=document.getElementById('av-pending-mock');
  if(!root)return;
  const ready=root.dataset.loading==='false'&&!!source;
  const event={type:'MOCK_BANKING_SNAPSHOT',ready,realm_id:root.dataset.realm||'',qbo_bank_account_id:root.dataset.bank||'',text:ready?source.textContent:'',fail_next:root.dataset.failNext==='true'};
  if(event.text.length>1024*1024){event.ready=false;event.text='';event.error='Mock data exceeds 1 MB';}
  const signature=JSON.stringify(event);if(signature===last&&!force)return;last=signature;force=false;
  chrome.runtime.sendMessage(event).catch(()=>{});
 }
 const observer=new MutationObserver(()=>{clearTimeout(timer);timer=setTimeout(emit,450);});
 observer.observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['data-loading','data-realm','data-bank','data-fail-next']});
 chrome.runtime.onMessage.addListener((message,sender,respond)=>{if(message.type==='COLLECT_MOCK_NOW'){force=true;emit();respond({requested:true});}});
 emit();
})();

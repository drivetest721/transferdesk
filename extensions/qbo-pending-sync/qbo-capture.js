// Extension side of the in-page capture (isolated world). Receives copies of QBO
// responses from qbo-hook.js and passes them to the background worker only while
// the user has started capture for this tab. Replaces the old DevTools observer.
(()=>{
 const queue=[];let handle=null;
 document.addEventListener('av-qbo-response',event=>{
  let r;try{r=JSON.parse(event.detail);}catch{return;}
  if(!r||typeof r.url!=='string')return;
  if(handle)handle(r);else if(queue.length<40)queue.push(r);
 });
 import(chrome.runtime.getURL('page-observer.mjs')).then(({createObserver,realmFromUrl})=>{
  let port;
  const post=message=>{try{port?.postMessage(message);}catch{}};
  const observer=createObserver(post);
  function connect(){
   if(!chrome.runtime?.id)return; // Extension was reloaded: this page copy is orphaned.
   port=chrome.runtime.connect({name:'passive-qbo-page'});
   port.onMessage.addListener(message=>{if(message.type==='CONFIG')observer.config(message);});
   // The worker can restart; reconnecting keeps the pages already collected
   // (the next CONFIG keeps or stops the collector).
   port.onDisconnect.addListener(()=>{port=null;setTimeout(connect,1000);});
   post({type:'HELLO',realm:realmFromUrl(location.href)});
  }
  connect();
  handle=r=>observer.response(r);
  queue.splice(0).forEach(handle);
 }).catch(()=>{});
})();

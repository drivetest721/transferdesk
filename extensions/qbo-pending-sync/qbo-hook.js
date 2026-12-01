// Runs inside the QBO page (MAIN world) so capture works without opening DevTools.
// It copies the For review responses QBO's own page fetches. It never issues,
// changes, delays or replays a request, and never reads headers, cookies or request
// bodies. Only allowlisted banking response bodies leave the page; other banking
// JSON paths are reported by URL only, for diagnostics.
(()=>{
 const BODY=/^\/api\/neo\/v1\/company\/\d{1,40}\/olb\/ng\/(getTransactions|getInitialData)\/?$|^\/ats\/v1\/(?:[A-Za-z0-9_-]+\/)*banking\/(getTransactions|getInitialData)\/?$/;
 const NOTE=/bank|transaction|olb|feed/i,MAX=16*1024*1024,EVENT='av-qbo-response';
 const qboHost=h=>h==='qbo.intuit.com'||h.endsWith('.qbo.intuit.com');
 function classify(raw){
  try{const u=new URL(raw,location.href);if(u.protocol!=='https:'||!qboHost(u.hostname))return null;
   return BODY.test(u.pathname)?{url:u.href,body:true}:NOTE.test(u.pathname)?{url:u.href,body:false}:null;}catch{return null;}
 }
 const send=detail=>document.dispatchEvent(new CustomEvent(EVENT,{detail:JSON.stringify(detail)}));
 // read() is called synchronously (fetch bodies must be cloned before the page reads them).
 function observe(raw,method,status,mime,read){
  const hit=classify(raw);if(!hit)return;
  const base={url:hit.url,method:String(method||'GET').toUpperCase(),status,mime:mime||'',body:null};
  if(!hit.body||status!==200){send(base);return;}
  let pending;try{pending=read();}catch{send({...base,note:'body not readable'});return;}
  Promise.resolve(pending).then(text=>send(typeof text!=='string'?{...base,note:'body not readable'}:text.length>MAX?{...base,note:'too large'}:{...base,body:text}),()=>send({...base,note:'body not readable'}));
 }
 const nativeFetch=window.fetch;
 if(typeof nativeFetch==='function'){
  window.fetch=function(input,init){
   const result=nativeFetch.apply(this,arguments);
   try{
    const method=(init&&init.method)||(typeof Request==='function'&&input instanceof Request?input.method:'GET');
    const requested=typeof input==='string'?input:input&&input.url||String(input);
    result.then(response=>{try{observe(response.url||requested,method,response.status,response.headers.get('content-type'),()=>response.clone().text());}catch{}},()=>{});
   }catch{}
   return result;
  };
 }
 const XHR=window.XMLHttpRequest&&window.XMLHttpRequest.prototype;
 if(XHR){
  const open=XHR.open,sendXhr=XHR.send,meta=new WeakMap();
  XHR.open=function(method,url){meta.set(this,{method,url:String(url)});return open.apply(this,arguments);};
  XHR.send=function(){
   const m=meta.get(this);
   if(m&&classify(m.url))this.addEventListener('loadend',()=>{try{const type=this.responseType;observe(this.responseURL||m.url,m.method,this.status,this.getResponseHeader('content-type'),()=>type===''||type==='text'?this.responseText:type==='json'?JSON.stringify(this.response):null);}catch{}});
   return sendXhr.apply(this,arguments);
  };
 }
})();

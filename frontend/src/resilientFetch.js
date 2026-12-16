// Reads recover from brief interruptions and never hang. Writes are sent exactly
// once: repeating an approval or a QBO posting automatically would be unsafe.
export const READ_TIMEOUT=60000,RETRY_DELAYS=[500,1500];
const retryable=response=>[502,504].includes(response.status)||response.status===503&&response.headers.has('Retry-After');

export async function resilientFetch(url,options={},{fetcher=fetch,wait=ms=>new Promise(done=>setTimeout(done,ms)),timeout=READ_TIMEOUT,delays=RETRY_DELAYS}={}){
 if((options.method||'GET').toUpperCase()!=='GET')return fetcher(url,options);
 for(let attempt=0;;attempt++){
  const controller=new AbortController(),outer=options.signal,cancel=()=>controller.abort();
  if(outer?.aborted)cancel();else outer?.addEventListener('abort',cancel,{once:true});
  let timedOut=false;const timer=setTimeout(()=>{timedOut=true;controller.abort();},timeout);
  try{
   const response=await fetcher(url,{...options,signal:controller.signal});
   if(!retryable(response)||attempt>=delays.length)return response;
  }catch(error){
   if(timedOut){const failure=new Error('This is taking longer than expected. Please try again.');failure.code='timeout';throw failure;}
   if(outer?.aborted||attempt>=delays.length)throw error;
  }finally{clearTimeout(timer);outer?.removeEventListener('abort',cancel);}
  await wait(delays[attempt]);
 }
}

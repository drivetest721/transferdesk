// Check the small reset marker instead of retaining pre-reset results in open tabs.
export function watchDataReset({request,onReset,isVisible=()=>!document.hidden,setTimer=setTimeout,clearTimer=clearTimeout,interval=10000}){
 let stopped=false,timer,baseline;
 async function poll(){
  try{
   if(isVisible()){
    const {reset_at}=await request('/api/data-state');
    if(stopped)return;
    if(baseline!==undefined&&reset_at!==baseline)onReset();
    baseline=reset_at;
   }
  }catch{/* Preserve the screen during a temporary connection failure. */}
  finally{if(!stopped)timer=setTimer(poll,interval);}
 }
 poll();
 return ()=>{stopped=true;clearTimer(timer);};
}

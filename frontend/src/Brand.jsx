import React,{useState} from 'react';
export default function Brand({compact=false}){
 const [source,setSource]=useState(import.meta.env.VITE_BRAND_LOGO||'/branding/logo.png');
 return <span className={'av-brand'+(compact?' compact':'')}><img src={source} onError={()=>{if(source!=='/branding/logo.png')setSource('/branding/logo.png');}} alt="AccuVelocity logo" width="38" height="38"/>{!compact&&<span><b>AccuVelocity</b><small>Bank Reconciliation</small></span>}</span>;
}

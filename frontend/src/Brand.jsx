import React,{useState} from 'react';
export default function Brand({compact=false}){
 const [source,setSource]=useState(import.meta.env.VITE_BRAND_LOGO||'/branding/logo.svg');
 return <span className={'av-brand'+(compact?' compact':'')}><img src={source} onError={()=>{if(source!=='/branding/logo.svg')setSource('/branding/logo.svg');}} alt="AccuVelocity logo" width="38" height="38"/>{!compact&&<span><b>AccuVelocity</b><small>Bank Reconciliation</small></span>}</span>;
}

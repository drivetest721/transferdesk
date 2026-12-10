import React,{useId,useLayoutEffect,useRef,useState} from 'react';
import {InfoButton} from './Tooltips.jsx';
import {fieldHelp} from './help.js';
import {fieldExample} from './fieldExamples.js';
export default function FieldLabel({text}){
 const id=useId(),ref=useRef(null),[required,setRequired]=useState(false);
 useLayoutEffect(()=>{const label=ref.current?.closest('label'),input=label?.querySelector('input:not([type=hidden]):not(.select-validation),textarea,button[role=combobox]'),validation=label?.querySelector('input.select-validation');if(label&&input){if(!input.id)input.id=id;label.htmlFor=input.id;if(input.matches('input:not([type=checkbox]):not([type=radio]),textarea')&&!input.placeholder&&!input.readOnly)input.placeholder=fieldExample(text,input.type);}setRequired(!!(input?.required)||!!(validation?.required));},[id,text]);
 return <span ref={ref} className="field-label"><span>{text}{required&&<span className="required-asterisk" aria-hidden="true"> *</span>}</span><InfoButton label={text} text={fieldHelp[text]||'Information recorded for '+text.toLowerCase()+'.'}/></span>;
}

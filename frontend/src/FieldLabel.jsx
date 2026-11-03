import React,{useId,useLayoutEffect,useRef} from 'react';
import {InfoButton} from './Tooltips.jsx';
import {fieldHelp} from './help.js';
export default function FieldLabel({text}){
 const id=useId(),ref=useRef(null);
 useLayoutEffect(()=>{const label=ref.current?.closest('label'),input=label?.querySelector('input:not([type=hidden]):not(.select-validation),textarea,button[role=combobox]');if(label&&input){if(!input.id)input.id=id;label.htmlFor=input.id;}},[id]);
 return <span ref={ref} className="field-label"><span>{text}</span><InfoButton label={text} text={fieldHelp[text]||'Information recorded for '+text.toLowerCase()+'.'}/></span>;
}

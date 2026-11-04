import ExampleText from './ExampleText.jsx';
import React from 'react';
import './controls.css';

export default function Toggle({title,description,checked,onChange,disabled=false}){
 return <div className="setting-toggle"><div><b>{title}</b>{description&&<small><ExampleText>{description}</ExampleText></small>}</div><button type="button" className="app-toggle" role="switch" aria-label={title} aria-checked={checked} disabled={disabled} onClick={()=>onChange?.(!checked)}><span className="app-toggle-thumb"/></button></div>;
}

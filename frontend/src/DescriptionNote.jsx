import React from 'react';
import FieldLabel from './FieldLabel.jsx';

export default function DescriptionNote({value='',onChange,readOnly=false}){
 value=value||'';
 const words=value.trim().split(/\s+/).filter(Boolean).length;
 return <label className="description-note"><FieldLabel text="Description / notes"/>
  <textarea readOnly={readOnly} rows={5} maxLength={5000} value={value} onChange={e=>onChange(e.target.value)} placeholder="Example: Explain the purpose of this record, who handles it, the accounting workflow and any special instructions the team should follow."/>
  <small>Optional. Space for 50 words or more (up to 5,000 characters). {words} words entered.</small>
 </label>;
}

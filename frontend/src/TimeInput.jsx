import React from 'react';
import CustomSelect from './CustomSelect.jsx';
export default function TimeInput({value,onChange,disabled=false}){
 const [hour,minute]=value.split(':').map(Number),period=hour>=12?'PM':'AM';
 function change(h,m,p){onChange({target:{value:String((Number(h)%12)+(p==='PM'?12:0)).padStart(2,'0')+':'+String(m).padStart(2,'0')}});}
 return <span className="time-input"><CustomSelect disabled={disabled} aria-label="Summary hour" value={hour%12||12} onChange={e=>change(e.target.value,minute,period)}>{Array.from({length:12},(_,i)=><option key={i+1} value={i+1}>{i+1}</option>)}</CustomSelect><CustomSelect disabled={disabled} aria-label="Summary minute" value={minute} onChange={e=>change(hour%12||12,e.target.value,period)}>{Array.from({length:60},(_,i)=><option key={i} value={i}>{String(i).padStart(2,'0')}</option>)}</CustomSelect><CustomSelect disabled={disabled} aria-label="Summary AM or PM" value={period} onChange={e=>change(hour%12||12,minute,e.target.value)}><option>AM</option><option>PM</option></CustomSelect></span>;
}

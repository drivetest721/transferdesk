export function dateOnly(value,format){
 if(!value)return 'Not available';
 const iso=String(value).slice(0,10), parsed=new Date(iso+'T12:00:00Z');
 if(!/^\d{4}-\d{2}-\d{2}$/.test(iso)||!Number.isFinite(parsed.getTime()))return String(value);
 const weekday=parsed.toLocaleDateString('en-US',{timeZone:'UTC',weekday:'short'});
 const [year,month,day]=iso.split('-');
 const label=format==='DD/MM/YYYY'?`${day}/${month}/${year}`:format==='YYYY-MM-DD'?iso:format==='MM/DD/YYYY'?`${month}/${day}/${year}`:parsed.toLocaleDateString('en-GB',{timeZone:'UTC',day:'numeric',month:'short',year:'numeric'});
 return `${label} - ${weekday}`;
}
export function dateTime(value,timezone='Asia/Kolkata'){
 const parsed=new Date(value);
 if(!Number.isFinite(parsed.getTime()))return value?String(value):'Not available';
 const options={timeZone:timezone||'Asia/Kolkata'};
 return `${parsed.toLocaleDateString('en-GB',{...options,day:'numeric',month:'short',year:'numeric'})} - ${parsed.toLocaleDateString('en-US',{...options,weekday:'short'})}, ${parsed.toLocaleTimeString('en-US',{...options,hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true})}`;
}

// Audit values may contain dates nested inside saved metadata.
export function dateValue(value,timezone){
 if(typeof value==='string'){
  if(/^\d{4}-\d{2}-\d{2}$/.test(value))return dateOnly(value);
  if(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value))return dateTime(value,timezone);
 }
 if(Array.isArray(value))return value.map(item=>dateValue(item,timezone));
 if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([key,item])=>[key,dateValue(item,timezone)]));
 return value;
}

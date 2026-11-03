export function dateTime(value,timezone='Asia/Kolkata'){
 return new Date(value).toLocaleString('en-US',{timeZone:timezone||'Asia/Kolkata',year:'numeric',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',hour12:true});
}

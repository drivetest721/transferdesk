// Backends the extension may talk to:
//  - this machine: http://127.0.0.1:8000 / http://localhost:8000 (always granted),
//  - a LAN server over plain HTTP on a private IPv4 address (10.x, 172.16-31.x,
//    192.168.x), any port, e.g. http://192.168.1.50:8000,
//  - any HTTPS origin.
// Non-local origins need a one-time Chrome permission, requested when pairing.
export const LOCAL_BACKENDS=['http://127.0.0.1:8000','http://localhost:8000'];
export function privateIPv4(hostname){
 const parts=hostname.split('.');if(parts.length!==4||!parts.every(p=>/^\d{1,3}$/.test(p)&&Number(p)<=255))return false;
 const [a,b]=parts.map(Number);return a===10||a===192&&b===168||a===172&&b>=16&&b<=31;
}
export function backendUrl(value){
 let url;try{url=new URL(String(value).trim());}catch{throw Error('Enter the backend address, for example http://192.168.1.50:8000');}
 if(url.username||url.password||url.search||url.hash||!['','/'].includes(url.pathname))throw Error('Enter a backend origin without credentials or a path.');
 if(LOCAL_BACKENDS.includes(url.origin))return url.origin;
 if(url.protocol==='https:')return url.origin;
 if(url.protocol==='http:'&&privateIPv4(url.hostname))return url.origin;
 throw Error('Use http://127.0.0.1:8000, a private LAN address such as http://192.168.1.50:8000, or an HTTPS address.');
}
export function needsPermission(origin){return !LOCAL_BACKENDS.includes(origin);}

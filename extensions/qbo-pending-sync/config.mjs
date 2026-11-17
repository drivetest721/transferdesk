// LAN deployment requires an explicit HTTPS URL here AND its exact host permission
// in manifest.json. No wildcard hosts, QBO hosts or arbitrary endpoint input.
export const ALLOWED_BACKENDS=['http://127.0.0.1:8000','http://localhost:8000'];
export function backendUrl(value){
 const url=new URL(value);
 if(url.username||url.password||url.search||url.hash||!['','/'].includes(url.pathname))throw Error('Enter an allowed backend origin without credentials or a path.');
 if(!ALLOWED_BACKENDS.includes(url.origin))throw Error('Backend is not in the extension allowlist.');
 if(url.protocol!=='https:'&&!['127.0.0.1','localhost'].includes(url.hostname))throw Error('LAN connections require HTTPS.');
 return url.origin;
}

export function resolveApiBase(configured,development,location){
 // Vite proxies /api to the backend; production serves it on the same origin.
 return (configured||location.origin).replace(/\/$/,'');
}

export function resolveApiBase(configured,development,location){
 return (configured||(development?`${location.protocol}//${location.hostname.includes(':')?'['+location.hostname.replace(/^\[|\]$/g,'')+']':location.hostname}:8000`:location.origin)).replace(/\/$/,'');
}

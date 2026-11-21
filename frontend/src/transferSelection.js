export function transferSelectionShortcut(event){
 if(!event.ctrlKey||!event.altKey||event.metaKey||event.shiftKey||event.repeat)return null;
 return event.code==='KeyA'?'all-ready':event.code==='KeyX'?'focused-ready':null;
}
export function selectReadyRows(current,readyIds,focusedId=null){
 const allowed=new Set(readyIds);
 if(focusedId){if(!allowed.has(focusedId))return new Set(current);const next=new Set(current);next.has(focusedId)?next.delete(focusedId):next.add(focusedId);return next;}
 return readyIds.length&&readyIds.every(id=>current.has(id))?new Set():new Set(readyIds);
}

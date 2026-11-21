export function keyboardShortcut(event){
 if(!event.ctrlKey||!event.altKey||event.metaKey||event.shiftKey||event.repeat)return null;
 const key=/^(Digit|Numpad)[0-9]$/.test(event.code||'')?event.code.at(-1):event.code==='KeyK'?'k':String(event.key||'').toLowerCase();
 return {'1':'dashboard','2':'import','3':'transfers','4':'activity','5':'settings/profile','6':'notifications','7':'transactions','8':'qbo','9':'changelog','0':'workflow',k:'help'}[key]||null;
}

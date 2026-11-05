import {keyboardShortcut} from './keyboardShortcuts.js';
import React,{useEffect,useState} from 'react';
import ModalCard from './ModalCard.jsx';
import {fieldExample} from './fieldExamples.js';

export default function KeyboardAccess(){
 const [help,setHelp]=useState(false);
 useEffect(()=>{
  function enhance(){
   document.querySelectorAll('input:not([placeholder]):not([type=hidden]):not([type=checkbox]):not([type=radio]):not([readonly]),textarea:not([placeholder]):not([readonly])').forEach(input=>{
    if(input.classList.contains('select-validation'))return;
    const label=input.getAttribute('aria-label')||input.closest('label')?.querySelector('.field-label')?.textContent||input.closest('label')?.textContent||input.name;
    if(label)input.placeholder=fieldExample(label,input.type);
   });
   document.querySelectorAll('main').forEach(main=>{main.id=main.id||'main-content';main.tabIndex=-1;});
   document.querySelectorAll('.table-scroll,.smart-table-scroll').forEach(region=>{region.tabIndex=0;region.setAttribute('aria-label','Scrollable table');});
  }
  enhance();const observer=new MutationObserver(enhance);observer.observe(document.body,{childList:true,subtree:true});
  function keydown(e){
   if(e.defaultPrevented)return;
   const shortcut=keyboardShortcut(e);if(!shortcut)return;
   // The guide itself must not block the shortcuts it describes.
   if(document.querySelector('dialog[open]:not(.keyboard-help-dialog)'))return;
   e.preventDefault();
   if(shortcut==='help'){setHelp(v=>!v);return;}
   setHelp(false);window.location.hash=shortcut;
   requestAnimationFrame(()=>document.querySelector('main')?.focus({preventScroll:true}));
  }
  document.addEventListener('keydown',keydown);return()=>{observer.disconnect();document.removeEventListener('keydown',keydown);};
 },[]);
 return <><a className="skip-link" href="#main-content" onClick={e=>{e.preventDefault();document.querySelector('main')?.focus();}}>Skip to page content</a><button type="button" className="keyboard-help-button" aria-label="Keyboard shortcuts" onClick={()=>setHelp(true)}>Keyboard shortcuts</button>{help&&<ModalCard className="keyboard-help-dialog" title="Keyboard shortcuts" onClose={()=>setHelp(false)}><dl className="keyboard-shortcuts">{[['Tab / Shift + Tab','Move to the next / previous control'],['Enter / Space','Activate a button, toggle or collapsible card'],['Arrow keys / Home / End','Navigate options in a dropdown or calendar'],['Escape','Close the current popup or dropdown'],['Ctrl + Alt + 1 / 2 / 3','Dashboard / Import files / Transfers'],['Ctrl + Alt + 4 / 5 / 6','Activity log / Settings / Notifications'],['Ctrl + Alt + K','Open this keyboard guide']].map(([key,label])=><div key={key}><dt>{key}</dt><dd>{label}</dd></div>)}</dl></ModalCard>}</>;
}

import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import AppIcon from './AppIcon.jsx';
import {focusWithoutScroll} from './popover.js';
import useAnchoredPopover from './useAnchoredPopover.js';

// Compact "..." actions menu for table rows. Renders through a portal so it is never
// clipped by a scrollable table container, and positions itself next to the trigger
// button using the same anchored-popover logic as CustomSelect/DateInput.
export default function RowActionsMenu({label='Row actions',note,items}){
 const trigger=useRef(null),popup=useRef(null);
 const [open,setOpen]=useState(false);
 const position=useAnchoredPopover(open,trigger,popup,{width:200,height:280});
 function close(focus=false){setOpen(false);if(focus)focusWithoutScroll(trigger.current);}
 useEffect(()=>{if(!open)return;function outside(e){if(!trigger.current?.contains(e.target)&&!popup.current?.contains(e.target))close();}document.addEventListener('pointerdown',outside);return()=>document.removeEventListener('pointerdown',outside);},[open]);
 useEffect(()=>{if(!open)return;function onKey(e){if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close(true);}}document.addEventListener('keydown',onKey);return()=>document.removeEventListener('keydown',onKey);},[open]);
 const portal=trigger.current?.closest('[data-popup-root]')||trigger.current?.closest('dialog')||document.body;
 return <span className="row-actions-menu">
  <button ref={trigger} type="button" className="row-actions-trigger" aria-haspopup="menu" aria-expanded={open} aria-label={label} onClick={()=>setOpen(o=>!o)}><AppIcon name="more" size={18}/></button>
  {open&&createPortal(<div ref={popup} role="menu" aria-label={label} className="row-actions-panel" style={position||{position:'fixed',visibility:'hidden'}}>
   {note&&<small className="row-actions-note">{note}</small>}
   {items.filter(Boolean).map(item=><button key={item.key} type="button" role="menuitem" className={'row-actions-item'+(item.danger?' danger':'')} disabled={item.disabled} onClick={()=>{close();item.onClick();}}>{item.label}</button>)}
  </div>,portal)}
 </span>;
}

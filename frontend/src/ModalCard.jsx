import React,{useEffect,useId,useRef} from 'react';

export default function ModalCard({title,children,onClose,busy=false,onSubmit,className='',onKeyDown,closeOnBackdrop=false,headerActions,modal=true}){
 const ref=useRef(null),heading=useId();
 useEffect(()=>{const dialog=ref.current,previous=document.activeElement;modal?dialog.showModal():dialog.show();return()=>{dialog.close();if(previous?.isConnected)previous.focus({preventScroll:true});};},[modal]);
 const Body=onSubmit?'form':'div';
 return <dialog data-modal={String(modal)} ref={ref} className={'modal-card '+className} aria-labelledby={heading} onClick={e=>{if(!closeOnBackdrop||busy||e.target!==e.currentTarget)return;const rect=e.currentTarget.getBoundingClientRect();if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)onClose();}} onKeyDown={e=>{onKeyDown?.(e);if(e.key==='Escape'&&!e.defaultPrevented){e.preventDefault();e.stopPropagation();if(!busy)onClose();}}} onCancel={e=>{e.preventDefault();if(!busy)onClose();}}>
  <header className="modal-card-header"><h2 id={heading}>{title}</h2>{headerActions?<div className="modal-header-actions">{headerActions}<button type="button" className="close" aria-label="Close popup" disabled={busy} onClick={onClose}>×</button></div>:<button type="button" className="close" aria-label="Close popup" disabled={busy} onClick={onClose}>×</button>}</header>
  <Body className="modal-card-body" onSubmit={onSubmit} onKeyDown={onSubmit?e=>{if(e.key==='Enter'&&e.target.tagName==='INPUT'&&!['submit','button'].includes(e.target.type))e.preventDefault();}:undefined}>{children}</Body>
 </dialog>;
}

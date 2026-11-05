import React,{useEffect,useId,useRef} from 'react';

export default function ModalCard({title,children,onClose,busy=false,onSubmit,className='',onKeyDown}){
 const ref=useRef(null),heading=useId();
 useEffect(()=>{const dialog=ref.current,previous=document.activeElement;dialog.showModal();return()=>{dialog.close();if(previous?.isConnected)previous.focus({preventScroll:true});};},[]);
 const Body=onSubmit?'form':'div';
 return <dialog ref={ref} className={'modal-card '+className} aria-labelledby={heading} onKeyDown={e=>{onKeyDown?.(e);if(e.key==='Escape'&&!e.defaultPrevented){e.preventDefault();e.stopPropagation();if(!busy)onClose();}}} onCancel={e=>{e.preventDefault();if(!busy)onClose();}}>
  <header className="modal-card-header"><h2 id={heading}>{title}</h2><button type="button" className="close" aria-label="Close popup" disabled={busy} onClick={onClose}>×</button></header>
  <Body className="modal-card-body" onSubmit={onSubmit}>{children}</Body>
 </dialog>;
}

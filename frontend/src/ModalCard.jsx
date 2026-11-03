import React,{useEffect,useId,useRef} from 'react';

export default function ModalCard({title,children,onClose,busy=false,onSubmit,className=''}){
 const ref=useRef(null),heading=useId();
 useEffect(()=>{const dialog=ref.current;dialog.showModal();return()=>dialog.close();},[]);
 const Body=onSubmit?'form':'div';
 return <dialog ref={ref} className={'modal-card '+className} aria-labelledby={heading} onCancel={e=>{e.preventDefault();if(!busy)onClose();}}>
  <header className="modal-card-header"><h2 id={heading}>{title}</h2><button type="button" className="close" aria-label="Close popup" disabled={busy} onClick={onClose}>×</button></header>
  <Body className="modal-card-body" onSubmit={onSubmit}>{children}</Body>
 </dialog>;
}

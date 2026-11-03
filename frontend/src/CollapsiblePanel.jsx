import React,{useState} from 'react';
export default function CollapsiblePanel({title,subtitle,children,className='',as='div',onSubmit,defaultOpen=true}){
 const [open,setOpen]=useState(defaultOpen);const Body=as;
 return <details className={'panel collapsible-panel '+className} open={open} onToggle={e=>setOpen(e.currentTarget.open)}><summary><div><h2>{title}</h2>{subtitle&&<p>{subtitle}</p>}</div><span className="collapse-arrow" aria-hidden="true">⌄</span></summary><Body className="collapsible-content" onSubmit={onSubmit}>{children}</Body></details>;
}

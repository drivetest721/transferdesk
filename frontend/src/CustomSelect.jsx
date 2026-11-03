import {InfoButton} from './Tooltips.jsx';
import {selectHelp} from './help.js';
import React,{Children,isValidElement,useEffect,useId,useLayoutEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import './controls.css';
import {focusWithoutScroll,revealOption} from './popover.js';
import useAnchoredPopover from './useAnchoredPopover.js';

function text(node){return Children.toArray(node).map(n=>isValidElement(n)?text(n.props.children):String(n)).join('');}
function optionsFrom(children){return Children.toArray(children).flatMap(child=>!isValidElement(child)?[]:child.type==='option'?[{value:String(child.props.value??text(child.props.children)),label:text(child.props.children),disabled:!!child.props.disabled}]:optionsFrom(child.props.children));}

export default function CustomSelect({children,value,defaultValue,onChange,disabled=false,className='',id,name,required=false,'aria-label':ariaLabel,'aria-labelledby':labelledBy,...rest}){
 const generated=useId(),listId=generated+'-options',labelId=generated+'-label';
 const trigger=useRef(null),popup=useRef(null),search=useRef(null),optionViewport=useRef(null),reveal=useRef(false),typed=useRef({value:'',time:0});
 const [fieldLabel,setFieldLabel]=useState('');
 const options=optionsFrom(children),[internal,setInternal]=useState(defaultValue??options[0]?.value??''),[open,setOpen]=useState(false),[query,setQuery]=useState(''),[active,setActive]=useState(-1);
 const position=useAnchoredPopover(open,trigger,popup);
 const current=String(value??internal),selected=options.find(o=>o.value===current),visible=options.filter(o=>o.label.toLowerCase().includes(query.toLowerCase()));
 const enabled=visible.map((o,i)=>o.disabled?-1:i).filter(i=>i>=0);
 function close(focus=false){setOpen(false);setQuery('');if(focus)focusWithoutScroll(trigger.current);}
 function show(){if(disabled)return;setQuery('');reveal.current=true;const selectedIndex=options.findIndex(o=>o.value===current&&!o.disabled);setActive(selectedIndex>=0?selectedIndex:options.findIndex(o=>!o.disabled));setOpen(true);}
 function choose(option){if(!option||option.disabled)return;setInternal(option.value);onChange?.({target:{value:option.value,name},currentTarget:{value:option.value,name}});close(true);}
 function move(step){if(!enabled.length)return;reveal.current=true;const index=enabled.indexOf(active);setActive(enabled[(index+step+enabled.length)%enabled.length]);}
 function keydown(e){
  if(e.key==='Escape'&&open){e.preventDefault();e.stopPropagation();close(true);}
  else if(e.key==='Tab'&&open)close(true);
  else if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();if(!open)show();else move(e.key==='ArrowDown'?1:-1);}
  else if(open&&['Home','End'].includes(e.key)){e.preventDefault();reveal.current=true;setActive(e.key==='Home'?enabled[0]:enabled.at(-1));}
  else if(e.key==='Enter'||e.key===' '&&e.target===trigger.current){e.preventDefault();if(open)choose(visible[active]);else show();}
  else if(!open&&e.key.length===1&&!e.ctrlKey&&!e.metaKey){const now=Date.now();typed.current={value:(now-typed.current.time<700?typed.current.value:'')+e.key.toLowerCase(),time:now};const option=options.find(o=>!o.disabled&&o.label.toLowerCase().startsWith(typed.current.value));if(option){setInternal(option.value);onChange?.({target:{value:option.value,name}});}}
 }
 useEffect(()=>{if(open&&position)focusWithoutScroll(search.current);},[open,!!position]);
 useEffect(()=>{if(!open)return;function outside(e){if(!trigger.current?.contains(e.target)&&!popup.current?.contains(e.target))close();}document.addEventListener('pointerdown',outside);return()=>document.removeEventListener('pointerdown',outside);},[open]);
 useLayoutEffect(()=>{if(open&&position&&reveal.current){revealOption(optionViewport.current,popup.current?.querySelector('[data-active="true"]'));reveal.current=false;}},[open,active,query,!!position]);
 useEffect(()=>{if(disabled)close();},[disabled]);
 useLayoutEffect(()=>{setFieldLabel(trigger.current?.closest('label')?.firstChild?.textContent?.trim()||'');},[]);
 const label=ariaLabel||fieldLabel||'Choose an option';
 const portal=trigger.current?.closest('[data-popup-root]')||trigger.current?.closest('dialog')||document.body;
 return <span className={'custom-select '+className} {...rest}><button ref={trigger} id={id} type="button" className="custom-select-trigger" disabled={disabled} role="combobox" aria-label={ariaLabel||fieldLabel||undefined} aria-labelledby={labelledBy||(!ariaLabel&&!fieldLabel?labelId:undefined)} aria-haspopup="listbox" aria-expanded={open} aria-controls={open?listId:undefined} aria-activedescendant={open&&active>=0&&active<visible.length?`${listId}-${active}`:undefined} onClick={()=>open?close():show()} onKeyDown={keydown}><span id={labelId}>{selected?.label||'Choose an option'}</span><svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20"><path d="m5 7 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"/></svg></button>{!fieldLabel&&<InfoButton label={label} text={selectHelp(label)}/>}{name&&<input type="hidden" name={name} value={current}/>} {required&&<input className="select-validation" aria-hidden="true" tabIndex={-1} required value={current} onChange={()=>{}} onInvalid={e=>{e.preventDefault();show();}}/>}{open&&createPortal(<div ref={popup} className="custom-select-popup" style={position||{position:'fixed',visibility:'hidden'}} onKeyDown={keydown}>{options.length>6&&<div className="custom-select-search"><input ref={search} type="search" aria-label={'Search '+label} placeholder="Search options" value={query} onChange={e=>{const next=e.target.value;setQuery(next);reveal.current=true;setActive(options.filter(o=>o.label.toLowerCase().includes(next.toLowerCase())).findIndex(o=>!o.disabled));}} role="combobox" aria-expanded="true" aria-controls={listId} aria-activedescendant={active>=0&&active<visible.length?`${listId}-${active}`:undefined}/></div>}<div ref={optionViewport} id={listId} className="custom-select-options" role="listbox" aria-label={label}>{visible.map((option,i)=><div key={option.value} id={`${listId}-${i}`} role="option" data-value={option.value} aria-selected={option.value===current} aria-disabled={option.disabled||undefined} data-active={i===active} className="custom-select-option" onPointerMove={()=>{reveal.current=false;setActive(i);}} onPointerDown={e=>e.preventDefault()} onClick={()=>choose(option)}><span>{option.label}</span>{option.value===current&&<svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20"><path d="m4 10 4 4 8-8" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/></svg>}</div>)}{!visible.length&&<p className="custom-select-empty">No options found.</p>}</div></div>,portal)}</span>;
}

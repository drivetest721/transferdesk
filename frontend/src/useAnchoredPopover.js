import {useLayoutEffect,useState} from 'react';
import {popoverPosition} from './popover.js';

export default function useAnchoredPopover(open,anchor,popup,{width=250,height=340}={}){
 const [position,setPosition]=useState(null);
 useLayoutEffect(()=>{
  if(!open){setPosition(null);return;}
  let frame;
  function place(){if(anchor.current)setPosition(popoverPosition(anchor.current.getBoundingClientRect(),{width:document.documentElement.clientWidth,height:window.innerHeight},{width,height}));}
  function schedule(event){if(popup.current?.contains(event.target))return;cancelAnimationFrame(frame);frame=requestAnimationFrame(place);}
  place();window.addEventListener('resize',schedule);window.addEventListener('scroll',schedule,true);
  return()=>{cancelAnimationFrame(frame);window.removeEventListener('resize',schedule);window.removeEventListener('scroll',schedule,true);};
 },[open,anchor,popup,width,height]);
 return position;
}

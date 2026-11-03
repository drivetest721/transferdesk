export function focusWithoutScroll(element){element?.focus({preventScroll:true});}

// Scroll only the menu's own viewport. scrollIntoView also moves table/dialog/page ancestors.
export function revealOption(viewport,option){
 if(!viewport||!option)return;
 const bounds=viewport.getBoundingClientRect(),item=option.getBoundingClientRect();
 const top=bounds.top+viewport.clientTop,bottom=top+viewport.clientHeight;
 if(item.top<top)viewport.scrollTop-=top-item.top;
 else if(item.bottom>bottom)viewport.scrollTop+=item.bottom-bottom;
}

export function popoverPosition(anchor,viewport,{width=250,height=340,gap=6,padding=8}={}){
 const availableWidth=Math.max(0,viewport.width-padding*2),availableHeight=Math.max(0,viewport.height-padding*2);
 const popupWidth=Math.min(Math.max(anchor.width,width),availableWidth);
 const below=Math.max(0,viewport.height-padding-anchor.bottom-gap),above=Math.max(0,anchor.top-gap-padding);
 const up=below<height&&above>below;
 const popupHeight=Math.min(height,availableHeight,up?above:below);
 return {position:'fixed',left:Math.max(padding,Math.min(anchor.left,viewport.width-padding-popupWidth)),
  ...(up?{bottom:Math.max(padding,viewport.height-Math.min(anchor.top,viewport.height-padding)+gap)}:{top:Math.max(padding,Math.min(anchor.bottom+gap,viewport.height-padding-popupHeight))}),
  width:popupWidth,maxHeight:popupHeight};
}

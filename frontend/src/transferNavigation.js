// Use rendered table order so sorting and filters also control arrow navigation.
export function adjacentTransfer(rows, selectedId, step) {
 const index=rows.findIndex(row=>row.dataset.transferId===selectedId);
 return index<0?null:rows[index+step]||null;
}

export function revealTransferRow(element) {
 const viewport=element.closest('.table-scroll');
 element.focus({preventScroll:true});
 if(!viewport)return;
 const row=element.getBoundingClientRect(),box=viewport.getBoundingClientRect();
 if(row.bottom>box.bottom)viewport.scrollTop+=row.bottom-box.bottom;
 else if(row.top<box.top+48)viewport.scrollTop-=box.top+48-row.top;
}

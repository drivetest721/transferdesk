export async function loadAllPages(path,request,{isCurrent=()=>true}={}){
 const split=path.indexOf('?'),base=split<0?path:path.slice(0,split);
 const params=new URLSearchParams(split<0?'':path.slice(split+1));
 const items=[],seen=new Set();let first;
 for(let page=1;;page++){
  if(!isCurrent())return null;
  params.set('page',String(page));
  const result=await request(base+'?'+params);
  if(!isCurrent())return null;
  if(!first){first=result;if(result.snapshot_before)params.set('before',result.snapshot_before);}
  if(!Array.isArray(result.items)||!Number.isInteger(result.total)||result.total<0)throw Error('Invalid paginated response. Refresh to try again.');
  if(result.total!==first.total||!result.items.length&&items.length<first.total)throw Error('Results changed while loading. Refresh to try again.');
  for(const key of ['customer_id','focus_company','run_ids']){
   if(JSON.stringify(result[key])!==JSON.stringify(first[key]))throw Error('Results changed while loading. Refresh to try again.');
  }
  for(const item of result.items){
   if(item.id!=null){if(seen.has(item.id))throw Error('Results changed while loading. Refresh to try again.');seen.add(item.id);}
   items.push(item);
  }
  if(items.length>=first.total)return {...first,items};
 }
}

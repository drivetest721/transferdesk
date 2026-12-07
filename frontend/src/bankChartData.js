// Index once instead of scanning every entry for every bank/month/series.
export function bankMonthValues(entries,banks,months,series){
 const index=new Map();
 for(const entry of entries){
  const month=entry.source.date?.slice(0,7),account=String(entry.source.account||'Unknown');
  if(!month)continue;
  const key=JSON.stringify([month,account]);
  let value=index.get(key);
  if(!value){value={total:0,counts:{}};index.set(key,value);}
  const weight=entry.weight??1;
  value.total+=weight;value.counts[entry.bucket]=(value.counts[entry.bucket]||0)+weight;
 }
 return months.map(({month})=>banks.map(bank=>{
  const value=index.get(JSON.stringify([month,bank.account]));
  return {bank,total:value?.total||0,counts:Object.fromEntries(series.map(([key])=>[key,value?.counts[key]||0]))};
 }));
}

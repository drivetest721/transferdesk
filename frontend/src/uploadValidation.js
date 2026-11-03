export const MAX_FILE_BYTES=30*1024*1024,MAX_BATCH_BYTES=150*1024*1024,MAX_FILES=200;
export function uploadWarnings(incoming,existing=[]){
 const warnings=[];
 for(const file of incoming){
  if(file.name.length>255||file.name.startsWith('.')||/[\\/]/.test(file.name))warnings.push(`${file.name}: use an ordinary filename without directory paths.`);
  if(!/\.(csv|xlsx|xls)$/i.test(file.name))warnings.push(`${file.name}: choose a CSV, XLSX or XLS file.`);
  if(file.size===0)warnings.push(`${file.name}: this file is empty.`);
  if(file.size>MAX_FILE_BYTES)warnings.push(`${file.name}: exceeds the 30 MB per-file limit.`);
 }
 const combined=[...existing,...incoming];
 if(combined.length>MAX_FILES)warnings.push('You can add up to 200 files in one upload.');
 if(combined.reduce((size,file)=>size+file.size,0)>MAX_BATCH_BYTES)warnings.push('These files exceed the 150 MB total limit. Remove some files and try again.');
 return warnings;
}

export const normalizedVersion=value=>[...String(value).split('.'),'0','0'].slice(0,3).join('.');
export const sameVersion=(left,right)=>normalizedVersion(left)===normalizedVersion(right);
export const releaseDisplayVersion=(version,installed)=>sameVersion(version,installed)?installed:version;

export function releaseHistory(markdown){
 const releases=[];let current=null;
 for(const line of markdown.split(/\r?\n/)){
  const match=line.match(/^## Version (\d+(?:\.\d+){0,2})\s*\|\s*(.+)$/);
  if(match){current={version:match[1],date:match[2].trim(),lines:[]};releases.push(current);}
  else if(current)current.lines.push(line);
 }
 return releases.map(({lines,...release})=>({...release,blocks:lines.join('\n').trim().split(/\n\s*\n/).filter(Boolean)})).sort((a,b)=>{
  const left=normalizedVersion(a.version).split('.').map(Number),right=normalizedVersion(b.version).split('.').map(Number);
  for(let i=0;i<3;i++){if(left[i]!==right[i])return right[i]-left[i];}return 0;
 });
}

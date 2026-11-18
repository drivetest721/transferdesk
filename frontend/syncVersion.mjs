import {readFileSync,writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';

export function syncVersion(root=fileURLToPath(new URL('../',import.meta.url))){
 const marker=readFileSync(resolve(root,'VERSION'),'utf8').trim();
 if(!/^\d+(?:\.\d+){0,2}$/.test(marker))throw new Error('VERSION must use major.minor.patch format (major and major.minor are also accepted).');
 const version=[...marker.split('.'),'0','0'].slice(0,3).join('.');
 for(const name of ['frontend/package.json','frontend/package-lock.json','extensions/qbo-pending-sync/manifest.json']){
  const path=resolve(root,name),data=JSON.parse(readFileSync(path,'utf8'));
  const lock=name.endsWith('package-lock.json');
  if(data.version===version&&(!lock||data.packages[''].version===version))continue;
  data.version=version;
  if(lock)data.packages[''].version=version;
  writeFileSync(path,JSON.stringify(data,null,2)+'\n','utf8');
 }
 return version;
}

import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {syncVersion} from '../syncVersion.mjs';

test('one version change synchronizes all package metadata and rejects invalid versions',()=>{
 const root=mkdtempSync(join(tmpdir(),'qbo-version-test-'));
 try{
  const files=['frontend/package.json','frontend/package-lock.json','extensions/qbo-pending-sync/manifest.json'];
  for(const file of files){const path=join(root,file);mkdirSync(dirname(path),{recursive:true});writeFileSync(path,JSON.stringify({version:'1.0.0',packages:{'':{version:'1.0.0'}},name:'preserved'}));}
  writeFileSync(join(root,'VERSION'),'1.2.3\n');
  assert.equal(syncVersion(root),'1.2.3');
  for(const file of files){const data=JSON.parse(readFileSync(join(root,file),'utf8'));assert.equal(data.version,'1.2.3');assert.equal(data.name,'preserved');if(file.includes('lock'))assert.equal(data.packages[''].version,'1.2.3');}
  writeFileSync(join(root,'VERSION'),'invalid');
  assert.throws(()=>syncVersion(root),/major.minor.patch/);
  assert.equal(JSON.parse(readFileSync(join(root,files[0]),'utf8')).version,'1.2.3');
 }finally{rmSync(root,{recursive:true,force:true});}
});

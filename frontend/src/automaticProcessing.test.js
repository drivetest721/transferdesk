import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {pageContext,realmFromUrl,scopeAllows} from '../../extensions/qbo-pending-sync/page-context.mjs';
import {parseFixture} from '../../extensions/qbo-pending-sync/provider.mjs';

test('actual extension background handlers enable automatic matching for passive and mock captures',async()=>{
 const records={pendingToken:'test-token','passive:1':{scopes:[{realm_id:'123',banks:[{qbo_bank_account_id:'567'}]}]}},calls=[];let resetAt='';
 const event={addListener:()=>{}};
 const chrome={
  storage:{session:{get:async key=>Object.fromEntries((Array.isArray(key)?key:[key]).map(name=>[name,records[name]])),set:async values=>Object.assign(records,values),remove:async key=>{for(const name of Array.isArray(key)?key:[key])delete records[name];}},local:{get:async()=>({mockAutoSync:true})}},
  action:{setBadgeText:async()=>{}},
  tabs:{onUpdated:event,onActivated:event,onRemoved:event,get:async()=>({url:'https://qbo.intuit.com/app/banking'})},
  runtime:{onMessage:event,onConnect:event,getURL:()=> 'chrome-extension://test/'},
 };
 class Controller{run(source,options){calls.push({source,options});}}
 const source=await readFile(new URL('../../extensions/qbo-pending-sync/background.mjs',import.meta.url),'utf8');
 const context={chrome,fetch:async()=>({ok:true,json:async()=>({data_reset_at:resetAt})}),backendUrl:value=>value,pageContext,realmFromUrl,scopeAllows,parseFixture,SyncController:Controller};
 vm.runInNewContext(source.replace(/^import[^\r\n]*;\r?\n/gm,'')+'\nglobalThis.handlers={snapshot,syncPassive};',context);
 await context.handlers.syncPassive(1,{realm_id:'123',qbo_bank_account_id:'567',text:'{}'});
 await context.handlers.snapshot({ready:true,text:'{}'}, {tab:{id:2,url:'http://localhost:8012/__qbo_mock__/'},frameId:0});
 assert.equal(calls.length,2);
 assert.ok(calls.every(call=>call.options.autoMatch===true));
 resetAt='2026-12-10T09:00:00+00:00';
 await assert.rejects(context.handlers.syncPassive(1,{realm_id:'123',qbo_bank_account_id:'567',text:'{}'}),/reset/);
 assert.equal(calls.length,2);
 assert.equal(records['passive:1'],undefined);
});

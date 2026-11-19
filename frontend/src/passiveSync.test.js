import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {PassivePages,PassiveBrowserProvider,responseKind} from '../../extensions/qbo-pending-sync/passive-provider.mjs';
const scope={realm_id:'123456789',qbo_bank_account_id:'567',company_id:'a'.repeat(32),currency:'USD'};
const url='https://qbo.intuit.com/ats/v1/banking/getTransactions';
const row=id=>({id,qboAccountId:'567',olbTxnDate:'2026-06-10',amount:'-10.00',origDescription:'Transfer',assessmentStatus:'NEEDS_REVIEW',txnPostStatus:'PENDING',ruleName:'Suggested rule'});
const page=(offset,ids,total=3)=>JSON.stringify({realmId:scope.realm_id,qboAccountId:'567',offset,totalTransactionsCount:total,transactions:ids.map(row)});

test('passive collection accumulates human-loaded pages and verifies contiguous unique coverage',()=>{
 const capture=new PassivePages(scope);let value=capture.accept(page(0,['a','b']),url);
 assert(!value.complete);assert.equal(JSON.parse(value.text).transactions.length,2);
 value=capture.accept(page(2,['c']),url);assert(value.complete);
 assert.deepEqual(JSON.parse(value.text).transactions.map(r=>r.id),['a','b','c']);
 assert.equal(capture.accept(page(0,['a','b']),url).complete,false); // Refresh starts a new sweep.
});

test('realm/bank ambiguity, gaps, mismatched totals and duplicated IDs do not declare complete',()=>{
 assert.throws(()=>new PassivePages(scope).accept(page(0,['a']).replace(scope.realm_id,'999'),url),/Realm/);
 assert.throws(()=>new PassivePages(scope).accept(page(0,['a']).replaceAll('\"567\"','\"568\"'),url),/bank/);
 const absent=JSON.parse(page(0,['a']));delete absent.realmId;assert.throws(()=>new PassivePages(scope).accept(JSON.stringify(absent),url),/Realm/);
 assert.equal(new PassivePages(scope).accept(page(1,['b','c']),url).complete,false);
 const duplicate=new PassivePages(scope);duplicate.accept(page(0,['a']),url);assert.throws(()=>duplicate.accept(page(1,['a']),url),/repeated/);
 const changed=new PassivePages(scope);changed.accept(page(0,['a','b']),url);assert(!changed.accept(page(2,['c'],4),url).complete);
 assert.throws(()=>new PassivePages(scope).accept(page(0,['a'],2001),url),/limit/);
});

test('passive capture blocks secrets, posted rows, unrelated URLs and filtered completeness',()=>{
 for(const wrong of ['https://qbo.intuit.com.evil.invalid/ats/v1/banking/getTransactions','https://evil.invalid/ats/v1/banking/getTransactions','https://qbo.intuit.com/oauth/token'])assert.equal(responseKind(wrong),null);
 const secret=JSON.parse(page(0,['a'],1));secret.authorization='never-read-this';assert.throws(()=>new PassivePages(scope).accept(JSON.stringify(secret),url),/authentication/);
 const posted=JSON.parse(page(0,['a'],1));posted.transactions[0].txnPostStatus='POSTED';assert.throws(()=>new PassivePages(scope).accept(JSON.stringify(posted),url),/non-pending/);
 assert(!new PassivePages(scope).accept(page(0,['a'],1),url+'?searchText=filtered').complete);
});

test('passive provider preserves signed observations and requires observed or mapped currency',async()=>{
 const value=new PassivePages(scope).accept(page(0,['a'],1),url);
 const result=await new PassiveBrowserProvider().collect_pending(value.text,scope);
 assert.equal(result.capture_method,'PASSIVE_QBO_BROWSER');assert(result.pending_view_confirmed);
 assert.equal(result.rows[0].amount,'-10.00');assert.equal(result.rows[0].currency,'USD');assert.equal(result.rows[0].rule_name,'Suggested rule');
 await assert.rejects(new PassiveBrowserProvider().collect_pending(value.text,{...scope,currency:''}),/Currency/);
});

test('DevTools observer reads only allowlisted finished bodies, without headers, request bodies or requests',async()=>{
 const originalChrome=globalThis.chrome,originalFetch=globalThis.fetch;let finished,config;const sent=[];
 globalThis.fetch=()=>{throw Error('The passive observer must not issue HTTP requests');};
 globalThis.chrome={runtime:{lastError:null,connect:()=>({onMessage:{addListener:fn=>{config=fn;}},onDisconnect:{addListener:()=>{}},postMessage:message=>sent.push(message)})},devtools:{inspectedWindow:{tabId:1},network:{onNavigated:{addListener:()=>{}},onRequestFinished:{addListener:fn=>{finished=fn;}}}}};
 try{
  await import('../../extensions/qbo-pending-sync/devtools.mjs?passive-test');config({type:'CONFIG',enabled:true,scope});
  const request=new Proxy({url,method:'POST'},{get(target,key){if(['headers','cookies','postData'].includes(key))throw Error('Credential/request data was accessed');return target[key];}});
  finished({request,response:{status:200,content:{mimeType:'application/json',size:500}},getContent:callback=>callback(page(0,['a'],1),'')});
  assert.equal(sent.at(-1).type,'CAPTURE');assert(sent.at(-1).event.complete);
  finished({request:{url:'https://qbo.intuit.com/oauth/token',method:'POST'},getContent:()=>{throw Error('Unrelated body read');}});
  const manifest=JSON.parse(fs.readFileSync(new URL('../../extensions/qbo-pending-sync/manifest.json',import.meta.url)));
  assert.equal(manifest.devtools_page,'devtools.html');assert(!manifest.permissions.includes('debugger'));assert(!manifest.permissions.includes('cookies'));
 }finally{globalThis.chrome=originalChrome;globalThis.fetch=originalFetch;}
});

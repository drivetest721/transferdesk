import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {SyncController} from '../../extensions/qbo-pending-sync/sync-controller.mjs';
import {MockBrowserProvider,FutureAuthorizedQBOProvider,FixtureProvider} from '../../extensions/qbo-pending-sync/provider.mjs';
import {pageContext,selectMapping} from '../../extensions/qbo-pending-sync/page-context.mjs';

const company='a'.repeat(32),other='b'.repeat(32);
const mappings=[{company_id:company,company:'QA A',customer_id:'qa',realm_id:'realm-a',qbo_bank_account_id:'567',bank:'Checking',complete:false},{company_id:other,company:'QA B',customer_id:'qa',realm_id:'realm-b',qbo_bank_account_id:'567',bank:'Other checking',complete:false},{company_id:company,company:'QA A',customer_id:'qa',realm_id:'realm-a',qbo_bank_account_id:'568',bank:'Savings',complete:false}];
const source=(overrides={})=>({realmId:'realm-a',qboAccountId:'567',totalTransactionsCount:1,transactions:[{id:'pending-1',olbTxnId:'olb-1',olbTxnDate:'2026-06-10T23:30:00-05:00',olbTxnCreateDate:'2026-06-11T08:30:00Z',qboAccountId:'567',olbAccountId:'olb-bank',origDescription:'Transfer to xxx0143',description:'Display description',amount:'-15000.00',openBalance:'0.00',currency:'USD',transfer:true,creditCardPayment:false,addAsQboTxn:{txnFdmName:'Transfer',details:[{categoryId:'42',description:'Suggested category'}]},categorySource:'Rule',ruleId:'r1',ruleName:'Suggestion',suggestionConfidence:'ReadyToGo',linkedTxns:[{Id:'book-1'}],matchTransactionsMap:{'book-1':['detail-1']},assessmentStatus:'NEEDS_REVIEW',txnPostStatus:'PENDING',txnPostStatusExplanation:'Suggested only',enrichmentStatus:'COMPLETE'}],...overrides});
const event=(value=source())=>({url:'http://localhost:8012/__qbo_mock__/',ready:true,realm_id:value.realmId,qbo_bank_account_id:value.qboAccountId,text:JSON.stringify(value)});
function harness(){const records={},calls=[],states=[];let time=1000,fail=false;const api=async(path,body)=>{calls.push({path,body});if(path==='/status')return {mock_browser_enabled:true,items:mappings};if(path==='/import'){if(fail){fail=false;throw Error('Transport failed');}return {inserted:1,updated:0,unchanged:0,observed:body.rows.length,declared:body.declared_total,complete:body.rows.length===body.declared_total&&!body.has_more&&!body.page_start&&!body.pagination_gaps,rejected:0};}if(path==='/match')return {run_id:'qa-run',reused:false};throw Error('Unexpected endpoint');};
 const dependencies={api,read:async key=>structuredClone(records[key]),write:async(key,value)=>{records[key]=structuredClone(value);},notify:value=>states.push(value),clock:()=>time};
 return {controller:new SyncController(dependencies),dependencies,calls,states,records,advance:()=>{time+=61000;},fail:()=>{fail=true;}};}

test('actual-shaped observations preserve dates, signed amounts and suggested metadata',async()=>{
 const result=await new MockBrowserProvider().collect_pending(JSON.stringify(source()),mappings[0]);
 const row=result.rows[0];assert.equal(result.capture_method,'MOCK_BROWSER');assert.equal(row.txn_date,'2026-06-10');assert.equal(row.olb_txn_date,'2026-06-10T23:30:00-05:00');assert.equal(row.olb_txn_create_date,'2026-06-11T08:30:00Z');assert.equal(row.amount,'-15000.00');assert.equal(row.open_balance,'0.00');assert.equal(row.display_description,'Display description');assert(row.transfer_flag);assert.equal(row.add_as_qbo_txn.details[0].categoryId,'42');assert.deepEqual(row.linked_txns,['book-1']);assert.deepEqual(row.match_transactions_map,{'book-1':['detail-1']});assert.equal(row.txn_post_status,'PENDING');assert.equal(row.assessment_status,'NEEDS_REVIEW');assert.equal(row.enrichment_status,'COMPLETE');
});

test('opening a ready mock page imports observations and starts the existing matching endpoint',async()=>{
 const h=harness();await h.controller.run(event());assert.equal(h.calls.filter(c=>c.path==='/import').length,1);assert.equal(h.calls.find(c=>c.path==='/match').body.company_id,company);assert.equal(h.calls.find(c=>c.path==='/match').body.automatic,true);assert.equal(h.states.at(-1).status,'SYNCED');assert.equal(h.states.at(-1).mode,'mock');
});

test('loading waits, refreshes coalesce, and later refreshes can update freshness',async()=>{
 const h=harness();await h.controller.run({...event(),ready:false});assert.equal(h.calls.length,0);assert.equal(h.states.at(-1).status,'WAITING FOR DATA');await h.controller.run(event());await h.controller.run(event());assert.equal(h.calls.filter(c=>c.path==='/import').length,1);assert(h.states.at(-1).duplicate_capture_prevented);h.advance();await h.controller.run(event());assert.equal(h.calls.filter(c=>c.path==='/import').length,2);
});

test('a server reset invalidates the extension cache and resaves unchanged source rows',async()=>{
 const h=harness();let epoch='';const original=h.dependencies.api;
 h.controller.api=async(path,body)=>{const result=await original(path,body);return path==='/status'?{...result,data_reset_at:epoch}:result;};
 await h.controller.run(event());await h.controller.run(event());
 assert.equal(h.calls.filter(call=>call.path==='/import').length,1);
 epoch='2026-12-08T05:39:21+00:00';await h.controller.run(event());
 assert.equal(h.calls.filter(call=>call.path==='/import').length,2);
 assert.equal(h.calls.filter(call=>call.path==='/match').length,2);
});

test('automatic processing does not restart queued, running or completed captures',async()=>{
 for(const status of ['queued','running','completed']){
  const h=harness(),original=h.dependencies.api;
  h.controller.api=async(path,body)=>{const result=await original(path,body);return path==='/status'?{...result,processing_states:{[company]:{status,run_id:'saved'}}}:result;};
  await h.controller.run(event());
  assert.equal(h.calls.filter(call=>call.path==='/import').length,1);
  assert.equal(h.calls.filter(call=>call.path==='/match').length,0);
 }
});

test('same bank ID in different realms and switching banks select exact mappings',async()=>{
 const h=harness();const b=source({realmId:'realm-b'});await h.controller.run(event(b));assert.equal(h.calls.find(c=>c.path==='/import').body.company_id,other);
 const savings=source({qboAccountId:'568'});savings.transactions[0].qboAccountId='568';await h.controller.run(event(savings));assert.equal(h.calls.filter(c=>c.path==='/import').at(-1).body.qbo_bank_account_id,'568');assert.throws(()=>selectMapping(mappings,'missing','567'));assert.throws(()=>selectMapping([...mappings,mappings[0]],'realm-a','567'));
});

test('partial pages remain saved and wait for manual processing or complete coverage',async()=>{
 for(const extra of [{totalTransactionsCount:559},{offset:1},{hasMore:true},{paginationGaps:true}]){const h=harness();await h.controller.run(event(source(extra)));assert.equal(h.states.at(-1).status,'PARTIAL');const match=h.calls.find(c=>c.path==='/match');assert.equal(match,undefined);}
});

test('duplicate IDs stop import, while equal amounts with distinct IDs survive',async()=>{
 const duplicate=source();duplicate.transactions.push({...duplicate.transactions[0]});duplicate.totalTransactionsCount=2;const h=harness();await assert.rejects(h.controller.run(event(duplicate)),/distinct source ID/);assert(!h.calls.some(c=>c.path==='/import'));
 duplicate.transactions[1].id='pending-2';await h.controller.run(event(duplicate));assert.equal(h.calls.find(c=>c.path==='/import').body.rows.length,2);
});

test('failed retries preserve batch identity across service worker recreation',async()=>{
 const h=harness();h.fail();await assert.rejects(h.controller.run(event()),/Transport failed/);const first=h.calls.find(c=>c.path==='/import').body.batch_id;const restarted=new SyncController(h.dependencies);await restarted.run(event(),{manual:true});assert.equal(h.calls.filter(c=>c.path==='/import').at(-1).body.batch_id,first);assert.equal(h.states.at(-1).status,'SYNCED');
});

test('retry metadata reconstructs an identical batch when source row order changes',async()=>{
 const h=harness(),value=source();value.transactions.push({...value.transactions[0],id:'pending-2'});value.totalTransactionsCount=2;
 h.fail();await assert.rejects(h.controller.run(event(value)));
 const original=h.calls.find(c=>c.path==='/import').body;
 assert(Object.values(h.records).every(record=>!record.pending?.rows));
 value.transactions.reverse();value.capturedAt=new Date().toISOString();
 await new SyncController(h.dependencies).run(event(value),{manual:true});
 assert.deepEqual(h.calls.filter(c=>c.path==='/import').at(-1).body,original);
});

test('concurrent captures serialize; changed suggestion metadata is not skipped',async()=>{
 const h=harness();await Promise.all([h.controller.run(event()),h.controller.run(event())]);assert.equal(h.calls.filter(c=>c.path==='/import').length,1);const changed=source();changed.transactions[0].ruleName='Changed';await h.controller.run(event(changed));assert.equal(h.calls.filter(c=>c.path==='/import').length,2);
});

test('live provider is disabled and QBO detection never collects page data',async()=>{
 assert.deepEqual(pageContext('https://qbo.intuit.com/app/banking'),{mode:'live-disabled',banking:true});assert.equal(pageContext('https://qbo.intuit.com.evil.invalid/app/banking').mode,'none');assert.equal(pageContext('http://localhost:8012/another/page').mode,'none');assert.equal(pageContext('http://localhost:8012/__qbo_mock__/').mode,'mock');
 const h=harness();await assert.rejects(h.controller.run({...event(),url:'https://qbo.intuit.com/app/banking'}),/NOT AUTHORIZED/);assert.equal(h.calls.length,0);assert.throws(()=>new FutureAuthorizedQBOProvider().collect_pending());
 const manifest=JSON.parse(fs.readFileSync(new URL('../../extensions/qbo-pending-sync/manifest.json',import.meta.url)));assert.deepEqual(manifest.permissions,['storage','tabs']);assert(!manifest.host_permissions.some(h=>h.includes('intuit')));for(const s of manifest.content_scripts)assert(s.matches.every(p=>p.includes('/__qbo_mock__/'))||s.matches.every(p=>/^https:\/\/(\*\.)?qbo\.intuit\.com\/\*$/.test(p))&&['qbo-hook.js','qbo-capture.js'].includes(s.js.join()));
});

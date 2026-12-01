import {test} from 'node:test';
import assert from 'node:assert/strict';
import {FixtureProvider,parseFixture,createProvider} from '../../extensions/qbo-pending-sync/provider.mjs';
import {backendUrl} from '../../extensions/qbo-pending-sync/config.mjs';
const context={company_id:'a'.repeat(32),realm_id:'fixture-a',qbo_bank_account_id:'567'};
const sample=()=>({realmId:'fixture-a',accountId:'567',totalTransactionsCount:559,transactions:[{id:'9448:ofx',txnDate:'2026-06-10',amount:.96,currency:'USD',origDescription:'Synthetic interest',acceptType:'ADD',categorySource:'Rule',suggestionConfidence:'ReadyToGo',assessmentStatus:'NEEDS_REVIEW'},{id:'9449:ofx',txnDate:'2026-06-10',amount:44.33,currency:'USD',origDescription:'Synthetic interest',acceptType:'ADD'}]});
test('fixture provider preserves signs, IDs and unposted rule suggestions; coverage stays partial',async()=>{
 const provider=new FixtureProvider(),value=sample();value.transactions.push({id:'9450:ofx',date:'2026-06-10',amount:-320.69,currency:'USD',description:'Synthetic purchase'});
 const result=await provider.collect_pending(JSON.stringify(value),context);
 assert.equal(result.rows.length,3);assert.equal(result.declared_total,559);assert.equal(result.rows[2].amount,'-320.69');assert.equal(result.rows[0].assessment_status,'NEEDS_REVIEW');assert.equal(result.rows[0].accept_type,'ADD');assert.notEqual(result.rows[0].source_pending_id,result.rows[1].source_pending_id);assert.equal(result.source_file_digest.length,64);
});
test('fixture metadata uses only selected bank and rejects cross-bank or realm rows',async()=>{
 const provider=new FixtureProvider(),value=sample();delete value.totalTransactionsCount;
 const metadata={accounts:[{id:'564',numTxnToReview:434},{id:'567',numTxnToReview:559}]};
 assert.equal((await provider.collect_pending(JSON.stringify(value),context,JSON.stringify(metadata))).declared_total,559);
 await assert.rejects(provider.collect_pending(JSON.stringify({...value,realmId:'other'}),context));
 value.transactions[0].accountId='564';await assert.rejects(provider.collect_pending(JSON.stringify(value),context));
});
test('untrusted source JSON, wrong URLs, duplicate IDs and live provider fail closed',async()=>{
 assert.throws(()=>parseFixture('{oops'));assert.throws(()=>parseFixture(JSON.stringify({nested:{csrfToken:'never-send'}})));assert.throws(()=>parseFixture(' '.repeat(16*1024*1024+1)));
 assert.throws(()=>backendUrl('http://8.8.8.8:8012'));assert.throws(()=>backendUrl('http://example.com'));assert.equal(backendUrl('http://192.168.1.50:8012'),'http://192.168.1.50:8012');assert.equal(backendUrl('http://10.0.0.7:9000/'),'http://10.0.0.7:9000');assert.throws(()=>backendUrl('http://172.32.0.1:8012'));assert.throws(()=>backendUrl('http://localhost:8012@evil.invalid'));assert.throws(()=>backendUrl('http://localhost:8012/?token=secret'));assert.equal(backendUrl('http://127.0.0.1:8012/'),'http://127.0.0.1:8012');assert.throws(()=>createProvider('live'));
 const value=sample();value.transactions[1].id=value.transactions[0].id;await assert.rejects(new FixtureProvider().collect_pending(JSON.stringify(value),context));
});

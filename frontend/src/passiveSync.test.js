import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {PassivePages,PassiveBrowserProvider,responseKind,unrecognizedBankingPath} from '../../extensions/qbo-pending-sync/passive-provider.mjs';
import {realmFromUrl,scopeAllows} from '../../extensions/qbo-pending-sync/page-context.mjs';
// Two companies; the same QBO account ID (567) exists in both and must stay separate.
const scopes=[{realm_id:'123456789',company:'A',company_id:'a'.repeat(32),banks:[{qbo_bank_account_id:'567',currency:'USD'},{qbo_bank_account_id:'568',currency:'USD'}]},
 {realm_id:'987654321',company:'B',company_id:'b'.repeat(32),banks:[{qbo_bank_account_id:'567',currency:'USD'}]}];
const scope={realm_id:'123456789',qbo_bank_account_id:'567',company_id:'a'.repeat(32),currency:'USD'};
const url='https://qbo.intuit.com/ats/v1/banking/getTransactions';
const row=(id,bank='567')=>({id,qboAccountId:bank,olbTxnDate:'2026-06-10',amount:'-10.00',origDescription:'Transfer',assessmentStatus:'NEEDS_REVIEW',txnPostStatus:'PENDING',ruleName:'Suggested rule'});
const page=(offset,ids,total=3,{realm='123456789',bank='567'}={})=>JSON.stringify({...(realm?{realmId:realm}:{}),qboAccountId:bank,offset,totalTransactionsCount:total,transactions:ids.map(id=>row(id,bank))});

test('passive collection accumulates pages by QBO pending ID until the declared total is reached',()=>{
 const capture=new PassivePages(scopes);let value=capture.accept(page(0,['a','b']),url);
 assert(!value.complete);assert.equal(JSON.parse(value.text).transactions.length,2);
 value=capture.accept(page(2,['c']),url);assert(value.complete);
 assert.deepEqual(JSON.parse(value.text).transactions.map(r=>r.id),['a','b','c']);
 assert(capture.accept(page(0,['a','b']),url).complete); // Refresh or scrolling back re-sends known IDs.
 assert(!capture.accept(page(0,['a','b'],4),url).complete); // A changed total starts over.
});

test('every configured company and bank is captured in its own sweep, including repeated QBO account IDs',()=>{
 const capture=new PassivePages(scopes);
 const a=capture.accept(page(0,['a1'],1),url),a2=capture.accept(page(0,['a2'],1,{bank:'568'}),url),b=capture.accept(page(0,['b1'],1,{realm:'987654321'}),url);
 assert.deepEqual([a,a2,b].map(v=>[v.realm_id,v.qbo_bank_account_id,v.complete]),[['123456789','567',true],['123456789','568',true],['987654321','567',true]]);
 assert.throws(()=>capture.accept(page(0,['x'],1,{realm:'987654321',bank:'568'}),url),/not mapped/);
 assert.throws(()=>capture.accept(page(0,['x'],1,{realm:'555'}),url),/not configured/);
});

test('the company comes from the response or from the tab switchCompany URL, never a guess',()=>{
 assert.equal(realmFromUrl('https://qbo.intuit.com/app/switchCompany?companyId=9341458768594076'),'9341458768594076');
 assert.equal(realmFromUrl('https://qbo.intuit.com.evil.invalid/app/switchCompany?companyId=1'),null);
 assert.equal(realmFromUrl('https://qbo.intuit.com/app/banking'),null);
 const noRealm=page(0,['a'],1,{realm:null});
 assert.throws(()=>new PassivePages(scopes).accept(noRealm,url),/could not be identified/);
 assert.equal(new PassivePages(scopes).accept(noRealm,url,{tabRealm:'987654321'}).realm_id,'987654321');
 assert.throws(()=>new PassivePages(scopes).accept(page(0,['a'],1),url,{tabRealm:'987654321'}),/belongs to company 123456789/);
 assert(scopeAllows(scopes,'987654321','567')&&!scopeAllows(scopes,'987654321','568'));
});

test('ambiguity, gaps, mismatched totals and duplicated IDs do not declare complete',()=>{
 const mixed=JSON.parse(page(0,['a','b'],2));mixed.transactions[1].qboAccountId='568';delete mixed.qboAccountId;
 assert.throws(()=>new PassivePages(scopes).accept(JSON.stringify(mixed),url),/mixes/);
 assert.equal(new PassivePages(scopes).accept(page(1,['b','c']),url).complete,false);
 assert.throws(()=>new PassivePages(scopes).accept(page(0,['a','a'],3),url),/repeats a pending identifier/);
 const extra=new PassivePages(scopes);extra.accept(page(0,['a','b'],3),url);assert.throws(()=>extra.accept(page(2,['c','d'],3),url),/declares 3/);
 const changed=new PassivePages(scopes);changed.accept(page(0,['a','b']),url);assert(!changed.accept(page(2,['c'],4),url).complete);
 assert.throws(()=>new PassivePages(scopes).accept(page(0,['a'],2001),url),/limit/);
 const shape=JSON.parse(page(0,['a'],1));delete shape.totalTransactionsCount;
 assert.throws(()=>new PassivePages(scopes).accept(JSON.stringify(shape),url),/Top-level keys: realmId, qboAccountId, offset, transactions/);
});

test('passive capture blocks secrets, posted rows, unrelated URLs and filtered completeness',()=>{
 for(const wrong of ['https://qbo.intuit.com.evil.invalid/ats/v1/banking/getTransactions','https://evil.invalid/ats/v1/banking/getTransactions','https://qbo.intuit.com/oauth/token'])assert.equal(responseKind(wrong),null);
 assert.equal(unrecognizedBankingPath('https://qbo.intuit.com/api/neo/v1/olb/feed?secret=1'),'/api/neo/v1/olb/feed');
 assert.equal(unrecognizedBankingPath(url),null);
 const secret=JSON.parse(page(0,['a'],1));secret.authorization='never-read-this';assert.throws(()=>new PassivePages(scopes).accept(JSON.stringify(secret),url),/authentication/);
 const posted=JSON.parse(page(0,['a'],1));posted.transactions[0].txnPostStatus='POSTED';assert.throws(()=>new PassivePages(scopes).accept(JSON.stringify(posted),url),/non-pending/);
 assert(!new PassivePages(scopes).accept(page(0,['a'],1),url+'?searchText=filtered').complete);
});

test('passive provider preserves signed observations and requires observed or mapped currency',async()=>{
 const value=new PassivePages(scopes).accept(page(0,['a'],1),url);
 const result=await new PassiveBrowserProvider().collect_pending(value.text,scope);
 assert.equal(result.capture_method,'PASSIVE_QBO_BROWSER');assert(result.pending_view_confirmed);
 assert.equal(result.rows[0].amount,'-10.00');assert.equal(result.rows[0].currency,'USD');assert.equal(result.rows[0].rule_name,'Suggested rule');
 await assert.rejects(new PassiveBrowserProvider().collect_pending(value.text,{...scope,currency:''}),/Currency/);
});

test('actual QBO For review rows (structured statuses, timestamps, rule fields) are normalized',async()=>{
 const actual={id:'3501:ofx',origDescription:'American Express Credit Card',olbTxnDate:'2026-08-30T17:00:00-07:00',qboAccountId:'567',acceptType:'ADD',creditCardPayment:false,transfer:false,amount:-454.33,openBalance:-454.33,olbTxnId:'3501',description:'American Express',
  addAsQboTxn:{nameId:'5',txnFdmName:'Purchase',currencyType:{isoCode:'USD',displayName:'United States Dollar',symbol:'$'},details:[{categoryId:'141',billable:false}]},
  suggestionConfidence:'ReadyToGo',linkedTxns:[],categorySource:'Rule',payeeSource:'Rule',
  assessmentStatus:[{key:'completeness_confidence',status:'pass',value:'Category prediction is confident'},{key:'sufficient_history',status:'fail',value:'Need 2 similar past transactions'}],
  ruleId:'28',ruleName:'American Express OUT',matchTransactionsMap:{},olbAccountId:7,olbTxnCreateDate:'2026-11-25T16:00:00-08:00',txnPostStatus:'NEEDS_REVIEW',enrichmentStatus:{matching:'COMPLETE',payee:'COMPLETE',categorization:'COMPLETE'}};
 const value=new PassivePages(scopes).accept(JSON.stringify({realmId:'123456789',totalTransactionsCount:1,transactions:[actual]}),url);
 const [r]=(await new PassiveBrowserProvider().collect_pending(value.text,{...scope,currency:''})).rows;
 assert.equal(r.txn_date,'2026-08-30');assert.equal(r.amount,'-454.33');assert.equal(r.currency,'USD');assert.equal(r.category_id,'141');
 assert.equal(r.rule_id,'28');assert.equal(r.category_source,'Rule');assert.equal(r.assessment_status[1].status,'fail');assert.equal(r.enrichment_status.matching,'COMPLETE');
});

test('page observer captures only after Start capture, and saves pages already loaded',async()=>{
 const originalFetch=globalThis.fetch;globalThis.fetch=()=>{throw Error('The page observer must not issue HTTP requests');};
 try{
  const {createObserver}=await import('../../extensions/qbo-pending-sync/page-observer.mjs');
  const sent=[],observer=createObserver(m=>sent.push(m));
  const json='application/json';
  observer.response({url:'https://qbo.intuit.com/app/switchCompany?companyId=123456789',method:'GET',status:200,mime:'text/html',body:null});
  assert.deepEqual(sent.at(-1),{type:'REALM',realm:'123456789'});
  observer.response({url,method:'POST',status:200,mime:json,body:page(0,['a','b'])});
  observer.response({url:'https://qbo.intuit.com/api/neo/v1/company/1/olb/ng/getBankFeedSettings',method:'GET',status:200,mime:json,body:null});
  assert(!sent.some(m=>m.type==='CAPTURE'||m.type==='UNRECOGNIZED'),'nothing is sent before capture starts');
  observer.config({type:'CONFIG',enabled:true,scopes,tab_realm:'123456789'});
  assert.equal(sent.at(-1).type,'CAPTURE');assert(!sent.at(-1).event.complete);assert.equal(sent.at(-1).event.acquisition,'page-response');
  observer.response({url,method:'POST',status:200,mime:json,body:page(2,['c'])});
  assert(sent.at(-1).event.complete);
  observer.response({url,method:'POST',status:200,mime:json,body:null,note:'too large'});
  assert.equal(sent.at(-1).type,'CAPTURE_ERROR');
  observer.config({type:'CONFIG',enabled:false});const before=sent.length;
  observer.response({url,method:'POST',status:200,mime:json,body:page(0,['a'])});
  assert(!sent.slice(before).some(m=>m.type==='CAPTURE'),'stopping capture stops sending');
 }finally{globalThis.fetch=originalFetch;}
});

test('in-page hook copies allowlisted QBO responses without changing what the page receives',async()=>{
 const vm=await import('node:vm');const events=[];
 const body=page(0,['a']),live='https://qbo.intuit.com/api/neo/v1/company/123456789/olb/ng/getTransactions?reviewState=PENDING&accountId=567';
 const nativeFetch=async input=>new Response(String(input).includes('getTransactions')?body:'{"secret":1}',{status:200,headers:{'content-type':'application/json'}});
 const window={fetch:nativeFetch};
 const context={window,document:{dispatchEvent:e=>events.push(JSON.parse(e.detail))},location:{href:'https://qbo.intuit.com/app/banking'},CustomEvent,URL,Request,Promise,JSON,String};
 vm.runInNewContext(fs.readFileSync(new URL('../../extensions/qbo-pending-sync/qbo-hook.js',import.meta.url),'utf8'),context);
 const response=await window.fetch(live);assert.equal(await response.text(),body,'the page still reads the full body');
 await window.fetch('https://qbo.intuit.com/api/neo/v1/company/1/user/profile');
 await new Promise(r=>setTimeout(r,10));
 assert.equal(events.length,1);assert.equal(events[0].url,live);assert.equal(events[0].body,body);assert.equal(events[0].status,200);
 const manifest=JSON.parse(fs.readFileSync(new URL('../../extensions/qbo-pending-sync/manifest.json',import.meta.url)));
 assert.equal(manifest.devtools_page,undefined);assert(manifest.content_scripts.some(c=>c.world==='MAIN'&&c.js.includes('qbo-hook.js')&&c.run_at==='document_start'));
 assert(!manifest.permissions.includes('debugger'));assert(!manifest.permissions.includes('cookies'));assert(!manifest.permissions.includes('webRequest'));assert(manifest.key);
});

test('the live QBO endpoint observed on 27 Nov 2026 is accepted and names its company in the path',()=>{
 const live='https://qbo.intuit.com/api/neo/v1/company/123456789/olb/ng/getTransactions';
 assert.equal(responseKind(live),'getTransactions');
 assert.equal(responseKind('https://qbo.intuit.com/api/neo/v1/company/123456789/olb/ng/getInitialData'),'getInitialData');
 assert.equal(responseKind('https://qbo.intuit.com/api/neo/v1/company/123456789/olb/ng/getEstimatedAPY'),null);
 assert.equal(realmFromUrl(live),'123456789');
 const v=new PassivePages(scopes).accept(page(0,['a'],1,{realm:null}),live);
 assert.equal(v.realm_id,'123456789');assert.equal(v.realm_source,'response');
 assert.throws(()=>new PassivePages(scopes).accept(page(0,['a'],1,{realm:null}),live,{tabRealm:'987654321'}),/belongs to company 123456789/);
});

test('live response shape: full PENDING list captured, filtered READY_TO_POST calls ignored',()=>{
 const base='https://qbo.intuit.com/api/neo/v1/company/123456789/olb/ng/getTransactions';
 const full=base+'?sort=-payee&reviewState=PENDING&ignoreMatching=false&accountId=567&useCache=true';
 const filtered=base+'?accountId=567&sort=-payee&reviewState=PENDING&ignoreMatching=false&txnFilter=READY_TO_POST';
 const body=(ids,total)=>JSON.stringify({totalTransactionsCount:total,items:ids.map(id=>row(id))});
 const capture=new PassivePages(scopes);
 const v=capture.accept(body(['a','b','c'],3),full);
 assert(v.complete);assert.equal(v.realm_id,'123456789');assert.equal(v.qbo_bank_account_id,'567');
 assert.equal(capture.accept(body(['a'],1),filtered),null); // A subset never replaces the full list.
 assert.equal(capture.accept(body([],0),filtered),null);
 assert.equal(capture.accept(body(['a'],1),base+'?reviewState=POSTED&accountId=567'),null);
 assert.throws(()=>new PassivePages(scopes).accept(body(['a'],1),base+'?reviewState=PENDING&accountId=568'),/mixes or omits/);
});

test('QBO 50-row pages without offsets complete when every pending ID has been seen',()=>{
 const live='https://qbo.intuit.com/api/neo/v1/company/123456789/olb/ng/getTransactions?sort=-payee&reviewState=PENDING&accountId=567';
 const ids=Array.from({length:120},(_,i)=>'t'+i),body=chunk=>JSON.stringify({totalTransactionsCount:120,items:chunk.map(id=>row(id))});
 const capture=new PassivePages(scopes);
 assert(!capture.accept(body(ids.slice(0,50)),live).complete);
 assert(!capture.accept(body(ids.slice(50,100)),live).complete);
 const last=capture.accept(body(ids.slice(100)),live);
 assert(last.complete);assert.equal(JSON.parse(last.text).transactions.length,120);
});

test('passive upload carries only fields the backend accepts (regression: extra currency caused 422)',async()=>{
 const v=new PassivePages(scopes).accept(page(0,['a'],3),url);
 const payload=await new PassiveBrowserProvider().collect_pending(v.text,{...scope,currency:'USD',company:'A',bank:'Checking'});
 const allowed=['pending_view_confirmed','batch_id','captured_at','capture_method','company_id','realm_id','qbo_bank_account_id','source_file_digest','declared_total','observed_item_count','page_start','has_more','pagination_gaps','rows'];
 assert.deepEqual(Object.keys(payload).filter(k=>!allowed.includes(k)),[]);
 assert.equal(payload.rows[0].currency,'USD');assert.equal(payload.has_more,true);
});

test('every extension script parses (popup and background are not imported by other tests)',async()=>{
 const {execFileSync}=await import('node:child_process');
 const dir=new URL('../../extensions/qbo-pending-sync/',import.meta.url);
 for(const name of fs.readdirSync(dir).filter(f=>/\.(mjs|js)$/.test(f)))execFileSync(process.execPath,['--check',new URL(name,dir).pathname.replace(/^\/([A-Za-z]:)/,'$1')]);
});

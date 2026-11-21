import test from 'node:test';
import assert from 'node:assert/strict';
import {processingMetrics,timeEstimate,isAlreadyMapped} from './processingMetrics.js';
import {demoDashboard} from '../test-fixtures/dashboardDemo.js';
const group=(id,state='matched',extra={})=>{const source={id:id+'-candidate',sourceId:id,counterpartId:id+'-other',kind:'Interbank',date:'2026-06-10',account:'5354',matchStatus:state,score:state==='matched'?.95:state==='suggested'?.65:0,...extra};return {id,source,options:[source]};};

test('visible unclassified entries count once as missing in dashboard totals and charts',()=>{
 const rows=[group('unknown','unresolved',{kind:'Unclassified',counterpartId:null})];
 const result=processingMetrics(rows,{},[{id:'unknown',date:'2026-06-10',account:'5354'}]);
 assert.equal(result.total,1);
 assert.equal(result.counts.limited,1);
 assert.equal(result.counts.manual,0);
 assert.equal(result.types.length,1);
 assert.equal(result.types[0].missing,1);
 assert.equal(result.types[0].label,'Classification not identified');
});

test('processing buckets reconcile and separate existing mappings, approvals and outstanding manual work',()=>{
 const rows=[group('existing','matched',{status:'Existing QBO match corroborated'}),group('ready'),group('approved'),group('human','suggested'),group('missing','unresolved'),group('conflict','matched',{coding:'Conflict: historical coding'}),group('legacy')];
 const review=id=>({decision:'Reviewed',candidate_id:id+'-candidate',counterpart_id:id+'-other'});
 const reviews={existing:review('existing'),approved:review('approved'),human:review('human'),legacy:{decision:'Reviewed'}};
 const unclassified=[{id:'unknown',date:'2026-07-01',account:'5504'},{id:'missing',date:'2026-06-10',account:'5354'}];
 const result=processingMetrics([...rows,rows[0],{...rows[0],source:{...rows[0].source,kind:'Intercompany'}}],reviews,unclassified);
 assert.equal(result.total,8);assert.equal(result.processed,7);
 assert.deepEqual(result.counts,{existing:1,approvedUnchanged:1,approvedWithInput:1,enginePending:2,suggestions:0,limited:2,manual:0,approvalUnknown:1});
 assert.equal(Object.values(result.counts).reduce((a,b)=>a+b,0),result.total);
 assert.equal(result.counts.existing+result.processed,result.total);
 assert.equal(result.banks.reduce((a,b)=>a+b.total,0),result.total);
 assert.equal(result.months.reduce((a,b)=>a+b.total,0),result.total);
 const july=processingMetrics(rows,reviews,unclassified,'2026-07');
 assert.equal(july.total,1);assert.equal(july.counts.limited,1);assert.equal(july.types[0].missing,1);
 assert.equal(result.types.reduce((a,b)=>a+b.total,0),result.processed);
});

test('timing estimates do not substitute run timestamps or credit existing and unresolved work',()=>{
 const demo=demoDashboard(),metrics=processingMetrics(demo.groups,demo.reviews,demo.unclassified);
 const estimate=timeEstimate(metrics,metrics,{processing_seconds:8.4},120,20);
 assert(estimate.credited>0);assert.equal(estimate.credited,metrics.counts.approvedUnchanged);
 assert.equal(estimate.saved,estimate.credited*100-8.4);
 assert.equal(timeEstimate(metrics,metrics,null,120,20).saved,null);
 assert.equal(timeEstimate(metrics,metrics,{processing_seconds:8.4},NaN,20).saved,null);
 const noCredit={...metrics,counts:{...metrics.counts,approvedUnchanged:0}};
 assert.equal(timeEstimate(noCredit,metrics,{processing_seconds:8.4},120,20).saved,null);
});

test('existing mapping evidence survives an exception warning and is not inferred from a general match',()=>{
 assert(isAlreadyMapped({existingMapped:true,status:'Suggested - exception'}));
 assert(isAlreadyMapped({originalStatus:'Existing QBO match corroborated',status:'Suggested'}));
 assert.equal(isAlreadyMapped({status:'Matched',matchStatus:'matched'}),false);
});

test('only explicit human holds enter the held bucket; both review bands stay separate',()=>{
 const rows=[group('strong','suggested',{score:.85}),group('weak','suggested',{score:.6}),group('no-counterpart','unresolved'),group('held'),group('manual')];
 const metrics=processingMetrics(rows,{held:{decision:'Held for review'},manual:{decision:'Manual Processing'}});
 assert.equal(metrics.counts.suggestions,1);
 assert.equal(metrics.counts.limited,2);
 assert.equal(metrics.counts.manual,2);
 assert.equal(metrics.counts.enginePending,0);
});

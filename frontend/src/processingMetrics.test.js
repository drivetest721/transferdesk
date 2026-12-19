import test from 'node:test';
import assert from 'node:assert/strict';
import {processingMetrics,timeEstimate,isAlreadyMapped,captureMetrics,captureActivity} from './processingMetrics.js';
import {demoDashboard} from '../test-fixtures/dashboardDemo.js';
const group=(id,state='matched',extra={})=>{const source={id:id+'-candidate',sourceId:id,counterpartId:id+'-other',kind:'Interbank',date:'2026-06-10',account:'5354',matchStatus:state,score:state==='matched'?.95:state==='suggested'?.65:0,...extra};return {id,source,options:[source]};};

test('captured bank activity stays visible before matching and uses all rows',()=>{
 const chart=captureActivity([{company:'A',account:'1234',daily_counts:{'2026-06-10':{total:300,rules_applied:200},'2026-07-10':{total:234,rules_applied:150}}}],{},true);
 assert.equal(chart.entries.reduce((n,e)=>n+e.weight,0),534);
 assert.equal(chart.entries.filter(e=>e.bucket==='rulesApplied').reduce((n,e)=>n+e.weight,0),350);
 assert.equal(chart.entries.filter(e=>e.bucket==='awaitingProcessing').reduce((n,e)=>n+e.weight,0),184);
 assert.equal(chart.banks[0].account,'A / 1234');
 assert.deepEqual(chart.months.map(m=>m.total),[300,234]);
 assert.equal(captureActivity([{account:'1234',daily_counts:{'2026-07-10':{total:234,rules_applied:150}}}],{to:'2026-06-30'}).entries.length,0);
});

test('received capture counts cover full banks and selected dates before processing',()=>{
 const items=[{daily_counts:{'2026-06-10':{total:464,rules_applied:300},'2026-07-01':{total:20,rules_applied:5}}},{daily_counts:{'2026-06-10':{total:10,rules_applied:2}}}];
 assert.deepEqual(captureMetrics(items),{total:494,rulesApplied:307,withoutRules:187});
 assert.deepEqual(captureMetrics(items,{from:'2026-06-01',to:'2026-06-30'}),{total:474,rulesApplied:302,withoutRules:172});
 assert.deepEqual(captureMetrics([]),{total:0,rulesApplied:0,withoutRules:0});
});

test('rule bypass reconciles received totals without posting or savings credit',()=>{
 const result=processingMetrics([group('rule','unresolved',{rulesApplied:true}),group('plain'),group('recorded','matched',{existingMapped:true})]);
 assert.equal(result.total,3);
 assert.equal(result.counts.rulesApplied,1);
 assert.equal(result.withoutRules,2);
 assert.equal(result.total,result.counts.rulesApplied+result.withoutRules);
 assert.equal(result.counts.existing,1);
 assert.equal(result.processed,1);
 assert.equal(result.workEntries[0].id,'plain');
 assert.equal(Object.values(result.counts).reduce((a,b)=>a+b,0),3);
 assert.equal(processingMetrics([group('rule','unresolved',{rulesApplied:true})],{},[],'2026-07').counts.rulesApplied,0);
});

test('visible unclassified entries count once as missing in dashboard totals and charts',()=>{
 const rows=[group('unknown','unresolved',{kind:'Unclassified',counterpartId:null})];
 const result=processingMetrics(rows,{},[{id:'unknown',date:'2026-06-10',account:'5354'}]);
 assert.equal(result.total,1);
 assert.equal(result.counts.limited,1);
 assert.equal(result.counts.manual,0);
 assert.equal(result.types.length,1);
 assert.equal(result.types[0].missing,1);
 assert.equal(result.types[0].label,'Transfer type not identified');
});

test('processing buckets reconcile and separate existing mappings, approvals and outstanding manual work',()=>{
 const rows=[group('existing','matched',{status:'Existing QBO match corroborated'}),group('ready'),group('approved'),group('human','suggested'),group('missing','unresolved'),group('conflict','matched',{coding:'Conflict: historical coding'}),group('legacy')];
 const review=id=>({decision:'Reviewed',candidate_id:id+'-candidate',counterpart_id:id+'-other'});
 const reviews={existing:review('existing'),approved:review('approved'),human:review('human'),legacy:{decision:'Reviewed'}};
 const unclassified=[{id:'unknown',date:'2026-07-01',account:'5504'},{id:'missing',date:'2026-06-10',account:'5354'}];
 const result=processingMetrics([...rows,rows[0],{...rows[0],source:{...rows[0].source,kind:'Intercompany'}}],reviews,unclassified);
 assert.equal(result.total,8);assert.equal(result.processed,7);
 assert.deepEqual(result.counts,{rulesApplied:0,existing:1,posted:0,partial:0,excluded:0,approvedUnchanged:1,approvedWithInput:1,enginePending:1,suggestions:1,limited:2,manual:0,approvalUnknown:1});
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

test('review bands use the engine rounding and missing-state rules',()=>{
 const metrics=processingMetrics([group('rounded','suggested',{score:.74999999999}),group('missing-high','unresolved',{score:.99,counterpartId:null}),group('below','suggested',{score:.7499})]);
 assert.equal(metrics.counts.suggestions,1);
 assert.equal(metrics.counts.limited,2);
});

test('selected-period savings reconcile credited approvals and the selected runtime share',()=>{
 const all={processed:10},selected={processed:4,counts:{approvedUnchanged:2},postedUnchanged:1};
 const result=timeEstimate(selected,all,{processing_seconds:50},120,20);
 assert.equal(result.perEntry,5);
 assert.equal(result.assisted,25);
 assert.equal(result.credited,3);
 assert.equal(result.manualTotal,360);
 assert.equal(result.saved,280); // 3 * (120 - 20) - 4 * 5
 assert.equal(result.savedPercent,280/360*100);
 const slow=timeEstimate(selected,all,{processing_seconds:1000},30,20);
 assert.equal(slow.saved,-370);
 for(const timing of [null,{processing_seconds:-1},{processing_seconds:Infinity}])assert.equal(timeEstimate(selected,all,timing,120,20).saved,null);
});

test('monthly chart hides approved and posted entries and recounts its totals',async()=>{
 const {visibleChartActivity}=await import('./processingMetrics.js');
 const entry=(bucket,account,date)=>({bucket,source:{account,date}});
 const chart=visibleChartActivity({entries:[entry('posted','1','2026-06-01'),entry('approvedUnchanged','2','2026-05-01'),entry('suggestions','1','2026-06-02')],
  banks:[{account:'1',total:2},{account:'2',total:1}],months:[{month:'2026-05',total:1},{month:'2026-06',total:2}]});
 assert.deepEqual(chart.entries.map(e=>e.bucket),['suggestions']);
 assert.deepEqual(chart.banks,[{account:'1',total:1}]);
 assert.deepEqual(chart.months,[{month:'2026-06',total:1}]);
});

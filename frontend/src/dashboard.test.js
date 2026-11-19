import {demoDashboard} from '../test-fixtures/dashboardDemo.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {dashboardMetrics,ownerMetrics,referenceOutcomes} from './dashboard.js';
const group=(id,state,props={})=>({id,source:{company:'NGASW',account:'5354',kind:'Interbank',date:'2026-06-10',amount:100,matchStatus:state,score:state==='matched'?.95:state==='suggested'?.65:0,...props},options:[{},{}]});
test('dashboard counts entries once and keeps review decisions separate from engine matches',()=>{
 const first=group('a','matched'),rows=[first,first,group('b','suggested'),group('c','account_identified_missing_transaction'),group('d','matched',{coding:'Conflict: historical coding'})];
 const result=dashboardMetrics(rows,{b:{decision:'Reviewed'},a:{decision:'Held for review'}});
 assert.equal(result.total,4);assert.deepEqual(result.counts,{matched:2,suggested:1,missing:1});assert.equal(result.reviewed,1);assert.equal(result.attention,3);assert.equal(result.conflicts,1);
 assert.equal(result.months.reduce((s,m)=>s+m.total,0),4);assert.equal(result.accounts.reduce((s,b)=>s+b.total,0),4);assert.equal(result.queue[0].id,'d');
});
test('month selection scopes every KPI, bank breakdown and queue without changing source inputs',()=>{
 const rows=[group('june','matched'),group('july','unresolved',{date:'2026-07-01',kind:'Intercompany',account:'5471'})];
 const result=dashboardMetrics(rows,{},'2026-07');assert.equal(result.total,1);assert.equal(result.attention,1);assert.equal(result.types.find(t=>t.kind==='Interbank').total,0);assert.equal(result.accounts[0].account,'5471');assert.equal(result.counterparties.reduce((s,c)=>s+c.total,0),1);assert.equal(rows.length,2);
 assert.equal(dashboardMetrics([]).total,0);assert.equal(dashboardMetrics(rows,{},'2025-01').queue.length,0);
});

test('demo dashboard is reproducible, fictional and internally reconciled',()=>{
 const first=demoDashboard('Preview'),second=demoDashboard('Preview');assert.deepEqual(first,second);
 const result=dashboardMetrics(first.groups,first.reviews);
 assert.equal(result.total,480);assert.equal(result.months.length,4);assert.equal(result.accounts.length,6);
 assert.equal(Object.values(result.counts).reduce((s,n)=>s+n,0),480);
 assert(result.reviewed>0&&result.attention>0&&result.counts.missing>0);
 assert(first.groups.every(group=>group.id.startsWith('demo-')));
 assert.equal(result.counterparties.reduce((s,c)=>s+c.total,0),result.types.find(t=>t.kind==='Intercompany').total);
});

test('owner workflow reconciles approvals and pending work with bank-month counts',()=>{
 const demo=demoDashboard('Preview'),m=ownerMetrics(demo.groups,demo.reviews);
 assert.equal(m.total,m.reviewed+m.pending);assert.equal(m.pending,m.ready+m.investigate);
 assert.equal(m.banks.reduce((s,b)=>s+b.total,0),m.total);assert.equal(m.banks.reduce((s,b)=>s+b.pending,0),m.pending);
 for(const bank of m.banks)assert.equal(Object.values(bank.months).reduce((s,n)=>s+n,0),bank.total);
 for(const month of m.months)assert.equal(m.banks.reduce((s,b)=>s+(b.months[month.month]||0),0),month.total);
 const single=ownerMetrics(demo.groups,demo.reviews,'2026-05');assert.equal(single.total,96);assert.equal(single.total,single.reviewed+single.ready+single.investigate);
});

test('reference evidence splits matching results without duplicating entries',()=>{
 const demo=demoDashboard('Preview'),metrics=ownerMetrics(demo.groups,demo.reviews),groups=referenceOutcomes(metrics.entries);
 assert.equal(groups[0].total,384);assert.equal(groups[1].total,96);
 for(const key of ['matched','suggested','missing'])assert.equal(groups.reduce((s,g)=>s+g[key],0),metrics.counts[key]);
 for(const group of groups)assert.equal(group.matched+group.suggested+group.missing,group.total);
});

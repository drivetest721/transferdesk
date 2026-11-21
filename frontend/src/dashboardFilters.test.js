import test from 'node:test';
import assert from 'node:assert/strict';
import {filterDashboardDates,dashboardBankLabel} from './dashboardFilters.js';
import {processingMetrics} from './processingMetrics.js';
import {scopeBankChart} from './scopeDashboard.js';
test('inclusive date selection reconciles KPI, bank and monthly chart totals',()=>{
 const groups=['2026-05-31','2026-06-01','2026-06-30','2026-07-01'].map((date,i)=>({id:String(i),source:{id:String(i),sourceId:String(i),date,account:'5354',kind:'Interbank',matchStatus:i%2?'matched':'suggested',score:.8},options:[]}));
 const filtered=filterDashboardDates(groups,[],{from:'2026-06-01',to:'2026-06-30'});
 const m=processingMetrics(filtered.groups),chart=scopeBankChart(m.entries);
 assert.equal(m.total,2);
 assert.equal(Object.values(m.counts).reduce((a,b)=>a+b,0),m.total);
 assert.equal(chart.months.reduce((a,b)=>a+b.total,0),m.total);
 assert.equal(chart.banks.reduce((a,b)=>a+b.total,0),m.total);
 assert.equal(filterDashboardDates(groups,[]).groups.length,4);
});
test('bank labels skip placeholder metadata and remain company scoped',()=>{
 const registry={accounts:[{company_code:'A',last_four:'0123',bank_name:'Not specified',name:'Operating checking'},{company_code:'B',last_four:'0123',bank_name:'Other bank'}]};
 assert.equal(dashboardBankLabel('0123',registry,'A'),'Operating checking / 0123');
 assert.equal(dashboardBankLabel('B / 0123',registry,null,true),'B / Other bank / 0123');
 assert.equal(dashboardBankLabel('9999',registry,'A'),'Bank account / 9999');
});

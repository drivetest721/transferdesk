import test from 'node:test';
import assert from 'node:assert/strict';
import {bankTooltip,outcomeTooltip,share} from './chartTooltip.js';
import {demoDashboard} from '../test-fixtures/dashboardDemo.js';
import {ownerMetrics} from './dashboard.js';

test('bank hover values reconcile to selected bank and month',()=>{
 const demo=demoDashboard(),metrics=ownerMetrics(demo.groups,demo.reviews);
 const tip=bankTooltip(metrics.entries,'5354','2026-05','Maple Bank / 5354','May 2026',96),rows=Object.fromEntries(tip.rows);
 assert.equal(rows['Processed entries'],39);
 assert.equal(rows['Accountant verified']+rows['Awaiting verification'],39);
 assert.equal(rows['Match found']+rows['Possible match']+rows['No matching bank entry'],39);
 assert.equal(rows['Share of month'],'40.6%');
});
test('matching hover percentages distinguish category and total denominators',()=>{
 const tip=outcomeTooltip({label:'Interbank',total:320,matched:234,suggested:62,missing:24},'matched',{matched:'Engine matched'},480),rows=Object.fromEntries(tip.rows);
 assert.equal(rows['Share of category'],'73.1%');assert.equal(rows['Share of selected entries'],'48.8%');
 assert.equal(share(0,0),'0.0%');
});

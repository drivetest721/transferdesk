import test from 'node:test';
import assert from 'node:assert/strict';
import {scopeDashboardData,scopeBankChart} from './scopeDashboard.js';

test('all-company banks remain distinct and confirmed counterpart entries are counted once',()=>{
 const source={sourceId:'a',company:'A',account:'1234',date:'2026-06-10',amount:-100,matchStatus:'matched',counterpartId:'b',otherCompany:'B',otherAccount:'1234',otherDate:'2026-06-11',otherAmount:100};
 const data=scopeDashboardData({items:[{id:'run:a',run_id:'run',source,options:[]}],reviews:{}});
 assert.equal(data.groups[0].source.account,'A / 1234');
 const entries=[{...data.groups[0],bucket:'enginePending'}];
 const chart=scopeBankChart(entries);
 assert.deepEqual(chart.banks.map(b=>b.account),['A / 1234','B / 1234']);
 assert.equal(chart.months[0].total,2);
 const reciprocal={id:'run:b',source:{...source,sourceId:'b',account:'B / 1234',counterpartId:'a',otherCompany:'A'},bucket:'enginePending'};
 assert.equal(scopeBankChart([...entries,reciprocal]).entries.length,2);
 assert.equal(scopeBankChart([{...entries[0],source:{...source,matchStatus:'suggested'}}]).entries.length,1);
});

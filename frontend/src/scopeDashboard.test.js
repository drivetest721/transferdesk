import test from 'node:test';
import assert from 'node:assert/strict';
import {scopeDashboardData,scopeBankChart} from './scopeDashboard.js';

test('all-company charts use actual source rows without manufacturing counterpart counts',()=>{
 const source={sourceId:'a',company:'A',account:'1234',date:'2026-06-10',amount:-100,matchStatus:'matched',counterpartId:'b',otherCompany:'B',otherAccount:'1234',otherDate:'2026-06-11',otherAmount:100};
 const data=scopeDashboardData({items:[{id:'run:a',run_id:'run',source,options:[]}],reviews:{}});
 assert.equal(data.groups[0].source.account,'A / 1234');
 const entries=[{...data.groups[0],bucket:'enginePending'}];
 const chart=scopeBankChart(entries);
 assert.deepEqual(chart.banks.map(b=>b.account),['A / 1234']);
 assert.equal(chart.months[0].total,1);
 const reciprocal={id:'run:b',source:{...source,sourceId:'b',account:'B / 1234',counterpartId:'a',otherCompany:'A'},bucket:'enginePending'};
 assert.equal(scopeBankChart([...entries,reciprocal]).entries.length,2);
 assert.equal(scopeBankChart([{...entries[0],source:{...source,matchStatus:'suggested'}}]).entries.length,1);
});

import {processingMetrics} from './processingMetrics.js';
test('reciprocal approvals have the same savings classification in company and all-company scopes',()=>{
 const a={id:'a-candidate',sourceId:'a',counterpartId:'b',company:'A',account:'1234',date:'2026-06-10',kind:'Interbank',matchStatus:'matched',score:.99};
 const b={...a,id:'b-candidate',sourceId:'b',counterpartId:'a'};
 const groups=[{id:'a',source:a,options:[a]},{id:'b',source:b,options:[b]}];
 const review={source_id:'a',counterpart_id:'b',candidate_id:a.id,decision:'Reviewed',run_id:'run'};
 for(const modification of [{},{entry_descriptions_edited:true},{decision:'Candidate rejected'},{counterpart_id:'previous-selection'}]){
  const edited=Object.keys(modification).length>0;
  const history=[{...review,...modification}];
  const single=processingMetrics(groups,{a:review},[],'',history);
  const scoped=scopeDashboardData({items:groups.map(g=>({...g,id:'run:'+g.id,run_id:'run'})),reviews:{'run:a':review},history:history.map(h=>({...h,source_id:'run:'+h.source_id}))});
  const all=processingMetrics(scoped.groups,scoped.reviews,[],'',scoped.history);
  assert.equal(single.counts.approvedUnchanged,edited?0:2);
  assert.equal(all.counts.approvedUnchanged,single.counts.approvedUnchanged);
  assert.equal(all.counts.approvedWithInput,edited?2:0);
 }
});

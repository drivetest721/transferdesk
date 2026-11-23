import test from 'node:test';
import assert from 'node:assert/strict';
import {ownerMetrics} from './dashboard.js';

test('a saved pair approval reflects both reciprocal source entries in dashboard counts',()=>{
 const a={id:'a-option',sourceId:'a',counterpartId:'b',date:'2026-06-10',kind:'Interbank',matchStatus:'matched'};
 const b={...a,id:'b-option',sourceId:'b',counterpartId:'a'};
 const groups=[{id:'a',source:a,options:[a]},{id:'b',source:b,options:[b]}];
 const m=ownerMetrics(groups,{a:{source_id:'a',counterpart_id:'b',candidate_id:a.id,decision:'Reviewed'}});
 assert.equal(m.reviewed,2);
 assert.equal(m.approvedUnchanged,2);
});

test('edited grouped approvals count as human input instead of unchanged approvals',()=>{
 const source={id:'candidate',sourceId:'source',kind:'Interbank',account:'5354',date:'2026-06-10',matchStatus:'matched',groupReconciliation:{memberIds:['source','other']}};
 const group={id:'source',source,options:[source]};
 const review={decision:'Reviewed',candidate_id:'candidate',entry_descriptions_edited:true};
 const m=ownerMetrics([group],{source:review});
 assert.equal(m.approvedUnchanged,0);
 assert.equal(m.approvedWithHumanInput,1);
});

test('approval KPIs distinguish unchanged pairs, human selections and missing provenance',()=>{
 const groups=['unchanged','suggestion','revised','unknown','pending'].map(id=>{
  const row={id:id+'-candidate',counterpartId:id+'-other',kind:'Interbank',account:'5354',date:'2026-06-10',matchStatus:id==='suggestion'?'suggested':'matched'};
  return {id,source:row,options:[row]};
 });
 const reviews=Object.fromEntries(groups.slice(0,4).map(g=>[g.id,{decision:'Reviewed',candidate_id:g.source.id,counterpart_id:g.source.counterpartId}]));
 reviews.unknown={decision:'Reviewed'};
 const metrics=ownerMetrics(groups,reviews,'2026-06',[{source_id:'revised',decision:'Candidate rejected',counterpart_id:'revised-other'}]);
 assert.equal(metrics.approvedUnchanged,1);
 assert.equal(metrics.approvedWithHumanInput,2);
 assert.equal(metrics.approvalUnclassified,1);
 assert.equal(metrics.pending,1);
 assert.equal(metrics.reviewed,metrics.approvedUnchanged+metrics.approvedWithHumanInput+metrics.approvalUnclassified);
 assert.equal(ownerMetrics(groups,reviews,'2026-07').approvedUnchanged,0);
});

test('editing a proposed description counts as human input even when the matched bank pair is unchanged',()=>{
 const row={id:'candidate',sourceId:'source',counterpartId:'other',kind:'Interbank',account:'5354',date:'2026-06-10',matchStatus:'matched',score:.99};
 const group={id:'source',source:row,options:[row]};
 const review={decision:'Reviewed',candidate_id:'candidate',counterpart_id:'other',entry_descriptions_edited:true};
 const metrics=ownerMetrics([group],{source:review});
 assert.equal(metrics.approvedUnchanged,0);
 assert.equal(metrics.approvedWithHumanInput,1);
});


test('unrelated matching runs do not change unchanged-approval savings',()=>{
 const source={id:'candidate',sourceId:'a',counterpartId:'b',kind:'Interbank',date:'2026-06-10',matchStatus:'matched',score:.99};
 const group={id:'current:a',run_id:'current',source,options:[source]};
 const review={source_id:'a',counterpart_id:'b',candidate_id:'candidate',decision:'Reviewed',run_id:'current'};
 const m=ownerMetrics([group],{'current:a':review},'',[{run_id:'old',source_id:'a',decision:'Candidate rejected'}]);
 assert.equal(m.approvedUnchanged,1);
});

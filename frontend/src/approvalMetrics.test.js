import test from 'node:test';
import assert from 'node:assert/strict';
import {ownerMetrics} from './dashboard.js';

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

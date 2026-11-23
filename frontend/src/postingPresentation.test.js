import test from 'node:test';
import assert from 'node:assert/strict';
import {transferState,inTransferView} from './transferPresentation.js';
import {processingMetrics,timeEstimate} from './processingMetrics.js';
const group=(id,posting)=>{const source={id:id+'-candidate',sourceId:id,counterpartId:id+'-other',kind:'Interbank',date:'2026-06-10',account:'5504',amount:-900,matchStatus:'matched',score:.99,qboPosting:posting};return {id,source,options:[source]};};
const review=id=>({decision:'Reviewed',candidate_id:id+'-candidate',counterpart_id:id+'-other'});

test('posted state requires receipts and remains distinct from approval and existing links',()=>{
 const pending=group('p');pending.source.postingApproved=true;
 assert.equal(transferState(pending,{p:review('p')}),'approved');
 assert.equal(transferState(group('p',{status:'posted',receipts:[]}),{p:review('p')}),'approved');
 const posted=group('p',{status:'posted',receipts:[{qbo_id:'100',kind:'create'}]});
 assert.equal(transferState(posted,{p:review('p')}),'posted');
 assert.equal(inTransferView(posted,{p:review('p')},'approved'),false);
 assert.equal(transferState(group('p',{status:'linked',receipts:[{qbo_id:'100',kind:'link'}]}),{p:review('p')}),'existing');
 assert.equal(transferState(group('p',{status:'partial',receipts:[{qbo_id:'100',kind:'create'}]}),{p:review('p')}),'partial');
});

test('dashboard keeps source-level existing links, confirmed writes, exclusions and rejections disjoint',()=>{
 const groups=[group('posted',{status:'posted',receipts:[{qbo_id:'100',kind:'create'}]}),group('partial',{status:'partial'}),group('excluded'),group('rejected'),group('existing',{status:'posted',source_status:'linked',receipts:[{qbo_id:'101',kind:'link'}]})];
 const reviews={posted:review('posted'),partial:review('partial'),excluded:{decision:'Not a transfer'},rejected:{decision:'Candidate rejected'},existing:review('existing')};
 const metrics=processingMetrics(groups,reviews);
 assert.equal(metrics.counts.posted,1);assert.equal(metrics.counts.partial,1);assert.equal(metrics.counts.existing,1);assert.equal(metrics.counts.excluded,1);assert.equal(metrics.counts.limited,1);assert.equal(metrics.counts.enginePending,0);
 assert.equal(Object.values(metrics.counts).reduce((a,b)=>a+b,0),metrics.total);
 assert.equal(metrics.processed+metrics.counts.existing+metrics.counts.excluded,metrics.total);
 assert.equal(timeEstimate(metrics,metrics,{processing_seconds:3},120,20).credited,1);
});

test('financial description changes remove unchanged-approval savings credit',()=>{
 const g=group('p',{status:'posted',human_input:true,receipts:[{qbo_id:'100',kind:'correct'}]});
 const metrics=processingMetrics([g],{p:review('p')});
 assert.equal(metrics.postedUnchanged,0);
 assert.equal(timeEstimate(metrics,metrics,{processing_seconds:1},120,20).saved,null);
});

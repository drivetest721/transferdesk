import test from 'node:test';
import assert from 'node:assert/strict';
import {transferLegs,transferState,qboPostingLabel,decisionFor,inTransferView,uniqueTransferGroups,TRANSFER_TILE_ORDER} from './transferPresentation.js';

test('QBO status separates approval, verified posting and unresolved writes',()=>{
 const group={id:'a',source:{sourceId:'a',matchStatus:'matched',score:.95}};
 const approval={a:{decision:'Reviewed'}};
 assert.equal(transferState(group,approval),'approved');
 assert.equal(qboPostingLabel(group.source.qboPosting),'Not posted to QBO');
 for(const status of ['ready','executing','uncertain','failed']){
  const pending={...group,source:{...group.source,qboPosting:{status}}};
  assert.equal(transferState(pending,approval),'partial');
  assert.equal(inTransferView(pending,approval,'posted'),false);
 }
 const posted={...group,source:{...group.source,qboPosting:{status:'posted',receipts:[{qbo_id:'100'}]}}};
 assert.equal(transferState(posted,approval),'posted');
 assert.equal(qboPostingLabel(posted.source.qboPosting),'Posted to QBO');
});

test('rule-applied source entries bypass the transfer review queues',()=>{
 const row={id:'rule',source:{rulesApplied:true,matchStatus:'unresolved',score:0}};
 for(const view of ['all','low_review','missing','ready','approved'])assert.equal(inTransferView(row,{},view),false);
});

test('confidence bands distinguish suggestions from human holds with exact boundaries',()=>{
 for(const [score,state] of [[.49,'low_review'],[.5,'low_review'],[.7499,'low_review'],[.75,'suggested'],[.9499,'suggested'],[.95,'matched']]){
  const group={id:'a',source:{matchStatus:'matched',score}};
  assert.equal(transferState(group,{}),state);
 }
 const missing={id:'m',source:{matchStatus:'unresolved',score:0}};
 assert(inTransferView(missing,{},'low_review'));
 assert(!inTransferView(missing,{},'held'));
 assert.equal(transferState(missing,{}),'missing');
 assert.equal(transferState({id:'t',source:{matchStatus:'suggested',score:.99}},{}),'suggested');
});

test('From and To follow money direction even when source is a deposit or counterpart is missing',()=>{
 const row={company:'NGASW',account:'5354',amount:900,otherCompany:'JSB',otherAccount:'0143',otherAmount:-900};
 assert.equal(transferLegs(row).out.company,'JSB');assert.equal(transferLegs(row).in.company,'NGASW');
 assert.equal(transferLegs({...row,otherAmount:null}).out,null);
 assert.equal(transferLegs({...row,amount:-900,otherAmount:null}).in,null);
});
test('saved decisions change view state while reciprocal decisions only affect the same pair',()=>{
 const group={id:'a',source:{sourceId:'a',counterpartId:'b',status:'Matched',score:.95}};
 assert.equal(transferState(group,{}),'matched');
 const decisions={b:{source_id:'b',counterpart_id:'a',decision:'Reviewed'}};
 assert.equal(transferState(group,decisions),'approved');
 assert.equal(decisionFor({...group,source:{...group.source,counterpartId:'c'}},decisions),undefined);
 for(const [decision,state] of [['Not a transfer','excluded'],['Candidate rejected','missing'],['Check again later','held'],['Held for review','held'],['Manual Processing','held']])assert.equal(transferState(group,{a:{decision}}),state);
});

test('missing and suggested engine states do not depend on human-readable status wording',()=>{
 for(const matchStatus of ['account_identified_missing_transaction','unresolved','missing']){
  assert.equal(transferState({id:'source',source:{matchStatus,status:'Account reference found'}},{}),'missing');
 }
 assert.equal(transferState({id:'source',source:{matchStatus:'suggested',score:.65,status:'Several possible bank entries'}},{}),'low_review');
});

test('ready, approvals and corroborated existing-book evidence stay separate',()=>{
 const group={id:'a',source:{sourceId:'a',counterpartId:'b',matchStatus:'matched',score:.95}};
 assert.equal(inTransferView(group,{},'ready'),true);
 assert.equal(inTransferView(group,{a:{decision:'Reviewed'}},'ready'),false);
 assert.equal(inTransferView(group,{},'posted'),false);
 const recorded={...group,source:{...group.source,existingMapped:true}};
 assert.equal(inTransferView(recorded,{},'posted'),false);
 assert.equal(inTransferView(recorded,{},'existing'),true);
 assert.equal(inTransferView(recorded,{},'ready'),false);
 assert.equal(inTransferView(recorded,{},'approved'),false);
 assert.equal(inTransferView(recorded,{a:{decision:'Reviewed'}},'approved'),true);
 assert.equal(transferState(recorded,{a:{decision:'Reviewed'}}),'approved');
 assert.equal(inTransferView(group,{a:{decision:'Reviewed'}},'approved'),true);
});

test('tiles follow the requested review-to-post order without treating existing books as app posting',()=>{
 assert.deepEqual(TRANSFER_TILE_ORDER,['suggested','low_review','held','ready','approved','posted']);
});

test('reciprocal exact pairs appear once, while ambiguous suggestions remain separate',()=>{
 const groups=[{id:'a',source:{sourceId:'a',counterpartId:'b',matchStatus:'matched',score:.95}},{id:'b',source:{sourceId:'b',counterpartId:'a',matchStatus:'matched',score:.95}},{id:'c',source:{sourceId:'c',counterpartId:'d',matchStatus:'suggested',score:.65}},{id:'d',source:{sourceId:'d',counterpartId:'c',matchStatus:'suggested',score:.65}}];
 assert.deepEqual(uniqueTransferGroups(groups).map(g=>g.id),['a','c','d']);
});

test('balanced groups are ready without inventing a counterpart receipt identity',()=>{
 const row={sourceId:'a',company:'NGASW',account:'5354',amount:200,date:'2026-05-18',score:.99,matchStatus:'group_matched',counterpartId:null,
 groupReconciliation:{id:'g',total:400,outgoing:[{company:'JSB',account:'0143',date:'2026-05-18'},{company:'JSB',account:'0218',date:'2026-05-18'}],incoming:[]}};
 const group={id:'a',source:row};
 assert.equal(transferState(group,{}),'matched');
 assert.equal(transferState(group,{a:{decision:'Held for review'}}),'held');
 assert.equal(transferLegs(row).out.account,'Group (2 entries)');
 assert.equal(row.counterpartId,null);
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {transferLegs,transferState,decisionFor,inTransferView,uniqueTransferGroups} from './transferPresentation.js';

test('From and To follow money direction even when source is a deposit or counterpart is missing',()=>{
 const row={company:'NGASW',account:'5354',amount:900,otherCompany:'JSB',otherAccount:'0143',otherAmount:-900};
 assert.equal(transferLegs(row).out.company,'JSB');assert.equal(transferLegs(row).in.company,'NGASW');
 assert.equal(transferLegs({...row,otherAmount:null}).out,null);
 assert.equal(transferLegs({...row,amount:-900,otherAmount:null}).in,null);
});
test('saved decisions change view state while reciprocal decisions only affect the same pair',()=>{
 const group={id:'a',source:{sourceId:'a',counterpartId:'b',status:'Matched'}};
 assert.equal(transferState(group,{}),'matched');
 const decisions={b:{source_id:'b',counterpart_id:'a',decision:'Reviewed'}};
 assert.equal(transferState(group,decisions),'approved');
 assert.equal(decisionFor({...group,source:{...group.source,counterpartId:'c'}},decisions),undefined);
 for(const [decision,state] of [['Not a transfer','excluded'],['Candidate rejected','missing'],['Check again later','suggested']])assert.equal(transferState(group,{a:{decision}}),state);
});

test('missing and suggested engine states do not depend on human-readable status wording',()=>{
 for(const matchStatus of ['account_identified_missing_transaction','unresolved','missing']){
  assert.equal(transferState({id:'source',source:{matchStatus,status:'Account reference found'}},{}),'missing');
 }
 assert.equal(transferState({id:'source',source:{matchStatus:'suggested',status:'Several possible bank entries'}},{}),'suggested');
});

test('ready includes saved approvals while posted requires corroborated existing-book evidence',()=>{
 const group={id:'a',source:{sourceId:'a',counterpartId:'b',matchStatus:'matched'}};
 assert.equal(inTransferView(group,{},'ready'),true);
 assert.equal(inTransferView(group,{a:{decision:'Reviewed'}},'ready'),true);
 assert.equal(inTransferView(group,{},'posted'),false);
 const recorded={...group,source:{...group.source,existingMapped:true}};
 assert.equal(inTransferView(recorded,{},'posted'),true);
 assert.equal(inTransferView(recorded,{},'ready'),false);
 assert.equal(inTransferView(recorded,{},'approved'),false);
 assert.equal(inTransferView(recorded,{a:{decision:'Reviewed'}},'approved'),true);
 assert.equal(inTransferView(group,{a:{decision:'Reviewed'}},'approved'),true);
});

test('reciprocal exact pairs appear once, while ambiguous suggestions remain separate',()=>{
 const groups=[{id:'a',source:{sourceId:'a',counterpartId:'b',matchStatus:'matched'}},{id:'b',source:{sourceId:'b',counterpartId:'a',matchStatus:'matched'}},{id:'c',source:{sourceId:'c',counterpartId:'d',matchStatus:'suggested'}},{id:'d',source:{sourceId:'d',counterpartId:'c',matchStatus:'suggested'}}];
 assert.deepEqual(uniqueTransferGroups(groups).map(g=>g.id),['a','c','d']);
});

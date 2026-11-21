import test from 'node:test';
import assert from 'node:assert/strict';
import {activityOrigin,transactionChanged,annotateActivityChanges} from './activityPresentation.js';

test('timeline groups algorithm events without treating accountant actions as automation',()=>{
 assert.equal(activityOrigin({actor:'Automatic matching',action:'Matched'}),'algorithm');
 assert.equal(activityOrigin({actor:'system',action:'Matching completed'}),'algorithm');
 assert.equal(activityOrigin({actor:'Mansi',action:'Reviewed'}),'human');
 assert.equal(activityOrigin({actor:'Mansi',origin:'algorithm'}),'algorithm');
 assert.equal(activityOrigin({actor:'Mansi',action:'Matching completed'}),'algorithm');
 assert.equal(activityOrigin({actor:'Mansi',action:'Matching requested'}),'human');
});

test('changing the selected counterpart is highlighted while repeated approvals are not',()=>{
 const base={run_id:'run',transaction_id:'source',action:'Reviewed'};
 const items=[{...base,id:'new',time:'2026-11-20T10:00:00Z',transaction:{counterpartId:'b'}},
              {...base,id:'old',time:'2026-11-20T09:00:00Z',transaction:{counterpartId:'a'}},
              {...base,id:'repeat',time:'2026-11-20T11:00:00Z',transaction:{counterpartId:'b'}}];
 const marked=annotateActivityChanges(items);
 assert.equal(transactionChanged(marked[0]),true);
 assert.equal(transactionChanged(marked[1]),false);
 assert.equal(transactionChanged(marked[2]),false);
 assert.equal(items[0].before,undefined);
});

test('changed transaction flags identify revisions without flagging normal approvals and views',()=>{
 const transaction={sourceId:'a'};
 assert(transactionChanged({transaction,action:'Candidate rejected'}));
 assert(transactionChanged({transaction,action:'Transaction updated'}));
 assert(transactionChanged({before:{amount:200},after:{amount:250}}));
 assert.equal(transactionChanged({transaction,action:'Reviewed'}),false);
 assert.equal(transactionChanged({transaction,action:'Transaction opened'}),false);
 assert.equal(transactionChanged({transaction,action:'Matched'}),false);
 assert.equal(transactionChanged({transaction,action:'Reviewed',entry_descriptions_edited:true}),true);
 assert.equal(transactionChanged({action:'Company updated'}),false);
});

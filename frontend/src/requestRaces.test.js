import test from 'node:test';
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {loadAllPages} from './pageLoader.js';

// Exercise the actual hooks with controlled network completion order.
const host={current:null};
globalThis[Symbol.for('qbo-request-race-tests')]=host;
const stub=source=>'data:text/javascript,'+encodeURIComponent(source);
const stateModule=stub(`const host=globalThis[Symbol.for('qbo-request-race-tests')];
export const useState=(...args)=>host.current.useState(...args);
export const useRef=value=>host.current.useRef(value);
export const useEffect=effect=>host.current.useEffect(effect);`);
const apiModule=stub(`const host=globalThis[Symbol.for('qbo-request-race-tests')];
export const request=(...args)=>host.current.request(...args);
export const post=(...args)=>host.current.post(...args);
export const allPages=(...args)=>host.current.allPages(...args);`);
registerHooks({resolve(specifier,context,next){
 if(/\/(useReconciliation|useRegistry)\.js$/.test(context.parentURL||'')){
  if(specifier==='react')return {url:stateModule,shortCircuit:true};
  if(specifier==='./api.js')return {url:apiModule,shortCircuit:true};
 }
 return next(specifier,context);
}});
const {useReconciliation}=await import('./useReconciliation.js');
const {useRegistry}=await import('./useRegistry.js');

function harness(hook){
 const slots=[],effects=[];let index=0;
 const h={request:async()=>{throw Error('Unexpected request');},post:async()=>{throw Error('Unexpected post');},
  allPages(path,options){return loadAllPages(path,h.request,options);},
  useState(initial){const i=index++;if(!(i in slots))slots[i]=typeof initial==='function'?initial():initial;return [slots[i],value=>{slots[i]=typeof value==='function'?value(slots[i]):value;}];},
  useRef(value){const i=index++;return slots[i]??=( {current:value});},
  useEffect(effect){const i=index++;if(!(i in slots)){slots[i]=true;effects.push(effect);}},
  render(){host.current=h;index=0;const state=hook();for(const effect of effects.splice(0))effect();return state;},
 };return h;
}
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
const group=(id,run_id)=>({id,run_id,source:{sourceId:id},options:[]});
const response=()=>({items:[group('B:entry','B-run')],reviews:{},total:1,run_ids:['B-run'],focus_company:'B',unclassified:[]});

test('a saved review response cannot populate another company after navigation',async()=>{
 const h=harness(useReconciliation),pending=deferred();h.post=()=>pending.promise;h.request=async()=>response();
 const api=h.render(),saving=api.review(group('A:entry','A-run'),{id:'A-candidate'},'Reviewed','');
 await api.selectCompany('B','customer');pending.resolve({source_id:'A:entry',candidate_id:'A-candidate',version:1});await saving;
 const current=h.render();assert.equal(current.run.scope.company,'B');assert.deepEqual(current.decisions,{});
});

test('an obsolete review failure cannot clear the newly selected company',async()=>{
 const h=harness(useReconciliation),pending=deferred();h.post=()=>pending.promise;h.request=async()=>response();
 const api=h.render(),saving=api.review(group('A:entry','A-run'),{id:'A-candidate'},'Reviewed','');
 const rejected=assert.rejects(saving,{message:'Removed'});
 await api.selectCompany('B','customer');pending.reject(Object.assign(Error('Removed'),{status:404}));await rejected;
 assert.equal(h.render().run?.scope.company,'B');
});

test('registry refreshes keep the newest response when requests finish out of order',async()=>{
 const h=harness(useRegistry),old=deferred(),fresh=deferred();let calls=0;
 h.request=()=>++calls===1?old.promise:fresh.promise;
 const api=h.render(),refreshing=api.refresh();fresh.resolve({companies:[{id:'new'}]});await refreshing;
 old.resolve({companies:[{id:'old'}]});await new Promise(resolve=>setImmediate(resolve));
 assert.equal(h.render().registry.companies[0].id,'new');
});

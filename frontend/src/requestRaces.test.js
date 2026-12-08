import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {loadAllPages} from './pageLoader.js';
import {uniqueTransferGroups} from './transferPresentation.js';

// Exercise the original hook bodies with controlled hooks and network order.
// Inject imports in this harness so the tests also support setup's Node 22.12.
const host={current:null};
async function loadHook(name){
 const source=await readFile(new URL(`./${name}.js`,import.meta.url),'utf8');
 const body=source.replace(/^import[^\r\n]*;\r?\n/gm,'').replace(`export function ${name}`,`function ${name}`);
 const names=['useState','useEffect','useRef','request','post','allPages'];
 const forward=names.map(key=>(...args)=>host.current[key](...args));
 return new Function(...names,'uniqueTransferGroups',body+`; return ${name};`)(...forward,uniqueTransferGroups);
}
const useReconciliation=await loadHook('useReconciliation');
const useRegistry=await loadHook('useRegistry');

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

import {useEffect,useState} from 'react';
import {SETTINGS_SECTIONS} from './settingsNavigation.js';
export const SETTINGS_TABS=SETTINGS_SECTIONS.map(s=>s.id);

export function parseRoute(hash){
 const [page,requested]=hash.replace(/^#/,'').split('/');
 if(!page)return {view:'dashboard',section:'profile'};
 if(['settings','setup','admin'].includes(page)){
  let section=requested||(page==='admin'?'companies':'profile');
  if(page==='setup'&&section==='companies')section='intercompany';
  if(section==='notify')section='notifications';
  return {view:'settings',section:SETTINGS_TABS.includes(section)?section:'profile'};
 }
 return {view:{'setup-guide':'setupGuide',dashboard:'dashboard',transactions:'transactions',transfers:'review',activity:'activity',import:'import',qbo:'qbo',workflow:'workflow',changelog:'changelog',notifications:'notifications'}[page]||'dashboard',section:'profile'};
}
export function routeHash(view,section='profile'){
 if(view==='admin')return '#settings/'+(section==='profile'?'companies':section);
 return view==='settings'?'#settings/'+section:'#'+({setupGuide:'setup-guide',dashboard:'dashboard',transactions:'transactions',review:'transfers',activity:'activity',import:'import',qbo:'qbo',workflow:'workflow',changelog:'changelog',notifications:'notifications'}[view]||'dashboard');
}
export function useNavigation(){
 const [route,setRoute]=useState(()=>parseRoute(window.location.hash));
 useEffect(()=>{function changed(){const next=parseRoute(window.location.hash);setRoute(next);const hash=routeHash(next.view,next.section);if(window.location.hash!==hash)window.history.replaceState(null,'',hash);}changed();window.addEventListener('hashchange',changed);return()=>window.removeEventListener('hashchange',changed);},[]);
 function navigate(view,section='profile'){const hash=routeHash(view,section);setRoute(parseRoute(hash));if(window.location.hash!==hash)window.location.hash=hash;window.scrollTo({top:0});}
 return {...route,navigate};
}

export const SETTINGS_SECTIONS=[
 {id:'profile',label:'My profile',group:'Personal'},
 {id:'companies',label:'Companies & banks',group:'Workspace',manager:true},
 {id:'team',label:'Team access',group:'Workspace',manager:true},
 {id:'intercompany',label:'Intercompany accounts',group:'Workspace'},
 {id:'rules',label:'Matching preferences',group:'Workspace'},
 {id:'notifications',label:'Notifications',group:'Workspace'},
 {id:'audit',label:'Audit history',group:'History',manager:true},
 {id:'logs',label:'Developer\'s logs',group:'History',developer:true},
];
export const managementSections=['companies','team','notifications','audit','logs'];
export function settingsSections(role){return SETTINGS_SECTIONS.filter(s=>s.developer?role==='developer':!s.manager||['viewer','manager','developer'].includes(role));}

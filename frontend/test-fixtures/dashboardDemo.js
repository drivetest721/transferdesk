// Fictional, deterministic preview records. Never uploaded or written to the API.
export function demoDashboard(company='Demo company'){
 const accounts=['5354','5384','5420','5471','5504','5528'],groups=[],reviews={};
 const volumes=[96,128,112,144];
 for(let month=0;month<4;month++)for(let index=0;index<volumes[month];index++){
  const i=groups.length,id='demo-'+String(i+1).padStart(4,'0'),kind=i%3===0?'Intercompany':'Interbank';
  const selector=(index*7+month*13)%100,state=selector<66+month*4?'matched':selector<93?'suggested':'account_identified_missing_transaction';
  const account=accounts[[0,0,0,1,1,2,3,4,5,0][(index+month*3)%10]],otherAccount=accounts[(accounts.indexOf(account)+1)%accounts.length];
  const day=String(index%27+1).padStart(2,'0'),date=`2026-${String(month+5).padStart(2,'0')}-${day}`,amount=(i%2?-1:1)*((i*137%9500)+125);
  const missing=state==='account_identified_missing_transaction',otherCompany=kind==='Intercompany'?['Augusta (demo)','Anderson (demo)','JSB (demo)'][Math.floor(i/3)%3]:company;
  const row={id:id+'-candidate',sourceId:id,counterpartId:missing?null:id+'-other',company,account,date,amount,kind,transaction:amount<0?'Money out':'Money in',description:i%5===0?'Demo online bank transfer':`Demo bank transfer ${amount<0?'to':'from'} CHECKING xxx${otherAccount}`,otherCompany,otherAccount,otherDate:missing?null:date,otherAmount:missing?null:-amount,otherDescription:missing?'':`Demo transfer ${amount<0?'from':'to'} CHECKING xxx${account}`,matchStatus:state,status:state==='matched'?'Matched':missing?'Account identified - counterpart missing':'Suggested - review required',score:state==='matched'?.96:missing?.34:.72,coding:i%37===0?'Conflict: fictional QBO coding differs from the bank reference':'',reason:missing?'Demo example: account identified; the opposite bank entry is missing.':'Demo example: opposite amounts, compatible bank references and dates within two days.'};
  if(state==='matched'&&i%9===0){row.existingMapped=true;row.status='Existing QBO match corroborated';}
  groups.push({id,source:row,options:[row,...(state==='suggested'&&i%2===0?[{...row,id:id+'-alternative',counterpartId:id+'-alternative-other',score:.65}]:[])]});
  if(state==='matched'&&i%5<3)reviews[id]={decision:'Reviewed',candidate_id:row.id,counterpart_id:row.counterpartId,time:'2026-09-01T09:30:00Z'};
  else if(state==='suggested'&&i%4===0)reviews[id]={decision:'Reviewed',candidate_id:row.id,counterpart_id:row.counterpartId,time:'2026-09-01T09:30:00Z'};
  else if(i%29===0)reviews[id]={decision:'Held for review',time:'2026-09-01T09:30:00Z'};
 }
 const run={id:'demo-run',status:'completed',created:'2026-09-01T08:00:00Z',updated:'2026-09-01T09:30:00Z',file_count:24,summary:{imported_rows:groups.length+groups.filter(group=>group.source.otherDate).length,duplicate_rows:0,warnings:[],timing:{processing_seconds:8.4,basis:'Fictional demonstration runtime, not a measured production result.'}}};
 return {demoBanks:accounts.map((account,index)=>({account,bank_name:['Maple Bank','Harbor Bank','Cedar Financial','Summit Bank','Prairie Bank','Cobalt Bank'][index]+' (demo)',pseudoname:['Operating','Payroll','Collections','Reserve','Vendor payments','Savings'][index]})),loading:false,groups,reviews,run,latest:run,runs:[run],unclassified:Array.from({length:6},(_,i)=>({id:'demo-unclassified-'+i,account:accounts[i%accounts.length],description:'Demo transfer requiring classification',date:`2026-0${5+i%4}-10`}))};
}

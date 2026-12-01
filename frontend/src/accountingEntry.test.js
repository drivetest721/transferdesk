import {test} from 'node:test';
import assert from 'node:assert/strict';
import {accountingEntry,postingDescription} from './accountingEntry.js';
const registry={companies:[{id:'a',code:'A',name:'Company A',customer_id:'customer'},{id:'b',code:'B',name:'Company B',customer_id:'customer'}],accounts:[{company_code:'A',last_four:'4471',name:'Chase Operating',currency:'USD'},{company_code:'B',last_four:'3307',name:'BofA Operating',currency:'USD'},{company_code:'A',last_four:'0143',name:'Savings',currency:'USD'}]};
const row={company:'A',account:'4471',amount:-80120,otherCompany:'B',otherAccount:'3307',otherAmount:80120};
const pairs=[{company_a:'b',company_b:'a',account_a:'Due to A',account_b:'Due from B'}];
test('intercompany preview uses saved orientation and balances each company',()=>{
 const result=accountingEntry(row,registry,pairs);assert.deepEqual(result.issues,[]);
 assert.deepEqual(result.lines.map(l=>[l.account,l.debit,l.credit]),[['Due from B',80120,0],['Chase Operating - 4471',0,80120],['BofA Operating - 3307',80120,0],['Due to A',0,80120]]);
 for(const company of ['Company A','Company B'])assert.equal(result.lines.filter(l=>l.company===company).reduce((n,l)=>n+l.debit-l.credit,0),0);
 const reversed=accountingEntry({...row,amount:80120,otherAmount:-80120},registry,pairs);assert.equal(reversed.lines[1].debit,80120);assert.equal(reversed.lines[0].credit,80120);
});
test('interbank preview has two bank lines and missing setup is explicit',()=>{
 const result=accountingEntry({...row,otherCompany:'A',otherAccount:'0143'},registry);assert.equal(result.lines.length,2);assert.equal(result.lines[0].credit,80120);assert.equal(result.lines[1].debit,80120);
 const missing=accountingEntry(row,registry);assert.equal(missing.issues.length,2);assert.equal(missing.lines[0].account,'Intercompany account not configured');
});
test('missing counterpart, unequal amounts and conflicting currencies cannot create a journal',()=>{
 assert.equal(accountingEntry({...row,otherAmount:null},registry,pairs).lines.length,0);
 assert.equal(accountingEntry({...row,otherAmount:12},registry,pairs).lines.length,0);
 const foreign={...registry,accounts:registry.accounts.map(a=>a.company_code==='B'?{...a,currency:'EUR'}:a)};
 assert.equal(accountingEntry(row,foreign,pairs).lines.length,0);
});

test('accounting lines retain the description belonging to their actual bank side',()=>{
 const detailed={...row,description:'Payment to Company B',otherDescription:'Receipt from Company A'};
 const cross=accountingEntry(detailed,registry,pairs);
 assert.deepEqual(cross.lines.map(line=>line.description),['Payment to Company B','Payment to Company B','Receipt from Company A','Receipt from Company A']);
 const own=accountingEntry({...detailed,otherCompany:'A',otherAccount:'0143'},registry);
 assert.deepEqual(own.lines.map(line=>line.description),['Payment to Company B','Receipt from Company A']);
});

test('proposed descriptions have one AV_ prefix and preserve typing spaces',()=>{
 assert.equal(postingDescription('Transfer out'),'AV_Transfer out');
 assert.equal(postingDescription('AV_AV_Transfer out'),'AV_Transfer out');
 assert.equal(postingDescription('Transfer '),'AV_Transfer ');
});

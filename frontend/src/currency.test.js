import test from 'node:test';
import assert from 'node:assert/strict';
import {formatMoney,transactionCurrency} from './currency.js';

test('currency displays symbols, three-digit grouping and exactly two decimal places',()=>{
 assert.equal(formatMoney(1234567,'USD'),'$1,234,567.00');
 assert.equal(formatMoney(1234567.5,'INR'),'₹1,234,567.50');
 assert.equal(formatMoney(1234,'JPY'),'¥1,234.00');
 assert.equal(formatMoney(-1234.5,'USD',{signed:true}),'−$1,234.50');
 assert.equal(formatMoney(-1234.5,'USD',{absolute:true}),'$1,234.50');
 assert.equal(formatMoney(null,'USD'),'Not available');
 assert.equal(formatMoney(1234.5),'1,234.50'); // Unknown currency must not silently become USD.
});

test('currency follows the correct bank leg and never guesses among conflicting registrations',()=>{
 const registry={accounts:[{company_code:'A',last_four:'1234',currency:'USD'},{company_code:'B',last_four:'1234',currency:'EUR'}]};
 const row={company:'A',account:'1234',otherCompany:'B',otherAccount:'1234'};
 assert.equal(transactionCurrency(row,registry),'USD');
 assert.equal(transactionCurrency(row,registry,true),'EUR');
 registry.accounts.push({company_code:'A',last_four:'1234',currency:'CAD'});
 assert.equal(transactionCurrency(row,registry),'');
});

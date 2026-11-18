import {test} from 'node:test';
import assert from 'node:assert/strict';
import {dateOnly,dateTime,dateValue} from './time.js';

test('dates include the actual weekday and preserve selected date order',()=>{
 assert.equal(dateOnly('2026-11-03'),'3 Nov 2026 - Tue');
 assert.equal(dateOnly('2026-11-04','DD/MM/YYYY'),'04/11/2026 - Wed');
 assert.equal(dateOnly('2026-11-04','YYYY-MM-DD'),'2026-11-04 - Wed');
 assert.equal(dateOnly('2026-11-04','MM/DD/YYYY'),'11/04/2026 - Wed');
 assert.equal(dateOnly(''),'Not available');
});
test('timestamp weekday follows the selected timezone at midnight boundaries',()=>{
 assert.equal(dateTime('2026-11-03T20:00:47Z','UTC'),'3 Nov 2026 - Tue, 8:00:47 PM');
 assert.equal(dateTime('2026-11-03T20:00:00Z'),'4 Nov 2026 - Wed, 1:30:00 AM');
 assert.equal(dateTime('2026-11-03T20:00:00Z','UTC'),'3 Nov 2026 - Tue, 8:00:00 PM');
});
test('audit details format nested dates without changing ordinary text or numbers',()=>{
 assert.deepEqual(dateValue({details:{opened_date:'2026-11-04'},history:['2026-11-03T20:00:00Z'],note:'Transfer on 2026-11-04',amount:200}),{details:{opened_date:'4 Nov 2026 - Wed'},history:['4 Nov 2026 - Wed, 1:30:00 AM'],note:'Transfer on 2026-11-04',amount:200});
});

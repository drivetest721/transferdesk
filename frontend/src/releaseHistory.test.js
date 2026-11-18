import test from 'node:test';
import assert from 'node:assert/strict';
import {releaseHistory,releaseDisplayVersion,sameVersion} from './releaseHistory.js';

test('display preserves the installed version without adding zero components',()=>{
 for(const version of ['1','1.0','1.0.0']){
  assert.equal(releaseDisplayVersion('1.0.0',version),version);
  assert.equal(sameVersion('1.0.0',version),true);
 }
 assert.equal(releaseDisplayVersion('1.1.0','1'),'1.1.0');
 assert.deepEqual(releaseHistory('## Version 1 | Today\n\nFirst release').map(r=>r.version),['1']);
});
test('release history sorts numeric versions newest first and preserves their notes',()=>{
 const releases=releaseHistory('## Version 1.2.0 | 1 May 2026 - Fri\n\nOlder features\n\n## Version 1.10.0 | 4 May 2026 - Mon\n\nNew features\n\n## Version 1.9.1 | 3 May 2026 - Sun\n\nEarlier fix');
 assert.deepEqual(releases.map(r=>r.version),['1.10.0','1.9.1','1.2.0']);
 assert.deepEqual(releases[0].blocks,['New features']);
 assert.deepEqual(releases[2].blocks,['Older features']);
 assert.equal(releases[2].date,'1 May 2026 - Fri');
});

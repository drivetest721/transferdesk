import test from 'node:test';
import assert from 'node:assert/strict';
import {parseRoute,routeHash} from './navigation.js';
import {canManage,canReview,roleOptions} from './roles.js';
import {settingsSections} from './settingsNavigation.js';

test('Setup guide has its own route while legacy setup links remain valid',()=>{
 assert.equal(parseRoute('#setup-guide').view,'setupGuide');
 assert.equal(routeHash('setupGuide'),'#setup-guide');
 assert.equal(parseRoute('#setup/team').section,'team');
});

test('QBO fetching has a dedicated page route',()=>{
 assert.equal(parseRoute('#qbo').view,'qbo');
 assert.equal(routeHash('qbo'),'#qbo');
});

test('all transactions has its own read-only register route',()=>{
 assert.equal(parseRoute('#transactions').view,'transactions');
 assert.equal(routeHash('transactions'),'#transactions');
});

test('legacy Settings and Administration links merge without losing their destination',()=>{
 assert.deepEqual(parseRoute('#setup/team'),{view:'settings',section:'team'});
 assert.deepEqual(parseRoute('#setup/notify'),{view:'settings',section:'notifications'});
 assert.deepEqual(parseRoute('#admin/audit'),{view:'settings',section:'audit'});
 assert.deepEqual(parseRoute('#setup/companies'),{view:'settings',section:'intercompany'});
 assert.deepEqual(parseRoute('#admin/companies'),{view:'settings',section:'companies'});
 assert.deepEqual(parseRoute('#settings/companies'),{view:'settings',section:'companies'});
 assert.equal(routeHash('admin','team'),'#settings/team');
 assert.equal(routeHash('settings','intercompany'),'#settings/intercompany');
});
test('the single Settings navigation exposes each section once for the correct role',()=>{
 const manager=settingsSections('manager').map(s=>s.id),developer=settingsSections('developer').map(s=>s.id);
 assert.equal(manager.length,new Set(manager).size);
 assert.deepEqual(manager,['profile','companies','team','intercompany','rules','notifications','audit']);
 assert.deepEqual(developer,['profile','companies','team','intercompany','rules','notifications','audit','logs']);
 assert.deepEqual(settingsSections('viewer').map(s=>s.id),manager);
 assert.deepEqual(settingsSections('reviewer').map(s=>s.id),['profile','team','intercompany','rules','notifications']);
});
test('role controls distinguish viewers, reviewers, managers and developers',()=>{
 assert.deepEqual(roleOptions,['viewer','reviewer','manager','developer']);
 assert.equal(canReview('viewer'),false);
 assert.equal(canReview('reviewer'),true);
 assert.equal(canManage('reviewer'),false);
 assert.equal(canManage('manager'),true);
 assert.equal(canManage('developer'),true);
});

test('notification bell destination has its own page route',()=>{assert.equal(routeHash('notifications'),'#notifications');assert.equal(parseRoute('#notifications').view,'notifications');});

test('dashboard is the default home and retains its own route',()=>{assert.equal(parseRoute('').view,'dashboard');assert.equal(routeHash('dashboard'),'#dashboard');assert.equal(parseRoute('#dashboard').view,'dashboard');});

test('all public page routes round-trip and invalid links return to the dashboard',()=>{
 for(const view of ['dashboard','review','transactions','activity','import','qbo','setupGuide','workflow','changelog','notifications']){
  assert.equal(parseRoute(routeHash(view)).view,view);
 }
 for(const section of settingsSections('developer').map(item=>item.id)){
  assert.deepEqual(parseRoute(routeHash('settings',section)),{view:'settings',section});
 }
 assert.equal(parseRoute('#does-not-exist').view,'dashboard');
 assert.equal(routeHash('does-not-exist'),'#dashboard');
});

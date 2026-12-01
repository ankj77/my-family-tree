var assert = require('assert');
var admin = require('../web/admin.js');

assert.strictEqual(admin.esc('<x>'), '&lt;x&gt;');
assert.strictEqual(admin.describe({ before: { born: null }, after: { born: '1991' } }), 'born: — → 1991');
assert.strictEqual(admin.describe({ before: { a: 1, b: 2 }, after: { a: 1, b: 3 } }), 'b: 2 → 3');
assert.strictEqual(admin.describe({ before: null, after: { username: 'neha' } }), 'username: — → neha');
assert.strictEqual(admin.describe({ before: { name: 'X' }, after: null }), '');
assert.strictEqual(admin.logPath(''), '/change-log?limit=100');
assert.strictEqual(admin.logPath('a b'), '/change-log?limit=100&person_id=a%20b');
assert.strictEqual(admin.villageTitle({ name: 'Kakroi', district: 'Sonipat', state: 'Haryana' }),
  'Kakroi — District Sonipat · State Haryana');
assert.strictEqual(admin.villageTitle({ name: 'Chirag Dilli', district: null, state: 'Delhi' }), 'Chirag Dilli — State Delhi');
assert.strictEqual(admin.villageTitle({ name: 'Aanwali', district: null, state: null }), 'Aanwali');
assert.deepStrictEqual(admin.guestLogin({ username: '', password: '', minutes: '5', scope: 'family', family_id: 'bakheta' }),
  { minutes: 5, scope: 'family', family_id: 'bakheta' });
assert.deepStrictEqual(admin.guestLogin({ username: '', password: '', minutes: '5', scope: 'reader', family_id: 'bakheta' }),
  { minutes: 5, scope: 'reader' });
assert.strictEqual(admin.logPath('', 'logins'), '/change-log?limit=100&kind=logins');
assert.strictEqual(admin.localTime('2026-10-09T10:53:00').length, 16);
var t0 = Date.UTC(2026, 9, 9, 10, 0, 0);
assert.strictEqual(admin.timeLeft('2026-10-09T10:04:32', t0), '4:32 left');
assert.strictEqual(admin.timeLeft('2026-10-09T10:00:05', t0), '0:05 left');
assert.strictEqual(admin.timeLeft('2026-10-09T09:59:00', t0), 'Ended');
assert.strictEqual(admin.roleList({ username: null, roles: [] }), '—');
assert.strictEqual(admin.roleList({ username: 'amit', roles: [] }), 'Family reader');
assert.strictEqual(admin.roleList({ username: 'mohan', roles: ['Global admin', 'Family admin (Ram)'] }), 'Global admin, Family admin (Ram)');
console.log('admin_check ok');
var options = [['bakheta', 'Bakheta'], ['pugthala', 'Pugthala']];
assert.deepStrictEqual(admin.nameableFamilies({ is_global: true, roles: [] }, options), options);
assert.deepStrictEqual(admin.nameableFamilies({ is_global: false, roles: [{ scope: 'family', scope_id: 'pugthala' }] }, options),
  [['pugthala', 'Pugthala']]);
assert.deepStrictEqual(admin.nameableFamilies({ is_global: false, roles: [] }, options), []);
var bak = { families: [{ id: 'bakheta', nickname: 'Old' }, { id: 'other', nickname: null }] };
assert.deepStrictEqual(admin.nicknameChanges(bak, { 'nick:bakheta': 'New', 'nick:other': '' }), [['bakheta', 'New']]);
assert.deepStrictEqual(admin.nicknameChanges(bak, { 'nick:bakheta': '', 'nick:other': 'Vakil' }),
  [['bakheta', null], ['other', 'Vakil']]);
assert.deepStrictEqual(admin.nicknameChanges(bak, { 'nick:bakheta': 'Old' }), []);
assert.deepStrictEqual(admin.addVillage({ name: 'Sonipat', district: '', state: 'Haryana', root_name: '', nickname: '' }),
  { path: '/villages', body: { name: 'Sonipat', district: null, state: 'Haryana' } });
assert.deepStrictEqual(admin.addVillage({ name: 'Sonipat', district: '', state: 'Haryana', root_name: 'Lala Ji', nickname: 'Lala ji wale' }),
  { path: '/families', body: { name: 'Sonipat', district: null, state: 'Haryana', root_name: 'Lala Ji', nickname: 'Lala ji wale' } });
assert.ok(admin.addVillage({ name: 'Sonipat', state: 'Haryana', root_name: '', nickname: 'X' }).error);

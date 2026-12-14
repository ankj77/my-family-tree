var assert = require('assert');
var api = require('../web/api.js');

var villages = [
  { id: 'bakheta', families: [{ id: 'bakheta' }, { id: 'jain' }] },
  { id: 'pugthala', families: [{ id: 'pugthala' }] }
];
assert.strictEqual(api.pickFamily('pugthala', 'jain', 'bakheta', villages), 'pugthala');
assert.strictEqual(api.pickFamily('gone', 'jain', 'bakheta', villages), 'bakheta');
assert.strictEqual(api.pickFamily(null, 'jain', null, villages), 'jain');
assert.strictEqual(api.pickFamily(null, null, 'bakheta', villages), 'bakheta');
assert.strictEqual(api.pickFamily(null, null, null, villages), 'bakheta');
assert.strictEqual(api.pickFamily(null, null, null, []), null);

var attrs = {};
var input = { type: 'password' };
var button = { textContent: 'Show', setAttribute: function (k, v) { attrs[k] = v; } };
api.togglePassword(input, button);
assert.strictEqual(input.type, 'text');
assert.strictEqual(button.textContent, 'Hide');
assert.strictEqual(attrs['aria-pressed'], 'true');
assert.strictEqual(attrs['aria-label'], 'Hide password');
api.togglePassword(input, button);
assert.strictEqual(input.type, 'password');
assert.strictEqual(button.textContent, 'Show');
assert.strictEqual(attrs['aria-pressed'], 'false');

assert.strictEqual(api.urlFor('bakheta'), '?family=bakheta');
assert.strictEqual(api.urlFor('bal pabana', 'a&b'), '?family=bal%20pabana&person=a%26b');

assert.strictEqual(api.base('localhost'), 'http://localhost:5001');
assert.strictEqual(api.base('jainparivar.online'), 'https://api.jainparivar.online');

assert.strictEqual(api.firstHindi(['SUCCESS', [['Gautam', ['गौतम', 'गौत्तम'], [], {}]]]), 'गौतम');
assert.strictEqual(api.firstHindi(['FAILED_TO_PROCESS']), '');
assert.strictEqual(api.firstHindi(null), '');
assert.ok(api.hindiUrl('Ram Krishan').indexOf('text=Ram%20Krishan') > 0);
assert.strictEqual(api.treeLabel({ name: 'Pathri' }, { name: 'Jain', root_name: 'Ram Lal' }), 'Pathri · Ram Lal');
assert.strictEqual(api.treeLabel({ name: 'Pathri' }, { name: 'Jain', root_name: null }), 'Pathri · Jain');
assert.strictEqual(api.treeLabel({ name: 'Pathri' }, { name: 'Jain', root_name: 'Ram Lal', known_name: 'Kanwar Sen' }),
  'Pathri · Kanwar Sen');
assert.strictEqual(api.treeLabelHtml({ name: 'A<b>' }, { name: 'X', root_name: 'Ram' }), '<b>A&lt;b&gt;</b> · Ram');
assert.strictEqual(api.timeLeft('2026-10-09T10:04:32', Date.UTC(2026, 9, 9, 10, 0, 0)), '4:32 left');
assert.strictEqual(api.timeLeft('2026-10-09T09:00:00', Date.UTC(2026, 9, 9, 10, 0, 0)), '');
assert.strictEqual(api.roleText({ guest: true, is_global: false, roles: [] }), 'Guest (view only)');
assert.strictEqual(api.roleText({ is_global: true, roles: [] }), 'Global admin');
assert.strictEqual(api.roleText({ is_global: false, roles: [{ scope: 'family' }] }), 'Family admin');
assert.strictEqual(api.roleText({ is_global: false, roles: [] }), 'Family reader');
assert.strictEqual(api.roleText({ is_global: false, roles: [{ scope: 'reader' }] }), 'Global reader');

var loggedOut = 0;
api.root = 'http://x';
api.onLoggedOut = function () { loggedOut++; };
global.fetch = function (url, options) {
  assert.strictEqual(url, 'http://x/people/amit');
  assert.strictEqual(options.credentials, 'include');
  assert.strictEqual(options.headers['Content-Type'], 'application/json');
  return Promise.resolve({ ok: false, status: 401, text: function () { return Promise.resolve('{"error":"Please log in"}'); } });
};
api.call('PATCH', '/people/amit', { born: '1990' }).then(function () {
  assert.fail('should reject');
}, function (err) {
  assert.strictEqual(err.status, 401);
  assert.strictEqual(err.message, 'Please log in');
  assert.strictEqual(loggedOut, 1);
  global.fetch = function () {
    return Promise.resolve({ ok: false, status: 502, text: function () { return Promise.resolve('<html>Bad gateway</html>'); } });
  };
  return api.call('GET', '/me').then(function () { assert.fail('should reject'); }, function (e) {
    assert.strictEqual(e.message, 'Request failed (502)');
    assert.strictEqual(loggedOut, 1);
    console.log('api_check ok');
  });
}).catch(function (e) { console.error(e); process.exit(1); });

var other = api.otherTrees([
  { id: 'amit', name: 'Amit', home_family: 'bakheta' },
  { id: 'bash', name: 'Bash', name_hi: 'बश', home_family: 'pugthala', relation: 'son of Ram', village: 'Pugthala' },
  { id: 'far', name: 'Far', home_family: 'hidden', relation: '', village: 'Kakroi' },
  { id: 'shown', name: 'Shown', home_family: 'kakroi' }
], [{ name: 'Pugthala', families: [{ id: 'pugthala', root_name: 'Bash' }] },
    { name: 'Bakheta', families: [{ id: 'bakheta', root_name: 'Ram' }] }], 'bakheta', { shown: true });
assert.deepStrictEqual(other, [
  { id: 'bash', name: 'Bash', name_hi: 'बश', tree: 'son of Ram · Pugthala · Bash', url: '?family=pugthala&person=bash' }
]);
assert.strictEqual(api.who({ relation: 'son of Vijay · husband of Ridhi', village: 'Bakheta' }), 'son of Vijay · husband of Ridhi · Bakheta');
assert.strictEqual(api.who({ relation: '', village: null }), 'Village not recorded');
assert.strictEqual(api.linkTreeUrl('a b', 'c'), '?la=a%20b&lb=c');
assert.strictEqual(api.needsOwnVillage({ guest: false, home_family: null }, null), true);
assert.strictEqual(api.needsOwnVillage({ guest: false, home_family: null }, 'bakheta'), false);
assert.strictEqual(api.needsOwnVillage({ guest: false, home_family: 'bakheta' }, null), false);
assert.strictEqual(api.needsOwnVillage({ guest: true, home_family: null }, null), false);
assert.strictEqual(api.familyName({ name: 'Bakheta', root_name: 'Ram', known_name: null, nickname: null }), 'Ram');
assert.strictEqual(api.familyName({ name: 'Bakheta', root_name: 'Ram', known_name: 'Seth Das', nickname: null }), 'Seth Das');
assert.strictEqual(api.familyName({ name: 'Bakheta', root_name: 'Ram', known_name: 'Seth Das', nickname: 'Vakil sahab wale' }), 'Vakil sahab wale');
assert.strictEqual(api.needsNamePrompt({ can_name: true, known_name: null, nickname: null }), true);
assert.strictEqual(api.needsNamePrompt({ can_name: true, known_name: 'Seth Das', nickname: null }), false);
assert.strictEqual(api.needsNamePrompt({ can_name: false, known_name: null, nickname: null }), false);

(function () {
  var edges = [
    { from: 'vijay', to: 'ankur', label: 'son' }, { from: 'kanwar', to: 'vijay', label: 'son' },
    { from: 'chand', to: 'kanwar', label: 'son' }, { from: 'chand', to: 'jug', label: 'son' },
    { from: 'jug', to: 'praveen', label: 'son' }, { from: 'praveen', to: 'pushkar', label: 'son' }
  ];
  var ids = ['ankur', 'vijay', 'kanwar', 'chand', 'jug', 'praveen', 'pushkar'];
  var nest = api.nestLink(ids, edges);
  assert.deepStrictEqual(nest.roots, ['chand']);
  assert.deepStrictEqual(nest.children.chand, ['kanwar', 'jug']);
  assert.deepStrictEqual(nest.children.vijay, ['ankur']);

  var married = api.nestLink(['ankur', 'ridhi', 'ram', 'neha'], [
    { from: 'ankur', to: 'ridhi', label: 'married' }, { from: 'ram', to: 'ridhi', label: 'daughter' },
    { from: 'ram', to: 'neha', label: 'daughter' }
  ]);
  assert.deepStrictEqual(married.roots, ['ram']);
  assert.deepStrictEqual(married.children.ram, ['ridhi', 'neha']);
  assert.deepStrictEqual(married.spouse, { ridhi: 'ankur' });

  var crossed = api.nestLink(['praveen', 'jug', 'naresh', 'simpy', 'amit', 'shashi', 'om', 'mukesh', 'sneh'], [
    { from: 'jug', to: 'praveen', label: 'son' }, { from: 'jug', to: 'naresh', label: 'son' },
    { from: 'naresh', to: 'simpy', label: 'daughter' }, { from: 'simpy', to: 'amit', label: 'married' },
    { from: 'shashi', to: 'amit', label: 'son' }, { from: 'om', to: 'shashi', label: 'daughter' },
    { from: 'om', to: 'mukesh', label: 'son' }, { from: 'mukesh', to: 'sneh', label: 'married' }
  ]);
  assert.deepStrictEqual(crossed.roots, ['jug', 'om']);
  assert.deepStrictEqual(crossed.children.naresh, ['simpy']);
  assert.deepStrictEqual(crossed.children.shashi, ['amit']);
  assert.deepStrictEqual(crossed.children.om, ['shashi', 'mukesh']);
  assert.deepStrictEqual(crossed.spouse, { mukesh: 'sneh' });
  assert.deepStrictEqual(crossed.bridges, [['simpy', 'amit']]);
})();

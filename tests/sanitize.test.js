// node tests/sanitize.test.js
const assert = require('assert');
global.window = global; global.location = { href: 'https://vaultfantasy.com/' };
let called = [];
global.fetch = function (input) { called.push(String(input)); return Promise.resolve({ json() { return Promise.resolve(JSON.parse(global.__body)); } }); };
require('../auth/vault-sanitize.js');
const S = window.VaultSanitize;

// 1. the attack strings
const attacks = [
  '<img src=x onerror=alert(1)>',
  '"><script>alert(1)</script>',
  "');alert(1);//",
  '&#39;);alert(1);//',
  '&lt;img src=x onerror=alert(1)&gt;',
  '` + alert(1) + `',
  '\\\'); alert(1);//',
];
for (const a of attacks) {
  const out = S.clean({ team_name: a, display_name: a, name: a }).team_name;
  assert(!/[<>"'`\\]/.test(out), 'unsafe char left in: ' + JSON.stringify(out));
  assert(!/&(#|[a-z]+;)/i.test(out), 'entity left in: ' + JSON.stringify(out));
}
// 2. ordinary names read the same
for (const n of ['The Champs', 'A&B Dynasty', 'Zeke 2.0', 'Team (Gary)', 'Los Pollos Hermanos #1']) {
  assert.strictEqual(S.clean({ team_name: n }).team_name, n);
}
assert.strictEqual(S.clean({ team_name: "Jacob's Team" }).team_name, 'Jacob’s Team'); // apostrophe softened in name fields
// 3. player names keep their apostrophe in non-name fields (matched against our own data)
assert.strictEqual(S.clean({ metadata: { first_name: "D'Andre", last_name: "Swift" } }).metadata.first_name, "D'Andre");
assert.strictEqual(S.clean({ full_name: "Ja'Marr Chase" }).full_name, "Ja'Marr Chase");
// 4. nested + arrays, idempotent
const data = [{ metadata: { team_name: '<b>x</b>' } }, { users: [{ display_name: '<i>y' }] }];
S.clean(data); const once = JSON.stringify(data); S.clean(data);
assert.strictEqual(JSON.stringify(data), once);
assert(!/[<>]/.test(once));
// 5. fetch: cleaned for Sleeper, untouched elsewhere and for the player table
(async () => {
  global.__body = JSON.stringify({ display_name: '<img src=x onerror=alert(1)>' });
  let r = await (await fetch('https://api.sleeper.app/v1/user/abc')).json();
  assert(!/[<>]/.test(r.display_name));
  r = await (await fetch('https://example.com/x')).json();
  assert(/</.test(r.display_name), 'other hosts must be untouched');
  r = await (await fetch('https://api.sleeper.app/v1/players/nfl')).json();
  assert(/</.test(r.display_name), 'player table is skipped');
  console.log('sanitize tests passed');
})().catch(e => { console.error(e); process.exit(1); });

/* NBA Plays tab after the 2026-12-19 rules cleanup: the main By rule table, the rule tabs and the All row follow the two active rules (M6 Edge, 7 Presets);
   Rule C, Rebounds A, A+, 5/5 signal, Assists A- over and Before rule C sit in a collapsed Archived rules drawer and never count in All.
   Old (all rules) versus new (active only) totals are the live ledger's, built here as rows that reproduce each rule's W-L and units exactly.
   run: node --test tests/nba_plays_active_rules.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const read = f => fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8');
const MINUS = '-';

function load(f) {
  const h = read(f);
  const a = h.indexOf('const NPL_ACTIVE = '), b = h.indexOf('const nplDay = ');
  const c = h.indexOf('function nplStats(rs){'), d = h.indexOf('// The Polymarket bot', c);
  const ctx = { window: { V2Gates: { GATES: { NBA_FAIR_SINCE: 1793750400 } } }, MINUS, esc: x => String(x) };
  vm.createContext(ctx);
  vm.runInContext(h.slice(a, b) + h.slice(c, d) + ';this.api={NPL_ACTIVE,NPL_RULES,NPL_ARCH,NPL_RN,NPL_NOTE,nplRule,nplBot,smActive,nplStats}', ctx);
  return ctx.api;
}

/* Live ledger, Dec 19 2026 (old By rule table): rule -> [wins, losses, units, rows with a close and their mean CLV]. */
const LIVE = {
  rule_c: [34, 33, 1.60], 'nba-aplus': [0, 0, 0], 'nba-reb-a': [32, 23, 4.56], 'nba-sig5': [9, 7, -1.76], 'nba-ast-a': [0, 2, -2.00],
  'nba-m6-edge': [22, 15, 3.69], 'nba-7preset': [0, 0, 0], early: [8, 2, 6.48],
};
const KEY = { rule_c: { firstSeen: 1793750400 + 10 }, early: { firstSeen: 1793750400 - 10 } };
function rowsFor(rule, [w, l, u]) {
  const out = [], base = { sport: 'nba', kind: 'prop', ...(KEY[rule] || { rule, firstSeen: 1796000000 }) };
  for (let i = 0; i < w; i++) out.push({ ...base, id: rule + 'w' + i, status: 'won', units: i === 0 ? +(u + l - (w - 1)).toFixed(2) : 1 });
  for (let i = 0; i < l; i++) out.push({ ...base, id: rule + 'l' + i, status: 'lost', units: -1 });
  return out;
}
const ALL = Object.entries(LIVE).flatMap(([k, v]) => rowsFor(k, v));

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('active rules and archived rules are fixed in ' + f, () => {
    const A = load(f);
    assert.deepEqual([...A.NPL_ACTIVE], ['nba-m6-edge', 'nba-7preset']);
    assert.deepEqual([...A.NPL_RULES.map(r => r[1])], ['All plays', 'M6 Edge', '7 Presets'], 'the main rule tabs: only the active rules');
    assert.deepEqual([...A.NPL_ARCH.map(r => r[1])], ['Rule C', 'Rebounds A', 'A+', '5/5 signal', 'Assists A- over', 'Before rule C']);
    for (const [k, n] of A.NPL_ARCH) assert.equal(A.NPL_RN[k], n, 'archived names stay resolvable for tags');
    assert.ok(!A.NPL_RULES.some(r => A.NPL_ARCH.some(x => x[0] === r[0])), 'no archived rule in the main tabs');
    const bot = r => A.nplBot({ ...ALL.find(p => A.nplRule(p) === r) || { sport: 'nba', kind: 'prop', rule: r, firstSeen: 1796000000 } });
    assert.equal(bot('nba-m6-edge'), true); assert.equal(bot('nba-7preset'), true);
    assert.equal(bot('rule_c'), false, 'Rule C is not traded'); assert.equal(bot('nba-reb-a'), false, 'Rebounds A is not traded');
  });

  test('old versus new totals: All sums only the active rules (' + f + ')', () => {
    const A = load(f), st = rs => A.nplStats(rs), fmt = s => `${s.w}-${s.l} ${s.u >= 0 ? '+' : ''}${s.u.toFixed(2)}u ${(s.roi * 100).toFixed(1)}% ${s.n}`;
    assert.equal(fmt(st(ALL)), '105-82 +12.57u 6.7% 187', 'old All (every rule)');
    const act = ALL.filter(p => A.NPL_ACTIVE.includes(A.nplRule(p))), arch = ALL.filter(p => !A.NPL_ACTIVE.includes(A.nplRule(p)));
    assert.equal(fmt(st(act)), '22-15 +3.69u 10.0% 37', 'new All (M6 Edge + 7 Presets)');
    assert.equal(fmt(st(arch)), '83-67 +8.88u 5.9% 150', 'archived rules together, not in All');
    assert.equal(act.length + arch.length, ALL.length, 'no row is dropped, only moved');
    const by = Object.fromEntries(Object.keys(LIVE).map(k => [k, fmt(st(ALL.filter(p => A.nplRule(p) === k)))]));
    assert.equal(by['nba-m6-edge'], '22-15 +3.69u 10.0% 37'); assert.equal(by['nba-7preset'].slice(0, 8), '0-0 +0.0');
    assert.equal(by.rule_c, '34-33 +1.60u 2.4% 67'); assert.equal(by['nba-reb-a'], '32-23 +4.56u 8.3% 55');
    assert.equal(by['nba-sig5'], '9-7 -1.76u -11.0% 16'); assert.equal(by['nba-ast-a'], '0-2 -2.00u -100.0% 2'); assert.equal(by.early, '8-2 +6.48u 64.8% 10');
    assert.equal(st(ALL.filter(p => A.nplRule(p) === 'nba-7preset')).roi, null, '7 Presets starts at 0-0 with no ROI');
  });

  test('smActive keeps NBA game lines and only the active prop rules (' + f + ')', () => {
    const A = load(f);
    assert.equal(A.smActive({ kind: 'book', sport: 'nba', firstSeen: 1796000000 }), true);
    assert.equal(A.smActive({ kind: 'prop', rule: 'nba-m6-edge' }), true);
    assert.equal(A.smActive({ kind: 'prop', rule: 'nba-7preset' }), true);
    for (const rule of ['nba-reb-a', 'nba-aplus', 'nba-sig5', 'nba-ast-a']) assert.equal(A.smActive({ kind: 'prop', rule, firstSeen: 1796000000 }), false, rule);
    assert.equal(A.smActive({ kind: 'prop', firstSeen: 1793750400 + 5 }), false, 'an untagged row is Rule C');
    assert.equal(A.smActive({ kind: 'prop', firstSeen: 1793750400 - 5 }), false, 'an untagged older row is Before rule C');
  });

  test('renderPlays reads the active set for the table and a collapsed archive drawer (' + f + ')', () => {
    const h = read(f), a = h.indexOf('function renderPlays(){'), r = h.slice(a, h.indexOf('function nplRail', a));
    assert.match(r, /const all = SMP\.play\.filter\([^\n]*NPL_ACTIVE\.includes\(nplRule\(p\)\)\)/, 'main set = active rules');
    assert.match(r, /const arch = \(SMP\.all \|\| SMP\.play\)\.filter\([^\n]*!NPL_ACTIVE\.includes/, 'drawer reads the archived rows');
    assert.match(r, /aon = !!NPL\.opened\.arch/, 'collapsed unless the user opened it');
    assert.match(r, /aria-expanded="\$\{aon\}"/);
    assert.match(r, /ARCHIVED RULES/); assert.match(r, /Archived history stays preserved in the data/);
    assert.match(r, /id="nplref"[\s\S]*\$\{pickDrawer\}\$\{oldDrawer\}\$\{archDrawer\}/, 'the reference and archive drawers sit together below the record');
    assert.match(r, /NPL_ARCH\.map\(/); assert.match(r, /const rules = NPL_RULES\.filter\(r => r\[0\] !== 'all'\)/);
    assert.doesNotMatch(r, /\u2014/, 'no em dash in the Plays copy');
    // the record, By rule and By day read only the bot's confirmed bets; the picks table reads `cur`; none read the archive
    assert.match(r, /const BT = nvBought\(\)/); assert.match(r, /rs = BT\.filter\(inF\)/); assert.match(r, /const sett = rs\.filter\(/);
    assert.match(r, /const cur = all\.filter\(p => !nplOld\(p\)\), old = all\.filter\(nplOld\)/, 'the two rules stay apart');
    assert.match(r, /A = nvStats\(BT\)/); assert.match(r, /cS = nplStats\(cur\)/); assert.match(r, /oS = nplStats\(old\)/);
    const afterArch = r.slice(r.indexOf('const archRows'));
    assert.ok(!/\barch\b\.(filter|map)/.test(afterArch.slice(afterArch.indexOf('// by day'))), 'nothing after the drawer reads the archive');
  });
}

test('the Summary and Track pages: the Summary record is the active set, the Track Nov 3 card is the whole ledger', () => {
  const h = read('ui/projections.template.html');
  assert.match(h, /SMP\.play = SMP\.all\.filter\(smActive\)/);
  assert.match(h, /const S = \(SMP\.all \|\| SMP\.play \|\| \[\]\)\.filter\(p => p\.kind === 'prop'/);
  assert.match(h, /every rule, archived ones included/);
});

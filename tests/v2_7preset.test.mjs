/* nba-7preset (sharp-money/v2/gates.js Plays rules block): forward-only, the presets stored on the row, the configurable nightly and per-player caps,
   history untouched. The preset evaluation itself is tested in tests/test_nba_7preset.py (it lives in Python, nba/scripts/prop_rules.py).
   run: node --test tests/v2_7preset.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { logPlays, stampLedgerCaps } from '../scripts/track-v2-plays.mjs';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const gates = createRequire(import.meta.url)(path.join(ROOT, 'sharp-money', 'v2', 'gates.js'));
const G = gates.GATES;
G.NBA_SHARED_CAP_SINCE = Infinity;   // these tests cover the 7 Presets rule's own caps; the shared cap is tests/v2_shared_cap.test.mjs
const NOW = 1_800_000_000, TIP = NOW + 600;
const DK = (line, o, u) => ['DraftKings', line, o, u, line, '+100', NOW - 900], PIN = (line, o, u) => ['Pinnacle', line, o, u, line, '-110', NOW - 900];
const withCaps = (cap, per, fn) => { const a = [G.PRESET7_NIGHTLY_CAP, G.PRESET7_MAX_PER_PLAYER]; G.PRESET7_NIGHTLY_CAP = cap; G.PRESET7_MAX_PER_PLAYER = per; try { fn() } finally { [G.PRESET7_NIGHTLY_CAP, G.PRESET7_MAX_PER_PLAYER] = a } };

/* specs: [{ pid, stat, ids, pts, edge, agree?, am?, side?, g?, pcal?, grade? }]. Every prop is at -110 with no reference edge, so only a rule can make it a Play. */
function board(specs, tip = TIP) {
  const N = {
    t: NOW, src_ok: { kalshi: { ok: NOW - 60 }, pinnacle: { ok: NOW - 60 }, espn: { ok: NOW - 60 } },
    games: [{ id: 'g1', tip, away: 'DET', home: 'BOS' }], players: {}, outs: [], novig: { asof: NOW - 30, props: {} }, props: [], rules: { v: 1, t: NOW - 60, rows: {} },
  };
  for (const sp of specs) {
    const g = sp.g || 'g1', sd = sp.side || 'o';
    N.players[sp.pid] = ['P7 ' + sp.pid, 'BOS', null, 's'];
    N.props.push({ p: sp.pid, s: sp.stat, g, kal: [[10.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [DK(10.5, sp.am || '-110', sp.am || '-110'), PIN(10.5, '-105', '-105')] });
    const row = [10.5, sd.toUpperCase(), 2, 0, 'B', sd.toUpperCase(), 0.05, sp.grade || 'B', sd.toUpperCase(), sp.pcal != null ? sp.pcal : 0.5];
    row[10] = { [sd]: { ids: sp.ids, pts: sp.pts == null ? 5 : sp.pts, ...(sp.agree != null ? { agree: sp.agree } : {}), edge: sp.edge == null ? 0.02 : sp.edge } };
    N.rules.rows[g + '|' + sp.pid + '|' + sp.stat] = row;
  }
  return N;
}
const build = (N, L = null, now = NOW) => gates.build({ N, L, now, D: { games: [] }, P: null, T: null, E: null });
const p7 = r => r.all.filter(c => /^P7 /.test(c.title) && c.tier === 'play' && c.rule === 'nba-7preset');
const all7 = r => r.all.filter(c => /^P7 /.test(c.title));

test('a preset match makes an nba-7preset Play, tagged, with the presets kept on the candidate and on the logged row', () => {
  const r = build(board([{ pid: 31, stat: 'pts', ids: ['pts_am_lean_even', 'ctx_un_am_l1'], pts: 6, edge: 0.03 }]));
  const [c] = p7(r);
  assert.ok(c, 'plays'); assert.deepEqual(c.rules, ['nba-7preset']); assert.equal(c.presetCount, 2);
  const L = { plays: {} };
  const ids = logPlays(L, r.cand, NOW, {});
  const row = L.plays[ids[0]];
  assert.equal(row.rule, 'nba-7preset'); assert.deepEqual(row.presets, ['pts_am_lean_even', 'ctx_un_am_l1']); assert.equal(row.presetCount, 2);
  assert.equal(row.first.p7Pts, 6); assert.equal(row.first.p7Edge, 0.03);
});

test('only the matched side is a preset play, and a row with no preset block is not one', () => {
  const N = board([{ pid: 31, stat: 'pts', ids: ['ctx_un_am_l1'], side: 'u' }]);
  const r = build(N);
  assert.deepEqual(p7(r).map(c => c.side), ['under'], 'only the side the presets matched plays; the over at the same line does not');
  const N2 = board([{ pid: 32, stat: 'pts', ids: ['ctx_un_am_l1'] }]); N2.rules.rows['g1|32|pts'].length = 10;
  assert.equal(p7(build(N2)).length, 0);
});

test('forward-only: before NBA_7PRESET_SINCE nothing carries the tag, and an older stored row is held out of the record', () => {
  const since = G.NBA_7PRESET_SINCE;
  try {
    G.NBA_7PRESET_SINCE = NOW + 1;
    assert.equal(p7(build(board([{ pid: 31, stat: 'pts', ids: ['ctx_un_am_l1'] }]))).length, 0);
  } finally { G.NBA_7PRESET_SINCE = since }
  const old = { id: 'o', sport: 'nba', kind: 'prop', status: 'won', start: since - 86400, firstSeen: since - 86400 - 600, first: { price: { p: 0.52 }, refs: [] }, rule: 'nba-7preset' };
  assert.ok(gates.heldBack(old).includes('rule'), 'a row older than the start cannot be tagged');
  assert.ok(!gates.heldBack({ ...old, firstSeen: since + 5, start: since + 900 }).includes('rule'));
});

test('chosen defaults: top 8 a night, 1 per player, -233 price cap (0.70)', () => {
  assert.equal(G.PRESET7_NIGHTLY_CAP, 8); assert.equal(G.PRESET7_MAX_PER_PLAYER, 1); assert.equal(G.PRESET7_MAX_PRICE_P, 0.70);
  const specs = Array.from({ length: 12 }, (_, i) => ({ pid: 40 + i, stat: 'pts', ids: ['ctx_un_am_l1'] }));
  assert.equal(p7(build(board(specs))).length, 8, 'twelve candidates, eight slots');
  withCaps(null, null, () => assert.equal(p7(build(board(specs))).length, 12, 'null still means no limit'));
  const two = [{ pid: 90, stat: 'pts', ids: ['a'] }, { pid: 90, stat: 'reb', ids: ['a', 'b'] }];
  assert.deepEqual(p7(build(board(two))).map(c => c.row.mkt), ['reb'], 'one per player, the Multi wins');
});

test('price cap: -233 (0.6997) and shorter plays, -234 (0.7006) does not, no stored price does not', () => {
  const pr = am => p7(build(board([{ pid: 91, stat: 'pts', ids: ['a'], am }])));
  assert.equal(pr('-233').length, 1, '-233 passes (0.6997)');
  assert.equal(pr('-200').length, 1);
  assert.equal(pr('-234').length, 0, '-234 is 0.7006: over the cap');
  assert.equal(pr('-300').length, 0);
  withCaps(8, 1, () => {
    const g = G.PRESET7_MAX_PRICE_P; G.PRESET7_MAX_PRICE_P = 110 / 210;
    try { assert.equal(pr('-110').length, 1, 'exactly the cap passes (<=, 1e-9 tolerance)') } finally { G.PRESET7_MAX_PRICE_P = g }
  });
  const r = build(board([{ pid: 92, stat: 'pts', ids: ['a'], am: '-250' }]));
  assert.ok(!all7(r).some(c => (c.rules || []).includes('nba-7preset') || c.rule === 'nba-7preset'), 'a capped-out price is not tagged nba-7preset at all');
});

test('Agree sits between presets matched and grade points; missing agree counts as 0', () => {
  withCaps(2, 1, () => {
    const r = build(board([
      { pid: 81, stat: 'pts', ids: ['a'], agree: 4, pts: 4, edge: 0.01 },           // single preset, agree 4: beats grade 7 with agree 2
      { pid: 82, stat: 'pts', ids: ['a'], agree: 2, pts: 7, edge: 0.09 },
      { pid: 83, stat: 'pts', ids: ['a'], pts: 7, edge: 0.09 },                    // no agree stored: 0, last
      { pid: 84, stat: 'pts', ids: ['a', 'b'], agree: 0, pts: 4, edge: 0 },         // Multi still outranks any agree
    ]));
    assert.deepEqual(p7(r).map(c => c.row.pid).sort(), ['nba:81', 'nba:84']);
  });
  const mk = (id, agree) => ({ id, sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: Math.max(TIP - 600, G.NBA_7PRESET_SINCE + 1), rule: 'nba-7preset', presetCount: 1,
    first: { price: { p: 0.52 }, p7Agree: agree, p7Pts: 5, p7Edge: 0.02 }, prop: { pid: 'nba:' + id, mkt: 'pts', side: 'over', line: 10.5 } });
  const rows = Array.from({ length: 9 }, (_, i) => mk('r' + i, i === 0 ? undefined : i));
  const out = gates.capOut(rows);
  assert.deepEqual([...out], ['r0'], 'the stored cap of 8 drops the row with no p7Agree (ranks as 0)');
});

test('nightly cap and per-player cap: ranked by presets matched, then grade points, then edge', () => {
  withCaps(3, 1, () => {
    const r = build(board([
      { pid: 51, stat: 'pts', ids: ['a'], pts: 7, edge: 0.09 },              // single preset: ranks below every Multi
      { pid: 52, stat: 'pts', ids: ['a', 'b'], pts: 5, edge: 0.02 },
      { pid: 53, stat: 'pts', ids: ['a', 'b'], pts: 6, edge: 0.01 },         // Multi, higher grade than 52
      { pid: 54, stat: 'pts', ids: ['a', 'b'], pts: 6, edge: 0.04 },         // Multi, same grade as 53, better edge
      { pid: 55, stat: 'reb', ids: ['a', 'b', 'c'], pts: 5, edge: 0 },       // three presets: first
      { pid: 55, stat: 'pts', ids: ['a', 'b'], pts: 7, edge: 0.1 },          // second prop on player 55: held by the per-player cap
    ]));
    const names = p7(r).map(c => c.row.pid + ':' + c.row.mkt).sort();
    assert.deepEqual(names, ['nba:54:pts', 'nba:55:reb', 'nba:53:pts'].sort());
    const out = all7(r).filter(c => c.p7Capped);
    assert.equal(out.length, 3); assert.ok(out.every(c => c.tier === 'pass'));
    assert.match(out.find(c => c.row.pid === 'nba:55' && c.row.mkt === 'pts').reasons[0], /per player/);
  });
});

test('only a null cap means no limit: a cap of 0 plays nothing', () => {
  withCaps(0, null, () => assert.equal(p7(build(board([{ pid: 31, stat: 'pts', ids: ['a'] }]))).length, 0));
});

test('already-logged preset plays hold their slots and their players', () => {
  withCaps(2, 1, () => {
    const L = { plays: { x: { id: 'x', sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: NOW - 60, rule: 'nba-7preset', presetCount: 1,
      first: { price: { p: 0.5238 } }, prop: { pid: 'nba:61', mkt: 'pts', side: 'over', line: 10.5 } } } };
    const r = build(board([{ pid: 61, stat: 'reb', ids: ['a', 'b'] }, { pid: 62, stat: 'pts', ids: ['a'] }, { pid: 63, stat: 'pts', ids: ['a', 'b'] }]), L);
    const names = p7(r).map(c => c.row.pid + ':' + c.row.mkt).sort();
    assert.deepEqual(names, ['nba:63:pts'], 'player 61 is taken, one slot is left and the better-ranked 63 gets it');
  });
});

test('a pending preset play (before T-15) waits and is not logged', () => {
  const r = build(board([{ pid: 31, stat: 'pts', ids: ['a'] }], NOW + 2 * 3600));
  const [c] = p7(r);
  assert.ok(c.capPending); assert.equal(logPlays({ plays: {} }, r.cand, NOW, {}).length, 0);
});

test('a play in an earlier rule keeps that rule and lists nba-7preset in rules; the preset caps do not count it', () => {
  withCaps(1, null, () => {
    const N = board([{ pid: 71, stat: 'pts', ids: ['a'], grade: 'A', pcal: 0.58 }, { pid: 72, stat: 'pts', ids: ['a'] }]);
    const r = build(N);
    const m6 = all7(r).find(c => c.row.pid === 'nba:71');
    assert.equal(m6.rule, 'nba-m6-edge'); assert.deepEqual(m6.rules, ['nba-m6-edge', 'nba-7preset']);
    assert.equal(p7(r).length, 1, 'the preset-only play still has its one slot');
  });
});

test('capOut and stampLedgerCaps enforce the caps on stored rows and leave every other row alone', () => {
  const mk = (id, pid, n, pts, extra = {}) => ({ id, sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: Math.max(TIP - 600, G.NBA_7PRESET_SINCE + 1), rule: 'nba-7preset', presetCount: n,
    first: { price: { p: 0.52 }, p7Pts: pts, p7Edge: 0.02 }, prop: { pid, mkt: 'pts', side: 'over', line: 10.5 }, ...extra });
  const hist = { id: 'h', sport: 'nba', kind: 'prop', status: 'won', start: 1_790_000_000, firstSeen: 1_789_999_000, rule: 'nba-m6-edge', first: { price: { p: 0.52 } }, prop: { pid: 'nba:1', mkt: 'pts', side: 'over', line: 10.5 } };
  const L = { plays: { a: mk('a', 'nba:1', 3, 5), b: mk('b', 'nba:2', 2, 6), c: mk('c', 'nba:3', 2, 5), d: mk('d', 'nba:3', 1, 7), h: hist } };
  const before = JSON.stringify(L.plays.h);
  withCaps(null, null, () => assert.equal(stampLedgerCaps(L), 0, 'uncapped: nothing is stamped'));
  withCaps(2, 1, () => {
    assert.ok(stampLedgerCaps(L) >= 2);
    assert.ok(!L.plays.a.p7CapOut && !L.plays.b.p7CapOut);
    assert.equal(L.plays.c.p7CapOut, true); assert.equal(L.plays.d.p7CapOut, true);
  });
  assert.equal(JSON.stringify(L.plays.h), before, 'the historical row is byte-for-byte unchanged');
  assert.ok(!('p7CapOut' in L.plays.h));
});

test('stored per-player cap keeps the earlier tip, even when the later play ranks higher (as nba-m6-edge)', () => {
  const mk = (id, pid, start, n, pts, mkt) => ({ id, sport: 'nba', kind: 'prop', status: 'open', start, firstSeen: Math.max(start - 600, G.NBA_7PRESET_SINCE + 1), rule: 'nba-7preset', presetCount: n,
    first: { price: { p: 0.52 }, p7Pts: pts, p7Edge: 0.02 }, prop: { pid, mkt, side: 'over', line: 10.5 } });
  withCaps(8, 1, () => {
    // same player: early tips at 6 PM with one preset, later tip at 8:30 PM matches three presets (ranks higher)
    const L = { plays: { early: mk('early', 'nba:91', TIP, 1, 4, 'pts'), late: mk('late', 'nba:91', TIP + 9000, 3, 7, 'reb'), other: mk('other', 'nba:92', TIP + 9000, 1, 4, 'pts') } };
    const out = gates.capOut(Object.values(L.plays));
    assert.ok(!out.has('early'), 'the earlier locked play stays');
    assert.ok(out.has('late'), 'the later play on the same player is the one held out');
    assert.ok(!out.has('other'));
    stampLedgerCaps(L);
    assert.ok(!L.plays.early.p7CapOut); assert.equal(L.plays.late.p7CapOut, true);
    // equal tips: the preset7 rank decides
    const E = { plays: { lo: mk('lo', 'nba:93', TIP, 1, 4, 'pts'), hi: mk('hi', 'nba:93', TIP, 3, 7, 'reb') } };
    const oe = gates.capOut(Object.values(E.plays));
    assert.ok(oe.has('lo') && !oe.has('hi'), 'same tip: the better-ranked play is kept');
  });
});

test('shared cap (live), nights before Dec 22 2026: M6 Edge takes a game\'s 2 slots first, a 7 Presets play there passes with the shared reason', () => {
  const was = G.NBA_SHARED_CAP_SINCE, bp = G.NBA_BEST_PRICE_SINCE; G.NBA_SHARED_CAP_SINCE = 0; G.NBA_BEST_PRICE_SINCE = Infinity;
  try {
    const N = board([
      { pid: 61, stat: 'pts', grade: 'A', pcal: 0.60 },
      { pid: 62, stat: 'pts', grade: 'A', pcal: 0.59 },
      { pid: 63, stat: 'reb', ids: ['a', 'b', 'c'], pts: 7, edge: 0.05 },
    ]);
    N.rules.rows['g1|61|pts'].length = 10; N.rules.rows['g1|62|pts'].length = 10;   // M6 only, no preset block
    const r = build(N);
    const plays = r.all.filter(c => /^P7 /.test(c.title) && c.tier === 'play').map(c => c.rule + ':' + c.row.pid).sort();
    assert.deepEqual(plays, ['nba-m6-edge:nba:61', 'nba-m6-edge:nba:62']);
    const x = r.all.find(c => c.row && c.row.pid === 'nba:63' && c.p7Capped);
    assert.ok(x, 'the 7 Presets play is capped'); assert.match(x.reasons[0], /per game across both rules, M6 Edge first/);
  } finally { G.NBA_SHARED_CAP_SINCE = was; G.NBA_BEST_PRICE_SINCE = bp; }
});

/* Rule C (the untagged NBA prop gate play) and nba-reb-a retired forward-only, 2026-12-19 (gates.js GATES.NBA_RULEC_RETIRED_SINCE).
   Forward: a side that used to be a Rule C or Rebounds A play now flows to M6 Edge, else 7 Presets, and takes that rule's caps; with no rule it is a Pass.
   Back: rows first seen before the cut keep their rule and their record exactly (heldBack, capOut, the stored fields), and nothing is dropped.
   run: node --test tests/v2_rulec_retired.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { logPlays } from '../scripts/track-v2-plays.mjs';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const gates = createRequire(import.meta.url)(path.join(ROOT, 'sharp-money', 'v2', 'gates.js'));
const G = gates.GATES;
G.NBA_SHARED_CAP_SINCE = Infinity;   // the per-rule caps on retired-Rule-C sides; the shared cap is tests/v2_shared_cap.test.mjs
const CUT = G.NBA_RULEC_RETIRED_SINCE;
const NOW = 1_800_000_000, TIP = NOW + 600;     // after the cut; 10 min to tip, past the T-15 lock so plays log
const DK = (line, o, u, t) => ['DraftKings', line, o, u, line, '+100', t - 900], PIN = (line, o, u, t) => ['Pinnacle', line, o, u, line, '-110', t - 900];
const build = (N, L = null, now = NOW) => gates.build({ N, L, now, D: { games: [] }, P: null, T: null, E: null });

/* specs: { pid, stat, rule: board.rules row (or null) }. Every prop beats Kalshi 60% at -125 with Pinnacle agreeing, so the gates (Rule C) call it a Play. */
function board(specs, t = NOW) {
  const N = {
    t, src_ok: { kalshi: { ok: t - 60 }, pinnacle: { ok: t - 60 }, espn: { ok: t - 60 } },
    games: [{ id: 'g1', tip: t + 600, away: 'DET', home: 'BOS' }], players: {}, outs: [], novig: { asof: t - 30, props: {} }, props: [], rules: { v: 1, t: t - 60, rows: {} },
  };
  for (const sp of specs) {
    N.players[sp.pid] = ['RC ' + sp.pid, 'BOS', null, 's'];
    N.props.push({ p: sp.pid, s: sp.stat, g: 'g1', kal: [[24.5, 0.59, 0.61, 0.60, 10, 10, t - 100]], books: [DK(24.5, '-125', '-105', t), PIN(24.5, '-160', '+140', t)] });
    if (sp.rule) N.rules.rows['g1|' + sp.pid + '|' + sp.stat] = sp.rule;
  }
  return N;
}
const M6 = [24.5, 'O', 3, 0, 'A', 'O', 0.08, 'A-', 'O', 0.60];                                   // legacy v1 fields + Grade v2 A- and a calibrated 0.60 on the over
const P7 = (extra = {}) => { const r = [24.5, 'O', 3, 0, 'D', 'U', 0.01, 'D', 'U', 0.5]; r[10] = { o: { ids: ['pts_am_lean_even'], pts: 5, agree: 1, edge: 0.02, ...extra } }; return r };
const REB = [24.5, 'O', 3, 0, 'A', 'O', 0.08, 'D', 'U', 0.5];                                    // Rebounds A: v1 grade A on the model's side, no M6, no preset
const rc = r => r.all.filter(c => /^RC /.test(c.title));
const plays = r => rc(r).filter(c => c.tier === 'play');

test('the cut is Dec 19, 2026 12:00 AM Central; 7 Presets now starts Dec 10 with the shared cap', () => {
  assert.equal(CUT, 1797660000); assert.equal(new Date(CUT * 1000).toISOString(), '2026-12-19T06:00:00.000Z'); assert.equal(G.NBA_7PRESET_SINCE, 1796882400);   // Dec 10 2026: 7 Presets moved back to Dec 10 with the shared cap (Dec 20 decision)
});

test('after the cut a gate play is no longer a Play on its own: a Pass, nothing to log', () => {
  const r = build(board([{ pid: 1, stat: 'pts' }]));
  const [c] = rc(r).filter(x => x.side === 'over');
  assert.equal(c.tier, 'pass'); assert.equal(c.rule, undefined); assert.equal(c.ruleCRetired, true);
  assert.match(c.reasons[0], /Rule C is retired/);
  const L = { plays: {} };
  assert.deepEqual(logPlays(L, r.cand, NOW, {}), [], 'no new Rule C row is logged');
  assert.equal(Object.keys(L.plays).length, 0);
});

test('before the cut nothing changes: the same gate play is still a Rule C Play', () => {
  const r = build(board([{ pid: 1, stat: 'pts' }], CUT - 3600), null, CUT - 3600);
  const c = rc(r).find(x => x.side === 'over');
  assert.equal(c.tier, 'play'); assert.equal(c.rule, undefined); assert.equal(c.ruleCRetired, undefined);
});

test('a side Rule C would have played that qualifies for M6 Edge becomes an M6 Edge play, counted in the M6 cap', () => {
  const r = build(board([{ pid: 1, stat: 'pts', rule: M6 }]));
  const c = rc(r).find(x => x.side === 'over');
  assert.equal(c.tier, 'play'); assert.equal(c.rule, 'nba-m6-edge'); assert.deepEqual(c.rules, ['nba-m6-edge']);
  const L = { plays: {} }; const ids = logPlays(L, r.cand, NOW, {});
  assert.equal(L.plays[ids[0]].rule, 'nba-m6-edge');
  // six such props in one game: M6's caps apply (from Dec 19 2026, max 2 per game, 10 a night)
  const six = [1, 2, 3, 4, 5, 6].map(i => ({ pid: i, stat: 'pts', rule: M6 }));
  assert.equal(plays(build(board(six))).filter(c => c.rule === 'nba-m6-edge').length, 2, 'six candidates in one game, two per game');
});

test('M6 Edge wins over 7 Presets when a side matches both; a preset-only side is a 7 Presets play', () => {
  const both = M6.slice(); both[10] = { o: { ids: ['a'], pts: 5, agree: 1, edge: 0.02 } };
  assert.equal(rc(build(board([{ pid: 1, stat: 'pts', rule: both }]))).find(x => x.side === 'over').rule, 'nba-m6-edge');
  const r = build(board([{ pid: 1, stat: 'pts', rule: P7() }]));
  const c = rc(r).find(x => x.side === 'over');
  assert.equal(c.tier, 'play'); assert.equal(c.rule, 'nba-7preset');
});

test('7 Presets caps still hold for retired-Rule-C sides: 8 a night, 1 per player', () => {
  const twelve = Array.from({ length: 12 }, (_, i) => ({ pid: 10 + i, stat: 'pts', rule: P7() }));
  assert.equal(plays(build(board(twelve))).filter(c => c.rule === 'nba-7preset').length, 8);
  const two = [{ pid: 90, stat: 'pts', rule: P7() }, { pid: 90, stat: 'reb', rule: P7({ ids: ['a', 'b'] }) }];
  assert.equal(plays(build(board(two))).filter(c => c.rule === 'nba-7preset').length, 1, 'one per player');
});

test('nba-reb-a no longer fires after the cut: a rebounds A side is a Pass unless M6 Edge or 7 Presets takes it, and fires before the cut', () => {
  const only = build(board([{ pid: 1, stat: 'reb', rule: REB }]));
  const c = rc(only).find(x => x.side === 'over');
  assert.notEqual(c.tier, 'play'); assert.ok(!(c.rules || []).includes('nba-reb-a'));
  const m6 = REB.slice(); m6[7] = 'A'; m6[8] = 'O'; m6[9] = 0.60;
  assert.equal(rc(build(board([{ pid: 1, stat: 'reb', rule: m6 }]))).find(x => x.side === 'over').rule, 'nba-m6-edge');
  const p7 = REB.slice(); p7[10] = { o: { ids: ['a'], pts: 5, agree: 1, edge: 0.02 } };
  assert.equal(rc(build(board([{ pid: 1, stat: 'reb', rule: p7 }]))).find(x => x.side === 'over').rule, 'nba-7preset');
  const before = rc(build(board([{ pid: 1, stat: 'reb', rule: REB }], CUT - 3600), null, CUT - 3600)).find(x => x.side === 'over');
  assert.ok((before.rules || []).includes('nba-reb-a'), 'before the cut the rule still fires');
});

test('forward-only: rows first seen before the cut keep their rule and record, and nothing is dropped from the data', () => {
  const row = (id, rule, first, status = 'won') => ({ id, sport: 'nba', kind: 'prop', status, units: 0.8, start: first + 900, firstSeen: first, prop: { pid: 'p' + id, mkt: rule === 'nba-reb-a' ? 'reb' : 'pts', side: 'over', line: 10.5 },
    first: { worst: 0.05, price: { p: 0.55, kal: true }, refs: [{ n: 'Exchange', p: 0.6, edge: 0.09 }, { n: 'Pinnacle', p: 0.6, edge: 0.09 }] }, ...(rule ? { rule } : {}) });
  const hist = [row('c1', null, CUT - 7200), row('r1', 'nba-reb-a', CUT - 7200), row('r2', 'nba-reb-a', CUT - 3 * 86400, 'lost')];
  for (const h of hist) assert.deepEqual(gates.heldBack(h), [], h.id + ' stays in the record');
  const out = gates.capOut(hist);
  assert.equal(out.size, 0, 'capOut leaves them alone');
  const copy = JSON.stringify(hist); gates.capOut(hist); assert.equal(JSON.stringify(hist), copy, 'rows are not mutated or re-tagged');
  // an older-code log that lands after the cut is held like a retired rule
  assert.deepEqual(gates.heldBack(row('c2', null, CUT + 10)), ['retired']);
  assert.deepEqual(gates.heldBack(row('r3', 'nba-reb-a', CUT + 10)), ['retired']);
  // active rules are not touched by the cut
  assert.deepEqual(gates.heldBack(row('m1', 'nba-m6-edge', CUT + 10)), []);
});

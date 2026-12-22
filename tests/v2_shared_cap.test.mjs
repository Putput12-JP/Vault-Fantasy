/* One shared cap over nba-m6-edge and nba-7preset from GATES.NBA_SHARED_CAP_SINCE (Dec 10 2026, owner's decision Dec 20):
   SHARED_CAP a night, SHARED_PER_GAME per game, 1 per player across both, game by game in tip order, M6 Edge first in each game. */
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const gates = createRequire(import.meta.url)(path.join(ROOT, 'sharp-money', 'v2', 'gates.js'));
const G = gates.GATES;
const T0 = 1797750000;   // Dec 20 2026 1:00 AM Central (a plain 10-cap night; Dec 21 has a one-night override, tested below)

const m6 = (id, pid, gid, edge, start = T0) => ({ id, sport: 'nba', kind: 'prop', status: 'open', start, firstSeen: start - 900, rule: 'nba-m6-edge',
  first: { price: { p: 0.52 }, m6Edge: edge }, prop: { pid, gid, mkt: 'pts', side: 'over', line: 10.5 } });
const p7 = (id, pid, gid, n, start = T0) => ({ id, sport: 'nba', kind: 'prop', status: 'open', start, firstSeen: start - 900, rule: 'nba-7preset',
  presetCount: n, first: { price: { p: 0.52 } }, prop: { pid, gid, mkt: 'reb', side: 'under', line: 5.5 } });
const out = rows => [...gates.capOut(rows)].sort();

test('the shared cap: Dec 10 2026, 10 a night, 2 per game', () => {
  assert.equal(G.NBA_SHARED_CAP_SINCE, 1796882400);
  assert.equal(new Date(G.NBA_SHARED_CAP_SINCE * 1000).toISOString(), '2026-12-10T06:00:00.000Z');
  assert.equal(G.SHARED_CAP, 10); assert.equal(G.SHARED_PER_GAME, 2);
  assert.equal(G.NBA_7PRESET_SINCE, G.NBA_SHARED_CAP_SINCE);
});

test('M6 Edge picks first in a game; 7 Presets fills what is left', () => {
  assert.deepEqual(out([m6('a', 1, 'g1', 0.03), p7('b', 2, 'g1', 5), m6('c', 3, 'g1', 0.02), p7('d', 4, 'g2', 1)]), ['b']);
  assert.deepEqual(out([m6('a', 1, 'g1', 0.03), p7('b', 2, 'g1', 5), p7('c', 3, 'g1', 2)]), ['c'], 'one M6, then the best 7 Presets');
});

test('1 per player across both rules: the M6 Edge prop wins', () => {
  assert.deepEqual(out([p7('b', 7, 'g1', 9), m6('a', 7, 'g2', 0.02)]), ['b']);
});

test('10 a night across both rules, earlier games first', () => {
  const rows = [];
  for (let g = 0; g < 6; g++) {
    const st = T0 + g * 1800;
    rows.push(m6('m' + g, 100 + g, 'g' + g, 0.03, st), p7('p' + g, 200 + g, 'g' + g, 3, st));
  }
  assert.deepEqual(out(rows), ['m5', 'p5'], 'the 6th game finds the 10 slots taken');
});

test('nights before the cut keep the per-rule caps', () => {
  const was = G.NBA_SHARED_CAP_SINCE;
  G.NBA_SHARED_CAP_SINCE = T0 + 86400;
  try {
    const rows = [];
    for (let i = 0; i < 3; i++) rows.push(m6('m' + i, 10 + i, 'g1', 0.03 - i * 0.001));
    rows.push(p7('p', 50, 'g1', 3));
    assert.deepEqual(out(rows), ['m2'], 'M6 alone: 2 per game; 7 Presets has its own 8');
  } finally { G.NBA_SHARED_CAP_SINCE = was; }
});

test('voids and other rules are left alone', () => {
  const v = m6('v', 1, 'g1', 0.05); v.status = 'void';
  assert.deepEqual(out([v, m6('a', 2, 'g1', 0.03), m6('b', 3, 'g1', 0.02)]), []);
});

test('Dec 21 2026 only: the cap is 14, so the 9:00 and 9:30 PM games can lock; Dec 22 is back to 10', () => {
  assert.deepEqual(G.SHARED_CAP_NIGHT, { '2026-12-21': 14 });
  const night = (t0) => {
    const rows = [];
    for (let g = 0; g < 8; g++) {           // 8 games, 2 plays each = 16 candidates
      const st = t0 + g * 1800;
      rows.push(m6('m' + g, 100 + g, 'g' + g, 0.03, st), m6('n' + g, 300 + g, 'g' + g, 0.02, st));
    }
    return rows;
  };
  const dec21 = 1797897600;                 // Dec 21 2026 6:00 PM Central
  assert.equal(out(night(dec21)).length, 2, 'Dec 21: 14 of 16 kept');
  assert.equal(out(night(dec21 + 86400)).length, 6, 'Dec 22: 10 of 16 kept');
});

/* The Novig bot's pick list (track-v2-plays.mjs novigPool): every M6 Edge and 7 Presets qualifier before the shared cap, with one fair for its own side. */
test('novigPool lists the qualifiers the cap cuts, their fair, and looked-at games with none', async () => {
  const { novigPool, logPlays } = await import('../scripts/track-v2-plays.mjs');
  const NOW = 1_800_000_000, TIP = NOW + 600;
  const bk = (n, o, u) => [n, 10.5, o, u, 10.5, '+100', NOW - 900];
  const board = (specs, tip = TIP, rulesT = NOW - 60) => {
    const N = { t: NOW, src_ok: { kalshi: { ok: NOW - 60 }, pinnacle: { ok: NOW - 60 }, espn: { ok: NOW - 60 } }, games: ['g1', 'g2'].map(id => ({ id, tip, away: 'DET', home: 'BOS' })),
      players: {}, outs: [], novig: { asof: NOW - 30, props: {} }, props: [], rules: { v: 1, t: rulesT, rows: {} } };
    for (const s of specs) {
      N.players[s.pid] = ['Q ' + s.pid, 'BOS', null, 's'];
      N.props.push({ p: s.pid, s: 'pts', g: s.g || 'g1', kal: [[10.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [bk('DraftKings', '-110', '-110'), bk('Pinnacle', '-105', '-105')] });
      if (s.none) continue;
      const r = [10.5, s.model || 'O', 2, 0, 'B', 'O', 0.05, s.m6 ? 'A' : 'B', s.model || 'O', s.fair];
      if (s.p7) r[10] = { [s.p7]: { ids: ['x'], pts: 5, edge: 0.02 } };
      N.rules.rows[(s.g || 'g1') + '|' + s.pid + '|pts'] = r;
    }
    return N;
  };
  const go = (N, now = NOW) => { const b = gates.build({ N, L: null, now, D: { games: [] }, P: null, T: null, E: null }); return [b, novigPool(b.all, N, now)] };
  const N = board([{ pid: 1, m6: 1, fair: 0.60 }, { pid: 2, m6: 1, fair: 0.59 }, { pid: 3, m6: 1, fair: 0.58 }, { pid: 4, p7: 'o', fair: 0.57 }, { pid: 5, p7: 'u', fair: 0.45 }, { pid: 6, g: 'g2', none: 1 }]);
  const [b, pool] = go(N);
  assert.equal(b.cand.filter(c => c.tier === 'play').length, 0, 'the gates lock nothing by themselves from Dec 22: the lock logs the Novig picks');
  const by = Object.fromEntries(pool.games.g1.plays.map(p => [String(p.prop.pid).replace('nba:', ''), p]));
  assert.deepEqual(Object.keys(by).sort(), ['1', '2', '3', '4', '5']);
  assert.deepEqual([1, 3, 4, 5].map(i => by[i].first.fair), [0.60, 0.58, 0.57, 0.55], 'the under gets 1 minus the fair of the over');
  assert.deepEqual([by[5].prop.side, by[5].rule, by[3].rule, by[3].prop.gid], ['under', 'nba-7preset', 'nba-m6-edge', 'g1']);
  assert.deepEqual(pool.games.g2.plays, []);
  assert.ok(by[3].prop.espnId !== undefined && by[3].firstSeen === NOW && by[3].status === 'open' && by[3].first.price.p > 0, 'a full ledger row, so it can be graded');
  const L = { plays: {} }; logPlays(L, b.cand, NOW, { tier: 'pass' });
  assert.ok(pool.games.g1.plays.every(p => L.plays[p.id]), 'the ids match the Passed ledger, which grades the ones not picked');
  const { addPicks } = await import('../scripts/track-v2-plays.mjs');
  const pick = JSON.parse(JSON.stringify(by[5])); pick.first.price = { am: -103, p: 0.5075, book: 'Novig' };
  const PL = { plays: {}, merged: { [by[1].id]: 'x' } };
  assert.deepEqual(addPicks(PL, [pick, pick, { ...by[2], start: NOW - 1 }, by[1]], NOW), [pick.id], 'once, not after tip, never a merged id');
  assert.equal(PL.plays[pick.id].firstSeen, NOW); assert.deepEqual(gates.heldBack(PL.plays[pick.id]), [], 'the page counts it');
  assert.equal(gates.capOut(Object.values(PL.plays)).size, 0);
  const again = gates.build({ N, L: PL, now: NOW + 60, D: { games: [] }, P: null, T: null, E: null }).cand.filter(c => c.tier === 'play');
  assert.deepEqual(again.map(c => [String(c.row.pid).replace('nba:', ''), c.side]), [['5', 'under']], 'a logged pick stays a Play on the live list');
  assert.deepEqual(go(board([{ pid: 1, m6: 1, fair: 0.6 }], TIP, NOW - 46 * 60))[1].games, {}, 'old rules: wait, do not freeze an empty list');
  assert.deepEqual(go(board([{ pid: 1, m6: 1, fair: 0.6 }], NOW + 1000))[1].games, {}, 'not inside T-15 yet');
  assert.deepEqual(go(board([{ pid: 1, m6: 1, fair: 0.6 }], NOW - 5))[1].games, {}, 'tipped');
});

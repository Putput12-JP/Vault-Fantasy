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

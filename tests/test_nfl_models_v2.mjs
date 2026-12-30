import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { fairProbOver, sharpFairFor, setSeasons } from '../scripts/build_best_bets.mjs';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const rj = p => JSON.parse(readFileSync(resolve(ROOT, p), 'utf8'));

test('NFL Game Model v2: walk-forward gated context, EPA totals, and improved OOS RMSE', () => {
  const gm = rj('data/game_model.json');
  assert.equal(gm.through_season, 2026);
  assert.ok(gm.through_week >= 16, `expected through_week >= 16, got ${gm.through_week}`);
  assert.ok(gm.context, 'game_model.json should publish context');
  assert.ok(gm.context.rest_per_day > 0, 'rest_per_day should pass gate > 0');
  assert.ok(gm.context.dome_pts > 0, 'dome_pts should pass gate > 0');
  assert.ok(gm.context.wind_per_mph < 0, 'wind_per_mph should pass gate < 0');
  assert.ok(gm.context.epa_total_alpha > 0, 'epa_total_alpha should pass gate > 0');
  assert.ok(gm.backtest.total_rmse < 13.42, `total_rmse should beat pre-upgrade 13.481, got ${gm.backtest.total_rmse}`);
  assert.ok(gm.backtest.ou_pct >= 50.0, `O/U pct should improve over 48.2%, got ${gm.backtest.ou_pct}`);
  assert.ok(Object.keys(gm.upcoming || {}).length >= 16, 'upcoming schedule context should cover Week 17+');
});

test('NFL Prop Model v2: rec_td shrinkage fix, combo yardage markets, and rush_att snap_trend', () => {
  const pm = rj('data/prop_model.json');
  const m = pm.markets;
  // Bug fix: rec_td k_eff > 0 and positive R2 (was k_eff=0, r2=-0.0866)
  assert.ok(m.rec_td.k_eff > 0, `rec_td k_eff must be > 0, got ${m.rec_td.k_eff}`);
  assert.ok(m.rec_td.r2 > 0.05, `rec_td r2 must be > 0.05, got ${m.rec_td.r2}`);
  // New combo yardage markets
  assert.ok(m.rush_rec_yd, 'rush_rec_yd must be modeled');
  assert.deepEqual(m.rush_rec_yd.stat_sum, ['ryds', 'recyds']);
  assert.ok(m.rush_rec_yd.r2 > 0.30, `rush_rec_yd r2 should be strong, got ${m.rush_rec_yd.r2}`);
  assert.ok(m.pass_rush_yd, 'pass_rush_yd must be modeled');
  assert.deepEqual(m.pass_rush_yd.stat_sum, ['pyds', 'ryds']);
  assert.ok(m.pass_rush_yd.r2 > 0.04, `pass_rush_yd r2 should be positive, got ${m.pass_rush_yd.r2}`);
  // Rejected negative-R2 market stays unshipped
  assert.equal(m.pass_int, undefined, 'pass_int had negative R2 and must stay unshipped');
  // Snap-share trend passed OOS gate on rush_att
  assert.ok(m.rush_att.snap_trend && m.rush_att.snap_trend.w > 0, 'rush_att snap_trend must pass OOS gate');
  assert.ok(m.rush_att.snap_trend.t_test >= 2.0, 'rush_att snap_trend must clear t >= 2.0');
});

test('Inference parity: proj_adj, direct stat_sum, and snapTrendMult across index.html, prop-model.js, build_best_bets.mjs', () => {
  const pmJs = readFileSync(resolve(ROOT, 'prop-model.js'), 'utf8');
  const html = readFileSync(resolve(ROOT, 'index.html'), 'utf8');
  const bb = readFileSync(resolve(ROOT, 'scripts/build_best_bets.mjs'), 'utf8');
  for (const [label, src] of [['prop-model.js', pmJs], ['index.html', html], ['build_best_bets.mjs', bb]]) {
    assert.ok(src.includes('m.proj_adj'), `${label} must apply m.proj_adj`);
    assert.ok(src.includes('if (!(m.vol && m.eff_num))'), `${label} must route non-usage markets (including combo yards) to direct/sum branch`);
    assert.ok(src.includes('snapTrendMult'), `${label} must apply gated snapTrendMult`);
  }
  // End-to-end inference check on new combo markets via build_best_bets.mjs
  const PM = rj('data/prop_model.json');
  setSeasons([2025, 2026]);
  const rry = fairProbOver(PM, 'Bijan Robinson', 'rush_rec_yd', 105.5, null, null);
  assert.ok(rry && rry.proj > 60 && rry.over > 0.01 && rry.over < 0.99, `rush_rec_yd inference failed: ${JSON.stringify(rry)}`);
  const pry = fairProbOver(PM, 'Josh Allen', 'pass_rush_yd', 275.5, null, null);
  assert.ok(pry && pry.proj > 150 && pry.over > 0.01 && pry.over < 0.99, `pass_rush_yd inference failed: ${JSON.stringify(pry)}`);
});

test('Sharp Money exchange anchor: sharpFairFor blends tight Novig + Kalshi and uses line-shift conversion', () => {
  const kp = { markets: { rec_yd: { amonrastbrown: [{ k: 79.5, fair: 0.54, oi: 250, spr: 0.02 }] } } };
  const nv = { markets: { rec_yd: { amonrastbrown: [{ k: 79.5, mid: 0.58, depth: 300, spr: 0.03 }] } } };
  const shift = rj('data/prop_line_shift.json');
  // Both present at same strike -> average (0.56)
  const both = sharpFairFor(kp, 'Amon-Ra St. Brown', 'rec_yd', 79.5, nv, shift);
  assert.equal(both.src, 'Novig + Kalshi');
  assert.equal(both.over, 0.56);
  // Novig shifted from 79.5 -> 84.5 (higher line -> lower P(over))
  const shifted = sharpFairFor(null, 'Amon-Ra St. Brown', 'rec_yd', 84.5, nv, shift);
  assert.equal(shifted.src, 'Novig');
  assert.equal(shifted.shifted, true);
  assert.ok(shifted.over < 0.58 && shifted.over > 0.35, `shifted prob unexpected: ${shifted.over}`);
  // Backward-compatible 4-arg call still works
  const kalOnly = sharpFairFor(kp, 'Amon-Ra St. Brown', 'rec_yd', 79.5);
  assert.equal(kalOnly.over, 0.54);
});

test('Action Network multi-book integration: major US sportsbooks populated on live Week 17 slate', () => {
  const feed = rj('data/lineup-feed.json');
  const counts = {};
  for (const p of Object.values(feed.vegas_player_props || {})) {
    for (const cell of Object.values(p.lines || {})) {
      for (const q of (cell.quotes || [])) {
        if (q && q.book) counts[q.book] = (counts[q.book] || 0) + 1;
      }
    }
  }
  for (const book of ['DraftKings', 'FanDuel', 'BetMGM', 'Caesars', 'bet365', 'BetRivers', 'Fanatics']) {
    assert.ok((counts[book] || 0) >= 100, `Expected >= 100 live quotes for ${book}, got ${counts[book] || 0}`);
  }
});

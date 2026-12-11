/* NBA Game Lines >= 2.0 pt spread-gap model caution tests.
   run: node --test tests/test_nba_game_lines_caution.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const tpl = readFileSync(join(root, 'nba/ui/projections.template.html'), 'utf8');
const built = readFileSync(join(root, 'nba/projections.html'), 'utf8');
const gpicks = JSON.parse(readFileSync(join(root, 'nba/data/game_picks.json'), 'utf8'));

test('projections.template.html and rendered projections.html include gpBigGapStats and >= 2.0 pt model caution', () => {
  for (const [name, html] of [['template', tpl], ['rendered', built]]) {
    assert.match(html, /function gpBigGapStats\(minPts = 2\.0\)/, `${name} defines gpBigGapStats`);
    assert.match(html, /const bigGap = dS != null && Math\.abs\(dS\) >= 2\.0;/, `${name} gates caution at >= 2.0 pts`);
    assert.match(html, /Model caution:/, `${name} renders Model caution badge`);
    assert.match(html, /use Opportunity column instead/, `${name} directs users to Opportunity column`);
    assert.match(html, /kr\('t-avoid', 'MODEL'/, `${name} adds MODEL caution row to Signal board`);
  }
});

test('stored nba/data/game_picks.json confirms >= 2.0 pt spread gaps have n >= 100 and negative ATS ROI', () => {
  const cols = gpicks.cols;
  const idx = Object.fromEntries(cols.map((c, i) => [c, i]));
  let w = 0, l = 0, u = 0, nu = 0;
  for (const d of Object.values(gpicks.days || {})) {
    const byG = {};
    for (const r of d.rows || []) (byG[r[idx.game]] ||= {})[r[idx.clock]] = r;
    for (const g of Object.values(byG)) {
      const r = g.c || g.f;
      if (!r || r[idx.ats_edge] == null || Math.abs(r[idx.ats_edge]) < 2.0) continue;
      if (r[idx.ats_res] === 'W') w++;
      else if (r[idx.ats_res] === 'L') l++;
      if (r[idx.ats_units] != null) { u += r[idx.ats_units]; nu++; }
    }
  }
  assert.ok(w + l >= 100, `expected >= 100 graded big-gap games, got ${w + l}`);
  assert.ok(u < 0, `expected negative ATS units on >= 2.0 pt gaps, got ${u.toFixed(2)}u`);
  assert.ok(w / (w + l) < 0.5, `expected sub-50% ATS hit rate on >= 2.0 pt gaps, got ${(100 * w / (w + l)).toFixed(1)}%`);
});

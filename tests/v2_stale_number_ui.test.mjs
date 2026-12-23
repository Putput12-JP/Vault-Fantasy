/* Live Stale Number scorecard/copy, nba-reb-a negative-CLV monitoring pill/note, and CFB Novig retired label in v2-pages.js.
   run: node --test tests/v2_stale_number_ui.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { createRequire } from 'node:module';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = readFileSync(join(root, 'sharp-money/v2-pages.js'), 'utf8');
const win = { __smKit: () => ({}), V2Gates: createRequire(import.meta.url)(join(root, 'sharp-money/v2/gates.js')) };
vm.runInNewContext(src, {
  window: win,
  location: { hostname: 'localhost', search: '' },
  console, Intl, Date, Math, Object, JSON, Promise, Set,
  fetch: () => Promise.resolve({ ok: false }),
  document: { getElementById: () => null, addEventListener() {} }
});
const core = win.VaultV2.core;
const pal = { text: '#111', mut: '#666', dim: '#999', line: '#ddd', bg: '#fff', tile: '#eee', acc: '#06c', good: '#0a0', bad: '#c00', warn: '#e90' };
const staleRec = JSON.parse(readFileSync(join(root, 'data/stale_number_record.json'), 'utf8'));

test('staleSummaryLine reads live data/stale_number_record.json without hardcoded 38-game copy', () => {
  assert.doesNotMatch(src, /NBA 38 games, CFB 18/, 'outdated hardcoded 38-game sentence is removed');
  const nbaLine = core.staleSummaryLine({ staleRec }, 'nba');
  const nbaC1 = core.staleCut({ staleRec }, 'nba', 1.0);
  assert.ok(nbaC1 && nbaC1.games > 100, 'real NBA stale_number_record has 100+ games');
  assert.ok(nbaLine.includes(String(nbaC1.games) + ' games'), 'NBA line cites live game count');
  assert.match(nbaLine, /beat close/);
  assert.match(nbaLine, /EV vs close/);
  assert.match(nbaLine, /vs control/);

  const cbbLine = core.staleSummaryLine({ staleRec }, 'cbb');
  const cbbC1 = core.staleCut({ staleRec }, 'cbb', 1.0);
  assert.ok(cbbC1 && cbbC1.games > 0, 'real CBB stale_number_record has games');
  assert.ok(cbbLine.includes(String(cbbC1.games) + ' games'), 'CBB line cites live game count');
  const cbbReal = cbbC1.priced && cbbC1.priced.real && cbbC1.priced.real.mean;
  if (cbbReal != null && cbbReal < 0) {
    assert.match(cbbLine, /Juice on CBB absorbs most of the line gap/);
  } else {
    assert.doesNotMatch(cbbLine, /Juice on CBB absorbs most of the line gap/);
  }
  const cbbNegRec = structuredClone(staleRec);
  const negCut = core.staleCut({ staleRec: cbbNegRec }, 'cbb', 1.0);
  negCut.priced.real.mean = -0.025;
  assert.match(core.staleSummaryLine({ staleRec: cbbNegRec }, 'cbb'), /Juice on CBB absorbs most of the line gap/);

  const emptyLine = core.staleSummaryLine({}, 'nba');
  assert.match(emptyLine, /Live replay record is loading/);
});

test('nba-reb-a card and Play record show live negative-CLV monitoring notice when stored CLV < 0 on 10+ closes', () => {
  const plays = {};
  for (let i = 0; i < 12; i++) {
    plays['p|' + i] = {
      id: 'p|' + i, kind: 'prop', sport: 'nba', start: 1796000000 + i * 3600, firstSeen: 1795999500 + i * 3600,
      status: i < 8 ? 'won' : 'lost', units: i < 8 ? 0.9 : -1, clv: -0.02,
      rule: 'nba-reb-a', rules: ['nba-reb-a'],
      first: { title: 'Player ' + i + ' Over 7.5 Rebounds', price: { book: 'DraftKings', am: -110, p: 0.5238 }, refs: [] }
    };
  }
  const cand = {
    id: 'p|live', kind: 'prop', sport: 'nba', tier: 'play', rule: 'nba-reb-a', rules: ['nba-reb-a'],
    title: 'Test Player Over 8.5 Rebounds', sub: 'Rebounds', market: 'NBA Reb', start: 1797100000,
    price: { book: 'DraftKings', am: -110, p: 0.5238 }, refs: [], worst: null,
    reasons: ['Rule play: Rebounds A grade.'], cautions: ['Untested rule (Rebounds A grade).'],
    matchup: { away: 'BOS', home: 'NYK' }, row: { pid: 'nba:1', espnId: '1', name: 'Test Player', team: 'NYK', mkt: 'reb', line: 8.5 }
  };
  const card = core.cardHtml(cand, { plays: { plays } }, pal, null, 'lead');
  assert.match(card, /Monitor: -2\.0% CLV/);
  assert.match(card, /flagged for close monitoring/);

  const rec = core.recordHtml({ plays: { plays } }, pal, 'play', 'all');
  assert.match(rec, /Rebounds A grades 8-4 \+3\.2u \(CLV -2\.0% on 12, monitor\)/);
  assert.match(rec, /CFB Novig \(retired\)/);
});

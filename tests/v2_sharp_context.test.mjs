/* Display-only Polymarket CLV sharp context badge on V2 NBA/NFL game play cards.
   run: node --test tests/v2_sharp_context.test.mjs */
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

const baseCand = (over = {}) => ({
  id: 'b|nba:310280|ml|away|Spurs ML',
  kind: 'book',
  sport: 'nba',
  tier: 'play',
  gk: 'nba:310280',
  m: 'ml',
  side: 'away',
  title: 'Spurs ML',
  sub: 'SAS @ MEM',
  market: 'NBA ML',
  start: 1796783400,
  price: { book: 'DraftKings', am: 110, p: 0.476 },
  refs: [{ n: 'Pinnacle', p: 0.52, edge: 0.044 }, { n: 'Exchange', p: 0.51, edge: 0.034 }],
  worst: 0.034,
  reasons: ['Beats both Pinnacle and the exchange.'],
  cautions: [],
  game: {
    key: 'nba:310280',
    away: { abbr: 'SAS', short: 'Spurs', name: 'San Antonio Spurs', color: '#333333' },
    home: { abbr: 'MEM', short: 'Grizzlies', name: 'Memphis Grizzlies', color: '#224466' }
  },
  ...over
});

const REC = {
  sports: {
    nba: {
      cells: {
        agree: { rows: 74, clv: 0.01294, roi: 0.10195 },
        against: { rows: 51, clv: -0.01298, roi: -0.20463 },
        mixed: { rows: 23, clv: 0.00677, roi: -0.16726 }
      }
    }
  }
};

test('sharpContextFor matches sharp_agree.json confirm and against rows and renders context pills', () => {
  const c = baseCand();
  const F = {
    sharpAgree: { rows: { 'b|nba:310280|ml|away|Spurs ML': { cell: 'agree', sharp_for: 3, sharp_against: 0 } } },
    sharpAgreeRec: REC
  };
  const sc = core.sharpContextFor(c, F);
  assert.deepEqual({ ...sc }, { cell: 'confirm', beatsFor: 3, beatsAgainst: 0, src: 'sharp_agree' });
  const html = core.cardHtml(c, F, pal, null, 'lead');
  assert.match(html, /CLV sharps on this side/);
  assert.match(html, /Polymarket CLV sharps \(context\)/);
  assert.match(html, /3 for · 0 against/);
  assert.match(html, /does not change Play, Watch, or Passed gates/);

  const FAg = {
    sharpAgree: { rows: { 'b|nba:310280|ml|away|Spurs ML': { cell: 'against', sharp_for: 0, sharp_against: 2 } } },
    sharpAgreeRec: REC
  };
  const htmlAg = core.cardHtml(c, FAg, pal, null, 'row');
  assert.match(htmlAg, /Caution: CLV sharps against/);
  assert.match(htmlAg, /0 for · 2 against/);
});

test('sharpContextFor falls back to live pm-cards-live game sides when sharp_agree row is absent', () => {
  const c = baseCand();
  const pmLive = {
    games: [{
      sport: 'nba',
      vault: { key: 'nba:310280', teams: { away: ['San Antonio Spurs', 'Spurs'], home: ['Memphis Grizzlies', 'Grizzlies'] } },
      markets: {
        ml: { v2: { sides: { Spurs: { beats: { n: 3 } }, Grizzlies: { beats: { n: 0 } } } } },
        spread: { line: -3.5, v2: { sides: { Spurs: { beats: { n: 0 } }, Grizzlies: { beats: { n: 2 } } } } }
      }
    }]
  };
  assert.deepEqual({ ...core.sharpContextFor(c, { pmLive }) }, { cell: 'confirm', beatsFor: 3, beatsAgainst: 0, src: 'pm_live' });

  const spSame = baseCand({ m: 'sp', line: 3.5, title: 'Spurs +3.5' });
  assert.deepEqual({ ...core.sharpContextFor(spSame, { pmLive }) }, { cell: 'against', beatsFor: 0, beatsAgainst: 2, src: 'pm_live' });

  const spDiff = baseCand({ m: 'sp', line: 4.5, title: 'Spurs +4.5' });
  assert.equal(core.sharpContextFor(spDiff, { pmLive }), null, 'refuses to compare across different spread numbers');
});

test('sharpContextFor ignores props, college sports, mixed pill clutter, and missing files', () => {
  const F = {
    sharpAgree: { rows: { 'b|nba:310280|ml|away|Spurs ML': { cell: 'mixed', sharp_for: 2, sharp_against: 1 } } }
  };
  assert.equal(core.sharpContextFor(baseCand({ kind: 'prop', row: { pid: '1', mkt: 'pts', line: 20.5 } }), F), null);
  assert.equal(core.sharpContextFor(baseCand({ sport: 'cbb' }), F), null);
  assert.equal(core.sharpContextFor(baseCand({ sport: 'cfb' }), F), null);
  assert.equal(core.sharpContextFor(baseCand(), {}), null);

  const mixedHtml = core.cardHtml(baseCand(), F, pal, null, 'lead');
  assert.doesNotMatch(mixedHtml, /CLV sharps on this side|Caution: CLV sharps against/);
  assert.match(mixedHtml, /2 for · 1 against/);
});

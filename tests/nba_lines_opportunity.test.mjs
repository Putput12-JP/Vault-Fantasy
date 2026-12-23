import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const ROOT = path.resolve(import.meta.dirname, '..');
const TPL = fs.readFileSync(path.join(ROOT, 'nba', 'ui', 'projections.template.html'), 'utf8');
const OUT = fs.readFileSync(path.join(ROOT, 'nba', 'projections.html'), 'utf8');

function loadLinesEngine() {
  const start = TPL.indexOf('// ── Game Lines V2 card:');
  const end = TPL.indexOf('// The shared line-movement chart');
  assert.ok(start > 0 && end > start, 'Game Lines block not found in template');
  const block = TPL.slice(start, end);

  const pDevigM = TPL.match(/function pDevig\([^)]*\)\{[\s\S]*?\n\}/);
  const ladFairM = TPL.match(/function ladFair\([^)]*\)\{[\s\S]*?\n\}/);
  const gpMainM = TPL.match(/function gpMainSpread\([^)]*\)\{[\s\S]*?\n\}/);
  const gpAmNumM = TPL.match(/function gpAmNum\([^)]*\)\{[\s\S]*?\n\}/);
  assert.ok(pDevigM && ladFairM && gpMainM && gpAmNumM, 'Helper functions not found in template');

  const ctx = {
    Math, Date, Number, String, Array, Object, Set, Map, JSON, parseInt, parseFloat, isNaN,
    amP: a => { const n = Number(a); return !n ? null : n < 0 ? -n / (-n + 100) : 100 / (n + 100); },
    clock: t => '12:00',
    TZL: 'CT',
    usdK: x => Math.abs(x) >= 1000 ? '$' + (Math.abs(x) / 1000).toFixed(1) + 'k' : '$' + Math.abs(Math.round(x)),
    view: 'lines',
    renderSlate: () => {},
    clearTimeout: () => {},
    setTimeout: () => 0,
  };
  vm.createContext(ctx);
  vm.runInContext(`
    ${gpAmNumM[0]}
    ${gpMainM[0]}
    ${pDevigM[0]}
    ${ladFairM[0]}
    ${block}
    this.__exports = { lvIsRef, lvBooks, lvBestEv, lvMoveGrade, lvExchFair, lvOpportunity, lvPinUnderShadow, lvSignals, lvLean, nvLine, nvFlow, lvSharpGame, SML };
  `, ctx);
  return ctx.__exports;
}

const E = loadLinesEngine();
const G = { id: '401937108', away: 'CHI', home: 'ORL', tip: 1800000000 };
const NOW = 1800000000 - 3 * 3600;

test('Pinnacle is always treated as reference-only and excluded from lvBestEv', () => {
  assert.equal(E.lvIsRef({ n: 'Pinnacle', pin: false }), true);
  assert.equal(E.lvIsRef({ n: 'Consensus', pin: true }), true);
  assert.equal(E.lvIsRef({ n: 'DraftKings', pin: false }), false);

  const books = E.lvBooks({
    books: [
      ['Pinnacle', -8.5, '+115', '-125', '-350', '+280', 221.5, '-105', '-105', null, NOW],
      ['DraftKings', -8.5, '-112', '-108', '-380', '+300', 221.5, '-112', '-108', null, NOW],
    ],
  });
  const lad = { sp: { '-8.5': [-105, -105] }, tot: { '221.5': [-105, -105] }, ml: [-350, 280] };
  const ev = E.lvBestEv(books, lad);
  assert.equal(ev.venue, 'DraftKings');
});

test('lvSignals and lvLean filter 1-point noise and exclude Sharp accts from voting', () => {
  const mk = { splits: { spread: [49, 50], total: [48, 50] } }; // +1 pt noise split
  const o = {
    pin: [[NOW - 7200, -5.0, 0.50, 220.0, 0.50, 0.65], [NOW, -5.0, 0.50, 220.0, 0.50, 0.65]],
    flow: { sharp: 25000, sharpN: 12, kal: 0, kalVol: 0 }, // big sharp wallet flow must stay ctx only
  };
  const ln = E.lvLean(G, mk, o, null, E.lvMoveGrade(G, o));
  assert.equal(ln.verdict, 'Quiet');
  assert.equal(ln.nH, 0);
  assert.equal(ln.nA, 0);
  assert.equal(ln.CTX.length, 1);
  assert.equal(ln.CTX[0].k, 'Sharp accts');
  assert.equal(ln.CTX[0].ctx, true);
  assert.equal(ln.CTX[0].vote, 0);

  // 3 strong signals for home + 1 opposing signal -> Leaning home (3-to-1 majority), not Mixed
  const mk3 = { splits: { spread: [40, 50] } }; // +10 pts home
  const o3 = {
    pin: [[NOW - 7200, -5.0, 0.50, 220.0, 0.50, 0.65], [NOW, -6.5, 0.50, 220.0, 0.50, 0.65]], // 1.5 toward ORL
    flow: { sharp: -50000, sharpN: 20, kal: 8000, kalVol: 10000 }, // Kalshi home (+1), sharp wallet away (ignored)
  };
  const nf3 = { net: -2000, side: 3000, tot: 3000, totNet: 0, totSide: 0, n: 5, T: [] }; // Novig away (-1)
  const ln3 = E.lvLean(G, mk3, o3, nf3, E.lvMoveGrade(G, o3));
  assert.equal(ln3.verdict, 'Leaning ORL');
  assert.equal(ln3.agreeN, 3);
  assert.equal(ln3.oppN, 1);

  // Single signal alone -> Mild ("1 sig → ORL"), never "Leaning ORL"
  const ln1 = E.lvLean(G, { splits: { spread: [40, 48] } }, { pin: [[NOW - 3600, -5.0, 0.5, 220.0, 0.5, 0.6], [NOW, -5.0, 0.5, 220.0, 0.5, 0.6]] }, null, null);
  assert.equal(ln1.verdict, '1 sig → ORL');
  assert.equal(ln1.cls, 'mild');
});

test('lvMoveGrade matches mg-1 frozen NBA cutoffs and ignores limit in grade letter', () => {
  const mkPin = (sp0, sp1, tot0, tot1, ml0, ml1, lim0 = [1000, 1000, 1000], lim1 = [10000, 10000, 10000]) => ({
    pin: [
      [NOW - 10 * 3600, sp0, 0.50, tot0, 0.50, ml0, lim0],
      [NOW, sp1, 0.50, tot1, 0.50, ml1, lim1],
    ],
  });
  const mgA = E.lvMoveGrade(G, mkPin(-5.0, -8.5, 220.0, 224.0, 0.55, 0.64));
  assert.equal(mgA.sp.letter, 'A');
  assert.equal(mgA.sp.team, 'ORL');
  assert.equal(mgA.sp.limUp, true);
  assert.equal(mgA.tot.letter, 'A');
  assert.equal(mgA.tot.label, 'Over');
  assert.equal(mgA.ml.letter, 'A');

  const mgB = E.lvMoveGrade(G, mkPin(-5.0, -7.0, 220.0, 217.0, 0.55, 0.51));
  assert.equal(mgB.sp.letter, 'B');
  assert.equal(mgB.tot.letter, 'B');
  assert.equal(mgB.tot.label, 'Under');
  assert.equal(mgB.ml.letter, 'B');

  const mgC = E.lvMoveGrade(G, mkPin(-5.0, -6.0, 220.0, 221.5, 0.55, 0.57));
  assert.equal(mgC.sp.letter, 'C');
  assert.equal(mgC.tot.letter, 'C');
  assert.equal(mgC.ml.letter, 'C');

  // Small move stays D even when limit jumps 10x
  const mgD = E.lvMoveGrade(G, mkPin(-5.0, -5.5, 220.0, 220.5, 0.55, 0.56));
  assert.equal(mgD.sp.letter, 'D');
  assert.equal(mgD.tot.letter, 'D');
  assert.equal(mgD.ml.letter, 'D');
  assert.equal(mgD.sp.limUp, true);
});

test('lvOpportunity detects Tier 1 STALE LINE (registered & board fallback), Tier 2 2-REF +EV, and Tier 3 EXCH LAG', () => {
  // Tier 1a: registered sharp-data stale alert
  const books1 = E.lvBooks({
    books: [
      ['DraftKings', -7.0, '-110', '-110', null, null, 222.0, '-110', '-110', null, NOW],
      ['FanDuel', -7.0, '-110', '-110', null, null, 222.0, '-110', '-110', null, NOW],
      ['BetRivers', -5.5, '-110', '-110', null, null, 222.0, '-110', '-110', null, NOW - 900],
    ],
  });
  const smStale = {
    stale: [{ m: 'sp', side: 'home', book: 'BetRivers', price: -110, hline: -5.5, line: -5.5, pin: { from: -5.0, to: -7.0 }, gap: 1.5, agree: 2, limit: { known: true, up: true }, fair: 0.56, ev: 0.069, since: NOW - 600 }],
  };
  const r1 = E.lvOpportunity(G, books1, { pin: [], lad: null }, null, smStale, NOW);
  assert.equal(r1.top.tier, 'stale');
  assert.equal(r1.top.tag, 'STALE LINE');
  assert.equal(r1.top.venue, 'BetRivers');
  assert.equal(r1.top.untested, true);
  assert.equal(r1.staleBooks.has('BetRivers|sp'), true);

  // Tier 1b: board fallback T=2 when sharp-data is absent
  const oMove = {
    pin: [[NOW - 3600, -5.0, 0.50, 222.0, 0.50, 0.65], [NOW, -7.0, 0.50, 222.0, 0.50, 0.65]],
    lad: { sp: { '-5.5': [-130, 110], '-7.0': [-105, -105] }, tot: {}, ml: null },
  };
  const r1b = E.lvOpportunity(G, books1, oMove, null, null, NOW);
  assert.equal(r1b.top.tier, 'stale');
  assert.equal(r1b.top.venue, 'BetRivers');
  assert.equal(r1b.top.gapPts, 1.5);

  // Tier 2: Dual-reference +EV (Pinnacle + liquid Novig agree within 4 pts, US book beats both by 2-10%)
  const books2 = E.lvBooks({
    books: [
      ['FanDuel', -8.5, '+102', '-122', null, null, 221.5, '-110', '-110', null, NOW],
      ['DraftKings', -8.5, '-112', '-108', null, null, 221.5, '-110', '-110', null, NOW],
    ],
  });
  const oDual = {
    pin: [[NOW - 3600, -8.5, 0.52, 221.5, 0.50, 0.76], [NOW, -8.5, 0.52, 221.5, 0.50, 0.76]],
    lad: { sp: { '-8.5': [-114, 104] }, tot: { '221.5': [-105, -105] }, ml: null }, // home fair ~52.1%
  };
  const nvDual = {
    main_spread: { o: ['ORL -8.5', 'CHI +8.5'], bid: [0.515, 0.48], ask: [0.525, 0.49], mid: 0.52, depth: 25000, rest: 40000 },
  };
  const r2 = E.lvOpportunity(G, books2, oDual, nvDual, null, NOW);
  assert.equal(r2.top.tier, 'dual');
  assert.equal(r2.top.tag, '2-REF +EV');
  assert.equal(r2.top.venue, 'FanDuel');
  assert.ok(r2.top.ev >= 0.02 && r2.top.ev <= 0.10);

  // Reject Tier 2 if exchange and Pinnacle disagree by > 4 pts
  const nvDisagree = {
    main_spread: { o: ['ORL -8.5', 'CHI +8.5'], bid: [0.45, 0.54], ask: [0.46, 0.55], mid: 0.455, depth: 25000, rest: 40000 },
  };
  const r2bad = E.lvOpportunity(G, books2, oDual, nvDisagree, null, NOW);
  assert.notEqual(r2bad.top && r2bad.top.tier, 'dual');

  // Tier 3: Exchange lag (Pinnacle ML moved +2.5% in 4h, Novig ask still +3% EV)
  const oLag = {
    pin: [[NOW - 7200, -8.5, 0.50, 221.5, 0.50, 0.60], [NOW, -8.5, 0.50, 221.5, 0.50, 0.635]],
    lad: { sp: {}, tot: {}, ml: [-176, 160] }, // home fair ~63.2%
  };
  const nvLag = {
    ml: { o: ['ORL', 'CHI'], bid: [0.59, 0.39], ask: [0.605, 0.41], mid: 0.5975, depth: 8000, rest: 15000 },
  };
  const r3 = E.lvOpportunity(G, [], oLag, nvLag, null, NOW);
  assert.equal(r3.top.tier, 'lag');
  assert.equal(r3.top.tag, 'EXCH LAG');
  assert.equal(r3.top.venue, 'Novig');
});

test('Rendered nba/projections.html stays in sync with template Game Lines upgrade', () => {
  assert.ok(OUT.includes('function lvOpportunity('), 'rendered page must include lvOpportunity');
  assert.ok(OUT.includes('function lvMoveGrade('), 'rendered page must include lvMoveGrade');
  assert.ok(OUT.includes('function lvLean('), 'rendered page must include lvLean');
  assert.ok(OUT.includes('Best opportunity'), 'rendered page must include Best opportunity sort');
});

test('NBA UI audit regressions stay fixed in template and rendered projections.html', () => {
  for (const [label, src] of [['template', TPL], ['rendered', OUT]]) {
    assert.ok(src.includes('@container lw (max-width:1050px)'), `${label}: .lw-b must stack at 1050px container width`);
    assert.ok(src.includes('@container lwlist (max-width:1050px){.lw-hd{display:none}}'), `${label}: .lw-hd must hide at the same 1050px container width`);
    assert.ok(!src.includes('href="#props"'), `${label}: Player Props links must target #propboard, not legacy #props`);
    assert.ok(!src.includes('[${kLabel}]'), `${label}: ckDots header must not render literal bracketed [minutes] token`);
    assert.ok(!src.includes('nba/docs/pickem-v2.md'), `${label}: Pick\'em banner must not leak internal repo doc path`);
    assert.ok(src.includes('id="lmkt"'), `${label}: Game Lines toolbar must include Spread/Total/ML market toggle`);
    assert.ok(src.includes('id="lfilt"'), `${label}: Game Lines toolbar must include quick filter chips`);
    assert.ok(src.includes('data-goprops='), `${label}: Game Lines open card must include Player props deep-link`);
  }
});

test('EXCH LAG deducts Novig taker fee (0.03 * p * (1 - p)) before requiring >= 1% net EV', () => {
  const oLag = {
    pin: [[NOW - 7200, -8.5, 0.50, 221.5, 0.50, 0.60], [NOW, -8.5, 0.50, 221.5, 0.50, 0.635]],
    lad: { sp: {}, tot: {}, ml: [-176, 160] }, // home fair ~0.632
  };
  // Gross EV ~+1.4% (0.632 / 0.623 - 1) drops to ~+0.3% after 0.70c taker fee -> must NOT fire EXCH LAG
  const nvThin = { ml: { o: ['ORL', 'CHI'], bid: [0.610, 0.375], ask: [0.623, 0.390], mid: 0.6165, depth: 8000, rest: 15000 } };
  const rThin = E.lvOpportunity(G, [], oLag, nvThin, null, NOW);
  assert.notEqual(rThin.top && rThin.top.tier, 'lag');

  // Gross EV ~+4.5% (0.632 / 0.605 - 1) stays > +3% net after 0.72c taker fee -> fires EXCH LAG with fee stored
  const nvWide = { ml: { o: ['ORL', 'CHI'], bid: [0.590, 0.390], ask: [0.605, 0.410], mid: 0.5975, depth: 8000, rest: 15000 } };
  const rWide = E.lvOpportunity(G, [], oLag, nvWide, null, NOW);
  assert.equal(rWide.top && rWide.top.tier, 'lag');
  assert.ok(rWide.top.fee > 0.005 && rWide.top.ev < rWide.top.fair / 0.605 - 1);
});

test('lvPinUnderShadow detects >= 1.5 pt Pinnacle total drop and best US under at -115 or better (context only)', () => {
  const books = E.lvBooks({
    books: [
      ['Pinnacle', -5.5, '-105', '-105', null, null, 224.0, '-105', '-105', null, NOW],
      ['DraftKings', -5.5, '-110', '-110', null, null, 224.5, '-108', '-112', null, NOW],
      ['FanDuel', -5.5, '-110', '-110', null, null, 224.5, '-110', '-110', null, NOW],
      ['BetMGM', -5.5, '-110', '-110', null, null, 225.0, '-102', '-122', null, NOW], // worse than -115 -> ineligible
    ],
  });
  const oDrop = { pin: [[NOW - 7200, -5.5, 0.5, 226.0, 0.5, 0.6], [NOW, -5.5, 0.5, 224.0, 0.5, 0.6]] };
  const hit = E.lvPinUnderShadow(G, books, oDrop, NOW);
  assert.ok(hit);
  assert.equal(hit.drop, 2.0);
  assert.equal(hit.best.venue, 'FanDuel'); // 224.5 -110 beats DK 224.5 -112; BetMGM -122 excluded
  assert.equal(hit.best.line, 224.5);
  assert.equal(hit.best.price, -110);

  // < 1.5 pt drop -> null
  const oSmall = { pin: [[NOW - 7200, -5.5, 0.5, 225.0, 0.5, 0.6], [NOW, -5.5, 0.5, 224.0, 0.5, 0.6]] };
  assert.equal(E.lvPinUnderShadow(G, books, oSmall, NOW), null);
});


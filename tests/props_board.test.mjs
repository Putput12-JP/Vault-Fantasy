/* The prop board (scripts/build-props-board.mjs) is anchored on the exchange; Pinnacle is the check. run: node --test tests/props_board.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import { buildPropsBoard, nkey } from '../scripts/build-props-board.mjs';

const now = new Date().toISOString(), nowS = Date.now() / 1000;
const feed = (extra = {}) => ({
  generated: now, vegas_meta: { props_pp_generated: now },
  vegas_player_props: { 7: { name: 'Test Player', team: 'WAS', pos: 'WR', lines: { rec: { line: 4.5, quotes: [
    { book: 'Pinnacle', line: 4.5, over: -110, under: -110 },
    { book: 'DraftKings', line: 4.5, over: 110, under: -140 },        // Over at +110 costs 47.6%
    ...(extra.quotes || [])] } } } },
});
const nk = nkey('Test Player');
const novig = (mid, over = {}) => ({ generated: now, markets: { rec: { [nk]: [{ k: 4.5, mid, spr: 0.02, depth: 500, oa: mid + 0.01, ob: mid - 0.01, ua: 1 - mid + 0.01, ub: 1 - mid - 0.01, t: nowS, ...over }] } } });
const kalshi = (fair) => ({ generated: now, markets: { rec: { [nk]: [{ k: 4.5, fair, spr: 0.02, oi: 1000 }] } } });
const row = (b) => b.rows.find(r => r.pid === '7');

test('with an exchange, the fair price is the exchange and Pinnacle is carried as the check', () => {
  const r = row(buildPropsBoard({ feed: feed(), kalshi: kalshi(0.54), novig: novig(0.56) }));
  assert.equal(r.fairSrc, 'Novig + Kalshi');
  assert.deepEqual(r.fairFrom, ['Novig', 'Kalshi']);
  assert.ok(Math.abs(r.fair - 0.55) < 1e-9);
  assert.ok(Math.abs(r.pinFair - 0.5) < 0.01, 'Pinnacle is -110 / -110');
  assert.equal(r.call.src, 'DraftKings', 'the call is the book price, never an exchange venue');
  assert.ok(Math.abs(r.call.ev - (0.55 / (100 / 210) - 1)) < 1e-3);
});

test('an exchange venue is never the call when the exchange is the anchor', () => {
  const r = row(buildPropsBoard({ feed: feed(), kalshi: kalshi(0.54), novig: novig(0.56) }));
  for (const side of ['over', 'under']) for (const v of r[side].venues) if (v.kind === 'exchange') assert.equal(v.ev, null);
  assert.notEqual(r.call.kind, 'exchange');
});

test('a call Pinnacle prices the other way, or far from the exchange, says so', () => {
  const r = row(buildPropsBoard({ feed: feed(), kalshi: kalshi(0.62), novig: novig(0.62) }));
  assert.equal(r.fairSrc, 'Novig + Kalshi');
  assert.ok(r.call.pinEdge != null);
  assert.ok(r.call.check.some(x => /Pinnacle is [\d.]+ points from the exchange/.test(x)));
  const r2 = row(buildPropsBoard({ feed: feed({ quotes: [] }), kalshi: kalshi(0.30), novig: novig(0.30) }));
  const under = r2.call && r2.call.side === 'under';
  if (under) assert.ok(r2.call.check.some(x => /other way|points from the exchange/.test(x)));
});

test('without a usable exchange the old rule stands: Pinnacle is the fair price', () => {
  const r = row(buildPropsBoard({ feed: feed(), kalshi: { generated: now, markets: {} }, novig: { generated: now, markets: {} } }));
  assert.equal(r.fairSrc, 'Pinnacle');
  assert.equal(r.fairFrom, null);
  const thin = row(buildPropsBoard({ feed: feed(), kalshi: kalshi(0.54), novig: novig(0.56, { depth: 10, spr: 0.2 }) }));
  assert.equal(thin.fairSrc, 'Kalshi', 'a thin Novig quote is not an anchor; the liquid Kalshi strike is');
});

test('a stale exchange is not an anchor', () => {
  const old = new Date(Date.now() - 3 * 3600 * 1000).toISOString();
  const r = row(buildPropsBoard({ feed: feed(), kalshi: { ...kalshi(0.54), generated: old }, novig: { ...novig(0.56), generated: old } }));
  assert.equal(r.fairSrc, 'Pinnacle');
});

// ── #propboard 7-preset suite (ui/props_board.js): the real file, run in a vm with a stub browser ──
import fs from 'node:fs';
import vm from 'node:vm';
import { spawnSync } from 'node:child_process';

const PB_SRC = fs.readFileSync(new URL('../nba/ui/props_board.js', import.meta.url), 'utf8');
function loadPBX(trData) {
  const ctx = { console, localStorage: { getItem: () => null, setItem() {}, removeItem() {} }, location: { hash: '' }, addEventListener() {},
    matchMedia: () => ({ matches: false, addEventListener() {} }), fetch: () => Promise.reject(new Error('no net')),
    document: { head: { appendChild() {} }, createElement: () => ({}), getElementById: () => null, addEventListener() {} } };
  ctx.amP = a => { a = +a; return a > 0 ? 100 / (a + 100) : -a / (-a + 100); };     // page global (template)
  if (trData !== undefined) ctx.TRANKS0 = trData;
  ctx.window = ctx; vm.createContext(ctx); vm.runInContext(PB_SRC, ctx);
  return ctx.PBX._t;
}
const TEAMS = { OPP_FAST: 30, OPP_21: 21, OPP_20: 20, OPP_SLOW: 1, OPP_10: 10, OPP_11: 11 };
const trDoc = () => ({ teams: { ...Object.fromEntries(Object.entries(TEAMS).map(([t, rk]) => [t, { L10: { pace: [rk, 100] } }])), NOPACE: { L10: {} } } });
// a minimal board row: one book price, the model's signals preset on the row
const mkRow = (side, opp, sig) => ({ r: { name: 'P', e: { s: 'ra', g: 1, p: 1 }, _sig: sig, _logs: { all: [] } }, side, opp, fams: { book: { edge: 0.02, g: 'go', price: '-110', side: side === 'o' ? 'over' : 'under' } },
  sc: {}, orank: null, g: null, h: null });
const sigL = (ms, lv) => ({ ms, tier: 'lean', kf: 2, ka: 0, lv });
const pass = (T, f, x) => { Object.assign(T.S.f, T.FDEF, f); return T.filtered([x]).length === 1; };

test('TRANKS0 seeds the opponent rankings with zero fetch lag; null falls back to the async fetch', () => {
  const T = loadPBX(trDoc());
  assert.ok(T.trGet(), 'the first call returns the embedded file, not null');
  assert.equal(T.trGet().teams.OPP_FAST.L10.pace[0], 30);
  const cold = loadPBX(null);
  assert.equal(cold.trGet(), null, 'no embedded file: null on the first call while the fetch runs');
  assert.equal(loadPBX({ nope: 1 }).trGet(), null, 'an embedded object without teams is ignored');
});

test('Sim L1 filter: lvl -1 passes level 1 only, lvl > 0 keeps level >= N', () => {
  const T = loadPBX(null);
  const x = lv => mkRow('o', null, sigL('O', lv));
  assert.ok(pass(T, { lvl: -1 }, x(1)));
  for (const lv of [2, 3, 4]) assert.ok(!pass(T, { lvl: -1 }, x(lv)), `L${lv} fails the L1-only gate`);
  assert.ok(pass(T, { lvl: 2 }, x(4)));
  assert.ok(pass(T, { lvl: 2 }, x(2)));
  assert.ok(!pass(T, { lvl: 2 }, x(1)));
  assert.ok(!pass(T, { lvl: -1 }, mkRow('u', null, sigL('O', 1))), 'the other side of the model never passes');
  Object.assign(T.S.f, T.FDEF, { lvl: -1 });
  assert.equal(T.fActive().find(a => a[0] === 'lvl')[1], 'Props Sim L1 only');
  T.fClear('lvl'); assert.equal(T.S.f.lvl, null);
});

test('L10 pace top-N filter: Over needs rank >= 31 - N, Under needs rank <= N, a missing rank fails', () => {
  const T = loadPBX(trDoc());
  const o = opp => mkRow('o', opp, null), u = opp => mkRow('u', opp, null);
  assert.ok(pass(T, { paceL10: 10 }, o('OPP_FAST')));
  assert.ok(pass(T, { paceL10: 10 }, o('OPP_21')));
  assert.ok(!pass(T, { paceL10: 10 }, o('OPP_20')));
  assert.ok(!pass(T, { paceL10: 10 }, o('OPP_SLOW')), 'the slow end is the wrong end for an Over');
  assert.ok(pass(T, { paceL10: 10 }, u('OPP_SLOW')));
  assert.ok(pass(T, { paceL10: 10 }, u('OPP_10')));
  assert.ok(!pass(T, { paceL10: 10 }, u('OPP_11')));
  assert.ok(!pass(T, { paceL10: 10 }, u('OPP_FAST')), 'the fast end is the wrong end for an Under');
  for (const side of ['o', 'u']) {
    assert.ok(!pass(T, { paceL10: 10 }, mkRow(side, 'NOPACE', null)), 'a team with no L10 pace fails');
    assert.ok(!pass(T, { paceL10: 10 }, mkRow(side, 'UNKNOWN', null)), 'an unknown team fails');
    assert.ok(!pass(T, { paceL10: 10 }, mkRow(side, null, null)), 'no opponent fails');
  }
  assert.ok(pass(T, { paceL10: null }, o('UNKNOWN')), 'filter off: nothing is checked');
  assert.ok(!pass(loadPBX(null), { paceL10: 10 }, u('OPP_SLOW')), 'rankings not loaded yet: fails closed');
  Object.assign(T.S.f, T.FDEF, { paceL10: 10 });
  assert.equal(T.fActive().find(a => a[0] === 'paceL10')[1], 'Opponent L10 pace top 10');
  T.fClear('paceL10'); assert.equal(T.S.f.paceL10, null);
});

test('presets: 7 of them, preset keys include paceL10, presetOn toggles cleanly, no em dashes', () => {
  const T = loadPBX(null);
  const all = Object.values(T.MPRESETS).flat();
  assert.deepEqual(all.map(p => p.id), ['ctx_am_l1', 'line_val_bp', 'pts_am_lean_even', 'reb_un_am_strong', '3pm_un_a_soft', 'pra_3ag_even', 'ra_un_am_pace']);
  assert.ok(T.PKEYS.includes('paceL10') && T.PKEYS.includes('lvl'));
  for (const p of all) {
    assert.ok(T.PKEYS.every(k => k in p.f), `${p.id} sets every preset key`);
    assert.ok(!/—|–/.test(p.lbl + p.tip), `${p.id}: no em or en dash`);
    Object.assign(T.S.f, T.FDEF, p.f); T.S.stat = p.st; T.S.side = p.side || 'all';
    assert.ok(T.presetOn(p), `${p.id} is on when its filters are set`);
    assert.equal(all.filter(q => T.presetOn(q)).length, 1, `${p.id} lights only itself`);
    T.S.f.paceL10 = T.S.f.paceL10 === 10 ? null : 10;
    assert.ok(!T.presetOn(p), `${p.id} goes off when the pace key changes`);
  }
  assert.equal(T.ALL_PRESETS.ctx_am_l1.f.lvl, -1);
  assert.equal(T.ALL_PRESETS.ra_un_am_pace.f.paceL10, 10);
});

test('pace and Sim L1 gates combine with the preset odds window through the board filter', () => {
  const T = loadPBX(trDoc());
  const row = (opp, price, lv) => { const x = mkRow('u', opp, sigL('U', lv)); x.fams.book.price = price; return x; };
  const p = T.ALL_PRESETS.ra_un_am_pace.f, q = T.ALL_PRESETS.ctx_am_l1.f;
  assert.ok(pass(T, { paceL10: p.paceL10, oMin: p.oMin, oMax: p.oMax }, row('OPP_SLOW', '-110', 1)));
  assert.ok(!pass(T, { paceL10: p.paceL10, oMin: p.oMin, oMax: p.oMax }, row('OPP_SLOW', '-200', 1)), 'outside -160 to +115');
  assert.ok(!pass(T, { paceL10: p.paceL10, oMin: p.oMin, oMax: p.oMax }, row('OPP_FAST', '-110', 1)));
  assert.ok(pass(T, { lvl: q.lvl, sig: q.sig, oMin: q.oMin, oMax: q.oMax }, row('OPP_SLOW', '+100', 1)));
  assert.ok(!pass(T, { lvl: q.lvl, sig: q.sig, oMin: q.oMin, oMax: q.oMax }, row('OPP_SLOW', '+100', 3)));
});

test('MPRESETS mirror PRESET_DEFS in scripts/build_prop_grades.py: same order, same parameters', () => {
  const py = spawnSync('python3', ['-c', 'import json,sys; sys.path.insert(0, "nba/scripts"); import build_prop_grades as G; print(json.dumps(G.PRESET_DEFS))'],
    { cwd: new URL('..', import.meta.url).pathname, encoding: 'utf8', env: process.env });
  assert.equal(py.status, 0, py.stderr);
  const defs = JSON.parse(py.stdout), T = loadPBX(null), js = Object.values(T.MPRESETS).flat();
  assert.deepEqual(js.map(p => p.id), defs.map(d => d[0]));
  const am = n => n == null ? '' : (n > 0 ? '+' : '') + n;
  defs.forEach(([id, stat, side, gr, sig, ag, lv, ed, emax, odds, soft, moved, pace], i) => {
    const p = js[i];
    assert.equal(p.st, stat || 'all', id + ' market');
    assert.equal(p.side || null, side, id + ' side');
    assert.deepEqual(JSON.parse(JSON.stringify(p.f)), {
      grade: gr || null, sig: sig || 'any', agree: ag || null, lvl: lv || null, minEdge: ed == null ? null : Math.round(ed * 100), maxEdge: emax == null ? null : Math.round(emax * 100),
      oMin: odds ? am(odds[0]) : '', oMax: odds ? am(odds[1]) : '', oppFav: !!soft, moved: moved ? 'with' : 'any', paceL10: pace || null }, id + ' filters');
  });
});

test('boot order: TRANKS0 is declared before the props board IIFE in the template and the rendered page', () => {
  const tpl = fs.readFileSync(new URL('../nba/ui/projections.template.html', import.meta.url), 'utf8');
  const decl = [...tpl.matchAll(/^const TRANKS0 = \/\*TEAMRANKS\*\/null;/gm)];
  assert.equal(decl.length, 1, 'exactly one TRANKS0 declaration in the template');
  assert.equal([...tpl.matchAll(/^const TR0 = /gm)].length, 1, 'the track ledger TR0 is still declared once');
  const pb = tpl.indexOf('\n/*PROPS_BOARD_JS*/');
  assert.ok(pb > 0 && decl[0].index < pb, 'template: TRANKS0 declared before /*PROPS_BOARD_JS*/');

  const html = fs.readFileSync(new URL('../nba/projections.html', import.meta.url), 'utf8');
  const m = html.match(/<script id="vault-app-src"[^>]*>([\s\S]*?)<\/script>/);
  assert.ok(m, 'rendered page has <script id="vault-app-src">');
  const src = m[1];
  const d2 = [...src.matchAll(/^const TRANKS0 = /gm)];
  assert.equal(d2.length, 1, 'exactly one TRANKS0 declaration in vault-app-src');
  const pbx = src.indexOf('window.PBX = (() => {');
  assert.ok(pbx > 0 && d2[0].index < pbx, 'rendered: TRANKS0 declared before window.PBX');
  new vm.Script(src, { filename: 'vault-app-src.js' });   // node --check equivalent: parses without SyntaxError
});

test('boot: props board IIFE does not throw when TRANKS0 is declared after it (temporal dead zone safe)', () => {
  const ctx = { console, localStorage: { getItem: () => null, setItem() {}, removeItem() {} }, location: { hash: '' }, addEventListener() {},
    matchMedia: () => ({ matches: false, addEventListener() {} }), fetch: () => Promise.reject(new Error('no net')),
    document: { head: { appendChild() {} }, createElement: () => ({}), getElementById: () => null, addEventListener() {} } };
  ctx.amP = a => { a = +a; return a > 0 ? 100 / (a + 100) : -a / (-a + 100); };
  ctx.window = ctx; vm.createContext(ctx);
  vm.runInContext(PB_SRC + '\nconst TRANKS0 = ' + JSON.stringify(trDoc()) + ';', ctx);   // old top-level read threw ReferenceError here
  assert.ok(ctx.PBX && ctx.PBX._t, 'window.PBX exists after boot');
  assert.equal(ctx.PBX._t.trGet().teams.OPP_FAST.L10.pace[0], 30, 'lazy read still uses the embedded file');
});

/* NBA Player Props list (nba/ui/props_board.js): preset counts, filter chips, the filter panel and the row. The real file, run in a vm with a stub browser.
   run: node --test tests/nba_props_table.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const SRC = fs.readFileSync(new URL('../nba/ui/props_board.js', import.meta.url), 'utf8');
function load(){
  const ctx = { console, localStorage: { getItem: () => null, setItem() {}, removeItem() {} }, location: { hash: '' }, addEventListener() {},
    matchMedia: () => ({ matches: false, addEventListener() {} }), fetch: () => Promise.reject(new Error('no net')),
    document: { head: { appendChild() {} }, createElement: () => ({}), getElementById: () => null, addEventListener() {} } };
  ctx.amP = a => { a = +a; return a > 0 ? 100 / (a + 100) : -a / (-a + 100); };
  ctx.esc = v => String(v).replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`);     // page globals (template)
  ctx.TRANKS0 = { teams: {} };
  ctx.window = ctx; vm.createContext(ctx); vm.runInContext(SRC, ctx);
  return ctx.PBX._list;
}
const plain = v => JSON.parse(JSON.stringify(v));

test('counting the presets leaves the reader\'s own filters exactly as they were', () => {
  const T = load();
  Object.assign(T.S, { stat: 'reb', side: 'u', q: 'jo' }); T.S.f.minEdge = 2;
  const before = plain(T.S), n = T.presetCounts([]);
  assert.deepEqual(plain(T.S), before);
  assert.deepEqual(Object.keys(n).sort(), Object.values(T.ALL_PRESETS).map(p => p.id).sort(), 'every preset has a count');
  assert.ok(Object.values(n).every(v => v === 0), 'an empty board finds nothing');
});

test('an active preset is one chip, and a filter added on top is its own chip', () => {
  const T = load(), p = Object.values(T.ALL_PRESETS)[0];
  Object.assign(T.S, { stat: p.st, side: p.side || 'all', mPreset: p.id }); Object.assign(T.S.f, plain(T.FDEF), plain(p.f));
  assert.ok(T.presetOn(p));
  const c = T.chips();
  assert.equal(c.length, 1); assert.equal(c[0][0], 'preset'); assert.match(c[0][1], /^Preset: /);
  Object.assign(T.S, { mPreset: null }); Object.assign(T.S.f, plain(T.FDEF), { minEdge: 2 });
  assert.ok(T.chips().every(([k]) => k !== 'preset'), 'no preset chip without a preset');
  assert.ok(T.chips().some(([k]) => k === 'minEdge'));
});

test('the filter panel says which choices are on to a screen reader, and has no em dash', () => {
  const T = load(); Object.assign(T.S.f, plain(T.FDEF), { minEdge: 2 });
  const h = T.filterPanel();
  assert.match(h, /data-f="minEdge" data-v="2" aria-pressed="true"/);
  assert.match(h, /data-f="minEdge" data-v="null" aria-pressed="false"/);
  assert.ok(!h.includes('\u2014'));
});

test('every helper the page calls still exists: the full prop page needs the injury tag', () => {
  // the list redesign once dropped a helper that only the full prop page used
  for (const m of new Set([...SRC.matchAll(/\$\{(\w+)\((?:r|x)\)\}/g)].map(m => m[1])))
    assert.match(SRC, new RegExp(`(?:const|let|function)\\s+${m}\\b|[,{]\\s*${m}\\s*[=:(]`), `${m} is called but never defined`);
});

test('activating an either-side preset resets S.side to all, and toggling oppFav clears S.mPreset', () => {
  const T = load();
  T.S.side = 'u';
  T.apply({ preset: 'pts_am_lean_even' });
  assert.equal(T.S.side, 'all');
  assert.equal(T.S.mPreset, 'pts_am_lean_even');
  assert.ok(T.presetOn(T.ALL_PRESETS.pts_am_lean_even));
  T.apply({ f: 'oppFav' });
  assert.equal(T.S.f.oppFav, true);
  assert.equal(T.S.mPreset, null);
  assert.ok(!T.presetOn(T.ALL_PRESETS.pts_am_lean_even));
});

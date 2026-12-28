import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const ROOT = path.resolve(import.meta.dirname, '..');
const TPL = fs.readFileSync(path.join(ROOT, 'nba', 'ui', 'projections.template.html'), 'utf8');
const OUT = fs.readFileSync(path.join(ROOT, 'nba', 'projections.html'), 'utf8');
const CRM = fs.readFileSync(path.join(ROOT, 'nba', 'ui', 'crm.css'), 'utf8');

function loadGlkHelpers() {
  const start = TPL.indexOf('// ── Game Lines Player-Props table helpers');
  const end = TPL.indexOf('function lineCard(g, B, status){');
  assert.ok(start > 0 && end > start, 'Game Lines table helper block not found in template');
  const block = TPL.slice(start, end);

  const pDevigM = TPL.match(/function pDevig\([^)]*\)\{[\s\S]*?\n\}/);
  const ladFairM = TPL.match(/function ladFair\([^)]*\)\{[\s\S]*?\n\}/);
  const nvTeamM = TPL.match(/const nvTeam = [^\n]+/);
  const nvLineM = TPL.match(/function nvLine\([^)]*\)\{[\s\S]*?\n\}/);
  assert.ok(pDevigM && ladFairM && nvTeamM && nvLineM, 'Required core helpers not found in template');

  const ctx = {
    Math, Date, Number, String, Array, Object, Set, Map, JSON, parseInt, parseFloat, isNaN,
    amP: a => { const n = Number(a); return !n ? null : n < 0 ? -n / (-n + 100) : 100 / (n + 100); },
    esc: s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c])),
    lvAbbr: n => String(n).slice(0, 3).toUpperCase(),
    lvF1: x => (x > 0 ? '+' : '') + Number(x).toFixed(1),
    lvPx: x => x == null ? '-' : (Number(x) > 0 ? '+' + Number(x) : String(x)),
    usdK: x => Math.abs(x) >= 1000 ? '$' + (Math.abs(x) / 1000).toFixed(1) + 'k' : '$' + Math.abs(Math.round(x)),
    sv: { watch: new Set() },
    TRANKS0: {
      teams: {
        BOS: { L10: { pace: [22, 97.4], defrtg: [3, 108.1] }, all: { pace: [20, 98.0], defrtg: [4, 109.2] } },
        NYK: { all: { pace: [28, 96.2], defrtg: [9, 111.4] } },
      },
    },
    localStorage: { setItem() {} },
    view: 'lines',
    renderSlate: () => {},
  };
  vm.createContext(ctx);
  vm.runInContext(`
    ${pDevigM[0]}
    ${ladFairM[0]}
    ${nvTeamM[0]}
    ${nvLineM[0]}
    ${block}
    this.__exports = { GLK_BK, GLK_CTX, glkBkChip, glkHold, glkTeamTempo, glkAltLadder };
  `, ctx);
  return ctx.__exports;
}

const H = loadGlkHelpers();

test('glkHold computes two-way book overround percentage and returns empty string for incomplete prices', () => {
  assert.equal(H.glkHold(-110, -110), '4.8%');
  assert.equal(H.glkHold(-105, -105), '2.4%');
  assert.equal(H.glkHold(-110, null), '');
  assert.equal(H.glkHold(0, -110), '');
});

test('glkBkChip renders branded sportsbook chips and safely falls back for unknown venues', () => {
  const dk = H.glkBkChip('DraftKings');
  assert.match(dk, /class="glk-bk"/);
  assert.match(dk, />DK</);
  const pin = H.glkBkChip('Pinnacle');
  assert.match(pin, />PIN</);
  const unk = H.glkBkChip('CustomBook');
  assert.match(unk, />CUS</);
});

test('glkTeamTempo combines TRANKS0 L10/all ranks with GLK_CTX recent game scoring', () => {
  H.GLK_CTX.d = {
    g: {
      BOS: {
        '20261227': [118, 104],
        '20261225': [112, 115],
        '20261223': [121, 109],
      },
    },
  };
  const bos = H.glkTeamTempo('BOS');
  assert.equal(bos.paceRk, 22);
  assert.equal(bos.paceVal, 97.4);
  assert.equal(bos.defRk, 3);
  assert.equal(bos.defVal, 108.1);
  assert.equal(bos.sznDefRk, 4);
  assert.equal(bos.rec, '2-1');
  assert.equal(bos.ppg, 117);
  assert.equal(bos.opp, 109.3);
  assert.equal(bos.avgTot, 226.3);

  // Team without L10 falls back to season ranks and null scoring
  const nyk = H.glkTeamTempo('NYK');
  assert.equal(nyk.paceRk, 28);
  assert.equal(nyk.defRk, 9);
  assert.equal(nyk.rec, null);
});

test('glkAltLadder compares Pinnacle half-point fair odds against Novig bid/ask for spreads and totals', () => {
  const G = { id: '401937108', away: 'CHI', home: 'ORL' };
  const o = {
    lad: {
      sp: { '-6.5': [-115, 105], '-7.5': [102, -112] },
      tot: { '221.5': [-105, -105], '222.5': [105, -115] },
    },
  };
  const NV = {
    spreads: [
      { o: ['ORL -6.5', 'CHI +6.5'], bid: [0.49, 0.49], ask: [0.50, 0.51], mid: 0.495, depth: 12500 },
    ],
    totals: [
      { k: 221.5, bid: [0.48, 0.49], ask: [0.49, 0.51], mid: 0.485, depth: 9400 },
    ],
  };

  const spHtml = H.glkAltLadder(G, o, NV, 'sp', -6.5);
  assert.match(spHtml, /ORL -6\.5/);
  assert.match(spHtml, /class="glk-main"/);
  assert.match(spHtml, /49¢ \/ 50¢/);
  assert.match(spHtml, /\$12\.5k/);
  assert.match(spHtml, /\+\d+\.\d+% ORL/);

  const totHtml = H.glkAltLadder(G, o, NV, 'tot', 221.5);
  assert.match(totHtml, /221\.5/);
  assert.match(totHtml, /48¢ \/ 49¢/);
  assert.match(totHtml, /\$9\.4k/);

  const emptyHtml = H.glkAltLadder(G, { lad: {} }, null, 'sp', -6.5);
  assert.match(emptyHtml, /No Pinnacle alt-spread ladder recorded/);
});

test('Game Lines Player-Props table markup and CSS stay wired in template, crm.css, and rendered projections.html', () => {
  for (const token of ['.glk-tabs', '.glk-games', '.glk-tool', '.glk-tw', '.glk-th', '.glk-tr', '.glk-xp', '.glk-sum', '.glk-ft', '.glk-crd']) {
    assert.ok(CRM.includes(token), `crm.css must define ${token}`);
    assert.ok(OUT.includes(token), `rendered projections.html must inline ${token}`);
  }
  for (const [label, src] of [['template', TPL], ['rendered', OUT]]) {
    assert.ok(src.includes("classList.toggle('glk-mode', lines)"), `${label}: #v-slate must scope glk-mode strictly to lines view`);
    assert.ok(src.includes('nba-lines-watch'), `${label}: watch list must persist separately from nba-bets`);
    assert.ok(src.includes('Book board & alts'), `${label}: dropdown must include Book board & alts tab`);
    assert.ok(src.includes('Line movement'), `${label}: dropdown must include Line movement tab`);
    assert.ok(src.includes('Signals & injuries'), `${label}: dropdown must include Signals & injuries tab`);
    assert.ok(src.includes('Tempo & flow'), `${label}: dropdown must include Tempo & flow tab`);
    assert.ok(src.includes('Key outs'), `${label}: filter bar must include Key outs filter`);
  }
});

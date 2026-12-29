/* The Plays table and play detail (npc-). Stored numbers only, and the two records are never added together. node --test tests/nba_plays_table.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = f => fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8');
const BEST = 1797919200, NOW = Date.now() / 1000;
const BOUGHT = [{ id: 'a', status: 'won', units: 4.39, cost: 5, paid: .5325, px: .525, toWin: 4.39 }, { id: 'e', status: 'open', units: 0, cost: 6, paid: .5702, px: .5628, toWin: 4.52 }];
function load(f, o = {}) {
  const h = src(f), a = h.indexOf('const NPC_N ='), b = h.indexOf('function renderPlays(){');
  assert.ok(a > 0 && b > a, 'table code present in ' + f);
  const ctx = { MINUS: '-', DASH: '--', TZL: 'CT', NPL_RN: { 'nba-m6-edge': 'M6 Edge', 'nba-7preset': '7 Presets' }, NPL_RULES: [['all', 'All'], ['nba-m6-edge', 'M6 Edge'], ['nba-7preset', '7 Presets']], NPL_ACTIVE: ['nba-m6-edge', 'nba-7preset'],
    esc: s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])), nplRule: p => p.rule, nplOld: p => p.start < BEST, nplS: (x, d) => (x > 0 ? '+' : '') + x.toFixed(d), nplC: () => '', nplAm: String, stAmOf: p => p >= .5 ? Math.round(-100 * p / (1 - p)) : Math.round(100 * (1 - p) / p), smAb: String,
    nplTxt: p => p.prop.side + ' ' + p.prop.line, nplFace: () => '', nplLbl: () => 'Dec 22', nplDay: t => Math.floor(t / 86400), nplClk: () => '7 PM CT', nplBotCell: () => 'BOT', nvCell: () => '', nplUsd: x => (x < 0 ? '-' : '+') + '$' + Math.abs(x).toFixed(2), NVL: { d: {} }, nvBought: () => o.bought || BOUGHT,
    nvStats: bs => { const s = bs.filter(b => b.status !== 'open'), w = s.filter(b => b.status === 'won').length, u = s.reduce((t, b) => t + b.units, 0), c = s.reduce((t, b) => t + b.cost, 0); return { n: s.length, w, l: s.length - w, u, roi: c ? u / c : null }; }, SMP: {}, $: () => null, document: { addEventListener() {} }, NPL_LBL: { reb: 'Reb', ast: 'Ast' }, etFmt: () => '8 PM',
    nplStats: rs => { const s = rs.filter(r => r.status === 'won' || r.status === 'lost'), w = s.filter(r => r.status === 'won').length, u = s.reduce((t, r) => t + r.units, 0); return { n: s.length, w, l: s.length - w, u, roi: s.length ? u / s.length : null }; } };
  vm.createContext(ctx); vm.runInContext(h.slice(a, b) + ';this.api={NPV,NPC,npcTable,npcEdge,npcFair,npcList}', ctx);
  return ctx.api;
}
const mk = (id, o) => ({ id, rule: 'nba-m6-edge', start: BEST + 9e4, status: 'won', units: 0.9, first: { m6Fair: .57, m6Grade: 'B+', price: { am: -115, p: .5349, book: 'bet365' } }, prop: { name: 'Player ' + id, team: 'DEN', side: 'under', line: 5.5 }, ...o });
const ALL = [mk('a'), mk('b', { status: 'lost', units: -1 }), mk('c', { start: BEST - 9e4 }), mk('d', { start: BEST - 9e4, rule: 'nba-7preset', first: { price: { am: 100, p: .5, book: 'lock' } } }), mk('e', { status: 'open', start: NOW + 3600, units: undefined })];

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('Plays table: ' + f, () => {
    const A = load(f);
    assert.ok(Math.abs(A.npcEdge(ALL[0]) - .0351) < 1e-9);
    assert.equal(A.npcEdge(ALL[3]), null, 'no stored fair means no edge');
    assert.ok(Math.abs(A.npcEdge(mk('z', { rule: 'nba-7preset', first: { fair: .5, price: { am: -103, p: .5075 } } })) + .0075) < 1e-9, 'a 7 Presets play shows its stored fair, and a minus when bought over it');
    let h = A.npcTable(ALL, {}, {});
    assert.match(h, /data-t="open" aria-pressed="true"/, 'open plays first when there are any');
    assert.match(h, /BOT/); assert.equal((h.match(/<tr data-p/g) || []).length, 1);
    assert.match(h, />Bought at<[^]*>To win</); assert.match(h, />-133<\/td>/); assert.match(h, />\$4\.52<\/td>/); assert.match(h, /npc-mb">-133, to win \$4\.52</);
    assert.equal((h.match(/<th[ >]/g) || []).length, (h.match(/<tr data-p="e"[^]*?<\/tr>/)[0].match(/<td/g) || []).length, 'open tab: as many headers as cells');
    A.NPC.tab = 'done'; h = A.npcTable(ALL, {}, {});
    assert.equal((h.match(/has not bought this/g) || []).length, 6, 'a play the bot did not buy shows no bought price or win');
    assert.equal((h.match(/<tr data-p/g) || []).length, 4);
    assert.match(h, /Not stored/);
    assert.match(h, /new rule <b>1-1<\/b>/); assert.match(h, /old rule <b>2-0<\/b>/);
    assert.match(h, /Bought <b>1-0<\/b><b class="">\+\$4\.39<\/b>\+87\.8% ROI, 1 bet</); assert.equal((h.match(/>Bought<\/span>/g) || []).length, 1, 'only the settled bet is marked');
    assert.doesNotMatch(h, /3-1/, 'the two records are never added together');
    assert.equal((h.match(/<th[ >]/g) || []).length, (h.match(/<tr data-p="a"[^]*?<\/tr>/)[0].match(/<td/g) || []).length, 'as many headers as cells');
    A.NPC.per = 'new'; h = A.npcTable(ALL, {}, {}); assert.doesNotMatch(h, /old rule/); assert.doesNotMatch(h, /<div>Bought/); assert.deepEqual([...A.npcList(ALL).rows.map(p => p.id)].sort(), ['a', 'b']);
    A.NPC.per = 'bot'; h = A.npcTable(ALL, {}, {}); assert.deepEqual([...A.npcList(ALL).rows.map(p => p.id)], ['a']); assert.match(h, /<div>Bought/); assert.doesNotMatch(h, /All picks, /);
    A.NPC.rule = 'nba-7preset'; assert.match(A.npcTable(ALL, {}, {}), /Bought <b>None settled/, 'a rule filter counts only what is listed'); A.NPC.rule = 'all';
    A.NPC.per = 'all'; A.NPC.q = '"><img src=x>'; h = A.npcTable(ALL, {}, {}); assert.doesNotMatch(h, /<img src=x>/, 'the search text is escaped'); assert.match(h, /No plays match/);
  });
}
test('open plays: a finished game waiting for its grade sits under the ones still to play', () => {
  const A = load('projections.html'), o = (id, h) => mk(id, { status: 'open', start: NOW + h * 3600, prop: { name: id, team: 'DEN', side: 'under', line: 5.5, gid: id } });
  A.NPV.g.done = { state: 'post', done: true, final: true, ath: {}, at: NOW };
  assert.deepEqual([...A.npcList([o('done', -5), o('next', 1), o('live', -.5)]).rows.map(p => p.id)], ['live', 'next', 'done']);
});
test('the kit is credited and its license ships with the page', () => {
  assert.match(fs.readFileSync(new URL('../licenses/sales-crm-MIT.txt', import.meta.url), 'utf8'), /Copyright \(c\) 2026 Kargul Studio[^]*Permission is hereby granted/);
});

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('Plays table: hard-capped at 15 rows: ' + f, () => {
    const A = load(f), many = Array.from({ length: 103 }, (_, i) => mk('p' + i)), n = h => (h.match(/<tr data-p/g) || []).length;
    A.NPC.tab = 'done'; let h = A.npcTable(many, {}, {});
    assert.equal(n(h), 15); assert.match(h, /Showing latest 15 of 103 plays/);
    assert.doesNotMatch(h, /npcmore/, 'no expand-all button');
    A.NPC.n = Infinity; h = A.npcTable(many, {}, {});
    assert.equal(n(h), 15, 'remains capped at 15');
    assert.doesNotMatch(A.npcTable(many.slice(0, 15), {}, {}), /Showing latest 15/, 'no cap note when 15 or fewer');
  });

  test('Plays table: Show/Rule/Sort dropdowns persist in localStorage: ' + f, () => {
    const store = {};
    const ls = { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } };
    const loadWithLS = () => {
      const h = src(f), a = h.indexOf('const NPC_N ='), b = h.indexOf('function renderPlays(){');
      const ctx = { localStorage: ls, MINUS: '-', DASH: '--', TZL: 'CT', NPL_RN: { 'nba-m6-edge': 'M6 Edge', 'nba-7preset': '7 Presets' }, NPL_RULES: [['all', 'All'], ['nba-m6-edge', 'M6 Edge'], ['nba-7preset', '7 Presets']], NPL_ACTIVE: ['nba-m6-edge', 'nba-7preset'],
        esc: String, nplRule: p => p.rule, nplOld: () => false, nplS: String, nplC: () => '', nplAm: String, stAmOf: String, smAb: String,
        nplTxt: () => '', nplFace: () => '', nplLbl: () => '', nplDay: () => 0, nplClk: () => '', nplBotCell: () => '', nvCell: () => '', nplUsd: String, NVL: { d: {} }, nvBought: () => [],
        nvStats: () => ({ n: 0, w: 0, l: 0, u: 0, roi: null }), SMP: {}, $: () => null, document: { addEventListener() {} }, NPL_LBL: {}, etFmt: () => '', nplStats: () => ({ n: 0, w: 0, l: 0, u: 0, roi: null }) };
      vm.createContext(ctx); vm.runInContext(h.slice(a, b) + ';this.api={NPC,npcSave}', ctx);
      return ctx.api;
    };
    const A1 = loadWithLS();
    assert.deepEqual([A1.NPC.per, A1.NPC.sport, A1.NPC.rule, A1.NPC.sort], ['all', 'all', 'all', 'new']);
    A1.NPC.per = 'bot'; A1.NPC.sport = 'nfl'; A1.NPC.rule = 'nba-m6-edge'; A1.NPC.sort = 'edge'; A1.npcSave();
    const A2 = loadWithLS();
    assert.deepEqual([A2.NPC.per, A2.NPC.sport, A2.NPC.rule, A2.NPC.sort], ['bot', 'nfl', 'nba-m6-edge', 'edge'], 'restored after refresh');
  });

  test('Plays table: renders all sports (NBA/NFL/CBB/CFB) and filters by sport: ' + f, () => {
    const A = load(f);
    const rows = [
      mk('nba1', { sport: 'nba', kind: 'prop' }),
      { id: 'nfl1', sport: 'nfl', kind: 'prop', start: BEST + 9e4, status: 'won', units: 0.77, first: { price: { am: -130, p: 0.565, book: 'Novig' }, fairMean: 0.59 }, prop: { name: 'Josh Allen', team: 'BUF', side: 'over', line: 1.5, mkt: 'pass_td' } },
      { id: 'cbb1', sport: 'cbb', kind: 'book', start: BEST + 9e4, status: 'won', units: 0.91, first: { title: 'Charlotte -9.5', market: 'Spread', price: { am: -110, p: 0.524, book: 'Novig' }, fairMean: 0.56 }, game: { away: 'WCU', home: 'CHAR', m: 'sp', side: 'home', hline: -9.5 } },
      { id: 'cfb1', sport: 'cfb', kind: 'book', start: BEST + 9e4, status: 'lost', units: -1, first: { title: 'Michigan to win', market: 'Moneyline', price: { am: -120, p: 0.545, book: 'Novig' }, fairMean: 0.57 }, game: { away: 'OSU', home: 'MICH', m: 'ml', side: 'home' } },
    ];
    A.NPC.tab = 'done';
    let h = A.npcTable(rows, {}, {});
    assert.match(h, /id="npcsport"/);
    assert.equal((h.match(/<tr data-p/g) || []).length, 4, 'all 4 sports shown by default');
    assert.match(h, /Josh Allen/); assert.match(h, /Charlotte -9\.5/); assert.match(h, /Michigan to win/);
    A.NPC.sport = 'nfl'; h = A.npcTable(rows, {}, {});
    assert.equal((h.match(/<tr data-p/g) || []).length, 1); assert.match(h, /Josh Allen/); assert.doesNotMatch(h, /Charlotte/);
    A.NPC.sport = 'cbb'; h = A.npcTable(rows, {}, {});
    assert.equal((h.match(/<tr data-p/g) || []).length, 1); assert.match(h, /Charlotte -9\.5/);
    A.NPC.sport = 'all';
  });

  test('Plays table: bought settled rows show actual bot dollar P&L instead of flat 1u: ' + f, () => {
    const A = load(f, { bought: [{ id: 'jokic', status: 'lost', units: -0.21, cost: 0.21, px: 0.525, paid: 0.5325, toWin: 0.18 }] });
    const rows = [
      mk('jokic', { status: 'lost', units: -1, prop: { name: 'Nikola Jokic', team: 'DEN', side: 'under', line: 25.5, mkt: 'pts' } }),
      mk('unbought', { status: 'lost', units: -1, prop: { name: 'Other Player', team: 'DEN', side: 'under', line: 10.5, mkt: 'pts' } }),
    ];
    A.NPC.tab = 'done';
    const h = A.npcTable(rows, {}, {});
    assert.match(h, /Bot P&amp;L on \$0\.21 bet \(model 1u: -1\.00u\)/);
    assert.match(h, /-\$0\.21/);
    assert.match(h, />-1\.00u</, 'unbought model pick still shows flat -1.00u');
  });
}

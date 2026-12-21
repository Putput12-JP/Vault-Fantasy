/* Sharp Money V2 Plays rules (sharp-money/v2/gates.js, the Plays rules block): nba-sig5, nba-aplus and cfb-novig.
   A rule makes a Play out of a price the gates pass over, tags it (c.rule, c.rules), never takes a slot in rule C's nightly NBA cap, keeps one
   side per market, and sorts CFB Novig first. The NBA rule groups come from board.rules (nba/scripts/prop_rules.py).
   run: node --test tests/v2_plays_rules.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { logPlays, stampLedgerCaps } from '../scripts/track-v2-plays.mjs';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const gates = createRequire(import.meta.url)(path.join(ROOT, 'sharp-money', 'v2', 'gates.js'));
gates.GATES.NBA_RULEC_RETIRED_SINCE = Infinity;
const M6_CAP2_SINCE = gates.GATES.NBA_M6_CAP2_SINCE;
gates.GATES.NBA_SHARED_CAP_SINCE = Infinity;  // per-rule caps (the shared cap is tests/v2_shared_cap.test.mjs)
gates.GATES.NBA_M6_CAP2_SINCE = Infinity;     // the M6 Edge tests below cover 5 a night, no per-game limit (nights before Dec 19 2026); the 10 a night, 2 per game tests at the end set it back   // this file covers Rule C and nba-reb-a as they ran before the 2026-12-19 retirement (stored rows still carry them); the retirement itself is tests/v2_rulec_retired.test.mjs
const NOW = 1_800_000_000, TIP = NOW + 600;   // 10 min to tip: past the T-15 lock, so rule plays log
const DK = (line, o, u) => ['DraftKings', line, o, u, line, '+100', NOW - 900], PIN = (line, o, u) => ['Pinnacle', line, o, u, line, '-110', NOW - 900];
function board(rules, extra = []) {
  return {
    t: NOW, src_ok: { kalshi: { ok: NOW - 60 }, pinnacle: { ok: NOW - 60 }, espn: { ok: NOW - 60 } },
    games: [{ id: 'g1', tip: TIP, away: 'DET', home: 'BOS' }],
    players: { 1: ['Play Er', 'BOS', null, 's'], 2: ['Disagree Dan', 'BOS', null, 's'], 7: ['Combo Cal', 'BOS', null, 's'], 8: ['Assist Al', 'BOS', null, 's'] },
    outs: [], novig: { asof: NOW - 30, props: {} },
    props: [
      /* rule C play: beats Kalshi 60% at -125 with Pinnacle agreeing */
      { p: 1, s: 'pts', g: 'g1', kal: [[24.5, 0.59, 0.61, 0.60, 10, 10, NOW - 100]], books: [DK(24.5, '-125', '-105'), PIN(24.5, '-160', '+140')] },
      /* gates: Pass (Pinnacle prices the over the other way) */
      { p: 2, s: 'reb', g: 'g1', kal: [[8.5, 0.59, 0.61, 0.60, 10, 10, NOW - 100]], books: [DK(8.5, '-125', '-105'), PIN(8.5, '+120', '-140')] },
      /* gates: no edge at all (fair price, -110 = 52.38% implied) */
      { p: 7, s: 'pra', g: 'g1', kal: [[30.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [DK(30.5, '-110', '-110'), PIN(30.5, '-105', '-105')] },
      { p: 8, s: 'ast', g: 'g1', kal: [[6.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [DK(6.5, '-110', '-110'), PIN(6.5, '-105', '-105')] },
      ...extra,
    ],
    rules: rules === undefined ? null : { v: 1, t: NOW - 60, rows: rules },
  };
}
const build = (N, L = null, now = NOW) => gates.build({ N, L, now, D: { games: [] }, P: null, T: null, E: null });
const nba = (r, title) => r.all.find(c => c.title === title);

test('without board.rules nothing changes: the gates decide alone', () => {
  const r = build(board());
  assert.equal(nba(r, 'Disagree Dan Over 8.5 Rebounds').tier, 'pass');
  assert.equal(nba(r, 'Combo Cal Over 30.5 Pts + Reb + Ast').tier, 'none');
  assert.ok(r.all.every(c => !c.rule));
});

test('nba-sig5 and nba-ast-a are retired forward-only (2026-12-10): no new plays fire, stored rows stay in Play record', () => {
  const r = build(board({ 'g1|2|reb': [8.5, 'O', 5, 0, 'B', 'O'], 'g1|8|ast': [6.5, 'O', 3, 1, 'A-', 'O'] }));
  assert.equal(nba(r, 'Disagree Dan Over 8.5 Rebounds').tier, 'pass');
  assert.notEqual(nba(r, 'Assist Al Over 6.5 Assists').tier, 'play');
  const row = rule => ({ id: 'r', sport: 'nba', kind: 'prop', status: 'won', start: TIP, firstSeen: TIP - 600, first: { price: { p: 0.52 }, refs: [] }, rule });
  assert.deepEqual(gates.heldBack(row('nba-sig5')), [], 'historical sig5 rows stay in Play record');
  assert.deepEqual(gates.heldBack(row('nba-ast-a')), [], 'historical ast-a rows stay in Play record');
});

test('a stale rules block is not read (older than the reference age limit)', () => {
  const N = board({ 'g1|7|pra': [30.5, 'O', 3, 0, 'B', 'O', 0.08, 'A-', 'O', 0.56] }); N.rules.t = NOW - gates.GATES.MAX_AGE - 1;
  assert.equal(nba(build(N), 'Combo Cal Over 30.5 Pts + Reb + Ast').tier, 'none');
});

test('nba-aplus is retired (2026-12-08): an A+ combo prop no longer plays as a rule', () => {
  const r = build(board({ 'g1|7|pra': [30.5, 'U', 2, 1, 'A+', 'O'], 'g1|8|ast': [6.5, 'O', 3, 0, 'A+', 'O'] }));
  const c = nba(r, 'Combo Cal Over 30.5 Pts + Reb + Ast');
  assert.notEqual(c.tier, 'play'); assert.notEqual(c.rule, 'nba-aplus');
  assert.ok(!(c.rules || []).includes('nba-aplus'));
});

test('guardrail: rule C holds NBA unders on threes, rebounds and points, and plays the rest', () => {
  assert.deepEqual([...gates.GATES.NBA_UNDER_HOLD].sort(), ['3pm', 'pts', 'reb']);
  const row = (mkt, side) => ({ id: 'g', sport: 'nba', kind: 'prop', status: 'won', start: TIP, firstSeen: NOW, prop: { mkt, side },
    first: { price: { p: 0.52, kal: true }, refs: [{ n: 'Exchange', p: 0.56, edge: 0.07 }, { n: 'Pinnacle', p: 0.56, edge: 0.07 }] } });
  for (const m of ['3pm', 'reb', 'pts']) assert.ok(gates.heldBack(row(m, 'under')).includes('under'), m + ' under is held');
  for (const [m, sd] of [['ast', 'under'], ['3pm', 'over'], ['reb', 'over'], ['pts', 'over']]) assert.deepEqual(gates.heldBack(row(m, sd)), [], m + ' ' + sd + ' still plays');
  assert.ok(gates.heldBack({ ...row('reb', 'under'), rule: 'nba-m6-edge' }).every(x => x !== 'under'), 'a rule row keeps its own test');
});

test('nba-m6-edge: Grade v2 B+/A-/A/A+ on model side with CalEdge >= 2% and price >= 50% (-100 or shorter)', () => {
  /* Combo Cal PRA Over is -110 (52.38% implied): needs p_cal >= 54.38% */
  for (const g of ['A+', 'A', 'A-', 'B+']) {
    const c = nba(build(board({ 'g1|7|pra': [30.5, 'O', 2, 0, 'B', 'O', 0.08, g, 'O', 0.55] })), 'Combo Cal Over 30.5 Pts + Reb + Ast');
    assert.equal(c.tier, 'play', g); assert.equal(c.rule, 'nba-m6-edge');
    assert.equal(c.m6Grade, g); assert.equal(c.m6Fair, 0.55);
    assert.ok(c.m6Edge >= 0.025);
    assert.match(c.cautions[0], /^Untested rule \(M6 Edge/);
  }
  /* Grade B, mismatched side, CalEdge < 2%, or legacy 7-element row do not qualify */
  for (const row of [
    [30.5, 'O', 2, 0, 'B', 'O', 0.08, 'B', 'O', 0.56],
    [30.5, 'U', 2, 0, 'B', 'O', 0.08, 'A-', 'O', 0.56],
    [30.5, 'O', 2, 0, 'B', 'O', 0.08, 'A-', 'U', 0.56],
    [30.5, 'O', 2, 0, 'B', 'O', 0.08, 'A-', 'O', 0.54],   // 54% - 52.38% = 1.62% < 2%
    [30.5, 'O', 2, 0, 'A+', 'O', 0.08],                    // legacy 7-slot row
  ]) {
    assert.notEqual(nba(build(board({ 'g1|7|pra': row })), 'Combo Cal Over 30.5 Pts + Reb + Ast').tier, 'play', JSON.stringify(row));
  }
  /* Underdog (+105 -> 48.78% implied < 50% floor) is excluded even with 4% CalEdge */
  const dog = [{ p: 9, s: 'pts', g: 'g1', kal: [[18.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [DK(18.5, '+105', '-125'), PIN(18.5, '+100', '-120')] }];
  const N = board({ 'g1|9|pts': [18.5, 'O', 2, 0, 'B', 'O', 0.08, 'A-', 'O', 0.53] }, dog); N.players[9] = ['Dog Dan', 'BOS', null, 's'];
  assert.notEqual(nba(build(N), 'Dog Dan Over 18.5 Points').tier, 'play', 'plus-money underdog excluded by 50% price floor');
});

test('nba-reb-a: rebounds graded A+, A or A- with grade and model on the same side', () => {
  const ok = c => nba(build(board({ 'g1|2|reb': c })), 'Disagree Dan Over 8.5 Rebounds');
  for (const g of ['A+', 'A', 'A-']) { const c = ok([8.5, 'O', 3, 1, g, 'O']); assert.equal(c.tier, 'play', g); assert.equal(c.rule, 'nba-reb-a'); }
  assert.equal(ok([8.5, 'O', 3, 1, 'B+', 'O']).tier, 'pass', 'B+ is not in the rule');
  assert.equal(ok([8.5, 'U', 3, 1, 'A', 'O']).tier, 'pass', 'the grade and the model must point the same way');
  const pra = nba(build(board({ 'g1|7|pra': [30.5, 'O', 2, 0, 'A', 'O'] })), 'Combo Cal Over 30.5 Pts + Reb + Ast');
  assert.equal(pra.tier, 'none', 'A on a combo stat is not a rule');
});

test('stance(): a rule Play wins its market even when the other side has the better reference edge (QA: Brunson PRA Over 35.5)', () => {
  const extra = [{ p: 9, s: 'pra', g: 'g1', kal: [[35.5, 0.44, 0.46, 0.45, 10, 10, NOW - 100]], books: [DK(35.5, '-110', '-110'), PIN(35.5, '+105', '-125')] }];
  const N = board({ 'g1|9|pra': [35.5, 'O', 3, 1, 'A', 'O', 0.09, 'A-', 'O', 0.56] }, extra); N.players[9] = ['Jalen Brunson', 'NYK', null, 's'];
  const r = build(N), over = nba(r, 'Jalen Brunson Over 35.5 Pts + Reb + Ast'), under = nba(r, 'Jalen Brunson Under 35.5 Pts + Reb + Ast');
  assert.equal(over.rule, 'nba-m6-edge'); assert.equal(over.tier, 'play');
  assert.ok((under.best ?? -9) > (over.best ?? -9), 'the Under has the better reference edge');
  for (const list of [r.all, r.cand]) {
    const kept = gates.stance(list).filter(c => /Jalen Brunson .* 35\.5 Pts \+ Reb \+ Ast/.test(c.title));
    assert.ok(kept.includes(over), 'the rule Play is shown'); assert.ok(!kept.includes(under), 'the Under is dropped');
  }
  /* without the rule the reference edge still decides */
  const M = board(undefined, extra); M.players[9] = ['Jalen Brunson', 'NYK', null, 's'];
  const plain = gates.stance(build(M).all).filter(c => /Jalen Brunson/.test(c.title)).map(c => c.title);
  assert.deepEqual(plain, ['Jalen Brunson Under 35.5 Pts + Reb + Ast']);
});

test('cfb-novig: the chip and the Record card share one computed rebuild (cfbNovigRebuild)', () => {
  const row = (id, best, status, units, extra = {}) => ({ id, sport: 'cfb', kind: 'exch', status, units, firstSeen: 1, first: { best }, ...extra });
  const r = gates.cfbNovigRebuild([[row('a', 0.03, 'won', 1), row('b', 0.01, 'won', 1)], [row('a', 0.05, 'lost', -1, { firstSeen: 2 }), row('c', 0.02, 'lost', -1), row('d', 0.04, 'push', 0), row('e', 0.04, 'won', 1, { rules: ['cfb-novig'] })]]);
  assert.deepEqual([r.w, r.l, r.n, r.units], [1, 1, 2, 0], 'first sighting per id, edge 2%+ only, pushes and rule rows out');
  assert.ok(!/197-172|369/.test(JSON.stringify(gates.RULES || {})), 'no hard-coded record left');
});

/* five rebounds props, all fair-priced (no gate edge), for the nightly cap */
function rebBoard(grades, edges, tip = TIP) {
  const extra = grades.map((g, i) => ({ p: 11 + i, s: 'reb', g: 'g1', kal: [[5.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [DK(5.5, '-110', '-110'), PIN(5.5, '-105', '-105')] }));
  const rows = {}; grades.forEach((g, i) => { rows['g1|' + (11 + i) + '|reb'] = [5.5, 'O', 2, 0, g, 'O', edges[i]] });
  const N = board(rows, extra); N.games[0].tip = tip;
  grades.forEach((g, i) => { N.players[11 + i] = ['Reb ' + i, 'BOS', null, 's'] });
  return N;
}
const rebPlays = r => r.all.filter(c => c.row && c.row.mkt === 'reb' && c.side === 'over' && /^Reb /.test(c.title));

test('nba-reb-a cap: top 3 a night by grade, then model edge; the rest are Passes', () => {
  const r = build(rebBoard(['A-', 'A+', 'A', 'A-', 'A'], [0.09, 0.01, 0.02, 0.05, 0.04]));
  const rs = rebPlays(r), play = rs.filter(c => c.tier === 'play').map(c => c.title).sort();
  assert.deepEqual(play, ['Reb 1 Over 5.5 Rebounds', 'Reb 2 Over 5.5 Rebounds', 'Reb 4 Over 5.5 Rebounds'], 'A+, then both A (edge breaks no tie needed), A- left out');
  const out = rs.filter(c => c.rebCapped);
  assert.equal(out.length, 2); assert.ok(out.every(c => c.tier === 'pass' && !c.rule && /top 3 rebounds/.test(c.reasons[0])));
  const r2 = build(rebBoard(['A-', 'A-', 'A-', 'A-'], [0.01, 0.04, 0.03, 0.02]));
  assert.deepEqual(rebPlays(r2).filter(c => c.tier === 'play').map(c => c.title).sort(), ['Reb 1 Over 5.5 Rebounds', 'Reb 2 Over 5.5 Rebounds', 'Reb 3 Over 5.5 Rebounds'], 'same grade: the bigger model edge wins');
});

test('stance(): a capped rebounds Pass keeps its side in Passed even when the other side has the better reference edge', () => {
  /* four rebounds A props; Reb 3 (lowest edge) is capped, and its Under has the better reference edge */
  const N = rebBoard(['A', 'A', 'A', 'A'], [0.04, 0.03, 0.02, 0.01]);
  const x = N.props.find(p => p.p === 14); x.kal = [[5.5, 0.44, 0.46, 0.45, 10, 10, NOW - 100]]; x.books = [DK(5.5, '-110', '-110'), PIN(5.5, '+105', '-125')];
  const r = build(N), over = nba(r, 'Reb 3 Over 5.5 Rebounds'), under = nba(r, 'Reb 3 Under 5.5 Rebounds');
  assert.equal(over.rebCapped, true); assert.equal(over.tier, 'pass'); assert.ok(!over.rule, 'not a rule play');
  assert.ok(!over.cautions.some(t => /^Untested rule/.test(t)), 'no rule chip');
  assert.ok((under.best ?? -9) > (over.best ?? -9), 'the Under has the better reference edge');
  const kept = gates.stance(r.all).filter(c => /^Reb 3 /.test(c.title));
  assert.deepEqual(kept.map(c => c.title), ['Reb 3 Over 5.5 Rebounds']);
  assert.match(kept[0].reasons[0], /Outside tonight\u2019s top 3 rebounds plays/);
  assert.equal(gates.stance(r.all).filter(c => c.rebCapped).length, r.all.filter(c => c.rebCapped).length, 'every capped row is shown');
});

test('nba-reb-a cap: before the lock the top 3 show but are not logged; rows already logged tonight hold slots', () => {
  const early = build(rebBoard(['A', 'A', 'A', 'A'], [0.04, 0.03, 0.02, 0.01], NOW + 5 * 3600));
  const top = rebPlays(early).filter(c => c.tier === 'play');
  assert.equal(top.length, 3); assert.ok(top.every(c => c.capPending && /Not locked yet/.test(c.cautions[0])));
  const L = { plays: {} };
  assert.equal(logPlays(L, early.cand, NOW, {}).filter(id => /\|reb\|/.test(id)).length, 0, 'pending plays are not logged');
  const held = { plays: { a: { id: 'a', sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: NOW - 600, rule: 'nba-reb-a', first: { price: { p: 0.5 } }, prop: { pid: 'nba:99', mkt: 'reb', side: 'over', line: 4.5 } },
    b: { id: 'b', sport: 'nba', kind: 'prop', status: 'won', start: TIP, firstSeen: NOW - 600, rule: 'nba-reb-a', first: { price: { p: 0.5 } }, prop: { pid: 'nba:98', mkt: 'reb', side: 'over', line: 4.5 } } } };
  assert.equal(rebPlays(build(rebBoard(['A', 'A', 'A'], [0.04, 0.03, 0.02]), held)).filter(c => c.tier === 'play').length, 1, 'two slots taken: one left');
});

test('on a late run, two games already inside T-15 fill the rebounds cap in earlier-tip order, then grade and edge', () => {
  const early = NOW + 200, late = NOW + 500;
  const N = rebBoard(['A', 'A'], [0.01, 0.02], early);
  N.games.push({ id: 'g2', tip: late, away: 'NYK', home: 'MIA' });
  [0, 1, 2].forEach(i => {
    const p = 40 + i;
    N.players[p] = ['Reb L' + i, 'MIA', null, 's'];
    N.props.push({ p, s: 'reb', g: 'g2', kal: [[5.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [DK(5.5, '-110', '-110'), PIN(5.5, '-105', '-105')] });
    N.rules.rows['g2|' + p + '|reb'] = [5.5, 'O', 2, 0, 'A+', 'O', 0.09 - i * 0.01];
  });
  const rs = rebPlays(build(N));
  const play = rs.filter(c => c.tier === 'play' && !c.capPending);
  const passed = rs.filter(c => c.rebCapped);
  assert.equal(play.length, 3);
  assert.equal(play.filter(c => c.start === early).length, 2, 'the earlier tip takes its two rebounds first');
  assert.equal(play.filter(c => c.start === late).length, 1);
  assert.ok(play.some(c => c.title.startsWith('Reb L0')), 'the leftover slot goes to the later tip\'s top grade and edge');
  assert.equal(passed.length, 2);
});

/* helper for nba-m6-edge volume control tests */
function m6Board(specs, tip = TIP) {
  // specs: [{ pid, stat, grade, pcal, am?, g? }]
  const extra = [], rows = {};
  const N = board({}, []); N.games[0].tip = tip;
  specs.forEach((sp, i) => {
    const g = sp.g || 'g1', am = sp.am || '-110';
    N.players[sp.pid] = ['M6 ' + sp.pid, 'BOS', null, 's'];
    extra.push({ p: sp.pid, s: sp.stat, g, kal: [[10.5, 0.49, 0.51, 0.5, 10, 10, NOW - 100]], books: [DK(10.5, am, '-110'), PIN(10.5, '-105', '-105')] });
    rows[g + '|' + sp.pid + '|' + sp.stat] = [10.5, 'O', 2, 0, 'B', 'O', 0.08, sp.grade, 'O', sp.pcal];
  });
  N.props.push(...extra); N.rules.rows = rows;
  return N;
}
const m6Plays = r => r.all.filter(c => c.side === 'over' && /^M6 /.test(c.title));

test('nba-m6-edge: max 1 prop per player per night (keeps highest CalEdge) and top 5 per night', () => {
  const N = m6Board([
    { pid: 21, stat: 'pts', grade: 'A-', pcal: 0.58 }, // Player 21 best (+5.6%) -> kept
    { pid: 21, stat: 'pra', grade: 'A+', pcal: 0.56 }, // Player 21 second (+3.6%) -> demoted (1/player)
    { pid: 22, stat: 'pts', grade: 'B+', pcal: 0.57 }, // #2
    { pid: 23, stat: 'ast', grade: 'A-', pcal: 0.565 }, // #3
    { pid: 24, stat: '3pm', grade: 'A',  pcal: 0.56 }, // #4
    { pid: 25, stat: 'pra', grade: 'B+', pcal: 0.555 }, // #5
    { pid: 26, stat: 'pts', grade: 'A+', pcal: 0.55 }, // #6 -> demoted (cap 5)
  ]);
  const r = build(N), ms = m6Plays(r);
  const plays = ms.filter(c => c.tier === 'play');
  assert.equal(plays.length, 5);
  assert.ok(plays.every(c => c.rule === 'nba-m6-edge'));
  assert.ok(plays.some(c => c.row.pid === 'nba:21' && c.row.mkt === 'pts'), 'keeps player 21 highest CalEdge prop');
  const p21Pra = ms.find(c => c.row.pid === 'nba:21' && c.row.mkt === 'pra');
  assert.equal(p21Pra.tier, 'pass'); assert.equal(p21Pra.m6Capped, true); assert.match(p21Pra.reasons[0], /max 1 prop per player/);
  const p26 = ms.find(c => c.row.pid === 'nba:26');
  assert.equal(p26.tier, 'pass'); assert.equal(p26.m6Capped, true); assert.match(p26.reasons[0], /top 5 M6 Edge/);
});

test('nba-m6-edge: waits for T-15 before logging; already-logged player/slots block duplicates and stay Play', () => {
  const early = m6Board([{ pid: 21, stat: 'pts', grade: 'A-', pcal: 0.58 }], NOW + 2 * 3600);
  const rEarly = build(early);
  const cEarly = m6Plays(rEarly)[0];
  assert.equal(cEarly.tier, 'play'); assert.equal(cEarly.rule, 'nba-m6-edge');
  assert.ok(cEarly.capPending && /locks 15 min before tip/.test(cEarly.cautions[0]));
  const L0 = { plays: {} };
  assert.equal(logPlays(L0, rEarly.cand, NOW, {}).filter(id => /nba:21/.test(id)).length, 0, 'pending M6 plays are not logged');

  /* Once locked at T-15, logPlays records m6Edge/m6Grade/m6Fair; next poll keeps logged prop as Play and blocks player 21 second prop */
  const live = m6Board([
    { pid: 21, stat: 'pts', grade: 'A-', pcal: 0.58 },
    { pid: 21, stat: 'pra', grade: 'A+', pcal: 0.59 },
  ], TIP);
  const L = { plays: { 'p1': { id: 'p1', sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: NOW - 60, rule: 'nba-m6-edge',
    first: { price: { p: 0.5238 }, m6Edge: 0.0562 }, prop: { pid: 'nba:21', mkt: 'pts', side: 'over', line: 10.5 } } } };
  const rAfter = build(live, L);
  const pts = m6Plays(rAfter).find(c => c.row.mkt === 'pts'), pra = m6Plays(rAfter).find(c => c.row.mkt === 'pra');
  assert.equal(pts.tier, 'play', 'already-logged M6 play stays shown until tip');
  assert.equal(pra.tier, 'pass', 'second prop for already-logged player is blocked');
  assert.match(pra.reasons[0], /max 1 prop per player/);
});

test('nba-m6-edge: capOut and stampLedgerCaps enforce 1/player and 5/night on merged ledgers', () => {
  const mk = (id, pid, mkt, edge) => ({ id, sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: TIP - 600, rule: 'nba-m6-edge',
    first: { price: { p: 0.52 }, m6Edge: edge, worst: -0.01 }, prop: { pid, mkt, side: 'over', line: 10.5 } });
  const L = { plays: {
    a1: mk('a1', 'nba:1', 'pts', 0.06),
    a2: mk('a2', 'nba:1', 'pra', 0.04), // dup player -> capped
    b:  mk('b',  'nba:2', 'pts', 0.05),
    c:  mk('c',  'nba:3', 'pts', 0.045),
    d:  mk('d',  'nba:4', 'pts', 0.04),
    e:  mk('e',  'nba:5', 'pts', 0.035),
    f:  mk('f',  'nba:6', 'pts', 0.025), // 6th play -> capped
  } };
  const stamped = stampLedgerCaps(L);
  assert.equal(stamped, 2);
  assert.equal(L.plays.a2.m6CapOut, true);
  assert.equal(L.plays.f.m6CapOut, true);
  assert.ok(!L.plays.a1.m6CapOut && !L.plays.e.m6CapOut);
});

test('a rule C play that also matches nba-m6-edge is tagged but stays rule C (no rule id), and rule plays never take a rule C cap slot', () => {
  const r = build(board({ 'g1|1|pts': [24.5, 'O', 3, 0, 'A', 'O', 0.08, 'A-', 'O', 0.60] }));
  const c = nba(r, 'Play Er Over 24.5 Points');
  assert.equal(c.tier, 'play'); assert.equal(c.rule, undefined); assert.deepEqual(c.rules, ['nba-m6-edge']);
  const rows = [1, 2, 3, 4, 5, 6].map(i => ({ id: 'r' + i, sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: NOW - 7200, first: { worst: 0.05, price: { p: 0.5 } }, prop: { pid: 'nba:' + i, mkt: 'pts', side: 'over' }, rule: 'nba-sig5' }));
  assert.equal(gates.capOut(rows).size, 0, 'six legacy rule rows on one night: none capped by rule C');
});

test('one side per market: a rule play never takes the side opposite a logged play', () => {
  const L = { plays: { x: { id: 'x', sport: 'nba', kind: 'prop', status: 'open', start: TIP, firstSeen: NOW - 3600, first: { price: { p: 0.55 }, refs: [{ n: 'Exchange', p: 0.6, edge: 0.05 }, { n: 'Pinnacle', p: 0.6, edge: 0.05 }], worst: 0.05 }, prop: { pid: 'nba:7', mkt: 'pra', side: 'under', line: 30.5 }, rule: 'nba-m6-edge' } } };
  const c = nba(build(board({ 'g1|7|pra': [30.5, 'O', 2, 0, 'B', 'O', 0.08, 'A-', 'O', 0.56] }), L), 'Combo Cal Over 30.5 Pts + Reb + Ast');
  assert.notEqual(c.tier, 'play');
});

test('heldBack: a stored rule row is judged by its own test, not rule C', () => {
  const row = { id: 'r', sport: 'nba', kind: 'prop', status: 'won', start: TIP, firstSeen: NOW, first: { price: { p: 0.52 }, refs: [] }, rule: 'nba-m6-edge' };
  assert.deepEqual(gates.heldBack(row), []);
  assert.deepEqual(gates.heldBack({ ...row, rule: 'nba-aplus' }), ['retired'], 'a stored A+ row is re-scored out of the Play record');
  assert.deepEqual(gates.heldBack({ ...row, rule: undefined }).sort(), ['edge', 'fairs', 'kalshi']);
  assert.deepEqual(gates.heldBack({ ...row, rule: 'nope' }), ['rule']);
});

test('the ledger stores the rule and M6 metadata on the row', () => {
  const r = build(board({ 'g1|7|pra': [30.5, 'O', 2, 0, 'B', 'O', 0.08, 'A-', 'O', 0.56] })), L = { plays: {} };
  logPlays(L, r.cand, NOW, {});
  const row = Object.values(L.plays).find(p => p.prop && p.prop.mkt === 'pra');
  assert.equal(row.rule, 'nba-m6-edge'); assert.deepEqual(row.rules, ['nba-m6-edge']);
  assert.equal(row.first.m6Grade, 'A-'); assert.equal(row.first.m6Fair, 0.56);
  assert.ok(row.first.m6Edge >= 0.036);
});

/* ---- cfb-novig (retired forward-only 2026-12-11) ---- */
const T0 = NOW + 86400;
const erow = (o) => Object.assign({ sport: 'cfb', gk: 'cfb:1', start: T0, m: 'ml', label: 'KU', line: null, home: 'KU', away: 'KSU', price: '+120', cost: 0.4545, fair: 0.47, ev: 0.034, second: null, nm: 0 }, o);
const cfb = (rows, L = null) => gates.build({ D: { games: [] }, E: { rows }, now: NOW, L });

test('cfb-novig is retired forward-only (2026-12-11): no new plays fire, no prio=1 override, stored rows stay in Play record', () => {
  const nfl = erow({ sport: 'nfl', gk: 'nfl:1', label: 'KC', home: 'KC', away: 'LV', price: '-150', cost: 0.6, fair: 0.64, second: { kal: 0.635 } });
  const r = cfb([nfl, erow()]);
  const c = r.all.find(x => x.sport === 'cfb');
  assert.notEqual(c.tier, 'play');
  assert.equal(c.rule, undefined);
  assert.equal(c.prio, undefined);
  assert.equal(r.cand[0].sport, 'nfl', 'standard 2-ref play sorts ahead without cfb-novig prio override');
  const hist = { id: 'e|cfb:1|ml|KU|null', sport: 'cfb', kind: 'exch', status: 'won', start: T0, firstSeen: NOW, first: { price: { p: 0.4545 }, refs: [] }, rule: 'cfb-novig', rules: ['cfb-novig'] };
  assert.deepEqual(gates.heldBack(hist), [], 'historical cfb-novig rows remain in Play record');
});

test('heldBack: a stored rule row first seen too early after the T-15 cut is held', () => {
  const row = { id: 'r', sport: 'nba', kind: 'prop', status: 'won', start: TIP, firstSeen: TIP - 2 * 3600, first: { price: { p: 0.52 }, refs: [] }, rule: 'nba-m6-edge' };
  assert.ok(gates.heldBack(row).includes('t15'));
  assert.deepEqual(gates.heldBack({ ...row, firstSeen: TIP - 10 * 60 }), []);
  assert.ok(!gates.heldBack({ ...row, firstSeen: gates.GATES.NBA_T15_SINCE - 100 }).includes('t15'));
});


/* nba-m6-edge from GATES.NBA_M6_CAP2_SINCE (Dec 19 2026): 10 a night, max 2 per game, still 1 per player and earlier tip first. */
function withCap2(fn) {
  gates.GATES.NBA_M6_CAP2_SINCE = M6_CAP2_SINCE;
  try { fn(); } finally { gates.GATES.NBA_M6_CAP2_SINCE = Infinity; }
}
function m6BoardGames(specs, nGames) {
  const N = m6Board(specs);
  N.games = Array.from({ length: nGames }, (_, i) => ({ id: 'g' + (i + 1), tip: TIP, away: 'A' + i, home: 'H' + i }));
  return N;
}

test('nba-m6-edge from Dec 19: max 2 props per game, the 2 highest calibrated edges', () => withCap2(() => {
  const N = m6BoardGames([
    { pid: 31, stat: 'pts', grade: 'A', pcal: 0.58, g: 'g1' },
    { pid: 32, stat: 'pts', grade: 'A', pcal: 0.57, g: 'g1' },
    { pid: 33, stat: 'pts', grade: 'A', pcal: 0.56, g: 'g1' },   // 3rd in g1 -> per-game limit
    { pid: 34, stat: 'pts', grade: 'A', pcal: 0.555, g: 'g2' },
  ], 2);
  const ms = m6Plays(build(N)), plays = ms.filter(c => c.tier === 'play');
  assert.equal(plays.length, 3);
  const third = ms.find(c => c.row.pid === 'nba:33');
  assert.equal(third.tier, 'pass'); assert.equal(third.m6Capped, true); assert.match(third.reasons[0], /max 2 props per game/);
  assert.ok(plays.some(c => c.row.pid === 'nba:34'), 'the other game keeps its play');
}));

test('nba-m6-edge from Dec 19: 10 a night across games', () => withCap2(() => {
  const specs = [];
  for (let g = 1; g <= 6; g++) for (let k = 0; k < 2; k++) specs.push({ pid: 100 + g * 10 + k, stat: 'pts', grade: 'A', pcal: 0.6 - g * 0.005 - k * 0.001, g: 'g' + g });
  const ms = m6Plays(build(m6BoardGames(specs, 6))), plays = ms.filter(c => c.tier === 'play');
  assert.equal(plays.length, 10, 'twelve candidates, 2 per game in 6 games, ten slots');
  const out = ms.filter(c => c.tier === 'pass');
  assert.equal(out.length, 2); assert.ok(out.every(c => /top 10 M6 Edge/.test(c.reasons[0])));
}));

test('nba-m6-edge from Dec 19: capOut and stampLedgerCaps enforce 2 per game and 10 a night; earlier nights keep 5', () => withCap2(() => {
  const mk = (id, pid, gid, edge, start = TIP) => ({ id, sport: 'nba', kind: 'prop', status: 'open', start, firstSeen: start - 600, rule: 'nba-m6-edge',
    first: { price: { p: 0.52 }, m6Edge: edge, worst: -0.01 }, prop: { pid, gid, mkt: 'pts', side: 'over', line: 10.5 } });
  const plays = {};
  for (let i = 0; i < 12; i++) plays['n' + i] = mk('n' + i, 'nba:' + i, 'g' + Math.floor(i / 2), 0.06 - i * 0.001);
  plays.x = mk('x', 'nba:99', 'g0', 0.07);    // a 3rd in g0, best edge of all -> per-game limit keeps g0's top 2
  const L = { plays };
  stampLedgerCaps(L);
  const capped = Object.values(L.plays).filter(r => r.m6CapOut).map(r => r.id).sort();
  assert.deepEqual(capped, ['n1', 'n10', 'n11'], 'g0 keeps x and n0; the rest fill 10 slots in edge order');
  const OLD = M6_CAP2_SINCE - 86400 * 2, old = {};
  for (let i = 0; i < 7; i++) old['o' + i] = mk('o' + i, 'nba:' + i, 'g1', 0.06 - i * 0.001, OLD);
  const L2 = { plays: old };
  stampLedgerCaps(L2);
  assert.equal(Object.values(L2.plays).filter(r => r.m6CapOut).length, 2, 'a night before the cut: 5 a night, no game limit');
}));

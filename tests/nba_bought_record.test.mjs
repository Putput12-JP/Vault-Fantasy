/* The Plays tab track record: only live bets Novig confirmed, in dollars at the price and fee paid. node --test tests/nba_bought_record.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = f => fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8');
const ID = 'p|1797987600|nba:5107199|ra|8.5|under';
// the first real bet, as the recorder stored it on Dec 22 2026
const FIRST = { mode: 'live', action: 'order', play_id: ID, name: 'Daniss Jenkins', mkt: 'ra', line: 8.5, side: 'under', start: 1797987600, t: 1797986899, trigger: 'preset7', rule: 'nba-7preset',
  filled: 939, qty: 939, avg_px: .525, avg_fee: .0075, cost_usd: 5, confirmed: true, http: 201 };
function load(f, rows, plays) {
  const h = src(f), a = h.indexOf('const NVL = {'), b = h.indexOf('const nplBotRows');
  const ctx = { DASH: '--', MINUS: '-', TZL: 'CT', NPL_LBL: {}, esc: String, nplLbl: () => 'Dec 22', etFmt: () => '6pm', nplC: () => '', nplS: (x, d) => x.toFixed(d), nplUsd: x => (x < 0 ? '-' : '+') + '$' + Math.abs(x).toFixed(2),
    SMP: { rows: plays || [], all: [] }, AbortController, setTimeout, clearTimeout };
  vm.createContext(ctx); vm.runInContext(h.slice(a, b) + ';this.api={NVL,nvBought,nvStats,nvLiveRows,nvMonitor}', ctx);
  ctx.api.NVL.d = { rows: Object.fromEntries(rows.map((r, i) => [i, r])) };
  return ctx.api;
}
const play = (status, o) => ({ id: ID, status, close: { p: .55 }, ...o });

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('bought record: ' + f, () => {
    let A = load(f, [FIRST], [play('open')]), s = A.nvStats(A.nvBought());
    assert.deepEqual([s.n, s.open, s.u, s.roi], [0, 1, 0, null], 'an open bet is not in the record');
    const b0 = A.nvBought()[0]; assert.ok(Math.abs(b0.paid - .5325) < 1e-9 && Math.abs(b0.toWin - 939 * (1 - .5325) / 100) < 1e-9, 'price with fee, and the profit if it wins');

    A = load(f, [FIRST], [play('won')]); s = A.nvStats(A.nvBought());          // graded, and the bot has not written its own result yet
    assert.deepEqual([s.w, s.l, s.cost], [1, 0, 5]); assert.ok(Math.abs(s.u - 939 * (1 - .525 - .0075) / 100) < 1e-9);
    assert.ok(Math.abs(s.clv - (.55 / .5325 - 1)) < 1e-9, 'close against the price and fee paid');
    assert.match(A.nvMonitor(true), /1.0<\/b>/, 'the balance card shows the same record');

    A = load(f, [FIRST], [play('lost')]); s = A.nvStats(A.nvBought());
    assert.deepEqual([s.w, s.l], [0, 1]); assert.ok(Math.abs(s.u + 939 * .5325 / 100) < 1e-9);

    A = load(f, [{ ...FIRST, settled: true, result: 'lost', pnl_usd: -4.99 }], [play('won')]);
    assert.equal(A.nvStats(A.nvBought()).u, -4.99, "the bot's own result wins");
    A = load(f, [{ ...FIRST, settled: true, result: 'won', pnl_usd: 4.39 }], []);
    assert.equal(A.nvStats(A.nvBought()).w, 1, 'a bet whose play left the page still counts');

    A = load(f, [FIRST], [play('void')]); s = A.nvStats(A.nvBought());
    assert.deepEqual([s.n, s.voids, s.u], [0, 1, 0]); assert.match(A.nvMonitor(), /not known/);

    const no = [{ ...FIRST, filled: 0, failed: true, http: 403 }, { ...FIRST, filled: 0 }, { ...FIRST, unconfirmed: true }, { ...FIRST, unconfirmed: true, settled: true, result: 'won', pnl_usd: 4 }, { ...FIRST, mode: 'dry' }];
    A = load(f, no, [play('won')]);
    assert.equal(A.nvBought().length, 0, 'refused, unfilled, unconfirmed and dry orders are not bets');
    assert.match(A.nvMonitor(true), /none settled yet/);
    assert.match(A.nvMonitor(), /No bought orders yet/, 'orders table excludes refused, unfilled, and unconfirmed orders');
    assert.doesNotMatch(A.nvMonitor(), /Refused/, 'refused orders never appear in the bought orders table');
    A = load(f, [{ ...FIRST, size_mult: 1.5 }, { ...FIRST, play_id: 'x', name: 'Refused Player', filled: 0, failed: true, http: 403 },
      { ...FIRST, play_id: 'po1', name: 'Resting Player', tif: 'PO', resting: true, unconfirmed: true, confirmed: false, avg_fee: 0 }], [play('open')]);
    const ordHtml = A.nvMonitor();
    assert.match(ordHtml, /Daniss Jenkins/, 'bought order appears in orders table');
    assert.match(ordHtml, /1\.5x/, 'size multiplier badge appears on tiered bets');
    assert.doesNotMatch(ordHtml, /Refused Player/, 'refused order is hidden from orders table');
    assert.match(ordHtml, /Resting maker bids/, 'resting PO bids section renders when a PO bid is open');
    assert.match(ordHtml, /Resting Player/, 'resting PO player appears in resting table');
    assert.match(ordHtml, /Resting \(PO\)/, 'resting PO status label renders');
    assert.equal(A.nvBought().length, 1, 'resting PO bid never counts in bought record until filled');
    assert.match(A.nvMonitor(true), /1 resting bid/, 'balance card open-bets subtitle shows resting bid count');
    assert.equal(load(f, [], [play('won')]).nvBought().length, 0, 'a pick with no order never counts');
  });
  test('record copy and sections: ' + f, () => {
    const h = src(f);
    assert.match(h, /Only bets the bot bought on Novig, in dollars after fees/);
    assert.match(h, /Every pick since Dec 22/); assert.match(h, /Not your results/);
  });
}

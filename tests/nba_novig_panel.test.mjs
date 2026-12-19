import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = f => fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8');
const slice = h => { const a = h.indexOf('const NVB = {'), b = h.indexOf('const nplBotRows'); return h.slice(a, b); };

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('Plays tab Novig panel: ' + f, () => {
    const h = src(f), nv = slice(h);
    assert.ok(nv.length > 500, 'Novig block present');
    assert.match(nv, /127\.0\.0\.1:8766\/state/);
    assert.match(nv, /python3 -m scripts\.novig_bot serve/);
    assert.match(nv, /scripts\/novig_setup\.py/);
    assert.match(nv, /Not connected/);
    // no browser input for a key, nothing stored, nothing sent
    assert.doesNotMatch(nv, /<input|<textarea|localStorage|sessionStorage|method:\s*['"]POST|Novig-Signature|api\.novig\.com/i);
    assert.match(h, /\$\{nvPanel\(\)\}/);
    assert.match(h, /nvCell\(NV\[p\.id\]\)/);
  });
}

test('Novig block parses and renders not-connected and connected states', () => {
  const nv = slice(src('ui/projections.template.html'));
  const ctx = {DASH: '-', MINUS: '-', TZL: 'ET', NPL_LBL: {pts: 'Points'}, esc: x => String(x), etFmt: () => '7pm', nplLbl: () => 'Dec 18', nplUsd: x => '$' + x,
    nplC: () => '', fetch: async () => { throw 0; }, AbortController, setTimeout, clearTimeout};
  vm.createContext(ctx);
  vm.runInContext(nv + ';this.api={NVB,nvPanel,nvChip,nvCell,nvRows}', ctx);
  const {NVB, nvPanel, nvChip, nvCell} = ctx.api;
  assert.match(nvChip(), /Novig not connected/);
  assert.match(nvPanel(), /Not connected/);
  NVB.st = {mode: 'paper', host_kind: 'paper', key_configured: true, kill_switch: false, last_run: 1, unit_usd: 10, ledger_open_usd: 0, skipped: [{why: 'cap reached'}],
    balances: {connected: true, wallet: 'subaccount', cash_usd: 950.25, open_exposure_usd: 4, open_positions: 1, total_equity_usd: 950.3, daily_pnl_usd: -1},
    rows: [{play_id: 'p', name: 'A B', side: 'over', line: 20.5, mkt: 'pts', start: 1, status: 'filled', filled: 3, avg_px: 0.5, cost_usd: 1.5, trigger: 'rule_c'}]};
  assert.match(nvChip(), /Novig Paper/);
  const p = nvPanel();
  assert.match(p, /\$950\.25/);
  assert.match(p, /1 plays skipped/);
  assert.match(nvCell(NVB.st.rows[0]), /NV Bought 3/);
  assert.equal(nvCell(undefined), '');
});

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = f => fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8');
const slice = h => { const a = h.indexOf('const NVL = {'), b = h.indexOf('const nplBotRows'); return h.slice(a, b); };

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('Plays tab Novig panel: ' + f, () => {
    const h = src(f), nv = slice(h);
    assert.ok(nv.length > 500, 'Novig block present');
    assert.match(nv, /127\.0\.0\.1:8766\/state/);
    assert.match(nv, /bash novig-bot\/serve\.sh/);
    assert.match(nv, /scripts\/novig_setup\.py/);
    assert.match(nv, /Not connected/);
    // the panel itself has no input for a key, stores nothing and sends nothing: the key form is the separate #nvconnect dialog (tested below)
    assert.doesNotMatch(nv, /<input|<textarea|localStorage|sessionStorage|method:\s*['"]POST|Novig-Signature|api\.novig\.com/i);
    assert.match(nv, /data-nv="connect"/);
    assert.match(nv, /Connect Novig/);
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

const connectSlice = h => { const a = h.indexOf('// \u2500\u2500 Connect Novig'), b = h.indexOf("const NPL_UP = '<svg"); return h.slice(a, b); };
const dialogOf = h => { const a = h.indexOf('<dialog id="nvconnect"'); return h.slice(a, h.indexOf('</dialog>', a)); };

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('Connect Novig modal: ' + f, () => {
    const h = src(f), js0 = connectSlice(h), js = js0.replace(/(^|\s)\/\/.*$/gm, '$1'), dlg = dialogOf(h);   // code only: the comments name what is not used
    assert.ok(js.length > 1500 && dlg.length > 800, 'connect block and dialog present');
    // the key goes to the local bot only, and is never kept
    assert.match(js, /NVC_BASE = 'http:\/\/127\.0\.0\.1:8766'/);
    assert.deepEqual([...js.matchAll(/fetch\(([^,]+),/g)].map(m => m[1].trim()), ['/connect', '/unit', '/trading_key', '/trading_withdraw', '/live_off', '/disconnect'].map(x => "NVC_BASE + '" + x + "'"));
    assert.doesNotMatch(js, /localStorage|sessionStorage|document\.cookie|indexedDB|history\.(push|replace)State|location\.(hash|search|href)|navigator\.sendBeacon|XMLHttpRequest|console\./);
    assert.match(js, /credentials: 'omit'/);
    assert.match(js, /invalid_pem[^]*key_rejected[^]*network/);
    assert.match(js, /nvcClear\(\);\s+nvcStatus\(\);\s+const d = \$\('nvconnect'\)/, 'closing clears the inputs');
    assert.match(js, /bash novig-bot\/serve\.sh/);
    assert.match(js, /id="nvc-retry"|nvc-retry/);
    assert.match(js, /await nvLoadBot\(\);\s+if \(view === 'plays'\) renderPlays\(\)/, 'success refreshes /state');
    // form fields
    assert.match(dlg, /<form[^>]*autocomplete="off"/);
    assert.match(dlg, /<input id="nvc-kid"[^>]*autocomplete="off"/);
    assert.match(dlg, /<input id="nvc-kid" type="password"/);
    assert.match(dlg, /<textarea id="nvc-pem"[^>]*autocomplete="off"/);
    assert.match(dlg, /type="file" accept="\.pem/);
    assert.match(dlg, /<option value="https:\/\/api\.paper\.novig\.com" selected>Paper \(api\.paper\.novig\.com\)/);
    assert.match(dlg, /<option value="https:\/\/api\.novig\.com">Live read-only \(api\.novig\.com\)/);
    assert.ok(dlg.includes('Sent only to your local bot on 127.0.0.1:8766 and saved on your computer. Never stored in browser storage or sent to Vault.'));
    assert.doesNotMatch(dlg + js, /\u2014|\u2013/, 'no em or en dash in the modal copy');
    assert.doesNotMatch(dlg, /\bname="|<form[^>]*(action|method)=/i, 'no named field or native submit target a browser could save or send');
  });
}

test('Connect Novig buttons: Connect when no key, Reconnect and Disconnect when one is saved', () => {
  const h = src('ui/projections.template.html'), a = h.indexOf('const nvAct = '), nv = h.slice(a, h.indexOf('function nvPanel'));
  const ctx = {}; vm.createContext(ctx); vm.runInContext(nv + ';this.nvAct=nvAct', ctx);
  assert.match(ctx.nvAct(null), /Connect Novig/); assert.doesNotMatch(ctx.nvAct(null), /Disconnect|Reconnect/);
  assert.match(ctx.nvAct({key_configured: false}), /Connect Novig/);
  const saved = ctx.nvAct({key_configured: true, connection_source: 'saved'});
  assert.match(saved, /Reconnect/); assert.match(saved, /Disconnect/); assert.doesNotMatch(saved, /Connect Novig/);
  const env = ctx.nvAct({key_configured: true, connection_source: 'env'});
  assert.match(env, /Reconnect/); assert.doesNotMatch(env, /Disconnect/, 'a key from the environment cannot be removed from the page');
});

test('Bot balance: newest reading wins, sits above the plays table, and tracks by day', () => {
  for (const f of ['ui/projections.template.html', 'projections.html']) {
    const h = src(f);
    assert.ok(h.indexOf('${nvMonitor(true)}') > 0 && h.indexOf('${nvMonitor(true)}') < h.indexOf('${npcTable(all, BR, NV)}'), 'balance comes first in ' + f);
    assert.doesNotMatch(h, /\.npl>section\.npl-p:nth-of-type/, 'no position-based reorder: it buried the bot section');
  }
  const ctx = {DASH: '-', MINUS: '-', TZL: 'CT', NPL_LBL: {}, esc: String, nplLbl: t => 'D' + Math.floor(t / 86400), etFmt: () => '2pm', nplC: () => '', nplS: String,
    nplUsd: x => (x < 0 ? '-' : '+') + '$' + Math.abs(x).toFixed(2), AbortController, setTimeout, clearTimeout};
  vm.createContext(ctx);
  vm.runInContext(slice(src('ui/projections.template.html')) + ';this.api={NVL,NVB,nvMonitor,nvPanel,nvChip}', ctx);
  const {NVL, NVB, nvMonitor, nvPanel, nvChip} = ctx.api;
  assert.equal(nvMonitor(true), '');
  NVL.d = {last_mode: 'live', rows: {}};
  assert.match(nvMonitor(true), /not read yet/);
  assert.equal(nvPanel(), '', 'the controls live under the balance');
  for (const k of ['connect', 'tkey', 'tout', 'live-off']) assert.match(nvMonitor(true), new RegExp('data-nv="' + k + '"'), k + ' shows with the bot off');
  assert.doesNotMatch(nvMonitor(true), /serve\.sh/); NVB.ask = 'tout'; assert.match(nvMonitor(true), /Withdraw needs the bot on your Mac[^]*serve\.sh/); NVB.ask = null; assert.match(nvChip(), /on the recorder/);
  NVL.d.wallet = {at: 100, cash_usd: 90};
  NVL.w = {at: 200, cash_usd: 95.5, hist: [[86400, 100, 100, 0], [86500, 98, 93, 5], [172800, 95.5, 95.5, 0]]};
  assert.match(nvMonitor(true), /\$95\.50/);
  const m = nvMonitor(); assert.match(m, /Balance by day/); assert.match(m, /-\$2\.50/);
  NVL.d.wallet.at = 300; assert.match(nvMonitor(true), /\$90\.00/);
  NVL.w.error = 'x'; assert.match(nvMonitor(true), /last read failed/);
  NVB.st = {trading_key: {balance_usd: 97, label: 'a', key_tail: 'b'}}; assert.match(nvMonitor(true), /\$97\.00/);
});

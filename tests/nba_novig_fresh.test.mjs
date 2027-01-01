/* The Plays tab reads the bot's orders from GitHub's raw host (cached up to 5 minutes) and its API, and keeps the newest. node --test tests/nba_novig_fresh.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const doc = (last_run, n) => ({ last_run, rows: Object.fromEntries(Array.from({ length: n }, (_, i) => [i, {}])) });
function load(f) {
  const h = fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8'), a = h.indexOf('const NVL = {'), b = h.indexOf('const nvStat');
  const S = { now: 1e12, raw: null, api: null, status: 200, left: 50, calls: { raw: 0, api: 0 }, document: { hidden: false } };
  class D extends Date { static now() { return S.now; } }
  const fetch = async u => {
    const api = u.startsWith('https://api.github.com/');
    if (u.includes('wallet.json')) return { ok: true, json: async () => ({ at: 1 }) };
    S.calls[api ? 'api' : 'raw']++;
    const body = api ? S.api : S.raw, hd = { 'x-ratelimit-remaining': String(S.left), 'x-ratelimit-reset': String(S.now / 1000 + 1800) };
    return { ok: !!body && (!api || S.status === 200), status: api ? S.status : 200, headers: { get: k => hd[k] ?? null }, json: async () => body };
  };
  const ctx = { Date: D, fetch, AbortController, setTimeout, clearTimeout, document: S.document };
  vm.createContext(ctx); vm.runInContext(h.slice(a, b) + ';this.api={NVL,nvLoadLive}', ctx);
  return { S, ...ctx.api, n: () => Object.keys(ctx.api.NVL.d.rows).length };
}

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('a buy the cached copy does not have yet shows from the API: ' + f, async () => {
    const A = load(f); A.S.raw = doc(100, 1); A.S.api = doc(400, 3);
    await A.nvLoadLive(); assert.equal(A.n(), 3);
    A.S.now += 90000; A.S.api = null; await A.nvLoadLive();
    assert.equal(A.n(), 3, 'an old cached copy never takes a bet back off the page');
    A.S.now += 90000; A.S.raw = doc(500, 4); await A.nvLoadLive();
    assert.equal(A.n(), 4, 'a newer cached copy is used');
  });
  test('the API limit is respected and the raw copy still loads: ' + f, async () => {
    const A = load(f); A.S.raw = doc(100, 1); A.S.api = doc(100, 1); A.S.status = 403;
    await A.nvLoadLive(); assert.equal(A.n(), 1);
    A.S.now += 90000; await A.nvLoadLive(); assert.deepEqual(A.S.calls, { raw: 2, api: 1 }, 'no API read before the limit resets');
    A.S.now += 1800000; A.S.status = 200; A.S.left = 5; await A.nvLoadLive(); assert.equal(A.S.calls.api, 2);
    A.S.now += 90000; await A.nvLoadLive(); assert.equal(A.S.calls.api, 2, 'stops with a few reads left');
  });
  test('a hidden tab spends no API reads, and coming back reads at once: ' + f, async () => {
    const A = load(f); A.S.raw = doc(100, 1); A.S.api = doc(400, 2); A.S.document.hidden = true;
    await A.nvLoadLive(); assert.equal(A.S.calls.api, 0);
    A.S.now += 5000; A.S.document.hidden = false; await A.nvLoadLive(); assert.equal(A.n(), 2);
    await A.nvLoadLive(); assert.equal(A.S.calls.api, 1, 'not read twice within a minute');
  });
}

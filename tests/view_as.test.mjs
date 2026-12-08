// "View as": the owner can preview Free / All accounts; nobody else can, and admin.html is exempt.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const src = readFileSync(new URL('../auth/vault-entitlements.js', import.meta.url), 'utf8');

function run({ admin, viewAs, path = '/nba/projections.html', search = '' }) {
  const store = viewAs ? { 'vf-view-as': viewAs } : {};
  const user = { getIdTokenResult: async () => ({ claims: { admin } }), getIdToken: async () => 't' };
  const data = admin
    ? { tier: 'admin', admin: true, products: ['football', 'nba', 'sharp'], trackRecord: true }
    : { tier: 'free', admin: false, products: ['football', 'nba'], trackRecord: false };
  const win = {
    firebase: { functions: true, app: () => ({ functions: () => ({ httpsCallable: () => async () => ({ data }) }) }) },
    VaultAuth: { ready: async () => ({ onAuthStateChanged: (cb) => { setTimeout(() => cb(user)); return () => {}; } }) },
  };
  const ctx = {
    window: win, console, setTimeout, Date, Promise, RegExp,
    location: { pathname: path, search },
    localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: (k) => { delete store[k]; } },
    document: { body: { appendChild() {} }, getElementById: () => null, addEventListener() {}, createElement: () => ({ attachShadow: () => ({ innerHTML: '', querySelector: () => ({ addEventListener() {} }) }) }), head: { appendChild() {} } },
  };
  ctx.window.document = ctx.document; ctx.window.localStorage = ctx.localStorage; ctx.window.location = ctx.location;
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return ctx.window.VaultEntitlements.load();
}

test('admin with no preview sees the real admin entitlements', async () => {
  const e = await run({ admin: true });
  assert.equal(e.admin, true); assert.equal(e.trackRecord, true);
});
test('admin previewing Free loses admin, Sharp Money and the track record', async () => {
  const e = await run({ admin: true, viewAs: 'free' });
  assert.equal(e.admin, false); assert.equal(e.trackRecord, false);
  assert.deepEqual([...e.products], ['football', 'nba']);
});
test('admin previewing All gets every product but never the track record', async () => {
  const e = await run({ admin: true, viewAs: 'all' });
  assert.deepEqual([...e.products], ['football', 'nba', 'sharp']);
  assert.equal(e.admin, false); assert.equal(e.trackRecord, false);
});
test('the admin page is exempt so the owner can always get back', async () => {
  const e = await run({ admin: true, viewAs: 'free', path: '/admin.html' });
  assert.equal(e.admin, true);
});
test('a non-admin cannot use the preview to gain anything', async () => {
  const e = await run({ admin: false, viewAs: 'all' });
  assert.deepEqual([...e.products], ['football', 'nba']);
  assert.equal(e.admin, false);
});
test('?viewas=free turns the preview on and ?viewas=off clears it', async () => {
  const on = await run({ admin: true, search: '?viewas=free' });
  assert.equal(on.viewAs, 'free');
  const off = await run({ admin: true, viewAs: 'free', search: '?viewas=off' });
  assert.equal(off.admin, true);
});

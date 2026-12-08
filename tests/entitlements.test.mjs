// Entitlement matrix: pure logic compiled from functions/src/lib/entitlements.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const out = mkdtempSync(join(tmpdir(), 'ent-'));
execFileSync('npx', ['--prefix', 'functions', 'tsc', 'functions/src/lib/entitlements.ts',
  '--outDir', out, '--module', 'esnext', '--target', 'es2022', '--moduleResolution', 'bundler'], { stdio: 'pipe' });
const m = await import(pathToFileURL(join(out, 'entitlements.js')).href);

test('free account has football and nba, never sharp', () => {
  const e = m.effective(null, false);
  assert.deepEqual(e.products, ['football', 'nba']);
  assert.equal(e.admin, false);
  assert.equal(e.trackRecord, false);
});
test('pass grants only listed products', () => {
  const e = m.effective({ tier: 'pass', products: ['sharp'] }, false);
  assert.deepEqual(e.products, ['football', 'nba', 'sharp']);
});
test('all tier unlocks every product but never track record', () => {
  const e = m.effective({ tier: 'all' }, false);
  assert.deepEqual(e.products, ['football', 'nba', 'sharp']);
  assert.equal(e.trackRecord, false);
});
test('admin claim unlocks everything including track record', () => {
  const e = m.effective({ tier: 'free' }, true);
  assert.equal(e.tier, 'admin');
  assert.equal(e.trackRecord, true);
  assert.deepEqual(e.products, ['football', 'nba', 'sharp']);
});
test('a stored "admin" field in the doc cannot grant admin', () => {
  const e = m.effective({ tier: 'admin', admin: true, trackRecord: true }, false);
  assert.equal(e.admin, false);
  assert.equal(e.trackRecord, false);
  assert.equal(e.tier, 'free');
});
test('garbage input degrades to free', () => {
  const e = m.effective({ tier: 7, products: ['bogus', 'nba', 'nba'] }, false);
  assert.equal(e.tier, 'free');
  assert.deepEqual(e.products, ['football', 'nba']);
});
test('admin identity needs the verified owner email', () => {
  assert.equal(m.isAdminIdentity('Jacob12putman@gmail.com', true), true);
  assert.equal(m.isAdminIdentity('jacob12putman@gmail.com', false), false);
  assert.equal(m.isAdminIdentity('other@gmail.com', true), false);
  assert.equal(m.isAdminIdentity(undefined, true), false);
});

// VaultGate.decide: who is allowed into which product (pure logic).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const ctx = { window: {}, localStorage: { getItem: () => null }, document: {}, location: {} };
vm.createContext(ctx);
vm.runInContext(readFileSync(new URL('../auth/vault-gate.js', import.meta.url), 'utf8'), ctx);
const { decide } = ctx.window.VaultGate;

const free = { products: ['football'] };
const all = { products: ['football', 'nba', 'sharp'] };

test('known entitlements decide directly', () => {
  assert.equal(decide('nba', free, {}), 'locked');
  assert.equal(decide('football', free, {}), 'allow');
  assert.equal(decide('sharp', all, {}), 'allow');
});
test('guest is a free account: football only', () => {
  assert.equal(decide('football', null, { guest: true }), 'allow');
  assert.equal(decide('nba', null, { guest: true }), 'locked');
  assert.equal(decide('sharp', null, { guest: true }), 'locked');
});
test('signed-in user whose lookup failed is not locked out', () => {
  assert.equal(decide('nba', null, { cachedSession: true }), 'allow');
});
test('no session and not a guest goes to login', () => {
  assert.equal(decide('nba', null, {}), 'login');
  assert.equal(decide('football', null, {}), 'login');
});
test('enforcement is off by default', () => {
  assert.equal(ctx.window.VaultGate.enforcing(), false);
});

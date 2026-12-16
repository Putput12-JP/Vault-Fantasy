// Graded Sharp Money picks are permanent: the 60-day prune only drops stale UNGRADED rows, a refresh can never lose a graded row, and the one-time
// restore (data/sharp_restore/picks_restore.json) adds back what the old prune deleted without touching any existing row.
// The behaviour tests live in `fetch-sharp-money.mjs --selftest` (prune, graded-count guard, restore merge, downstream mutation); this runs them and
// checks the committed restore file itself.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const R = JSON.parse(readFileSync(resolve(ROOT, 'data/sharp_restore/picks_restore.json'), 'utf8'));
const BET = new Set(['line', 'money', 'behind']);
const snapId = p => [p.game, p.m, p.side, p.hline ?? null, p.line ?? null].map(String).join('|');

test('fetch-sharp-money --selftest (prune, guard, restore merge) passes', () => {
  const out = execFileSync('node', [resolve(ROOT, 'scripts/fetch-sharp-money.mjs'), '--selftest'], { encoding: 'utf8' });
  assert.match(out, /selftest ok/);
});

test('restore file: every row is graded and keyed by game|m|side', () => {
  assert.equal(typeof R.version, 'string');
  for (const part of ['picks', 'sharpContext']) {
    assert.ok(Object.keys(R[part]).length > 0, part + ' is empty');
    for (const [k, p] of Object.entries(R[part])) {
      assert.equal(k, `${p.game}|${p.m}|${p.side}`);
      assert.ok([1, -1, 0].includes(p.result), `${k} is not graded`);
    }
  }
});

test('restore file: picks go to S.picks (a bet kind), sharpContext rows are dropped sharp-only, no key or snapshot id twice', () => {
  for (const [k, p] of Object.entries(R.picks)) assert.ok((p.kinds || []).some(x => BET.has(x)), `${k} has no bet kind: live migrateLedger would move it to sharpContext`);
  for (const [k, p] of Object.entries(R.sharpContext)) assert.equal(p.dropped, true, `${k} is not a dropped row`);
  const dupKeys = Object.keys(R.picks).filter(k => k in R.sharpContext);
  assert.deepEqual(dupKeys, []);
  const ids = [...Object.values(R.picks), ...Object.values(R.sharpContext)].map(snapId);
  assert.equal(new Set(ids).size, ids.length);
});

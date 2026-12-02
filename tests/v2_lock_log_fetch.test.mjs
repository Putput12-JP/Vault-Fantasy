/* The Sharp Money long job reads the NBA T-15 lock log (v2_nba_locks.jsonl) from the nba-data branch. That branch is ~4 GB at the tip, so the fetch must
   be trees only (--filter=blob:none) and git show must still return the one small blob it needs. A plain --depth=1 fetch pulled every snapshot and ran
   past the next dispatch, which cancelled the whole run (Dec 1 2026).
   run: node --test tests/v2_lock_log_fetch.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { readNbaDataLockLog, loadNbaDataLockLog } from '../scripts/track-v2-plays.mjs';

const git = (cwd, ...a) => execFileSync('git', a, { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });

test('readNbaDataLockLog fetches trees only and still reads the lock log blob', () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'lock-fetch-'));
  const seed = path.join(tmp, 'seed'), bare = path.join(tmp, 'origin.git'), work = path.join(tmp, 'work');
  fs.mkdirSync(seed);
  git(tmp, 'init', '-q', '--bare', bare);
  git(bare, 'config', 'uploadpack.allowFilter', 'true');
  git(bare, 'config', 'uploadpack.allowAnySHA1InWant', 'true');
  git(seed, 'init', '-q', '-b', 'nba-data');
  git(seed, 'config', 'user.name', 't'); git(seed, 'config', 'user.email', 't@example.com');
  const row = { id: 'p|1|nba:1|pts|24.5|over', sport: 'nba', start: 1_800_000_600, firstSeen: 1_800_000_000, first: { price: { p: 0.55 } } };
  fs.writeFileSync(path.join(seed, 'v2_nba_locks.jsonl'), JSON.stringify({ t: 1_800_000_000, id: row.id, tier: 'play', row }) + '\n');
  fs.mkdirSync(path.join(seed, 'snapshots', '2026-12-01'), { recursive: true });
  const bigName = path.join(seed, 'snapshots', '2026-12-01', 'kalshi.jsonl');
  fs.writeFileSync(bigName, Buffer.from(Array.from({ length: 2 * 1024 * 1024 }, (_, i) => (i * 2654435761) % 251)));   // stands in for the snapshot tape
  git(seed, 'add', '-A'); git(seed, 'commit', '-q', '-m', 'seed');
  git(seed, 'push', '-q', 'file://' + bare, 'nba-data');
  const bigOid = git(seed, 'rev-parse', 'HEAD:snapshots/2026-12-01/kalshi.jsonl').trim();

  git(tmp, 'init', '-q', work);
  git(work, 'remote', 'add', 'origin', 'file://' + bare);
  const prev = process.env.RUNNER_TEMP, prevFb = process.env.V2_LOCK_LOG_FALLBACK;
  process.env.V2_LOCK_LOG_FALLBACK = path.join(tmp, 'no-fallback.jsonl');
  try {
    const log = readNbaDataLockLog(work);
    assert.ok(log && log.has(row.id), 'the lock log row is read from nba-data');
    assert.equal(log.get(row.id).row.first.price.p, 0.55);
    const missing = git(work, 'rev-list', '--objects', '--missing=print', 'origin/nba-data');
    assert.ok(missing.split('\n').includes('?' + bigOid), 'the big snapshot blob was not downloaded');
    assert.equal(git(work, 'config', '--get', 'remote.origin.partialclonefilter').trim(), 'blob:none');
  } finally {
    if (prev === undefined) delete process.env.RUNNER_TEMP; else process.env.RUNNER_TEMP = prev;
    if (prevFb === undefined) delete process.env.V2_LOCK_LOG_FALLBACK; else process.env.V2_LOCK_LOG_FALLBACK = prevFb;
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

function setupNbaData({ withLog = true } = {}) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'lock-fetch-'));
  const seed = path.join(tmp, 'seed'), bare = path.join(tmp, 'origin.git'), work = path.join(tmp, 'work');
  fs.mkdirSync(seed);
  git(tmp, 'init', '-q', '--bare', bare);
  git(bare, 'config', 'uploadpack.allowFilter', 'true');
  git(bare, 'config', 'uploadpack.allowAnySHA1InWant', 'true');
  git(seed, 'init', '-q', '-b', 'nba-data');
  git(seed, 'config', 'user.name', 't'); git(seed, 'config', 'user.email', 't@example.com');
  const row = { id: 'p|1|nba:1|pts|24.5|over', sport: 'nba', start: 1_800_000_600, firstSeen: 1_800_000_000, first: { price: { p: 0.55 } } };
  if (withLog) fs.writeFileSync(path.join(seed, 'v2_nba_locks.jsonl'), JSON.stringify({ t: 1_800_000_000, id: row.id, tier: 'play', row }) + '\n');
  fs.mkdirSync(path.join(seed, 'snapshots', '2026-12-01'), { recursive: true });
  const bigName = path.join(seed, 'snapshots', '2026-12-01', 'kalshi.jsonl');
  fs.writeFileSync(bigName, Buffer.from(Array.from({ length: 2 * 1024 * 1024 }, (_, i) => (i * 2654435761) % 251)));
  git(seed, 'add', '-A'); git(seed, 'commit', '-q', '-m', 'seed');
  git(seed, 'push', '-q', 'file://' + bare, 'nba-data');
  git(tmp, 'init', '-q', work);
  git(work, 'remote', 'add', 'origin', 'file://' + bare);
  return { tmp, bare, work, row };
}

function withFallback(tmp, fn) {
  const prev = process.env.RUNNER_TEMP, prevFb = process.env.V2_LOCK_LOG_FALLBACK;
  process.env.V2_LOCK_LOG_FALLBACK = path.join(tmp, 'no-fallback.jsonl');
  try { return fn(); }
  finally {
    if (prev === undefined) delete process.env.RUNNER_TEMP; else process.env.RUNNER_TEMP = prev;
    if (prevFb === undefined) delete process.env.V2_LOCK_LOG_FALLBACK; else process.env.V2_LOCK_LOG_FALLBACK = prevFb;
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

test('readNbaDataLockLog returns the fallback when the lock log is not on nba-data, and does not throw', () => {
  const { tmp, work } = setupNbaData({ withLog: false });
  withFallback(tmp, () => {
    const log = readNbaDataLockLog(work);
    assert.equal(log, null);
  });
});

test('readNbaDataLockLog throws when the nba-data fetch itself fails', () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'lock-fetch-dead-'));
  const work = path.join(tmp, 'work');
  git(tmp, 'init', '-q', work);
  git(work, 'remote', 'add', 'origin', 'file://' + path.join(tmp, 'no-such-origin.git'));
  withFallback(tmp, () => {
    assert.throws(() => readNbaDataLockLog(work), /could not fetch origin\/nba-data/);
  });
});

test('a blob:none lazy-fetch failure is not treated as no lock log once the tree lists the file', () => {
  // QA BLOCK B: after a good tree fetch, take the remote offline. ls-tree still lists the file (trees are local);
  // git show and cat-file -e both return 128, the same as a missing path. loadNbaDataLockLog must throw, not return null.
  const { tmp, bare, work, row } = setupNbaData({ withLog: true });
  withFallback(tmp, () => {
    git(work, 'fetch', '-q', '--depth=1', '--filter=blob:none', 'origin', 'nba-data');
    const listed = git(work, 'ls-tree', '--name-only', 'origin/nba-data', 'v2_nba_locks.jsonl').trim();
    assert.equal(listed, 'v2_nba_locks.jsonl');
    git(work, 'remote', 'set-url', 'origin', 'file://' + path.join(tmp, 'gone.git'));
    fs.rmSync(bare, { recursive: true, force: true });
    let showRc = 0;
    try { git(work, 'show', 'origin/nba-data:v2_nba_locks.jsonl'); } catch (e) { showRc = e.status || 128; }
    assert.notEqual(showRc, 0, 'git show fails once the remote is gone');
    assert.throws(() => loadNbaDataLockLog(work), /the tree lists it|could not read origin\/nba-data:v2_nba_locks/);
  });
});

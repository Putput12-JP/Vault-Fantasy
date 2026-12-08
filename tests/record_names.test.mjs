// Private record datasets: the allowlist, the object path, and that the Python uploader agrees.
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const out = mkdtempSync(join(tmpdir(), 'rec-'));
execFileSync('npx', ['--prefix', 'functions', 'tsc', 'functions/src/lib/record.ts',
  '--outDir', out, '--module', 'esnext', '--target', 'es2022', '--moduleResolution', 'bundler'], { stdio: 'pipe' });
const m = await import(pathToFileURL(join(out, 'record.js')).href);

test('only allowlisted names are record names', () => {
  assert.equal(m.isRecordName('edge_scoreboard'), true);
  assert.equal(m.isRecordName('paper_ledger'), true);
  for (const bad of ['../secrets', 'bet_results', '', null, 7, 'edge_scoreboard/../x']) assert.equal(m.isRecordName(bad), false);
});
test('object path stays under private-record/', () => {
  assert.equal(m.recordPath('paper_ledger'), 'private-record/paper_ledger.json');
});
test('the Python uploader allowlist matches the function allowlist', () => {
  const py = readFileSync(new URL('../scripts/publish_private_record.py', import.meta.url), 'utf8');
  const names = /NAMES = \(([^)]*)\)/.exec(py)[1].split(',').map((s) => s.trim().replace(/"/g, '')).filter(Boolean);
  assert.deepEqual(names, [...m.RECORD_NAMES]);
});

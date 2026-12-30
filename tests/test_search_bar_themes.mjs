import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..');
const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const mockDraftJs = fs.readFileSync(path.join(ROOT, 'vault-mock-draft.js'), 'utf8');
const recordJs = fs.readFileSync(path.join(ROOT, 'vault-record.js'), 'utf8');

test('Global input[type="text"]/input[type="search"] rule uses theme tokens, never hardcoded Vapor navy or crimson', () => {
  const start = html.indexOf('/* ── Input fields ── */');
  assert.ok(start > 0, 'Global input fields CSS block should exist');
  const block = html.slice(start, start + 1400);

  assert.doesNotMatch(block, /rgba\(\s*1\s*,\s*15\s*,\s*31/, 'Must not hardcode Vapor dark navy rgba(1,15,31,...) on global inputs');
  assert.doesNotMatch(block, /rgba\(\s*204\s*,\s*0\s*,\s*60/, 'Must not hardcode Vapor crimson rgba(204,0,60,...) on global input focus');
  assert.match(block, /background:\s*var\(--s2\)\s*!important/, 'Global inputs should use var(--s2)');
  assert.match(block, /border:\s*1px solid var\(--border2\)\s*!important/, 'Global inputs should use var(--border2)');
  assert.match(block, /border-color:\s*var\(--accent2\)\s*!important/, 'Global input focus should use var(--accent2)');
});

test('All wrapper-owned NFL search inputs are pinned chromeless inside the global whitelist', () => {
  const start = html.indexOf('/* ── Chromeless search inputs ──');
  assert.ok(start > 0, 'Chromeless search inputs CSS block should exist');
  const end = html.indexOf('}', start);
  const block = html.slice(start, end + 1);

  const requiredWrappers = [
    '.dvc-search',
    '.md-search',
    '.res-search',
    '.lc-search',
    '.pp-search',
    '.mr-search',
    '.adp-search-wrap',
    '.rh-search',
    '.rh-ask-bar',
    '.rh-cmp-search',
    '.rh-cmp-railsearch',
    '.rh-glsearch',
    '.vcx-search',
    '.trade-search-wrap',
    '.mth-fr-search',
    '.fbp-find',
    '.mg-search',
  ];

  for (const cls of requiredWrappers) {
    assert.ok(block.includes(`${cls} input`), `Chromeless whitelist must include ${cls} input`);
    assert.ok(block.includes(`${cls} input:focus`), `Chromeless whitelist must include ${cls} input:focus`);
  }
  assert.match(block, /background:\s*transparent\s*!important/);
  assert.match(block, /border:\s*none\s*!important/);
  assert.match(block, /box-shadow:\s*none\s*!important/);
});

test('Mock Draft Simulator .md-search pins inner input transparent and owns theme focus-within ring', () => {
  assert.match(mockDraftJs, /\.md-search\{[^}]*background:var\(--s2\);border:1px solid var\(--border2\)/);
  assert.match(mockDraftJs, /\.md-search:focus-within\{border-color:var\(--accent2\)/);
  assert.match(mockDraftJs, /\.md-search input,\.md-search input:focus\{[^}]*background:transparent!important;border:none!important/);
});

test('Draft Vault .dvc-search uses theme tokens instead of hardcoded Vapor navy', () => {
  const matches = [...html.matchAll(/#page-draft \.controls\.dvc \.dvc-search\{[^}]*\}/g)].map(m => m[0]);
  assert.ok(matches.length >= 2, 'Expected desktop and mobile .dvc-search rules');
  for (const rule of matches) {
    assert.doesNotMatch(rule, /rgba\(\s*17\s*,\s*29\s*,\s*54/, `.dvc-search must not hardcode Vapor navy: ${rule}`);
  }
});

test('Standalone NFL search inputs use theme variables (.tc-search, .cx-search, .vp-search, .vr-search)', () => {
  assert.match(html, /\.tc-search\{[^}]*background:var\(--s2\);border:1px solid var\(--border2\)/);
  assert.match(html, /\.cx-search\{[^}]*border:1px solid var\(--border2\);background:var\(--s2\)/);
  assert.match(html, /#vp-view-leagues \.vp-search input\{\s*background:var\(--s2\)!important;border:1px solid var\(--border2\)!important/);
  assert.match(recordJs, /\.vr-search:focus\{border-color:var\(--vr-acc\)!important/);
});

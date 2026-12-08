/* Sharp Money desktop page: the stale data notice and the Latest results list.
   The page script is loaded into a vm context with a stub window, the same way the other page tests do.
   run: node --test tests/v2_stale_banner.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { createRequire } from 'node:module';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = readFileSync(join(root, 'sharp-money/v2-pages.js'), 'utf8');
const win = { __smKit: () => ({}), V2Gates: createRequire(import.meta.url)(join(root, 'sharp-money/v2/gates.js')) };
vm.runInNewContext(src, { window: win, location: { hostname: 'localhost', search: '' }, console, Intl, Date, Math, Object, JSON, Promise, Set, fetch: () => Promise.resolve({ ok: false }), document: { getElementById: () => null, addEventListener() {} } });
const core = win.VaultV2.core;
const pal = { text: '#111', mut: '#666', dim: '#999', line: '#ddd', bg: '#fff', tile: '#eee', acc: '#06c', good: '#0a0', bad: '#c00', warn: '#e90' };

// Dec 1 2026 is CST (UTC-6). ct(h, m) is that clock time on Dec 2 as unix seconds.
const ct = (h, m = 0) => Date.UTC(2026, 11, 2, h + 6, m) / 1000;
const H = 3600;

test('fresh data shows nothing', () => {
  const now = ct(14);
  assert.equal(core.staleHtml({ plays: { updated: now - 600 } }, pal, now), '');
});

test('3 h old at 2 PM CT shows the banner', () => {
  const now = ct(14), html = core.staleHtml({ plays: { updated: now - 3 * H } }, pal, now);
  assert.match(html, /role="status"/);
  assert.match(html, /The play log is behind\. It last updated 3 h ago \(/);
  assert.match(html, / CT\)\./);
  assert.match(html, /border-radius:14px;padding:10px 12px;font-size:12.5px/);
  assert.match(html, /color-mix\(in srgb,#e90 /);
});

test('3 h old at 3 AM CT does not show it (the job skips quiet hours)', () => {
  const now = ct(3);
  assert.equal(core.staleHtml({ plays: { updated: now - 3 * H } }, pal, now), '');
});

test('9 h old at 3 AM CT shows it', () => {
  const now = ct(3);
  assert.notEqual(core.staleHtml({ plays: { updated: now - 9 * H } }, pal, now), '');
});

test('the allowed gap switches at 9:40 AM and 11:30 PM CT', () => {
  assert.equal(core.maxGapHours(new Date(ct(9, 39) * 1000)), 8);
  assert.equal(core.maxGapHours(new Date(ct(9, 40) * 1000)), 2);
  assert.equal(core.maxGapHours(new Date(ct(23, 29) * 1000)), 2);
  assert.equal(core.maxGapHours(new Date(ct(23, 30) * 1000)), 8);
  assert.equal(core.maxGapHours(new Date(ct(0, 5) * 1000)), 8);
});

test('missing or unusable data shows nothing', () => {
  const now = ct(14);
  for (const F of [{}, { plays: null }, { plays: {} }, { plays: { updated: null } }, { plays: { updated: 'x' } }, { plays: { updated: NaN } }, null])
    assert.equal(core.staleHtml(F, pal, now), '');
  assert.equal(core.staleAge(undefined, now), null);
});

test('the notice text has no em dash or en dash', () => {
  const now = ct(14);
  assert.doesNotMatch(core.staleHtml({ plays: { updated: now - 27 * H } }, pal, now), /\u2014|\u2013/);
});

test('Plays and Record render the notice first and only when there is one', () => {
  assert.match(src, /var stale = staleHtml\(F, palOf\(n\)\);\n\s+return h\('div', \{ style: \{ display: 'grid', gap: 14, marginTop: 20 \} \},\n\s+stale \? h\('div', \{ dangerouslySetInnerHTML: \{ __html: stale \} \}\) : null,\n\s+h\('div', \{ style: \{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' \} \}, h\(k\.ve/);
  assert.match(src, /stale \? h\('div', \{ dangerouslySetInnerHTML: \{ __html: stale \} \}\) : null,\n\s+h\(k\.je, \{ hint: 'written once at first sight/);
});

/* ---- Latest results ---- */
const play = i => ({ id: 'w' + i, status: i % 2 ? 'won' : 'lost', units: i % 2 ? 0.9 : -1, start: 1000 + i, sport: 'nba', first: { title: 'Pick ' + i, price: { book: 'DK', am: -110 } } });
const fileOf = n => ({ watchLive: { plays: Object.fromEntries(Array.from({ length: n }, (_, i) => ['w' + i, play(i)])) } });
const rec = n => core.recordHtml(fileOf(n), pal, 'watch');

test('Latest results is open by default and keeps its header text', () => {
  const html = rec(5);
  assert.match(html, /<details open[^>]*style="margin-top:10px"><summary[^>]*>Latest results · 5 of 5 settled<\/summary>/);
  assert.doesNotMatch(html, /Show all/);
});

test('Show all appears past 8 settled rows and holds the rest', () => {
  const html = rec(20);
  assert.match(html, /Latest results · 8 of 20 settled/);
  assert.match(html, /<summary[^>]*color:#06c;text-decoration:underline">Show all 20 settled<\/summary>/);
  assert.equal((html.match(/font-weight:600;font-size:14px/g) || []).length, 20);
  assert.doesNotMatch(html, /Show the latest/);
});

test('the full list is capped at 500 and says so', () => {
  const html = rec(650);
  assert.match(html, /Show the latest 500 of 650 settled/);
  assert.equal((html.match(/font-weight:600;font-size:14px/g) || []).length, 500);
  assert.match(rec(500), /Show all 500 settled/);
});

test('the open or closed choice survives a rebuild', () => {
  core.rec('watcho', false);
  core.rec('watcha', true);
  const html = rec(20);
  assert.match(html, /<details ontoggle="[^"]*" style="margin-top:10px"><summary[^>]*>Latest results/);
  assert.match(html, /<details open ontoggle="[^"]*" style="margin-top:6px">/);
  core.rec('watcho', true); core.rec('watcha', false);
});

test('phone layout shows the stale banner on Plays and Play record, with no empty wrapper', () => {
  const src = readFileSync(join(root, 'sharp-money/new/index.html'), 'utf8');
  const body = name => { const i = src.indexOf(`function ${name}(){`); const j = src.indexOf('\nfunction ', i + 1); return src.slice(i, j); };
  const wrap = '`<div style="margin:0 16px 12px">${S}</div>`';
  const plays = body('v2Plays'), record = body('v2Record');
  assert.match(plays, /S=c\.staleHtml\(F,V2PAL\),SB=S\?`<div style="margin:0 16px 12px">\$\{S\}<\/div>`:''/);
  assert.match(plays, /v2nav\('plays'\)\+SB\+chips\(/);
  assert.match(record, /S=c\.staleHtml\(F,V2PAL\)/);
  assert.match(record, /v2nav\('vrecord'\)\+\(S\?`<div style="margin:0 16px 12px">\$\{S\}<\/div>`:''\)\+`<div class="sec"><span>V2 plays/);
  assert.ok(wrap.includes('${S}'));
});

/* ---- Play-record writeup: one-line summary, full note inside a closed details ---- */
test('the play-record writeup starts as a closed first-sentence summary and keeps the rest of the copy', () => {
  const html = rec(20);
  assert.match(html, /<details ontoggle="[^"]*" style="margin-top:6px;min-width:0"[^>]*><summary[^>]*>Prices that beat one fair price but had no second price to confirm them\.<\/summary>/);
  assert.match(html, /<div style="font-size:13px;color:#666;margin-top:6px;line-height:1\.5">Not plays\./);
  assert.match(html, /20 live watch items logged since/);
  assert.doesNotMatch(html, /<details open[^>]*margin-top:6px;min-width:0/);
  assert.doesNotMatch(html, /\u2014|\u2013/);
  assert.match(html, /<summary title="Prices that beat one fair price but had no second price to confirm them\."/);
  assert.match(html, /\.v2note>summary\{overflow:hidden;text-overflow:ellipsis;white-space:nowrap\}/);
  assert.match(html, /\.v2note\[open\]>summary\{white-space:normal;overflow:visible;text-overflow:clip\}/);
  assert.doesNotMatch(html, /<summary[^>]*white-space:nowrap/);
});

test('a not-started play note keeps later sentences inside the details', () => {
  const html = core.recordHtml({}, pal, 'play');
  assert.match(html, /<summary[^>]*>Not started: the log has not been published yet\.<\/summary>/);
  assert.match(html, /Untested Plays rules, live, each tracked on its own/);
});

test('an opened writeup stays open across a rebuild', () => {
  core.rec('watchn', true);
  const html = rec(20);
  assert.match(html, /<details open ontoggle="[^"]*" style="margin-top:6px;min-width:0"[^>]*>/);
  core.rec('watchn', false);
});

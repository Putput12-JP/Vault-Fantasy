import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const ROOT = path.resolve(import.meta.dirname, '..');
const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const menuJs = fs.readFileSync(path.join(ROOT, 'auth/vault-product-menu.js'), 'utf8');

test('Settings drawer defines all 32 NFL teams with valid colors and WAS->wsh logo mapping', () => {
  const m = html.match(/const VAULT_NFL_TEAMS = (\[[\s\S]*?\]);/);
  assert.ok(m, 'VAULT_NFL_TEAMS constant should exist in index.html');
  const teams = vm.runInNewContext(m[1]);
  assert.equal(teams.length, 32, 'Must include all 32 NFL franchises');
  const abbrs = new Set(teams.map(t => t.abbr));
  assert.equal(abbrs.size, 32, 'All 32 team abbreviations must be unique');
  for (const t of teams) {
    assert.match(t.abbr, /^[A-Z]{2,3}$/);
    assert.ok(t.name.length >= 6, `Team ${t.abbr} should have full name`);
    assert.match(t.color, /^#[0-9A-Fa-f]{6}$/, `Team ${t.abbr} should have hex color`);
  }
  assert.ok(abbrs.has('WAS') && abbrs.has('KC') && abbrs.has('PHI') && abbrs.has('LV'));
});

test('Settings drawer markup & openSettingsDrawer wire up the My Team picker and Light-mode surface', () => {
  assert.match(html, /id="sd-my-team-section"/);
  assert.match(html, /id="sd-team-badge"/);
  assert.match(html, /id="sd-team-name"/);
  assert.match(html, /id="sd-team-clear"/);
  assert.match(html, /id="sd-team-grid"/);
  assert.match(html, /function openSettingsDrawer\(\)\{[\s\S]*?_sdRenderMyTeamPicker\(\);/);
  assert.match(html, /\.settings-drawer\{[^}]*background:var\(--s1\)/, 'Settings drawer should use var(--s1) for Light/Onyx/Vapor support');
});

test('vault-product-menu.js supports NFL favorite team logo badge across sidebar tile and Switch Product menu', () => {
  const colMatch = menuJs.match(/var NFL_COLORS = (\{[\s\S]*?\});/);
  assert.ok(colMatch, 'NFL_COLORS map should exist in auth/vault-product-menu.js');
  const colors = vm.runInNewContext('(' + colMatch[1] + ')');
  assert.equal(Object.keys(colors).length, 32, 'NFL_COLORS must cover all 32 teams');

  assert.match(menuJs, /function footballBrand\(\)/);
  assert.match(menuJs, /localStorage\.getItem\('vault-nfl-team'\)/);
  assert.match(menuJs, /NFL_ESPN_SLUG = \{ WAS:'wsh' \}/);
  assert.match(menuJs, /if \(here === 'football' && w\) paintLogo\(w\.querySelector\('\.vps-tile'\), fb, CUR\.id, 22, 18\)/);
  assert.match(menuJs, /paintLogo\(menu\.querySelector\('a\[data-vpt="football"\] \.vps-mt'\), fb, 'football', 20, 16\)/);
  assert.match(menuJs, /el\.style\.setProperty\('--fav', nextCol\)/);
  assert.match(menuJs, /window\.addEventListener\('storage'/);
});

test('All products load the bumped vault-product-menu.js?v=15 script', () => {
  for (const rel of ['index.html', 'nba/projections.html', 'nba/ui/projections.template.html', 'sharp-money/index.html']) {
    const src = fs.readFileSync(path.join(ROOT, rel), 'utf8');
    assert.match(src, /vault-product-menu\.js\?v=15/, `${rel} should load vault-product-menu.js?v=15`);
  }
});

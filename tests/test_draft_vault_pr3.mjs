import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const { VaultDraftIntel, VaultMockDraft } = require(path.join(ROOT, 'vault-mock-draft.js'));
const indexHtml = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const sidebarJs = fs.readFileSync(path.join(ROOT, 'football-sidebar.js'), 'utf8');

test('VaultDraftIntel.survivalProb returns calibrated monotonic probabilities', () => {
  // On the clock right now -> 100%
  const onClock = VaultDraftIntel.survivalProb(12, 10, 4, 10);
  assert.equal(onClock.pct, 100);
  assert.equal(onClock.band, 'safe');

  // ADP 40 when next pick is 20 -> high survival (safe)
  const safe = VaultDraftIntel.survivalProb(40, 20, 6, 12);
  assert.ok(safe.pct >= 80, `expected >=80, got ${safe.pct}`);
  assert.equal(safe.band, 'safe');

  // ADP 18 when next pick is 30 -> low survival (gone/risk)
  const gone = VaultDraftIntel.survivalProb(18, 30, 4, 14);
  assert.ok(gone.pct <= 20, `expected <=20, got ${gone.pct}`);

  // Monotonicity: later target pick => lower survival probability
  const p20 = VaultDraftIntel.survivalProb(25, 20, 5, 10).pct;
  const p25 = VaultDraftIntel.survivalProb(25, 25, 5, 10).pct;
  const p32 = VaultDraftIntel.survivalProb(25, 32, 5, 10).pct;
  assert.ok(p20 > p25 && p25 > p32, `expected ${p20} > ${p25} > ${p32}`);
});

test('VaultDraftIntel.computeVorp scales replacement level for 1QB vs Superflex', () => {
  const pool = [];
  for (let i = 1; i <= 30; i++) pool.push({ name: `QB ${i}`, pos: 'QB', value: 8000 - i * 200 });
  for (let i = 1; i <= 50; i++) pool.push({ name: `RB ${i}`, pos: 'RB', value: 9000 - i * 150 });
  for (let i = 1; i <= 50; i++) pool.push({ name: `WR ${i}`, pos: 'WR', value: 9200 - i * 150 });
  for (let i = 1; i <= 25; i++) pool.push({ name: `TE ${i}`, pos: 'TE', value: 7000 - i * 200 });

  const v1qb = VaultDraftIntel.computeVorp(pool, { teams: 12, isSuperflex: false });
  const vsf = VaultDraftIntel.computeVorp(pool, { teams: 12, isSuperflex: true });

  // In Superflex, QB replacement is deeper (~QB22 vs ~QB13), so QB1 VORP must be higher in SF
  assert.ok(vsf.byPlayer['QB 1'].vorp > v1qb.byPlayer['QB 1'].vorp,
    `SF QB1 VORP (${vsf.byPlayer['QB 1'].vorp}) should exceed 1QB (${v1qb.byPlayer['QB 1'].vorp})`);
  assert.ok(v1qb.byPlayer['RB 1'].vorp > 0);
  assert.ok(v1qb.byPlayer['WR 1'].vorp > 0);
});

test('VaultDraftIntel.classifyBuild matches canonical Redraft Strategy rules', () => {
  assert.equal(VaultDraftIntel.classifyBuild([]).arch, 'Undetermined');

  const robust = VaultDraftIntel.classifyBuild([
    { round: 1, pos: 'RB' }, { round: 2, pos: 'RB' }, { round: 3, pos: 'WR' },
    { round: 4, pos: 'RB' }, { round: 5, pos: 'WR' }
  ]);
  assert.equal(robust.arch, 'Robust RB');

  const zero = VaultDraftIntel.classifyBuild([
    { round: 1, pos: 'WR' }, { round: 2, pos: 'WR' }, { round: 3, pos: 'WR' },
    { round: 4, pos: 'QB' }, { round: 5, pos: 'TE' }
  ]);
  assert.equal(zero.arch, 'Zero RB');
  assert.ok(zero.overlays.includes('Early QB'));

  const hero = VaultDraftIntel.classifyBuild([
    { round: 1, pos: 'RB' }, { round: 2, pos: 'WR' }, { round: 3, pos: 'WR' },
    { round: 4, pos: 'TE' }, { round: 5, pos: 'QB' }
  ]);
  assert.equal(hero.arch, 'Hero RB');
  assert.ok(hero.overlays.includes('Early TE'));

  const wrHeavy = VaultDraftIntel.classifyBuild([
    { round: 1, pos: 'RB' }, { round: 2, pos: 'WR' }, { round: 3, pos: 'WR' },
    { round: 4, pos: 'WR' }, { round: 5, pos: 'RB' }
  ]);
  assert.equal(wrHeavy.arch, 'WR Heavy');

  const balanced = VaultDraftIntel.classifyBuild([
    { round: 1, pos: 'RB' }, { round: 2, pos: 'WR' }, { round: 3, pos: 'RB' },
    { round: 4, pos: 'WR' }, { round: 5, pos: 'TE' }
  ]);
  assert.equal(balanced.arch, 'Balanced');
});

test('VaultDraftIntel.buildDraftOrder supports Snake, 3rd Round Reversal, and Linear accurately', () => {
  const snake = VaultDraftIntel.buildDraftOrder(4, 3, 'snake');
  assert.deepEqual(snake.map(x => x.teamIdx), [0, 1, 2, 3, 3, 2, 1, 0, 0, 1, 2, 3]);

  const rr3 = VaultDraftIntel.buildDraftOrder(4, 4, '3rr');
  // R1: 0,1,2,3 | R2: 3,2,1,0 | R3: 3,2,1,0 | R4: 0,1,2,3
  assert.deepEqual(rr3.map(x => x.teamIdx), [0, 1, 2, 3, 3, 2, 1, 0, 3, 2, 1, 0, 0, 1, 2, 3]);

  const linear = VaultDraftIntel.buildDraftOrder(4, 3, 'linear');
  assert.deepEqual(linear.map(x => x.teamIdx), [0, 1, 2, 3, 0, 1, 2, 3, 0, 1, 2, 3]);
});

test('Full 12-team 15-round mock draft simulation completes with zero duplicates and valid rosters', () => {
  const raw = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/adp_ppr_12team.json'), 'utf8'));
  const sl = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/adp_sleeper_redraft_1qb.json'), 'utf8'));
  const seen = new Set();
  const pool = [];
  for (const p of [...raw.players, ...sl.players]) {
    if (!p || !/^(QB|RB|WR|TE)$/.test(p.pos || '')) continue;
    const id = VaultDraftIntel.normName(p.name);
    if (seen.has(id)) continue;
    seen.add(id);
    pool.push({
      id,
      name: p.name,
      pos: p.pos,
      team: p.team || 'FA',
      adp: Number(p.adp) || pool.length + 1,
      value: Number(p.value) || Number(p.redraftValue) || Math.max(100, 9000 - pool.length * 35),
      stdev: Number(p.stdev || p.adpStdev) || 4
    });
  }
  pool.sort((a, b) => a.adp - b.adp);
  assert.ok(pool.length >= 180, `pool should have >=180 players, got ${pool.length}`);

  // Deterministic PRNG (LCG)
  let seed = 42;
  const rng = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };

  const order = VaultDraftIntel.buildDraftOrder(12, 15, 'snake');
  const draftedIds = new Set();
  const picks = [];
  const byTeam = Array.from({ length: 12 }, () => []);

  for (const slot of order) {
    const avail = pool.filter(p => !draftedIds.has(p.id));
    const chosen = VaultDraftIntel.pickAiPlayer(avail, byTeam[slot.teamIdx], slot.overall, {
      teams: 12, rounds: 15, isSuperflex: false, isRookie: false, rng
    });
    assert.ok(chosen, `AI must pick a player at overall ${slot.overall}`);
    assert.ok(!draftedIds.has(chosen.id), `Duplicate player drafted: ${chosen.name}`);
    draftedIds.add(chosen.id);
    const pk = { ...slot, ...chosen };
    picks.push(pk);
    byTeam[slot.teamIdx].push(pk);
  }

  assert.equal(picks.length, 180);
  // Every team in 1QB 15-round draft should have at least 1 QB, 1 TE, 2 RB, 2 WR, and <=3 QBs
  for (let t = 0; t < 12; t++) {
    const r = byTeam[t];
    assert.equal(r.length, 15);
    const qbs = r.filter(p => p.pos === 'QB').length;
    const rbs = r.filter(p => p.pos === 'RB').length;
    const wrs = r.filter(p => p.pos === 'WR').length;
    const tes = r.filter(p => p.pos === 'TE').length;
    assert.ok(qbs >= 1 && qbs <= 3, `Team ${t+1} drafted ${qbs} QBs`);
    assert.ok(tes >= 1 && tes <= 3, `Team ${t+1} drafted ${tes} TEs`);
    assert.ok(rbs >= 2, `Team ${t+1} drafted only ${rbs} RBs`);
    assert.ok(wrs >= 2, `Team ${t+1} drafted only ${wrs} WRs`);
  }

  // Grade team 0
  const grade = VaultDraftIntel.gradeMockRoster(byTeam[0], picks, { teams: 12, isSuperflex: false });
  assert.ok(grade.score >= 42 && grade.score <= 99);
  assert.ok(grade.letter && grade.letter !== '—');
  assert.ok(grade.bestValue && grade.biggestReach);
  assert.equal(grade.lineup.slots.length, 8);
});

test('Draft Room, Board, My Rankings & Mock Draft wiring regressions in index.html & sidebar', () => {
  // 1. Apostrophe escaping bug fixed (zero single-backslash replace(/'/g,"\'") left)
  assert.ok(!indexHtml.includes(`replace(/'/g,"\\'")`) === false || !indexHtml.includes(`replace(/'/g,"\'")`));
  assert.equal(indexHtml.includes(`p.name.replace(/'/g,"\'")`), false, 'Unescaped apostrophe bug must be fixed');

  // 2. ESPN live drafts visible in ldShowBoard & ldInitPage
  assert.match(indexHtml, /function ldShowBoard\(\)[\s\S]{0,220}sleeperDraftId \|\| espnDraftLid/);
  assert.match(indexHtml, /function ldInitPage\(\)[\s\S]{0,160}sleeperDraftId \|\| espnDraftLid/);

  // 3. Suffixed players do not duplicate draftState entries
  assert.match(indexHtml, /pickData\.rawName\s*=\s*fullName/);
  assert.match(indexHtml, /if\(v && v\.rawName\)\s*_normDraftCache\[normName\(v\.rawName\)\]=v/);

  // 4. Intel bar re-enabled (not shelved) and includes Strategy overlay
  assert.equal(indexHtml.includes('const INTEL_SHELVED = true'), false, 'Intel bar should be enabled');
  assert.match(indexHtml, /VaultDraftIntel\.classifyBuild/);

  // 5. MyRankings Light-mode tooltip fix & local JSON fallback
  assert.equal(indexHtml.includes('#P .mr-tip{display:none;position:absolute;top:30px;left:0;z-index:50;width:420px;max-width:78vw;background:#0e1730'), false);
  assert.match(indexHtml, /adp_halfppr_12team\.json/);

  // 6. Mock Draft simulator mounted and wired in index.html + football-sidebar.js
  assert.ok(indexHtml.includes('id="dv-mock-view"'));
  assert.ok(indexHtml.includes('window.dvShowMock'));
  assert.ok(indexHtml.includes('/vault-mock-draft.js'));
  assert.ok(indexHtml.includes('data-go="mock-draft"'));
  assert.ok(sidebarJs.includes("id:'mock',label:'Mock Draft'"));
  assert.equal(VaultMockDraft.FORMATS.length, 7);
});

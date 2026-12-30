import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const SeasonSim = require(path.join(ROOT, 'vault-season-sim.js'));
const indexHtml = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');

test('6-team playoff bracket gives #1 and #2 Round-1 BYEs and re-seeds Semifinals accurately', () => {
  // Deterministic sampler where higher mean always wins -> seed 1..6 means 120, 115, 110, 105, 100, 95
  const teamMap = {
    1: { rosterId: 1, name: 'Seed 1', mean: 120, sigma: 0 },
    2: { rosterId: 2, name: 'Seed 2', mean: 115, sigma: 0 },
    3: { rosterId: 3, name: 'Seed 3', mean: 110, sigma: 0 },
    4: { rosterId: 4, name: 'Seed 4', mean: 105, sigma: 0 },
    5: { rosterId: 5, name: 'Seed 5', mean: 100, sigma: 0 },
    6: { rosterId: 6, name: 'Seed 6', mean: 95, sigma: 0 }
  };
  const seeds = [1, 2, 3, 4, 5, 6].map(s => ({ rid: s, seed: s }));
  const sample = (m) => m;
  const br = SeasonSim.simulatePlayoffBracket(seeds, teamMap, sample, 1);

  assert.deepEqual(br.byeRids, [1, 2], '#1 and #2 must receive Round-1 BYEs in a 6-team bracket');
  assert.deepEqual(br.finalsRids, [1, 2], '#1 and #2 must meet in Finals when favorites win');
  assert.equal(br.champRid, 1);
  // Seed 1 only plays 2 games (Semifinal vs #4, Final vs #2), NOT 3!
  assert.deepEqual(br.beatenByMe, ['Seed 4', 'Seed 2']);

  // Verify upset re-seeding: if #6 upsets #3 (give #6 mean 112), #1 must face #6 in Semis (NOT #4!)
  const upsetMap = { ...teamMap, 6: { rosterId: 6, name: 'Seed 6', mean: 112, sigma: 0 } };
  const brUpset = SeasonSim.simulatePlayoffBracket(seeds, upsetMap, sample, 1);
  assert.deepEqual(brUpset.byeRids, [1, 2]);
  assert.deepEqual(brUpset.beatenByMe, ['Seed 6', 'Seed 2'], 'Semifinals must re-seed so #1 faces lowest remaining seed (#6)');
});

test('6-team bracket Monte Carlo: equal-strength #1/#2 seeds win significantly more titles than #5/#6 seeds', () => {
  // All 6 playoff teams have IDENTICAL strength (mean 100, sigma 15);
  // #1 and #2 only need 2 wins vs 3 wins for #3-#6 -> expected champ rate ~25% for #1/#2 vs ~12.5% for #3-#6!
  const teamMap = {};
  for (let i = 1; i <= 6; i++) teamMap[i] = { rosterId: i, name: `T${i}`, mean: 100, sigma: 15 };
  const seeds = [1, 2, 3, 4, 5, 6].map(s => ({ rid: s, seed: s }));
  const rng = SeasonSim.makeRng(999);
  const sample = (m, s) => SeasonSim.sampleNormal(m, s, rng);
  const wins = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0 };
  const N = 4000;
  for (let i = 0; i < N; i++) {
    const br = SeasonSim.simulatePlayoffBracket(seeds, teamMap, sample, null);
    wins[br.champRid]++;
  }
  const top2Avg = (wins[1] + wins[2]) / (2 * N);
  const bot2Avg = (wins[5] + wins[6]) / (2 * N);
  assert.ok(top2Avg > 0.21 && top2Avg < 0.29, `Expected #1/#2 ~25% each, got ${(top2Avg * 100).toFixed(1)}%`);
  assert.ok(bot2Avg > 0.09 && bot2Avg < 0.16, `Expected #5/#6 ~12.5% each, got ${(bot2Avg * 100).toFixed(1)}%`);
  assert.ok(top2Avg > bot2Avg * 1.5, 'Top-2 BYE seeds must hold huge title advantage over #5/#6');
});

test('4-team and 8-team playoff brackets pair high-vs-low with zero BYEs', () => {
  const teamMap = {};
  for (let i = 1; i <= 8; i++) teamMap[i] = { rosterId: i, name: `Seed ${i}`, mean: 130 - i * 5, sigma: 0 };
  const sample = (m) => m;

  const br4 = SeasonSim.simulatePlayoffBracket([1, 2, 3, 4].map(s => ({ rid: s, seed: s })), teamMap, sample, 1);
  assert.deepEqual(br4.byeRids, []);
  assert.deepEqual(br4.finalsRids, [1, 2]);
  assert.deepEqual(br4.beatenByMe, ['Seed 4', 'Seed 2']);

  const br8 = SeasonSim.simulatePlayoffBracket([1, 2, 3, 4, 5, 6, 7, 8].map(s => ({ rid: s, seed: s })), teamMap, sample, 1);
  assert.deepEqual(br8.byeRids, []);
  assert.deepEqual(br8.finalsRids, [1, 2]);
  assert.deepEqual(br8.beatenByMe, ['Seed 8', 'Seed 4', 'Seed 2']);
});

test('detectCompletedWeek distinguishes preseason (0 scored pts), midseason, and postseason accurately', () => {
  // Preseason: Week 1 exists in matchups with 0 points, last_scored_leg = 1
  const pre = SeasonSim.detectCompletedWeek({ 1: { 1: 0, 2: 0 }, 2: { 1: 0, 2: 0 } }, 1, 14);
  assert.equal(pre.completedWeek, 0);
  assert.equal(pre.isPreseason, true);
  assert.equal(pre.isPostseason, false);

  // Midseason: Weeks 1-7 have points, Week 8 has 0
  const midScores = {};
  for (let w = 1; w <= 7; w++) midScores[w] = { 1: 112.4, 2: 98.1 };
  midScores[8] = { 1: 0, 2: 0 };
  const mid = SeasonSim.detectCompletedWeek(midScores, 7, 14);
  assert.equal(mid.completedWeek, 7);
  assert.equal(mid.isPreseason, false);
  assert.equal(mid.isPostseason, false);

  // Postseason: Week 17 (lastScoredLeg=17) with 14-week regular season
  const postScores = {};
  for (let w = 1; w <= 14; w++) postScores[w] = { 1: 110, 2: 102 };
  const post = SeasonSim.detectCompletedWeek(postScores, 17, 14);
  assert.equal(post.completedWeek, 14);
  assert.equal(post.displayWeek, 14);
  assert.equal(post.isPostseason, true);
});

test('generateRoundRobinSchedule produces valid balanced head-to-head weeks for even and odd leagues', () => {
  const sched12 = SeasonSim.generateRoundRobinSchedule([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], 14);
  assert.equal(sched12.length, 14);
  for (const wk of sched12) {
    assert.equal(wk.pairs.length, 6);
    const seen = new Set(wk.pairs.flat());
    assert.equal(seen.size, 12, `Week ${wk.week} must include every team exactly once`);
  }
});

test('evaluateTwoWayTrade shifts BOTH teams accurately and respects Superflex starter slots', () => {
  const teams = [];
  for (let i = 1; i <= 12; i++) {
    teams.push({ rosterId: i, name: `Team ${i}`, wins: 4, losses: 4, pf: 850, mean: 105, sigma: 15 });
  }
  const schedule = SeasonSim.generateRoundRobinSchedule(teams.map(t => t.rosterId), 14)
    .map(wk => ({ ...wk, played: wk.week <= 8 }));

  // My team has weak QB2 in Superflex, deep WR bench; Opponent has elite QB3 on bench and weak WR2
  const myPlayers = [
    { name: 'QB A', pos: 'QB', val: 7500 }, { name: 'QB Weak', pos: 'QB', val: 1200 },
    { name: 'RB 1', pos: 'RB', val: 6500 }, { name: 'RB 2', pos: 'RB', val: 5200 },
    { name: 'WR 1', pos: 'WR', val: 7000 }, { name: 'WR 2', pos: 'WR', val: 5800 },
    { name: 'WR 3', pos: 'WR', val: 5000 }, { name: 'WR Bench', pos: 'WR', val: 4800 },
    { name: 'TE 1', pos: 'TE', val: 4500 }
  ];
  const oppPlayers = [
    { name: 'Opp QB1', pos: 'QB', val: 8000 }, { name: 'Opp QB2', pos: 'QB', val: 7200 },
    { name: 'Opp QB3', pos: 'QB', val: 5600 },
    { name: 'Opp RB1', pos: 'RB', val: 6000 }, { name: 'Opp RB2', pos: 'RB', val: 5000 },
    { name: 'Opp WR1', pos: 'WR', val: 6200 }, { name: 'Opp WR2', pos: 'WR', val: 2100 },
    { name: 'Opp TE1', pos: 'TE', val: 4000 }
  ];

  // Trade WR Bench (4800) for Opp QB3 (5600) in Superflex -> BOTH teams upgrade their starting lineup!
  const sfSlots = ['QB', 'RB', 'RB', 'WR', 'WR', 'TE', 'FLEX', 'SUPER_FLEX'];
  const res = SeasonSim.evaluateTwoWayTrade(
    teams, schedule, myPlayers, oppPlayers,
    [{ name: 'WR Bench', pos: 'WR', val: 4800 }],
    [{ name: 'Opp QB3', pos: 'QB', val: 5600 }],
    { myRosterId: 1, oppRosterId: 2, rosterPositions: sfSlots, simN: 600, seed: 42, playoffTeams: 6 }
  );

  assert.ok(res.myStarterDelta > 0, `Expected positive myStarterDelta, got ${res.myStarterDelta}`);
  assert.ok(res.oppStarterDelta > 0, `Expected win-win positive oppStarterDelta, got ${res.oppStarterDelta}`);
  assert.ok(res.myShift > 0 && res.oppShift > 0);
  assert.ok(res.playoffDelta >= 0);
});

test('buildMockDraftContext builds runnable 12-team season simulation from Mock Draft payload', () => {
  const payload = {
    createdAt: 1700000000000,
    format: 'ppr',
    formatLabel: 'Redraft PPR',
    scoring: 'ppr',
    isSuperflex: false,
    teamsCount: 12,
    myTeamIdx: 3,
    teams: Array.from({ length: 12 }, (_, idx) => ({
      teamIdx: idx,
      name: idx === 3 ? 'Your Team (Mock)' : `Team ${idx + 1}`,
      isUser: idx === 3,
      roster: [
        { name: `QB_${idx}`, pos: 'QB', value: 5000 + (idx === 3 ? 2500 : idx * 100) },
        { name: `RB1_${idx}`, pos: 'RB', value: 6500 + (idx === 3 ? 2500 : idx * 100) },
        { name: `RB2_${idx}`, pos: 'RB', value: 5200 + (idx === 3 ? 1500 : idx * 80) },
        { name: `WR1_${idx}`, pos: 'WR', value: 6800 + (idx === 3 ? 2200 : idx * 90) },
        { name: `WR2_${idx}`, pos: 'WR', value: 5500 + (idx === 3 ? 1500 : idx * 80) },
        { name: `TE_${idx}`, pos: 'TE', value: 4200 + (idx === 3 ? 1800 : idx * 60) },
        { name: `FLX1_${idx}`, pos: 'WR', value: 4800 },
        { name: `FLX2_${idx}`, pos: 'RB', value: 4400 }
      ]
    }))
  };
  const ctx = SeasonSim.buildMockDraftContext(payload, { floor: 92, ceil: 118 });
  assert.equal(ctx.teams.length, 12);
  assert.equal(ctx.schedule.length, 14);
  assert.equal(ctx.playoffTeams, 6);
  assert.equal(ctx.myRosterId, 4);

  const sim = SeasonSim.runMonteCarlo(ctx.teams, ctx.schedule, {
    n: 800, playoffTeams: ctx.playoffTeams, myRosterId: ctx.myRosterId, seed: 77
  });
  const mine = sim[4];
  assert.ok(mine.playoffPct >= 75, `Strongest mock team should have high playoff %, got ${mine.playoffPct}%`);
  assert.ok(mine.byePct >= 30, `Strongest mock team should have high BYE %, got ${mine.byePct}%`);
  assert.ok(mine.finalsPct >= mine.champPct);
});

test('Season Sim PR 4 wiring regressions in index.html', () => {
  assert.ok(indexHtml.includes('/vault-season-sim.js'));
  assert.ok(indexHtml.includes('VaultSeasonSim.runMonteCarlo'));
  assert.ok(indexHtml.includes('VaultSeasonSim.evaluateTwoWayTrade'));
  assert.ok(indexHtml.includes('VaultSeasonSim.buildMockDraftContext'));
  assert.ok(indexHtml.includes("plat === 'espn'"));
  assert.ok(indexHtml.includes("plat === 'yahoo'"));
  assert.ok(indexHtml.includes('data-share='));
  assert.equal(indexHtml.includes('onclick="ssRun(_ssSourceMode)"'), false, 'Must not reference closure-private _ssSourceMode in inline onclick');
});

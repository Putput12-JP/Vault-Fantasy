/* Vault Football — Shared Draft Intelligence Engine & Built-In Mock Draft Simulator
 * Exports window.VaultDraftIntel & window.VaultMockDraft in browser, and module.exports in Node.
 * Zero mutation of live Sleeper/ESPN draftState; loads player pools directly from local data/adp_*.json.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    var api = factory();
    root.VaultDraftIntel = api.VaultDraftIntel;
    root.VaultMockDraft = api.VaultMockDraft;
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* ════════════════════════════════════════════════════════════════════════
     1. SHARED DRAFT INTELLIGENCE ENGINE (VaultDraftIntel)
     ════════════════════════════════════════════════════════════════════════ */

  function normName(s) {
    return String(s || '')
      .toLowerCase()
      .replace(/['’.`]/g, '')
      .replace(/\b(jr|sr|ii|iii|iv|v)\b/g, '')
      .replace(/[^a-z0-9]/g, '');
  }

  function escHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function pickLabel(overall, teams) {
    var n = Math.max(1, Number(teams) || 12);
    var ov = Math.max(1, Math.round(Number(overall) || 1));
    var rd = Math.floor((ov - 1) / n) + 1;
    var pk = ((ov - 1) % n) + 1;
    return rd + '.' + String(pk).padStart(2, '0');
  }

  /* Abramowitz & Stegun 7.1.26 standard normal CDF (max error < 7.5e-8) */
  function normalCdf(z) {
    if (!isFinite(z)) return z > 0 ? 1 : 0;
    var sign = z < 0 ? -1 : 1;
    var x = Math.abs(z) / Math.SQRT2;
    var t = 1 / (1 + 0.3275911 * x);
    var a1 = 0.254829592, a2 = -0.284496736, a3 = 1.421413741;
    var a4 = -1.453152027, a5 = 1.061405429;
    var erf = 1 - (((((a5 * t + a4) * t + a3) * t + a2) * t + a1) * t) * Math.exp(-x * x);
    return 0.5 * (1 + sign * erf);
  }

  /**
   * Probability (0–100) that a player with given ADP & pick stdev survives to targetPick.
   * When targetPick <= currentPick (i.e. you're on the clock right now), returns 100.
   */
  function survivalProb(adp, targetPick, stdev, currentPick) {
    var a = Number(adp);
    var tgt = Number(targetPick);
    if (!isFinite(a) || a <= 0 || !isFinite(tgt) || tgt <= 0) {
      return { pct: null, band: 'none', sigma: null };
    }
    var cur = Number(currentPick) || 0;
    if (cur > 0 && tgt <= cur) {
      return { pct: 100, band: 'safe', sigma: 0 };
    }
    // Real Sleeper stdev can be inflated by extreme outliers (hi=1, lo=223); clamp to realistic draft spread
    var defaultSigma = Math.max(2.2, a * 0.13);
    var rawSigma = Number(stdev);
    var sigma = (isFinite(rawSigma) && rawSigma > 0)
      ? Math.max(2.0, Math.min(rawSigma, Math.max(8, a * 0.28)))
      : defaultSigma;
    // Conditional survival given player is still on the board at currentPick:
    // P(X >= tgt | X >= cur) = (1 - Phi((tgt - a)/sigma)) / (1 - Phi((cur - a)/sigma))
    var pAtTgt = 1 - normalCdf((tgt - a) / sigma);
    var pCond = pAtTgt;
    if (cur > 1) {
      var pAtCur = 1 - normalCdf((cur - a) / sigma);
      if (pAtCur > 0.02) {
        pCond = Math.min(1, pAtTgt / pAtCur);
      }
    }
    var pct = Math.max(1, Math.min(99, Math.round(pCond * 100)));
    var band = pct >= 70 ? 'safe' : pct >= 35 ? 'tossup' : pct >= 15 ? 'risk' : 'gone';
    return { pct: pct, band: band, sigma: Math.round(sigma * 10) / 10 };
  }

  /**
   * Compute dynamic positional replacement-level VORP across a player pool.
   * Each player needs { name, pos, value } (or { adp } fallback if value is missing).
   */
  function computeVorp(players, opts) {
    opts = opts || {};
    var teams = Number(opts.teams) || 12;
    var sf = !!opts.isSuperflex;
    var replIndex = {
      QB: Math.max(8, Math.round(teams * (sf ? 1.85 : 1.05))),
      RB: Math.max(16, Math.round(teams * 2.45)),
      WR: Math.max(18, Math.round(teams * 2.65)),
      TE: Math.max(8, Math.round(teams * 1.05))
    };
    var byPos = { QB: [], RB: [], WR: [], TE: [] };
    (players || []).forEach(function (p) {
      if (!p || !byPos[p.pos]) return;
      var v = Number(p.value);
      if (!isFinite(v) || v <= 0) {
        var a = Number(p.adp) || 200;
        v = Math.round(9500 * Math.pow(0.972, Math.max(0, a - 1)));
      }
      byPos[p.pos].push({ name: p.name, key: normName(p.name), pos: p.pos, val: v });
    });
    var replacement = {};
    var out = {};
    ['QB', 'RB', 'WR', 'TE'].forEach(function (pos) {
      var arr = byPos[pos].sort(function (a, b) { return b.val - a.val; });
      var idx = Math.min(arr.length - 1, Math.max(0, replIndex[pos] - 1));
      var rVal = arr.length ? arr[idx].val : 0;
      replacement[pos] = rVal;
      arr.forEach(function (item, i) {
        var vorp = Math.round(item.val - rVal);
        var entry = { vorp: vorp, value: item.val, replacement: rVal, posRank: i + 1 };
        out[item.key] = entry;
        out[item.name] = entry;
      });
    });
    return { byPlayer: out, replacement: replacement, replIndex: replIndex };
  }

  /**
   * Compute positional scarcity, tier-1/starter availability, dropoff cliff, and recent run count.
   */
  function computeScarcity(available, drafted, opts) {
    opts = opts || {};
    var teams = Number(opts.teams) || 12;
    var sf = !!opts.isSuperflex;
    var starterPool = {
      QB: Math.max(6, Math.round(teams * (sf ? 2.0 : 1.15))),
      RB: Math.max(14, Math.round(teams * 2.5)),
      WR: Math.max(16, Math.round(teams * 2.75)),
      TE: Math.max(6, Math.round(teams * 1.15))
    };
    var recent = { QB: 0, RB: 0, WR: 0, TE: 0 };
    var sortedDrafted = (drafted || []).slice().sort(function (a, b) {
      return (b.overall || b.pickNo || 0) - (a.overall || a.pickNo || 0);
    });
    sortedDrafted.slice(0, 6).forEach(function (pk) {
      if (pk && recent[pk.pos] !== undefined) recent[pk.pos]++;
    });

    var vorpRes = computeVorp((available || []).concat(drafted || []), opts);
    var availByPos = { QB: [], RB: [], WR: [], TE: [] };
    var draftedByPos = { QB: 0, RB: 0, WR: 0, TE: 0 };

    (available || []).forEach(function (p) {
      if (!p || !availByPos[p.pos]) return;
      var vi = vorpRes.byPlayer[normName(p.name)] || { vorp: 0, value: p.value || 0, posRank: 99 };
      availByPos[p.pos].push({
        name: p.name, pos: p.pos, adp: p.adp || 999,
        vorp: vi.vorp, value: vi.value, posRank: vi.posRank
      });
    });
    (drafted || []).forEach(function (p) {
      if (p && draftedByPos[p.pos] !== undefined) {
        var vi = vorpRes.byPlayer[normName(p.name)];
        if (!vi || vi.posRank <= starterPool[p.pos]) draftedByPos[p.pos]++;
      }
    });

    return ['QB', 'RB', 'WR', 'TE'].map(function (pos) {
      var list = availByPos[pos].sort(function (a, b) { return b.value - a.value; });
      var starterAvail = list.filter(function (x) { return x.posRank <= starterPool[pos]; });
      var total = starterPool[pos];
      var left = starterAvail.length;
      var gone = Math.min(total, Math.max(0, total - left));
      var pctGone = total ? Math.round((gone / total) * 100) : 0;
      var top1 = list[0] || null;
      var top4 = list[Math.min(3, list.length - 1)] || null;
      var cliff = (top1 && top4 && top1.value > 0)
        ? Math.round(((top1.value - top4.value) / top1.value) * 100)
        : 0;
      return {
        pos: pos,
        left: left,
        total: total,
        pctGone: pctGone,
        recent: recent[pos],
        isRun: recent[pos] >= 3 && left > 0,
        bestPlayer: top1 ? top1.name : null,
        bestVorp: top1 ? top1.vorp : 0,
        cliffPct: cliff
      };
    });
  }

  /**
   * Canonical Redraft Strategy archetype classifier (mirrors index.html classifyJS exactly).
   * picksByRound: { 1: ['RB'], 2: ['WR'], ... } OR array of { round, pos }
   */
  function classifyBuild(input) {
    var pbr = {};
    if (Array.isArray(input)) {
      input.forEach(function (pk) {
        if (!pk || !pk.pos) return;
        var r = Number(pk.round) || 1;
        if (!pbr[r]) pbr[r] = [];
        pbr[r].push(pk.pos);
      });
    } else if (input && typeof input === 'object') {
      pbr = input;
    }

    var countRange = function (pos, a, b) {
      var n = 0;
      for (var r = a; r <= b; r++) {
        (pbr[r] || []).forEach(function (p) { if (p === pos) n++; });
      }
      return n;
    };
    var firstRoundOf = function (pos) {
      var rounds = Object.keys(pbr).map(Number).sort(function (a, b) { return a - b; });
      for (var i = 0; i < rounds.length; i++) {
        if ((pbr[rounds[i]] || []).indexOf(pos) >= 0) return rounds[i];
      }
      return null;
    };

    var rb5 = countRange('RB', 1, 5);
    var wr5 = countRange('WR', 1, 5);
    var qb5 = countRange('QB', 1, 5);
    var te5 = countRange('TE', 1, 5);
    var earlyPicks = rb5 + wr5 + qb5 + te5;

    var arch = 'Balanced';
    if (earlyPicks === 0) {
      arch = 'Undetermined';
    } else if (rb5 >= 3) {
      arch = 'Robust RB';
    } else if (rb5 === 0) {
      arch = 'Zero RB';
    } else if (wr5 >= 3) {
      arch = 'WR Heavy';
    } else {
      arch = rb5 === 1 ? 'Hero RB' : 'Balanced';
    }

    var overlays = [];
    var qbR = firstRoundOf('QB');
    var teR = firstRoundOf('TE');
    if (qbR !== null && qbR <= 4) overlays.push('Early QB');
    else if (qbR !== null && qbR >= 9) overlays.push('Late QB');
    if (teR !== null && teR <= 4) overlays.push('Early TE');
    else if (teR !== null && teR >= 9) overlays.push('Late TE');

    return {
      arch: arch,
      overlays: overlays,
      earlyPicks: earlyPicks,
      locked: earlyPicks >= 5,
      countsR1to5: { QB: qb5, RB: rb5, WR: wr5, TE: te5 }
    };
  }

  /**
   * Generate exact pick order for Snake, 3rd Round Reversal (3RR), or Linear drafts.
   */
  function buildDraftOrder(teams, rounds, orderType) {
    var n = Math.max(2, Number(teams) || 12);
    var rds = Math.max(1, Number(rounds) || 15);
    var mode = orderType || 'snake';
    var order = [];
    var overall = 1;
    for (var r = 1; r <= rds; r++) {
      var reversed = false;
      if (mode === 'snake') {
        reversed = (r % 2 === 0);
      } else if (mode === '3rr') {
        // R1 forward, R2 reversed, R3 reversed, R4 forward, R5 reversed, ...
        reversed = r === 2 || (r >= 3 && r % 2 === 1);
      } else {
        reversed = false; // linear
      }
      for (var p = 1; p <= n; p++) {
        var teamIdx = reversed ? (n - p) : (p - 1);
        order.push({
          overall: overall,
          round: r,
          pickInRound: p,
          slot: teamIdx + 1,
          teamIdx: teamIdx,
          label: r + '.' + String(p).padStart(2, '0')
        });
        overall++;
      }
    }
    return order;
  }

  /**
   * Deterministic or Math.random Gaussian sample via Box-Muller transform.
   */
  function randNormal(rng) {
    var fn = typeof rng === 'function' ? rng : Math.random;
    var u1 = Math.max(1e-7, fn());
    var u2 = fn();
    return Math.sqrt(-2.0 * Math.log(u1)) * Math.cos(2.0 * Math.PI * u2);
  }

  /**
   * Realistic AI opponent picker using ADP proximity + Gaussian variance + roster need & caps.
   */
  function pickAiPlayer(available, teamRoster, pickOverall, opts) {
    if (!available || !available.length) return null;
    opts = opts || {};
    var teams = Number(opts.teams) || 12;
    var rounds = Number(opts.rounds) || 15;
    var isSuperflex = !!opts.isSuperflex;
    var isRookie = !!opts.isRookie;
    var rng = typeof opts.rng === 'function' ? opts.rng : Math.random;
    var round = Math.floor((Math.max(1, pickOverall) - 1) / teams) + 1;

    var counts = { QB: 0, RB: 0, WR: 0, TE: 0 };
    (teamRoster || []).forEach(function (p) {
      if (p && counts[p.pos] !== undefined) counts[p.pos]++;
    });

    // Hard/soft roster limits so AI teams draft realistic lineups
    var maxPos = isRookie
      ? { QB: 3, RB: 4, WR: 4, TE: 3 }
      : {
          QB: isSuperflex ? 3 : 2,
          RB: Math.max(5, Math.ceil(rounds * 0.42)),
          WR: Math.max(6, Math.ceil(rounds * 0.46)),
          TE: 2
        };

    // Consider top 24 available candidates by ADP/rank for speed and realism
    var pool = available.slice(0, Math.min(28, available.length));
    var bestPlayer = pool[0];
    var bestScore = Infinity; // lower effective pick score = more desirable

    for (var i = 0; i < pool.length; i++) {
      var p = pool[i];
      var baseAdp = Number(p.adp) || (pickOverall + i);
      var rawSigma = Number(p.stdev);
      var sigma = (isFinite(rawSigma) && rawSigma > 0)
        ? Math.max(1.5, Math.min(rawSigma * 0.45, 7.5))
        : Math.max(1.6, Math.min(baseAdp * 0.08, 6.5));

      var noise = randNormal(rng) * sigma;
      var adj = 0;

      if (!isRookie) {
        var pos = p.pos;
        var cnt = counts[pos] || 0;
        // Strong penalty for hoarding past soft cap
        if (cnt >= (maxPos[pos] || 6)) {
          adj += 45 + (cnt - maxPos[pos]) * 25;
        }
        // 1QB league: rarely take a 2nd QB before round 10
        if (!isSuperflex && pos === 'QB' && cnt >= 1 && round <= 10) {
          adj += 32;
        }
        // Superflex: urgency if 0 QBs by round 4 or <2 QBs by round 8
        if (isSuperflex && pos === 'QB') {
          if (cnt === 0 && round >= 3) adj -= 10;
          else if (cnt === 1 && round >= 6) adj -= 7;
        }
        // 1QB: urgency if 0 QBs by round 9
        if (!isSuperflex && pos === 'QB' && cnt === 0 && round >= 9) {
          adj -= 12;
        }
        // TE: rarely take 2nd TE before round 11; urgency if 0 TEs by round 9
        if (pos === 'TE') {
          if (cnt >= 1 && round <= 11) adj += 26;
          if (cnt === 0 && round >= 9) adj -= 11;
        }
        // RB / WR core starters balance
        if (pos === 'RB') {
          if (cnt === 0 && round >= 4) adj -= 9;
          else if (cnt === 1 && round >= 6) adj -= 5;
        }
        if (pos === 'WR') {
          if (cnt === 0 && round >= 4) adj -= 9;
          else if (cnt === 1 && round >= 6) adj -= 5;
        }
        // Final 2 rounds: ensure at least 1 QB & 1 TE if missing
        if (round >= rounds - 1) {
          if (pos === 'QB' && cnt === 0) adj -= 28;
          if (pos === 'TE' && cnt === 0) adj -= 24;
        }
      }

      var eff = baseAdp + noise + adj;
      if (eff < bestScore) {
        bestScore = eff;
        bestPlayer = p;
      }
    }
    return bestPlayer;
  }

  /**
   * Build optimal starting lineup for a drafted roster.
   */
  function buildStartingLineup(roster, opts) {
    opts = opts || {};
    var sf = !!opts.isSuperflex;
    var pool = (roster || []).slice().sort(function (a, b) {
      return (Number(b.value) || 0) - (Number(a.value) || 0);
    });
    var used = new Set();
    var take = function (allowed) {
      for (var i = 0; i < pool.length; i++) {
        var p = pool[i];
        if (!used.has(i) && allowed.indexOf(p.pos) >= 0) {
          used.add(i);
          return p;
        }
      }
      return null;
    };
    var slots = [
      { slot: 'QB', player: take(['QB']) },
      { slot: 'RB1', player: take(['RB']) },
      { slot: 'RB2', player: take(['RB']) },
      { slot: 'WR1', player: take(['WR']) },
      { slot: 'WR2', player: take(['WR']) },
      { slot: 'TE', player: take(['TE']) },
      { slot: 'FLEX', player: take(['RB', 'WR', 'TE']) },
      { slot: sf ? 'SFLEX' : 'FLEX2', player: take(sf ? ['QB', 'RB', 'WR', 'TE'] : ['RB', 'WR', 'TE']) }
    ];
    var bench = pool.filter(function (_, i) { return !used.has(i); });
    var starterVal = slots.reduce(function (s, x) { return s + (x.player ? (Number(x.player.value) || 0) : 0); }, 0);
    var totalVal = pool.reduce(function (s, p) { return s + (Number(p.value) || 0); }, 0);
    return { slots: slots, bench: bench, starterVal: starterVal, totalVal: totalVal };
  }

  function scoreToLetter(score) {
    if (score >= 95) return { letter: 'A+', color: 'var(--rb)' };
    if (score >= 90) return { letter: 'A', color: 'var(--rb)' };
    if (score >= 86) return { letter: 'A-', color: 'var(--rb)' };
    if (score >= 82) return { letter: 'B+', color: 'var(--wr)' };
    if (score >= 77) return { letter: 'B', color: 'var(--wr)' };
    if (score >= 73) return { letter: 'B-', color: 'var(--wr)' };
    if (score >= 68) return { letter: 'C+', color: 'var(--gold)' };
    if (score >= 62) return { letter: 'C', color: 'var(--gold)' };
    if (score >= 56) return { letter: 'C-', color: 'var(--te)' };
    if (score >= 48) return { letter: 'D', color: 'var(--qb)' };
    return { letter: 'F', color: 'var(--qb)' };
  }

  /**
   * Grade a user's mock draft roster against ADP value + league-wide starter strength.
   */
  function gradeMockRoster(myPicks, allPicks, opts) {
    opts = opts || {};
    var teams = Number(opts.teams) || 12;
    if (!myPicks || !myPicks.length) {
      return {
        score: 0, letter: '—', color: 'var(--muted)',
        avgAdpDelta: 0, starterRank: 0, starterVal: 0, leagueAvgStarterVal: 0,
        bestValue: null, biggestReach: null, lineup: buildStartingLineup([], opts),
        build: classifyBuild([])
      };
    }

    // 1. Weighted ADP value delta (+ means player fell past ADP = steal, - means reach)
    var wSum = 0, wTot = 0;
    var bestValue = null, biggestReach = null;
    myPicks.forEach(function (pk) {
      var ov = Number(pk.overall) || 1;
      var adp = Number(pk.adp) || ov;
      var delta = ov - adp; // picked at #24, ADP #16 -> +8 value steal
      var weight = Math.max(0.35, 1.4 - (Number(pk.round) || 1) * 0.08);
      wSum += delta * weight;
      wTot += weight;
      var item = { name: pk.name, pos: pk.pos, team: pk.team, overall: ov, adp: adp, delta: Math.round(delta * 10) / 10, label: pk.label || pickLabel(ov, teams) };
      if (!bestValue || item.delta > bestValue.delta) bestValue = item;
      if (!biggestReach || item.delta < biggestReach.delta) biggestReach = item;
    });
    var avgDelta = wTot ? (wSum / wTot) : 0;

    // 2. Starter lineup power vs all teams in the mock
    var myLineup = buildStartingLineup(myPicks, opts);
    var byTeam = {};
    (allPicks || []).forEach(function (pk) {
      if (pk.teamIdx == null) return;
      if (!byTeam[pk.teamIdx]) byTeam[pk.teamIdx] = [];
      byTeam[pk.teamIdx].push(pk);
    });
    var teamVals = Object.keys(byTeam).map(function (ti) {
      return { ti: Number(ti), val: buildStartingLineup(byTeam[ti], opts).starterVal };
    }).sort(function (a, b) { return b.val - a.val; });

    var leagueAvg = teamVals.length
      ? teamVals.reduce(function (s, x) { return s + x.val; }, 0) / teamVals.length
      : myLineup.starterVal;
    var myRank = 1;
    for (var i = 0; i < teamVals.length; i++) {
      if (teamVals[i].val > myLineup.starterVal) myRank++;
    }

    // Score formula: base 78 + starter power edge vs league avg + weighted ADP value
    var powerEdge = leagueAvg > 0 ? ((myLineup.starterVal - leagueAvg) / leagueAvg) * 70 : 0;
    var valueEdge = Math.max(-14, Math.min(16, avgDelta * 1.15));
    var rawScore = Math.max(42, Math.min(99, Math.round(78 + powerEdge + valueEdge)));
    var band = scoreToLetter(rawScore);

    return {
      score: rawScore,
      letter: band.letter,
      color: band.color,
      avgAdpDelta: Math.round(avgDelta * 10) / 10,
      starterRank: myRank,
      starterVal: Math.round(myLineup.starterVal),
      leagueAvgStarterVal: Math.round(leagueAvg),
      bestValue: bestValue,
      biggestReach: biggestReach,
      lineup: myLineup,
      build: classifyBuild(myPicks)
    };
  }

  var VaultDraftIntel = {
    normName: normName,
    escHtml: escHtml,
    pickLabel: pickLabel,
    normalCdf: normalCdf,
    survivalProb: survivalProb,
    computeVorp: computeVorp,
    computeScarcity: computeScarcity,
    classifyBuild: classifyBuild,
    buildDraftOrder: buildDraftOrder,
    pickAiPlayer: pickAiPlayer,
    buildStartingLineup: buildStartingLineup,
    scoreToLetter: scoreToLetter,
    gradeMockRoster: gradeMockRoster
  };

  /* ════════════════════════════════════════════════════════════════════════
     2. BUILT-IN MOCK DRAFT SIMULATOR UI (VaultMockDraft)
     ════════════════════════════════════════════════════════════════════════ */

  var FORMATS = [
    { key: 'ppr',        label: 'Redraft PPR',      short: 'PPR',        isDynasty: false, isSuperflex: false, isRookie: false, defaultRounds: 15, defaultOrder: 'snake',  scoring: 'ppr',  adpPrefix: 'ppr',        slFile: 'adp_sleeper_redraft_1qb.json' },
    { key: 'halfppr',    label: 'Redraft ½ PPR',    short: '½ PPR',      isDynasty: false, isSuperflex: false, isRookie: false, defaultRounds: 15, defaultOrder: 'snake',  scoring: 'half', adpPrefix: 'halfppr',    slFile: 'adp_sleeper_redraft_1qb.json' },
    { key: 'standard',   label: 'Redraft Standard', short: 'Standard',   isDynasty: false, isSuperflex: false, isRookie: false, defaultRounds: 15, defaultOrder: 'snake',  scoring: 'std',  adpPrefix: 'standard',   slFile: 'adp_sleeper_redraft_1qb.json' },
    { key: 'superflex',  label: 'Redraft Superflex',short: 'Redraft SF', isDynasty: false, isSuperflex: true,  isRookie: false, defaultRounds: 15, defaultOrder: 'snake',  scoring: 'ppr',  adpPrefix: 'superflex',  slFile: 'adp_sleeper_redraft_sf.json'  },
    { key: 'dynasty',    label: 'Dynasty 1QB',      short: 'Dynasty',    isDynasty: true,  isSuperflex: false, isRookie: false, defaultRounds: 18, defaultOrder: 'snake',  scoring: 'ppr',  adpPrefix: 'dynasty',    slFile: 'adp_sleeper_dynasty_1qb.json' },
    { key: 'dynasty_sf', label: 'Dynasty Superflex',short: 'Dynasty SF', isDynasty: true,  isSuperflex: true,  isRookie: false, defaultRounds: 18, defaultOrder: '3rr',    scoring: 'ppr',  adpPrefix: 'dynasty_sf', slFile: 'adp_sleeper_dynasty_sf.json'  },
    { key: 'rookie',     label: 'Dynasty Rookie',   short: 'Rookie',     isDynasty: true,  isSuperflex: true,  isRookie: true,  defaultRounds: 4,  defaultOrder: 'linear', scoring: 'ppr',  adpPrefix: 'rookie',     slFile: 'adp_sleeper_rookie.json'      }
  ];

  var _dataCache = {};
  var _slotStratCache = null;

  function fetchJsonCached(path) {
    if (_dataCache[path]) return Promise.resolve(_dataCache[path]);
    return fetch(path)
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d) _dataCache[path] = d; return d; })
      .catch(function () { return null; });
  }

  function loadSlotStrategy() {
    if (_slotStratCache) return Promise.resolve(_slotStratCache);
    return fetchJsonCached('data/redraft_strategy_by_slot.json').then(function (d) {
      _slotStratCache = (d && d.data) || {};
      return _slotStratCache;
    });
  }

  function getFormatMeta(key) {
    for (var i = 0; i < FORMATS.length; i++) {
      if (FORMATS[i].key === key) return FORMATS[i];
    }
    return FORMATS[0];
  }

  /**
   * Load & merge real player pool from local repo JSONs (Sleeper real-draft ADP + FantasyCalc values + optional MyRankings).
   */
  function loadPlayerPool(cfg) {
    var fmt = getFormatMeta(cfg.format);
    var tSize = [8, 10, 12, 14].indexOf(Number(cfg.teams)) >= 0 ? Number(cfg.teams) : 12;
    var fcPath = 'data/adp_' + fmt.adpPrefix + '_' + tSize + 'team.json';
    var slPath = 'data/' + fmt.slFile;

    return Promise.all([fetchJsonCached(fcPath), fetchJsonCached(slPath)]).then(function (res) {
      var fcData = res[0];
      var slData = res[1];
      var map = {};
      var list = [];

      var fcPlayers = (fcData && Array.isArray(fcData.players)) ? fcData.players : [];
      var slPlayers = (slData && Array.isArray(slData.players)) ? slData.players : [];

      fcPlayers.forEach(function (p, idx) {
        if (!p || !p.name || !/^(QB|RB|WR|TE)$/.test(p.pos || '')) return;
        var k = normName(p.name);
        var fcAdp = Number(p.adp) || (idx + 1);
        var rec = {
          id: k,
          name: p.name,
          pos: p.pos,
          team: p.team || 'FA',
          age: p.age ? Math.round(Number(p.age) * 10) / 10 : null,
          sleeperId: p.sleeperId ? String(p.sleeperId) : '',
          value: Number(p.value) || Number(p.redraftValue) || Math.round(9000 * Math.pow(0.97, idx)),
          fcAdp: fcAdp,
          slAdp: null,
          stdev: Number(p.adpStdev) || null,
          nDrafts: 0
        };
        map[k] = rec;
        list.push(rec);
      });

      slPlayers.forEach(function (p, idx) {
        if (!p || !p.name || !/^(QB|RB|WR|TE)$/.test(p.pos || '')) return;
        var k = normName(p.name);
        var slAdp = Number(p.adp) || (idx + 1);
        if (map[k]) {
          map[k].slAdp = slAdp;
          if (p.stdev) map[k].stdev = Number(p.stdev);
          if (p.n) map[k].nDrafts = Number(p.n);
          if (!map[k].sleeperId && p.sleeperId) map[k].sleeperId = String(p.sleeperId);
        } else if (!fmt.isRookie || (p.years_exp === 0 || p.years_exp === '0' || p.years_exp == null)) {
          var rec = {
            id: k,
            name: p.name,
            pos: p.pos,
            team: p.team || 'FA',
            age: null,
            sleeperId: p.sleeperId ? String(p.sleeperId) : '',
            value: Math.max(150, Math.round(8800 * Math.pow(0.972, Math.max(0, slAdp - 1)))),
            fcAdp: slAdp,
            slAdp: slAdp,
            stdev: Number(p.stdev) || null,
            nDrafts: Number(p.n) || 0
          };
          map[k] = rec;
          list.push(rec);
        }
      });

      // Apply user's ranking source choice
      var myRankMap = {};
      if (cfg.source === 'my' && typeof window !== 'undefined' && window.MyRankings && typeof window.MyRankings.getBoard === 'function') {
        try {
          var board = window.MyRankings.getBoard(fmt.isDynasty ? 'dynasty' : 'redraft', fmt.scoring);
          (board || []).forEach(function (r) {
            myRankMap[normName(r.name)] = r.myRank;
          });
        } catch (e) {}
      }

      list.forEach(function (p) {
        if (cfg.source === 'fc') {
          p.adp = p.fcAdp || p.slAdp || 250;
        } else if (cfg.source === 'my' && myRankMap[p.id]) {
          p.adp = myRankMap[p.id];
        } else {
          // Sleeper ADP primary, FC fallback
          p.adp = (p.slAdp != null && p.slAdp > 0) ? p.slAdp : (p.fcAdp || 250);
        }
      });

      list.sort(function (a, b) { return a.adp - b.adp; });

      // Attach pre-draft VORP
      var vorpRes = computeVorp(list, { teams: tSize, isSuperflex: fmt.isSuperflex });
      list.forEach(function (p, i) {
        p.rank = i + 1;
        var vi = vorpRes.byPlayer[p.id];
        p.vorp = vi ? vi.vorp : 0;
        p.posRank = vi ? vi.posRank : 99;
      });
      return list;
    });
  }

  /* ── Scoped CSS injection (100% theme-variable compliant) ── */
  var _stylesInjected = false;
  function injectStyles() {
    if (_stylesInjected || typeof document === 'undefined') return;
    _stylesInjected = true;
    var css = [
      '#dv-mock-view{max-width:1520px;margin:0 auto;padding:12px 0 80px;color:var(--text)}',
      '.md-shell{display:flex;flex-direction:column;gap:14px}',
      /* Setup hero card */
      '.md-setup{background:var(--s1);border:1px solid var(--border);border-radius:16px;padding:24px;display:flex;flex-direction:column;gap:20px}',
      '.md-setup-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}',
      '.md-eyebrow{font-family:var(--font-mono);font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.12em;color:var(--accent3);margin-bottom:6px}',
      '.md-h1{font-size:clamp(22px,3vw,30px);font-weight:800;letter-spacing:-.025em;color:var(--text);margin:0;line-height:1.1}',
      '.md-sub{font-size:13px;color:var(--muted);margin-top:6px;max-width:640px;line-height:1.5}',
      '.md-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}',
      '.md-field{display:flex;flex-direction:column;gap:8px;background:var(--s2);border:1px solid var(--border);border-radius:12px;padding:14px}',
      '.md-flbl{font-family:var(--font-mono);font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.1em;color:var(--muted)}',
      '.md-pills{display:flex;flex-wrap:wrap;gap:6px}',
      '.md-pill{padding:6px 11px;border-radius:8px;border:1px solid var(--border2);background:var(--s1);color:var(--text2);font-family:var(--font-sans);font-size:12px;font-weight:600;cursor:pointer;transition:all .14s;white-space:nowrap}',
      '.md-pill:hover{border-color:var(--accent2);color:var(--text)}',
      '.md-pill.on{background:var(--accent);border-color:var(--accent);color:#fff}',
      '.md-slot-grid{display:flex;flex-wrap:wrap;gap:6px}',
      '.md-slot-btn{min-width:36px;height:32px;padding:0 8px;border-radius:8px;border:1px solid var(--border2);background:var(--s1);color:var(--text2);font-family:var(--font-mono);font-size:12px;font-weight:700;cursor:pointer;transition:all .14s}',
      '.md-slot-btn:hover{border-color:var(--accent2);color:var(--text)}',
      '.md-slot-btn.on{background:var(--accent);border-color:var(--accent);color:#fff}',
      '.md-slot-tip{font-size:11.5px;color:var(--text2);background:var(--s1);border:1px solid var(--border);border-radius:8px;padding:8px 11px;margin-top:4px;line-height:1.45}',
      '.md-slot-tip b{color:var(--rb)}',
      '.md-setup-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding-top:12px;border-top:1px solid var(--border)}',
      '.md-cta{display:inline-flex;align-items:center;gap:8px;padding:11px 22px;border-radius:10px;border:none;background:var(--accent);color:#fff;font-family:var(--font-sans);font-size:13.5px;font-weight:700;cursor:pointer;transition:transform .12s,opacity .15s}',
      '.md-cta:hover{opacity:.92;transform:translateY(-1px)}',
      '.md-cta:disabled{opacity:.5;cursor:not-allowed;transform:none}',
      '.md-btn{display:inline-flex;align-items:center;gap:6px;padding:7px 12px;border-radius:8px;border:1px solid var(--border2);background:var(--s2);color:var(--text2);font-family:var(--font-sans);font-size:12px;font-weight:600;cursor:pointer;transition:all .13s;white-space:nowrap}',
      '.md-btn:hover:not(:disabled){border-color:var(--accent2);color:var(--text)}',
      '.md-btn:disabled{opacity:.42;cursor:not-allowed}',
      '.md-btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}',
      '.md-btn.green{background:rgba(61,204,122,.14);border-color:rgba(61,204,122,.4);color:var(--rb)}',
      /* Live top bar */
      '.md-topbar{background:var(--s1);border:1px solid var(--border);border-radius:14px;padding:14px 16px;display:flex;flex-direction:column;gap:10px}',
      '.md-topbar-row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}',
      '.md-clock{display:flex;align-items:center;gap:12px;flex-wrap:wrap}',
      '.md-pick-badge{font-family:var(--font-mono);font-size:20px;font-weight:800;color:var(--text);background:var(--s2);border:1px solid var(--border2);padding:5px 12px;border-radius:10px;letter-spacing:-.02em}',
      '.md-pick-badge.yours{border-color:var(--rb);color:var(--rb);background:rgba(61,204,122,.12)}',
      '.md-clock-meta{display:flex;flex-direction:column;gap:2px}',
      '.md-clock-title{font-size:14px;font-weight:700;color:var(--text)}',
      '.md-clock-sub{font-size:11.5px;color:var(--muted);font-family:var(--font-mono)}',
      '.md-actions{display:flex;align-items:center;gap:7px;flex-wrap:wrap}',
      '.md-prog{height:5px;border-radius:999px;background:var(--s3);overflow:hidden}',
      '.md-prog-fill{height:100%;background:linear-gradient(90deg,var(--accent),var(--rb));transition:width .25s ease}',
      /* Live Intel + Strategy Strip */
      '.md-intel{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 14px;background:var(--s1);border:1px solid var(--border);border-radius:12px}',
      '.md-intel-lbl{font-family:var(--font-mono);font-size:9.5px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin-right:2px}',
      '.md-scar{display:inline-flex;align-items:center;gap:5px;padding:4px 9px;border-radius:7px;font-family:var(--font-mono);font-size:11px;font-weight:700;border:1px solid var(--border);background:var(--s2)}',
      '.md-scar.run{box-shadow:0 0 0 1px currentColor inset}',
      '.md-strat-pill{margin-left:auto;display:inline-flex;align-items:center;gap:7px;padding:4px 10px;border-radius:8px;background:var(--s2);border:1px solid var(--border2);font-size:11.5px;color:var(--text2);font-family:var(--font-mono)}',
      '.md-strat-pill b{color:var(--text)}',
      /* Main workspace grid */
      '.md-work{display:grid;grid-template-columns:minmax(0,1fr) 330px;gap:14px;align-items:start}',
      '.md-card{background:var(--s1);border:1px solid var(--border);border-radius:14px;overflow:hidden}',
      '.md-tabs{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 14px;border-bottom:1px solid var(--border);background:var(--s2);flex-wrap:wrap}',
      '.md-tabgrp{display:flex;gap:6px;flex-wrap:wrap}',
      '.md-tab{padding:6px 12px;border-radius:8px;border:1px solid transparent;background:transparent;color:var(--muted);font-family:var(--font-sans);font-size:12.5px;font-weight:700;cursor:pointer}',
      '.md-tab:hover{color:var(--text)}',
      '.md-tab.on{background:var(--s1);border-color:var(--border2);color:var(--text)}',
      '.md-filters{display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid var(--border);flex-wrap:wrap}',
      '.md-search{flex:1;min-width:150px;display:flex;align-items:center;background:var(--s2);border:1px solid var(--border2);border-radius:8px;padding:0 10px;transition:border-color .15s,box-shadow .15s}',
      '.md-search:focus-within{border-color:var(--accent2);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent2) 16%,transparent)}',
      '.md-search input,.md-search input:focus{width:100%;background:transparent!important;border:none!important;border-radius:0!important;outline:none!important;box-shadow:none!important;color:var(--text)!important;font-size:12.5px;padding:7px 0;font-family:var(--font-sans)}',
      '.md-search input::placeholder{color:var(--muted)}',
      '.md-posbtn{padding:5px 9px;border-radius:7px;border:1px solid var(--border2);background:var(--s2);color:var(--text2);font-family:var(--font-mono);font-size:11px;font-weight:700;cursor:pointer}',
      '.md-posbtn.on{background:var(--accent);border-color:var(--accent);color:#fff}',
      /* Players table */
      '.md-tbl-wrap{max-height:590px;overflow-y:auto;overflow-x:auto}',
      '.md-tbl{width:100%;border-collapse:collapse;font-size:12.5px}',
      '.md-tbl th{position:sticky;top:0;z-index:2;background:var(--s2);color:var(--muted);font-family:var(--font-mono);font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;padding:8px 10px;border-bottom:1px solid var(--border2);text-align:left;white-space:nowrap;cursor:pointer}',
      '.md-tbl th.r,.md-tbl td.r{text-align:right}',
      '.md-tbl th.c,.md-tbl td.c{text-align:center}',
      '.md-tbl td{padding:8px 10px;border-bottom:1px solid var(--border);vertical-align:middle}',
      '.md-tbl tr:hover td{background:rgba(127,137,160,.06)}',
      '.md-pcell{display:flex;align-items:center;gap:9px;min-width:170px}',
      '.md-av{width:30px;height:30px;border-radius:8px;background:var(--s3);display:flex;align-items:center;justify-content:center;font-family:var(--font-mono);font-size:10px;font-weight:800;color:var(--text2);overflow:hidden;flex-shrink:0}',
      '.md-av img{width:100%;height:100%;object-fit:cover;object-position:center 15%}',
      '.md-pname{font-weight:700;color:var(--text);line-height:1.2}',
      '.md-pmeta{font-size:10.5px;color:var(--muted);font-family:var(--font-mono);display:flex;align-items:center;gap:5px;margin-top:2px}',
      '.md-pospill{font-size:9.5px;font-weight:800;padding:1px 5px;border-radius:4px;font-family:var(--font-mono)}',
      '.md-pospill.QB{background:rgba(255,102,128,.16);color:var(--qb)}',
      '.md-pospill.RB{background:rgba(61,204,122,.16);color:var(--rb)}',
      '.md-pospill.WR{background:rgba(79,163,255,.16);color:var(--wr)}',
      '.md-pospill.TE{background:rgba(245,200,66,.16);color:var(--te)}',
      '.md-surv{display:inline-block;min-width:38px;text-align:center;padding:2px 6px;border-radius:6px;font-family:var(--font-mono);font-size:11px;font-weight:800}',
      '.md-surv.safe{background:rgba(61,204,122,.14);color:var(--rb)}',
      '.md-surv.tossup{background:rgba(245,200,66,.14);color:var(--te)}',
      '.md-surv.risk{background:rgba(255,140,66,.15);color:#f59e0b}',
      '.md-surv.gone{background:rgba(255,102,128,.14);color:var(--qb)}',
      '.md-vorp{font-family:var(--font-mono);font-weight:700;font-size:12px}',
      '.md-vorp.pos{color:var(--rb)}.md-vorp.neg{color:var(--muted)}',
      '.md-draft-btn{padding:5px 11px;border-radius:7px;border:none;background:var(--rb);color:#091118;font-family:var(--font-mono);font-size:11px;font-weight:800;cursor:pointer;white-space:nowrap}',
      '.md-draft-btn:hover{opacity:.88}',
      '.md-q-btn{padding:5px 9px;border-radius:7px;border:1px solid var(--border2);background:var(--s2);color:var(--text2);font-family:var(--font-mono);font-size:11px;font-weight:700;cursor:pointer;white-space:nowrap}',
      '.md-q-btn.on{border-color:var(--gold);color:var(--gold);background:rgba(245,200,66,.1)}',
      /* Draft Board grid */
      '.md-board-wrap{max-height:620px;overflow:auto;padding:10px}',
      '.md-board{width:100%;border-collapse:separate;border-spacing:4px;font-size:11px}',
      '.md-board th{position:sticky;top:0;z-index:2;background:var(--s2);color:var(--muted);font-family:var(--font-mono);font-size:10px;padding:6px 5px;border-radius:6px;text-align:center;min-width:86px}',
      '.md-board th.me{color:var(--rb);border:1px solid rgba(61,204,122,.45)}',
      '.md-bcell{background:var(--s2);border:1px solid var(--border);border-radius:7px;padding:5px 6px;min-height:46px;display:flex;flex-direction:column;justify-content:space-between}',
      '.md-bcell.me{border-color:rgba(61,204,122,.45)}',
      '.md-bcell.cur{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}',
      '.md-bcell.QB{border-left:3px solid var(--qb)}',
      '.md-bcell.RB{border-left:3px solid var(--rb)}',
      '.md-bcell.WR{border-left:3px solid var(--wr)}',
      '.md-bcell.TE{border-left:3px solid var(--te)}',
      '.md-btop{display:flex;justify-content:space-between;font-family:var(--font-mono);font-size:9px;color:var(--muted)}',
      '.md-bname{font-weight:700;color:var(--text);font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}',
      /* Right Roster Sidebar */
      '.md-side{display:flex;flex-direction:column;gap:12px}',
      '.md-grade-box{padding:14px 16px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--border)}',
      '.md-grade-ltr{font-family:var(--font-mono);font-size:30px;font-weight:800;line-height:1}',
      '.md-pos-counts{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;padding:10px 14px;border-bottom:1px solid var(--border)}',
      '.md-pc{background:var(--s2);border:1px solid var(--border);border-radius:8px;padding:6px;text-align:center;font-family:var(--font-mono)}',
      '.md-pc b{display:block;font-size:14px;color:var(--text)}',
      '.md-pc span{font-size:9.5px;font-weight:700}',
      '.md-slots{padding:10px 14px;display:flex;flex-direction:column;gap:5px;max-height:420px;overflow-y:auto}',
      '.md-srow{display:flex;align-items:center;gap:8px;padding:5px 8px;border-radius:7px;background:var(--s2);border:1px solid var(--border);font-size:12px}',
      '.md-stag{font-family:var(--font-mono);font-size:9.5px;font-weight:800;color:var(--muted);width:40px;flex-shrink:0}',
      '.md-sname{flex:1;font-weight:600;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.md-spick{font-family:var(--font-mono);font-size:10px;color:var(--muted)}',
      /* Recap View */
      '.md-recap{background:var(--s1);border:1px solid var(--border);border-radius:16px;padding:22px;display:flex;flex-direction:column;gap:18px}',
      '.md-recap-top{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;padding-bottom:16px;border-bottom:1px solid var(--border)}',
      '.md-recap-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}',
      '.md-rcard{background:var(--s2);border:1px solid var(--border);border-radius:12px;padding:14px}',
      '.md-rcard-k{font-family:var(--font-mono);font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.09em;color:var(--muted)}',
      '.md-rcard-v{font-family:var(--font-mono);font-size:20px;font-weight:800;color:var(--text);margin-top:5px}',
      '.md-rcard-s{font-size:11.5px;color:var(--text2);margin-top:4px;line-height:1.4}',
      '.md-rosters-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px;padding:12px;max-height:600px;overflow-y:auto}',
      '.md-rcard-team{background:var(--s2);border:1px solid var(--border);border-radius:10px;padding:10px}',
      '.md-rcard-team.me{border-color:var(--rb)}',
      '.md-vorp-mob{display:none;font-family:var(--font-mono);font-size:9.5px;font-weight:700;color:var(--rb)}',
      '@media(max-width:960px){.md-work{grid-template-columns:1fr}.md-strat-pill{margin-left:0}}',
      '@media(max-width:640px){.md-setup{padding:16px}.md-topbar{padding:12px}.md-tbl th,.md-tbl td{padding:7px 5px}.md-pcell{min-width:0}.md-col-rk,.md-col-vorp{display:none}.md-vorp-mob{display:inline}}'
    ].join('\n');
    var el = document.createElement('style');
    el.id = 'vault-mock-draft-css';
    el.textContent = css;
    document.head.appendChild(el);
  }

  /* ── Controller state ── */
  var _host = null;
  var _timer = null;
  var _state = {
    phase: 'setup', // 'setup' | 'live' | 'recap'
    config: {
      format: 'ppr',
      teams: 12,
      rounds: 15,
      orderType: 'snake',
      mySlot: 4, // 1-indexed, or 0 for random
      speed: 350, // 0 = instant, 350 = fast, 900 = normal
      source: 'sl' // 'sl' | 'fc' | 'my'
    },
    pool: [],
    order: [],
    picks: [], // { overall, round, pickInRound, teamIdx, label, name, pos, team, adp, value, sleeperId }
    draftedIds: {},
    queue: [], // array of player ids
    paused: false,
    loading: false,
    error: '',
    activeTab: 'players', // 'players' | 'board' | 'rosters'
    posFilter: 'ALL',
    search: '',
    sortBy: 'adp', // 'adp' | 'vorp' | 'value' | 'surv'
    slotStrat: null
  };

  function clearTimer() {
    if (_timer) { clearTimeout(_timer); _timer = null; }
  }

  function currentPickObj() {
    return _state.order[_state.picks.length] || null;
  }

  function myNextPickOverall() {
    var myIdx = _state.config.mySlot - 1;
    for (var i = _state.picks.length; i < _state.order.length; i++) {
      if (_state.order[i].teamIdx === myIdx) return _state.order[i].overall;
    }
    return null;
  }

  function myNextPickAfterCurrent() {
    var myIdx = _state.config.mySlot - 1;
    var cur = currentPickObj();
    var start = (cur && cur.teamIdx === myIdx) ? _state.picks.length + 1 : _state.picks.length;
    for (var i = start; i < _state.order.length; i++) {
      if (_state.order[i].teamIdx === myIdx) return _state.order[i].overall;
    }
    return null;
  }

  function availablePlayers() {
    return _state.pool.filter(function (p) { return !_state.draftedIds[p.id]; });
  }

  function teamRoster(ti) {
    return _state.picks.filter(function (pk) { return pk.teamIdx === ti; });
  }

  function getSlotTip(cfg) {
    var fmt = getFormatMeta(cfg.format);
    if (fmt.isDynasty || fmt.isRookie || !_state.slotStrat) return '';
    var slot = cfg.mySlot || 1;
    var key = fmt.scoring + '|' + (fmt.isSuperflex ? 'sf' : '1qb') + '|' + cfg.teams;
    var byFmt = _state.slotStrat[key];
    var info = byFmt && byFmt[String(slot)];
    if (!info || !info.bestArchetype) return '';
    var pr = (Number(info.playoffRate) * 100).toFixed(1);
    var bpr = (Number(info.bestArchetype.playoffRate) * 100).toFixed(1);
    return 'Slot 1.' + String(slot).padStart(2, '0') + ' (' + cfg.teams + 'T ' + fmt.short + '): '
      + pr + '% baseline playoff rate · Top build: <b>' + escHtml(info.bestArchetype.arch) + ' (' + bpr + '%)</b> across '
      + Number(info.n || 0).toLocaleString() + ' Sleeper teams';
  }

  function makePick(player) {
    var cur = currentPickObj();
    if (!cur || !player || _state.draftedIds[player.id]) return false;
    _state.draftedIds[player.id] = true;
    _state.picks.push({
      overall: cur.overall,
      round: cur.round,
      pickInRound: cur.pickInRound,
      slot: cur.slot,
      teamIdx: cur.teamIdx,
      label: cur.label,
      id: player.id,
      name: player.name,
      pos: player.pos,
      team: player.team,
      age: player.age,
      adp: player.adp,
      value: player.value,
      vorp: player.vorp,
      sleeperId: player.sleeperId
    });
    _state.queue = _state.queue.filter(function (id) { return id !== player.id; });
    if (_state.picks.length >= _state.order.length) {
      clearTimer();
      _state.phase = 'recap';
    }
    return true;
  }

  function scheduleAiIfNeeded() {
    clearTimer();
    if (_state.phase !== 'live' || _state.paused) return;
    var cur = currentPickObj();
    if (!cur) { _state.phase = 'recap'; render(); return; }
    var myIdx = _state.config.mySlot - 1;
    if (cur.teamIdx === myIdx) return; // wait for user

    var fmt = getFormatMeta(_state.config.format);
    if (_state.config.speed === 0) {
      // Instant mode: advance all AI picks until user's turn or end
      while (_state.phase === 'live') {
        var c = currentPickObj();
        if (!c || c.teamIdx === myIdx) break;
        var avail = availablePlayers();
        var aiChoice = pickAiPlayer(avail, teamRoster(c.teamIdx), c.overall, {
          teams: _state.config.teams,
          rounds: _state.config.rounds,
          isSuperflex: fmt.isSuperflex,
          isRookie: fmt.isRookie
        });
        if (!aiChoice) break;
        makePick(aiChoice);
      }
      render();
      return;
    }

    _timer = setTimeout(function () {
      var c = currentPickObj();
      if (!c || _state.phase !== 'live' || _state.paused || c.teamIdx === myIdx) return;
      var avail = availablePlayers();
      var aiChoice = pickAiPlayer(avail, teamRoster(c.teamIdx), c.overall, {
        teams: _state.config.teams,
        rounds: _state.config.rounds,
        isSuperflex: fmt.isSuperflex,
        isRookie: fmt.isRookie
      });
      if (aiChoice) makePick(aiChoice);
      render();
      scheduleAiIfNeeded();
    }, _state.config.speed);
  }

  function startDraft() {
    clearTimer();
    _state.loading = true;
    _state.error = '';
    if (_state.config.mySlot === 0) {
      _state.config.mySlot = Math.floor(Math.random() * _state.config.teams) + 1;
    }
    render();
    Promise.all([loadPlayerPool(_state.config), loadSlotStrategy()]).then(function (res) {
      var pool = res[0];
      _state.slotStrat = res[1];
      _state.loading = false;
      if (!pool || !pool.length) {
        _state.error = 'Could not load ADP player pool for this format.';
        render();
        return;
      }
      _state.pool = pool;
      _state.order = buildDraftOrder(_state.config.teams, _state.config.rounds, _state.config.orderType);
      _state.picks = [];
      _state.draftedIds = {};
      _state.queue = [];
      _state.paused = false;
      _state.activeTab = 'players';
      _state.posFilter = 'ALL';
      _state.search = '';
      _state.phase = 'live';
      render();
      scheduleAiIfNeeded();
    });
  }

  function userDraftPlayer(playerId) {
    var cur = currentPickObj();
    if (!cur || _state.phase !== 'live') return;
    if (cur.teamIdx !== _state.config.mySlot - 1) return;
    var p = _state.pool.find(function (x) { return x.id === playerId && !_state.draftedIds[x.id]; });
    if (!p) return;
    makePick(p);
    render();
    scheduleAiIfNeeded();
  }

  function autoPickUser() {
    var cur = currentPickObj();
    if (!cur || _state.phase !== 'live') return;
    if (cur.teamIdx !== _state.config.mySlot - 1) {
      simToMyPick();
      return;
    }
    // Prefer queued available player first
    var chosen = null;
    for (var i = 0; i < _state.queue.length; i++) {
      var qid = _state.queue[i];
      if (!_state.draftedIds[qid]) {
        chosen = _state.pool.find(function (x) { return x.id === qid; });
        if (chosen) break;
      }
    }
    if (!chosen) {
      var fmt = getFormatMeta(_state.config.format);
      chosen = pickAiPlayer(availablePlayers(), teamRoster(cur.teamIdx), cur.overall, {
        teams: _state.config.teams,
        rounds: _state.config.rounds,
        isSuperflex: fmt.isSuperflex,
        isRookie: fmt.isRookie
      });
    }
    if (chosen) {
      makePick(chosen);
      render();
      scheduleAiIfNeeded();
    }
  }

  function simToMyPick() {
    clearTimer();
    var myIdx = _state.config.mySlot - 1;
    var fmt = getFormatMeta(_state.config.format);
    _state.paused = false;
    while (_state.phase === 'live') {
      var c = currentPickObj();
      if (!c || c.teamIdx === myIdx) break;
      var aiChoice = pickAiPlayer(availablePlayers(), teamRoster(c.teamIdx), c.overall, {
        teams: _state.config.teams,
        rounds: _state.config.rounds,
        isSuperflex: fmt.isSuperflex,
        isRookie: fmt.isRookie
      });
      if (!aiChoice) break;
      makePick(aiChoice);
    }
    render();
  }

  function finishSim() {
    clearTimer();
    var fmt = getFormatMeta(_state.config.format);
    while (_state.phase === 'live') {
      var c = currentPickObj();
      if (!c) break;
      var chosen = null;
      if (c.teamIdx === _state.config.mySlot - 1) {
        for (var i = 0; i < _state.queue.length; i++) {
          if (!_state.draftedIds[_state.queue[i]]) {
            chosen = _state.pool.find(function (x) { return x.id === _state.queue[i]; });
            if (chosen) break;
          }
        }
      }
      if (!chosen) {
        chosen = pickAiPlayer(availablePlayers(), teamRoster(c.teamIdx), c.overall, {
          teams: _state.config.teams,
          rounds: _state.config.rounds,
          isSuperflex: fmt.isSuperflex,
          isRookie: fmt.isRookie
        });
      }
      if (!chosen) break;
      makePick(chosen);
    }
    _state.phase = 'recap';
    render();
  }

  function undoToLastMyPick() {
    clearTimer();
    if (!_state.picks.length) return;
    var myIdx = _state.config.mySlot - 1;
    // Pop back until we undo the user's most recent pick (or first pick if none yet)
    var undoneMine = false;
    while (_state.picks.length) {
      var last = _state.picks.pop();
      delete _state.draftedIds[last.id];
      if (last.teamIdx === myIdx) { undoneMine = true; break; }
    }
    _state.phase = 'live';
    _state.paused = !undoneMine;
    render();
    if (undoneMine) scheduleAiIfNeeded();
  }

  function toggleQueue(playerId) {
    var idx = _state.queue.indexOf(playerId);
    if (idx >= 0) _state.queue.splice(idx, 1);
    else _state.queue.push(playerId);
    render();
  }

  function avatarHtml(p) {
    var url = '';
    if (typeof window !== 'undefined' && typeof window.vaultHeadshot === 'function') {
      var sid = (typeof window.vaultPidFor === 'function') ? window.vaultPidFor(p.name, p.sleeperId) : (p.sleeperId || '');
      url = window.vaultHeadshot(p.name, sid, 48) || '';
    } else if (p.sleeperId) {
      url = 'https://sleepercdn.com/content/nfl/players/thumb/' + p.sleeperId + '.jpg';
    }
    if (url) {
      return '<div class="md-av"><img src="' + escHtml(url) + '" alt="" loading="lazy" onerror="this.remove()"></div>';
    }
    return '<div class="md-av">' + escHtml(p.pos || '?') + '</div>';
  }

  function handoffToSeasonSim() {
    var fmt = getFormatMeta(_state.config.format);
    var teams = [];
    for (var i = 0; i < _state.config.teams; i++) {
      teams.push({
        teamIdx: i,
        name: i === (_state.config.mySlot - 1) ? 'Your Team (Mock)' : ('Team ' + (i + 1)),
        isUser: i === (_state.config.mySlot - 1),
        roster: teamRoster(i)
      });
    }
    if (typeof window !== 'undefined') {
      window._vaultMockSimPayload = {
        createdAt: Date.now(),
        format: _state.config.format,
        formatLabel: fmt.label,
        scoring: fmt.scoring,
        isSuperflex: fmt.isSuperflex,
        isDynasty: fmt.isDynasty,
        teamsCount: _state.config.teams,
        myTeamIdx: _state.config.mySlot - 1,
        teams: teams
      };
      try { sessionStorage.setItem('vault-mock-sim-payload', JSON.stringify(window._vaultMockSimPayload)); } catch (e) {}
      window._vaultMockSimAutoRun = true;
      if (typeof window.showPage === 'function') {
        window.showPage('seasonsim');
      }
      if (typeof window.toast === 'function') {
        window.toast('Mock draft roster sent to Season Sim');
      }
    }
  }

  function copyRosterText() {
    var myIdx = _state.config.mySlot - 1;
    var fmt = getFormatMeta(_state.config.format);
    var myPicks = teamRoster(myIdx);
    var lines = ['Vault Football Mock Draft (' + _state.config.teams + 'T ' + fmt.label + ', Slot 1.' + String(_state.config.mySlot).padStart(2, '0') + ')'];
    myPicks.forEach(function (pk) {
      lines.push(pk.label + ' — ' + pk.name + ' (' + pk.pos + ', ' + pk.team + ') [ADP ' + Number(pk.adp).toFixed(1) + ']');
    });
    var text = lines.join('\n');
    if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        if (typeof window.toast === 'function') window.toast('Mock roster copied to clipboard');
      }).catch(function () {});
    }
  }

  /* ── Renderers ── */
  function renderSetup() {
    var cfg = _state.config;
    var fmt = getFormatMeta(cfg.format);
    var slotTip = getSlotTip(cfg);
    var fmtPills = FORMATS.map(function (f) {
      return '<button type="button" class="md-pill' + (cfg.format === f.key ? ' on' : '') + '" data-md-fmt="' + f.key + '">' + escHtml(f.label) + '</button>';
    }).join('');
    var teamPills = [8, 10, 12, 14].map(function (t) {
      return '<button type="button" class="md-pill' + (cfg.teams === t ? ' on' : '') + '" data-md-teams="' + t + '">' + t + ' Teams</button>';
    }).join('');
    var roundOpts = fmt.isRookie ? [3, 4, 5] : [12, 15, 18];
    var roundPills = roundOpts.map(function (r) {
      return '<button type="button" class="md-pill' + (cfg.rounds === r ? ' on' : '') + '" data-md-rounds="' + r + '">' + r + ' Rounds</button>';
    }).join('');
    var orderPills = [
      { k: 'snake', l: 'Snake' },
      { k: '3rr', l: '3rd Rd Reversal' },
      { k: 'linear', l: 'Linear' }
    ].map(function (o) {
      return '<button type="button" class="md-pill' + (cfg.orderType === o.k ? ' on' : '') + '" data-md-order="' + o.k + '">' + o.l + '</button>';
    }).join('');
    var speedPills = [
      { v: 0, l: 'Instant' },
      { v: 350, l: 'Fast (0.35s)' },
      { v: 900, l: 'Normal (0.9s)' }
    ].map(function (s) {
      return '<button type="button" class="md-pill' + (cfg.speed === s.v ? ' on' : '') + '" data-md-speed="' + s.v + '">' + s.l + '</button>';
    }).join('');
    var srcPills = [
      { k: 'sl', l: 'Sleeper Real ADP' },
      { k: 'fc', l: 'FantasyCalc' },
      { k: 'my', l: 'My Rankings' }
    ].map(function (s) {
      return '<button type="button" class="md-pill' + (cfg.source === s.k ? ' on' : '') + '" data-md-src="' + s.k + '">' + s.l + '</button>';
    }).join('');
    var slotBtns = '<button type="button" class="md-slot-btn' + (cfg.mySlot === 0 ? ' on' : '') + '" data-md-slot="0">Rnd</button>';
    for (var s = 1; s <= cfg.teams; s++) {
      slotBtns += '<button type="button" class="md-slot-btn' + (cfg.mySlot === s ? ' on' : '') + '" data-md-slot="' + s + '">' + s + '</button>';
    }

    return '<div class="md-setup">' +
      '<div class="md-setup-head">' +
        '<div>' +
          '<div class="md-eyebrow">Built-In Mock Draft Simulator</div>' +
          '<h2 class="md-h1">Practice Any Draft Room Instantly</h2>' +
          '<div class="md-sub">Draft against realistic AI opponents powered by real Sleeper ADP, pick-range volatility, and positional need logic — with live VORP, Pick Survival %, Positional Scarcity, and Redraft Strategy tracking.</div>' +
        '</div>' +
      '</div>' +
      '<div class="md-grid">' +
        '<div class="md-field" style="grid-column:1/-1"><div class="md-flbl">League Format</div><div class="md-pills">' + fmtPills + '</div></div>' +
        '<div class="md-field"><div class="md-flbl">League Size</div><div class="md-pills">' + teamPills + '</div></div>' +
        '<div class="md-field"><div class="md-flbl">Rounds</div><div class="md-pills">' + roundPills + '</div></div>' +
        '<div class="md-field"><div class="md-flbl">Draft Order</div><div class="md-pills">' + orderPills + '</div></div>' +
        '<div class="md-field"><div class="md-flbl">AI Pick Speed</div><div class="md-pills">' + speedPills + '</div></div>' +
        '<div class="md-field"><div class="md-flbl">Board Ranking Source</div><div class="md-pills">' + srcPills + '</div></div>' +
        '<div class="md-field" style="grid-column:1/-1"><div class="md-flbl">Your Draft Slot</div><div class="md-slot-grid">' + slotBtns + '</div>' +
          (slotTip ? '<div class="md-slot-tip">' + slotTip + '</div>' : '') +
        '</div>' +
      '</div>' +
      (_state.error ? '<div style="color:var(--qb);font-size:12.5px;font-weight:600">' + escHtml(_state.error) + '</div>' : '') +
      '<div class="md-setup-foot">' +
        '<div style="font-size:12px;color:var(--muted);font-family:var(--font-mono)">' +
          cfg.teams + 'T · ' + escHtml(fmt.label) + ' · ' + cfg.rounds + ' Rounds · ' +
          (cfg.orderType === '3rr' ? '3RR' : cfg.orderType === 'linear' ? 'Linear' : 'Snake') +
          ' · Slot ' + (cfg.mySlot === 0 ? 'Random' : '1.' + String(cfg.mySlot).padStart(2, '0')) +
        '</div>' +
        '<button type="button" class="md-cta" id="md-start-btn"' + (_state.loading ? ' disabled' : '') + '>' +
          (_state.loading ? 'Loading ADP Pool…' : 'Start Mock Draft →') +
        '</button>' +
      '</div>' +
    '</div>';
  }

  function renderIntelStrip(avail, myPicks, fmt) {
    var scar = computeScarcity(avail, _state.picks, { teams: _state.config.teams, isSuperflex: fmt.isSuperflex });
    var posCol = { QB: 'var(--qb)', RB: 'var(--rb)', WR: 'var(--wr)', TE: 'var(--te)' };
    var scarHtml = scar.map(function (s) {
      var runTag = s.isRun ? ' <span style="background:' + posCol[s.pos] + ';color:#091118;padding:1px 5px;border-radius:3px;font-size:9px;font-weight:900">RUN</span>' : '';
      var cliffTag = s.cliffPct >= 18 && s.left > 0 ? ' <span style="opacity:.75">-' + s.cliffPct + '% cliff</span>' : '';
      return '<span class="md-scar' + (s.isRun ? ' run' : '') + '" style="color:' + posCol[s.pos] + '" title="' + s.pos + ': ' + s.left + ' of ' + s.total + ' startable left · Best: ' + escHtml(s.bestPlayer || '—') + '">' +
        s.pos + ' <b>' + s.left + '/' + s.total + '</b>' + cliffTag + runTag + '</span>';
    }).join('');

    var stratHtml = '';
    if (!fmt.isDynasty && !fmt.isRookie) {
      var build = classifyBuild(myPicks);
      var key = fmt.scoring + '|' + (fmt.isSuperflex ? 'sf' : '1qb') + '|' + _state.config.teams;
      var slotData = _state.slotStrat && _state.slotStrat[key] && _state.slotStrat[key][String(_state.config.mySlot)];
      var optTxt = (slotData && slotData.bestArchetype)
        ? ' · 1.' + String(_state.config.mySlot).padStart(2, '0') + ' best: ' + escHtml(slotData.bestArchetype.arch) + ' (' + (slotData.bestArchetype.playoffRate * 100).toFixed(1) + '%)'
        : '';
      var ovTxt = build.overlays.length ? ' · ' + build.overlays.join(', ') : '';
      stratHtml = '<div class="md-strat-pill">Build: <b>' + escHtml(build.arch) + '</b>' + escHtml(ovTxt) + optTxt + '</div>';
    }

    return '<div class="md-intel"><span class="md-intel-lbl">Scarcity</span>' + scarHtml + stratHtml + '</div>';
  }

  function renderPlayersTab(avail, cur, isMyTurn) {
    var nextMyOv = myNextPickAfterCurrent();
    var q = (_state.search || '').toLowerCase().trim();
    var filtered = avail.filter(function (p) {
      if (_state.posFilter !== 'ALL' && p.pos !== _state.posFilter) return false;
      if (q && p.name.toLowerCase().indexOf(q) < 0 && (p.team || '').toLowerCase().indexOf(q) < 0) return false;
      return true;
    }).map(function (p) {
      var surv = nextMyOv ? survivalProb(p.adp, nextMyOv, p.stdev, cur ? cur.overall : 1) : { pct: null, band: 'none' };
      return { p: p, surv: surv };
    });

    filtered.sort(function (a, b) {
      if (_state.sortBy === 'vorp') return (b.p.vorp || 0) - (a.p.vorp || 0);
      if (_state.sortBy === 'value') return (b.p.value || 0) - (a.p.value || 0);
      if (_state.sortBy === 'surv') return (a.surv.pct == null ? 999 : a.surv.pct) - (b.surv.pct == null ? 999 : b.surv.pct);
      return (a.p.adp || 999) - (b.p.adp || 999);
    });

    var rows = filtered.slice(0, 120).map(function (item, idx) {
      var p = item.p;
      var surv = item.surv;
      var inQ = _state.queue.indexOf(p.id) >= 0;
      var survHtml = surv.pct != null
        ? '<span class="md-surv ' + surv.band + '" title="' + surv.pct + '% chance ' + escHtml(p.name) + ' makes it back to your next pick (#' + nextMyOv + ')">' + surv.pct + '%</span>'
        : '<span style="color:var(--muted)">—</span>';
      var vorpStr = p.vorp >= 0 ? ('+' + p.vorp.toLocaleString()) : p.vorp.toLocaleString();
      var vorpShort = p.vorp > 0 ? ('VORP +' + (p.vorp >= 1000 ? (p.vorp / 1000).toFixed(1).replace(/\.0$/, '') + 'k' : p.vorp)) : '';
      var actionBtn = isMyTurn
        ? '<button type="button" class="md-draft-btn" data-md-draft="' + escHtml(p.id) + '">Draft</button>'
        : '<button type="button" class="md-q-btn' + (inQ ? ' on' : '') + '" data-md-queue="' + escHtml(p.id) + '">' + (inQ ? '★ Queued' : '+ Queue') + '</button>';

      return '<tr>' +
        '<td class="r md-col-rk" style="font-family:var(--font-mono);color:var(--muted)">' + (idx + 1) + '</td>' +
        '<td><div class="md-pcell">' + avatarHtml(p) + '<div>' +
          '<div class="md-pname">' + escHtml(p.name) + '</div>' +
          '<div class="md-pmeta"><span class="md-pospill ' + p.pos + '">' + p.pos + (p.posRank || '') + '</span><span>' + escHtml(p.team) + '</span>' + (p.age ? '<span>' + p.age + 'y</span>' : '') + (vorpShort ? '<span class="md-vorp-mob">' + vorpShort + '</span>' : '') + '</div>' +
        '</div></div></td>' +
        '<td class="r" style="font-family:var(--font-mono);font-weight:700">' + Number(p.adp).toFixed(1) + '<div style="font-size:9.5px;color:var(--muted)">' + pickLabel(p.adp, _state.config.teams) + '</div></td>' +
        '<td class="r md-col-vorp"><span class="md-vorp ' + (p.vorp >= 0 ? 'pos' : 'neg') + '">' + vorpStr + '</span></td>' +
        '<td class="c">' + survHtml + '</td>' +
        '<td class="r">' + actionBtn + '</td>' +
      '</tr>';
    }).join('');

    var posBtns = ['ALL', 'QB', 'RB', 'WR', 'TE'].map(function (pos) {
      return '<button type="button" class="md-posbtn' + (_state.posFilter === pos ? ' on' : '') + '" data-md-pos="' + pos + '">' + pos + '</button>';
    }).join('');

    return '<div class="md-filters">' +
      '<div class="md-search"><input type="text" id="md-search-in" placeholder="Search available players..." value="' + escHtml(_state.search) + '"></div>' +
      '<div style="display:flex;gap:5px;flex-wrap:wrap">' + posBtns + '</div>' +
    '</div>' +
    '<div class="md-tbl-wrap"><table class="md-tbl"><thead><tr>' +
      '<th class="r md-col-rk" style="width:36px">#</th>' +
      '<th>Player</th>' +
      '<th class="r" data-md-sort="adp">ADP' + (_state.sortBy === 'adp' ? ' ↓' : '') + '</th>' +
      '<th class="r md-col-vorp" data-md-sort="vorp" title="Value Over Replacement Starter">VORP' + (_state.sortBy === 'vorp' ? ' ↓' : '') + '</th>' +
      '<th class="c" data-md-sort="surv" title="Probability player survives to your next pick">Surv %' + (_state.sortBy === 'surv' ? ' ↑' : '') + '</th>' +
      '<th class="r" style="width:74px">Action</th>' +
    '</tr></thead><tbody>' + (rows || '<tr><td colspan="6" style="text-align:center;padding:30px;color:var(--muted)">No matching players available.</td></tr>') + '</tbody></table></div>';
  }

  function renderBoardTab(cur) {
    var teams = _state.config.teams;
    var rounds = _state.config.rounds;
    var myIdx = _state.config.mySlot - 1;
    var byKey = {};
    _state.picks.forEach(function (pk) { byKey[pk.teamIdx + '-' + pk.round] = pk; });

    var thead = '<thead><tr><th style="min-width:34px">RD</th>';
    for (var t = 0; t < teams; t++) {
      thead += '<th class="' + (t === myIdx ? 'me' : '') + '">' + (t === myIdx ? '★ YOU' : ('T' + (t + 1))) + '</th>';
    }
    thead += '</tr></thead>';

    var body = '<tbody>';
    for (var r = 1; r <= rounds; r++) {
      body += '<tr><td style="text-align:center;font-family:var(--font-mono);font-weight:700;color:var(--muted)">' + r + '</td>';
      for (var col = 0; col < teams; col++) {
        var pk = byKey[col + '-' + r];
        var isCur = cur && cur.round === r && cur.teamIdx === col;
        var slotObj = _state.order.find(function (o) { return o.round === r && o.teamIdx === col; });
        if (pk) {
          body += '<td><div class="md-bcell ' + pk.pos + (col === myIdx ? ' me' : '') + '">' +
            '<div class="md-btop"><span>' + pk.label + '</span><span>' + pk.pos + '</span></div>' +
            '<div class="md-bname" title="' + escHtml(pk.name) + ' (' + pk.team + ')">' + escHtml(pk.name) + '</div>' +
          '</div></td>';
        } else {
          body += '<td><div class="md-bcell' + (col === myIdx ? ' me' : '') + (isCur ? ' cur' : '') + '">' +
            '<div class="md-btop"><span>' + (slotObj ? slotObj.label : '') + '</span><span>' + (isCur ? 'ON CLOCK' : '') + '</span></div>' +
            '<div style="font-size:10px;color:var(--muted)">—</div>' +
          '</div></td>';
        }
      }
      body += '</tr>';
    }
    body += '</tbody>';
    return '<div class="md-board-wrap"><table class="md-board">' + thead + body + '</table></div>';
  }

  function renderRostersTab() {
    var teams = _state.config.teams;
    var myIdx = _state.config.mySlot - 1;
    var cards = [];
    for (var t = 0; t < teams; t++) {
      var r = teamRoster(t);
      var cnt = { QB: 0, RB: 0, WR: 0, TE: 0 };
      r.forEach(function (p) { if (cnt[p.pos] !== undefined) cnt[p.pos]++; });
      var items = r.map(function (pk) {
        return '<div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">' +
          '<span><span class="md-pospill ' + pk.pos + '" style="margin-right:5px">' + pk.pos + '</span>' + escHtml(pk.name) + '</span>' +
          '<span style="font-family:var(--font-mono);color:var(--muted);font-size:10px">' + pk.label + '</span>' +
        '</div>';
      }).join('') || '<div style="font-size:11px;color:var(--muted);padding:6px 0">No picks yet</div>';
      cards.push(
        '<div class="md-rcard-team' + (t === myIdx ? ' me' : '') + '">' +
          '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">' +
            '<b style="font-size:12.5px">' + (t === myIdx ? '★ Your Team' : ('Team ' + (t + 1))) + '</b>' +
            '<span style="font-family:var(--font-mono);font-size:10px;color:var(--muted)">' + cnt.QB + 'Q ' + cnt.RB + 'R ' + cnt.WR + 'W ' + cnt.TE + 'T</span>' +
          '</div>' + items +
        '</div>'
      );
    }
    return '<div class="md-rosters-grid">' + cards.join('') + '</div>';
  }

  function renderSideRoster(myPicks, grade, fmt) {
    var cnt = { QB: 0, RB: 0, WR: 0, TE: 0 };
    myPicks.forEach(function (p) { if (cnt[p.pos] !== undefined) cnt[p.pos]++; });
    var slotsHtml = grade.lineup.slots.map(function (s) {
      var p = s.player;
      return '<div class="md-srow">' +
        '<span class="md-stag">' + s.slot + '</span>' +
        (p
          ? '<span class="md-pospill ' + p.pos + '">' + p.pos + '</span><span class="md-sname">' + escHtml(p.name) + '</span><span class="md-spick">' + p.label + '</span>'
          : '<span class="md-sname" style="color:var(--muted);font-weight:500">Empty</span>') +
      '</div>';
    }).join('');
    var benchHtml = grade.lineup.bench.map(function (p) {
      return '<div class="md-srow">' +
        '<span class="md-stag">BN</span>' +
        '<span class="md-pospill ' + p.pos + '">' + p.pos + '</span><span class="md-sname">' + escHtml(p.name) + '</span><span class="md-spick">' + p.label + '</span>' +
      '</div>';
    }).join('');
    var queueHtml = '';
    if (_state.queue.length) {
      var qItems = _state.queue.map(function (id) {
        var p = _state.pool.find(function (x) { return x.id === id; });
        if (!p) return '';
        return '<div class="md-srow"><span class="md-pospill ' + p.pos + '">' + p.pos + '</span><span class="md-sname">' + escHtml(p.name) + '</span><button type="button" class="md-q-btn" data-md-queue="' + escHtml(p.id) + '" style="padding:2px 6px">✕</button></div>';
      }).join('');
      queueHtml = '<div class="md-card"><div class="md-tabs"><b style="font-size:12px">Your Queue (' + _state.queue.length + ')</b></div><div class="md-slots">' + qItems + '</div></div>';
    }

    return '<div class="md-side">' +
      '<div class="md-card">' +
        '<div class="md-grade-box">' +
          '<div>' +
            '<div style="font-family:var(--font-mono);font-size:10px;text-transform:uppercase;letter-spacing:.1em;color:var(--muted)">Live Draft Grade</div>' +
            '<div style="font-size:12px;color:var(--text2);margin-top:3px">' + (myPicks.length ? ('#' + grade.starterRank + ' of ' + _state.config.teams + ' starter power') : 'Draft your first pick') + '</div>' +
          '</div>' +
          '<div class="md-grade-ltr" style="color:' + grade.color + '">' + grade.letter + (grade.score ? '<span style="font-size:12px;color:var(--muted);margin-left:4px">' + grade.score + '</span>' : '') + '</div>' +
        '</div>' +
        '<div class="md-pos-counts">' +
          '<div class="md-pc"><span style="color:var(--qb)">QB</span><b>' + cnt.QB + '</b></div>' +
          '<div class="md-pc"><span style="color:var(--rb)">RB</span><b>' + cnt.RB + '</b></div>' +
          '<div class="md-pc"><span style="color:var(--wr)">WR</span><b>' + cnt.WR + '</b></div>' +
          '<div class="md-pc"><span style="color:var(--te)">TE</span><b>' + cnt.TE + '</b></div>' +
        '</div>' +
        '<div class="md-slots">' + slotsHtml + (benchHtml ? '<div style="font-family:var(--font-mono);font-size:9.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.1em;margin:6px 0 2px">Bench</div>' + benchHtml : '') + '</div>' +
      '</div>' +
      queueHtml +
    '</div>';
  }

  function renderLive() {
    var fmt = getFormatMeta(_state.config.format);
    var cur = currentPickObj();
    var myIdx = _state.config.mySlot - 1;
    var isMyTurn = !!(cur && cur.teamIdx === myIdx);
    var pct = _state.order.length ? Math.round((_state.picks.length / _state.order.length) * 100) : 0;
    var avail = availablePlayers();
    var myPicks = teamRoster(myIdx);
    var grade = gradeMockRoster(myPicks, _state.picks, { teams: _state.config.teams, isSuperflex: fmt.isSuperflex });
    var nextMyOv = myNextPickOverall();
    var away = (cur && nextMyOv) ? Math.max(0, nextMyOv - cur.overall) : 0;

    var tabContent = _state.activeTab === 'board'
      ? renderBoardTab(cur)
      : _state.activeTab === 'rosters'
        ? renderRostersTab()
        : renderPlayersTab(avail, cur, isMyTurn);

    return '<div class="md-shell">' +
      '<div class="md-topbar">' +
        '<div class="md-topbar-row">' +
          '<div class="md-clock">' +
            '<div class="md-pick-badge' + (isMyTurn ? ' yours' : '') + '">' + (cur ? cur.label : 'DONE') + '</div>' +
            '<div class="md-clock-meta">' +
              '<div class="md-clock-title">' + (isMyTurn ? '⚡ You are on the clock!' : (cur ? ('On the clock: Team ' + (cur.teamIdx + 1) + (away ? ' · ' + away + ' pick' + (away === 1 ? '' : 's') + ' until yours' : '')) : 'Draft complete')) + '</div>' +
              '<div class="md-clock-sub">' + _state.config.teams + 'T ' + escHtml(fmt.label) + ' · Pick ' + Math.min(_state.picks.length + 1, _state.order.length) + ' of ' + _state.order.length + ' · Slot 1.' + String(_state.config.mySlot).padStart(2, '0') + '</div>' +
            '</div>' +
          '</div>' +
          '<div class="md-actions">' +
            '<button type="button" class="md-btn" id="md-pause-btn">' + (_state.paused ? '▶ Resume' : '⏸ Pause') + '</button>' +
            (isMyTurn
              ? '<button type="button" class="md-btn green" id="md-auto-btn">⚡ Auto-Pick</button>'
              : '<button type="button" class="md-btn primary" id="md-sim-next-btn">⏭ Sim to My Pick</button>') +
            '<button type="button" class="md-btn" id="md-undo-btn"' + (!_state.picks.length ? ' disabled' : '') + '>↩ Undo</button>' +
            '<button type="button" class="md-btn" id="md-finish-btn">⏩ Finish Draft</button>' +
            '<button type="button" class="md-btn" id="md-reset-btn">⚙ New Mock</button>' +
          '</div>' +
        '</div>' +
        '<div class="md-prog"><div class="md-prog-fill" style="width:' + pct + '%"></div></div>' +
      '</div>' +
      renderIntelStrip(avail, myPicks, fmt) +
      '<div class="md-work">' +
        '<div class="md-card">' +
          '<div class="md-tabs">' +
            '<div class="md-tabgrp">' +
              '<button type="button" class="md-tab' + (_state.activeTab === 'players' ? ' on' : '') + '" data-md-tab="players">Available (' + avail.length + ')</button>' +
              '<button type="button" class="md-tab' + (_state.activeTab === 'board' ? ' on' : '') + '" data-md-tab="board">Draft Board</button>' +
              '<button type="button" class="md-tab' + (_state.activeTab === 'rosters' ? ' on' : '') + '" data-md-tab="rosters">All Rosters</button>' +
            '</div>' +
          '</div>' +
          tabContent +
        '</div>' +
        renderSideRoster(myPicks, grade, fmt) +
      '</div>' +
    '</div>';
  }

  function renderRecap() {
    var fmt = getFormatMeta(_state.config.format);
    var myIdx = _state.config.mySlot - 1;
    var myPicks = teamRoster(myIdx);
    var grade = gradeMockRoster(myPicks, _state.picks, { teams: _state.config.teams, isSuperflex: fmt.isSuperflex });
    var slotTip = getSlotTip(_state.config);

    var pickRows = myPicks.map(function (pk) {
      var delta = Math.round((pk.overall - pk.adp) * 10) / 10;
      var dCol = delta >= 3 ? 'var(--rb)' : delta <= -3 ? 'var(--qb)' : 'var(--muted)';
      var dTxt = delta > 0 ? ('+' + delta + ' steal') : delta < 0 ? (delta + ' reach') : 'at ADP';
      return '<tr>' +
        '<td style="font-family:var(--font-mono);font-weight:700">' + pk.label + ' <span style="color:var(--muted);font-weight:500">(#' + pk.overall + ')</span></td>' +
        '<td><span class="md-pospill ' + pk.pos + '" style="margin-right:6px">' + pk.pos + '</span><b>' + escHtml(pk.name) + '</b> <span style="color:var(--muted);font-size:11px">' + escHtml(pk.team) + '</span></td>' +
        '<td class="r" style="font-family:var(--font-mono)">' + Number(pk.adp).toFixed(1) + '</td>' +
        '<td class="r" style="font-family:var(--font-mono);font-weight:700;color:' + dCol + '">' + dTxt + '</td>' +
      '</tr>';
    }).join('');

    return '<div class="md-shell">' +
      '<div class="md-recap">' +
        '<div class="md-recap-top">' +
          '<div>' +
            '<div class="md-eyebrow">Mock Draft Complete · ' + _state.config.teams + 'T ' + escHtml(fmt.label) + ' · Slot 1.' + String(_state.config.mySlot).padStart(2, '0') + '</div>' +
            '<h2 class="md-h1">Your Draft Recap &amp; Grade</h2>' +
            (slotTip ? '<div style="font-size:12px;color:var(--text2);margin-top:6px">' + slotTip + '</div>' : '') +
          '</div>' +
          '<div style="display:flex;align-items:center;gap:14px">' +
            '<div style="text-align:right">' +
              '<div style="font-family:var(--font-mono);font-size:10px;text-transform:uppercase;color:var(--muted)">Overall Grade</div>' +
              '<div style="font-family:var(--font-mono);font-size:38px;font-weight:800;line-height:1;color:' + grade.color + '">' + grade.letter + ' <span style="font-size:16px;color:var(--muted)">' + grade.score + '/100</span></div>' +
            '</div>' +
          '</div>' +
        '</div>' +
        '<div class="md-recap-cards">' +
          '<div class="md-rcard"><div class="md-rcard-k">Starter Power Rank</div><div class="md-rcard-v">#' + grade.starterRank + ' <span style="font-size:13px;color:var(--muted)">of ' + _state.config.teams + '</span></div><div class="md-rcard-s">Starters ' + grade.starterVal.toLocaleString() + ' vs avg ' + grade.leagueAvgStarterVal.toLocaleString() + '</div></div>' +
          '<div class="md-rcard"><div class="md-rcard-k">Build Archetype</div><div class="md-rcard-v">' + escHtml(grade.build.arch) + '</div><div class="md-rcard-s">' + (grade.build.overlays.length ? grade.build.overlays.join(' · ') : 'R1–5: ' + grade.build.countsR1to5.RB + ' RB, ' + grade.build.countsR1to5.WR + ' WR, ' + grade.build.countsR1to5.QB + ' QB, ' + grade.build.countsR1to5.TE + ' TE') + '</div></div>' +
          '<div class="md-rcard"><div class="md-rcard-k">Best Value Pick</div><div class="md-rcard-v" style="color:var(--rb);font-size:16px">' + (grade.bestValue ? escHtml(grade.bestValue.name) : '—') + '</div><div class="md-rcard-s">' + (grade.bestValue ? ('Picked ' + grade.bestValue.label + ' · ADP ' + Number(grade.bestValue.adp).toFixed(1) + ' (' + (grade.bestValue.delta >= 0 ? '+' : '') + grade.bestValue.delta + ')') : '') + '</div></div>' +
          '<div class="md-rcard"><div class="md-rcard-k">Biggest Reach</div><div class="md-rcard-v" style="color:var(--qb);font-size:16px">' + (grade.biggestReach ? escHtml(grade.biggestReach.name) : '—') + '</div><div class="md-rcard-s">' + (grade.biggestReach ? ('Picked ' + grade.biggestReach.label + ' · ADP ' + Number(grade.biggestReach.adp).toFixed(1) + ' (' + (grade.biggestReach.delta >= 0 ? '+' : '') + grade.biggestReach.delta + ')') : '') + '</div></div>' +
        '</div>' +
        '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
          '<button type="button" class="md-cta" id="md-sim-season-btn">Simulate Season →</button>' +
          '<button type="button" class="md-btn" id="md-copy-btn">📋 Copy Roster</button>' +
          '<button type="button" class="md-btn" id="md-view-board-btn">' + (_state.activeTab === 'board' ? 'Show My Picks' : 'View Full Draft Board') + '</button>' +
          '<button type="button" class="md-btn" id="md-reset-btn">↻ Run Another Mock</button>' +
        '</div>' +
        (_state.activeTab === 'board'
          ? renderBoardTab(null)
          : '<div class="md-tbl-wrap"><table class="md-tbl"><thead><tr><th>Pick</th><th>Player</th><th class="r">ADP</th><th class="r">Value vs ADP</th></tr></thead><tbody>' + pickRows + '</tbody></table></div>') +
      '</div>' +
    '</div>';
  }

  function render() {
    if (!_host) return;
    injectStyles();
    if (_state.phase === 'setup') _host.innerHTML = renderSetup();
    else if (_state.phase === 'recap') _host.innerHTML = renderRecap();
    else _host.innerHTML = renderLive();
    bindEvents();
  }

  function bindEvents() {
    if (!_host) return;
    // Setup pills
    _host.querySelectorAll('[data-md-fmt]').forEach(function (b) {
      b.addEventListener('click', function () {
        var fmt = getFormatMeta(b.getAttribute('data-md-fmt'));
        _state.config.format = fmt.key;
        _state.config.rounds = fmt.defaultRounds;
        _state.config.orderType = fmt.defaultOrder;
        render();
      });
    });
    _host.querySelectorAll('[data-md-teams]').forEach(function (b) {
      b.addEventListener('click', function () {
        var t = Number(b.getAttribute('data-md-teams'));
        _state.config.teams = t;
        if (_state.config.mySlot > t) _state.config.mySlot = t;
        render();
      });
    });
    _host.querySelectorAll('[data-md-rounds]').forEach(function (b) {
      b.addEventListener('click', function () {
        _state.config.rounds = Number(b.getAttribute('data-md-rounds'));
        render();
      });
    });
    _host.querySelectorAll('[data-md-order]').forEach(function (b) {
      b.addEventListener('click', function () {
        _state.config.orderType = b.getAttribute('data-md-order');
        render();
      });
    });
    _host.querySelectorAll('[data-md-speed]').forEach(function (b) {
      b.addEventListener('click', function () {
        _state.config.speed = Number(b.getAttribute('data-md-speed'));
        render();
      });
    });
    _host.querySelectorAll('[data-md-src]').forEach(function (b) {
      b.addEventListener('click', function () {
        _state.config.source = b.getAttribute('data-md-src');
        render();
      });
    });
    _host.querySelectorAll('[data-md-slot]').forEach(function (b) {
      b.addEventListener('click', function () {
        _state.config.mySlot = Number(b.getAttribute('data-md-slot'));
        render();
      });
    });
    var startBtn = _host.querySelector('#md-start-btn');
    if (startBtn) startBtn.addEventListener('click', startDraft);

    // Live controls
    var pauseBtn = _host.querySelector('#md-pause-btn');
    if (pauseBtn) pauseBtn.addEventListener('click', function () {
      _state.paused = !_state.paused;
      render();
      if (!_state.paused) scheduleAiIfNeeded();
      else clearTimer();
    });
    var autoBtn = _host.querySelector('#md-auto-btn');
    if (autoBtn) autoBtn.addEventListener('click', autoPickUser);
    var simNextBtn = _host.querySelector('#md-sim-next-btn');
    if (simNextBtn) simNextBtn.addEventListener('click', simToMyPick);
    var undoBtn = _host.querySelector('#md-undo-btn');
    if (undoBtn) undoBtn.addEventListener('click', undoToLastMyPick);
    var finishBtn = _host.querySelector('#md-finish-btn');
    if (finishBtn) finishBtn.addEventListener('click', finishSim);
    var resetBtn = _host.querySelector('#md-reset-btn');
    if (resetBtn) resetBtn.addEventListener('click', function () {
      clearTimer();
      _state.phase = 'setup';
      _state.activeTab = 'players';
      render();
    });

    // Tabs & filters
    _host.querySelectorAll('[data-md-tab]').forEach(function (b) {
      b.addEventListener('click', function () {
        _state.activeTab = b.getAttribute('data-md-tab');
        render();
      });
    });
    _host.querySelectorAll('[data-md-pos]').forEach(function (b) {
      b.addEventListener('click', function () {
        _state.posFilter = b.getAttribute('data-md-pos');
        render();
      });
    });
    _host.querySelectorAll('[data-md-sort]').forEach(function (th) {
      th.addEventListener('click', function () {
        _state.sortBy = th.getAttribute('data-md-sort');
        render();
      });
    });
    var searchIn = _host.querySelector('#md-search-in');
    if (searchIn) {
      searchIn.addEventListener('input', function () {
        var pos = searchIn.selectionStart;
        _state.search = searchIn.value;
        render();
        var nextIn = _host.querySelector('#md-search-in');
        if (nextIn) { nextIn.focus(); try { nextIn.setSelectionRange(pos, pos); } catch (e) {} }
      });
    }
    _host.querySelectorAll('[data-md-draft]').forEach(function (b) {
      b.addEventListener('click', function () {
        userDraftPlayer(b.getAttribute('data-md-draft'));
      });
    });
    _host.querySelectorAll('[data-md-queue]').forEach(function (b) {
      b.addEventListener('click', function () {
        toggleQueue(b.getAttribute('data-md-queue'));
      });
    });

    // Recap actions
    var simSeasonBtn = _host.querySelector('#md-sim-season-btn');
    if (simSeasonBtn) simSeasonBtn.addEventListener('click', handoffToSeasonSim);
    var copyBtn = _host.querySelector('#md-copy-btn');
    if (copyBtn) copyBtn.addEventListener('click', copyRosterText);
    var viewBoardBtn = _host.querySelector('#md-view-board-btn');
    if (viewBoardBtn) viewBoardBtn.addEventListener('click', function () {
      _state.activeTab = _state.activeTab === 'board' ? 'players' : 'board';
      render();
    });
  }

  function mount(hostEl) {
    if (!hostEl) return;
    _host = hostEl;
    loadSlotStrategy().then(function (d) {
      _state.slotStrat = d;
      if (_state.phase === 'setup') render();
    });
    render();
  }

  var VaultMockDraft = {
    FORMATS: FORMATS,
    mount: mount,
    getState: function () { return _state; },
    startDraft: startDraft,
    simToMyPick: simToMyPick,
    finishSim: finishSim,
    undoToLastMyPick: undoToLastMyPick,
    loadSlotStrategy: loadSlotStrategy
  };

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    setTimeout(function () {
      try {
        var tb = document.getElementById('plist-body');
        if (tb && tb.children.length && !tb.querySelector('.dvrow-vorp') && typeof window.renderList === 'function') {
          window.renderList();
        }
      } catch (e) {}
    }, 0);
  }

  return {
    VaultDraftIntel: VaultDraftIntel,
    VaultMockDraft: VaultMockDraft
  };
});

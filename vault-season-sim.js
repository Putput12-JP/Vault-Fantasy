/* Vault Football — Pure Season Sim Monte Carlo Engine
 * Exports window.VaultSeasonSim in browser and module.exports in Node.
 * Fixes 6/4/8-team playoff bracket BYEs & re-seeding, preseason/postseason week detection,
 * balanced round-robin schedule generation, two-way trade impact simulation, and Mock Draft handoff.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.VaultSeasonSim = factory();
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* Mulberry32 deterministic PRNG for paired-seed variance reduction */
  function makeRng(seed) {
    var a = (Number(seed) >>> 0) || 1337;
    return function () {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function sampleNormal(mean, sigma, rng) {
    var fn = typeof rng === 'function' ? rng : Math.random;
    var u1 = Math.max(fn(), 1e-9);
    var u2 = fn();
    var z = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
    return Math.max(0, mean + z * sigma);
  }

  /**
   * Generate a balanced Berger round-robin schedule across `totalWeeks`.
   * Works for any even or odd number of teams.
   */
  function generateRoundRobinSchedule(rosterIds, totalWeeks) {
    var ids = (rosterIds || []).slice();
    var weeks = Math.max(1, Number(totalWeeks) || 14);
    if (ids.length < 2) return [];
    var hasGhost = ids.length % 2 === 1;
    if (hasGhost) ids.push(null);
    var n = ids.length;
    var half = n / 2;
    var fixed = ids[0];
    var rot = ids.slice(1);
    var out = [];

    for (var w = 1; w <= weeks; w++) {
      var ring = [fixed].concat(rot);
      var pairs = [];
      for (var i = 0; i < half; i++) {
        var a = ring[i];
        var b = ring[n - 1 - i];
        if (a != null && b != null) {
          pairs.push(w % 2 === 0 ? [b, a] : [a, b]);
        }
      }
      out.push({ week: w, pairs: pairs, played: false });
      // Rotate clockwise
      rot.unshift(rot.pop());
    }
    return out;
  }

  /**
   * Determine real completed regular-season week from scored matchup data.
   * Prevents preseason Week 1 (all 0 points) from being marked played,
   * and caps regular-season weeks cleanly at totalWeeks during postseason.
   */
  function detectCompletedWeek(weekScoresByWeek, lastScoredLeg, totalWeeks) {
    var maxReg = Math.max(1, Number(totalWeeks) || 14);
    var rawLeg = Number(lastScoredLeg) || 0;
    var highestScored = 0;
    var map = weekScoresByWeek || {};
    for (var w = 1; w <= maxReg; w++) {
      var ptsObj = map[w];
      if (!ptsObj) continue;
      var vals = Object.values(ptsObj);
      var hasRealScore = vals.some(function (v) { return Number(v) > 0; });
      if (hasRealScore && (rawLeg === 0 || w <= rawLeg)) {
        highestScored = w;
      }
    }
    return {
      completedWeek: highestScored,
      isPreseason: highestScored === 0,
      isPostseason: rawLeg > maxReg || (highestScored >= maxReg && rawLeg >= maxReg),
      displayWeek: Math.min(highestScored, maxReg)
    };
  }

  /**
   * Simulate a proper single-elimination, re-seeded playoff bracket.
   * Supports 2, 4, 6, 8, or any K teams:
   *  - 6-team bracket: #1 and #2 get Round 1 BYEs; R1 is #3 vs #6 and #4 vs #5;
   *    Semifinals re-seed (#1 vs lowest remaining seed, #2 vs highest remaining wildcard).
   *  - 4-team bracket: #1 vs #4, #2 vs #3 -> Finals.
   *  - 8-team bracket: #1 vs #8, #2 vs #7, #3 vs #6, #4 vs #5 -> Re-seeded Semis -> Finals.
   */
  function simulatePlayoffBracket(seeds, teamMap, sampleFn, myRosterId) {
    var list = (seeds || []).slice(); // [{ rid, seed }] sorted seed 1..K
    var K = list.length;
    if (!K) return { champRid: null, byeRids: [], finalsRids: [], beatenByMe: [] };
    if (K === 1) return { champRid: list[0].rid, byeRids: [list[0].rid], finalsRids: [list[0].rid], beatenByMe: [] };

    // Smallest power of 2 >= K
    var pow2 = 1;
    while (pow2 < K) pow2 *= 2;
    var numByes = pow2 - K;

    var byeEntries = list.slice(0, numByes);
    var playIn = list.slice(numByes);
    var byeRids = byeEntries.map(function (s) { return s.rid; });
    var beatenByMe = [];

    var playGame = function (a, b) {
      var ta = teamMap[a.rid];
      var tb = teamMap[b.rid];
      var sa = sampleFn(ta ? ta.mean : 100, ta ? ta.sigma : 16);
      var sb = sampleFn(tb ? tb.mean : 100, tb ? tb.sigma : 16);
      var winner = sa >= sb ? a : b;
      var loser = winner === a ? b : a;
      if (myRosterId != null && winner.rid === myRosterId && teamMap[loser.rid]) {
        beatenByMe.push(teamMap[loser.rid].name);
      }
      return winner;
    };

    // Round 1 (Wildcard / Opening round): pair highest vs lowest among playIn
    var survivors = byeEntries.slice();
    var m = playIn.length;
    for (var i = 0; i < Math.floor(m / 2); i++) {
      survivors.push(playGame(playIn[i], playIn[m - 1 - i]));
    }
    if (m % 2 === 1) {
      survivors.push(playIn[Math.floor(m / 2)]);
    }

    var finalsRids = [];
    // Subsequent rounds: always re-seed ascending by original seed, pair highest vs lowest
    while (survivors.length > 1) {
      survivors.sort(function (a, b) { return a.seed - b.seed; });
      if (survivors.length === 2) {
        finalsRids = [survivors[0].rid, survivors[1].rid];
      }
      var next = [];
      var len = survivors.length;
      for (var j = 0; j < Math.floor(len / 2); j++) {
        next.push(playGame(survivors[j], survivors[len - 1 - j]));
      }
      if (len % 2 === 1) next.push(survivors[Math.floor(len / 2)]);
      survivors = next;
    }

    if (!finalsRids.length && K === 2) {
      finalsRids = [list[0].rid, list[1].rid];
    }

    return {
      champRid: survivors[0] ? survivors[0].rid : null,
      byeRids: byeRids,
      finalsRids: finalsRids,
      beatenByMe: beatenByMe
    };
  }

  /**
   * Run full N-season Monte Carlo simulation.
   */
  function runMonteCarlo(teams, schedule, opts) {
    opts = opts || {};
    var n = Math.max(1, Number(opts.n) || 1000);
    var nTeams = (teams || []).length;
    var playoffTeams = Math.max(2, Math.min(nTeams, Number(opts.playoffTeams) || (nTeams >= 10 ? 6 : 4)));
    var myRosterId = opts.myRosterId != null ? opts.myRosterId : null;
    var rng = opts.seed != null ? makeRng(opts.seed) : (typeof opts.rng === 'function' ? opts.rng : Math.random);
    var sampleFn = function (m, s) { return sampleNormal(m, s, rng); };

    var teamMap = {};
    var totals = {};
    teams.forEach(function (t) {
      teamMap[t.rosterId] = t;
      totals[t.rosterId] = {
        playoff: 0, bye: 0, finals: 0, champ: 0,
        finSum: 0, winSum: 0, champSeedSum: 0,
        champBeatenNames: [],
        finDist: new Array(nTeams).fill(0),
        winDist: {}
      };
    });

    var unplayed = (schedule || []).filter(function (wk) { return !wk.played; });

    for (var sim = 0; sim < n; sim++) {
      var rec = {};
      for (var ti = 0; ti < nTeams; ti++) {
        var tm = teams[ti];
        rec[tm.rosterId] = { rid: tm.rosterId, wins: tm.wins || 0, losses: tm.losses || 0, pf: tm.pf || 0 };
      }

      for (var wi = 0; wi < unplayed.length; wi++) {
        var pairs = unplayed[wi].pairs || [];
        for (var pi = 0; pi < pairs.length; pi++) {
          var a = pairs[pi][0], b = pairs[pi][1];
          var ta = teamMap[a], tb = teamMap[b];
          if (!ta || !tb) continue;
          var sa = sampleFn(ta.mean, ta.sigma);
          var sb = sampleFn(tb.mean, tb.sigma);
          if (sa >= sb) {
            rec[a].wins++; rec[a].pf += sa;
            rec[b].losses++; rec[b].pf += sb;
          } else {
            rec[b].wins++; rec[b].pf += sb;
            rec[a].losses++; rec[a].pf += sa;
          }
        }
      }

      var sorted = Object.values(rec).sort(function (a, b) {
        return (b.wins - a.wins) || (b.pf - a.pf);
      });

      for (var idx = 0; idx < sorted.length; idx++) {
        var row = sorted[idx];
        var T = totals[row.rid];
        T.finSum += idx + 1;
        T.winSum += row.wins;
        if (idx < nTeams) T.finDist[idx]++;
        var wkKey = Math.round(row.wins);
        T.winDist[wkKey] = (T.winDist[wkKey] || 0) + 1;
        if (idx < playoffTeams) T.playoff++;
      }

      var pfSeeds = sorted.slice(0, playoffTeams).map(function (t, i) {
        return { rid: t.rid, seed: i + 1 };
      });
      var mySeedObj = pfSeeds.find(function (s) { return s.rid === myRosterId; });
      var br = simulatePlayoffBracket(pfSeeds, teamMap, sampleFn, myRosterId);

      for (var bi = 0; bi < br.byeRids.length; bi++) {
        if (totals[br.byeRids[bi]]) totals[br.byeRids[bi]].bye++;
      }
      for (var fi = 0; fi < br.finalsRids.length; fi++) {
        if (totals[br.finalsRids[fi]]) totals[br.finalsRids[fi]].finals++;
      }
      if (br.champRid != null && totals[br.champRid]) {
        totals[br.champRid].champ++;
        if (br.champRid === myRosterId && mySeedObj) {
          totals[br.champRid].champSeedSum += mySeedObj.seed;
          br.beatenByMe.forEach(function (nm) { totals[br.champRid].champBeatenNames.push(nm); });
        }
      }
    }

    var out = {};
    teams.forEach(function (t) {
      var r = totals[t.rosterId];
      var beatMap = {};
      r.champBeatenNames.forEach(function (nm) { beatMap[nm] = (beatMap[nm] || 0) + 1; });
      var topBeaten = Object.entries(beatMap).sort(function (a, b) { return b[1] - a[1]; })[0];
      out[t.rosterId] = {
        playoffPct: Math.round((r.playoff / n) * 100),
        byePct: Math.round((r.bye / n) * 100),
        finalsPct: Math.round((r.finals / n) * 100),
        champPct: Math.round((r.champ / n) * 100),
        avgWins: (r.winSum / n).toFixed(1),
        avgFinish: (r.finSum / n).toFixed(1),
        finishDist: r.finDist.map(function (c) { return c / n; }),
        winDist: r.winDist,
        simN: n,
        topBeaten: topBeaten ? topBeaten[0] : null,
        avgChampSeed: r.champ > 0 ? (r.champSeedSum / r.champ).toFixed(1) : null
      };
    });
    return out;
  }

  /**
   * Compute optimal starting lineup total value honoring league roster_positions.
   */
  function starterLineupValue(players, rosterPositions) {
    var slots = (Array.isArray(rosterPositions) && rosterPositions.length)
      ? rosterPositions.filter(function (s) {
          return /^(QB|RB|WR|TE|FLEX|SUPER_FLEX|WRRB_FLEX|REC_FLEX|WRRB_TE|RB_WR|WR_TE)$/.test(String(s || ''));
        })
      : ['QB', 'RB', 'RB', 'WR', 'WR', 'TE', 'FLEX', 'FLEX'];
    if (!slots.length) slots = ['QB', 'RB', 'RB', 'WR', 'WR', 'TE', 'FLEX', 'FLEX'];

    var pool = (players || []).slice().sort(function (a, b) {
      return (Number(b.val != null ? b.val : b.value) || 0) - (Number(a.val != null ? a.val : a.value) || 0);
    });
    var used = new Set();

    // Fill strict single-position slots first, then flex slots, then superflex
    var order = ['QB', 'RB', 'WR', 'TE', 'RB_WR', 'WRRB_FLEX', 'REC_FLEX', 'WR_TE', 'FLEX', 'WRRB_TE', 'SUPER_FLEX'];
    var sortedSlots = slots.slice().sort(function (a, b) {
      var ia = order.indexOf(a); if (ia < 0) ia = 50;
      var ib = order.indexOf(b); if (ib < 0) ib = 50;
      return ia - ib;
    });

    var allowedFor = function (slot) {
      if (slot === 'QB' || slot === 'RB' || slot === 'WR' || slot === 'TE') return [slot];
      if (slot === 'RB_WR' || slot === 'WRRB_FLEX') return ['RB', 'WR'];
      if (slot === 'REC_FLEX' || slot === 'WR_TE') return ['WR', 'TE'];
      if (slot === 'SUPER_FLEX') return ['QB', 'RB', 'WR', 'TE'];
      return ['RB', 'WR', 'TE'];
    };

    var total = 0;
    sortedSlots.forEach(function (slot) {
      var allowed = allowedFor(slot);
      for (var i = 0; i < pool.length; i++) {
        if (used.has(i)) continue;
        if (allowed.indexOf(pool[i].pos) >= 0) {
          used.add(i);
          total += Number(pool[i].val != null ? pool[i].val : pool[i].value) || 0;
          break;
        }
      }
    });
    return total;
  }

  /**
   * Accurate Two-Way Trade Impact Evaluator:
   *  - Computes actual optimal starting lineup delta for BOTH teams (respecting Superflex/Flex).
   *  - Shifts BOTH teams' weekly scoring means and re-simulates with a matched paired seed.
   */
  function evaluateTwoWayTrade(teams, schedule, myPlayers, oppPlayers, sendPlayers, getPlayers, opts) {
    opts = opts || {};
    var myRid = opts.myRosterId;
    var oppRid = opts.oppRosterId;
    var slots = opts.rosterPositions || null;
    var simN = Number(opts.simN) || 500;
    var seed = opts.seed != null ? opts.seed : 20261230;
    var playoffTeams = opts.playoffTeams || 6;

    var sendSet = new Set((sendPlayers || []).map(function (p) { return p.name; }));
    var getSet = new Set((getPlayers || []).map(function (p) { return p.name; }));

    var oldMySt = starterLineupValue(myPlayers, slots);
    var newMyPool = myPlayers.filter(function (p) { return !sendSet.has(p.name); }).concat(getPlayers || []);
    var newMySt = starterLineupValue(newMyPool, slots);

    var oldOppSt = starterLineupValue(oppPlayers, slots);
    var newOppPool = oppPlayers.filter(function (p) { return !getSet.has(p.name); }).concat(sendPlayers || []);
    var newOppSt = starterLineupValue(newOppPool, slots);

    var myStarterDelta = newMySt - oldMySt;
    var oppStarterDelta = newOppSt - oldOppSt;

    // Convert starter lineup value delta to weekly points shift (calibrated: ~1.1 pts per 1,000 starter val, capped ±7.5)
    var toShift = function (dv) {
      if (!dv) return 0;
      return Math.max(-7.5, Math.min(7.5, (dv / 1000) * 1.15));
    };
    var myShift = toShift(myStarterDelta);
    var oppShift = toShift(oppStarterDelta);

    var base = opts.baseResults || runMonteCarlo(teams, schedule, {
      n: simN, playoffTeams: playoffTeams, myRosterId: myRid, seed: seed
    });

    var altTeams = teams.map(function (t) {
      if (t.rosterId === myRid) return Object.assign({}, t, { mean: Math.max(60, t.mean + myShift) });
      if (t.rosterId === oppRid) return Object.assign({}, t, { mean: Math.max(60, t.mean + oppShift) });
      return t;
    });

    var alt = runMonteCarlo(altTeams, schedule, {
      n: simN, playoffTeams: playoffTeams, myRosterId: myRid, seed: seed
    });

    var myBase = base[myRid] || { playoffPct: 0, champPct: 0, byePct: 0 };
    var myAlt = alt[myRid] || { playoffPct: 0, champPct: 0, byePct: 0 };
    var oppBase = base[oppRid] || { playoffPct: 0, champPct: 0, byePct: 0 };
    var oppAlt = alt[oppRid] || { playoffPct: 0, champPct: 0, byePct: 0 };

    return {
      myStarterDelta: Math.round(myStarterDelta),
      oppStarterDelta: Math.round(oppStarterDelta),
      myShift: Math.round(myShift * 10) / 10,
      oppShift: Math.round(oppShift * 10) / 10,
      playoffDelta: myAlt.playoffPct - myBase.playoffPct,
      champDelta: myAlt.champPct - myBase.champPct,
      byeDelta: myAlt.byePct - myBase.byePct,
      oppPlayoffDelta: oppAlt.playoffPct - oppBase.playoffPct,
      oppChampDelta: oppAlt.champPct - oppBase.champPct
    };
  }

  /**
   * Build a complete Season Sim league context from a completed Mock Draft payload.
   */
  function buildMockDraftContext(payload, calBand) {
    if (!payload || !Array.isArray(payload.teams) || !payload.teams.length) return null;
    var nTeams = payload.teams.length;
    var isSf = !!payload.isSuperflex;
    var totalWeeks = 14;
    var playoffStart = 15;
    var playoffTeams = nTeams >= 10 ? 6 : 4;
    var rosterPositions = isSf
      ? ['QB', 'RB', 'RB', 'WR', 'WR', 'TE', 'FLEX', 'SUPER_FLEX']
      : ['QB', 'RB', 'RB', 'WR', 'WR', 'TE', 'FLEX', 'FLEX'];
    var band = calBand || { floor: 92, ceil: 118 };

    var rosters = [];
    var users = [];
    var teams = [];
    var pidNamePairs = [];

    payload.teams.forEach(function (t, idx) {
      var rid = idx + 1;
      var ownerId = 'mock_owner_' + rid;
      var players = (t.roster || []).map(function (p, pi) {
        var pid = (p.sleeperId && String(p.sleeperId)) || ('mock_' + rid + '_' + pi);
        pidNamePairs.push([pid, p.name]);
        return { pid: pid, name: p.name, pos: p.pos, val: Number(p.value) || 0 };
      });
      var starterVal = starterLineupValue(players, rosterPositions);
      var rosterVal = players.reduce(function (s, p) { return s + p.val; }, 0);
      rosters.push({
        roster_id: rid,
        owner_id: ownerId,
        players: players.map(function (p) { return p.pid; }),
        starters: players.slice(0, 8).map(function (p) { return p.pid; }),
        settings: { wins: 0, losses: 0, fpts: 0, fpts_decimal: 0 }
      });
      users.push({
        user_id: ownerId,
        display_name: t.name || ('Team ' + rid),
        username: t.name || ('Team ' + rid),
        metadata: { team_name: t.name || ('Team ' + rid) }
      });
      teams.push({
        rosterId: rid,
        ownerId: ownerId,
        name: t.name || ('Team ' + rid),
        isMe: !!t.isUser,
        wins: 0,
        losses: 0,
        pf: 0,
        scores: [],
        histMean: 0,
        mean: 105,
        sigma: 16,
        starterVal: starterVal,
        rosterVal: rosterVal,
        valRank: 0
      });
    });

    // Rank by starter strength (75% starters + 25% total depth) and project onto calibrated band
    var sorted = teams.slice().sort(function (a, b) {
      return (b.starterVal * 0.75 + b.rosterVal * 0.25) - (a.starterVal * 0.75 + a.rosterVal * 0.25);
    });
    sorted.forEach(function (t, idx) {
      t.valRank = idx + 1;
      var pct = nTeams > 1 ? 1 - idx / (nTeams - 1) : 0.5;
      t._valMean = band.floor + pct * (band.ceil - band.floor);
      t.mean = t._valMean;
      t.sigma = 16;
    });

    var schedule = generateRoundRobinSchedule(teams.map(function (t) { return t.rosterId; }), totalWeeks);
    var myTeam = teams.find(function (t) { return t.isMe; }) || teams[0];
    var recVal = payload.scoring === 'std' ? 0 : payload.scoring === 'half' ? 0.5 : 1;

    return {
      leagueInfo: {
        league_id: 'mock_' + (payload.createdAt || Date.now()),
        name: 'Mock Draft (' + nTeams + 'T ' + (payload.formatLabel || 'PPR') + ')',
        platform: 'mock',
        roster_positions: rosterPositions,
        scoring_settings: { rec: recVal },
        settings: {
          playoff_week_start: playoffStart,
          playoff_teams: playoffTeams,
          last_scored_leg: 0
        }
      },
      rosters: rosters,
      users: users,
      teams: teams,
      schedule: schedule,
      weekResults: [],
      pidNamePairs: pidNamePairs,
      myRosterId: myTeam ? myTeam.rosterId : 1,
      currentWeek: 0,
      completedWeek: 0,
      isPreseason: true,
      isPostseason: false,
      playoffStart: playoffStart,
      totalWeeks: totalWeeks,
      playoffTeams: playoffTeams
    };
  }

  return {
    makeRng: makeRng,
    sampleNormal: sampleNormal,
    generateRoundRobinSchedule: generateRoundRobinSchedule,
    detectCompletedWeek: detectCompletedWeek,
    simulatePlayoffBracket: simulatePlayoffBracket,
    runMonteCarlo: runMonteCarlo,
    starterLineupValue: starterLineupValue,
    evaluateTwoWayTrade: evaluateTwoWayTrade,
    buildMockDraftContext: buildMockDraftContext
  };
});

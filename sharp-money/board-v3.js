/* Sharp Money Board V3: priced slate scanner, decision-first game breakdown, and filtered +EV feed.
   Standalone module wired into sharp-money/index.html (window.VaultBoard) and exportable in Node for unit tests.
   Rules:
   - Never invent a number: show stored fields or exact arithmetic on stored fields, omit missing values cleanly.
   - Sharp money, stale numbers, and Vault model lines are context only (never ranked as bet signals).
   - Client-side moneyline outlier guard mirrors dropBadBookLines in scripts/fetch-sharp-money.mjs so a
     period-mismatched book quote (e.g., 1Q/1H ML mixed into full-game ML) never surfaces as +EV or Best US Book. */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.VaultBoard = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  var CT = { timeZone: 'America/Chicago' };
  var SPORT_LBL = { nfl: 'NFL', cfb: 'CFB', nba: 'NBA', cbb: 'CBB' };
  var BOOK_ABBR = {
    DraftKings: 'DK', FanDuel: 'FD', BetMGM: 'MGM', BetRivers: 'BR', bet365: '365',
    Caesars: 'CZR', Fanatics: 'FAN', ESPNBet: 'ESPN', Circa: 'CIR', Novig: 'NOV'
  };
  var MKT_LBL = { sp: 'Spread', tot: 'Total', ml: 'Moneyline' };

  /* ---------- exact odds & formatting helpers ---------- */
  function imp(a) {
    if (a == null || !isFinite(a) || a === 0) return null;
    return a > 0 ? 100 / (a + 100) : -a / (-a + 100);
  }
  function devig(a, b) {
    var pa = imp(a), pb = imp(b);
    if (pa == null || pb == null || pa + pb <= 0) return null;
    return [pa / (pa + pb), pb / (pa + pb)];
  }
  function probToAm(p) {
    if (p == null || !isFinite(p) || p <= 0.001 || p >= 0.999) return null;
    return p >= 0.5 ? Math.round(-100 * p / (1 - p)) : Math.round(100 * (1 - p) / p);
  }
  function am(n) {
    if (n == null || !isFinite(n)) return '-';
    var r = Math.round(n);
    return (r > 0 ? '+' : '') + r;
  }
  function fmtNum(n) {
    if (n == null || !isFinite(n)) return '-';
    var s = Number(n).toFixed(1).replace(/\.0$/, '');
    return n > 0 ? '+' + s : s === '-0' ? '0' : s;
  }
  function fmtTot(n) {
    if (n == null || !isFinite(n)) return '-';
    return Number(n).toFixed(1).replace(/\.0$/, '');
  }
  function fmtCents(p) {
    if (p == null || !isFinite(p)) return '-';
    return Math.round(p * 100) + '\u00A2';
  }
  function evPct(fairProb, oddsAm) {
    var bp = imp(oddsAm);
    if (fairProb == null || bp == null || bp <= 0) return null;
    return fairProb / bp - 1;
  }
  function fmtEv(ev) {
    if (ev == null || !isFinite(ev)) return '-';
    var p = ev * 100;
    return (p > 0 ? '+' : '') + p.toFixed(1) + '%';
  }
  function fmtUsd(n) {
    if (n == null || !isFinite(n) || n <= 0) return '$0';
    if (n >= 1e6) return '$' + (n / 1e6).toFixed(1) + 'M';
    if (n >= 1e3) return '$' + (n / 1e3).toFixed(n >= 1e4 ? 0 : 1) + 'k';
    return '$' + Math.round(n);
  }
  function shortBook(b) {
    return BOOK_ABBR[b] || b || '-';
  }
  function whenCT(ts) {
    if (ts == null || !isFinite(ts)) return '-';
    try {
      return new Date(ts * 1000).toLocaleString('en-US', Object.assign({
        weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'
      }, CT)).replace(/\u202F/g, ' ') + ' CT';
    } catch (_) {
      return '-';
    }
  }
  function shortTimeCT(ts, nowSec) {
    if (ts == null || !isFinite(ts)) return '-';
    try {
      var d = new Date(ts * 1000);
      var today = new Date((nowSec || Date.now() / 1000) * 1000);
      var sameDay = d.toLocaleDateString('en-US', CT) === today.toLocaleDateString('en-US', CT);
      if (sameDay) {
        return d.toLocaleTimeString('en-US', Object.assign({ hour: 'numeric', minute: '2-digit' }, CT)).replace(/\u202F/g, ' ');
      }
      return d.toLocaleString('en-US', Object.assign({ weekday: 'short', hour: 'numeric', minute: '2-digit' }, CT)).replace(/\u202F/g, ' ');
    } catch (_) {
      return '-';
    }
  }
  function ageStr(ts, nowSec) {
    if (ts == null || !isFinite(ts)) return '-';
    var s = Math.max(0, Math.round((nowSec || Date.now() / 1000) - ts));
    if (s < 60) return s + 's';
    if (s < 3600) return Math.round(s / 60) + 'm';
    if (s < 86400) return Math.round(s / 3600) + 'h';
    return Math.round(s / 86400) + 'd';
  }
  function median(arr) {
    if (!arr.length) return null;
    var s = arr.slice().sort(function (a, b) { return a - b; });
    var m = Math.floor(s.length / 2);
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  /* ---------- client-side moneyline outlier guard (mirrors scripts/fetch-sharp-money.mjs) ---------- */
  function badMlBooks(g) {
    var bad = new Set();
    if (!g || !g.soft) return bad;
    var soft = g.soft;
    var probs = [];
    Object.keys(soft).forEach(function (bk) {
      var ml = soft[bk] && soft[bk].ml;
      if (!ml || ml.home == null || ml.away == null) return;
      var dv = devig(ml.home, ml.away);
      if (dv) probs.push({ bk: bk, p: dv[0] });
    });
    if (!probs.length) return bad;

    var pinDv = g.pin && g.pin.ml && g.pin.ml.home != null && g.pin.ml.away != null
      ? devig(g.pin.ml.home, g.pin.ml.away) : null;
    var refP = pinDv ? pinDv[0] : (probs.length >= 3 ? median(probs.map(function (x) { return x.p; })) : null);

    probs.forEach(function (entry) {
      if (refP != null && Math.abs(entry.p - refP) > 0.08) {
        bad.add(entry.bk);
        return;
      }
      var others = probs.filter(function (o) { return o.bk !== entry.bk; }).map(function (o) { return o.p; });
      if (others.length >= 3) {
        var lo = Math.min.apply(null, others);
        var hi = Math.max.apply(null, others);
        var med = median(others);
        if (hi - lo <= 0.035 && Math.abs(entry.p - med) > 0.04) {
          bad.add(entry.bk);
        }
      }
    });
    return bad;
  }

  function cleanSoft(g) {
    if (!g || !g.soft) return {};
    var bad = badMlBooks(g);
    var out = {};
    Object.keys(g.soft).forEach(function (bk) {
      var b = g.soft[bk];
      if (!b) return;
      if (bad.has(bk)) {
        var copy = {};
        if (b.sp) copy.sp = b.sp;
        if (b.tot) copy.tot = b.tot;
        if (copy.sp || copy.tot) out[bk] = copy;
      } else {
        out[bk] = b;
      }
    });
    return out;
  }

  function cleanBehind(g) {
    if (!g || !Array.isArray(g.behind) || !g.behind.length) return [];
    var bad = badMlBooks(g);
    return g.behind
      .filter(function (x) { return x && !(x.m === 'ml' && bad.has(x.book)); })
      .slice()
      .sort(function (a, b) { return (b.ev || 0) - (a.ev || 0); });
  }

  /* ---------- line movement & whole-market Reverse Line Movement (RLM) ---------- */
  function moveInfo(g) {
    var spOpen = g && g.open && g.open.sp ? g.open.sp.line : null;
    var spNow = g && g.pin && g.pin.sp ? g.pin.sp.line : (g && g.consensus && g.consensus.sp ? g.consensus.sp.line : null);
    var totOpen = g && g.open && g.open.tot ? g.open.tot.line : null;
    var totNow = g && g.pin && g.pin.tot ? g.pin.tot.line : (g && g.consensus && g.consensus.tot ? g.consensus.tot.line : null);
    var spDelta = spOpen != null && spNow != null ? +(spNow - spOpen).toFixed(1) : 0;
    var totDelta = totOpen != null && totNow != null ? +(totNow - totOpen).toFixed(1) : 0;
    var moved = Math.abs(spDelta) >= 0.5 || Math.abs(totDelta) >= 1.0;
    return {
      spOpen: spOpen, spNow: spNow, spDelta: spDelta,
      totOpen: totOpen, totNow: totNow, totDelta: totDelta,
      moved: moved,
      moveMag: Math.abs(spDelta) + Math.abs(totDelta) * 0.5
    };
  }

  /* Whole-market line moves & RLM (Context only, never a standalone bet signal).
     Compares Pinnacle open -> current against US sportsbook ticket/money splits and checks
     whether any cleaned US book still hangs a better number/price behind the move. */
  function marketMoves(g) {
    if (!g) return [];
    var O = g.open || {}, P = g.pin || {}, C = g.consensus || {}, S = g.splits || {};
    var cs = cleanSoft(g);
    var awayAbbr = (g.away && (g.away.abbr || g.away.short)) || 'Away';
    var homeAbbr = (g.home && (g.home.abbr || g.home.short)) || 'Home';
    var out = [];

    function attachSplits(m, moveSide, otherSide) {
      var sp = S[m];
      var ms = sp && sp[moveSide], os = sp && sp[otherSide];
      var pubOnOther = os && os.t != null ? Number(os.t) : null;
      var moveBets = ms && ms.t != null ? Number(ms.t) : null;
      var moveMoney = ms && ms.m != null ? Number(ms.m) : null;
      var moneyGap = moveMoney != null && moveBets != null ? +(moveMoney - moveBets).toFixed(0) : null;
      return {
        pubOnOther: pubOnOther,
        moveBets: moveBets,
        moveMoney: moveMoney,
        moneyGap: moneyGap,
        isRlm: pubOnOther != null && pubOnOther >= 60,
        isMoneyDiv: moneyGap != null && moneyGap >= 10
      };
    }

    /* 1. Spread */
    var spNow = P.sp && P.sp.line != null ? Number(P.sp.line) : (C.sp && C.sp.line != null ? Number(C.sp.line) : null);
    var spOpen = O.sp && O.sp.line != null ? Number(O.sp.line) : null;
    if (spOpen != null && spNow != null) {
      var spDelta = +(spNow - spOpen).toFixed(1);
      if (Math.abs(spDelta) >= 0.5) {
        var spSide = spDelta < 0 ? 'home' : 'away';
        var spOther = spSide === 'home' ? 'away' : 'home';
        var spBehind = [];
        Object.keys(cs).forEach(function (bk) {
          var b = cs[bk] && cs[bk].sp;
          if (!b || b.line == null) return;
          var gap = spSide === 'home' ? +(b.line - spNow).toFixed(1) : +(spNow - b.line).toFixed(1);
          if (gap >= 0.5) {
            var lnForSide = spSide === 'home' ? b.line : -b.line;
            spBehind.push({
              book: bk,
              abbr: shortBook(bk),
              line: lnForSide,
              price: b[spSide],
              gapPts: gap,
              quote: shortBook(bk) + ' ' + (spSide === 'home' ? homeAbbr : awayAbbr) + ' ' + fmtNum(lnForSide) + (b[spSide] != null ? ' ' + am(b[spSide]) : '')
            });
          }
        });
        spBehind.sort(function (a, b) { return b.gapPts - a.gapPts || ((imp(a.price) || 1) - (imp(b.price) || 1)); });
        var spSp = attachSplits('sp', spSide, spOther);
        out.push({
          m: 'sp',
          label: 'Spread',
          refSrc: P.sp ? 'Pinnacle' : 'Consensus',
          moveSide: spSide,
          otherSide: spOther,
          moveSideLabel: (spSide === 'home' ? homeAbbr : awayAbbr) + ' ' + fmtNum(spSide === 'home' ? spNow : -spNow),
          shortTag: (spSide === 'home' ? homeAbbr : awayAbbr) + ' ' + fmtNum(spSide === 'home' ? spNow : -spNow),
          otherSideLabel: spOther === 'home' ? homeAbbr : awayAbbr,
          moveText: homeAbbr + ' ' + fmtNum(spOpen) + ' to ' + fmtNum(spNow) + ' (' + fmtNum(spDelta) + ')',
          mag: Math.abs(spDelta),
          limit: P.lim ? P.lim.sp : null,
          bets: g.bets || null,
          pubOnOther: spSp.pubOnOther,
          moveBets: spSp.moveBets,
          moveMoney: spSp.moveMoney,
          moneyGap: spSp.moneyGap,
          isRlm: spSp.isRlm,
          isMoneyDiv: spSp.isMoneyDiv,
          behindBooks: spBehind,
          pricedIn: spBehind.length === 0
        });
      }
    }

    /* 2. Total */
    var totNow = P.tot && P.tot.line != null ? Number(P.tot.line) : (C.tot && C.tot.line != null ? Number(C.tot.line) : null);
    var totOpen = O.tot && O.tot.line != null ? Number(O.tot.line) : null;
    if (totOpen != null && totNow != null) {
      var totDelta = +(totNow - totOpen).toFixed(1);
      if (Math.abs(totDelta) >= 1.0) {
        var totSide = totDelta > 0 ? 'over' : 'under';
        var totOther = totSide === 'over' ? 'under' : 'over';
        var totBehind = [];
        Object.keys(cs).forEach(function (bk) {
          var b = cs[bk] && cs[bk].tot;
          if (!b || b.line == null) return;
          var gap = totSide === 'over' ? +(totNow - b.line).toFixed(1) : +(b.line - totNow).toFixed(1);
          if (gap >= 0.5) {
            totBehind.push({
              book: bk,
              abbr: shortBook(bk),
              line: b.line,
              price: b[totSide],
              gapPts: gap,
              quote: shortBook(bk) + ' ' + (totSide === 'over' ? 'Over ' : 'Under ') + fmtTot(b.line) + (b[totSide] != null ? ' ' + am(b[totSide]) : '')
            });
          }
        });
        totBehind.sort(function (a, b) { return b.gapPts - a.gapPts || ((imp(a.price) || 1) - (imp(b.price) || 1)); });
        var totSp = attachSplits('tot', totSide, totOther);
        out.push({
          m: 'tot',
          label: 'Total',
          refSrc: P.tot ? 'Pinnacle' : 'Consensus',
          moveSide: totSide,
          otherSide: totOther,
          moveSideLabel: (totSide === 'over' ? 'Over ' : 'Under ') + fmtTot(totNow),
          shortTag: (totSide === 'over' ? 'O ' : 'U ') + fmtTot(totNow),
          otherSideLabel: totOther === 'over' ? 'Over' : 'Under',
          moveText: fmtTot(totOpen) + ' to ' + fmtTot(totNow) + ' (' + fmtNum(totDelta) + ')',
          mag: Math.abs(totDelta) * 0.5,
          limit: P.lim ? P.lim.tot : null,
          bets: g.bets || null,
          pubOnOther: totSp.pubOnOther,
          moveBets: totSp.moveBets,
          moveMoney: totSp.moveMoney,
          moneyGap: totSp.moneyGap,
          isRlm: totSp.isRlm,
          isMoneyDiv: totSp.isMoneyDiv,
          behindBooks: totBehind,
          pricedIn: totBehind.length === 0
        });
      }
    }

    /* 3. Moneyline (fair win-prob shift >= 3 percentage points) */
    var mlNowObj = P.ml && P.ml.home != null && P.ml.away != null ? P.ml : (C.ml && C.ml.home != null && C.ml.away != null ? C.ml : null);
    var mlOpenObj = O.ml && O.ml.home != null && O.ml.away != null ? O.ml : null;
    if (mlOpenObj && mlNowObj) {
      var oDv = devig(mlOpenObj.away, mlOpenObj.home);
      var nDv = devig(mlNowObj.away, mlNowObj.home);
      if (oDv && nDv) {
        var homeShift = nDv[1] - oDv[1];
        if (Math.abs(homeShift) >= 0.03) {
          var mlSide = homeShift > 0 ? 'home' : 'away';
          var mlOther = mlSide === 'home' ? 'away' : 'home';
          var openP = mlSide === 'home' ? oDv[1] : oDv[0];
          var nowP = mlSide === 'home' ? nDv[1] : nDv[0];
          var mlBehind = [];
          Object.keys(cs).forEach(function (bk) {
            var b = cs[bk] && cs[bk].ml;
            if (!b || b[mlSide] == null) return;
            var ev = evPct(nowP, b[mlSide]);
            if (ev != null && ev >= 0.005) {
              mlBehind.push({
                book: bk,
                abbr: shortBook(bk),
                price: b[mlSide],
                ev: ev,
                quote: shortBook(bk) + ' ' + (mlSide === 'home' ? homeAbbr : awayAbbr) + ' ML ' + am(b[mlSide]) + ' (' + fmtEv(ev) + ')'
              });
            }
          });
          mlBehind.sort(function (a, b) { return (b.ev || 0) - (a.ev || 0); });
          var mlSp = attachSplits('ml', mlSide, mlOther);
          out.push({
            m: 'ml',
            label: 'Moneyline',
            refSrc: P.ml ? 'Pinnacle' : 'Consensus',
            moveSide: mlSide,
            otherSide: mlOther,
            moveSideLabel: (mlSide === 'home' ? homeAbbr : awayAbbr) + ' ML',
            shortTag: (mlSide === 'home' ? homeAbbr : awayAbbr) + ' ML',
            otherSideLabel: mlOther === 'home' ? homeAbbr : awayAbbr,
            moveText: (mlSide === 'home' ? homeAbbr : awayAbbr) + ' ' + Math.round(openP * 100) + '% to ' + Math.round(nowP * 100) + '% (+' + Math.abs(Math.round(homeShift * 100)) + ' pts)',
            mag: Math.abs(homeShift) * 20,
            limit: P.lim ? P.lim.ml : null,
            bets: g.bets || null,
            pubOnOther: mlSp.pubOnOther,
            moveBets: mlSp.moveBets,
            moveMoney: mlSp.moveMoney,
            moneyGap: mlSp.moneyGap,
            isRlm: mlSp.isRlm,
            isMoneyDiv: mlSp.isMoneyDiv,
            behindBooks: mlBehind,
            pricedIn: mlBehind.length === 0
          });
        }
      }
    }

    /* Sort RLM spots first, then behind-book availability, then move magnitude */
    out.sort(function (a, b) {
      if (a.isRlm !== b.isRlm) return a.isRlm ? -1 : 1;
      var ba = a.behindBooks.length > 0 ? 1 : 0, bb = b.behindBooks.length > 0 ? 1 : 0;
      if (ba !== bb) return bb - ba;
      return b.mag - a.mag;
    });
    return out;
  }

  function rlmSummary(g) {
    var moves = marketMoves(g);
    var rlmMoves = moves.filter(function (x) { return x.isRlm; });
    return {
      moves: moves,
      rlmMoves: rlmMoves,
      hasRlm: rlmMoves.length > 0,
      topRlm: rlmMoves[0] || null
    };
  }

  /* ---------- match live V2 Plays to games ---------- */
  function normTeam(s) {
    return String(s || '').trim().toUpperCase();
  }
  function playsByGame(D, built) {
    var map = {};
    var games = (D && D.games) || [];
    if (!games.length || !built) return map;
    var list = Array.isArray(built) ? built : (built.all || []);
    var byKey = {};
    games.forEach(function (g) { byKey[g.key] = g; });

    var seen = {};
    list.forEach(function (c) {
      if (!c || c.tier !== 'play') return;
      var gk = null;
      if (c.gk && byKey[c.gk]) {
        gk = c.gk;
      } else if (c.sport === 'nba' && c.matchup) {
        var aw = normTeam(c.matchup.away), hm = normTeam(c.matchup.home);
        var hits = games.filter(function (g) {
          return g.sport === 'nba' && normTeam(g.away && g.away.abbr) === aw && normTeam(g.home && g.home.abbr) === hm;
        });
        if (hits.length === 1) gk = hits[0].key;
        else if (hits.length > 1 && c.start) {
          hits.sort(function (a, b) { return Math.abs(a.start - c.start) - Math.abs(b.start - c.start); });
          if (Math.abs(hits[0].start - c.start) <= 18 * 3600) gk = hits[0].key;
        }
      } else if (c.row && c.row.team) {
        var tm = normTeam(c.row.team);
        var thits = games.filter(function (g) {
          if (c.sport && g.sport !== c.sport) return false;
          return normTeam(g.away && g.away.abbr) === tm || normTeam(g.home && g.home.abbr) === tm;
        });
        if (thits.length === 1) gk = thits[0].key;
        else if (thits.length > 1 && c.start) {
          thits.sort(function (a, b) { return Math.abs(a.start - c.start) - Math.abs(b.start - c.start); });
          if (Math.abs(thits[0].start - c.start) <= 18 * 3600) gk = thits[0].key;
        }
      }
      if (!gk) return;
      if (c.kind === 'book' && c.m === 'ml' && c.price && c.price.book && badMlBooks(byKey[gk]).has(c.price.book)) return;
      var dedupKey = gk + '|' + (c.id || c.title);
      if (seen[dedupKey]) return;
      seen[dedupKey] = true;
      (map[gk] || (map[gk] = [])).push(c);
    });

    Object.keys(map).forEach(function (k) {
      map[k].sort(function (a, b) {
        var ea = a.worst != null ? a.worst : (a.best || 0);
        var eb = b.worst != null ? b.worst : (b.best || 0);
        return eb - ea;
      });
    });
    return map;
  }

  /* ---------- game scoring, filtering, and sorting ---------- */
  function isPriced(g) {
    if (!g) return false;
    if (g.pin && (g.pin.sp || g.pin.tot || g.pin.ml)) return true;
    var cs = cleanSoft(g);
    return Object.keys(cs).some(function (k) {
      var b = cs[k];
      return b && (b.sp || b.tot || b.ml);
    });
  }

  function scoreGame(g, playsMap) {
    var plays = (playsMap && playsMap[g.key]) || [];
    var behind = cleanBehind(g);
    var stale = Array.isArray(g.stale) ? g.stale : [];
    var move = moveInfo(g);
    var rlm = rlmSummary(g);
    var priced = isPriced(g);
    var live = g.status === 'inprogress';
    var maxPlayEdge = plays.reduce(function (m, p) {
      var e = p.worst != null ? p.worst : (p.best != null ? p.best : 0);
      return Math.max(m, e);
    }, -1);
    var maxBehindEv = behind.reduce(function (m, b) {
      return Math.max(m, b.ev != null ? b.ev : 0);
    }, -1);
    return {
      plays: plays,
      behind: behind,
      stale: stale,
      move: move,
      rlm: rlm,
      priced: priced,
      live: live,
      actionable: plays.length > 0 || behind.length > 0 || stale.length > 0,
      maxPlayEdge: maxPlayEdge,
      maxBehindEv: maxBehindEv
    };
  }

  function filterGames(games, filter, playsMap) {
    return (games || []).filter(function (g) {
      var s = scoreGame(g, playsMap);
      if (filter === 'actionable') return s.actionable;
      if (filter === 'priced') return s.priced;
      if (filter === 'rlm') return s.rlm.hasRlm;
      if (filter === 'moved') return s.move.moved;
      if (filter === 'live') return s.live;
      return true;
    });
  }

  function sortGames(games, sortKey, playsMap) {
    var scored = (games || []).map(function (g) { return { g: g, s: scoreGame(g, playsMap) }; });
    scored.sort(function (a, b) {
      var sa = a.s, sb = b.s;
      if (sortKey === 'kickoff') {
        return (a.g.start || 0) - (b.g.start || 0) || (sb.priced - sa.priced);
      }
      if (sortKey === 'move') {
        return (sb.move.moveMag - sa.move.moveMag) || (sb.priced - sa.priced) || ((a.g.start || 0) - (b.g.start || 0));
      }
      /* default: 'edge' (Active V2 Plays -> +EV behind books -> Stale -> Priced -> Line move -> Kickoff) */
      var pa = sa.plays.length > 0 ? 1 : 0, pb = sb.plays.length > 0 ? 1 : 0;
      if (pa !== pb) return pb - pa;
      if (pa && sa.maxPlayEdge !== sb.maxPlayEdge) return sb.maxPlayEdge - sa.maxPlayEdge;

      var ba = sa.behind.length > 0 ? 1 : 0, bb = sb.behind.length > 0 ? 1 : 0;
      if (ba !== bb) return bb - ba;
      if (ba && sa.maxBehindEv !== sb.maxBehindEv) return sb.maxBehindEv - sa.maxBehindEv;

      var sta = sa.stale.length > 0 ? 1 : 0, stb = sb.stale.length > 0 ? 1 : 0;
      if (sta !== stb) return stb - sta;

      if (sa.priced !== sb.priced) return (sb.priced ? 1 : 0) - (sa.priced ? 1 : 0);
      if (sa.move.moveMag !== sb.move.moveMag) return sb.move.moveMag - sa.move.moveMag;
      return (a.g.start || 0) - (b.g.start || 0);
    });
    return scored.map(function (x) { return x.g; });
  }

  /* ---------- unified cross-book price matrix ---------- */
  function matchPmSide(g, m, side) {
    var mk = g && g.pm && g.pm.px && g.pm.px[m];
    if (!mk || !Array.isArray(mk.outs) || !Array.isArray(mk.px) || mk.outs.length < 2) return null;
    if (m === 'tot') {
      var idx = mk.outs.findIndex(function (o) {
        return side === 'over' ? /^over/i.test(o) : /^under/i.test(o);
      });
      return idx >= 0 ? { p: mk.px[idx], line: mk.line } : null;
    }
    var team = g[side];
    if (!team) return null;
    var keys = [team.short, team.name, team.abbr].filter(Boolean).map(function (x) { return String(x).toLowerCase(); });
    var hit = mk.outs.findIndex(function (o) {
      var lo = String(o || '').toLowerCase();
      return keys.some(function (k) { return lo === k || lo.indexOf(k) >= 0 || k.indexOf(lo) >= 0; });
    });
    if (hit < 0) return null;
    return { p: mk.px[hit], line: mk.line };
  }

  function sameLine(a, b) {
    return a != null && b != null && Math.abs(Number(a) - Number(b)) < 0.05;
  }

  function bestUsFor(cs, m, side, targetLine, fairProb) {
    var best = null;
    Object.keys(cs).forEach(function (bk) {
      var b = cs[bk] && cs[bk][m];
      if (!b) return;
      if (m === 'sp' || m === 'tot') {
        if (targetLine != null && !sameLine(b.line, targetLine)) return;
      }
      var odds = b[side];
      if (odds == null || !isFinite(odds)) return;
      var p = imp(odds);
      if (p == null) return;
      if (!best || p < best.p) {
        var ev = fairProb != null ? evPct(fairProb, odds) : null;
        best = {
          book: bk,
          abbr: shortBook(bk),
          price: odds,
          p: p,
          line: b.line != null ? b.line : null,
          ev: ev,
          beatsFair: ev != null && ev >= 0.005
        };
      }
    });
    return best;
  }

  function novigSideProb(g, m, side, targetLine) {
    var nv = g && g.nov && g.nov[m];
    if (!nv) return null;
    if ((m === 'sp' || m === 'tot') && targetLine != null && nv.line != null && !sameLine(nv.line, targetLine)) {
      return null;
    }
    var base = nv.mid != null ? nv.mid : (nv.bid != null && nv.ask != null ? (nv.bid + nv.ask) / 2 : null);
    if (base == null || !isFinite(base)) return null;
    /* In fetch-sharp-money.mjs: for ml/sp, bid/ask/mid are HOME; for tot, bid/ask/mid are OVER. */
    var isBaseSide = (m === 'tot') ? side === 'over' : side === 'home';
    var p = isBaseSide ? base : 1 - base;
    if (p <= 0.005 || p >= 0.995) return null;
    return { p: p, am: probToAm(p) };
  }

  function priceMatrix(g) {
    if (!g) return { rows: [], allUs: [], filteredMlBooks: [] };
    var cs = cleanSoft(g);
    var badMl = Array.from(badMlBooks(g));
    var P = g.pin || {};
    var O = g.open || {};
    var C = g.consensus || {};

    var spLine = P.sp ? P.sp.line : (C.sp ? C.sp.line : (O.sp ? O.sp.line : null));
    var totLine = P.tot ? P.tot.line : (C.tot ? C.tot.line : (O.tot ? O.tot.line : null));

    var spFair = P.sp ? devig(P.sp.away, P.sp.home) : null;
    var totFair = P.tot ? devig(P.tot.over, P.tot.under) : null;
    var mlFair = P.ml ? devig(P.ml.away, P.ml.home) : null;

    var awayAbbr = (g.away && (g.away.abbr || g.away.short)) || 'Away';
    var homeAbbr = (g.home && (g.home.abbr || g.home.short)) || 'Home';

    function makeRow(grp, m, side, label, openLine, openOdds, pinOdds, fairProb, targetLine) {
      var bestUs = bestUsFor(cs, m, side, targetLine, fairProb);
      var nv = novigSideProb(g, m, side, targetLine);
      var kal = null;
      if (m === 'ml' && g.kal && g.kal.px && g.kal.px[side] != null) {
        var kp = g.kal.px[side];
        if (kp > 0.005 && kp < 0.995) kal = { p: kp, am: probToAm(kp) };
      }
      var pm = null;
      var pmRaw = matchPmSide(g, m, side);
      if (pmRaw && pmRaw.p > 0.005 && pmRaw.p < 0.995) {
        var lineOk = m === 'ml' || targetLine == null || pmRaw.line == null || sameLine(Math.abs(pmRaw.line), Math.abs(targetLine));
        if (lineOk) pm = { p: pmRaw.p, am: probToAm(pmRaw.p) };
      }
      return {
        key: m + ':' + side,
        grp: grp,
        m: m,
        side: side,
        label: label,
        openLine: openLine,
        openOdds: openOdds,
        pinOdds: pinOdds,
        fairProb: fairProb,
        fairAm: fairProb != null ? probToAm(fairProb) : null,
        bestUs: bestUs,
        novig: nv,
        kalshi: kal,
        pm: pm
      };
    }

    var rows = [
      makeRow('Spread', 'sp', 'away', awayAbbr + (spLine != null ? ' ' + fmtNum(-spLine) : ' spread'),
        O.sp ? fmtNum(-O.sp.line) : null, O.sp ? O.sp.away : null, P.sp ? P.sp.away : null, spFair ? spFair[0] : null, spLine),
      makeRow('Spread', 'sp', 'home', homeAbbr + (spLine != null ? ' ' + fmtNum(spLine) : ' spread'),
        O.sp ? fmtNum(O.sp.line) : null, O.sp ? O.sp.home : null, P.sp ? P.sp.home : null, spFair ? spFair[1] : null, spLine),
      makeRow('Total', 'tot', 'over', 'Over' + (totLine != null ? ' ' + fmtTot(totLine) : ''),
        O.tot ? 'O ' + fmtTot(O.tot.line) : null, O.tot ? O.tot.over : null, P.tot ? P.tot.over : null, totFair ? totFair[0] : null, totLine),
      makeRow('Total', 'tot', 'under', 'Under' + (totLine != null ? ' ' + fmtTot(totLine) : ''),
        O.tot ? 'U ' + fmtTot(O.tot.line) : null, O.tot ? O.tot.under : null, P.tot ? P.tot.under : null, totFair ? totFair[1] : null, totLine),
      makeRow('Moneyline', 'ml', 'away', awayAbbr + ' ML',
        null, O.ml ? O.ml.away : null, P.ml ? P.ml.away : null, mlFair ? mlFair[0] : null, null),
      makeRow('Moneyline', 'ml', 'home', homeAbbr + ' ML',
        null, O.ml ? O.ml.home : null, P.ml ? P.ml.home : null, mlFair ? mlFair[1] : null, null)
    ];

    var allUs = Object.keys(cs).sort().map(function (bk) {
      var b = cs[bk];
      return {
        book: bk,
        abbr: shortBook(bk),
        sp: b.sp || null,
        tot: b.tot || null,
        ml: b.ml || null
      };
    });

    return { rows: rows, allUs: allUs, filteredMlBooks: badMl };
  }

  /* ---------- right-hand live feed filtering ---------- */
  function filterFeed(alerts, opts) {
    var o = opts || {};
    var bucket = o.bucket || 'ev';
    var winSec = o.winSec != null ? o.winSec : 24 * 3600;
    var nowSec = o.now || Date.now() / 1000;
    var upcomingOnly = o.upcomingOnly !== false;
    var gm = o.gm || {};
    var inSport = o.inSport || function () { return true; };

    var badCache = {};
    function isBadMlAlert(a) {
      if (!a || a.type !== 'behind' || a.m !== 'ml' || !a.game || !a.book) return false;
      if (!(a.game in badCache)) {
        badCache[a.game] = gm[a.game] ? badMlBooks(gm[a.game]) : new Set();
      }
      return badCache[a.game].has(a.book);
    }

    return (alerts || []).filter(function (a) {
      if (!a) return false;
      if (!inSport(a)) return false;
      if (winSec > 0 && a.ts != null && nowSec - a.ts > winSec) return false;
      if (upcomingOnly && a.start != null && a.start < nowSec - 4 * 3600) return false;
      if (isBadMlAlert(a)) return false;

      if (bucket === 'ev') return a.type === 'behind' || a.type === 'stale';
      if (bucket === 'moves') return a.type === 'steam' || a.type === 'stale';
      if (bucket === 'sharp') return a.type === 'sharp' || a.type === 'cross';
      return true;
    }).slice().sort(function (a, b) { return (b.ts || 0) - (a.ts || 0); });
  }

  /* ---------- concise quote formatter for slate row & detail cards ---------- */
  function formatBehindQuote(g, b) {
    if (!b) return '';
    var sideLbl = b.m === 'tot'
      ? (b.side === 'over' ? 'O' : 'U') + ' ' + fmtTot(b.line)
      : b.m === 'sp'
        ? ((g && g[b.side] ? g[b.side].abbr : b.side) + ' ' + fmtNum(b.side === 'home' ? b.hline : (b.hline != null ? -b.hline : b.line)))
        : ((g && g[b.side] ? g[b.side].abbr : b.side) + ' ML');
    return shortBook(b.book) + ' ' + sideLbl + ' ' + am(b.price) + (b.ev != null ? ' (' + fmtEv(b.ev) + ')' : '');
  }

  function formatStaleQuote(g, s) {
    if (!s) return '';
    var sideLbl = s.m === 'tot'
      ? (s.side === 'over' ? 'Over' : 'Under') + ' ' + fmtTot(s.line)
      : ((g && g[s.side] ? g[s.side].abbr : s.side) + ' ' + fmtNum(s.line));
    return shortBook(s.book) + ' ' + sideLbl + (s.price != null ? ' ' + am(s.price) : '');
  }

  /* ---------- SVG sparkline for Pinnacle move history ---------- */
  function sparkPoints(hist, colIdx, width, height) {
    var pts = (hist || [])
      .map(function (r) { return r && r[colIdx] != null && isFinite(r[colIdx]) ? { t: r[0], v: Number(r[colIdx]) } : null; })
      .filter(Boolean);
    if (pts.length < 2) return null;
    var minV = Math.min.apply(null, pts.map(function (p) { return p.v; }));
    var maxV = Math.max.apply(null, pts.map(function (p) { return p.v; }));
    var span = maxV - minV || 1;
    var pad = 4;
    var w = width - pad * 2, hh = height - pad * 2;
    var poly = pts.map(function (p, i) {
      var x = pad + (i / (pts.length - 1)) * w;
      var y = pad + hh - ((p.v - minV) / span) * hh;
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    return {
      poly: poly,
      first: pts[0].v,
      last: pts[pts.length - 1].v,
      min: minV,
      max: maxV,
      count: pts.length
    };
  }

  /* ---------- React UI component (mounted in sharp-money/index.html) ---------- */
  function Board(props) {
    var kit = typeof window !== 'undefined' && window.__smKit ? window.__smKit() : null;
    if (!kit || !kit.U) return null;
    var U = kit.U;
    var h = U.createElement;
    var D = props.D || { games: [], alerts: [] };
    var inSport = props.inSport || function () { return true; };
    var openGame = props.openGame || function (k) { if (typeof location !== 'undefined') location.hash = 'game/' + encodeURIComponent(k); };
    var go = props.go || function (p) { if (typeof location !== 'undefined') location.hash = p; };
    var narrow = !!props.narrow;
    var gm = props.gm || {};

    /* Subscribe to shared VaultV2 store so live V2 Plays show directly on the Board with zero extra fetches */
    var v2TickState = U.useState(0);
    var v2Tick = v2TickState[0], setV2Tick = v2TickState[1];
    U.useEffect(function () {
      var core = typeof window !== 'undefined' && window.VaultV2 && window.VaultV2.core;
      if (!core) return;
      core.ensure();
      return core.subscribe(function () { setV2Tick(function (x) { return x + 1; }); });
    }, []);

    var nowSec = Date.now() / 1000;
    var playsMap = U.useMemo(function () {
      var core = typeof window !== 'undefined' && window.VaultV2 && window.VaultV2.core;
      var G = typeof window !== 'undefined' && window.V2Gates;
      if (!core || !G || !D) return {};
      try {
        var F = core.STORE && core.STORE.files ? core.STORE.files : {};
        var cr = core.cfbRebuild ? core.cfbRebuild(F) : null;
        var built = G.build({ D: D, P: F.props, T: F.tape, E: F.edge, N: F.nba, L: F.plays, CR: cr, now: Date.now() / 1000 });
        var st = G.stance ? G.stance(built.all) : built.all;
        return playsByGame(D, { all: st });
      } catch (_) {
        return {};
      }
    }, [D && D.ts, v2Tick]);

    var upcoming = U.useMemo(function () {
      return (D.games || []).filter(function (g) {
        return inSport(g) && g.start > nowSec - 4 * 3600;
      });
    }, [D && D.ts, D && D.games && D.games.length, props.st && props.st.sport]);

    /* Counts for filter pills & KPI strip */
    var stats = U.useMemo(function () {
      var actionable = 0, priced = 0, moved = 0, rlm = 0, live = 0, playCount = 0, behindCount = 0;
      upcoming.forEach(function (g) {
        var s = scoreGame(g, playsMap);
        if (s.actionable) actionable++;
        if (s.priced) priced++;
        if (s.move.moved) moved++;
        if (s.rlm.hasRlm) rlm++;
        if (s.live) live++;
        playCount += s.plays.length;
        behindCount += s.behind.length;
      });
      return { total: upcoming.length, actionable: actionable, priced: priced, moved: moved, rlm: rlm, live: live, playCount: playCount, behindCount: behindCount };
    }, [upcoming, playsMap]);

    var filterState = U.useState(null);
    var userFilter = filterState[0], setUserFilter = filterState[1];
    var activeFilter = userFilter || (stats.priced > 0 ? 'priced' : 'all');

    var sortState = U.useState('edge');
    var sortKey = sortState[0], setSortKey = sortState[1];

    var selState = U.useState(null);
    var selKey = selState[0], setSelKey = selState[1];

    var allBooksState = U.useState(false);
    var showAllBooks = allBooksState[0], setShowAllBooks = allBooksState[1];

    var feedBucketState = U.useState('ev');
    var feedBucket = feedBucketState[0], setFeedBucket = feedBucketState[1];

    var feedWinState = U.useState(24 * 3600);
    var feedWin = feedWinState[0], setFeedWin = feedWinState[1];

    var upOnlyState = U.useState(true);
    var upcomingOnly = upOnlyState[0], setUpcomingOnly = upOnlyState[1];

    var paneState = U.useState('slate');
    var narrowPane = paneState[0], setNarrowPane = paneState[1];

    var visibleGames = U.useMemo(function () {
      return sortGames(filterGames(upcoming, activeFilter, playsMap), sortKey, playsMap);
    }, [upcoming, activeFilter, sortKey, playsMap]);

    var cur = visibleGames.find(function (g) { return g.key === selKey; })
      || upcoming.find(function (g) { return g.key === selKey; })
      || visibleGames[0]
      || upcoming[0]
      || null;

    var feedRows = U.useMemo(function () {
      return filterFeed(D.alerts || [], {
        inSport: inSport,
        bucket: feedBucket,
        winSec: feedWin,
        upcomingOnly: upcomingOnly,
        gm: gm,
        now: nowSec
      }).slice(0, 60);
    }, [D && D.ts, D && D.alerts && D.alerts.length, props.st && props.st.sport, feedBucket, feedWin, upcomingOnly]);

    var curScore = cur ? scoreGame(cur, playsMap) : null;
    var matrix = U.useMemo(function () { return cur ? priceMatrix(cur) : null; }, [cur]);

    function pickGame(key) {
      setSelKey(key);
      if (narrow) setNarrowPane('game');
    }

    /* ----- 1. Compact KPI strip ----- */
    var kpiBar = h('div', { className: 'bv3-kpi', role: 'region', 'aria-label': 'Board summary' },
      h('button', {
        type: 'button',
        className: 'bv3-kpi-item' + (stats.playCount > 0 ? ' is-good' : ''),
        'data-click': '1',
        onClick: function () { if (stats.playCount > 0) setUserFilter('actionable'); else go('plays'); }
      }, h('b', { className: 'bv3-mono' }, String(stats.playCount)), h('span', null, stats.playCount === 1 ? 'V2 play' : 'V2 plays')),
      h('span', { className: 'bv3-kpi-sep', 'aria-hidden': 'true' }),
      h('button', {
        type: 'button',
        className: 'bv3-kpi-item' + (stats.behindCount > 0 ? ' is-good' : ''),
        'data-click': '1',
        onClick: function () { setUserFilter('actionable'); setFeedBucket('ev'); }
      }, h('b', { className: 'bv3-mono' }, String(stats.behindCount)), h('span', null, '+EV prices')),
      h('span', { className: 'bv3-kpi-sep', 'aria-hidden': 'true' }),
      h('button', {
        type: 'button',
        className: 'bv3-kpi-item',
        'data-click': '1',
        onClick: function () { setUserFilter('priced'); }
      }, h('b', { className: 'bv3-mono' }, stats.priced + '/' + stats.total), h('span', null, 'priced')),
      h('span', { className: 'bv3-kpi-sep', 'aria-hidden': 'true' }),
      h('button', {
        type: 'button',
        className: 'bv3-kpi-item' + (stats.rlm > 0 ? ' is-warn' : ''),
        'data-click': '1',
        onClick: function () { setUserFilter('rlm'); setSortKey('move'); }
      }, h('b', { className: 'bv3-mono' }, String(stats.rlm)), h('span', null, 'RLM')),
      h('span', { className: 'bv3-kpi-sep', 'aria-hidden': 'true' }),
      h('button', {
        type: 'button',
        className: 'bv3-kpi-item',
        'data-click': '1',
        onClick: function () { setUserFilter('moved'); setSortKey('move'); }
      }, h('b', { className: 'bv3-mono' }, String(stats.moved)), h('span', null, 'moved')),
      stats.live > 0 ? h('span', { className: 'bv3-kpi-sep', 'aria-hidden': 'true' }) : null,
      stats.live > 0 ? h('button', {
        type: 'button',
        className: 'bv3-kpi-item',
        'data-click': '1',
        onClick: function () { setUserFilter('live'); }
      }, h('b', { className: 'bv3-mono' }, String(stats.live)), h('span', null, 'live')) : null,
      h('span', { className: 'bv3-kpi-right bv3-mono' },
        D.ts ? 'Updated ' + ageStr(D.ts, nowSec) + ' ago' : '')
    );

    /* ----- 2. Narrow view switcher ----- */
    var narrowNav = narrow ? h('div', { className: 'bv3-mnav' },
      [['slate', 'Slate (' + visibleGames.length + ')'], ['game', 'Game'], ['feed', 'Feed (' + feedRows.length + ')']].map(function (it) {
        return h('button', {
          key: it[0],
          type: 'button',
          'aria-pressed': String(narrowPane === it[0]),
          onClick: function () { setNarrowPane(it[0]); }
        }, it[1]);
      })
    ) : null;

    /* ----- 3. Left Pane: Compact Slate Scanner ----- */
    var filterPills = [
      ['actionable', 'Actionable', stats.actionable],
      ['priced', 'Priced', stats.priced],
      ['rlm', 'RLM', stats.rlm],
      ['moved', 'Moved', stats.moved],
      ['all', 'All', stats.total]
    ];
    if (stats.live > 0) filterPills.push(['live', 'Live', stats.live]);

    var slatePane = (!narrow || narrowPane === 'slate') ? h('section', { className: 'bv3-pane', 'aria-label': 'Game slate' },
      h('div', { className: 'bv3-phead' },
        h('div', { className: 'bv3-phead-row' },
          h('h2', { className: 'bv3-ptitle' }, 'Slate (' + visibleGames.length + ')'),
          h('select', {
            className: 'bv3-sel',
            'aria-label': 'Sort slate',
            value: sortKey,
            onChange: function (e) { setSortKey(e.target.value); }
          },
            h('option', { value: 'edge' }, 'Sort: Best edge'),
            h('option', { value: 'kickoff' }, 'Sort: Kickoff'),
            h('option', { value: 'move' }, 'Sort: Line move')
          )
        ),
        h('div', { className: 'bv3-chips' },
          filterPills.map(function (fp) {
            return h('button', {
              key: fp[0],
              type: 'button',
              className: 'bv3-chip',
              'aria-pressed': String(activeFilter === fp[0]),
              onClick: function () { setUserFilter(fp[0]); }
            }, fp[1], h('small', { className: 'bv3-mono' }, String(fp[2])));
          })
        )
      ),
      visibleGames.length === 0
        ? h('div', { className: 'bv3-empty' },
            activeFilter === 'actionable'
              ? 'No games with an active V2 Play, +EV price, or stale line right now.'
              : 'No games match this filter.',
            activeFilter !== 'all' && stats.total > 0
              ? h('div', { style: { marginTop: 10 } },
                  h('button', { type: 'button', className: 'bv3-btn', onClick: function () { setUserFilter('all'); } },
                    'Show all ' + stats.total + ' games'))
              : null
          )
        : visibleGames.map(function (g) {
            var s = scoreGame(g, playsMap);
            var active = cur && cur.key === g.key;
            var mv = s.move;
            var spTxt = mv.spNow != null ? (g.home.abbr + ' ' + fmtNum(mv.spNow)) : null;
            var spMvTxt = Math.abs(mv.spDelta) >= 0.5 ? ' (' + fmtNum(mv.spDelta) + ')' : '';
            var totTxt = mv.totNow != null ? ('O/U ' + fmtTot(mv.totNow)) : null;
            var totMvTxt = Math.abs(mv.totDelta) >= 1 ? ' (' + fmtNum(mv.totDelta) + ')' : '';
            var topPlay = s.plays[0];
            var topBehind = s.behind[0];
            var topStale = s.stale[0];
            var topRlm = s.rlm.topRlm;

            return h('button', {
              key: g.key,
              type: 'button',
              className: 'bv3-row' + (!s.priced ? ' is-unpriced' : ''),
              'aria-pressed': String(!!active),
              onClick: function () { pickGame(g.key); }
            },
              h('div', { className: 'bv3-row-top' },
                h('div', { className: 'bv3-row-match' },
                  h('span', null, (g.away.short || g.away.abbr) + ' @ ' + (g.home.short || g.home.abbr))
                ),
                h('div', { className: 'bv3-row-meta bv3-mono' },
                  s.live ? h('span', { className: 'bv3-tag is-live' }, 'LIVE') : null,
                  h('span', null, SPORT_LBL[g.sport] || String(g.sport || '').toUpperCase()),
                  h('span', null, shortTimeCT(g.start, nowSec))
                )
              ),
              h('div', { className: 'bv3-row-sub bv3-mono' },
                topPlay ? h('span', { className: 'bv3-tag is-play' },
                  'PLAY ' + fmtEv(topPlay.worst != null ? topPlay.worst : topPlay.best) + (s.plays.length > 1 ? ' +' + (s.plays.length - 1) : '')
                ) : null,
                topBehind ? h('span', { className: 'bv3-tag is-ev' },
                  '+EV ' + formatBehindQuote(g, topBehind)
                ) : null,
                !topBehind && topStale ? h('span', { className: 'bv3-tag is-stale' },
                  'Stale ' + formatStaleQuote(g, topStale)
                ) : null,
                topRlm ? h('span', { className: 'bv3-tag is-stale', title: 'Reverse line movement (context only)' },
                  'RLM ' + topRlm.shortTag
                ) : null,
                spTxt ? h('span', null, spTxt, spMvTxt ? h('span', { className: 'bv3-mv' }, spMvTxt) : null) : null,
                totTxt ? h('span', null, totTxt, totMvTxt ? h('span', { className: 'bv3-mv' }, totMvTxt) : null) : null,
                !s.priced ? h('span', { className: 'bv3-mut' }, 'Lines not posted yet') : null
              )
            );
          })
    ) : null;

    /* ----- 4. Center Pane: Decision-First Game Breakdown ----- */
    function renderSpark(label, hist, colIdx, isSpread) {
      var sp = sparkPoints(hist, colIdx, 220, 42);
      if (!sp) return null;
      var delta = +(sp.last - sp.first).toFixed(1);
      var fFirst = isSpread ? fmtNum(sp.first) : fmtTot(sp.first);
      var fLast = isSpread ? fmtNum(sp.last) : fmtTot(sp.last);
      return h('div', { style: { display: 'grid', gap: 4 } },
        h('div', { className: 'bv3-kv' },
          h('span', { className: 'bv3-fg2' }, label),
          h('span', { className: 'bv3-mono' },
            fFirst + ' to ' + fLast + (delta !== 0 ? ' (' + fmtNum(delta) + ')' : ''))
        ),
        h('svg', { className: 'bv3-spark', viewBox: '0 0 220 42', preserveAspectRatio: 'none', role: 'img', 'aria-label': label + ' history' },
          h('polyline', { fill: 'none', stroke: 'var(--sm-acc)', strokeWidth: '2', points: sp.poly })
        )
      );
    }

    function renderCenter() {
      if (!cur || !curScore || !matrix) {
        return h('div', { className: 'bv3-empty' }, 'Select a game on the slate to inspect its prices and line history.');
      }

      var pinLim = cur.pin && cur.pin.lim;
      var hasAction = curScore.plays.length > 0 || curScore.behind.length > 0 || curScore.stale.length > 0;

      /* Splits check */
      var spSplits = cur.splits && ['sp', 'tot', 'ml'].filter(function (m) {
        var s = cur.splits[m];
        var sides = m === 'tot' ? ['over', 'under'] : ['away', 'home'];
        return s && s[sides[0]] && s[sides[1]] && (s[sides[0]].t != null || s[sides[0]].m != null);
      });

      /* Sharp accounts (Context only) */
      var accts = Array.isArray(cur.accts) ? cur.accts.slice(0, 5) : [];
      var sharpFlowTot = 0;
      if (cur.flow && cur.flow.sharp) {
        Object.keys(cur.flow.sharp).forEach(function (k) { sharpFlowTot += cur.flow.sharp[k] || 0; });
      }

      /* Sparklines */
      var spSpark = renderSpark((cur.home.abbr || 'Home') + ' spread', cur.pinHist, 2, true);
      var totSpark = renderSpark('Total', cur.pinHist, 4, false);

      return h('div', { className: 'bv3-detail' },
        /* Game Header */
        h('div', { className: 'bv3-ghead' },
          h('div', null,
            h('h2', { className: 'bv3-gtitle' },
              (cur.away.name || cur.away.short) + ' @ ' + (cur.home.name || cur.home.short)
            ),
            h('div', { className: 'bv3-gsub bv3-mono' },
              h('span', { className: 'bv3-tag' }, SPORT_LBL[cur.sport] || String(cur.sport || '').toUpperCase()),
              curScore.live ? h('span', { className: 'bv3-tag is-live' }, 'LIVE') : null,
              h('span', null, whenCT(cur.start)),
              pinLim ? h('span', null, 'Pinnacle limits: ML ' + fmtUsd(pinLim.ml) + ' · SP ' + fmtUsd(pinLim.sp) + ' · TOT ' + fmtUsd(pinLim.tot)) : null
            )
          ),
          h('div', { style: { display: 'flex', gap: 6, flexWrap: 'wrap' } },
            h('button', {
              type: 'button',
              className: 'bv3-btn',
              onClick: function () { openGame(cur.key); }
            }, 'Full game page \u2192')
          )
        ),

        /* (1) Actionable Plays & +EV Prices */
        h('div', { className: 'bv3-sec' },
          h('div', { className: 'bv3-sech' },
            h('h3', null, '1. Active Plays & +EV Prices'),
            curScore.plays.length > 0
              ? h('button', { type: 'button', className: 'bv3-btn is-primary', onClick: function () { go('plays'); } }, 'Open Plays tab')
              : null
          ),
          !hasAction
            ? h('div', { className: 'bv3-quiet' },
                curScore.priced
                  ? 'No active V2 Play or +EV US book quote on this game right now.'
                  : 'Lines are not posted yet for this game.')
            : h('div', { className: 'bv3-act-list' },
                curScore.plays.map(function (p, i) {
                  var edge = p.worst != null ? p.worst : p.best;
                  var refTxt = (p.refs || []).map(function (r) { return r.n + ' ' + fmtEv(r.edge); }).join(' · ');
                  return h('div', { key: 'p-' + i, className: 'bv3-act-card' },
                    h('div', { className: 'bv3-act-l' },
                      h('div', { className: 'bv3-act-t' },
                        h('span', { className: 'bv3-tag is-play' }, 'V2 PLAY'),
                        h('span', null, p.title || p.side)
                      ),
                      h('div', { className: 'bv3-act-s bv3-mono' },
                        (p.price ? shortBook(p.price.book) + ' ' + am(p.price.am) : '') + (refTxt ? ' · ' + refTxt : '')
                      )
                    ),
                    h('div', { className: 'bv3-act-r bv3-mono' },
                      h('div', { className: 'bv3-act-ev' }, fmtEv(edge)),
                      h('div', { className: 'bv3-act-s' }, p.kind === 'prop' ? 'Prop' : (p.market || 'Game'))
                    )
                  );
                }),
                curScore.behind.map(function (b, i) {
                  return h('div', { key: 'b-' + i, className: 'bv3-act-card' },
                    h('div', { className: 'bv3-act-l' },
                      h('div', { className: 'bv3-act-t' },
                        h('span', { className: 'bv3-tag is-ev' }, '+EV BOOK'),
                        h('span', null, formatBehindQuote(cur, b))
                      ),
                      h('div', { className: 'bv3-act-s bv3-mono' },
                        'Pinnacle fair: ' + am(probToAm(b.fair)) + ' (' + Math.round((b.fair || 0) * 100) + '%)'
                      )
                    ),
                    h('div', { className: 'bv3-act-r bv3-mono' },
                      h('div', { className: 'bv3-act-ev' }, fmtEv(b.ev)),
                      h('div', { className: 'bv3-act-s' }, MKT_LBL[b.m] || b.m)
                    )
                  );
                }),
                curScore.stale.map(function (s, i) {
                  var pinMove = s.pin ? ((s.m === 'tot' ? fmtTot(s.pin.from) : fmtNum(s.pin.from)) + ' to ' + (s.m === 'tot' ? fmtTot(s.pin.to) : fmtNum(s.pin.to))) : '';
                  return h('div', { key: 's-' + i, className: 'bv3-act-card is-stale' },
                    h('div', { className: 'bv3-act-l' },
                      h('div', { className: 'bv3-act-t' },
                        h('span', { className: 'bv3-tag is-stale' }, 'STALE'),
                        h('span', null, formatStaleQuote(cur, s)),
                        h('span', { className: 'bv3-tag is-ctx' }, 'Context only')
                      ),
                      h('div', { className: 'bv3-act-s bv3-mono' },
                        (pinMove ? 'Pinnacle moved ' + pinMove : '') +
                        (s.agree != null ? ' · ' + s.agree + ' other US books moved' : '') +
                        (s.gap != null ? ' · ' + s.gap + ' pts off Pinnacle' : '')
                      )
                    ),
                    h('div', { className: 'bv3-act-r bv3-mono' },
                      h('div', { className: 'bv3-act-ev' }, s.ev != null ? fmtEv(s.ev) : (s.gap != null ? '+' + s.gap + ' pts' : 'Stale')),
                      h('div', { className: 'bv3-act-s' }, MKT_LBL[s.m] || s.m)
                    )
                  );
                })
              )
        ),

        /* (2) Unified Cross-Book Price Matrix */
        h('div', { className: 'bv3-sec' },
          h('div', { className: 'bv3-sech' },
            h('h3', null, '2. Cross-Book Price Matrix'),
            matrix.allUs.length > 0
              ? h('button', {
                  type: 'button',
                  className: 'bv3-btn',
                  onClick: function () { setShowAllBooks(!showAllBooks); }
                }, showAllBooks ? 'Hide US books' : 'All US books (' + matrix.allUs.length + ')')
              : null
          ),
          h('div', { className: 'bv3-tbl-wrap' },
            h('table', { className: 'bv3-tbl bv3-mono' },
              h('thead', null,
                h('tr', null,
                  h('th', null, 'Market'),
                  h('th', null, 'Open'),
                  h('th', null, 'Pinnacle Fair'),
                  h('th', null, 'Best US Book'),
                  h('th', null, 'Novig'),
                  h('th', null, 'Kalshi'),
                  h('th', null, 'Polymarket')
                )
              ),
              h('tbody', null,
                matrix.rows.map(function (r, idx) {
                  var grpStart = idx > 0 && idx % 2 === 0;
                  var openStr = r.openLine != null ? r.openLine : (r.openOdds != null ? am(r.openOdds) : '-');
                  return h('tr', { key: r.key, className: grpStart ? 'is-grp' : '' },
                    h('td', null, h('strong', null, r.label)),
                    h('td', { className: 'bv3-fg2' },
                      openStr,
                      r.openLine != null && r.openOdds != null ? h('small', null, am(r.openOdds)) : null
                    ),
                    h('td', { className: 'is-fair' },
                      r.fairAm != null ? am(r.fairAm) : (r.pinOdds != null ? am(r.pinOdds) : '-'),
                      r.fairProb != null
                        ? h('small', null, (r.fairProb * 100).toFixed(1) + '%' + (r.pinOdds != null ? ' · raw ' + am(r.pinOdds) : ''))
                        : null
                    ),
                    h('td', { className: r.bestUs && r.bestUs.beatsFair ? 'is-best' : '' },
                      r.bestUs ? (r.bestUs.abbr + ' ' + am(r.bestUs.price)) : '-',
                      r.bestUs && r.bestUs.ev != null ? h('small', null, fmtEv(r.bestUs.ev) + ' vs fair') : null
                    ),
                    h('td', null,
                      r.novig ? am(r.novig.am) : '-',
                      r.novig ? h('small', null, fmtCents(r.novig.p)) : null
                    ),
                    h('td', null,
                      r.kalshi ? fmtCents(r.kalshi.p) : '-',
                      r.kalshi ? h('small', null, am(r.kalshi.am)) : null
                    ),
                    h('td', null,
                      r.pm ? fmtCents(r.pm.p) : '-',
                      r.pm ? h('small', null, am(r.pm.am)) : null
                    )
                  );
                })
              )
            )
          ),
          matrix.filteredMlBooks.length > 0
            ? h('div', { className: 'bv3-mut', style: { fontSize: 11 } },
                'Filtered outlier moneyline feed from ' + matrix.filteredMlBooks.join(', ') + ' (off market consensus).')
            : null,
          showAllBooks && matrix.allUs.length > 0
            ? h('div', { className: 'bv3-tbl-wrap' },
                h('table', { className: 'bv3-tbl bv3-mono' },
                  h('thead', null,
                    h('tr', null,
                      h('th', null, 'US Book'),
                      h('th', null, cur.away.abbr + ' Spread'),
                      h('th', null, cur.home.abbr + ' Spread'),
                      h('th', null, 'Total'),
                      h('th', null, 'Moneyline (' + cur.away.abbr + ' / ' + cur.home.abbr + ')')
                    )
                  ),
                  h('tbody', null,
                    matrix.allUs.map(function (b) {
                      return h('tr', { key: b.book },
                        h('td', null, h('strong', null, b.book)),
                        h('td', null, b.sp ? (fmtNum(-b.sp.line) + ' ' + am(b.sp.away)) : '-'),
                        h('td', null, b.sp ? (fmtNum(b.sp.line) + ' ' + am(b.sp.home)) : '-'),
                        h('td', null, b.tot ? (fmtTot(b.tot.line) + ' ' + am(b.tot.over) + '/' + am(b.tot.under)) : '-'),
                        h('td', null, b.ml ? (am(b.ml.away) + ' / ' + am(b.ml.home)) : '-')
                      );
                    })
                  )
                )
              )
            : null
        ),

        /* (3) Context Grid */
        h('div', { className: 'bv3-sec' },
          h('div', { className: 'bv3-sech' },
            h('h3', null, '3. Market Context')
          ),
          h('div', { className: 'bv3-ctx-grid' },
            /* Whole-market Line Moves & RLM (Context only) */
            curScore.rlm.moves.length > 0 ? h('div', { className: 'bv3-box' },
              h('h4', null, 'Market Move & RLM', h('span', { className: 'bv3-tag is-ctx' }, 'Context only')),
              curScore.rlm.moves.map(function (mvRow) {
                return h('div', { key: mvRow.m, style: { display: 'grid', gap: 3, borderTop: '1px solid var(--sm-bd)', paddingTop: 6 } },
                  h('div', { className: 'bv3-kv', style: { borderTop: 'none', padding: 0 } },
                    h('strong', null, mvRow.label + ': ' + mvRow.moveSideLabel),
                    h('span', { style: { display: 'inline-flex', gap: 4 } },
                      mvRow.isRlm ? h('span', { className: 'bv3-tag is-stale' }, 'RLM') : null,
                      mvRow.isMoneyDiv ? h('span', { className: 'bv3-tag is-ctx' }, 'Money +' + mvRow.moneyGap + ' pts') : null
                    )
                  ),
                  h('div', { className: 'bv3-mono bv3-fg2', style: { fontSize: 11 } },
                    mvRow.refSrc + ' ' + mvRow.moveText +
                    (mvRow.pubOnOther != null ? ' · vs ' + mvRow.pubOnOther + '% ' + mvRow.otherSideLabel + ' bets' : '')
                  ),
                  mvRow.behindBooks.length > 0
                    ? h('div', { className: 'bv3-mono', style: { fontSize: 11, color: 'var(--bv3-good)' } },
                        'Book still behind: ' + mvRow.behindBooks[0].quote)
                    : h('div', { className: 'bv3-mut', style: { fontSize: 11 } },
                        'Move priced in across US books')
                );
              })
            ) : null,

            /* Pinnacle line move sparklines */
            (spSpark || totSpark) ? h('div', { className: 'bv3-box' },
              h('h4', null, 'Pinnacle Line History', h('span', { className: 'bv3-tag is-ctx' }, (cur.pinHist || []).length + ' snaps')),
              spSpark,
              totSpark
            ) : null,

            /* Public Splits */
            spSplits && spSplits.length > 0 ? h('div', { className: 'bv3-box' },
              h('h4', null, 'US Book Splits', cur.bets ? h('span', { className: 'bv3-mono bv3-mut' }, cur.bets.toLocaleString() + ' bets') : null),
              spSplits.map(function (m) {
                var s = cur.splits[m];
                var sides = m === 'tot' ? ['over', 'under'] : ['away', 'home'];
                var labs = m === 'tot' ? ['Over', 'Under'] : [cur.away.abbr, cur.home.abbr];
                var a = s[sides[0]], b = s[sides[1]];
                return h('div', { key: m, style: { display: 'grid', gap: 3, borderTop: '1px solid var(--sm-bd)', paddingTop: 6 } },
                  h('div', { className: 'bv3-kv', style: { borderTop: 'none', padding: 0 } },
                    h('strong', null, MKT_LBL[m]),
                    h('span', { className: 'bv3-mono bv3-fg2' }, labs[0] + ' / ' + labs[1])
                  ),
                  a.t != null ? h('div', null,
                    h('div', { className: 'bv3-kv', style: { borderTop: 'none', padding: 0 } },
                      h('span', { className: 'bv3-mut' }, 'Bets'),
                      h('span', { className: 'bv3-mono' }, a.t + '% / ' + b.t + '%')
                    ),
                    h('div', { className: 'bv3-bar' }, h('i', { style: { width: Math.min(100, Math.max(0, a.t)) + '%' } }))
                  ) : null,
                  a.m != null ? h('div', null,
                    h('div', { className: 'bv3-kv', style: { borderTop: 'none', padding: 0 } },
                      h('span', { className: 'bv3-mut' }, 'Money'),
                      h('span', { className: 'bv3-mono' }, a.m + '% / ' + b.m + '%')
                    ),
                    h('div', { className: 'bv3-bar' }, h('i', { style: { width: Math.min(100, Math.max(0, a.m)) + '%' } }))
                  ) : null
                );
              })
            ) : null,

            /* CLV Sharp Accounts (Context only) */
            (accts.length > 0 || sharpFlowTot > 0) ? h('div', { className: 'bv3-box' },
              h('h4', null, 'Polymarket Sharp Accounts', h('span', { className: 'bv3-tag is-ctx' }, 'Context only')),
              accts.length > 0
                ? accts.map(function (ac, i) {
                    var sd = ac.side === 'home' ? cur.home.abbr : ac.side === 'away' ? cur.away.abbr : ac.side;
                    return h('div', { key: i, className: 'bv3-kv' },
                      h('span', null, ac.who || 'Account', ' ', h('span', { className: 'bv3-mut' }, (MKT_LBL[ac.m] || ac.m) + ' ' + sd)),
                      h('span', { className: 'bv3-mono' }, fmtUsd(ac.usd))
                    );
                  })
                : h('div', { className: 'bv3-kv' },
                    h('span', { className: 'bv3-fg2' }, 'Tracked sharp flow'),
                    h('span', { className: 'bv3-mono' }, fmtUsd(sharpFlowTot))
                  ),
              h('div', { className: 'bv3-mut', style: { fontSize: 11 } },
                'Held-out Polymarket sharp accounts went 113-122 (48.1%) vs close. Shown for context only.')
            ) : null,

            /* Vault Model (Context only) */
            cur.model ? h('div', { className: 'bv3-box' },
              h('h4', null, 'Vault Model Line', h('span', { className: 'bv3-tag is-ctx' }, 'Context only')),
              h('div', { className: 'bv3-kv' },
                h('span', { className: 'bv3-fg2' }, 'Projected score'),
                h('span', { className: 'bv3-mono' }, cur.away.abbr + ' ' + cur.model.away.pts + ' - ' + cur.home.abbr + ' ' + cur.model.home.pts)
              ),
              h('div', { className: 'bv3-kv' },
                h('span', { className: 'bv3-fg2' }, cur.home.abbr + ' margin'),
                h('span', { className: 'bv3-mono' }, fmtNum(cur.model.margin))
              ),
              h('div', { className: 'bv3-kv' },
                h('span', { className: 'bv3-fg2' }, 'Total'),
                h('span', { className: 'bv3-mono' }, fmtTot(cur.model.total))
              ),
              h('div', { className: 'bv3-kv' },
                h('span', { className: 'bv3-fg2' }, cur.home.abbr + ' win chance'),
                h('span', { className: 'bv3-mono' }, Math.round((cur.model.homeWin || 0) * 100) + '%')
              )
            ) : null
          )
        )
      );
    }

    var centerPane = (!narrow || narrowPane === 'game')
      ? h('section', { className: 'bv3-pane', 'aria-label': 'Selected game breakdown' }, renderCenter())
      : null;

    /* ----- 5. Right Pane: Filtered Live Feed (+EV & Stale default) ----- */
    var feedPane = (!narrow || narrowPane === 'feed') ? h('section', { className: 'bv3-pane', 'aria-label': 'Live feed' },
      h('div', { className: 'bv3-phead' },
        h('div', { className: 'bv3-phead-row' },
          h('h2', { className: 'bv3-ptitle' }, 'Live Feed (' + feedRows.length + ')'),
          h('select', {
            className: 'bv3-sel',
            'aria-label': 'Feed time window',
            value: String(feedWin),
            onChange: function (e) { setFeedWin(Number(e.target.value)); }
          },
            h('option', { value: String(6 * 3600) }, '6h'),
            h('option', { value: String(24 * 3600) }, '24h'),
            h('option', { value: String(72 * 3600) }, '72h'),
            h('option', { value: '0' }, 'All time')
          )
        ),
        h('div', { className: 'bv3-chips' },
          [
            ['ev', '+EV & Stale'],
            ['moves', 'Moves'],
            ['sharp', 'Sharp $'],
            ['all', 'All']
          ].map(function (fb) {
            return h('button', {
              key: fb[0],
              type: 'button',
              className: 'bv3-chip',
              'aria-pressed': String(feedBucket === fb[0]),
              onClick: function () { setFeedBucket(fb[0]); }
            }, fb[1]);
          }),
          h('button', {
            type: 'button',
            className: 'bv3-chip',
            'aria-pressed': String(upcomingOnly),
            onClick: function () { setUpcomingOnly(!upcomingOnly); }
          }, 'Upcoming')
        )
      ),
      feedRows.length === 0
        ? h('div', { className: 'bv3-empty' },
            'No matching alerts in this window.',
            feedBucket !== 'all'
              ? h('div', { style: { marginTop: 10 } },
                  h('button', { type: 'button', className: 'bv3-btn', onClick: function () { setFeedBucket('all'); } }, 'Show all alerts'))
              : null
          )
        : feedRows.map(function (a, i) {
            var isFresh = a.ts != null && (nowSec - a.ts) < 1800;
            var tagCls = a.type === 'behind' ? 'is-ev' : a.type === 'stale' ? 'is-stale' : '';
            var tagLbl = a.type === 'behind' ? '+EV' : a.type === 'stale' ? 'Stale' : a.type === 'steam' ? 'Move' : a.type === 'sharp' || a.type === 'cross' ? 'Sharp $' : a.type;
            return h('button', {
              key: (a.id || i) + '-' + a.ts,
              type: 'button',
              className: 'bv3-feed-row',
              onClick: function () {
                if (a.game && gm[a.game]) pickGame(a.game);
                else if (a.game) openGame(a.game);
              }
            },
              h('div', { className: 'bv3-feed-age bv3-mono' + (isFresh ? ' is-hot' : '') }, ageStr(a.ts, nowSec)),
              h('div', null,
                h('div', { className: 'bv3-feed-top' },
                  h('span', { className: 'bv3-tag ' + tagCls }, tagLbl),
                  h('span', null, a.gameLbl || a.game || ''),
                  a.ev != null ? h('span', { className: 'bv3-mono', style: { color: 'var(--bv3-good)' } }, fmtEv(a.ev)) : null
                ),
                h('div', { className: 'bv3-feed-txt' }, a.text || '')
              )
            );
          })
    ) : null;

    return h('div', { className: 'bv3' },
      kpiBar,
      narrowNav,
      h('div', { className: 'bv3-grid' + (narrow ? ' is-narrow' : '') },
        slatePane,
        centerPane,
        feedPane
      )
    );
  }

  return {
    Board: Board,
    imp: imp,
    devig: devig,
    probToAm: probToAm,
    am: am,
    fmtNum: fmtNum,
    fmtTot: fmtTot,
    evPct: evPct,
    fmtEv: fmtEv,
    badMlBooks: badMlBooks,
    cleanSoft: cleanSoft,
    cleanBehind: cleanBehind,
    moveInfo: moveInfo,
    marketMoves: marketMoves,
    rlmSummary: rlmSummary,
    playsByGame: playsByGame,
    isPriced: isPriced,
    scoreGame: scoreGame,
    filterGames: filterGames,
    sortGames: sortGames,
    priceMatrix: priceMatrix,
    filterFeed: filterFeed,
    formatBehindQuote: formatBehindQuote,
    formatStaleQuote: formatStaleQuote,
    sparkPoints: sparkPoints
  };
});

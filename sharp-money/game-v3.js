/* Sharp Money Game V3: decision-first game execution workbench.
   Standalone module wired into sharp-money/index.html (window.VaultGame) and shared with sharp-money/new/index.html.
   Reuses pure pricing, outlier-guard, and V2 Play matching helpers from sharp-money/board-v3.js (window.VaultBoard).
   Rules:
   - Never invent a number: show stored fields or exact arithmetic on stored fields, omit missing values cleanly.
   - Sharp money, stale numbers, Vault model lines, and Polymarket flow are context only (never bet signals).
   - No em dashes or hype words in UI copy. */
(function (root, factory) {
  var B = typeof module === 'object' && module.exports ? require('./board-v3.js') : (root && root.VaultBoard);
  var api = factory(B);
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.VaultGame = api;
})(typeof window !== 'undefined' ? window : globalThis, function (B) {
  'use strict';

  var CT = { timeZone: 'America/Chicago' };
  var SPORT_LBL = { nfl: 'NFL', cfb: 'CFB', nba: 'NBA', cbb: 'CBB' };
  var MKT_LBL = { sp: 'Spread', tot: 'Total', ml: 'Moneyline' };

  function board() {
    if (B) return B;
    return typeof window !== 'undefined' ? window.VaultBoard : null;
  }
  function am(n) {
    var b = board();
    if (b && b.am) return b.am(n);
    if (n == null || !isFinite(n)) return '-';
    var r = Math.round(n);
    return (r > 0 ? '+' : '') + r;
  }
  function fmtNum(n) {
    var b = board();
    if (b && b.fmtNum) return b.fmtNum(n);
    if (n == null || !isFinite(n)) return '-';
    var s = Number(n).toFixed(1).replace(/\.0$/, '');
    return n > 0 ? '+' + s : s === '-0' ? '0' : s;
  }
  function fmtTot(n) {
    var b = board();
    if (b && b.fmtTot) return b.fmtTot(n);
    if (n == null || !isFinite(n)) return '-';
    return Number(n).toFixed(1).replace(/\.0$/, '');
  }
  function fmtEv(ev) {
    var b = board();
    if (b && b.fmtEv) return b.fmtEv(ev);
    if (ev == null || !isFinite(ev)) return '-';
    var p = ev * 100;
    return (p > 0 ? '+' : '') + p.toFixed(1) + '%';
  }
  function fmtCents(p) {
    if (p == null || !isFinite(p)) return '-';
    return Math.round(p * 100) + '\u00A2';
  }
  function fmtUsd(n) {
    if (n == null || !isFinite(n) || n <= 0) return '$0';
    if (n >= 1e6) return '$' + (n / 1e6).toFixed(1) + 'M';
    if (n >= 1e3) return '$' + (n / 1e3).toFixed(n >= 1e4 ? 0 : 1) + 'k';
    return '$' + Math.round(n);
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
  function ageStr(ts, nowSec) {
    if (ts == null || !isFinite(ts)) return '-';
    var s = Math.max(0, Math.round((nowSec || Date.now() / 1000) - ts));
    if (s < 60) return s + 's';
    if (s < 3600) return Math.round(s / 60) + 'm';
    if (s < 86400) return Math.round(s / 3600) + 'h';
    return Math.round(s / 86400) + 'd';
  }
  function normTeam(s) {
    return String(s || '').trim().toUpperCase();
  }

  /* ---------- match ALL V2 candidates (game plays + NFL/NBA props) to a single game ---------- */
  function candidateMatchesGame(c, g, allGames) {
    if (!c || !g) return false;
    if (c.gk) return c.gk === g.key;
    if (c.sport === 'nba' && c.matchup) {
      if (g.sport !== 'nba') return false;
      var aw = normTeam(c.matchup.away), hm = normTeam(c.matchup.home);
      if (normTeam(g.away && g.away.abbr) !== aw || normTeam(g.home && g.home.abbr) !== hm) return false;
      if (c.start && g.start && Math.abs(g.start - c.start) > 18 * 3600) return false;
      return true;
    }
    if (c.row && c.row.team) {
      if (c.sport && g.sport !== c.sport) return false;
      var tm = normTeam(c.row.team);
      var hit = normTeam(g.away && g.away.abbr) === tm || normTeam(g.home && g.home.abbr) === tm;
      if (!hit) return false;
      if (c.start && g.start) {
        if (Math.abs(g.start - c.start) > 18 * 3600) return false;
        /* If team has two games listed, pick only the closest one */
        var closer = (allGames || []).some(function (o) {
          if (o.key === g.key || (c.sport && o.sport !== c.sport)) return false;
          var oh = normTeam(o.away && o.away.abbr) === tm || normTeam(o.home && o.home.abbr) === tm;
          return oh && Math.abs(o.start - c.start) < Math.abs(g.start - c.start);
        });
        if (closer) return false;
      }
      return true;
    }
    return false;
  }

  function candidatesForGame(D, g, built) {
    if (!g || !built) return { plays: [], held: [] };
    var vb = board();
    var badMl = vb && vb.badMlBooks ? vb.badMlBooks(g) : new Set();
    var list = Array.isArray(built) ? built : (built.all || []);
    var allGames = (D && D.games) || [g];
    var plays = [], held = [], seen = {};

    list.forEach(function (c) {
      if (!c || c.tier === 'none') return;
      if (!candidateMatchesGame(c, g, allGames)) return;
      if (c.kind === 'book' && c.m === 'ml' && c.price && c.price.book && badMl.has(c.price.book)) return;
      var dk = c.id || (c.title + '|' + (c.price && c.price.book));
      if (seen[dk]) return;
      seen[dk] = true;
      if (c.tier === 'play') plays.push(c);
      else if (c.tier === 'watch' || c.tier === 'pass') held.push(c);
    });

    var edgeOf = function (c) { return c.worst != null ? c.worst : (c.best != null ? c.best : -99); };
    plays.sort(function (a, b) { return edgeOf(b) - edgeOf(a); });
    held.sort(function (a, b) { return edgeOf(b) - edgeOf(a); });
    return { plays: plays, held: held };
  }

  /* ---------- book-age lag rows from data/book_age.json ---------- */
  function bookLagRows(g, ageFile, nowSec) {
    if (!g || !ageFile || !ageFile.games || !ageFile.games[g.key]) return [];
    var vb = board();
    var badMl = vb && vb.badMlBooks ? vb.badMlBooks(g) : new Set();
    var ag = ageFile.games[g.key];
    var now = nowSec || Date.now() / 1000;
    var out = [];

    ['sp', 'tot', 'ml'].forEach(function (m) {
      var a = ag[m];
      if (!a || !a.books) return;
      var fmt = function (v) {
        if (v == null || !isFinite(v)) return '-';
        if (m === 'sp') return (g.home && g.home.abbr ? g.home.abbr + ' ' : '') + fmtNum(v);
        if (m === 'tot') return fmtTot(v);
        return (v * 100).toFixed(1) + '% ' + (g.home && g.home.abbr ? g.home.abbr : '');
      };
      var books = Object.keys(a.books)
        .filter(function (bk) { return !(m === 'ml' && badMl.has(bk)); })
        .map(function (bk) {
          var x = a.books[bk];
          var behind = !!(x && !x.same && a.pin_moved && x.changed && x.changed <= a.pin_moved);
          return {
            book: bk,
            val: x ? fmt(x.v) : '-',
            changed: x && x.changed ? x.changed : null,
            changedAgo: x && x.changed ? ageStr(x.changed, now) + ' ago' : '-',
            same: !!(x && x.same),
            behind: behind
          };
        });
      if (!books.length) return;
      /* Behind books first, then differing books, then same-as-Pinnacle */
      books.sort(function (x, y) {
        var rx = x.behind ? 0 : !x.same ? 1 : 2;
        var ry = y.behind ? 0 : !y.same ? 1 : 2;
        return rx - ry || x.book.localeCompare(y.book);
      });
      out.push({
        m: m,
        label: MKT_LBL[m],
        pinVal: fmt(a.pin),
        pinMoved: a.pin_moved || null,
        pinMovedAgo: a.pin_moved ? ageStr(a.pin_moved, now) + ' ago' : null,
        behindCount: books.filter(function (x) { return x.behind; }).length,
        books: books
      });
    });
    return out;
  }

  /* ---------- alternate-line exchange ladders from g.xref ---------- */
  /* In fetch-sharp-money.mjs: xref.{kal,pm,nov}.{sp,tot} stores [line, bid, ask, depth],
     where line is the HOME spread (for sp) or TOTAL (for tot), and bid/ask are HOME (or OVER) probabilities. */
  function altLadderRows(g, market) {
    if (!g || !g.xref) return { rows: [], mainLine: null, sideLabel: '' };
    var m = market === 'tot' ? 'tot' : 'sp';
    var P = g.pin || {}, C = g.consensus || {};
    var mainLine = P[m] && P[m].line != null ? Number(P[m].line)
      : (C[m] && C[m].line != null ? Number(C[m].line) : null);

    var byLine = {};
    var venues = ['kal', 'pm', 'nov'];
    venues.forEach(function (v) {
      var arr = g.xref[v] && g.xref[v][m];
      if (!Array.isArray(arr)) return;
      arr.forEach(function (r) {
        if (!Array.isArray(r) || r.length < 3) return;
        var ln = Number(r[0]), bid = Number(r[1]), ask = Number(r[2]), depth = r[3] != null ? Number(r[3]) : null;
        if (!isFinite(ln) || !isFinite(bid) || !isFinite(ask)) return;
        if (bid <= 0 || ask <= 0 || ask < bid || ask - bid > 0.12) return;
        var key = ln.toFixed(1);
        if (!byLine[key]) byLine[key] = { line: ln, kal: null, pm: null, nov: null };
        var mid = (bid + ask) / 2;
        var vb = board();
        byLine[key][v] = {
          bid: bid,
          ask: ask,
          mid: mid,
          am: vb && vb.probToAm ? vb.probToAm(mid) : null,
          depth: isFinite(depth) ? Math.round(depth) : null
        };
      });
    });

    var rows = Object.keys(byLine).map(function (k) { return byLine[k]; });
    rows.sort(function (a, b) { return a.line - b.line; });

    /* Keep rungs closest to the main line (up to 7 rungs centered around mainLine) */
    if (mainLine != null && rows.length > 7) {
      rows.sort(function (a, b) { return Math.abs(a.line - mainLine) - Math.abs(b.line - mainLine); });
      rows = rows.slice(0, 7).sort(function (a, b) { return a.line - b.line; });
    }

    rows.forEach(function (r) {
      r.isMain = mainLine != null && Math.abs(r.line - mainLine) < 0.05;
      var mids = venues.map(function (v) { return r[v] ? r[v].mid : null; }).filter(function (x) { return x != null; });
      r.avgMid = mids.length ? mids.reduce(function (s, x) { return s + x; }, 0) / mids.length : null;
      var vb = board();
      r.avgAm = r.avgMid != null && vb && vb.probToAm ? vb.probToAm(r.avgMid) : null;
    });

    var sideLabel = m === 'tot'
      ? 'Over probability'
      : ((g.home && (g.home.abbr || g.home.short)) || 'Home') + ' cover probability';
    return { rows: rows, mainLine: mainLine, sideLabel: sideLabel };
  }

  /* ---------- quick switchers for other actionable games ---------- */
  function actionableSwitchers(D, curKey, playsMap, nowSec) {
    var vb = board();
    if (!D || !Array.isArray(D.games) || !vb) return [];
    var now = nowSec || Date.now() / 1000;
    var up = D.games.filter(function (g) { return g.key !== curKey && g.start > now - 4 * 3600; });
    var act = vb.filterGames(up, 'actionable', playsMap);
    return vb.sortGames(act, 'edge', playsMap).slice(0, 6).map(function (g) {
      var s = vb.scoreGame(g, playsMap);
      return {
        key: g.key,
        label: (g.away.abbr || g.away.short) + ' @ ' + (g.home.abbr || g.home.short),
        badge: s.plays.length ? 'PLAY' : s.behind.length ? '+EV' : 'Stale',
        isPlay: s.plays.length > 0
      };
    });
  }

  /* ---------- game props (Polymarket + Kalshi), alerts, and non-zero sharp flow ---------- */
  function gamePropsList(g) {
    if (!g) return [];
    var out = [];
    (g.props || []).forEach(function (r) {
      var u0 = (r.usd && r.usd[0]) || 0, u1 = (r.usd && r.usd[1]) || 0;
      out.push({
        src: 'Polymarket',
        player: r.player || '',
        stat: r.stat || '',
        line: r.line != null ? r.line : null,
        priceText: Array.isArray(r.px) ? r.px.map(fmtCents).join(' / ') : '-',
        detail: (Array.isArray(r.outs) ? r.outs.join(' / ') + ' · ' : '') + fmtUsd(u0 + u1),
        vol: u0 + u1
      });
    });
    (g.kprops || []).forEach(function (r) {
      out.push({
        src: 'Kalshi',
        player: r.player || '',
        stat: r.stat || '',
        line: r.top && r.top.k != null ? r.top.k : null,
        priceText: r.top && r.top.px != null ? fmtCents(r.top.px) : '-',
        detail: (r.top && r.top.k != null ? r.top.k + '+ rung · ' : '') + (r.vol24 != null ? fmtUsd(r.vol24) + ' 24h' : ''),
        vol: r.vol24 || 0
      });
    });
    out.sort(function (a, b) { return (b.vol || 0) - (a.vol || 0); });
    return out;
  }

  function gameAlerts(D, g, nowSec) {
    var vb = board();
    if (!D || !g || !Array.isArray(D.alerts)) return [];
    var scoped = D.alerts.filter(function (a) { return a && a.game === g.key; });
    if (vb && vb.filterFeed) {
      var gm = {};
      gm[g.key] = g;
      return vb.filterFeed(scoped, { bucket: 'all', winSec: 0, upcomingOnly: false, gm: gm, now: nowSec });
    }
    return scoped.slice().sort(function (a, b) { return (b.ts || 0) - (a.ts || 0); });
  }

  function nonZeroFlow(g) {
    if (!g || !g.flow || !g.flow.sharp) return [];
    var sf = g.flow.sharp;
    var out = [];
    [
      ['sp', 'Spread', 'away', 'home', g.away && g.away.abbr, g.home && g.home.abbr],
      ['ml', 'Moneyline', 'away', 'home', g.away && g.away.abbr, g.home && g.home.abbr],
      ['tot', 'Total', 'over', 'under', 'Over', 'Under']
    ].forEach(function (spec) {
      var a = sf[spec[0] + ':' + spec[2]] || 0;
      var b = sf[spec[0] + ':' + spec[3]] || 0;
      if (a + b > 0) {
        out.push({ m: spec[0], label: spec[1], leftLbl: spec[4] || spec[2], rightLbl: spec[5] || spec[3], leftUsd: a, rightUsd: b, total: a + b });
      }
    });
    return out;
  }

  /* ---------- React wrapper for VaultLineChart (fixes missing chart on Desktop #game) ---------- */
  function LineChartHost(props) {
    var kit = typeof window !== 'undefined' && window.__smKit ? window.__smKit() : null;
    if (!kit || !kit.U) return null;
    var U = kit.U;
    var ref = U.useRef(null);
    var g = props.g;
    U.useEffect(function () {
      if (!ref.current || !g) return;
      if (typeof window !== 'undefined' && window.VaultLineChart && window.VaultLineChart.mount) {
        window.VaultLineChart.mount(ref.current, g);
      }
    }, [g && g.key, g && g.pin && g.pin.sp && g.pin.sp.line, g && g.pin && g.pin.tot && g.pin.tot.line]);
    return U.createElement('div', { ref: ref });
  }

  /* ---------- Main React Component: Game ---------- */
  function Game(props) {
    var kit = typeof window !== 'undefined' && window.__smKit ? window.__smKit() : null;
    var vb = board();
    if (!kit || !kit.U || !vb) return null;
    var U = kit.U;
    var h = U.createElement;
    var D = props.D || { games: [], alerts: [] };
    var games = D.games || [];
    var nowSec = Date.now() / 1000;
    var upcoming = U.useMemo(function () {
      return games.filter(function (g) { return g.start > nowSec - 4 * 3600; })
        .slice()
        .sort(function (a, b) { return (a.start || 0) - (b.start || 0); });
    }, [D && D.ts, games.length]);

    var cur = games.find(function (g) { return g.key === props.gameK; }) || upcoming[0] || games[0] || null;
    var narrow = !!props.narrow;
    var openGame = props.openGame || function (k) { if (typeof location !== 'undefined') location.hash = 'game/' + encodeURIComponent(k); };
    var go = props.go || function (p) { if (typeof location !== 'undefined') location.hash = p; };
    var goBoard = props.goBoard || function () { go('board'); };

    /* Subscribe to shared VaultV2 store (plays, book_age, nfl_key_numbers, lead_lag) */
    var v2TickState = U.useState(0);
    var v2Tick = v2TickState[0], setV2Tick = v2TickState[1];
    U.useEffect(function () {
      var core = typeof window !== 'undefined' && window.VaultV2 && window.VaultV2.core;
      if (!core) return;
      core.ensure();
      return core.subscribe(function () { setV2Tick(function (x) { return x + 1; }); });
    }, []);

    var v2Data = U.useMemo(function () {
      var core = typeof window !== 'undefined' && window.VaultV2 && window.VaultV2.core;
      var G = typeof window !== 'undefined' && window.V2Gates;
      var F = core && core.STORE && core.STORE.files ? core.STORE.files : {};
      var built = { all: [] };
      if (core && G && D) {
        try {
          var cr = core.cfbRebuild ? core.cfbRebuild(F) : null;
          var b = G.build({ D: D, P: F.props, T: F.tape, E: F.edge, N: F.nba, L: F.plays, CR: cr, now: Date.now() / 1000 });
          built = { all: G.stance ? G.stance(b.all) : b.all };
        } catch (_) {
          built = { all: [] };
        }
      }
      return { F: F, built: built, playsMap: vb.playsByGame(D, built), core: core };
    }, [D && D.ts, v2Tick]);

    var altTabState = U.useState('sp');
    var altMkt = altTabState[0], setAltMkt = altTabState[1];

    var altOpenState = U.useState(false);
    var altOpen = altOpenState[0], setAltOpen = altOpenState[1];

    var railTabState = U.useState('splits');
    var railTab = railTabState[0], setRailTab = railTabState[1];

    if (!cur) {
      return h('div', { className: 'gv3' },
        h('div', { className: 'gv3-card' },
          h('div', { className: 'gv3-empty' }, 'Game not found on the current board.'),
          h('div', { style: { textAlign: 'center' } },
            h('button', { type: 'button', className: 'gv3-btn', onClick: goBoard }, '\u2190 Back to Board'))
        )
      );
    }

    var cands = U.useMemo(function () { return candidatesForGame(D, cur, v2Data.built); }, [D && D.ts, cur && cur.key, v2Tick]);
    var behind = U.useMemo(function () { return vb.cleanBehind(cur); }, [cur]);
    var stale = Array.isArray(cur.stale) ? cur.stale : [];
    var matrix = U.useMemo(function () { return vb.priceMatrix(cur); }, [cur]);
    var lagRows = U.useMemo(function () { return bookLagRows(cur, v2Data.F.age, nowSec); }, [cur, v2Data.F.age, v2Tick]);
    var spLadder = U.useMemo(function () { return altLadderRows(cur, 'sp'); }, [cur]);
    var totLadder = U.useMemo(function () { return altLadderRows(cur, 'tot'); }, [cur]);
    var activeLadder = altMkt === 'tot' ? totLadder : spLadder;
    var hasAltLadder = spLadder.rows.length > 0 || totLadder.rows.length > 0;
    var quickGames = U.useMemo(function () { return actionableSwitchers(D, cur.key, v2Data.playsMap, nowSec); }, [D && D.ts, cur && cur.key, v2Tick]);
    var propsList = U.useMemo(function () { return gamePropsList(cur); }, [cur]);
    var propPlays = cands.plays.filter(function (c) { return c.kind === 'prop'; });
    var alerts = U.useMemo(function () { return gameAlerts(D, cur, nowSec); }, [D && D.ts, cur && cur.key]);
    var sharpFlows = U.useMemo(function () { return nonZeroFlow(cur); }, [cur]);
    var keyNumberNote = (cur.sport === 'nfl' && cur.pin && cur.pin.sp && v2Data.core && v2Data.core.keyNote)
      ? v2Data.core.keyNote(v2Data.F, cur.pin.sp.line) : '';

    var pinLim = cur.pin && cur.pin.lim;
    var mv = vb.moveInfo(cur);
    var rlm = vb.rlmSummary ? vb.rlmSummary(cur) : { moves: [], rlmMoves: [], hasRlm: false, topRlm: null };
    var isLive = cur.status === 'inprogress';
    var hasAction = cands.plays.length > 0 || behind.length > 0 || stale.length > 0;
    var hasLineTape = /^(nfl|cfb|nba)$/.test(cur.sport || '');

    /* ----- Top navigation & actionable switcher bar ----- */
    var topBar = h('div', { className: 'gv3-top' },
      h('button', { type: 'button', className: 'gv3-btn', onClick: goBoard }, '\u2190 Board'),
      h('select', {
        className: 'gv3-sel',
        'aria-label': 'Switch game',
        value: cur.key,
        onChange: function (e) { openGame(e.target.value); }
      },
        upcoming.map(function (g) {
          var s = vb.scoreGame(g, v2Data.playsMap);
          var prefix = s.plays.length ? '[PLAY] ' : s.behind.length ? '[+EV] ' : s.rlm && s.rlm.hasRlm ? '[RLM] ' : '';
          return h('option', { key: g.key, value: g.key },
            prefix + (SPORT_LBL[g.sport] || String(g.sport || '').toUpperCase()) + ' · ' + (g.away.short || g.away.abbr) + ' @ ' + (g.home.short || g.home.abbr));
        })
      ),
      quickGames.length > 0 ? h('div', { className: 'gv3-quick' },
        h('span', { className: 'gv3-quick-lbl' }, 'Actionable:'),
        quickGames.map(function (q) {
          return h('button', {
            key: q.key,
            type: 'button',
            className: 'gv3-chip',
            onClick: function () { openGame(q.key); }
          },
            h('span', { className: 'gv3-tag ' + (q.isPlay ? 'is-play' : 'is-ev') }, q.badge),
            q.label
          );
        })
      ) : null
    );

    /* ----- Hero matchup & Pinnacle snapshot strip ----- */
    var awayColor = (cur.away && cur.away.color) || 'var(--sm-acc)';
    var homeColor = (cur.home && cur.home.color) || 'var(--sm-acc)';
    var hero = h('div', { className: 'gv3-hero' },
      h('div', { className: 'gv3-hero-bar', style: { background: 'linear-gradient(90deg, ' + awayColor + ', ' + homeColor + ')' } }),
      h('div', { className: 'gv3-hero-in' },
        h('div', null,
          h('h2', { className: 'gv3-match' }, (cur.away.name || cur.away.short) + ' @ ' + (cur.home.name || cur.home.short)),
          h('div', { className: 'gv3-meta bv3-mono gv3-mono' },
            h('span', { className: 'gv3-tag' }, SPORT_LBL[cur.sport] || String(cur.sport || '').toUpperCase()),
            isLive ? h('span', { className: 'gv3-tag is-live' }, 'LIVE') : null,
            rlm.hasRlm ? h('span', { className: 'gv3-tag is-warn', title: 'Whole-market reverse line movement (context only)' }, 'RLM ' + rlm.topRlm.shortTag) : null,
            cur.final ? h('span', { className: 'gv3-tag' }, 'Final ' + cur.final.away + '-' + cur.final.home) : null,
            h('span', null, whenCT(cur.start)),
            pinLim ? h('span', null, 'Pinnacle limits: ML ' + fmtUsd(pinLim.ml) + ' · SP ' + fmtUsd(pinLim.sp) + ' · TOT ' + fmtUsd(pinLim.tot)) : null
          )
        ),
        h('div', { className: 'gv3-hero-stats gv3-mono' },
          mv.spNow != null ? h('div', { className: 'gv3-stat' },
            h('small', null, 'Pinnacle Spread'),
            h('b', null, cur.home.abbr + ' ' + fmtNum(mv.spNow) + (Math.abs(mv.spDelta) >= 0.5 ? ' (' + fmtNum(mv.spDelta) + ')' : ''))
          ) : null,
          mv.totNow != null ? h('div', { className: 'gv3-stat' },
            h('small', null, 'Total'),
            h('b', null, fmtTot(mv.totNow) + (Math.abs(mv.totDelta) >= 1 ? ' (' + fmtNum(mv.totDelta) + ')' : ''))
          ) : null,
          cur.pin && cur.pin.ml ? h('div', { className: 'gv3-stat' },
            h('small', null, 'Moneyline'),
            h('b', null, am(cur.pin.ml.away) + ' / ' + am(cur.pin.ml.home))
          ) : null
        )
      )
    );

    /* ----- Main Section 1: Active Plays & +EV Edges ----- */
    var sec1 = h('section', { className: 'gv3-card', 'aria-label': 'Active Plays and +EV Prices' },
      h('div', { className: 'gv3-sech' },
        h('h3', null, '1. Active Plays & +EV Edges'),
        cands.plays.length > 0
          ? h('button', { type: 'button', className: 'gv3-btn is-primary', onClick: function () { go('plays'); } }, 'Open Plays tab')
          : null
      ),
      !hasAction
        ? h('div', { className: 'gv3-quiet' },
            vb.isPriced(cur)
              ? 'No active V2 Play or +EV US book quote clears the gates on this game right now.'
              : 'Lines have not been posted yet for this game.')
        : h('div', { className: 'gv3-act-list' },
            cands.plays.map(function (p, i) {
              var edge = p.worst != null ? p.worst : p.best;
              var refTxt = (p.refs || []).map(function (r) { return r.n + ' ' + fmtEv(r.edge); }).join(' · ');
              return h('div', { key: 'play-' + i, className: 'gv3-act' },
                h('div', null,
                  h('div', { className: 'gv3-act-t' },
                    h('span', { className: 'gv3-tag is-play' }, p.kind === 'prop' ? 'V2 PROP PLAY' : 'V2 PLAY'),
                    h('span', null, p.title || p.side)
                  ),
                  h('div', { className: 'gv3-act-s gv3-mono' },
                    (p.price ? p.price.book + ' ' + am(p.price.am) : '') + (refTxt ? ' · ' + refTxt : '')
                  )
                ),
                h('div', { className: 'gv3-act-r gv3-mono' },
                  h('div', { className: 'gv3-act-ev' }, fmtEv(edge)),
                  h('div', { className: 'gv3-act-s' }, p.market || (p.kind === 'prop' ? 'Prop' : 'Game'))
                )
              );
            }),
            behind.map(function (b, i) {
              return h('div', { key: 'beh-' + i, className: 'gv3-act' },
                h('div', null,
                  h('div', { className: 'gv3-act-t' },
                    h('span', { className: 'gv3-tag is-ev' }, '+EV US BOOK'),
                    h('span', null, vb.formatBehindQuote(cur, b))
                  ),
                  h('div', { className: 'gv3-act-s gv3-mono' },
                    'Pinnacle fair: ' + am(vb.probToAm(b.fair)) + ' (' + Math.round((b.fair || 0) * 100) + '%)'
                  )
                ),
                h('div', { className: 'gv3-act-r gv3-mono' },
                  h('div', { className: 'gv3-act-ev' }, fmtEv(b.ev)),
                  h('div', { className: 'gv3-act-s' }, MKT_LBL[b.m] || b.m)
                )
              );
            }),
            stale.map(function (s, i) {
              var pinMove = s.pin ? ((s.m === 'tot' ? fmtTot(s.pin.from) : fmtNum(s.pin.from)) + ' to ' + (s.m === 'tot' ? fmtTot(s.pin.to) : fmtNum(s.pin.to))) : '';
              return h('div', { key: 'stl-' + i, className: 'gv3-act is-stale' },
                h('div', null,
                  h('div', { className: 'gv3-act-t' },
                    h('span', { className: 'gv3-tag is-stale' }, 'STALE'),
                    h('span', null, vb.formatStaleQuote(cur, s)),
                    h('span', { className: 'gv3-tag is-ctx' }, 'Untested · Context only')
                  ),
                  h('div', { className: 'gv3-act-s gv3-mono' },
                    (pinMove ? 'Pinnacle moved ' + pinMove : '') +
                    (s.agree != null ? ' · ' + s.agree + ' other US books moved' : '') +
                    (s.gap != null ? ' · ' + s.gap + ' pts off Pinnacle' : '')
                  )
                ),
                h('div', { className: 'gv3-act-r gv3-mono' },
                  h('div', { className: 'gv3-act-ev' }, s.ev != null ? fmtEv(s.ev) : (s.gap != null ? '+' + s.gap + ' pts' : 'Stale')),
                  h('div', { className: 'gv3-act-s' }, MKT_LBL[s.m] || s.m)
                )
              );
            })
          ),
      cands.held.length > 0 ? h('details', { className: 'gv3-held' },
        h('summary', null, cands.held.length + ' price' + (cands.held.length === 1 ? '' : 's') + ' evaluated and held back by gates'),
        h('div', { className: 'gv3-held-list' },
          cands.held.slice(0, 8).map(function (c, i) {
            return h('div', { key: i, className: 'gv3-held-row' },
              h('span', null, h('strong', null, c.title || c.side), c.price ? ' (' + c.price.book + ' ' + am(c.price.am) + ')' : ''),
              h('span', { className: 'gv3-mut' }, (c.reasons && c.reasons[0]) || c.tier)
            );
          })
        )
      ) : null
    );

    /* ----- Main Section 2: Unified Cross-Book Price Matrix + US Books + Book Lag ----- */
    var sec2 = h('section', { className: 'gv3-card', 'aria-label': 'Cross-book price matrix and US books' },
      h('div', { className: 'gv3-sech' },
        h('h3', null, '2. Cross-Book Price Matrix'),
        keyNumberNote ? h('span', { className: 'gv3-tag is-ctx' }, 'NFL key number') : null
      ),
      h('div', { className: 'gv3-tbl-wrap' },
        h('table', { className: 'gv3-tbl gv3-mono' },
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
                h('td', { className: 'gv3-fg2' },
                  openStr,
                  r.openLine != null && r.openOdds != null ? h('small', null, am(r.openOdds)) : null
                ),
                h('td', { className: 'is-fair' },
                  r.fairAm != null ? am(r.fairAm) : (r.pinOdds != null ? am(r.pinOdds) : '-'),
                  r.fairProb != null ? h('small', null, (r.fairProb * 100).toFixed(1) + '%' + (r.pinOdds != null ? ' · raw ' + am(r.pinOdds) : '')) : null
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
        ? h('div', { className: 'gv3-mut', style: { fontSize: 11 } },
            'Filtered outlier moneyline feed from ' + matrix.filteredMlBooks.join(', ') + ' (off market consensus).')
        : null,
      matrix.allUs.length > 0 ? h('div', { style: { display: 'grid', gap: 6 } },
        h('div', { className: 'gv3-sech' }, h('h3', null, 'All US Books (' + matrix.allUs.length + ')')),
        h('div', { className: 'gv3-tbl-wrap' },
          h('table', { className: 'gv3-tbl gv3-mono' },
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
      ) : null,
      lagRows.length > 0 ? h('div', { className: 'gv3-lag-grid' },
        h('div', { className: 'gv3-sech' },
          h('h3', null, 'Book Lag vs Pinnacle (Book Tape)')
        ),
        lagRows.map(function (lr) {
          return h('div', { key: lr.m },
            h('div', { className: 'gv3-lag-head' },
              h('strong', null, lr.label + ': Pinnacle ' + lr.pinVal),
              h('span', { className: 'gv3-mut gv3-mono' }, lr.pinMovedAgo ? 'Pinnacle moved ' + lr.pinMovedAgo : '')
            ),
            h('div', { className: 'gv3-tbl-wrap' },
              h('table', { className: 'gv3-tbl gv3-mono' },
                h('thead', null,
                  h('tr', null,
                    h('th', null, 'Book'),
                    h('th', null, 'Current'),
                    h('th', null, 'Last changed'),
                    h('th', null, 'Status')
                  )
                ),
                h('tbody', null,
                  lr.books.map(function (b) {
                    return h('tr', { key: b.book },
                      h('td', null, h('strong', null, b.book)),
                      h('td', null, b.val),
                      h('td', { className: 'gv3-mut' }, b.changedAgo),
                      h('td', null,
                        h('span', { className: 'gv3-tag ' + (b.same ? 'is-ev' : b.behind ? 'is-warn' : 'is-ctx') },
                          b.same ? 'Same as Pinnacle' : b.behind ? 'Behind Pinnacle move' : 'Differs')
                      )
                    );
                  })
                )
              )
            )
          );
        })
      ) : null
    );

    /* ----- Main Section 3: Alternate-Line Exchange Ladders (g.xref) ----- */
    var sec3 = hasAltLadder ? h('section', { className: 'gv3-card', 'aria-label': 'Alternate line exchange ladders' },
      h('div', { className: 'gv3-sech' },
        h('h3', null, '3. Alternate-Line Exchange Ladders (Kalshi · Polymarket · Novig)'),
        h('div', { style: { display: 'flex', gap: 6, flexWrap: 'wrap' } },
          altOpen ? h('button', {
            type: 'button',
            className: 'gv3-chip',
            'aria-pressed': String(altMkt === 'sp'),
            onClick: function () { setAltMkt('sp'); }
          }, 'Spread (' + spLadder.rows.length + ')') : null,
          altOpen ? h('button', {
            type: 'button',
            className: 'gv3-chip',
            'aria-pressed': String(altMkt === 'tot'),
            onClick: function () { setAltMkt('tot'); }
          }, 'Total (' + totLadder.rows.length + ')') : null,
          h('button', {
            type: 'button',
            className: 'gv3-btn',
            onClick: function () { setAltOpen(!altOpen); }
          }, altOpen ? 'Hide alt lines' : 'Show alt lines (' + (spLadder.rows.length + totLadder.rows.length) + ' rungs)')
        )
      ),
      !altOpen
        ? h('div', { className: 'gv3-mut', style: { fontSize: 12 } },
            'Orderbook bid/ask and liquidity across alternate spreads and totals for pricing off-number US books and key numbers.')
        : (activeLadder.rows.length === 0
            ? h('div', { className: 'gv3-empty' }, 'No alternate rungs posted for this market.')
            : h('div', { style: { display: 'grid', gap: 6 } },
                h('div', { className: 'gv3-mut', style: { fontSize: 11 } },
                  'Prices show ' + activeLadder.sideLabel + ' (mid American odds with bid/ask cents and top-of-book depth).'),
                h('div', { className: 'gv3-tbl-wrap' },
                  h('table', { className: 'gv3-tbl gv3-mono' },
                    h('thead', null,
                      h('tr', null,
                        h('th', null, altMkt === 'tot' ? 'Total' : cur.home.abbr + ' Spread'),
                        h('th', null, 'Exchange Avg'),
                        h('th', null, 'Kalshi'),
                        h('th', null, 'Polymarket'),
                        h('th', null, 'Novig')
                      )
                    ),
                    h('tbody', null,
                      activeLadder.rows.map(function (r) {
                        var cell = function (v) {
                          if (!v) return h('td', { className: 'gv3-mut' }, '-');
                          return h('td', null,
                            fmtCents(v.mid) + ' (' + am(v.am) + ')',
                            h('small', null, fmtCents(v.bid) + '/' + fmtCents(v.ask) + (v.depth ? ' · ' + fmtUsd(v.depth) : ''))
                          );
                        };
                        return h('tr', { key: String(r.line), className: r.isMain ? 'is-main' : '' },
                          h('td', null,
                            altMkt === 'tot' ? 'Over ' + fmtTot(r.line) : cur.home.abbr + ' ' + fmtNum(r.line),
                            r.isMain ? h('small', null, 'Main line') : null
                          ),
                          h('td', { className: 'is-fair' },
                            r.avgMid != null ? fmtCents(r.avgMid) + ' (' + am(r.avgAm) + ')' : '-'
                          ),
                          cell(r.kal),
                          cell(r.pm),
                          cell(r.nov)
                        );
                      })
                    )
                  )
                )
              ))
    ) : null;

    /* ----- Main Section 4: Interactive Multi-Book Line Movement (VaultLineChart) ----- */
    var spSpark = vb.sparkPoints(cur.pinHist, 2, 260, 44);
    var totSpark = vb.sparkPoints(cur.pinHist, 4, 260, 44);
    var sec4 = h('section', { className: 'gv3-card', 'aria-label': 'Multi-book line movement' },
      h('div', { className: 'gv3-sech' },
        h('h3', null, (hasAltLadder ? '4. ' : '3. ') + 'Line Movement'),
        h('span', { className: 'gv3-tag is-ctx' }, 'Context only')
      ),
      hasLineTape
        ? h(LineChartHost, { key: 'vlm-' + cur.key, g: cur })
        : (spSpark || totSpark
            ? h('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 } },
                spSpark ? h('div', { className: 'gv3-box' },
                  h('h4', null, cur.home.abbr + ' spread', h('span', { className: 'gv3-mono' }, fmtNum(spSpark.first) + ' to ' + fmtNum(spSpark.last))),
                  h('svg', { className: 'gv3-spark', viewBox: '0 0 260 44', preserveAspectRatio: 'none' },
                    h('polyline', { fill: 'none', stroke: 'var(--sm-acc)', strokeWidth: '2', points: spSpark.poly }))
                ) : null,
                totSpark ? h('div', { className: 'gv3-box' },
                  h('h4', null, 'Total', h('span', { className: 'gv3-mono' }, fmtTot(totSpark.first) + ' to ' + fmtTot(totSpark.last))),
                  h('svg', { className: 'gv3-spark', viewBox: '0 0 260 44', preserveAspectRatio: 'none' },
                    h('polyline', { fill: 'none', stroke: 'var(--sm-acc)', strokeWidth: '2', points: totSpark.poly }))
                ) : null
              )
            : h('div', { className: 'gv3-empty' }, 'No line movement history recorded for this game yet.'))
    );

    /* ----- Right Context Rail (Tabbed: Splits & Model | Props | Alerts | Sharps & Flow) ----- */
    var splitMarkets = cur.splits ? ['sp', 'tot', 'ml'].filter(function (m) {
      var s = cur.splits[m];
      var sd = m === 'tot' ? ['over', 'under'] : ['away', 'home'];
      return s && s[sd[0]] && s[sd[1]] && (s[sd[0]].t != null || s[sd[0]].m != null);
    }) : [];

    function renderRailBody() {
      if (railTab === 'splits') {
        return h('div', { className: 'gv3-rail-body' },
          splitMarkets.length > 0 ? h('div', { className: 'gv3-box' },
            h('h4', null, 'US Book Bets vs Money', cur.bets ? h('span', { className: 'gv3-mono gv3-mut' }, cur.bets.toLocaleString() + ' bets') : null),
            splitMarkets.map(function (m) {
              var s = cur.splits[m];
              var sd = m === 'tot' ? ['over', 'under'] : ['away', 'home'];
              var labs = m === 'tot' ? ['Over', 'Under'] : [cur.away.abbr, cur.home.abbr];
              var a = s[sd[0]], b = s[sd[1]];
              return h('div', { key: m, style: { display: 'grid', gap: 4, borderTop: '1px solid var(--sm-bd)', paddingTop: 7 } },
                h('div', { className: 'gv3-kv', style: { borderTop: 'none', padding: 0 } },
                  h('strong', null, MKT_LBL[m]),
                  h('span', { className: 'gv3-mono gv3-fg2' }, labs[0] + ' / ' + labs[1])
                ),
                a.t != null ? h('div', null,
                  h('div', { className: 'gv3-kv', style: { borderTop: 'none', padding: 0 } },
                    h('span', { className: 'gv3-mut' }, 'Bets'),
                    h('span', { className: 'gv3-mono' }, a.t + '% / ' + b.t + '%')
                  ),
                  h('div', { className: 'gv3-bar' }, h('i', { style: { width: Math.min(100, Math.max(0, a.t)) + '%' } }))
                ) : null,
                a.m != null ? h('div', null,
                  h('div', { className: 'gv3-kv', style: { borderTop: 'none', padding: 0 } },
                    h('span', { className: 'gv3-mut' }, 'Money'),
                    h('span', { className: 'gv3-mono' }, a.m + '% / ' + b.m + '%')
                  ),
                  h('div', { className: 'gv3-bar' }, h('i', { style: { width: Math.min(100, Math.max(0, a.m)) + '%' } }))
                ) : null
              );
            })
          ) : h('div', { className: 'gv3-empty' }, 'No US book split percentages posted yet.'),

          cur.model ? h('div', { className: 'gv3-box' },
            h('h4', null, 'Vault Model Line', h('span', { className: 'gv3-tag is-ctx' }, 'Context only')),
            h('div', { className: 'gv3-kv' },
              h('span', { className: 'gv3-fg2' }, 'Projected score'),
              h('span', { className: 'gv3-mono' }, cur.away.abbr + ' ' + cur.model.away.pts + ' - ' + cur.home.abbr + ' ' + cur.model.home.pts)
            ),
            h('div', { className: 'gv3-kv' },
              h('span', { className: 'gv3-fg2' }, cur.home.abbr + ' margin'),
              h('span', { className: 'gv3-mono' }, fmtNum(cur.model.margin))
            ),
            h('div', { className: 'gv3-kv' },
              h('span', { className: 'gv3-fg2' }, 'Total'),
              h('span', { className: 'gv3-mono' }, fmtTot(cur.model.total))
            ),
            h('div', { className: 'gv3-kv' },
              h('span', { className: 'gv3-fg2' }, cur.home.abbr + ' win chance'),
              h('span', { className: 'gv3-mono' }, Math.round((cur.model.homeWin || 0) * 100) + '%')
            )
          ) : null,

          keyNumberNote ? h('div', { className: 'gv3-box' },
            h('h4', null, 'NFL Key Number Note', h('span', { className: 'gv3-tag is-ctx' }, 'Context only')),
            h('div', { className: 'gv3-fg2', style: { fontSize: 12, lineHeight: 1.45 } }, keyNumberNote)
          ) : null
        );
      }

      if (railTab === 'props') {
        return h('div', { className: 'gv3-rail-body' },
          propPlays.length > 0 ? h('div', { className: 'gv3-box' },
            h('h4', null, 'Active V2 Prop Plays', h('span', { className: 'gv3-tag is-play' }, String(propPlays.length))),
            propPlays.map(function (p, i) {
              return h('div', { key: i, className: 'gv3-kv' },
                h('span', null, h('strong', null, p.title), p.price ? ' · ' + p.price.book + ' ' + am(p.price.am) : ''),
                h('span', { className: 'gv3-mono', style: { color: 'var(--gv3-good)', fontWeight: 600 } }, fmtEv(p.worst != null ? p.worst : p.best))
              );
            })
          ) : null,
          propsList.length > 0 ? h('div', { className: 'gv3-box' },
            h('h4', null, 'Exchange Player Props', h('span', { className: 'gv3-tag is-ctx' }, 'Context only')),
            propsList.slice(0, 14).map(function (p, i) {
              return h('div', { key: i, className: 'gv3-kv' },
                h('span', null,
                  h('strong', null, p.player),
                  ' ',
                  h('span', { className: 'gv3-mut' }, p.stat + (p.line != null ? ' ' + p.line : '') + ' · ' + p.src)
                ),
                h('span', { className: 'gv3-mono' }, p.priceText)
              );
            })
          ) : (propPlays.length === 0 ? h('div', { className: 'gv3-empty' }, 'No player props listed for this game yet.') : null)
        );
      }

      if (railTab === 'alerts') {
        return h('div', { className: 'gv3-rail-body' },
          alerts.length === 0
            ? h('div', { className: 'gv3-empty' }, 'No alerts recorded on this game.')
            : h('div', null,
                alerts.slice(0, 18).map(function (a, i) {
                  var tagCls = a.type === 'behind' ? 'is-ev' : a.type === 'stale' ? 'is-stale' : 'is-ctx';
                  var tagLbl = a.type === 'behind' ? '+EV' : a.type === 'stale' ? 'Stale' : a.type === 'steam' ? 'Move' : a.type === 'sharp' || a.type === 'cross' ? 'Sharp $' : a.type;
                  return h('div', { key: (a.id || i) + '-' + a.ts, className: 'gv3-alert-row' },
                    h('div', { className: 'gv3-mono gv3-mut' }, ageStr(a.ts, nowSec)),
                    h('div', null,
                      h('div', { style: { display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap', marginBottom: 2 } },
                        h('span', { className: 'gv3-tag ' + tagCls }, tagLbl),
                        a.ev != null ? h('span', { className: 'gv3-mono', style: { color: 'var(--gv3-good)', fontWeight: 600 } }, fmtEv(a.ev)) : null
                      ),
                      h('div', { className: 'gv3-fg2', style: { lineHeight: 1.4 } }, a.text || '')
                    )
                  );
                })
              )
        );
      }

      /* railTab === 'sharps' */
      var accts = Array.isArray(cur.accts) ? cur.accts.slice(0, 8) : [];
      var tickets = Array.isArray(cur.tickets) ? cur.tickets.slice(0, 8) : [];
      var SideCardGame = typeof window !== 'undefined' && window.VaultSideCards && window.VaultSideCards.Game;
      return h('div', { className: 'gv3-rail-body' },
        SideCardGame ? h(SideCardGame, { key: 'vsc-' + cur.key, gameKey: cur.key }) : null,
        sharpFlows.length > 0 ? h('div', { className: 'gv3-box' },
          h('h4', null, 'Polymarket Sharp Flow', h('span', { className: 'gv3-tag is-ctx' }, 'Context only')),
          sharpFlows.map(function (f) {
            return h('div', { key: f.m, style: { display: 'grid', gap: 3, borderTop: '1px solid var(--sm-bd)', paddingTop: 6 } },
              h('div', { className: 'gv3-kv', style: { borderTop: 'none', padding: 0 } },
                h('strong', null, f.label),
                h('span', { className: 'gv3-mono' }, f.leftLbl + ' ' + fmtUsd(f.leftUsd) + ' / ' + f.rightLbl + ' ' + fmtUsd(f.rightUsd))
              ),
              h('div', { className: 'gv3-bar' }, h('i', { style: { width: Math.round((f.leftUsd / f.total) * 100) + '%' } }))
            );
          })
        ) : null,
        accts.length > 0 ? h('div', { className: 'gv3-box' },
          h('h4', null, 'Tracked Polymarket Accounts', h('span', { className: 'gv3-tag is-ctx' }, 'Context only')),
          accts.map(function (ac, i) {
            var sd = ac.side === 'home' ? cur.home.abbr : ac.side === 'away' ? cur.away.abbr : ac.side;
            return h('div', { key: i, className: 'gv3-kv' },
              h('span', null, ac.who || 'Account', ' ', h('span', { className: 'gv3-mut' }, (MKT_LBL[ac.m] || ac.m) + ' ' + sd)),
              h('span', { className: 'gv3-mono' }, fmtUsd(ac.usd))
            );
          })
        ) : null,
        tickets.length > 0 ? h('div', { className: 'gv3-box' },
          h('h4', null, 'Large Exchange Tickets', h('span', { className: 'gv3-tag is-ctx' }, 'Context only')),
          tickets.map(function (tk, i) {
            var sd = tk.side === 'home' ? cur.home.abbr : tk.side === 'away' ? cur.away.abbr : tk.side;
            return h('div', { key: i, className: 'gv3-kv' },
              h('span', null, (tk.src || 'Exchange') + ' ' + sd + (tk.px != null ? ' @ ' + fmtCents(tk.px) : '')),
              h('span', { className: 'gv3-mono' }, fmtUsd(tk.usd))
            );
          })
        ) : null,
        !SideCardGame && sharpFlows.length === 0 && accts.length === 0 && tickets.length === 0
          ? h('div', { className: 'gv3-empty' }, 'No tracked Polymarket sharp activity on this game.')
          : h('div', { className: 'gv3-mut', style: { fontSize: 11 } },
              'Held-out Polymarket sharp accounts went 113-122 (48.1%) vs close. Shown for context only.')
      );
    }

    var propsCount = propPlays.length + propsList.length;
    var rail = h('aside', { className: 'gv3-rail', 'aria-label': 'Game market context' },
      h('div', { className: 'gv3-tabs', role: 'tablist' },
        [
          ['splits', 'Splits'],
          ['props', 'Props' + (propsCount ? ' (' + propsCount + ')' : '')],
          ['alerts', 'Alerts' + (alerts.length ? ' (' + alerts.length + ')' : '')],
          ['sharps', 'Sharps']
        ].map(function (t) {
          return h('button', {
            key: t[0],
            type: 'button',
            role: 'tab',
            className: 'gv3-tab',
            'aria-selected': String(railTab === t[0]),
            onClick: function () { setRailTab(t[0]); }
          }, t[1]);
        })
      ),
      renderRailBody()
    );

    /* ----- Whole-Market Move & Reverse Line Movement (Context only) ----- */
    var secRlm = rlm.moves.length > 0 ? h('section', { className: 'gv3-card', 'aria-label': 'Whole-market line movement and reverse line movement' },
      h('div', { className: 'gv3-sech' },
        h('h3', null, 'Market Move & Reverse Line Movement'),
        h('span', { className: 'gv3-tag is-ctx' }, 'Whole sportsbook market · Context only')
      ),
      h('div', { className: 'gv3-rlm-list' },
        rlm.moves.map(function (mRow) {
          var pubTxt = mRow.pubOnOther != null
            ? (mRow.isRlm
                ? 'Against ' + mRow.pubOnOther + '% of US bets on ' + mRow.otherSideLabel
                : mRow.moveBets + '% of US bets on ' + mRow.moveSideLabel)
            : '';
          var limTxt = mRow.limit ? 'Pinnacle limit ' + fmtUsd(mRow.limit) : '';
          var betTxt = mRow.bets ? mRow.bets.toLocaleString() + ' US bets' : '';
          var detailLine = [mRow.refSrc + ': ' + mRow.moveText, pubTxt, limTxt, betTxt].filter(Boolean).join(' · ');

          return h('div', { key: mRow.m, className: 'gv3-rlm-row' + (mRow.isRlm ? ' is-rlm' : '') },
            h('div', { className: 'gv3-rlm-l' },
              h('div', { className: 'gv3-rlm-top' },
                mRow.isRlm ? h('span', { className: 'gv3-tag is-warn' }, 'RLM') : h('span', { className: 'gv3-tag' }, 'MOVE'),
                h('span', null, mRow.label + ' toward ' + mRow.moveSideLabel),
                mRow.isMoneyDiv ? h('span', { className: 'gv3-tag is-ctx' }, 'Money +' + mRow.moneyGap + ' pts over bets') : null
              ),
              h('div', { className: 'gv3-rlm-sub gv3-mono' }, detailLine)
            ),
            h('div', { className: 'gv3-rlm-r gv3-mono' },
              mRow.behindBooks.length > 0
                ? h('span', { className: 'gv3-tag is-ev' }, 'Book behind: ' + mRow.behindBooks[0].quote)
                : h('span', { className: 'gv3-tag is-ctx' }, 'Move priced in'),
              mRow.behindBooks.length > 0
                ? h('span', { className: 'gv3-mut', style: { fontSize: 11 } },
                    mRow.behindBooks[0].gapPts != null
                      ? '+' + mRow.behindBooks[0].gapPts + ' pts better than ' + mRow.refSrc
                      : 'Still +EV vs fair')
                : h('span', { className: 'gv3-mut', style: { fontSize: 11 } }, 'US books already adjusted')
            )
          );
        })
      ),
      h('div', { className: 'gv3-mut', style: { fontSize: 11 } },
        'Tracks Pinnacle open-to-now moves against US sportsbook ticket and money splits. Context only: chasing a move after all US books adjust loses to the close on average; value exists only if a book is still behind.')
    ) : null;

    return h('div', { className: 'gv3' },
      topBar,
      hero,
      h('div', { className: 'gv3-grid' + (narrow ? ' is-narrow' : '') },
        h('div', { className: 'gv3-main' }, sec1, secRlm, sec2, sec3, sec4),
        rail
      )
    );
  }

  return {
    Game: Game,
    candidatesForGame: candidatesForGame,
    bookLagRows: bookLagRows,
    altLadderRows: altLadderRows,
    actionableSwitchers: actionableSwitchers,
    gamePropsList: gamePropsList,
    gameAlerts: gameAlerts,
    nonZeroFlow: nonZeroFlow
  };
});

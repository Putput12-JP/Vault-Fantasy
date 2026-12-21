/* Sharp Money V2 pages for the Halaska layout (the sidebar app in sharp-money/index.html).
   index.html is a hand-patched bundle; scripts/sharp_money_card/patch_v2.py wires these pages into it (sidebar entries, routes, the phone redirect) and exposes the
   kit this file draws with as window.__smKit(). This file holds all the V2 logic and views so it stays readable and testable.

   Rules live in sharp-money/v2/gates.js (window.V2Gates), the one copy shared with the standalone V2 page and the headless play log.
   Sharp-account money is context only: nothing here ranks by it or counts it toward an agree total.
   Evidence: docs/retro/sharp-v2-evidence.md, sharp-v2-data.md, sharp-v2-tells.md, sharp-v2-forward-log.md. */
(function () {
  'use strict';
  var LOCAL = /^(localhost|127\.0\.0\.1)$/.test(location.hostname), LIVE = /[?&]live\b/.test(location.search);
  var RAW = 'https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/', MAIN = LOCAL && !LIVE ? '/' : RAW + 'main/';
  var SRC = {
    props: RAW + 'sharp-data/props.json', nba: RAW + 'nba-live/board.json', tape: RAW + 'sharp-data/prop_close_tape.json', plays: RAW + 'sharp-data/v2_plays.json', watchLive: RAW + 'sharp-data/v2_watch.json', passedLive: RAW + 'sharp-data/v2_passed.json',
    edge: MAIN + 'data/exchange_edge_live.json', edgeRec: MAIN + 'data/exchange_edge_record.json', keys: MAIN + 'data/nfl_key_numbers.json',
    lag: MAIN + 'data/lead_lag.json', age: MAIN + 'data/book_age.json', sb: MAIN + 'data/model_scoreboard.json', backfill: MAIN + 'data/v2_backfill.json', kreads: MAIN + 'data/v2_nba_kalshi_reads.json', rg: MAIN + 'docs/prop-clv-regrade.json', tagRec: RAW + 'sharp-data/sharp_tag_record.json',
    staleRec: MAIN + 'data/stale_number_record.json',
    sharpAgree: RAW + 'pm-holders-data/pm_agree/sharp_agree.json', sharpAgreeRec: RAW + 'pm-holders-data/pm_agree/sharp_agree_record.json', pmLive: RAW + 'pm-cards-live/live.json'
  };
  var CT = { timeZone: 'America/Chicago' };
  var SPORT = { all: 'All', nfl: 'NFL', cfb: 'CFB', nba: 'NBA', cbb: 'CBB' };
  var kit = function () { return window.__smKit(); };
  var G = function () { return window.V2Gates; };

  /* ---------- data: every file the V2 pages read, fetched once, shared by all pages, refreshed every 2 minutes ---------- */
  var STORE = { files: {}, ts: 0, busy: null, subs: new Set() };
  function get(u) { return fetch(u + (u.indexOf('?') >= 0 ? '&' : '?') + 't=' + Math.floor(Date.now() / 120000), { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); }
  function fetchAll() {
    if (STORE.busy) return STORE.busy;
    var names = Object.keys(SRC);
    STORE.busy = Promise.all(names.map(function (k) { return get(SRC[k]); })).then(function (vals) {
      var f = {}; names.forEach(function (k, i) { f[k] = vals[i]; });
      STORE.files = f; STORE.ts = Date.now();
      if (G() && G().setKalshiReads) G().setKalshiReads(f.kreads);      // rule C re-scores NBA prop rows logged before rows stored Kalshi's quote
    }).then(function () { STORE.busy = null; STORE.subs.forEach(function (fn) { fn(); }); }, function () { STORE.busy = null; });
    return STORE.busy;
  }
  function useFiles() {
    var U = kit().U, s = U.useState(0), set = s[1];
    U.useEffect(function () {
      var fn = function () { set(function (x) { return x + 1; }); };
      STORE.subs.add(fn);
      loadAssets();
      if (!STORE.ts || Date.now() - STORE.ts > 100000) fetchAll();
      var t = setInterval(function () { if (Date.now() - STORE.ts > 110000) fetchAll(); }, 30000);
      return function () { STORE.subs.delete(fn); clearInterval(t); };
    }, []);
    return STORE.files;
  }
  /* Take a stance: one side per market. For each prop (player, stat, line) and each game market, keep the side with the better edge and drop the other, so a
     bet never shows up as both Over and Under. Candidates on the favoured side stay (the same side can be priced at a book and at an exchange). */
  function stance(list) { return G().stance(list); }
  /* CFB Novig's in-sample rebuild from the stored Play, Watch and Passed rows (backfill included): one function, so the Record card and the rule chip agree. */
  function cfbRebuild(F) { return G().cfbNovigRebuild(['play', 'watch', 'pass'].map(function (t) { return rowsRaw(F, t).map(function (r) { return r.p; }); })); }
  function useBuilt(D, F) {
    var U = kit().U;
    return U.useMemo(function () {
      if (!D || !G()) return { all: [], cand: [] };
      var b = G().build({ D: D, P: F.props, T: F.tape, E: F.edge, N: F.nba, L: F.plays, CR: cfbRebuild(F), now: Date.now() / 1000 });
      return { all: stance(b.all), cand: stance(b.cand) };
    }, [D && D.ts, STORE.ts]);
  }

  /* ---------- small helpers ---------- */
  var pct = function (x, d) { return G().pct(x, d); }, spct = function (x, d) { return G().spct(x, d); }, sgn = function (n) { return G().sgn(n); };
  var am = function (n) { return n == null ? '-' : (n > 0 ? '+' : '') + n; };
  var mean = function (a) { return a.length ? a.reduce(function (s, x) { return s + x; }, 0) / a.length : null; };
  function when(ts) { return new Date(ts * 1000).toLocaleString('en-US', Object.assign({ weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }, CT)).replace(/[ ,]/g, function (c) { return c === ',' ? '' : ' '; }) + ' CT'; }
  function dur(sec) { var m = Math.round(sec / 60); return m < 1 ? 'under a minute' : m < 60 ? m + ' min' : m < 1440 ? Math.round(m / 60) + ' h' : Math.round(m / 1440) + ' d'; }
  var tnow = function () { return Date.now() / 1000; };

  /* ---------- stale data notice. The refresh job runs 9 AM to 11 PM Central plus 6:00 AM, so overnight gaps are normal. ---------- */
  function maxGapHours(dateCT) {
    var p = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Chicago', hour: 'numeric', minute: 'numeric', hourCycle: 'h23' }).formatToParts(dateCT), hh = 0, mm = 0;
    p.forEach(function (x) { if (x.type === 'hour') hh = +x.value % 24; if (x.type === 'minute') mm = +x.value; });
    var m = hh * 60 + mm;
    return m >= 9 * 60 + 40 && m < 23 * 60 + 30 ? 2 : 8;
  }
  /* Age in seconds when the play log is older than the allowed gap, else null (also null when there is no usable timestamp). */
  function staleAge(updated, nowSec) {
    if (typeof updated !== 'number' || !isFinite(updated) || typeof nowSec !== 'number' || !isFinite(nowSec)) return null;
    var age = nowSec - updated;
    return age > maxGapHours(new Date(nowSec * 1000)) * 3600 ? age : null;
  }
  function staleHtml(F, pal, nowSec) {
    var up = F && F.plays ? F.plays.updated : null, age = staleAge(up, nowSec == null ? tnow() : nowSec);
    if (age == null) return '';
    return '<div role="status" style="border:1px solid ' + mix(pal.warn, 45) + ';background:' + mix(pal.warn, 12) + ';border-radius:14px;padding:10px 12px;font-size:13px;color:' + pal.text + '">The play log is behind. It last updated ' + dur(age) + ' ago (' + when(up) + '). Plays and results after that are not shown yet, so the record below may be missing the newest games.</div>';
  }
  /* Open or closed choice of the Latest results lists, kept per tier across the 2 minute refresh (the record HTML is rebuilt each time). */
  var RECOPEN = {};

  /* ---------- scoring a rule: same rule as docs/signal-research.md. Trust needs 100+ games, z of 1.64+ against the price and positive CLV ---------- */
  function stat(rows) {
    var g = rows.filter(function (r) { return r.result === 1 || r.result === -1; }), w = g.filter(function (r) { return r.result === 1; }).length, n = g.length;
    var f = g.filter(function (r) { return r.fair != null; }), fw = f.filter(function (r) { return r.result === 1; }).length;
    var ex = f.length ? fw / f.length - mean(f.map(function (r) { return r.fair; })) : null;
    var v = f.reduce(function (s, r) { return s + r.fair * (1 - r.fair); }, 0), z = f.length && v > 0 ? (fw - f.reduce(function (s, r) { return s + r.fair; }, 0)) / Math.sqrt(v) : null;
    var c = rows.filter(function (r) { return r.clv != null; }).map(function (r) { return r.clv; });
    var u = rows.filter(function (r) { return r.units != null; }).map(function (r) { return r.units; }).sort(function (a, b) { return b - a; });
    var top = u.slice(0, 5).filter(function (x) { return x > 0; }).reduce(function (s, x) { return s + x; }, 0), tot = u.reduce(function (s, x) { return s + x; }, 0);
    var verdict = n < 30 ? ['Too few', 'muted'] : (n >= 100 && z != null && z >= 1.64 && mean(c) > 0) ? ['Trust', 'success'] : (ex != null && ex <= 0) ? ['Ignore', 'danger'] : ['Watch', 'warning'];
    return { n: n, w: w, l: n - w, win: n ? w / n : null, ex: ex, z: z, clv: c.length ? mean(c) : null, clvN: c.length, fn: f.length, units: u.length ? tot : null, uN: u.length, unitsNoTop5: u.length ? tot - top : null, verdict: verdict };
  }
  function rules(D) {
    var pk = ((D && D.picks) || []).filter(function (p) { return p.result === 1 || p.result === -1 || p.result === 0; });
    var kind = function (k) { return pk.filter(function (p) { return p.kinds && p.kinds.length === 1 && p.kinds[0] === k; }); };
    var cards = [
      ['Pinnacle line move', 'The line moved toward this side. Only picks where this was the one signal.', stat(kind('line'))],
      ['Money vs bets', 'More of the money than the bets is on this side. Only picks where this was the one signal.', stat(kind('money'))],
      ['+EV at a book', 'A US book still hangs a price Pinnacle says is good. Only picks where this was the one signal.', stat(kind('behind'))],
      ['Two signals agree', 'The headline of the old Top Reads. It went worse than one signal on its own.', stat(pk.filter(function (p) { return p.kinds && p.kinds.length === 2; }))],
      ['Three signals agree', 'Too few games to say anything.', stat(pk.filter(function (p) { return p.kinds && p.kinds.length === 3; }))],
      ['Both sides flagged', 'The same market flagged on both sides. No play is made from these.', stat(pk.filter(function (p) { return p.conflict; }))]];
    var ctx = stat(((D && D.sharpContext) || []).filter(function (p) { return p.result === 1 || p.result === -1 || p.result === 0; }));
    return { pk: pk, cards: cards, ctx: ctx };
  }

  /* ---------- view kit ---------- */
  /* Keyboard for clickable rows (Passed, Open): Enter and Space do what a click does, like the kit's card handler.
     Only when the row itself has focus, so a key press inside a nested control is left alone. */
  function rowKeys(onClick) {
    if (!onClick) return undefined;
    return function (e) { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onClick(e); } };
  }
  function ui() {
    var k = kit(), n = k.V(), h = k.U.createElement, z = k.z;
    var lab = { textTransform: 'uppercase', letterSpacing: '0.1em' };
    var tone = function (x) { return x == null ? 'muted' : x > 0 ? 'ok' : x < 0 ? 'bad' : 'muted'; };
    var tile = function (label, value, sub, t) {
      return h('div', { style: { background: n.bgSubtle, borderRadius: z.radius.md, padding: '10px 12px', minWidth: 0 } },
        h(k.T, { size: 'xs', mono: true, style: lab }, label), h('div', null, h(k.M, { size: 'lg', mono: true, weight: 'semibold' }, value)),
        sub != null ? h(k.se, { tone: t || 'muted', size: 'sm', mono: true }, sub) : null);
    };
    var kv = function (label, value, t, key) {
      return h('div', { key: key || label, style: { display: 'flex', justifyContent: 'space-between', gap: 12, padding: '7px 0', borderTop: '1px solid ' + n.borderSubtle } },
        h(k.T, { size: 'sm' }, label), h(k.se, { tone: t, size: 'sm', mono: true, weight: 'medium', style: { textAlign: 'right' } }, value));
    };
    var grid = function (min, kids, gap) { return h('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill,minmax(min(' + min + 'px,100%),1fr))', gap: gap || 12, alignItems: 'start' } }, kids); };
    var row = function (cols, cells, key, onClick, head) {
      return h('div', { key: key, onClick: onClick, role: onClick ? 'button' : undefined, tabIndex: onClick ? 0 : undefined, onKeyDown: rowKeys(onClick),
        style: { display: 'grid', gridTemplateColumns: cols, gap: 10, alignItems: 'center', padding: head ? '8px 14px' : '10px 14px', borderTop: head ? 'none' : '1px solid ' + n.borderSubtle, cursor: onClick ? 'pointer' : 'default', minWidth: 0 } }, cells);
    };
    var th = function (t, i) { return h('span', { key: i, style: { textAlign: i ? 'right' : 'left' } }, h(k.Lp, null, t)); };
    var td = function (c, i, o) { return h('span', { key: i, style: { textAlign: i ? 'right' : 'left', minWidth: 0 } }, c); };
    var table = function (min, rows) { return h(k.K, { padding: 0 }, h('div', { style: { overflowX: 'auto' } }, h('div', { style: { minWidth: min } }, rows))); };
    return { k: k, n: n, h: h, z: z, lab: lab, tone: tone, tile: tile, kv: kv, grid: grid, row: row, th: th, td: td, table: table };
  }
  function Wait(p) { var k = kit(), h = k.U.createElement; return h('div', { style: { display: 'grid', gap: 12, marginTop: 20 } }, h(k._a, { height: 96, rounded: true }), h(k._a, { height: 220, rounded: true })); }
  function Details(u, title, body) {
    var h = u.h, n = u.n;
    return h('details', { style: { margin: '12px 0', border: '1px solid ' + n.border, borderRadius: u.z.radius.md, padding: '10px 14px' } },
      h('summary', { style: { cursor: 'pointer', color: n.text, fontWeight: 600, fontSize: 14 } }, title), h('div', { style: { marginTop: 8, display: 'grid', gap: 6 } }, body));
  }

  /* ---------- Plays ---------- */
  var TIER = { play: ['Plays', 'success'], watch: ['Watch', 'warning'], pass: ['Passed', 'default'], open: ['Open', 'accent'] };
  function palOf(n) { return { text: n.text, mut: n.textSecondary, dim: n.textTertiary, line: n.border, bg: n.bg, tile: n.bgSubtle, acc: n.accent, good: n.success, bad: n.danger, warn: n.warning }; }
  function PlayCard(u, c, openGame, F, D) {
    var k = u.k, h = u.h, go = c.gk && openGame ? function () { openGame(c.gk); } : undefined;
    return h(k.K, { key: c.id, padding: 0, hover: !!go, onClick: go }, h('div', { dangerouslySetInnerHTML: { __html: cardHtml(c, F, palOf(u.n), D) } }));
  }
  function PassRow(u, c, openGame) {
    var h = u.h, k = u.k;
    return u.row('minmax(0,1fr) auto', [
      h('div', { key: 'a', style: { minWidth: 0 } }, h(k.M, { size: 'base', weight: 'semibold' }, c.title), h(k.T, { size: 'sm' }, '  at ' + c.price.book + ' ' + am(c.price.am)), h('div', null, h(k.T, { size: 'sm' }, c.reasons[0]))),
      h('div', { key: 'b', style: { textAlign: 'right' } }, h(k.T, { size: 'xs', mono: true }, SPORT[c.sport] + ' · ' + (c.start ? when(c.start).split(' ').slice(0, 3).join(' ') : '')))
    ], c.id, c.gk && openGame ? function () { openGame(c.gk); } : undefined);
  }
  function OpenRow(u, r, openGame) {
    var h = u.h, k = u.k, p = r.p, f = p.first || {}, px = f.price || {}, gk = p.game && p.game.gk;
    return u.row('minmax(0,1fr) auto', [
      h('div', { key: 'a', style: { minWidth: 0 } }, h(k.M, { size: 'base', weight: 'semibold' }, f.title), h(k.T, { size: 'sm' }, '  at ' + px.book + ' ' + am(px.am)),
        h('div', null, h(k.T, { size: 'xs' }, (f.sub || '') + ' · first seen ' + when(p.firstSeen) + ' · ' + (f.refs || []).map(function (x) { return x.n + ' ' + spct(x.edge); }).join(', ')))),
      h('div', { key: 'b', style: { textAlign: 'right' } }, h(k.T, { size: 'xs', mono: true }, SPORT[p.sport] + ' · ' + (p.start ? when(p.start).split(' ').slice(0, 3).join(' ') : '')))
    ], p.id, gk && openGame ? function () { openGame(gk); } : undefined);
  }
  function Plays(props) {
    var k = kit(), U = k.U, h = U.createElement, F = useFiles(), built = useBuilt(props.D, F), u = ui(), n = u.n;
    var s = U.useState('play'), tier = s[0], setTier = s[1], s2 = U.useState(12), nProps = s2[0], setNProps = s2[1];
    if (!G()) return h('div', null, h(k.T, { size: 'base' }, 'The V2 rules did not load. Reload the page.'));
    if (!STORE.ts) return h(Wait);
    var sport = props.sport || 'all';
    var inSport = function (c) { return sport === 'all' || c.sport === sport; };
    var list = function (t) { return built.cand.filter(function (c) { return c.tier === t && inSport(c); }); };
    var nP = list('play').length, nW = list('watch').length, nX = list('pass').length;
    var openR = openRows(F, sport), nO = openR.length;
    var opts = ['Plays ' + nP, 'Open ' + nO, 'Watch ' + nW, 'Passed ' + nX], cur = tier === 'play' ? opts[0] : tier === 'open' ? opts[1] : tier === 'watch' ? opts[2] : opts[3];
    var items = list(tier);
    var body;
    if (tier === 'open') body = openR.length ? h(k.K, { padding: 0 }, openR.map(function (r) { return OpenRow(u, r, props.openGame); })) : h(k.K, { padding: 20 }, h(k.M, { size: 'md', weight: 'medium' }, 'No open plays'), h('div', { style: { marginTop: 4 } }, h(k.T, { size: 'base' }, 'Plays that were logged and are still waiting on the game. Settled plays are in the record above.')));
    else if (tier === 'pass') body = items.length ? h(k.K, { padding: 0 }, items.map(function (c) { return PassRow(u, c, props.openGame); })) : h(k.K, { padding: 20 }, h(k.M, { size: 'md', weight: 'medium' }, 'Nothing passed over'));
    else if (!items.length) body = h(k.K, { padding: 20 }, h(k.M, { size: 'md', weight: 'medium' }, tier === 'play' ? 'Nothing clears every gate right now' : 'Nothing on watch'),
      h('div', { style: { marginTop: 4 } }, h(k.T, { size: 'base' }, tier === 'play' ? 'That is the honest answer.' + (nW ? ' ' + nW + ' price' + (nW === 1 ? ' has' : 's have') + ' one reference only (Watch).' : '') + (nX ? ' ' + nX + ' looked good against one price but failed a gate (Passed).' : '') : 'Prices that beat one reference but have no second price to confirm them.')));
    else if (tier === 'play') {
      /* Plays remake: lead with the best edge, then a compact board. Rank is by worst-case edge (or M6 calibrated edge for nba-m6-edge). */
      var edgeOf = function (c) { if (c.rule === 'nba-m6-edge' && c.m6Edge != null) return c.m6Edge; var e = c.refs.length > 1 && c.worst != null ? c.worst : (c.refs[0] ? c.refs[0].edge : null); return e == null ? -9 : e; };
      var ranked = items.slice().sort(function (a, b) { return edgeOf(b) - edgeOf(a); });
      var face = function (c, mode) { var go = c.gk && props.openGame ? function () { props.openGame(c.gk); } : undefined; return h('div', { key: c.id, onClick: go, style: { cursor: go ? 'pointer' : 'default' }, dangerouslySetInnerHTML: { __html: cardHtml(c, F, palOf(n), props.D, mode) } }); };
      body = h('div', { style: { display: 'grid', gap: 20 } }, face(ranked[0], 'lead'), ranked.length > 1 ? h('div', null, h(k.je, { hint: ranked.length - 1 + ' more clear every gate' }, 'The rest of the board'), h(k.K, { padding: 0 }, ranked.slice(1).map(function (c) { return face(c, 'row'); }))) : null);
    }
    else body = u.grid(420, items.map(function (c) { return PlayCard(u, c, props.openGame, F, props.D); }));
    var propRows = built.all.filter(function (c) { return c.kind === 'prop' && inSport(c); }).sort(function (a, b) { return (b.worst == null ? -9 : b.worst) - (a.worst == null ? -9 : a.worst); });
    var cols = 'minmax(0,1fr) 150px 80px 80px 80px';
    var wide = !props.narrow;
    var table = propRows.length ? u.table(wide ? 560 : 360, [u.row(wide ? cols : 'minmax(0,1fr) 70px 70px', wide ? ['Prop', 'Best US price', 'Pinnacle', 'Exchange', 'Worst'].map(u.th) : ['Prop', 'Pinnacle', 'Exchange'].map(u.th), 'head', null, true)].concat(propRows.slice(0, nProps).map(function (c) {
      var pin = c.refs.find(function (r) { return r.n === 'Pinnacle'; }), ex = c.refs.find(function (r) { return r.n === 'Exchange'; });
      var e = function (r) { return r ? h(k.se, { tone: r.edge >= G().GATES.MIN_EDGE ? 'ok' : r.edge < 0 ? 'bad' : 'muted', size: 'sm', mono: true }, spct(r.edge)) : h(k.T, { size: 'sm' }, '-'); };
      var name = h('div', { style: { minWidth: 0 } }, h(k.M, { size: 'sm', weight: 'medium' }, c.title), h('div', null, h(k.T, { size: 'xs' }, c.sub + ' · ' + (c.start ? when(c.start) : '') + ' · ' + (c.tier === 'play' ? 'Play' : c.tier === 'watch' ? 'Watch' : c.tier === 'pass' ? 'Pass' : 'No edge'))));
      return wide ? u.row(cols, [name, h(k.M, { size: 'sm', mono: true }, c.price.book + ' ' + am(c.price.am)), e(pin), e(ex), c.worst == null || c.refs.length < 2 ? h(k.T, { size: 'sm' }, '-') : h(k.se, { tone: c.worst >= G().GATES.MIN_EDGE ? 'ok' : 'muted', size: 'sm', mono: true }, spct(c.worst))].map(u.td), c.id)
        : u.row('minmax(0,1fr) 70px 70px', [name, e(pin), e(ex)].map(u.td), c.id);
    })).concat(propRows.length > nProps ? [h('div', { key: 'more', style: { padding: 12, borderTop: '1px solid ' + n.borderSubtle } }, h(k.co, { variant: 'secondary', size: 'sm', onClick: function () { setNProps(nProps + 20); } }, 'Show more (' + (propRows.length - nProps) + ' left)'))] : [])) : h(k.K, { padding: 20 }, h(k.T, { size: 'base' }, 'No prop with a usable price right now. The board lists only players whose game has not started.'));
    var gates = G().GATES;
    var stale = staleHtml(F, palOf(n));
    return h('div', { style: { display: 'grid', gap: 14, marginTop: 20 } },
      stale ? h('div', { dangerouslySetInnerHTML: { __html: stale } }) : null,
      h('div', { style: { display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' } }, h(k.ve, { options: opts, value: cur, onChange: function (o) { setTier(o === opts[0] ? 'play' : o === opts[1] ? 'open' : o === opts[2] ? 'watch' : 'pass'); } }),
        h(k.T, { size: 'sm' }, 'Props are ranked by the edge against the exchange (the anchor, with Pinnacle as the check); games by the worst case of both fair prices. Sport filter: top bar.')),
      body,
      h('div', { dangerouslySetInnerHTML: { __html: recordHtml(F, palOf(n), tier === 'open' ? 'play' : tier, sport) } }),
      Details(u, 'How a play qualifies', [
        h(k.T, { key: 1, size: 'sm' }, '1. The price is at a US sportsbook (not a pick’em app, and not the exchange used as the check).'),
        h(k.T, { key: 2, size: 'sm' }, '2. Two independent fair prices exist: the exchange (Kalshi and Novig at the exact line) and Pinnacle.'),
        h(k.T, { key: 3, size: 'sm' }, '3. Props are anchored on the exchange: the price must beat the exchange by ' + pct(gates.MIN_EDGE, 0) + ' or more, Pinnacle must sit within ' + gates.AGREE * 100 + ' points and must not price it the other way. Games must beat both by ' + pct(gates.MIN_EDGE, 0) + '.'),
        h(k.T, { key: 4, size: 'sm' }, '4. The edge is not over ' + pct(gates.BIG_EDGE, 0) + ': calls that big have lost money (21-32, ROI -15%).'),
        h(k.T, { key: 5, size: 'sm' }, '5. Both sides of the same market are not flagged at once.'),
        h(k.T, { key: 'g1', size: 'sm' }, '6. Games and NFL props: the price is ' + Math.round(gates.MIN_PRICE * 100) + '% or better: plays priced under that went 67-79 (ROI -6%) on 146 settled live plays; at ' + Math.round(gates.MIN_PRICE * 100) + '% and up they went 33-11 (ROI +26%).'),
        h(k.T, { key: 'g2', size: 'sm' }, '7. The game is under ' + gates.EARLY_H + ' hours away: calls made ' + gates.EARLY_H + 'h or more out went 18-27 (ROI -22%) on 45 settled live plays.'),
        h(k.T, { key: 7, size: 'sm' }, 'NBA props (market edge — Rule C): in place of step 6, Pinnacle and the exchange must agree within ' + Math.round(gates.NBA_FAIR_AGREE * 100) + ' point, Kalshi must quote the line, and the price must beat the exchange by ' + Math.round(gates.NBA_MIN_EDGE * 100) + '% or more (unders on threes, rebounds and points are held back since Dec 8). Capped at ' + gates.NBA_CAP + ' a night, locked 15 minutes before each game\u2019s tip.'),
        h(k.T, { key: 'm6', size: 'sm' }, 'NBA props (model rules, tagged Untested): M6 Edge (Grade v2 B+ or better on the M6 model\u2019s side, 75/25 calibrated edge 2%+ at -100 or shorter, max 1 prop per player, then 10 a night shared with 7 Presets, M6 Edge first, max 2 per game, registered Dec 10) and Rebounds A grades (top 3 a night; monitored for negative CLV). Both lock 15 minutes before each game\u2019s tip. Legacy 5-of-5 signals and Assists A- over were retired forward-only Dec 10; CFB Novig was retired forward-only Dec 11.'),
        h(k.T, { key: 6, size: 'sm' }, 'A play is a better price than the market, not a prediction. Sharp-account money is context only and never ranks a play.')]),
      h(k.je, { hint: 'Every prop on the board against both references' }, 'Prop prices'), table);
  }

  /* ---------- Stale number replay helpers (reads live data/stale_number_record.json; never hardcodes counts) ---------- */
  function staleCut(F, sport, thr) {
    var bs = F && F.staleRec && F.staleRec.by_sport && F.staleRec.by_sport[sport];
    if (!bs || !Array.isArray(bs.cut)) return null;
    for (var i = 0; i < bs.cut.length; i++) {
      var c = bs.cut[i];
      if (c && c.tag === 'all' && Math.abs(c.thr - thr) < 1e-6) return c;
    }
    return null;
  }
  function staleSummaryLine(F, sport) {
    var c1 = staleCut(F, sport, 1.0), c2 = staleCut(F, sport, 2.0);
    if (!c1 || !c1.games) return 'Live replay record is loading; verify the number and price on the book before acting.';
    var pr = c1.priced || {}, exp = pr.exp || {}, real = pr.real || {}, evc = pr.exp_vs_control || null;
    var parts = ['Replay (' + SPORT[sport] + ' ' + c1.games + ' games at 1+ pt): ' + pct(c1.beat, 0) + ' beat close'];
    if (c1.mean != null) parts[0] += ' (' + (c1.mean >= 0 ? '+' : '') + c1.mean.toFixed(2) + ' pts CLV)';
    if (exp.mean != null) parts.push(spct(exp.mean, 2) + (exp.ci95 != null ? ' +/- ' + pct(exp.ci95, 2) : '') + ' EV vs close' + (evc && evc.delta != null ? ' (' + spct(evc.delta, 1) + ' vs control)' : ''));
    if (real.games && real.mean != null) parts.push(spct(real.mean, 1) + ' real ROI (' + real.games + ' games' + (pr.price_mean ? ', avg ' + Math.round(pr.price_mean) : '') + ')');
    var tail = '';
    if (c2 && c2.games >= 15 && c2.priced && c2.priced.exp && c2.priced.exp.mean != null) {
      tail = ' At 2+ pts (' + c2.games + ' games): ' + pct(c2.beat, 0) + ' beat close, ' + spct(c2.priced.exp.mean, 2) + ' EV.';
    }
    if (sport === 'cbb' && real.mean != null && real.mean < 0) {
      tail += ' Juice on CBB absorbs most of the line gap.';
    }
    return parts.join(', ') + '.' + tail;
  }

  /* ---------- Signals ---------- */
  function SigCard(u, name, desc, s) {
    var k = u.k, h = u.h, vv = s.verdict;
    return h(k.K, { key: name, padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } },
      h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: 8 } }, h(k.T, { size: 'xs', mono: true, style: u.lab }, name), h(k.oe, { variant: vv[1] === 'muted' ? 'default' : vv[1] }, vv[0])),
      h(k.M, { size: 'lg', mono: true, weight: 'semibold' }, s.n ? s.w + '-' + s.l : 'none graded'),
      h(k.T, { size: 'sm' }, s.n ? pct(s.win) + ' won' + (s.ex != null ? '. On the ' + s.fn + ' picks that logged the market’s fair price, ' + (s.ex >= 0 ? '+' : '') + (s.ex * 100).toFixed(1) + ' pts against the chance those prices implied.' : '') : ''),
      u.kv('Closing-line value', s.clv == null ? '-' : spct(s.clv) + ' (' + s.clvN + ')', s.clv == null ? 'muted' : s.clv > 0 ? 'ok' : 'bad'),
      s.units != null ? u.kv('Units at stored price', sgn(+s.units.toFixed(1)) + 'u (' + s.uN + ' priced; ' + sgn(+s.unitsNoTop5.toFixed(1)) + 'u without the 5 biggest wins)', 'muted') : null,
      h(k.T, { size: 'xs' }, desc)));
  }
  function Signals(props) {
    var k = kit(), h = k.U.createElement, F = useFiles(), u = ui(), D = props.D;
    var r = rules(D), P = F.props, rec = P && P.propRecord && P.propRecord.all, er = F.edgeRec && F.edgeRec.summary;
    var cards = r.cards.map(function (c) { return SigCard(u, c[0], c[1], c[2]); });
    var out = [h(k.T, { key: 'i', size: 'sm' }, 'What each signal has actually done, measured against the price it was taken at. Trust needs 100+ games, a win rate clearly above that price (z of 1.64+) and positive closing-line value. ' + r.pk.length + ' graded picks. Nothing has reached Trust.'),
      u.grid(330, cards)];
    if (rec) { var hasX = rec.clvXN > 0; out.push(h(k.je, { key: 'pj', hint: 'every call, flat 1 unit' }, 'Prop board calls'),
      h(k.K, { key: 'pk', padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } }, h(k.M, { size: 'lg', mono: true, weight: 'semibold' }, rec.w + '-' + rec.l), h(k.T, { size: 'sm' }, 'ROI ' + spct(rec.roi) + ' on ' + (rec.w + rec.l) + ' settled.'),
        u.kv('CLV on the old close (the price that raised the call)', spct(rec.clv), 'muted'), u.kv('CLV against the exchange close', hasX ? spct(rec.clvX) + ' (' + rec.clvXN + ')' : 'arrives with the next data update', hasX ? (rec.clvX > 0 ? 'ok' : 'bad') : 'muted')))); }
    if (er) out.push(h(k.je, { key: 'ej', hint: 'since ' + (F.edgeRec.since || '') }, 'Novig under Pinnacle'), h(k.K, { key: 'ek', padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } },
      h(k.M, { size: 'lg', mono: true, weight: 'semibold' }, er.wins + '-' + (er.graded - er.wins)), h(k.T, { size: 'sm' }, 'Closing-line value ' + (er.mean_clv == null ? '-' : spct(er.mean_clv / 100, 2)) + ' on ' + er.n_same + ' same-line calls; beat the close ' + (er.beat_close == null ? '-' : pct(er.beat_close, 0)) + '.'))));
    var staleCard = null;
    if (F.staleRec && F.staleRec.by_sport) {
      var stRows = [];
      ['nba', 'cfb', 'cbb', 'nfl'].forEach(function (sp) {
        var c1 = staleCut(F, sp, 1.0);
        if (!c1 || !c1.games) return;
        var pr = c1.priced || {}, exp = pr.exp || {}, real = pr.real || {}, evc = pr.exp_vs_control || null;
        var val = c1.games + 'g · ' + pct(c1.beat, 0) + ' beat close · ' + (c1.mean >= 0 ? '+' : '') + c1.mean.toFixed(2) + ' pts';
        if (exp.mean != null) val += ' · EV ' + spct(exp.mean, 2);
        if (evc && evc.delta != null) val += ' (' + spct(evc.delta, 1) + ' vs ctrl)';
        if (real.games && real.mean != null) val += ' · ROI ' + spct(real.mean, 1);
        var strong = exp.mean != null && exp.ci95 != null && (exp.mean - exp.ci95) > 0;
        var tone = sp === 'cbb' && real.mean != null && real.mean < 0 ? 'muted' : strong || (evc && evc.ci95 != null && evc.delta - evc.ci95 > 0) ? 'ok' : 'muted';
        stRows.push(u.kv(SPORT[sp] + ' (1+ pt)', val, tone, 'stale-' + sp));
      });
      if (stRows.length) {
        var nbaC2 = staleCut(F, 'nba', 2.0);
        var nba2Note = nbaC2 && nbaC2.games && nbaC2.priced && nbaC2.priced.exp && nbaC2.priced.exp.mean != null
          ? ' NBA at 2+ pts (' + nbaC2.games + ' games): ' + pct(nbaC2.beat, 0) + ' beat close, ' + spct(nbaC2.priced.exp.mean, 2) + ' EV vs close.'
          : '';
        staleCard = h(k.K, { key: 'stalerec', padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } },
          h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: 8 } },
            h(k.T, { size: 'xs', mono: true, style: u.lab }, 'Stale number (book tape replay)'),
            h(k.oe, { variant: 'success' }, 'Positive EV: NBA & CFB')),
          h(k.T, { size: 'sm' }, 'Live replay from data/stale_number_record.json when Pinnacle moves, 2+ US books follow, and one US book still hangs 1+ pt behind. Positive EV vs close on NBA and CFB; CBB juice absorbs the gap.' + nba2Note + ' Context only: not in Top Reads or any agree total.'),
          stRows));
      }
    }
    var saCard = null;
    if (F.sharpAgreeRec && F.sharpAgreeRec.sports) {
      var saRows = [];
      ['nba', 'nfl'].forEach(function (sp) {
        var sd = F.sharpAgreeRec.sports[sp], cs = sd && sd.cells;
        if (!cs) return;
        [['agree', 'On this side'], ['none', 'No CLV sharps'], ['against', 'Against']].forEach(function (pair) {
          var cell = cs[pair[0]];
          if (!cell || !cell.rows) return;
          var clvTxt = cell.clv == null ? '-' : spct(cell.clv, 2) + ' CLV (' + (cell.rows_clv || 0) + ')';
          var roiTxt = cell.roi == null ? '' : ' · ROI ' + spct(cell.roi, 1) + ' (' + cell.rows + ')';
          saRows.push(u.kv(SPORT[sp] + ' · ' + pair[1], clvTxt + roiTxt, cell.clv == null ? 'muted' : cell.clv > 0 ? 'ok' : 'bad', sp + '-' + pair[0]));
        });
      });
      if (saRows.length) {
        saCard = h(k.K, { key: 'pmagree', padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } },
          h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: 8 } },
            h(k.T, { size: 'xs', mono: true, style: u.lab }, 'CLV sharps on V2 games (NBA / NFL)'),
            h(k.oe, { variant: 'warning' }, 'Untested · underpowered')),
          h(k.T, { size: 'sm' }, 'Point-in-time frozen Polymarket CLV wallets matched to V2 game candidates (Play, Watch, and Passed). Context badge only; never changes gates, sizes, ranking, or agree totals.'),
          saRows));
      }
    }
    out.push(h(k.je, { key: 'cj', hint: 'never ranks a play' }, 'Context only'),
      u.grid(330, [staleCard, SigCard(u, 'Sharp accounts (Polymarket)', 'Accounts whose past $1k+ bets beat the close. Held out, they did not beat it: 113-122 (48.1%). Shown for context only; never counts toward an agree total.', r.ctx), saCard].filter(Boolean)));
    return h('div', { style: { display: 'grid', gap: 14, marginTop: 20 } }, out);
  }

  /* ---------- Record ---------- */
  var PLAY_STATE = { won: ['Won', 'success'], lost: ['Lost', 'danger'], push: ['Push', 'default'], void: ['Void', 'default'], open: ['Open', 'accent'] };
  function rowOf(p) {
    var set = p.status === 'won' || p.status === 'lost' || p.status === 'push', f = p.first || {};
    var fair = f.fairMean != null ? f.fairMean : (f.refs && f.refs.length ? mean(f.refs.map(function (r) { return r.p; })) : null);
    return { p: p, result: p.status === 'won' ? 1 : p.status === 'lost' ? -1 : p.status === 'push' ? 0 : null, fair: fair, clv: p.clv == null ? null : p.clv, units: set ? p.units : null };
  }
  function v2Rows(PL) { return Object.values((PL && PL.plays) || {}).map(rowOf); }
  /* The official record: the live log plus the settled plays backfilled from a finished slate (data/v2_backfill.json). Backfilled rows carry p.backfill. */
  var TIERKEY = { play: ['plays', 'plays'], watch: ['watchLive', 'watch'], pass: ['passedLive', 'passed'] };
  function rowsRaw(F, tier) {
    var k = TIERKEY[tier || 'play'], rows = v2Rows(F[k[0]]), B = F.backfill;
    if (B && B[k[1]]) Object.keys(B[k[1]]).forEach(function (id) { var p = B[k[1]][id]; if (p.status === 'won' || p.status === 'lost' || p.status === 'push') rows.push(rowOf(p)); });
    return rows;
  }
  /* The strict gates (a price under 55%, a call 48h or more out) re-score the stored record from each play's first-sight fields. A stored play that fails one is
     held back: out of the Play record, in the Passed record, with its row in the log untouched. */
  function held(r) { return !!(G() && G().heldBack(r.p).length); }
  /* Rule C (NBA props) works the other way too: a Passed NBA prop it would have played counts in the Play record and leaves Passed. Rows first seen
     before GATES.NBA_FAIR_SINCE are rebuilt from stored fields, in-sample for the search that found the rule. */
  function promo(r) { return !!(G() && G().promoted && G().promoted(r.p)); }
  function promotedRows(F) {
    var ids = {}; rowsRaw(F, 'play').forEach(function (r) { ids[r.p.id] = 1; });
    return rowsRaw(F, 'pass').filter(function (r) { return promo(r) && !ids[r.p.id]; }).map(function (r) { r.promoted = true; return r; });
  }
  /* The nightly NBA cap (GATES.NBA_CAP) on the record: the plays the gates still pass, with each night's NBA props past the top 5 held back. */
  function capSplit(F) {
    var base = rowsRaw(F, 'play').filter(function (r) { return !held(r); }).concat(promotedRows(F));
    var out = G() && G().capOut ? G().capOut(base.map(function (r) { return r.p; })) : { has: function () { return false; } };
    return { keep: base.filter(function (r) { return !out.has(r.p.id); }), capped: base.filter(function (r) { return out.has(r.p.id); }).map(function (r) { r.capped = true; return r; }) };
  }
  function rowsAll(F, tier) {
    tier = tier || 'play';
    var rows = rowsRaw(F, tier);
    if (tier === 'play') return capSplit(F).keep;
    if (tier === 'pass') { var seen = {}; rows = rows.filter(function (r) { return !promo(r); }); rows.forEach(function (r) { seen[r.p.id] = 1; }); return rows.concat(rowsRaw(F, 'play').filter(function (r) { return held(r) && !seen[r.p.id]; }), capSplit(F).capped.filter(function (r) { return !seen[r.p.id]; })); }
    return rows;
  }
  function heldRows(F) { return rowsRaw(F, 'play').filter(held); }
  /* Logged plays still waiting to settle. They leave the live Plays list once a gate stops clearing, but stay in the record, so this is the only list of them. */
  function openRows(F, sport) { return rowsAll(F, 'play').filter(function (r) { return r.p.status === 'open' && (!sport || sport === 'all' || r.p.sport === sport); }).sort(function (a, b) { return a.p.start - b.p.start; }); }
  function LedgerCard(u, name, desc, rows) {
    var k = u.k, h = u.h, s = stat(rows), cnt = function (x) { return rows.filter(function (r) { return r.p.status === x; }).length; };
    var wins = rows.filter(function (r) { return r.units > 0; }).map(function (r) { return r.units; }).sort(function (a, b) { return b - a; }).slice(0, 5), wsum = wins.reduce(function (a, b) { return a + b; }, 0);
    var roi = s.n && s.units != null ? s.units / s.n : null, roiX = s.n > wins.length && s.units != null ? (s.units - wsum) / (s.n - wins.length) : null;
    var claimed = rows.filter(function (r) { return r.p.first && r.p.first.worst != null; }).map(function (r) { return r.p.first.worst; });
    var su = function (x) { return sgn(+x.toFixed(1)) + 'u'; };
    return h(k.K, { key: name, padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } },
      h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: 8 } }, h(k.T, { size: 'xs', mono: true, style: u.lab }, name + ' · ' + rows.length + ' logged'), h(k.oe, { variant: s.verdict[1] === 'muted' ? 'default' : s.verdict[1] }, s.verdict[0])),
      h(k.M, { size: 'lg', mono: true, weight: 'semibold' }, s.n ? s.w + '-' + s.l : 'none graded'),
      h(k.T, { size: 'sm' }, (s.n ? pct(s.win) + ' won of ' + s.n + ' settled' : rows.length + ' logged, none settled yet') + (cnt('push') ? ', ' + cnt('push') + ' push' : '') + (cnt('void') ? ', ' + cnt('void') + ' void' : '') + (cnt('open') ? ', ' + cnt('open') + ' open' : '')),
      u.kv('ROI, flat 1 unit', roi == null ? '-' : spct(roi) + ' (' + s.n + ' settled)', roi == null ? 'muted' : roi < 0 ? 'bad' : 'ok'),
      u.kv('ROI without top ' + (wins.length || 5) + ' wins', roiX == null ? '-' : spct(roiX) + ' (' + (s.n - wins.length) + ' left)', roiX == null ? 'muted' : roiX < 0 ? 'bad' : 'ok'),
      u.kv('Units', s.units == null ? '-' : su(s.units) + ' (' + s.n + ' settled)', 'muted'),
      u.kv('Units without top ' + (wins.length || 5) + ' wins', s.units == null ? '-' : su(s.units - wsum), 'muted'),
      u.kv('CLV vs exchange close', s.clv == null ? '-' : spct(s.clv) + ' (' + s.clvN + ' with a close)', s.clv == null ? 'muted' : s.clv > 0 ? 'ok' : 'bad'),
      u.kv('Edge claimed at first sight', claimed.length ? spct(mean(claimed)) + ' (' + claimed.length + ')' : '-', 'muted'),
      h(k.T, { size: 'xs' }, desc)));
  }
  function ForwardLog(u, F) {
    var k = u.k, h = u.h, PL = F.plays, rows = rowsAll(F);
    if ((!PL || !PL.plays) && !rows.length) return h(k.K, { padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } }, h(k.oe, { variant: 'warning' }, 'Not started'), h(k.T, { size: 'sm' }, 'The log of V2 plays has not been published yet. Every play is written here once, at first sight, with the price and both reference prices it showed, then frozen and graded. Until it has 100 settled plays, treat a play as a better price, not a proven edge.')));
    if (!rows.length) return h(k.K, { padding: 16 }, h(k.M, { size: 'md', weight: 'medium' }, 'No play logged yet'), h('div', null, h(k.T, { size: 'sm' }, 'The log is running. A play is written the first time one clears every gate before kickoff.')));
    var since = Math.min.apply(null, rows.map(function (r) { return r.p.firstSeen; }));
    var recent = rows.slice().sort(function (a, b) { return b.p.firstSeen - a.p.firstSeen; }).slice(0, 20);
    return h('div', { style: { display: 'grid', gap: 12 } },
      h(k.T, { size: 'sm' }, rows.length + ' play' + (rows.length === 1 ? '' : 's') + ' logged since ' + new Date(since * 1000).toLocaleDateString('en-US', Object.assign({ month: 'short', day: 'numeric' }, CT)) + '. Each is written once at first sight, then frozen. Flat 1 unit at the stored price; CLV is the exchange close over the stored price.'),
      u.grid(330, [
        LedgerCard(u, 'All V2 plays', 'Props and games together (2-ref gates plus Untested Rules).', rows),
        LedgerCard(u, 'Props', 'Player props, settled from the box score.', rows.filter(function (r) { return r.p.kind === 'prop'; })),
        LedgerCard(u, 'Standard 2-ref Games', 'Games clearing every standard 2-ref gate (excludes Untested Rule plays).', rows.filter(function (r) { return r.p.kind !== 'prop' && !r.p.rule; })),
        LedgerCard(u, 'Untested Rules', 'Tagged rule plays tracked separately (M6 Edge, Rebounds A, and retired CFB Novig / 5-of-5 / Assists A-).', rows.filter(function (r) { return !!r.p.rule; }))
      ]),
      h(k.K, { padding: 0 }, recent.map(function (r) {
        var p = r.p, f = p.first || {}, st = PLAY_STATE[p.status] || ['', 'default'], px = f.price || {};
        return u.row('minmax(0,1fr) auto', [h('div', { key: 'a', style: { minWidth: 0 } }, h(k.M, { size: 'base', weight: 'semibold' }, f.title), h(k.T, { size: 'sm' }, '  at ' + px.book + ' ' + am(px.am)),
          h('div', null, h(k.T, { size: 'xs' }, (f.sub || '') + ' · first seen ' + when(p.firstSeen) + ' · ' + (f.refs || []).map(function (x) { return x.n + ' ' + spct(x.edge); }).join(', '))),
          p.close ? h('div', null, h(k.T, { size: 'xs' }, 'Exchange close ' + pct(p.close.p) + ' (' + p.close.src + '), CLV ' + spct(p.clv))) : null),
          h('div', { key: 'b', style: { textAlign: 'right' } }, h(k.oe, { variant: st[1] }, st[0]), p.units != null && p.status !== 'open' && p.status !== 'void' ? h('div', null, h(k.se, { tone: p.units > 0 ? 'ok' : p.units < 0 ? 'bad' : 'muted', size: 'sm', mono: true }, sgn(+p.units.toFixed(2)) + 'u')) : null)], p.id);
      })));
  }
  function ModelsBlock(u, D, F, sport) {
    var k = u.k, h = u.h, SB = F.sb, gm = SB && SB.games && SB.games.games, pr = SB && SB.props && SB.props.all;
    var card = function (x, lab) {
      if (!x || !x.close) return null; var c = x.close, bad = c.skill < 0 && c.z <= -1.64;
      return h(k.K, { key: lab, padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } },
        h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: 8 } }, h(k.T, { size: 'xs', mono: true, style: u.lab }, lab), h(k.oe, { variant: bad ? 'danger' : 'warning' }, c.skill < 0 ? (bad ? 'Worse than the market' : 'Level (within noise)') : 'Ahead (not significant)')),
        h(k.se, { tone: c.skill < 0 ? 'bad' : 'ok', size: 'lg', mono: true, weight: 'semibold' }, spct(c.skill)),
        h(k.T, { size: 'sm' }, 'log-loss skill against the market close on ' + c.n + ' (z ' + c.z + '). Negative means the market was closer to what happened.'),
        x.bets ? u.kv('Bets at the close, flat 1u', x.bets.win_close == null ? '-' : pct(x.bets.win_close) + ' won, ' + spct(x.bets.roi_close) + ' ROI (' + x.bets.n_close + ')', 'muted') : null));
    };
    var rows = ((D && D.games) || []).filter(function (g) { return g.start > tnow() && g.model && g.pin && g.pin.sp && (sport === 'all' || g.sport === sport); }).map(function (g) { var mk = -g.pin.sp.line, mm = g.model.margin; return { g: g, mk: mk, mm: mm, gap: mm - mk, tg: g.pin.tot ? g.model.total - g.pin.tot.line : null }; }).sort(function (a, b) { return Math.abs(b.gap) - Math.abs(a.gap); });
    var cols = 'minmax(0,1fr) 90px 90px 70px 80px';
    return h('div', { style: { display: 'grid', gap: 12 } },
      h(k.T, { size: 'sm' }, 'The Vault model sits beside the market and never makes a play on its own. Its record against the closing price decides how much a gap means.'),
      u.grid(330, [card(gm, 'Games: Vault line vs the close'), card(pr, 'Player props: Vault projection vs the close')].filter(Boolean)),
      rows.length ? u.table(520, [u.row(cols, ['Game', 'Market (home)', 'Vault (home)', 'Gap', 'Total gap'].map(u.th), 'head', null, true)].concat(rows.slice(0, 20).map(function (r) {
        return u.row(cols, [h('div', { key: 'a' }, h(k.M, { size: 'sm', weight: 'medium' }, r.g.away.abbr + ' @ ' + r.g.home.abbr), h('div', null, h(k.T, { size: 'xs' }, SPORT[r.g.sport] + ' · ' + when(r.g.start)))),
          h(k.M, { key: 'b', size: 'sm', mono: true }, sgn(-r.mk)), h(k.M, { key: 'c', size: 'sm', mono: true }, sgn(+(-r.mm).toFixed(1))), h(k.M, { key: 'd', size: 'sm', mono: true }, (r.gap > 0 ? '+' : '') + r.gap.toFixed(1)), h(k.M, { key: 'e', size: 'sm', mono: true }, r.tg == null ? '-' : (r.tg > 0 ? '+' : '') + r.tg.toFixed(1))].map(u.td), r.g.key);
      }))) : h(k.K, { padding: 16 }, h(k.T, { size: 'sm' }, 'No game has both a Vault line and a Pinnacle spread right now.')),
      h(k.T, { size: 'xs' }, 'Gap is points toward the home side. A big gap is a prompt to look, not a bet: the model has not beaten the close.'));
  }
  function Record(props) {
    var k = kit(), h = k.U.createElement, F = useFiles(), u = ui(), D = props.D, n = u.n, sport = props.sport || 'all';
    if (!STORE.ts) return h(Wait);
    var r = rules(D), all = r.cards.concat([['Sharp accounts (context only)', 'Never ranks a play.', r.ctx]]), P = F.props, rec = P && P.propRecord && P.propRecord.all, rb = F.rg && F.rg.roi_by_exchange_clv;
    var cols = 'minmax(0,1fr) 70px 54px 70px minmax(0,150px) 80px';
    var rulesTable = u.table(640, [u.row(cols, ['Rule', 'W-L', 'Won', 'CLV', 'Units', ''].map(u.th), 'head', null, true)].concat(all.map(function (c) {
      var s = c[2]; return u.row(cols, [h(k.M, { key: 'a', size: 'sm', weight: 'medium' }, c[0]), h(k.M, { key: 'b', size: 'sm', mono: true }, s.n ? s.w + '-' + s.l : '-'), h(k.M, { key: 'c', size: 'sm', mono: true }, s.n ? pct(s.win, 0) : '-'),
        h(k.se, { key: 'd', tone: s.clv == null ? 'muted' : s.clv > 0 ? 'ok' : 'bad', size: 'sm', mono: true }, s.clv == null ? '-' : spct(s.clv)),
        h('span', { key: 'e' }, s.units == null ? h(k.T, { size: 'sm' }, '-') : h('span', null, h(k.M, { size: 'sm', mono: true }, sgn(+s.units.toFixed(1)) + 'u'), h(k.T, { size: 'xs' }, '  ' + sgn(+s.unitsNoTop5.toFixed(1)) + 'u w/o top 5'))),
        h(k.oe, { key: 'f', variant: s.verdict[1] === 'muted' ? 'default' : s.verdict[1] }, s.verdict[0])].map(u.td), c[0]);
    })));
    var rbRow = function (kk, l) { var x = rb && rb[kk]; return x && x.n ? u.row('minmax(0,1fr) 70px 70px 80px', [h(k.M, { key: 'a', size: 'sm' }, l), h(k.M, { key: 'b', size: 'sm', mono: true }, x.n), h(k.M, { key: 'c', size: 'sm', mono: true }, pct(x.hit)), h(k.se, { key: 'd', tone: x.roi < 0 ? 'bad' : 'ok', size: 'sm', mono: true }, spct(x.roi))].map(u.td), kk) : null; };
    var stale = staleHtml(F, palOf(n));
    return h('div', { style: { display: 'grid', gap: 14, marginTop: 20 } },
      stale ? h('div', { dangerouslySetInnerHTML: { __html: stale } }) : null,
      h(k.je, { hint: 'written once at first sight, then frozen and graded' }, 'V2 plays'), ForwardLog(u, F),
      h(k.je, { hint: 'same scoring everywhere; 100+ games to be called' }, 'Every rule, graded'), rulesTable,
      rec ? h(k.K, { padding: 16 }, h('div', { style: { display: 'grid', gap: 6 } }, h('div', { style: { display: 'flex', justifyContent: 'space-between' } }, h(k.T, { size: 'xs', mono: true, style: u.lab }, 'Prop board calls'), h(k.oe, { variant: rec.roi < 0 ? 'danger' : 'warning' }, rec.roi < 0 ? 'Losing' : 'Watch')),
        h(k.M, { size: 'lg', mono: true, weight: 'semibold' }, rec.w + '-' + rec.l), h(k.T, { size: 'sm' }, 'ROI ' + spct(rec.roi) + ' at flat 1 unit on ' + (rec.w + rec.l) + ' settled.'),
        u.kv('CLV on the old close (the price that raised the call)', spct(rec.clv), 'muted'), u.kv('CLV against the exchange close', rec.clvXN > 0 ? spct(rec.clvX) + ' (' + rec.clvXN + ')' : 'arrives with the next data update', rec.clvXN > 0 ? (rec.clvX > 0 ? 'ok' : 'bad') : 'muted'))) : null,
      rb ? h(k.K, { padding: 0 }, [h('div', { key: 'cap', style: { padding: '12px 14px' } }, h(k.T, { size: 'sm' }, 'Does beating the independent close go with winning? A hindsight check on the prop calls, not a rule usable at call time. Even the best slice has not earned its price.'))].concat([u.row('minmax(0,1fr) 70px 70px 80px', ['Calls that', 'Calls', 'Hit', 'ROI'].map(u.th), 'head', null, true), rbRow('beat_exchange_close', 'beat the exchange close'), rbRow('missed_exchange_close', 'missed it'), rbRow('beat_exchange_by_2pts', 'beat it by more than 2%'), rbRow('beat_both_exchange_and_pinnacle', 'beat both exchange and Pinnacle closes'), rbRow('beat_neither', 'beat neither')].filter(Boolean))) : null,
      h(k.je, { hint: 'the Vault line beside the market, scored against the close' }, 'Models'), ModelsBlock(u, D, F, sport));
  }

  /* ---------- Game: who is behind (book tape) and the spread key numbers ---------- */
  var MK = { ml: 'Money', sp: 'Spread', tot: 'Total' };
  function clockLine(F, sport, m) {
    var d = F.lag && F.lag.by_sport && F.lag.by_sport[sport] && F.lag.by_sport[sport][m], uu = d && d.by_book && d.by_book['US books (all five)'], mk = MK[m].toLowerCase();
    if (!uu || uu.n < 15) return 'Not enough ' + SPORT[sport] + ' ' + mk + ' moves in the tape yet to time how fast books follow Pinnacle' + (d ? ' (' + d.events + ' so far)' : '') + '.';
    var med = uu.median_min != null ? ', after a median ' + dur(uu.median_min * 60) : '';
    return d.events + ' Pinnacle ' + mk + ' moves so far in ' + SPORT[sport] + ', ' + uu.n + ' book-moves checked. The US books never followed before kickoff in ' + pct(uu.pct_not_followed, 0) + ', had already moved in ' + pct(uu.pct_led, 0) + ', and followed in ' + pct(uu.followed / uu.n, 0) + med + '. Only ' + pct(uu.pct_followed_within_60, 0) + ' followed within an hour.' + (d.events < 50 ? ' Small sample.' : '');
  }
  function keyNote(F, line) {
    var K = F.keys; if (!K || !K.recent || line == null) return '';
    var dist = K.recent.margin, thr = 0.04, m = Math.abs(line), lo = Math.floor(m), hi = Math.ceil(m);
    if (Math.abs(m - Math.round(m)) < 1e-9) { var s = dist[String(Math.round(m))]; return s >= thr ? 'Sits on ' + Math.round(m) + ': ' + pct(s) + ' of NFL games end on exactly this margin, so it can push.' : ''; }
    var a = dist[String(lo)], b = dist[String(hi)], out = []; if (a >= thr) out.push(lo + ' (' + pct(a) + ')'); if (b >= thr) out.push(hi + ' (' + pct(b) + ')');
    return out.length ? 'A half point either way crosses ' + out.join(' or ') + ': that share of NFL games ends on that margin.' : '';
  }
  function GameTells(props) {
    var k = kit(), h = k.U.createElement, F = useFiles(), u = ui(), g = props.g, built = useBuilt(props.D, F);
    if (!g || !STORE.ts) return null;
    var parts = [], ag = F.age && F.age.games && F.age.games[g.key];
    ['sp', 'tot', 'ml'].forEach(function (m) {
      var a = ag && ag[m]; if (!a) return;
      var fmt = function (v) { return m === 'sp' ? g.home.abbr + ' ' + sgn(v) : m === 'tot' ? String(v) : pct(v) + ' ' + g.home.abbr; };
      var cols = 'minmax(0,1fr) 110px 100px minmax(0,1fr)';
      parts.push(h('div', { key: m, style: { display: 'grid', gap: 6 } },
        h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: 8 } }, h(k.M, { size: 'base', weight: 'semibold' }, MK[m] + ': Pinnacle ' + fmt(a.pin)), h(k.T, { size: 'sm' }, a.pin_moved ? 'moved ' + dur(tnow() - a.pin_moved) + ' ago' : '')),
        u.table(460, [u.row(cols, ['Book', 'Now', 'Last changed', ''].map(u.th), 'head', null, true)].concat(Object.keys(a.books || {}).map(function (b) {
          var x = a.books[b], behind = !x.same && a.pin_moved && x.changed && x.changed <= a.pin_moved;
          return u.row(cols, [h(k.M, { key: 'a', size: 'sm' }, b), h(k.M, { key: 'b', size: 'sm', mono: true }, fmt(x.v)), h(k.T, { key: 'c', size: 'sm', mono: true }, x.changed ? dur(tnow() - x.changed) + ' ago' : '-'),
            h(k.oe, { key: 'd', variant: x.same ? 'success' : behind ? 'warning' : 'default' }, x.same ? 'Same as Pinnacle' : behind ? 'Behind: not changed since Pinnacle moved' : 'Differs')].map(u.td), b);
        }))), h(k.T, { size: 'xs' }, clockLine(F, g.sport, m))));
    });
    var sp = g.pin && g.pin.sp && g.sport === 'nfl' ? keyNote(F, g.pin.sp.line) : '';
    var cs = built.all.filter(function (c) { return c.gk === g.key && c.tier !== 'none'; });
    var read = cs.filter(function (c) { return c.tier === 'play'; }).length ? cs.filter(function (c) { return c.tier === 'play'; }).length + ' price(s) on this game clear every gate: ' + cs.filter(function (c) { return c.tier === 'play'; }).map(function (c) { return c.title + ' at ' + c.price.book + ' ' + am(c.price.am); }).join('; ') + '.' : cs.length ? 'Nothing clears every gate. ' + cs.length + ' price(s) looked at and held back: ' + cs.map(function (c) { return c.title + ' (' + c.reasons[0] + ')'; }).join(' ') : 'No price here beats Pinnacle by enough to look at.';
    var usd = function (n) { return n == null ? '-' : '$' + Math.round(n).toLocaleString(); }, ams = function (n) { return n == null ? '' : (n > 0 ? '+' : '') + n; };
    /* Stale number (docs/stale-number-prereg.md): the market moved a line and one book still hangs the old one. Untested, context only. */
    var staleBlock = (g.stale || []).length ? h('div', { key: 'stale', style: { display: 'grid', gap: 12 } },
      h(k.je, { hint: 'untested rule, context only' }, 'Stale number'),
      g.stale.map(function (x, i) {
        var who = x.m === 'tot' ? (x.side === 'over' ? 'Over' : 'Under') : (g[x.side].short || g[x.side].abbr), num = x.m === 'tot' ? String(x.line) : sgn(x.line), mkn = x.m === 'tot' ? 'total' : 'spread';
        var pf = function (v) { return x.m === 'tot' ? String(v) : g.home.abbr + ' ' + sgn(v); };
        var row = function (l, v) { return h('div', { key: l, style: { display: 'flex', justifyContent: 'space-between', gap: 12 } }, h(k.T, { size: 'sm' }, l), h(k.M, { size: 'sm', mono: true }, v)); };
        return h('div', { key: i, style: { display: 'grid', gap: 8, padding: 16, borderRadius: 12, border: '1px solid rgba(245,184,74,.6)', background: 'linear-gradient(180deg,rgba(245,184,74,.14),transparent 70%)' } },
          h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' } }, h(k.M, { size: 'lg', weight: 'semibold' }, x.book + ' ' + who + ' ' + num + ' ' + ams(x.price)), h(k.oe, { variant: 'warning' }, 'untested rule'), h(k.oe, { variant: 'default' }, 'context only')),
          row('Pinnacle ' + mkn + ' moved', pf(x.pin.from) + ' to ' + pf(x.pin.to)),
          row('Other US books that moved with it', String(x.agree)),
          row('This number vs Pinnacle now', x.gap + ' pts better'),
          row('Pinnacle limit', x.limit && x.limit.from != null ? usd(x.limit.from) + ' to ' + usd(x.limit.to) + (x.limit.up ? ' (limit up)' : '') : '-'),
          row('EV at this number', x.ev == null ? 'n/a' : (x.ev > 0 ? '+' : '') + (x.ev * 100).toFixed(1) + '%'),
          h(k.T, { size: 'xs' }, 'Seen ' + dur(tnow() - x.since) + ' ago. Context only: not in Top Reads or any agree total. ' + staleSummaryLine(F, g.sport)));
      })) : null;
    return h('div', { style: { display: 'grid', gap: 12 } },
      staleBlock,
      h(k.je, { hint: 'the V2 read of this game' }, 'Plays on this game'), h(k.K, { padding: 16 }, h(k.T, { size: 'base' }, read)),
      h(k.je, { hint: 'from the book tape' }, 'Who is behind'),
      parts.length ? h('div', { style: { display: 'grid', gap: 14 } }, parts.concat(sp ? [h(k.T, { key: 'kn', size: 'sm' }, 'Spread: ' + sp)] : [])) : h(k.K, { padding: 16 }, h(k.T, { size: 'sm' }, 'No book history for this game yet. The tape records a book only when its number changes, from the first run after it appears.')));
  }


  /* ---------- logos, headshots, the play card and the V2 record, as HTML strings (the desktop and phone layouts both draw them) ---------- */
  var ASSETS = { cfb: null, heads: null, started: false };
  var vN = function (x) { return String(x || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]/g, ''); };
  var pKey = function (x) { return String(x || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z ]/g, '').replace(/\s+/g, ' ').trim(); };
  var pKeyNS = function (x) { return pKey(x).replace(/ (jr|sr|ii|iii|iv|v)$/, ''); };
  function loadAssets() {
    if (ASSETS.started) return; ASSETS.started = true;
    Promise.all([get(MAIN + 'scripts/sharp_money_card/cfb_logos.json'), get(MAIN + 'data/nflverse_stats.json')]).then(function (v) {
      ASSETS.cfb = v[0] || {};
      var m = {}, d = v[1] || {}; Object.keys(d).forEach(function (k) { var h = d[k] && d[k].headshot; if (h) { m[pKey(k)] = h; m[pKeyNS(k)] = h; } });
      ASSETS.heads = m; STORE.subs.forEach(function (fn) { fn(); });
    });
  }
  var NFLM = { LA: 'lar', WAS: 'wsh', JAC: 'jax' }, NBAM = { NOP: 'no', NYK: 'ny', SAS: 'sa', GSW: 'gs', WAS: 'wsh', UTA: 'utah' };
  function teamUrl(sport, t) {
    if (!t) return null; var ab = String(t.abbr || '').toUpperCase(), b = 'https://a.espncdn.com/i/teamlogos/';
    if (sport === 'nfl') return b + 'nfl/500/' + (NFLM[ab] || ab.toLowerCase()) + '.png';
    if (sport === 'nba') return b + 'nba/500/' + (NBAM[ab] || ab.toLowerCase()) + '.png';
    if (sport === 'cfb') { var id = t.espnId || (ASSETS.cfb && (ASSETS.cfb[vN(t.name)] || ASSETS.cfb[vN(String(t.name || '').replace(/\([^)]*\)/g, ''))])); return id ? b + 'ncaa/500/' + id + '.png' : null; }
    return null;
  }
  var ESC = function (x) { return String(x == null ? '' : x).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  function bubble(size, bg, label, img, cover, ring) {
    return '<span style="position:relative;display:inline-grid;place-items:center;width:' + size + 'px;height:' + size + 'px;border-radius:50%;background:' + bg + ';color:#fff;font:700 ' + Math.round(size * 0.27) + 'px/1 system-ui,sans-serif;flex:none;overflow:hidden;' +
      (ring ? 'box-shadow:0 0 0 2px ' + ring + ',0 0 20px ' + ring + ';' : 'box-shadow:inset 0 0 0 1.5px rgba(255,255,255,.18);') + '"><span>' + ESC(label) + '</span>' +
      (img ? '<img src="' + ESC(img) + '" alt="" onerror="this.remove()" style="position:absolute;inset:0;width:100%;height:100%;object-fit:' + (cover ? 'cover' : 'contain') + ';padding:' + (cover ? 0 : '12%') + ';background:#26262a;border-radius:50%;box-sizing:border-box">' : '') + '</span>';
  }
  function teamLogo(sport, t, size, ring) { return bubble(size, (t && t.color) || '#444', (t && t.abbr) || '', teamUrl(sport, t), false, ring); }
  function headshot(name, size, ring) {
    var h = ASSETS.heads && (ASSETS.heads[pKey(name)] || ASSETS.heads[pKeyNS(name)]);
    if (h) h = h.replace('/f_auto,q_auto/', '/f_auto,q_auto,w_' + size * 2 + ',h_' + size * 2 + ',c_thumb,g_face/');
    var ini = String(name || '').split(' ').map(function (w) { return w[0]; }).join('').slice(0, 2).toUpperCase();
    return bubble(size, '#3a3a3e', ini, h, true, ring);
  }
  var ALIASN = { WSH: 'WAS', LA: 'LAR', JAC: 'JAX', LVR: 'LV', OAK: 'LV' }, an = function (t) { return ALIASN[t] || t; };
  function gameForTeam(D, team, start) {
    var gs = (D && D.games) || []; for (var i = 0; i < gs.length; i++) { var g = gs[i]; if (g.sport === 'nfl' && (!start || g.start === start) && (an(g.away.abbr) === an(team) || an(g.home.abbr) === an(team))) return g; } return null;
  }
  function lift(hex, a) {
    if (!hex || hex[0] !== '#' || hex.length !== 7) return null; var r = [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16); });
    return 'rgb(' + r.map(function (v) { return Math.round(v + (255 - v) * a); }).join(',') + ')';
  }
  function ledgerKey(c) {
    if (c.kind === 'prop') return ['p', c.start, c.row.pid, c.row.mkt, c.row.line, c.side].join('|');
    if (c.kind === 'exch') return ['e', c.gk, c.m, c.side, c.edgeRow.line].join('|');
    return ['b', c.gk, c.m, c.side, c.title].join('|');
  }
  var mix = function (c, pc) { return 'color-mix(in srgb,' + c + ' ' + pc + '%,transparent)'; };
  function priceBar(pal, cost, fairs, anchorFair) {
    var lo = Math.max(0, Math.min.apply(null, [cost].concat(fairs)) - 0.04), hi = Math.min(1, Math.max.apply(null, [cost].concat(fairs)) + 0.04), pos = function (x) { return ((x - lo) / (hi - lo) * 100).toFixed(1); };
    var good = anchorFair != null ? anchorFair : Math.min.apply(null, fairs), dots = fairs.map(function (f) { return '<i style="position:absolute;top:-3px;left:calc(' + pos(f) + '% - 7px);width:14px;height:14px;border-radius:50%;background:' + pal.good + ';border:2px solid ' + pal.bg + ';box-sizing:border-box"></i>'; }).join('');
    return '<div style="margin-top:12px"><div style="position:relative;height:8px;border-radius:8px;background:' + pal.tile + '">' +
      (good > cost ? '<i style="position:absolute;top:0;bottom:0;left:' + pos(cost) + '%;width:' + (pos(good) - pos(cost)).toFixed(1) + '%;border-radius:8px;background:linear-gradient(90deg,' + mix(pal.good, 35) + ',' + pal.good + ')"></i>' : '') +
      '<i style="position:absolute;top:-4px;left:calc(' + pos(cost) + '% - 1.5px);width:3px;height:16px;border-radius:2px;background:' + pal.text + '"></i>' + dots + '</div>' +
      '<div style="display:flex;justify-content:space-between;gap:8px;margin-top:6px;font-size:13px;color:' + pal.mut + '"><span>You pay ' + pct(cost) + '</span><span>Fair ' + (fairs.length > 1 ? pct(Math.min.apply(null, fairs)) + ' to ' + pct(Math.max.apply(null, fairs)) : pct(fairs[0])) + '</span></div></div>';
  }
  /* Point-in-time / live Polymarket CLV-beats wallet context for NBA and NFL game candidates (Play/Watch/Passed).
     Display-only context: never alters gates, sizes, ranking, or agree totals. Missing data returns null. */
  function sharpContextFor(c, F) {
    if (!c || !F || (c.kind !== 'book' && c.kind !== 'exch')) return null;
    if (c.sport !== 'nba' && c.sport !== 'nfl') return null;
    var rows = F.sharpAgree && F.sharpAgree.rows;
    if (rows && typeof rows === 'object') {
      var r = rows[ledgerKey(c)];
      if (r && (r.cell === 'agree' || r.cell === 'against' || r.cell === 'mixed')) {
        return {
          cell: r.cell === 'agree' ? 'confirm' : r.cell,
          beatsFor: typeof r.sharp_for === 'number' ? r.sharp_for : 0,
          beatsAgainst: typeof r.sharp_against === 'number' ? r.sharp_against : 0,
          src: 'sharp_agree'
        };
      }
    }
    var games = F.pmLive && Array.isArray(F.pmLive.games) ? F.pmLive.games : null;
    if (!games || !c.gk) return null;
    var gm = null;
    for (var i = 0; i < games.length; i++) {
      if (games[i] && games[i].vault && games[i].vault.key === c.gk) { gm = games[i]; break; }
    }
    if (!gm || !gm.markets) return null;
    var pmMkt = c.m === 'ml' ? 'ml' : c.m === 'sp' ? 'spread' : c.m === 'tot' ? 'total' : null;
    var mkt = pmMkt && gm.markets[pmMkt];
    if (!mkt) return null;
    var cLine = typeof c.line === 'number' ? c.line : (c.edgeRow && typeof c.edgeRow.line === 'number' ? c.edgeRow.line : null);
    var pmLine = typeof mkt.line === 'number' ? mkt.line : (mkt.v2 && mkt.v2.vs_fair && typeof mkt.v2.vs_fair.line === 'number' ? mkt.v2.vs_fair.line : null);
    if (pmMkt !== 'ml' && cLine != null && pmLine != null) {
      var diff = pmMkt === 'spread' ? Math.abs(Math.abs(cLine) - Math.abs(pmLine)) : Math.abs(cLine - pmLine);
      if (diff > 0.01) return null;
    }
    var v2Sides = mkt.v2 && mkt.v2.sides && typeof mkt.v2.sides === 'object' ? mkt.v2.sides : null;
    var rawSides = mkt.sides && typeof mkt.sides === 'object' ? mkt.sides : null;
    var keys = v2Sides ? Object.keys(v2Sides) : (rawSides ? Object.keys(rawSides) : []);
    if (keys.length !== 2) return null;
    var want = [];
    if (pmMkt === 'total') {
      want.push(String(c.side || '').toLowerCase());
    } else {
      var vTeams = gm.vault && gm.vault.teams && gm.vault.teams[c.side];
      if (Array.isArray(vTeams)) vTeams.forEach(function (nm) { if (nm) want.push(String(nm).toLowerCase()); });
      var gt = c.game && c.game[c.side];
      if (gt) ['short', 'name', 'abbr'].forEach(function (k) { if (gt[k]) want.push(String(gt[k]).toLowerCase()); });
    }
    var myKey = null;
    for (var j = 0; j < keys.length; j++) {
      var kl = keys[j].toLowerCase();
      if (want.indexOf(kl) >= 0) { myKey = keys[j]; break; }
    }
    if (!myKey) return null;
    var othKey = keys[0] === myKey ? keys[1] : keys[0];
    var beatsOf = function (k) {
      if (v2Sides && v2Sides[k] && v2Sides[k].beats && typeof v2Sides[k].beats.n === 'number') return v2Sides[k].beats.n;
      var rk = rawSides && rawSides[k] && rawSides[k].all && rawSides[k].all.rk;
      return rk && typeof rk.sharp_n === 'number' ? rk.sharp_n : null;
    };
    var bf = beatsOf(myKey), ba = beatsOf(othKey);
    if (bf == null || ba == null || (bf === 0 && ba === 0)) return null;
    var cell = bf > 0 && ba === 0 ? 'confirm' : ba > 0 && bf === 0 ? 'against' : 'mixed';
    return { cell: cell, beatsFor: bf, beatsAgainst: ba, src: 'pm_live' };
  }
  /* The play card. pal: the layout's colours as CSS values (text, mut, dim, line, bg, tile, acc, good, bad, warn). */
  function cardHtml(c, F, pal, D, mode) {
    var GT = G().GATES, g = c.game, sport = c.sport, tier = c.tier;
    var tag = tier === 'play' ? ['PLAY', pal.good] : tier === 'watch' ? ['WATCH', pal.warn] : ['PASSED', pal.dim];
    var picked = null, away = null, home = null, hero, titleCol = pal.text, ring;
    if (c.kind === 'prop') {
      if (sport === 'nba') {
        /* the NBA live board names the game itself, and its player ids are ESPN's, so the photo comes straight from ESPN */
        away = { abbr: c.matchup.away }; home = { abbr: c.matchup.home };
        hero = [bubble(48, '#3a3a3e', String(c.row.name || '').split(' ').map(function (w) { return w[0]; }).join('').slice(0, 2).toUpperCase(), 'https://a.espncdn.com/i/headshots/nba/players/full/' + c.row.espnId + '.png', false, mix(pal.good, 60)), teamLogo('nba', { abbr: c.row.team }, 52)];
      } else {
        var pg = gameForTeam(D, c.row.team, c.start); away = pg && pg.away; home = pg && pg.home;
        var mine = pg ? (an(pg.away.abbr) === an(c.row.team) ? pg.away : pg.home) : { abbr: c.row.team, color: '#444' };
        hero = [headshot(c.row.name, 48, mix(pal.good, 60)), teamLogo('nfl', mine, 52)];
      }
    } else if (g) {
      away = g.away; home = g.home;
      var t = c.title.toLowerCase(), hit = function (x) { return x && ((x.short && t.indexOf(String(x.short).toLowerCase()) >= 0) || (x.abbr && new RegExp('(^|[^a-z])' + String(x.abbr).toLowerCase() + '([^a-z]|$)').test(t)) || (x.name && t.indexOf(String(x.name).toLowerCase()) >= 0)); };
      picked = hit(g.away) && !hit(g.home) ? g.away : hit(g.home) && !hit(g.away) ? g.home : null;
      if (c.kind === 'book' && c.m !== 'tot') picked = c.side === 'home' ? g.home : g.away;
      if (picked) titleCol = lift(picked.color, 0.4) || pal.text;
      hero = [teamLogo(sport, g.away, 44, picked === g.away ? mix(pal.good, 70) : null), teamLogo(sport, g.home, 44, picked === g.home ? mix(pal.good, 70) : null)];
    } else hero = ['', ''];
    var gA = away && away.color ? mix(away.color, 28) : 'transparent', gH = home && home.color ? mix(home.color, 28) : 'transparent';
    var anchored = c.kind === 'prop' && c.refs.length > 1, refsShown = anchored ? c.refs.slice().sort(function (a, b) { return (a.n === 'Exchange' ? 0 : 1) - (b.n === 'Exchange' ? 0 : 1); }) : c.refs;
    var pill = function (t, col, bg) { return '<span style="display:inline-block;font-size:13px;font-weight:600;padding:3px 9px;border-radius:99px;white-space:nowrap;color:' + col + ';background:' + bg + '">' + ESC(t) + '</span>'; };
    /* Ticket face: the bet, the price, up to three short tags. Everything else lives under Details. */
    var tags = [], notes = [], lockT = null, untested = false, drow = function (a, b) { return '<div style="display:flex;justify-content:space-between;gap:10px;border-top:1px solid ' + pal.line + ';padding-top:7px"><span>' + a + '</span><b style="color:' + pal.text + ';font-weight:600;font-variant-numeric:tabular-nums;text-align:right">' + b + '</b></div>'; };
    var L = F.plays && F.plays.plays && F.plays.plays[ledgerKey(c)];
    if (L) { var st = L.status, scol = st === 'won' ? pal.good : st === 'lost' ? pal.bad : pal.acc; tags.push(pill(st === 'open' ? 'Logged · open' : st === 'won' ? 'Won ' + (L.units > 0 ? '+' : '') + L.units.toFixed(2) + 'u' : st === 'lost' ? 'Lost ' + L.units.toFixed(2) + 'u' : st === 'push' ? 'Push' : 'Void', scol, mix(scol, 12))); }
    var sc = sharpContextFor(c, F);
    if (sc && sc.cell === 'confirm') tags.push(pill('CLV sharps on this side', pal.good, mix(pal.good, 12)));
    else if (sc && sc.cell === 'against') tags.push(pill('Caution: CLV sharps against', pal.bad, mix(pal.bad, 12)));
    c.cautions.forEach(function (x) {
      var m = /^Not locked yet.*\(([^)]*)\)/.exec(x);
      if (m) lockT = m[1]; else { if (/^Untested rule/.test(x)) untested = true; notes.push(x); }
    });
    if (untested) tags.push(pill('Untested rule', pal.warn, mix(pal.warn, 10)));
    if (c.rule === 'nba-reb-a' && F && F.plays && F.plays.plays) {
      var rebSt = stat(rowsAll(F, 'play').filter(function (r) { return r.p.rules && r.p.rules.indexOf('nba-reb-a') >= 0; }));
      if (rebSt.clv != null && rebSt.clv < 0 && rebSt.clvN >= 10) {
        tags.push(pill('Monitor: ' + spct(rebSt.clv, 1) + ' CLV', pal.warn, mix(pal.warn, 14)));
        notes.push('Rebounds A live CLV is ' + spct(rebSt.clv, 2) + ' on ' + rebSt.clvN + ' closes despite positive ROI (' + rebSt.w + '-' + rebSt.l + '); flagged for close monitoring.');
      }
    }
    if (lockT) tags.push(pill('Locks ' + lockT, pal.mut, pal.tile));
    var rows = refsShown.map(function (r) { return drow(ESC(r.n) + (anchored ? (r.n === 'Exchange' ? ' fair (anchor)' : ' fair (check)') : ' fair'), pct(r.p) + ' (' + spct(r.edge) + ')'); });
    if (c.rule === 'nba-m6-edge' && c.m6Edge != null) {
      rows.unshift(drow('M6 calibrated fair (75/25)', pct(c.m6Fair) + ' (' + spct(c.m6Edge) + ')'), drow('Symmetric Grade v2', ESC(c.m6Grade)));
    }
    if (c.refs.length > 1 && c.worst != null) rows.push(drow(anchored ? 'Edge vs exchange' : 'Worst case edge', spct(c.worst)));
    if (c.rec && c.rec.w + c.rec.l) rows.push(drow(ESC(c.market) + ' so far', c.rec.w + '-' + c.rec.l + ' · ROI ' + spct(c.rec.roi)));
    if (sc) {
      var recCell = F.sharpAgreeRec && F.sharpAgreeRec.sports && F.sharpAgreeRec.sports[c.sport] && F.sharpAgreeRec.sports[c.sport].cells && F.sharpAgreeRec.sports[c.sport].cells[sc.cell === 'confirm' ? 'agree' : sc.cell];
      var scVal = sc.beatsFor + ' for · ' + sc.beatsAgainst + ' against' + (recCell && recCell.rows ? ' (' + SPORT[c.sport] + ' record ' + (recCell.clv == null ? '-' : spct(recCell.clv, 2) + ' CLV') + ', n=' + recCell.rows + ')' : '');
      rows.push(drow('Polymarket CLV sharps (context)', ESC(scVal)));
      notes.push('Polymarket CLV sharps context only (untested, underpowered): does not change Play, Watch, or Passed gates, ranking, or size.');
    }
    if (c.kind === 'book' && c.gk && F.age && F.age.games && F.age.games[c.gk]) {
      var a = F.age.games[c.gk][c.m], x = a && a.books && a.books[c.price.book]; if (x && x.changed) rows.push(drow(ESC(c.price.book) + ' price', 'unchanged ' + dur(tnow() - x.changed)));
    }
    var paras = (tier === 'play' ? c.reasons : []).concat(notes).map(function (x) { return '<p style="margin:0">' + ESC(x) + '</p>'; });
    var nDet = rows.length + paras.length;
    var det = nDet ? '<details onclick="event.stopPropagation()" style="font-size:13px;color:' + pal.mut + '"><summary style="cursor:pointer;font-weight:600">Details</summary><div style="display:grid;gap:8px;margin-top:10px">' + rows.join('') + paras.join('') + '</div></details>' : '';
    var why = tier !== 'play' && c.reasons.length ? '<div style="font-size:13px;color:' + pal.mut + '">' + ESC(c.reasons.join(' ')) + '</div>' : '';
    var sub = c.kind === 'prop' ? c.sub + (away && home ? ' · ' + away.abbr + ' @ ' + home.abbr : '') : c.sub;
    if (mode === 'lead' || mode === 'row') {
      /* Plays remake: the best play opens as one ticket with the photo built into the card, the rest are compact rows. Same data and gates as the card; only the face changes. */
      var isM6 = c.rule === 'nba-m6-edge' && c.m6Edge != null;
      var edge = isM6 ? c.m6Edge : (c.refs.length > 1 && c.worst != null ? c.worst : (c.refs[0] ? c.refs[0].edge : null)), ev = edge == null ? '-' : spct(edge);
      var when1 = c.start ? when(c.start) : '', tagsH = tags.length ? '<div style="display:flex;flex-wrap:wrap;gap:6px">' + tags.join('') + '</div>' : '';
      var srcOf = function (hh, px) { var m = /<img[^>]*src="([^"]+)"/.exec(hh || ''); var u = m ? m[1].replace(/&amp;/g, '&') : ''; return px ? u.replace(/w_\d+,h_\d+/, 'w_' + px + ',h_' + px) : u; };
      var isProp = c.kind === 'prop', imgA = srcOf(hero[0], mode === 'row' ? 160 : 720), imgB = srcOf(hero[1]);
      var big = function (n, l, col) { return '<div style="display:grid;gap:2px"><span style="font-size:clamp(1.7rem,3.6vw,2.6rem);font-weight:800;letter-spacing:-.03em;line-height:1;font-variant-numeric:tabular-nums;color:' + (col || pal.text) + '">' + n + '</span><span style="font-size:13px;color:' + pal.mut + '">' + l + '</span></div>'; };
      var im = function (src, cls) { return src ? '<img class="' + cls + '" src="' + ESC(src) + '" alt="" onerror="this.remove()">' : ''; };
      if (mode === 'row') {
        var av = isProp
          ? '<span style="position:relative;width:52px;height:52px;flex:none">' + (imgA ? '<img src="' + ESC(imgA) + '" alt="" onerror="this.remove()" style="width:52px;height:52px;border-radius:50%;object-fit:cover;object-position:50% 12%;background:' + pal.tile + ';box-shadow:inset 0 0 0 1.5px ' + pal.line + '">' : '<span style="display:block;width:52px;height:52px;border-radius:50%;background:' + pal.tile + '"></span>') + (imgB ? '<img src="' + ESC(imgB) + '" alt="" onerror="this.remove()" style="position:absolute;right:-6px;bottom:-4px;width:24px;height:24px;border-radius:50%;padding:2px;object-fit:contain;background:' + pal.bg + ';box-shadow:0 0 0 1.5px ' + pal.line + '">' : '') + '</span>'
          : '<span style="position:relative;width:60px;height:44px;flex:none">' + (imgA ? '<img src="' + ESC(imgA) + '" alt="" onerror="this.remove()" style="position:absolute;left:0;top:0;width:40px;height:40px;object-fit:contain">' : '') + (imgB ? '<img src="' + ESC(imgB) + '" alt="" onerror="this.remove()" style="position:absolute;right:0;bottom:0;width:40px;height:40px;object-fit:contain">' : '') + '</span>';
        return '<div style="padding:14px 16px;border-top:1px solid ' + pal.line + ';display:grid;gap:8px;color:' + pal.text + '"><div style="display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:14px;align-items:center">' + av + '<div style="min-width:0"><div style="font-size:13px;font-weight:600;color:' + pal.mut + '">' + SPORT[sport] + (when1 ? ' · ' + when1 : '') + '</div><div style="font-size:19px;font-weight:700;letter-spacing:-.02em;line-height:1.2;color:' + titleCol + '">' + ESC(c.title) + '</div><div style="font-size:13px;color:' + pal.mut + '">' + ESC(sub) + '</div></div><div style="text-align:right"><div style="font-size:22px;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums">' + am(c.price.am) + '</div><div style="font-size:13px;color:' + (edge != null && edge > 0 ? pal.good : pal.mut) + ';font-variant-numeric:tabular-nums">' + ev + (isM6 ? ' M6' : '') + ' · ' + ESC(c.price.book) + '</div></div></div>' + tagsH + det + '</div>';
      }
      var css = '<style>.pl-lead{position:relative;overflow:hidden;border-radius:26px}.pl-lead .pl-body{position:relative;z-index:1;display:grid;gap:16px;padding:clamp(18px,3vw,30px);max-width:66%;min-height:250px;align-content:center}' +
        '.pl-lead .pl-photo{position:absolute;right:0;top:0;bottom:0;width:44%;pointer-events:none}' +
        '.pl-lead .pl-bg{position:absolute;right:-10%;top:50%;height:125%;transform:translateY(-50%);opacity:.14}' +
        '.pl-lead .pl-hd{position:absolute;right:5%;bottom:0;height:94%;max-width:92%;object-fit:contain;object-position:bottom right;-webkit-mask-image:linear-gradient(to right,transparent 0,#000 30%);mask-image:linear-gradient(to right,transparent 0,#000 30%)}' +
        '.pl-lead .pl-tl{position:absolute;height:54%;right:6%;opacity:.95}.pl-lead .pl-tl.a{top:6%;right:30%}.pl-lead .pl-tl.b{bottom:6%;right:6%}' +
        '@media(max-width:600px){.pl-lead .pl-body{max-width:100%;min-height:0}.pl-lead .pl-photo{width:58%;opacity:.3}}</style>';
      var photo = isProp ? im(imgB, 'pl-bg') + im(imgA, 'pl-hd') : im(imgA, 'pl-tl a') + im(imgB, 'pl-tl b');
      return css + '<div class="pl-lead" style="color:' + pal.text + ';border:1px solid ' + pal.line + ';background:radial-gradient(120% 140% at 100% 0%,color-mix(in srgb,' + pal.acc + ' 26%,transparent),transparent 55%),' + pal.tile + '"><div class="pl-photo">' + photo + '</div><div class="pl-body">' +
        '<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;font-size:13px;font-weight:500;color:' + pal.mut + '"><span style="color:' + pal.acc + ';font-weight:700">' + (edge != null && edge > 0 ? 'Best edge now' : 'Top of the board') + '</span><b style="color:' + pal.text + ';font-weight:600">' + SPORT[sport] + '</b>' + (when1 ? '<span>' + when1 + '</span>' : '') + '</div>' +
        '<div><div style="font-size:clamp(1.9rem,4.6vw,3.5rem);font-weight:800;letter-spacing:-.04em;line-height:1;color:' + titleCol + ';overflow-wrap:anywhere">' + ESC(c.title) + '</div><div style="font-size:clamp(14px,1.6vw,17px);color:' + pal.mut + ';margin-top:8px">' + ESC(sub) + '</div></div>' +
        '<div style="display:flex;flex-wrap:wrap;gap:clamp(16px,3vw,40px);align-items:end">' + big(am(c.price.am), 'at ' + ESC(c.price.book)) + big(ev, isM6 ? 'M6 cal edge (' + ESC(c.m6Grade) + ')' : anchored ? 'edge vs exchange' : c.refs.length > 1 ? 'worst-case edge' : 'edge', edge != null && edge > 0 ? pal.good : pal.text) + (c.rec && c.rec.w + c.rec.l ? big(c.rec.w + '-' + c.rec.l, ESC(c.market) + ' so far') : '') + '</div>' +
        tagsH + det + '</div></div>';
    }
    return '<div style="display:grid;gap:14px;border-radius:20px;padding:16px;color:' + pal.text + ';border:1px solid ' + pal.line + '">' +
      '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:13px;letter-spacing:0;text-transform:none;color:' + pal.mut + '"><span style="color:' + tag[1] + ';font-weight:700"><span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:' + tag[1] + ';margin-right:6px;vertical-align:1px"></span>' + tag[0] + '</span><span>' + SPORT[sport] + ' · ' + (c.start ? when(c.start) : 'time n/a') + '</span></div>' +
      '<div style="display:flex;align-items:center;gap:12px;min-width:0"><div style="display:flex;gap:6px;flex:none">' + hero[0] + (c.kind === 'prop' ? '' : hero[1]) + '</div><div style="min-width:0"><div style="font-size:clamp(20px,5vw,26px);font-weight:800;line-height:1.1;letter-spacing:-.02em;color:' + titleCol + '">' + ESC(c.title) + '</div><div style="font-size:13px;color:' + pal.mut + ';margin-top:3px">' + ESC(sub) + '</div></div></div>' +
      '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;background:' + pal.tile + ';border-radius:14px;padding:12px 14px"><div style="font-size:28px;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums">' + am(c.price.am) + '</div><div style="text-align:right;font-size:13px;color:' + pal.mut + '"><b style="display:block;color:' + pal.text + ';font-size:14px">' + ESC(c.price.book) + '</b><span style="font-variant-numeric:tabular-nums">' + pct(c.price.p) + ' implied</span></div></div>' +
      why + (tags.length ? '<div style="display:flex;flex-wrap:wrap;gap:6px">' + tags.join('') + '</div>' : '') + det + '</div>';
  }
  /* The V2 record: count and units of every logged play, then the latest results. */
  function recordHtml(F, pal, tier, sport) { return recordCore(F, pal, tier || 'play', sport); }
  var TIERNAME = { play: 'V2 play record', watch: 'Watch record', pass: 'Passed record' };
  var TIERNOTE = { play: '', watch: 'Prices that beat one fair price but had no second price to confirm them. Not plays.', pass: 'Prices that looked good against one price and failed a gate, or were at an exchange or pick\u2019em app. If this record is losing, the gates are doing their job. It includes the earlier plays the strict gates now hold back (a price under 55%, or a call 48h or more out, or for NBA props a play rule C would not make), and leaves out the NBA props rule C would have played.' };
  function recordCore(F, pal, tier, sport) {
    var PL = F[TIERKEY[tier][0]], rows = rowsAll(F, tier).filter(function (r) { return !sport || sport === 'all' || r.p.sport === sport; }), bfn = rows.filter(function (r) { return r.p.backfill; }).length, live = rows.filter(function (r) { return !r.p.backfill; }), ls = stat(live), s = stat(rows), cnt = function (k) { return rows.filter(function (r) { return r.p.status === k; }).length; };
    var wins = rows.filter(function (r) { return r.units > 0; }).map(function (r) { return r.units; }).sort(function (a, b) { return b - a; }).slice(0, 5), ws = wins.reduce(function (a, b) { return a + b; }, 0);
    var su = function (u) { var r = Math.round(u * 10) / 10 || 0; return (r > 0 ? '+' : r < 0 ? '-' : '') + Math.abs(r).toFixed(1) + 'u'; };
    var roi = s.n && s.units != null ? s.units / s.n : null;
    var big = function (label, val, sub, col) { return '<div style="min-width:0"><div style="font-size:13px;color:' + pal.mut + '">' + label + '</div><div style="font-size:clamp(1.6rem,3vw,2.2rem);font-weight:800;letter-spacing:-.03em;line-height:1.1;margin-top:2px;font-variant-numeric:tabular-nums;color:' + (col || pal.text) + '">' + val + '</div><div style="font-size:13px;color:' + pal.mut + ';margin-top:2px">' + sub + '</div></div>'; };
    var started = live.length ? new Date(Math.min.apply(null, live.map(function (r) { return r.p.firstSeen; })) * 1000).toLocaleDateString('en-US', Object.assign({ month: 'short', day: 'numeric' }, CT)) : null;
    var w = s.n ? s.w + '-' + s.l + (cnt('push') ? '-' + cnt('push') : '') : '0-0';
    var tiles = [big('Record', w, s.n + ' settled' + (bfn ? ' (' + bfn + ' backfilled)' : '') + ' · ' + cnt('open') + ' open' + (cnt('void') ? ' · ' + cnt('void') + ' void' : '')),
      big('ROI', roi == null ? '-' : spct(roi), s.n ? 'without top ' + (wins.length || 5) + ' wins ' + su((s.units || 0) - ws) : 'after the first result', roi > 0 ? pal.good : roi < 0 ? pal.bad : null),
      big('CLV vs close', s.clv == null ? '-' : spct(s.clv), s.clvN + ' with an exchange close', s.clv > 0 ? pal.good : s.clv < 0 ? pal.bad : null)];
    /* Units headline plus the running total, drawn from each settled play's stored units (nothing estimated). */
    var uc = s.units > 0 ? pal.good : s.units < 0 ? pal.bad : pal.text, series = rows.filter(function (r) { return r.p.status !== 'open' && r.units != null; }).sort(function (a, b) { return a.p.start - b.p.start; }), run = 0, pts = series.map(function (r) { run += r.units; return run; });
    var spark = '';
    if (pts.length > 2) {
      var lo = Math.min.apply(null, pts.concat([0])), hi = Math.max.apply(null, pts.concat([0])), span = hi - lo || 1, X = function (i) { return (i / (pts.length - 1) * 300).toFixed(1); }, Y = function (v) { return (60 - (v - lo) / span * 56).toFixed(1); };
      var line = pts.map(function (v, i) { return X(i) + ',' + Y(v); }).join(' ');
      spark = '<svg viewBox="0 0 300 64" preserveAspectRatio="none" role="img" aria-label="Running units, ' + pts.length + ' settled plays" style="width:100%;height:72px;display:block"><line x1="0" x2="300" y1="' + Y(0) + '" y2="' + Y(0) + '" style="stroke:' + pal.line + ';stroke-width:1;stroke-dasharray:3 4" vector-effect="non-scaling-stroke"/><polygon points="0,' + Y(0) + ' ' + line + ' 300,' + Y(0) + '" style="fill:' + uc + ';opacity:.12"/><polyline points="' + line + '" style="fill:none;stroke:' + uc + ';stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round" vector-effect="non-scaling-stroke"/></svg>';
    }
    var hero = '<div style="display:grid;grid-template-columns:minmax(0,auto) minmax(0,1fr);gap:clamp(16px,4vw,48px);align-items:end;margin-top:16px"><div><div style="font-size:13px;color:' + pal.mut + '">Units, flat 1u at the price shown</div><div style="font-size:clamp(2.6rem,6vw,4.4rem);font-weight:800;letter-spacing:-.04em;line-height:1;font-variant-numeric:tabular-nums;color:' + uc + '">' + (s.units == null ? '+0.0u' : su(s.units)) + '</div></div><div>' + spark + '</div></div>';
    var settled = rows.filter(function (r) { return r.p.status !== 'open'; }).sort(function (a, b) { return b.p.start - a.p.start; }), recent = settled.slice(0, 8);
    var resRow = function (r) {
      var p = r.p, f = p.first || {}, st = p.status, col = st === 'won' ? pal.good : st === 'lost' ? pal.bad : pal.mut;
      return '<div style="display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-top:1px solid ' + pal.line + '"><div style="min-width:0"><div style="font-weight:600;font-size:14px">' + ESC(f.title) + '</div><div style="font-size:13px;color:' + pal.mut + '">' + ESC((f.price || {}).book) + ' ' + am((f.price || {}).am) + ' · ' + SPORT[p.sport] + (p.clv != null ? ' · CLV ' + spct(p.clv) : '') + (p.backfill ? ' · backfilled' : '') + '</div></div><div style="text-align:right;white-space:nowrap;font-weight:700;color:' + col + '">' + (st === 'won' ? 'Won' : st === 'lost' ? 'Lost' : st === 'push' ? 'Push' : 'Void') + (p.units != null && st !== 'void' ? '<div style="font-size:13px">' + su(p.units) + '</div>' : '') + '</div></div>';
    };
    /* Open by default. Past 8 rows a nested "Show all" holds the rest, capped so the Watch and Passed lists (thousands of rows) keep the page light. */
    var CAP = 500, more = settled.slice(8, CAP), tog = function (key) { return ' ontoggle="window.VaultV2&&VaultV2.core.rec(\'' + tier + key + '\',this.open)"'; };
    var all = more.length ? '<details' + (RECOPEN[tier + 'a'] ? ' open' : '') + tog('a') + ' style="margin-top:6px"><summary style="cursor:pointer;font-size:13px;font-weight:600;color:' + pal.acc + ';text-decoration:underline">' + (settled.length > CAP ? 'Show the latest ' + CAP + ' of ' + settled.length + ' settled' : 'Show all ' + settled.length + ' settled') + '</summary>' + more.map(resRow).join('') + '</details>' : '';
    var list = recent.length ? '<details' + (RECOPEN[tier + 'o'] === false ? '' : ' open') + tog('o') + ' style="margin-top:10px"><summary style="cursor:pointer;font-size:13px;font-weight:600;color:' + pal.mut + '">Latest results · ' + recent.length + ' of ' + settled.length + ' settled</summary>' + recent.map(resRow).join('') + all + '</details>' : '';
    var noun = tier === 'play' ? 'play' : tier === 'watch' ? 'watch item' : 'passed item', live1 = live.length;
    var note = !PL || !PL.plays ? (tier === 'play' ? 'Not started: the log has not been published yet.' : 'Live logging of this list starts with the next data update.') : !live1 ? 'The log is running. ' + (tier === 'play' ? 'A play is written the first time one clears every gate.' : 'An item is written the first time it lands in this list.') : live1 + ' live ' + noun + (live1 === 1 ? '' : 's') + ' logged since ' + started + '. Each is saved once at first sight, then graded. ' + (s.n < 100 ? s.n + ' of 100 settled before it means much.' : '');
    note = (TIERNOTE[tier] ? TIERNOTE[tier] + ' ' : '') + note;
    var hbNote = '';
    if (tier === 'play') {
      var hb = heldRows(F).filter(function (r) { return !sport || sport === 'all' || r.p.sport === sport; }), hs = stat(hb), hsu = hs.units == null ? '+0.0u' : su(hs.units);
      /* split: the strict gates, then rule C on NBA props (held back, then promoted from Passed), then the NBA prop record as the price floor scored it */
      var line = function (rs, noun) { var t = stat(rs); return rs.length + ' ' + noun + (rs.length === 1 ? '' : 's') + (t.n ? ', ' + t.w + '-' + t.l + ' ' + (t.units == null ? '+0.0u' : su(t.units)) : ''); };
      var isNbaP = function (r) { return r.p.sport === 'nba' && r.p.kind === 'prop'; }, hbS = hb.filter(function (r) { return !isNbaP(r); }), hbC = hb.filter(isNbaP);
      var pr = rows.filter(function (r) { return r.promoted; }), nbaOn = !sport || sport === 'all' || sport === 'nba';
      if (hbS.length) hbNote += ' Held back by the strict gates (a price under ' + Math.round(G().GATES.MIN_PRICE * 100) + '% or a call ' + G().GATES.EARLY_H + 'h+ out): ' + line(hbS, 'earlier play') + '.';
      if (hbC.length) hbNote += ' Held back by NBA rule C (fair prices ' + Math.round(G().GATES.NBA_FAIR_AGREE * 100) + ' point or more apart, Kalshi not quoting, under ' + Math.round(G().GATES.NBA_MIN_EDGE * 100) + '% over the exchange, or an under on threes, rebounds or points): ' + line(hbC, 'earlier NBA prop play') + '.';
      var cpAll = capSplit(F).capped.filter(function (r) { return !sport || sport === 'all' || r.p.sport === sport; }), so = G().sideOut ? G().sideOut(cpAll.map(function (r) { return r.p; }).concat(capSplit(F).keep.map(function (r) { return r.p; }))) : new Set();
      var sd = cpAll.filter(function (r) { return so.has(r.p.id); }), cp = cpAll.filter(function (r) { return !so.has(r.p.id); });
      if (sd.length) hbNote += ' Held back as the second side of a market already played (one side per market, the side logged first stands): ' + line(sd, 'play') + '.';
      if (cp.length) hbNote += ' Held back by the nightly cap (each night\u2019s top ' + G().GATES.NBA_CAP + ' NBA props by edge, locked 15 minutes before its own tip): ' + line(cp, 'NBA prop') + '.';
      if (hb.length || cp.length) hbNote += ' They now sit in Passed.';
      if (pr.length) hbNote += ' Added by rule C from Passed: ' + line(pr, 'NBA prop') + ', rebuilt from stored prices.';
      if (nbaOn && (hbC.length || pr.length)) {
        var old = stat(rowsRaw(F, 'play').filter(function (r) { return G().oldGate(r.p); })), since = G().GATES.NBA_FAIR_SINCE;
        var cl = stat(rows.filter(function (r) { return isNbaP(r) && r.p.firstSeen < since; })), cn = stat(rows.filter(function (r) { return isNbaP(r) && r.p.firstSeen >= since; }));
        hbNote += ' NBA props before rule C (price 55%+): ' + old.w + '-' + old.l + ' ' + (old.units == null ? '+0.0u' : su(old.units)) + '. Rule C rebuilt on the same days: ' + cl.w + '-' + cl.l + ' ' + (cl.units == null ? '+0.0u' : su(cl.units)) + ', in-sample (the rule was found on these rows). Rule C live since Nov 3: ' + (cn.n ? cn.w + '-' + cn.l + ' ' + su(cn.units || 0) : 'none settled yet') + '.';
      }
      /* Plays rules (gates.js Plays rules block): each rule's own record, from the plays that matched it. CFB Novig also shows its rebuild from the
         Watch and Passed logs before the rule existed (in-sample: the rule was chosen on those rows). Not added to the record above. */
      var rl = [];
      [['nba-7preset', '7 Presets', 'nba'], ['nba-m6-edge', 'M6 Edge (B+ & 2%+)', 'nba'], ['nba-reb-a', 'Rebounds A grades', 'nba'], ['nba-sig5', '5 of 5 signals (retired)', 'nba'], ['nba-ast-a', 'Assists A- over (retired)', 'nba'], ['nba-aplus', 'A+ grade (retired)', 'nba'], ['cfb-novig', 'CFB Novig (retired)', 'cfb']].forEach(function (x) {
        if (sport && sport !== 'all' && sport !== x[2]) return;
        var mine = rows.filter(function (r) { return r.p.rules && r.p.rules.indexOf(x[0]) >= 0; }), t = stat(mine);
        var clvFlag = t.clv != null && t.clv < 0 && t.clvN >= 10 ? ' (CLV ' + spct(t.clv, 1) + ' on ' + t.clvN + ', monitor)' : '';
        rl.push(x[1] + ' ' + (t.n ? t.w + '-' + t.l + ' ' + (t.units == null ? '+0.0u' : su(t.units)) + clvFlag : mine.length ? mine.length + ' open' : 'none yet'));
      });
      if (rl.length) hbNote += ' Untested Plays rules, live, each tracked on its own: ' + rl.join(' · ') + '.';
      if (!sport || sport === 'all' || sport === 'cfb') {
        var cfs = cfbRebuild(F);     // the same number the CFB Novig rule chip shows (gates.js cfbNovigRebuild)
        if (cfs.n) hbNote += ' CFB Novig rebuilt from the logs before the rule: ' + cfs.w + '-' + cfs.l + ' ' + su(cfs.units) + ', ROI ' + spct(cfs.roi, 1) + ' on ' + cfs.n + ', in-sample.';
      }
    }
    var lsu = ls.units == null ? '+0.0u' : su(ls.units);
    if (bfn) note = (TIERNOTE[tier] ? TIERNOTE[tier] + ' ' : '') + (live.length ? live.length + ' live ' + noun + (live.length === 1 ? '' : 's') + ' since ' + started + ' (' + (ls.n ? ls.w + '-' + ls.l + ', ' + lsu : '0 settled') + '), plus ' : 'No live ' + noun + 's settled yet, only ') + bfn + ' settled ' + noun + 's backfilled from the ' + ESC((F.backfill || {}).date || '') + ' slate. ' + (tier === 'play' ? 'The backfilled props were chosen with hindsight on the exchange close, so the totals read better than live play will.' : 'Rebuilt after the fact from stored prices.');
    note += hbNote;
    /* The writeup starts as a one-line summary (the first sentence). The rest is inside a closed details, so the record tiles stay in view. */
    var dot = note.indexOf('. '), head = dot >= 0 ? note.slice(0, dot + 1) : note, rest = dot >= 0 ? note.slice(dot + 1).replace(/^\s+/, '') : '';
    var noteBlock = rest
      ? '<style>.v2note>summary{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.v2note[open]>summary{white-space:normal;overflow:visible;text-overflow:clip}</style><details' + (RECOPEN[tier + 'n'] ? ' open' : '') + tog('n') + ' style="margin-top:6px;min-width:0" class="v2note"><summary title="' + ESC(head) + '" style="cursor:pointer;font-size:13px;color:' + pal.mut + '">' + ESC(head) + '</summary><div style="font-size:13px;color:' + pal.mut + ';margin-top:6px;line-height:1.5">' + ESC(rest) + '</div></details>'
      : '<div style="font-size:13px;color:' + pal.mut + ';margin-top:6px">' + ESC(note) + '</div>';
    return '<div style="border:1px solid ' + pal.line + ';border-radius:26px;padding:clamp(18px,3vw,28px);color:' + pal.text + ';background:radial-gradient(120% 140% at 0% 0%,color-mix(in srgb,' + uc + ' 14%,transparent),transparent 50%),' + pal.tile + '"><div style="display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap"><div style="font-size:19px;font-weight:700;letter-spacing:-.02em">' + (tier === 'play' ? 'Play record' : TIERNAME[tier].replace(/^V2 /, '').replace(/^./, function (c) { return c.toUpperCase(); })) + '</div><div style="font-size:13px;color:' + pal.mut + '">' + s.n + ' settled' + (cnt('open') ? ' · ' + cnt('open') + ' open' : '') + '</div></div>' + hero + '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:14px 20px;margin-top:20px;padding-top:18px;border-top:1px solid ' + pal.line + '">' + tiles.join('') + '</div>' + noteBlock + list + '</div>';
  }


  /* ---------- Sharp tag record: how the "Sharp: <side>" tag on the Board has done, by sport and market ----------
     Written by scripts/build_sharp_tag_record.py (sharp_tag_record.json on sharp-data). The tag as shown at the last refresh before kickoff, graded at the
     final score. Context only: a record of the tag, not a bet signal. Cells with fewer than 20 graded games say so; nothing here is ranked or counted toward an agree total. */
  function TagRecord(props) {
    var u = ui(), k = u.k, h = u.h, F = useFiles(), R = F.tagRec, sport = String(props.sport || 'all').toLowerCase();
    if (!STORE.ts) return null;
    var sports = sport === 'all' || !R || !R.record[sport] ? ['nfl', 'cfb', 'nba', 'cbb'] : [sport];
    var cell = function (c, key) {
      if (!c || !c.n) return h(k.T, { key: key, size: 'sm' }, c && c.pending ? c.pending + ' open' : '–');
      return h('span', { key: key, style: { display: 'inline-flex', flexDirection: 'column', alignItems: 'flex-end' } },
        h(k.M, { size: 'md', weight: 'bold' }, c.w + '-' + c.l + (c.p ? '-' + c.p : '')),
        h(k.T, { size: 'sm' }, (c.win != null ? Math.round(c.win * 100) + '% · ' : '') + c.n + (c.n < 20 ? ' (thin)' : '')));
    };
    var cols = 'minmax(0,1fr) repeat(4,minmax(70px,1fr))', head = ['Sport', 'Spread', 'Total', 'Moneyline', 'All'].map(function (x, i) { return h('span', { key: i, style: { textAlign: i ? 'right' : 'left' } }, h(k.T, { size: 'sm' }, x)); });
    var body = !R ? [h('div', { key: 'none', style: { padding: 14 } }, h(k.T, { size: 'sm' }, 'The tag record has not been published yet. It starts counting the first time the refresh runs with this page live.'))] :
      sports.map(function (s) {
        var r = R.record[s] || {}, label = SPORT[s];
        return u.row(cols, [h(k.M, { key: 'l', size: 'md', weight: 'bold' }, label)].concat(['sp', 'tot', 'ml', 'all'].map(function (m) { return cell(r[m], m); })).map(u.td), s);
      });
    var o = R && R.record && R.record.all && R.record.all.all, lg = R && R.legacy && R.legacy.overall;
    var note = R ? 'Counting since ' + (R.since_ct || '') + ', graded at kickoff on the number the tag showed. ' + (o ? o.w + '-' + o.l + (o.p ? '-' + o.p : '') + ' so far, ' + o.pending + ' still to play. ' : '') +
      'Context only, not a bet signal. Before this record existed the tag was never saved' + (lg && lg.n ? '; a rough rebuild from older reads (including ones that later conflicted, no CBB) is ' + lg.w + '-' + lg.l + (lg.p ? '-' + lg.p : '') + '.' : '.') : '';
    return h('div', { style: { marginBottom: 14, display: 'grid', gap: 8 } },
      h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' } }, h('div', { style: { fontSize: 19, fontWeight: 700, letterSpacing: '-.02em' } }, 'Record of the "Sharp:" tag'), h(k.oe, { variant: 'default' }, 'Context only')),
      u.table(440, [u.row(cols, head, 'head', null, true)].concat(body)),
      note ? h(k.T, { size: 'sm' }, note) : null);
  }

  /* The data layer and the scoring, for the phone layout (sharp-money/new/), which draws its own HTML from them. */
  var core = {
    STORE: STORE, cfbRebuild: cfbRebuild, rowsAll: rowsAll, openRows: openRows, stance: stance, sharpContextFor: sharpContextFor, staleCut: staleCut, staleSummaryLine: staleSummaryLine, cardHtml: cardHtml, recordHtml: recordHtml, loadAssets: loadAssets, stat: stat, rules: rules, v2Rows: v2Rows, when: when, dur: dur, maxGapHours: maxGapHours, staleAge: staleAge, staleHtml: staleHtml, rec: function (key, open) { RECOPEN[key] = !!open; }, clockLine: clockLine, keyNote: keyNote,
    ensure: function () { loadAssets(); if (!STORE.ts || Date.now() - STORE.ts > 100000) fetchAll(); return STORE.ts > 0; },
    subscribe: function (fn) { STORE.subs.add(fn); return function () { STORE.subs.delete(fn); }; }
  };
  window.VaultV2 = { Plays: Plays, Signals: Signals, Record: Record, GameTells: GameTells, TagRecord: TagRecord, stat: stat, rules: rules, core: core, rowKeys: rowKeys };
})();

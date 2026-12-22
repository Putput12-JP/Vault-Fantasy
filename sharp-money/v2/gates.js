/* Sharp Money V2 gates. One copy of the rules, read by the page (sharp-money/v2/index.html, as a plain script) and by the headless ledger
   (scripts/track-v2-plays.mjs, as a CommonJS module), so the plays the page shows and the plays the ledger records cannot drift apart.
   tests/v2_gates.test.mjs runs the page and this module on the same stored data and fails if they disagree.

   Sharp-account money is context only: nothing in here reads it, ranks by it or counts it toward an agree total.
   Evidence behind every gate: docs/retro/sharp-v2-evidence.md (PR 133) and docs/retro/sharp-v2-data.md (PR 134).

   Every function takes the loaded files in one object, X = { D: data.json, P: props.json, T: prop_close_tape.json, E: exchange_edge_live.json, N: nba-live board.json (optional: no NBA props without it), now: unix seconds }. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.V2Gates = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  /* Gates. Every number here is either a stored measurement or was fixed before looking and is not tuned (docs/signal-research.md rule). */
  const GATES = {
    MIN_EDGE: 0.02,      // each independent reference must say the price beats fair by 2%+ (Data Golf: the best ROI sat at a 2% threshold, 5% was worse)
    AGREE: 0.04,         // Pinnacle and the exchange fair must sit within 4 probability points, else one of them is wrong
    BIG_EDGE: 0.10,      // 10%+ calls: 21-32, ROI -15.0% on 53 settled (evidence PR). Usually a stale or moved line
    MAX_AGE: 45 * 60,    // a reference read older than this is not a price
    MAX_EXCH_SPREAD: 0.06, // an exchange quote wider than 6 points says where it is for sale, not where the market is (the same cut the ledger uses for a close)
    EARLY_H: 48,         // calls 48h+ out: 110-159, ROI -16.3% on 269 settled. Since the strict gates a play must also be inside this window (18-27, ROI -21.7% on 45 settled live plays)
    MIN_PRICE: 0.55,     // strict gate: ROI rises with price (-26% under 50%, +2% at 50-55%, +16% at 55-60%, +24% at 60-65%) and it repeats in the Watch and Passed ledgers. 33-11 (75%) once this and the 48h gate are applied (docs/retro/sharp-v2-strict-gates.md)
    /* Rule C, NBA props only, in place of MIN_PRICE (docs/retro/nba-fair-agreement-rule.md). Found by searching NBA prop rows Oct 20 - Nov 2, 2026, so the
       rebuilt record before NBA_FAIR_SINCE is in-sample: 1,958 settled rows, rules picked on Oct 20-27 and checked once on Oct 28 - Nov 2. */
    NBA_FAIR_AGREE: 0.01,  // Pinnacle and the exchange fair under 1 point apart (not 4) and Kalshi quoting the line. Rebuilt: 69-45, ROI +13.6% on 114; first seen before Oct 28 +20.7% (49), Oct 28 on +8.2% (65)
    NBA_MIN_EDGE: 0.03,  // and the price beats the exchange by 3%+, not 2%. Rebuilt under rule C: 3%+ went 32-16 (ROI +29.1%) on 48, 2-3% went 37-29 (+2.3%) on 66. In-sample, picked Nov 3
    /* Guardrail (2026-12-08, docs/nba-plays-guardrails-2026-12-08.md): rule C holds UNDERS on these stats. Rebuilt on the 402 settled NBA prop Plays through Dec 8:
       these unders went 90-95, -11.1% on 185; the rest of the record 122-95, +7.6% on 217 (in-sample, picked after the fade, so the live record from this date is the test). */
    NBA_UNDER_HOLD: ['3pm', 'reb', 'pts'],
    NBA_CAP: 5,          // at most 5 NBA prop plays a night (rule C only). From NBA_T15_SINCE, slots fill as each game locks, 15 min before that game's tip.
                         // Rebuilt under rule C at 3% under the old T-60 first-tip lock: 29-12 (ROI +34.9%) on 41 vs 32-16 (+29.1%) uncapped; the first 5 seen instead went 27-14 (+25.9%). In-sample, picked Nov 4
    NBA_LOCK_MIN: 15,     // after NBA_T15_SINCE: minutes before THIS game's tip when every NBA play (gate, rule, game line) locks
    NBA_LOCK_MIN_OLD: 60, // before the cut: minutes before the night's first tip (the Nov 4 cap)
    NBA_T15_SINCE: 1796131200, // Dec 1, 2026 7:20 AM Central. Rows first seen before this keep the old official record. Bump to the merge time before shipping if older-code logs land after this cut.
    NBA_CAP_SINCE: 1793795408, // the cap shipped Nov 4, 2026 6:30 AM Central. NBA props logged before it for a night that locks after it compete at the lock like any other
                         // candidate: the ledger stamps each capPick or capOut then (capStamp), instead of letting them hold the night's slots
    /* nba-7preset (forward-only, docs/nba-7preset-prereg.md). Rows first seen before NBA_7PRESET_SINCE never carry the tag: bump it to the merge time before shipping.
       Volume + price controls chosen by Jacob 2026-12-18 (nightly-cap backtest, largely in-sample): top 8 a night, 1 per player, -233 price cap. null would mean no limit. The Python copy is nba/scripts/preset7_config.py
       (the Polymarket bot reads that one); tests/test_nba_7preset.py fails if the two differ. Change both together, nowhere else.
       Ranking that fills the cap: presets matched (most first), then Agree (signals agreeing, missing = 0), then Grade v2 points on the side, then blended edge at the stored price, then the better (lower) price, then id. */
    NBA_7PRESET_SINCE: 1796882400, // Dec 10, 2026 12:00 AM Central (was Dec 19): moved back with NBA_SHARED_CAP_SINCE so the Dec 10-18 7 Presets back-adds count (owner's decision, Dec 20)
    NBA_SHARED_CAP_SINCE: 1796882400, // Dec 10, 2026 12:00 AM Central: nba-m6-edge and nba-7preset share one cap, SHARED_CAP a night, SHARED_PER_GAME per game, 1 per player across both, M6 Edge first in each game (owner's decision Dec 20, re-marked back to Dec 10: docs/nba-m6-edge-prereg.md)
    NBA_BEST_PRICE_SINCE: 1797919200, // Dec 22, 2026 12:00 AM Central (owner's decision, Dec 22): either rule, best Novig price first. The T-15 lock prices every
                         // M6 Edge and 7 Presets qualifier on Novig and logs its picks (scripts/novig_bot/at_lock.py pick); nothing else logs one. Same caps. Forward only.
    SHARED_CAP: 10,
    SHARED_CAP_NIGHT: { '2026-12-21': 14 },   // one-night overrides of SHARED_CAP, by Central night: Dec 21 raised to 14 at 7:10 PM CT so the 9:00 and 9:30 PM games (2 per game) can lock after the early games used all 10 (owner's decision; back to 10 from Dec 22)
    SHARED_PER_GAME: 2,
    NBA_M6_CAP2_SINCE: 1797660000, // Dec 19, 2026 12:00 AM Central: nba-m6-edge goes from 5 a night to 10 a night with at most 2 per game (owner's decision, docs/nba-m6-edge-prereg.md addendum). Set to Dec 19 so the Dec 19 back-add (no M6 play locked that night: prop_rules crash) is judged under it; nights before keep 5, no per-game limit
    PRESET7_NIGHTLY_CAP: 8,         // most nba-7preset plays a night (null = no limit)
    PRESET7_MAX_PER_PLAYER: 1,      // most nba-7preset plays on one player a night, any stat or side (null = no limit)
    PRESET7_MAX_PRICE_P: 0.70,      // price cap: implied probability of the stored sportsbook price must be <= 0.70 (-233 or shorter; 0.70 passes, 1e-9 tolerance). No price, no play.
    /* Rule C (the untagged NBA prop gate play) and nba-reb-a retired forward-only, Jacob 2026-12-19. From this time (Dec 19, 2026 12:00 AM Central) no new Rule C
       or Rebounds A play is logged: a gate play is no longer a Play on its own, and a side that clears M6 Edge (else 7 Presets) is tagged and capped by that rule
       instead. Rows first seen before it keep their rule and their record exactly as stored (hidden from the main By-rule table, kept in the data); a row of
       either kind first seen on or after it (an older-code log landing late) is held back like a retired rule. Python mirrors read this time from here only. */
    NBA_RULEC_RETIRED_SINCE: 1797660000,
    NBA_FAIR_SINCE: 1793750400, // Nov 3, 2026 6:00 PM Central: NBA prop rows first seen before this are re-scored from stored fields, after it they were judged live
    /* Second prices for spreads and totals (2026-11-25, Jacob's free-references plan; fixed before looking, not tuned). A free exchange quote counts
       as a source only at the exact same line, read within REF_WINDOW of the poll that read the book price, with a bid-ask gap of REF_MAX_GAP or
       less and REF_MIN_LIQ dollars or more behind it. A play still needs two sources (Pinnacle counts as one); several exchange quotes are one
       liquidity-weighted fair; any two sources REF_AGREE apart and it is a Pass. Kalshi and Novig may move together (market makers quote both),
       so two exchange sources may be less independent than they look: flagged, not solved. */
    REF_WINDOW: 10 * 60, REF_MAX_GAP: 0.03, REF_MIN_LIQ: 1000, REF_MIN_SRC: 2, REF_AGREE: 0.04,
    DFS: new Set(['Sleeper', 'Underdog', 'Underdog Fantasy', 'PrizePicks', 'Fliff', 'Dabble'])};
  const US = new Set(['Caesars', 'FanDuel', 'DraftKings', 'bet365', 'BetMGM', 'BetRivers', 'Fanatics', 'Parx Casino', 'Hard Rock', 'ESPN BET']);
  const EXCH = ['Kalshi', 'Novig'];
  const MKT = { ml: 'Money', sp: 'Spread', tot: 'Total' };

  const pct = (x, d = 1) => x == null ? '-' : (x * 100).toFixed(d) + '%';
  const spct = (x, d = 1) => x == null ? '-' : (x > 0 ? '+' : x < 0 ? '-' : '') + Math.abs(x * 100).toFixed(d) + '%';
  const sgn = n => n == null ? '-' : (n > 0 ? '+' : '') + n;

  /* ---- price math: same methods as scripts/prop_close_lib.py ---- */
  const imp = a => a == null || a === 0 ? null : a < 0 ? -a / (-a + 100) : 100 / (a + 100);
  function devig(o, u) { const po = imp(o), pu = imp(u); if (!po || !pu) return null; if (po + pu <= 1) return po / (po + pu); let lo = 1, hi = 10; for (let i = 0; i < 40; i++) { const k = (lo + hi) / 2; if (Math.pow(po, k) + Math.pow(pu, k) > 1) lo = k; else hi = k } const k = (lo + hi) / 2; return Math.pow(po, k) / (Math.pow(po, k) + Math.pow(pu, k)) }
  const bookP = (e, line) => { if (!e) return null; if (e.ladder) { for (const r of e.ladder) if (Math.abs(r[0] - line) < 1e-9) return r[1]; return null } if (e.line == null || line == null || Math.abs(e.line - line) > 1e-9) return null; return devig(e.over, e.under) };
  const sideP = (po, side) => po == null ? null : side === 'over' ? po : 1 - po;
  const mean = a => a.length ? a.reduce((s, x) => s + x, 0) / a.length : null;

  /* ---- candidates: everything that could be a play, with the gate result ---- */
  const _tapeIdx = new WeakMap();
  function tapeIndex(T) {
    if (!T || !T.props) return {};
    let m = _tapeIdx.get(T); if (m) return m;
    m = {}; for (const [k, v] of Object.entries(T.props)) { const q = k.split('|'); (m[q[0] + '|' + q[1] + '|' + q[2]] || (m[q[0] + '|' + q[1] + '|' + q[2]] = [])).push(v) }
    _tapeIdx.set(T, m); return m;
  }
  function refsAt(X, entry, line) {
    const r = {}; if (!entry || !entry.books) return r; const ko = Date.parse(entry.commence) / 1000, p = {};
    for (const [b, e] of Object.entries(entry.books)) { if (e.t == null || e.t >= ko || X.now - e.t > GATES.MAX_AGE) continue; const v = bookP(e, line); if (v != null) p[b] = v }
    if (p.Pinnacle != null) r.pin = p.Pinnacle;
    const ex = EXCH.filter(b => p[b] != null).map(b => p[b]); if (ex.length) r.exch = mean(ex);
    const us = [...US].filter(b => p[b] != null).map(b => p[b]); if (us.length) r.books = mean(us);
    return r;
  }
  /* Free exchange quotes for one side of a spread or total at the exact line (g.xref, written by scripts/fetch-sharp-money.mjs freeRefs):
     { kal|pm|nov: { t, sp: [[home line, home bid, home ask, liquidity $]], tot: [[line, over bid, over ask, liquidity $]] } }. Returns the
     quotes that qualify under the REF_* gates as [{ n, p: fair chance of THIS side (the mid; a two-sided exchange quote carries no vig), liq, t }]. */
  const XREF = [['kal', 'Kalshi'], ['pm', 'Polymarket'], ['nov', 'Novig']];
  function lineRefs(X, g, m, side, ln) {
    const out = [], xr = g && g.xref, t0 = X.D && X.D.ts; if (!xr || ln == null || (m !== 'sp' && m !== 'tot')) return out;
    for (const [k, n] of XREF) {
      const s = xr[k]; if (!s || !s[m] || s.t == null) continue;
      if ((t0 != null && Math.abs(t0 - s.t) > GATES.REF_WINDOW) || X.now - s.t > GATES.MAX_AGE) continue;
      const q = s[m].find(r => Math.abs(r[0] - ln) < 1e-9); if (!q) continue;
      const bid = q[1], ask = q[2], liq = q[3];
      if (!(bid > 0 && ask < 1 && ask >= bid) || ask - bid > GATES.REF_MAX_GAP + 1e-9 || !(liq >= GATES.REF_MIN_LIQ)) continue;
      const ph = (bid + ask) / 2;
      out.push({ n, p: side === 'home' || side === 'over' ? ph : 1 - ph, liq, t: s.t });
    }
    return out;
  }
  const lwFair = xs => { const L = xs.reduce((a, r) => a + r.liq, 0); return L > 0 ? xs.reduce((a, r) => a + r.p * r.liq, 0) / L : null };
  const spanOf = ps => ps.length > 1 ? Math.max(...ps) - Math.min(...ps) : 0;
  /* The two strict gates, from stored fields only so the same test re-scores a ledger row (heldBack) and judges a live candidate (held). */
  const EARLY_WHY = 'Called ' + GATES.EARLY_H + ' hours or more before the game. Early calls decay: 18-27 (ROI -22%) on 45 settled live plays, 110-159 (ROI -16%) on 269 before that.';
  const PRICE_WHY = 'The price is under ' + Math.round(GATES.MIN_PRICE * 100) + '%. Plays priced under that went 67-79 (ROI -6%) on 146 settled live plays; at ' + Math.round(GATES.MIN_PRICE * 100) + '% and up inside ' + GATES.EARLY_H + ' hours they went 33-11 (ROI +26%).';
  const hoursOut = x => x == null ? null : x.hoursOut != null ? x.hoursOut : x.start != null && x.firstSeen != null ? (x.start - x.firstSeen) / 3600 : x.hoursEarly != null ? x.hoursEarly : null;
  const FAIR_WHY = gap => 'Pinnacle and the exchange are ' + (gap * 100).toFixed(1) + ' points apart. NBA props need them under ' + Math.round(GATES.NBA_FAIR_AGREE * 100) + ' point apart: rebuilt, those went 69-45 (ROI +13.6%) on 114 settled, and 1 point or more apart went 37-52 (ROI -21.7%) on 89.';
  const NBA_EDGE_WHY = e => 'The price beats the exchange by ' + spct(e) + '. NBA props need ' + Math.round(GATES.NBA_MIN_EDGE * 100) + '% or more: rebuilt, 3%+ went 32-16 (ROI +29%) on 48 settled and 2-3% went 37-29 (ROI +2%) on 66.';
  const KAL_WHY = 'Kalshi is not quoting this line. NBA props need Kalshi as one of the two exchange prices behind the fair.';
  const UNDER_WHY = 'NBA unders on threes, rebounds and points are held back: rule C played them 90-95 (ROI -11%) on 185 settled, while every other NBA prop Play went 122-95 (ROI +8%) on 217. Assists unders and all overs still play.';
  const nbaProp = c => c && c.sport === 'nba' && c.kind === 'prop';
  const underHeld = (mkt, side) => side === 'under' && GATES.NBA_UNDER_HOLD.indexOf(mkt) >= 0;
  function held(c) {
    const out = [];
    if (nbaProp(c)) {
      /* rule C: the fairs agree within 1 point and Kalshi quotes the line. The price floor does not apply: this rule's wins sit under 55%. */
      const ex = (c.refs || []).find(r => r.n === 'Exchange'), pn = (c.refs || []).find(r => r.n === 'Pinnacle');
      const gap = ex && pn ? Math.abs(ex.p - pn.p) : null;
      if (gap == null || gap >= GATES.NBA_FAIR_AGREE) out.push(FAIR_WHY(gap == null ? 1 : gap));
      if (!c.price || !c.price.kal) out.push(KAL_WHY);
      if (ex && ex.edge < GATES.NBA_MIN_EDGE) out.push(NBA_EDGE_WHY(ex.edge));
      if (c.row && underHeld(c.row.mkt, c.side)) out.push(UNDER_WHY);
    } else if (c.price && c.price.p != null && c.price.p < GATES.MIN_PRICE) out.push(PRICE_WHY);
    if (c.hoursOut != null && c.hoursOut >= GATES.EARLY_H) out.push(EARLY_WHY);
    return out;
  }
  /* Kalshi at first sight for NBA prop rows logged before rows stored it (data/v2_nba_kalshi_reads.json, scripts/build_v2_nba_kalshi_reads.py):
     { rows: { id: [bid, ask, read time] | null } }. A row with no stored flag and no read counts as Kalshi absent. */
  let KAL_READS = null;
  function setKalshiReads(x) { KAL_READS = x && x.rows ? x : null; }
  function kalshiAt(p) {
    const px = p.first && p.first.price;
    if (px && px.kal != null) return !!px.kal;
    const r = KAL_READS && KAL_READS.rows[p.id];
    return !!(r && r[0] != null && r[1] != null && r[0] > 0 && r[1] >= r[0] && r[1] - r[0] <= GATES.MAX_EXCH_SPREAD);
  }
  /* A stored ledger row (live or backfilled) judged by the current gates at its first sight: [] if it still qualifies, else the gates it fails.
     Games and NFL props: 'price', 'early'. NBA props: rule C, 'fairs' (gap 1 point or more), 'kalshi' (not quoting), 'edge' (exchange edge outside
     3-10% (NBA_MIN_EDGE) or Pinnacle the other way, which a row from the Passed ledger can fail), 'early'. */
  function heldBack(p) {
    if (p && p.rule) return ruleHeld(p);                               // a rule play (Plays rules block below) keeps its own test
    const f = (p && p.first) || {}, px = f.price || {}, h = hoursOut(p), out = [];
    if (p && p.sport === 'nba' && p.kind === 'prop') {
      const ex = (f.refs || []).find(r => r.n === 'Exchange'), pn = (f.refs || []).find(r => r.n === 'Pinnacle');
      if (!ex || !pn || Math.abs(ex.p - pn.p) >= GATES.NBA_FAIR_AGREE) out.push('fairs');
      if (!kalshiAt(p)) out.push('kalshi');
      if (!ex || !pn || ex.edge < GATES.NBA_MIN_EDGE || ex.edge > GATES.BIG_EDGE || pn.edge < 0 || px.dfs || px.exch) out.push('edge');
      if (p.prop && underHeld(p.prop.mkt, p.prop.side)) out.push('under');
      if (p.firstSeen >= GATES.NBA_RULEC_RETIRED_SINCE) out.push('retired');      // Rule C retired forward-only (2026-12-19); earlier rows keep their record
    } else if (px.p != null && px.p < GATES.MIN_PRICE) out.push('price');
    if (h != null && h >= GATES.EARLY_H) out.push('early');
    if (t15Early(p)) out.push('t15');
    return out;
  }
  /* t15 is a record restatement (logged too early after the cut). The row still occupies its market and its cap slot. */
  const heldLive = p => heldBack(p).filter(r => r !== 't15');
  /* A Passed-ledger NBA prop that rule C would have played: it counts in the Play record (rebuilt, in-sample) and leaves Passed. Only rows first seen
     before NBA_FAIR_SINCE: after it the ledger judges with rule C itself, so a Passed row was passed on purpose (outside the night's top 5, the other
     side of a prop already played). Promoting those let them outrank the plays the lock actually logged. */
  const promoted = p => !!(p && p.sport === 'nba' && p.kind === 'prop' && p.firstSeen < GATES.NBA_FAIR_SINCE && !heldBack(p).length);
  /* The NBA prop Play record as the strict gates scored it before rule C: Play-ledger rows first seen before NBA_FAIR_SINCE, price 55%+, under 48h. */
  const oldGate = p => !!(p && p.sport === 'nba' && p.kind === 'prop' && p.firstSeen < GATES.NBA_FAIR_SINCE && p.first && p.first.price && p.first.price.p >= GATES.MIN_PRICE && !(hoursOut(p) >= GATES.EARLY_H));
  function judge(c) {
    /* c.refs: [{n,p}] fair chance of THIS side from each independent reference. Returns tier + reasons. */
    const rs = c.refs; c.refs.forEach(r => r.edge = r.p / c.price.p - 1);
    const edges = rs.map(r => r.edge); c.worst = edges.length ? Math.min(...edges) : null; c.best = edges.length ? Math.max(...edges) : null;
    /* Props are anchored on the exchange (Kalshi and Novig), which prices props more sharply than Pinnacle: the exchange edge is the headline edge and what plays are
       ranked by, and Pinnacle is the check (it must agree within AGREE and must not price the side the other way). Games keep the worst-case of both. */
    const ex = rs.find(r => r.n === 'Exchange'), pn = rs.find(r => r.n === 'Pinnacle'), anchored = c.kind === 'prop' && ex && pn;
    if (anchored) c.worst = ex.edge;
    const weak = c.best == null || c.best < GATES.MIN_EDGE;
    if (c.price.dfs) { c.tier = weak ? 'none' : 'pass'; c.reasons = ['Pick’em app price. It is a flat price, not a market, so it is not checked against fair.']; return c }
    if (c.price.exch) { c.tier = weak ? 'none' : 'pass'; c.reasons = ['The only price is at an exchange, the same market used as the check.']; return c }
    if (c.contradicted) { c.tier = weak ? 'none' : 'pass'; c.reasons = ['Both sides of this market look good against a reference. That is noise, not an edge.']; return c }
    if (rs.length < 2) { c.tier = (rs.length === 1 && c.best >= GATES.MIN_EDGE) ? 'watch' : 'none'; c.reasons = rs.length === 1 ? ['One reference only (' + rs[0].n + '). A play needs two independent prices to agree.'] : ['No fair price from Pinnacle or an exchange right now.']; return c }
    if (c.srcGap != null && c.srcGap > GATES.REF_AGREE) { c.tier = 'pass'; c.reasons = ['The prices behind the fair (' + (c.srcs || []).join(', ') + ') disagree by ' + (c.srcGap * 100).toFixed(1) + ' points, so none is trusted.']; return c }
    const gap = Math.abs(rs[0].p - rs[1].p);
    if (anchored) {
      if (gap > GATES.AGREE) { c.tier = 'pass'; c.reasons = ['Pinnacle and the exchange disagree by ' + (gap * 100).toFixed(1) + ' points, so neither is trusted.']; return c }
      if (ex.edge < GATES.MIN_EDGE) { c.tier = c.best >= GATES.MIN_EDGE ? 'pass' : 'none'; c.reasons = ['Does not beat the exchange, the anchor, by ' + pct(GATES.MIN_EDGE, 0) + ' (Exchange ' + spct(ex.edge) + ', Pinnacle ' + spct(pn.edge) + ').']; return c }
      if (pn.edge < 0) { c.tier = 'pass'; c.reasons = ['The exchange likes it (' + spct(ex.edge) + ') but Pinnacle prices it the other way (' + spct(pn.edge) + ').']; return c }
      if (ex.edge > GATES.BIG_EDGE) { c.tier = 'pass'; c.reasons = ['An edge over ' + pct(GATES.BIG_EDGE, 0) + ' is usually a stale or moved line. Calls this size went 21-32 (ROI -15%) on 53 settled.']; return c }
      const hb = held(c); if (hb.length) { c.tier = 'pass'; c.reasons = hb; return c }
      c.tier = 'play'; c.reasons = ['The price beats the exchange, the anchor, by ' + spct(ex.edge) + '. Pinnacle agrees within ' + (GATES.AGREE * 100) + ' points and does not price it the other way.']; return c;
    }
    if (gap > GATES.AGREE) { c.tier = 'pass'; c.reasons = ['Pinnacle and the exchange disagree by ' + (gap * 100).toFixed(1) + ' points, so neither is trusted.']; return c }
    if (c.worst < GATES.MIN_EDGE) { c.tier = c.best >= GATES.MIN_EDGE ? 'pass' : 'none'; c.reasons = ['Does not beat both references by ' + pct(GATES.MIN_EDGE, 0) + ' (' + rs.map(r => r.n + ' ' + spct(r.edge)).join(', ') + ').']; return c }
    if (c.worst > GATES.BIG_EDGE) { c.tier = 'pass'; c.reasons = ['An edge over ' + pct(GATES.BIG_EDGE, 0) + ' is usually a stale or moved line. Calls this size went 21-32 (ROI -15%) on 53 settled.']; return c }
    const hb = held(c); if (hb.length) { c.tier = 'pass'; c.reasons = hb; return c }
    c.tier = 'play'; c.reasons = ['The price beats both references by ' + pct(GATES.MIN_EDGE, 0) + ' or more and they agree within ' + (GATES.AGREE * 100) + ' points.']; return c;
  }
  function propCands(X) {
    const { P, T, now: NOW } = X, out = []; if (!P || !P.props || !P.props.rows) return out; const idx = tapeIndex(T), season = P.props.season;
    for (const row of P.props.rows) {
      const list = idx[season + '|' + row.pid + '|' + row.mkt] || [], ent = list.map(v => ({ v, t: Date.parse(v.commence) / 1000 })).filter(x => x.t > NOW - 3600).sort((a, b) => a.t - b.t)[0], entry = ent ? ent.v : null, start = ent ? ent.t : null;
      if (start && start < NOW) continue;                                   // started: not a pregame price
      const refs = refsAt(X, entry, row.line);
      for (const side of ['over', 'under']) {
        const vs = (row[side] && row[side].venues) || [];
        const cands = vs.filter(v => v.p != null);
        const book = cands.filter(v => v.kind === 'book' && US.has(v.src)).sort((a, b) => a.p - b.p)[0];
        const dfs = cands.filter(v => GATES.DFS.has(v.src)).sort((a, b) => a.p - b.p)[0];
        const ex = cands.filter(v => v.kind === 'exchange').sort((a, b) => a.p - b.p)[0];
        const v = book || dfs || ex; if (!v) continue;
        const rl = []; const pp = sideP(refs.pin, side), xp = sideP(refs.exch, side);
        if (pp != null) rl.push({ n: 'Pinnacle', p: pp }); if (xp != null) rl.push({ n: 'Exchange', p: xp });
        const cx = [];
        if (row.pos === 'QB') cx.push('QB props: 114-145, ROI -11.9% on 259 settled.');
        if (start && (start - NOW) / 3600 > GATES.EARLY_H) cx.push('More than ' + GATES.EARLY_H + ' hours out. Early calls decay: 110-159, ROI -16.3% on 269 settled.');
        const bp = sideP(refs.books, side); if (bp != null && bp / v.p - 1 < 0) cx.push('The average of the US books does not agree it is a good price.');
        for (const t of ((row.call && row.call.side === side && row.call.check) || [])) cx.push(t.charAt(0).toUpperCase() + t.slice(1) + '.');
        const rec = P.propRecord && P.propRecord.byMarket && P.propRecord.byMarket[row.label];
        const c = { id: 'p|' + row.pid + '|' + row.mkt + '|' + row.line + '|' + side, kind: 'prop', sport: 'nfl', start,
          title: row.name + ' ' + (side === 'over' ? 'Over' : 'Under') + ' ' + row.line + ' ' + row.label, sub: row.team + ' ' + row.pos,
          price: { am: v.am, p: v.p, book: v.src, dfs: v.kind === 'book' && GATES.DFS.has(v.src), exch: v.kind === 'exchange' },
          refs: rl, cautions: cx, market: row.label, rec: rec || null, row, side };
        if (v.kind === 'book' && GATES.DFS.has(v.src)) c.price.dfs = true;
        out.push(c);
      }
    }
    return out;
  }

  /* ---- NBA props: the same gates on the NBA live board (nba-live/board.json, built by nba/scripts/snapshot.py) ----
     The board carries, per player and stat: Kalshi ladder rungs [line, bid, ask, open mid, ...], book rows [book, line, over, under, ...] (DraftKings from ESPN,
     Pinnacle) and, under board.novig.props, the Novig ladder. Same shape of call as the NFL props: the price is a US book, the exchange (Kalshi and Novig at the
     exact line) is the anchor and Pinnacle at the exact line is the check. Nothing is borrowed from NFL data, but the gates themselves are the NFL ones:
     there is no settled NBA Plays record yet to tune them on, so every NBA prop carries that caution until there is. */
  const NBA_STAT = { pts: 'Points', reb: 'Rebounds', ast: 'Assists', '3pm': '3-Pointers', pra: 'Pts + Reb + Ast', pr: 'Pts + Reb', pa: 'Pts + Ast', ra: 'Reb + Ast', stl: 'Steals', blk: 'Blocks' };
  const NBA_CAUTION = 'NBA props play on rule C (fairs within 1 point, Kalshi quoting, 3%+ over the exchange), found on Oct 20 - Nov 2 data. Its record from Nov 3 is the live test.';
  const num = v => { const n = typeof v === 'number' ? v : parseFloat(v); return Number.isFinite(n) ? n : null };
  const sameLine = (a, b) => a != null && b != null && Math.abs(a - b) < 1e-9;
  /* P(over) at one exact line from an exchange ladder, only from a two-sided quote tighter than MAX_EXCH_SPREAD. */
  const mid = (bid, ask) => bid != null && ask != null && bid > 0 && ask > 0 && ask >= bid && ask - bid <= GATES.MAX_EXCH_SPREAD ? (bid + ask) / 2 : null;
  function nbaFresh(N, NOW) {
    const ok = k => N && N.src_ok && N.src_ok[k] && N.src_ok[k].ok != null && NOW - N.src_ok[k].ok <= GATES.MAX_AGE;
    return { kalshi: ok('kalshi'), novig: !!(N && N.novig && N.novig.props && N.novig.asof != null && NOW - N.novig.asof <= GATES.MAX_AGE), pin: ok('pinnacle'), book: ok('espn'), shop: ok('actionprops') };
  }
  /* The exchange's P(over) for one player and stat at one exact line right now, or null: the ledger keeps the last of these before tip as the close. */
  function nbaExchangeNow(X, pid, stat, line) {
    const { N, now } = X, row = N && Array.isArray(N.props) && N.props.find(r => String(r.p) === String(pid) && r.s === stat);
    if (!row) return null;
    const got = [], f = nbaFresh(N, now);
    if (f.kalshi) { const r = (row.kal || []).find(x => sameLine(x[0], line)); const m = r && mid(num(r[1]), num(r[2])); if (m != null) got.push(['Kalshi', m]) }
    if (f.novig) { const e = N.novig.props[row.p + '|' + row.s], l = e && (e.lad || []).find(x => sameLine(x.k, line)); const m = l && l.bid && l.ask && mid(num(l.bid[0]), num(l.ask[0])); if (m != null) got.push(['Novig', m]) }
    return got.length ? { over: mean(got.map(x => x[1])), src: got.map(x => x[0]).join('+'), n: got.length } : null;
  }
  function nbaExchange(N, row, line, fresh) {
    const got = [];
    if (fresh.kalshi) { const r = (row.kal || []).find(x => sameLine(x[0], line)); const m = r && mid(num(r[1]), num(r[2])); if (m != null) got.push(['Kalshi', m]) }
    if (fresh.novig) { const e = N.novig.props[row.p + '|' + row.s], l = e && (e.lad || []).find(x => sameLine(x.k, line)); const m = l && l.bid && l.ask && mid(num(l.bid[0]), num(l.ask[0])); if (m != null) got.push(['Novig', m]) }
    return got.length ? { p: mean(got.map(x => x[1])), kal: got.some(x => x[0] === 'Kalshi') } : null;
  }
  function nbaPropCands(X) {
    const { N, now: NOW } = X, out = [];
    if (!N || !Array.isArray(N.props) || !N.games) return out;
    /* each source answers on its own clock: a row's own time only says when its price last changed, so freshness comes from src_ok */
    const fresh = nbaFresh(N, NOW);
    if (!(fresh.book || fresh.shop) || !(fresh.kalshi || fresh.novig)) return out;
    const games = Object.fromEntries((N.games || []).map(g => [String(g.id), g])), outs = new Set((N.outs || []).map(o => String(o[0])));
    for (const row of N.props) {
      const g = games[String(row.g)], pl = (N.players || {})[String(row.p)];
      if (!g || !pl || !NBA_STAT[row.s] || g.tip <= NOW || outs.has(String(row.p))) continue;
      /* row.books: DraftKings (ESPN), Pinnacle, Polymarket. row.shop: FanDuel, BetMGM, BetRivers, bet365, Caesars, Fanatics (Action Network). Each US book
         counts only while its own feed is answering, and the play takes the best US price at a line. */
      const rd = rs => (rs || []).map(b => ({ src: b[0], line: num(b[1]), over: num(b[2]), under: num(b[3]) })).filter(b => b.line != null);
      const books = rd(row.books), pin = fresh.pin ? books.find(b => b.src === 'Pinnacle') : null;
      const us = [...(fresh.book ? books : []), ...(fresh.shop ? rd(row.shop) : [])].filter(b => US.has(b.src) && b.over != null && b.under != null);
      for (const line of [...new Set(us.map(b => b.line))]) {
        const xr = nbaExchange(N, row, line, fresh), ex = xr && xr.p, pp = pin && sameLine(pin.line, line) ? devig(pin.over, pin.under) : null;
        for (const side of ['over', 'under']) {
          const v = us.filter(b => sameLine(b.line, line)).map(b => ({ b, p: imp(b[side]) })).filter(x => x.p != null).sort((a, b) => a.p - b.p)[0];
          if (!v) continue;
          const rl = [], pn = sideP(pp, side), xp = sideP(ex, side);
          if (pn != null) rl.push({ n: 'Pinnacle', p: pn }); if (xp != null) rl.push({ n: 'Exchange', p: xp });
          const cx = [NBA_CAUTION];
          const bp = mean(us.filter(b => sameLine(b.line, line) && b.src !== v.b.src).map(b => sideP(devig(b.over, b.under), side)).filter(x => x != null));
          if (bp != null && bp / v.p - 1 < 0) cx.push('The average of the other US books does not agree it is a good price.');
          if (pl[2] && !/^(available|active|probable)$/i.test(pl[2])) cx.push('Listed ' + String(pl[2]).toLowerCase() + ' on the injury report.');
          const label = NBA_STAT[row.s];
          out.push({ id: 'n|' + row.p + '|' + row.s + '|' + line + '|' + side + '|' + g.tip, kind: 'prop', sport: 'nba', start: g.tip,
            title: pl[0] + ' ' + (side === 'over' ? 'Over' : 'Under') + ' ' + line + ' ' + label, sub: pl[1],
            price: { am: side === 'over' ? v.b.over : v.b.under, p: v.p, book: v.b.src, dfs: false, exch: false, kal: !!(xr && xr.kal), shop: [...new Set(us.filter(b => sameLine(b.line, line)).map(b => b.src))].sort() }, refs: rl, cautions: cx, market: label, rec: null,
            row: { pid: 'nba:' + row.p, espnId: row.p, name: pl[0], team: pl[1], pos: null, mkt: row.s, label, line, game: String(row.g) }, matchup: { away: g.away, home: g.home }, side });
        }
      }
    }
    return out;
  }
  function bookCand(g, b, rl, srcs, srcGap) {
    const t = g[b.side]; const nm2 = t ? t.short || t.name : b.side;
    const title = b.m === 'ml' ? nm2 + ' to win' : b.m === 'sp' ? nm2 + ' ' + sgn(b.side === 'home' ? b.hline : -b.hline) : (b.side === 'over' ? 'Over ' : 'Under ') + b.line;
    const c = { id: 'b|' + g.key + '|' + b.m + '|' + b.side + '|' + b.book + '|' + b.line, kind: 'book', sport: g.sport, start: g.start, gk: g.key, m: b.m, side: b.side, title, sub: g.away.abbr + ' @ ' + g.home.abbr + ' (' + MKT[b.m] + ')',
      price: { am: b.price, p: imp(b.price), book: b.book, dfs: false, exch: false }, refs: rl, cautions: [], game: g, market: MKT[b.m], bookRow: b };
    if (srcGap != null) { c.srcGap = srcGap; c.srcs = srcs }
    return c;
  }
  function gameCands(X) {
    const { D, E, now: NOW } = X, out = []; if (!D) return out; const G = Object.fromEntries((D.games || []).map(g => [g.key, g]));
    /* a) Novig priced below Pinnacle fair (data/exchange_edge_live.json), with Kalshi and Polymarket as the second prices */
    for (const r of (E && E.rows) || []) {
      if (r.start <= NOW || r.ev == null) continue; const g = G[r.gk];
      const rl = [{ n: 'Pinnacle', p: r.fair }];
      if (r.second) { if (r.second.kal != null) rl.push({ n: 'Kalshi', p: r.second.kal }); if (r.second.pm != null) rl.push({ n: 'Polymarket', p: r.second.pm }) }
      const label = r.m === 'ml' ? r.label + ' to win' : r.label;      // a spread or total label already carries its line ("ORL -2.5", "Under 231.5")
      out.push({ id: 'e|' + r.gk + '|' + r.m + '|' + r.label + '|' + r.line, kind: 'exch', sport: r.sport, start: r.start, gk: r.gk, m: r.m, side: r.label, title: label, sub: r.away + ' @ ' + r.home + ' (' + MKT[r.m] + ')',
        price: { am: +String(r.price).replace('+', ''), p: r.cost, book: 'Novig', exch: false }, refs: rl, cautions: r.nm != null && Math.abs(r.nm) >= 0.5 ? ['Novig has moved ' + sgn(r.nm) + ' points since the last read.'] : [], game: g, market: MKT[r.m], gameLive: true, edgeRow: r });
    }
    /* b) a US book still hanging a price Pinnacle's ladder says is +EV. The second price exists for the moneyline only. */
    for (const g of D.games || []) {
      if (g.start <= NOW || !g.behind) continue;
      for (const b of g.behind) {
        const rl = [{ n: 'Pinnacle', p: b.fair }];
        let srcGap = null, srcs = null;
        if (b.m === 'ml') {
          const nm = g.nov && g.nov.ml && g.nov.ml.mid, kl = g.kal && g.kal.bid != null && g.kal.ask != null ? (g.kal.bid + g.kal.ask) / 2 : null;
          const x = [nm, kl].filter(v => v != null).map(v => b.side === 'home' ? v : 1 - v); if (x.length) rl.push({ n: 'Exchange', p: mean(x) });
        } else {
          /* spreads and totals: the free exchange quotes at this exact number (lineRefs), as one liquidity-weighted fair */
          const xs = lineRefs(X, g, b.m, b.side, b.m === 'sp' ? b.hline : b.line);
          if (xs.length) { rl.push({ n: 'Exchange', p: lwFair(xs) }); srcs = ['Pinnacle', ...xs.map(r => r.n)]; srcGap = spanOf([b.fair, ...xs.map(r => r.p)]) }
        }
        out.push(bookCand(g, b, rl, srcs, srcGap));
      }
    }
    /* c) a spread or total Pinnacle is not quoting at all: a US book price checked against two or more free exchange quotes at the same number.
       Each exchange is its own reference here, so the worst-case edge must clear every one of them. */
    for (const g of D.games || []) {
      if (g.start <= NOW || !g.soft || !g.xref) continue;
      for (const m of ['sp', 'tot']) {
        if (g.pin && g.pin[m]) continue;                                // Pinnacle prices this market: block b decides with its fair
        for (const [book, q] of Object.entries(g.soft)) {
          if (!q || !q[m] || q[m].line == null) continue;
          const ln = q[m].line;
          for (const side of m === 'sp' ? ['home', 'away'] : ['over', 'under']) {
            const price = q[m][side]; if (price == null || price < -300 || price > 300) continue;   // the same price window as the behind rows
            const xs = lineRefs(X, g, m, side, ln); if (xs.length < GATES.REF_MIN_SRC) continue;
            const fair = lwFair(xs), ev = fair * (imp(price) ? 1 / imp(price) : 0) - 1;
            if (!(ev >= GATES.MIN_EDGE)) continue;                       // nothing to show: no reference sees an edge on the fair
            const b = { book, m, side, price, hline: m === 'sp' ? ln : null, line: m === 'sp' ? (side === 'home' ? ln : -ln) : ln, fair: Math.round(fair * 1000) / 1000, ev: Math.round(ev * 1000) / 1000, move: null, noPin: true };
            out.push(bookCand(g, b, xs.map(r => ({ n: r.n, p: r.p })), xs.map(r => r.n), spanOf(xs.map(r => r.p))));
          }
        }
      }
    }
    /* one row per pick: when several US books hang the same side, keep the best price */
    const best = {};
    out.forEach(c => { if (c.kind !== 'book') return; const k = c.gk + '|' + c.m + '|' + c.side + '|' + (c.line == null ? '' : c.line) + c.title; if (!best[k] || c.price.p < best[k].price.p) best[k] = c });
    return out.filter(c => c.kind !== 'book' || best[c.gk + '|' + c.m + '|' + c.side + '|' + (c.line == null ? '' : c.line) + c.title] === c);
  }
  /* ---- the nightly NBA prop cap (GATES.NBA_CAP) ----
     A night is the Central-time date of the tip. From NBA_T15_SINCE every NBA play locks NBA_LOCK_MIN before THAT game's tip, not the night's first tip.
     Before the lock a qualifying play shows as a Play marked not locked (capPending; the ledger does not log it). At the lock, remaining nightly slots
     go to that game's qualifiers by edge; later games take slots still open. A play that no longer qualifies at lock is not a Play. The rest are Passes.
     Rows first seen before NBA_T15_SINCE keep the old official record (T-60 before the night's first tip). */
  const nightOf = t => new Date(t * 1000).toLocaleDateString('en-CA', { timeZone: 'America/Chicago' });
  const ctTime = t => new Date(t * 1000).toLocaleTimeString('en-US', { timeZone: 'America/Chicago', hour: 'numeric', minute: '2-digit' });
  const nbaKey = c => ['p', c.start, c.row.pid, c.row.mkt, c.row.line, c.side].join('|');      // scripts/track-v2-plays.mjs ledgerKey for a prop
  const CAP_WHY = n => 'Outside tonight\u2019s top ' + n + ' NBA props by edge over the exchange. Capped at ' + n + ' a night: rebuilt, the top ' + n + ' went 29-12 (ROI +35%) on 41 against 32-16 (+29%) uncapped.';
  /* A row logged before the cap shipped, for a night whose lock comes after it, not yet decided: it does not hold a slot, it competes for one. */
  const nightLockOf = (r, tips) => (tips[nightOf(r.start)] || r.start) - GATES.NBA_LOCK_MIN_OLD * 60;
  const gameLockOf = r => r.start - GATES.NBA_LOCK_MIN * 60;
  const t15Early = p => !!(p && p.sport === 'nba' && p.firstSeen != null && p.start != null && p.firstSeen >= GATES.NBA_T15_SINCE && p.firstSeen < gameLockOf(p));
  const preCap = (r, tips) => r.firstSeen < GATES.NBA_CAP_SINCE && r.capPick == null && r.capOut == null && nightLockOf(r, tips) > GATES.NBA_CAP_SINCE;
  const nightTips = N => { const t = {}; for (const g of (N && N.games) || []) if (g.tip) { const k = nightOf(g.tip); t[k] = Math.min(t[k] || Infinity, g.tip) } return t };
  /* The Play ledger, after a night locks: each pre-cap row is stamped capPick (still among the plays the cap keeps) or capOut (not). Stamps are
     added fields, like lastRead and close; the first-sight record is not touched. Returns how many rows were stamped. */
  function capStamp(L, all, X) {
    const f = nbaFresh(X.N, X.now);
    if (!(f.book || f.shop) || !(f.kalshi || f.novig)) return 0;      // no live NBA prices this run: decide on the next one, not on an empty board
    const tips = nightTips(X.N), keep = new Set(all.filter(c => c.sport === 'nba' && c.kind === 'prop' && c.tier === 'play' && !c.capPending && c.capLock != null && X.now >= c.capLock).map(nbaKey));
    let n = 0;
    for (const r of Object.values((L && L.plays) || {})) {
      if (!(r.sport === 'nba' && r.kind === 'prop' && preCap(r, tips)) || X.now < nightLockOf(r, tips) || X.now >= r.start) continue;
      if (keep.has(r.id)) r.capPick = true; else r.capOut = true;
      n++;
    }
    return n;
  }
  /* ---- one side per market, across runs ----
     build() already passes a market whose two sides clear at the same read (contradicted). This covers the other case: one side logged as a Play,
     and the other side clearing on a later run. A player prop is the player and stat in one game, at any line (Under 2.5 then Over 2.5, or Over 3.5);
     a game market is the game and ml / sp / tot. The side logged first stands; the later side is a Pass live, and held out of the Play record. */
  const SIDE_GAME = 6 * 3600;                                          // one game when the starts sit within this (scripts/track-v2-plays.mjs SAME_GAME)
  const mktOfRow = p => p && p.prop ? 'p|' + p.prop.pid + '|' + p.prop.mkt : p && p.game ? 'g|' + p.game.gk + '|' + p.game.m : null;
  const sideOfRow = p => p.prop ? p.prop.side : p.game ? p.game.side : null;
  const mktOfCand = c => c.kind === 'prop' ? 'p|' + c.row.pid + '|' + c.row.mkt : 'g|' + c.gk + '|' + c.m;
  function sideOfCand(c) {                                            // scripts/track-v2-plays.mjs gamePick, for the side alone
    if (c.kind === 'prop' || c.kind === 'book') return c.side;
    const r = c.edgeRow || {}, up = r.sg != null ? r.sg === 1 : null;
    if (r.m === 'tot') return (up != null ? up : /^over/i.test(r.label)) ? 'over' : 'under';
    if (r.m === 'ml') return (up != null ? up : r.label === r.home) ? 'home' : 'away';
    return (up != null ? up : String(r.label).split(' ')[0] === r.home) ? 'home' : 'away';
  }
  /* Stored rows, oldest first sight first: the ids of rows whose market already holds a kept row on the other side. Void rows neither hold nor go. */
  function sideOut(rows) {
    const kept = {}, out = new Set();
    rows.filter(p => p && p.status !== 'void' && mktOfRow(p)).sort((a, b) => a.firstSeen - b.firstSeen).forEach(p => {
      const k = mktOfRow(p), s = sideOfRow(p), list = kept[k] || (kept[k] = []);
      if (list.some(x => x.side !== s && Math.abs(x.start - p.start) <= SIDE_GAME)) out.add(p.id); else list.push({ side: s, start: p.start, title: (p.first || {}).title });
    });
    out.kept = kept; return out;
  }
  const SIDE_WHY = t => 'The other side' + (t ? ' (' + t + ')' : '') + ' is already a play, logged first. One side per market: a bet is never both Over and Under.';
  function sideLive(all, X) {
    const rows = Object.values((X.L && X.L.plays) || {}).filter(r => !heldLive(r).length), kept = sideOut(rows).kept;
    all.forEach(c => {
      if (c.tier !== 'play' || !c.start) return;
      const s = sideOfCand(c), hit = (kept[mktOfCand(c)] || []).find(x => x.side !== s && Math.abs(x.start - c.start) <= SIDE_GAME);
      if (hit) { c.tier = 'pass'; c.sideOut = true; c.reasons = [SIDE_WHY(hit.title)] }
    });
  }
  const LOCK_WHY = lock => 'Not locked yet: locks 15 min before tip (' + ctTime(lock) + ' CT).';
  /* X.locks is the T-15 lock log (a Map from parseLockLog, or an array of {id,row}). Those rows occupy cap slots even if a later refresh wiped them from L.plays. */
  function lockLogRows(X) {
    const log = X && X.locks;
    if (!log) return [];
    const list = log instanceof Map ? [...log.values()] : Array.isArray(log) ? log : [];
    return list.map(e => (e && e.row) || e).filter(Boolean);
  }
  function capNba(all, X) {
    const N = X.N, plays = all.filter(c => c.sport === 'nba' && c.kind === 'prop' && c.tier === 'play');
    if (!plays.length) return;
    const tips = nightTips(N);
    const lrows = Object.values((X.L && X.L.plays) || {}).filter(r => !heldLive(r).length), so = sideOut(lrows);
    const logged = {};
    const take = r => { if (r && r.sport === 'nba' && r.kind === 'prop' && r.status !== 'void' && !r.rule && !so.has(r.id) && !r.capOut && !preCap(r, tips) && !heldLive(r).length) (logged[nightOf(r.start)] || (logged[nightOf(r.start)] = new Set())).add(r.id); };
    lrows.forEach(take);
    lockLogRows(X).forEach(take);
    const by = {}; plays.forEach(c => (by[nightOf(c.start)] || (by[nightOf(c.start)] = [])).push(c));
    for (const [k, cs] of Object.entries(by)) {
      const done = logged[k] || new Set(), slots = Math.max(0, GATES.NBA_CAP - done.size);
      const open = cs.filter(c => !done.has(nbaKey(c)));
      open.forEach(c => { c.capLock = gameLockOf(c) });
      if (slots === 0) { open.forEach(c => { c.tier = 'pass'; c.reasons = [CAP_WHY(GATES.NBA_CAP)] }); continue }
      const ready = open.filter(c => X.now >= c.capLock).sort((a, b) => a.start - b.start || b.worst - a.worst);
      const wait = open.filter(c => X.now < c.capLock);
      ready.forEach((c, i) => { if (i >= slots) { c.tier = 'pass'; c.reasons = [CAP_WHY(GATES.NBA_CAP)] } });
      let left = Math.max(0, slots - Math.min(slots, ready.length));
      const groups = {};
      wait.forEach(c => (groups[c.start] || (groups[c.start] = [])).push(c));
      Object.keys(groups).map(Number).sort((a, b) => a - b).forEach(start => {
        const list = groups[start].sort((a, b) => b.worst - a.worst);
        list.forEach((c, i) => {
          if (i >= left) { c.tier = 'pass'; c.reasons = [CAP_WHY(GATES.NBA_CAP)]; return }
          c.capPending = true; c.cautions = [LOCK_WHY(c.capLock), ...c.cautions];
        });
        left = Math.max(0, left - list.length);
      });
    }
  }
  /* The stored record through the same cap. Rows first seen before NBA_T15_SINCE use the old lock (an hour before the night's first tip):
     the top NBA_CAP by first-sight edge among those seen by that lock, then later rows by time. From the cut, slots fill as each game
     locks (15 min before that game's tip), earlier tips first, by edge at the lock then later rows by time into slots left.
     Returns the ids the cap holds back. Pass rows that already clear heldBack (and promoted Passed rows), so the count is the plays the
     record would otherwise show. The later side of a two-sided market (sideOut) is held back here too, before the cap ranks the night,
     so it neither counts nor takes a slot. */
  function capFill(rs, lock, slots, out) {
    if (slots <= 0) { rs.forEach(p => out.add(p.id)); return 0 }
    const w = p => (p.first && p.first.worst) != null ? p.first.worst : -9;
    const early = rs.filter(p => p.firstSeen <= lock).sort((a, b) => w(b) - w(a)), late = rs.filter(p => p.firstSeen > lock).sort((a, b) => a.firstSeen - b.firstSeen);
    let used = 0;
    [...early, ...late].forEach(p => { if (used < slots) used++; else out.add(p.id) });
    return slots - used;
  }
  function capOut(rows) {
    const by = {}, out = new Set(), so = sideOut(rows);
    so.forEach(id => out.add(id));
    rows.forEach(p => { if (p && p.capOut) out.add(p.id) });      // a pre-cap row the lock passed over (capStamp)
    rows.filter(p => p && p.sport === 'nba' && p.kind === 'prop' && p.status !== 'void' && !p.rule && !p.capOut && !so.has(p.id)).forEach(p => (by[nightOf(p.start)] || (by[nightOf(p.start)] = [])).push(p));
    for (const rs of Object.values(by)) {
      const pre = rs.filter(p => p.firstSeen < GATES.NBA_T15_SINCE), post = rs.filter(p => p.firstSeen >= GATES.NBA_T15_SINCE);
      const oldLock = Math.min(...rs.map(p => p.start)) - GATES.NBA_LOCK_MIN_OLD * 60;
      const left = capFill(pre, oldLock, GATES.NBA_CAP, out);
      const groups = {};
      post.forEach(p => (groups[p.start] || (groups[p.start] = [])).push(p));
      let slots = left;
      Object.keys(groups).map(Number).sort((a, b) => a - b).forEach(start => {
        slots = capFill(groups[start], start - GATES.NBA_LOCK_MIN * 60, slots, out);
      });
    }
    /* Post-cut nba-reb-a: at most 3 a night (the rebounds cap), earlier tip first, then first-sight edge. Pre-cut reb-a rows are not held here. */
    const reb = {};
    rows.filter(p => p && p.rule === 'nba-reb-a' && p.status !== 'void' && p.firstSeen >= GATES.NBA_T15_SINCE && !p.rebCapOut).forEach(p => (reb[nightOf(p.start)] || (reb[nightOf(p.start)] = [])).push(p));
    for (const list of Object.values(reb)) {
      const g = {}; list.forEach(p => (g[p.start] || (g[p.start] = [])).push(p));
      let slots = 3;
      Object.keys(g).map(Number).sort((a, b) => a - b).forEach(start => {
        const w = p => (p.first && p.first.worst) != null ? p.first.worst : -9;
        slots = capFill(g[start].slice().sort((a, b) => w(b) - w(a)), start - GATES.NBA_LOCK_MIN * 60, slots, out);
      });
    }
    rows.forEach(p => { if (p && p.rebCapOut) out.add(p.id) });
    /* nba-m6-edge: at most 1 prop per player per night, at most m6PerGame per game, and at most m6Cap a night (5, no game limit; 10 and 2 per game from
       NBA_M6_CAP2_SINCE), earlier tip first, then first-sight calibrated edge. */
    const m6 = {};
    rows.filter(p => p && p.rule === 'nba-m6-edge' && p.status !== 'void' && p.firstSeen >= GATES.NBA_T15_SINCE && !p.m6CapOut && !sharedNight(p.start)).forEach(p => (m6[nightOf(p.start)] || (m6[nightOf(p.start)] = [])).push(p));
    for (const list of Object.values(m6)) {
      const me = p => p.first && p.first.m6Edge != null ? p.first.m6Edge : (p.first && p.first.worst != null ? p.first.worst : -9);
      const seenPid = new Set(), dedup = [];
      list.slice().sort((a, b) => a.start - b.start || me(b) - me(a) || a.firstSeen - b.firstSeen).forEach(p => {
        const pid = p.prop && p.prop.pid;
        if (pid && seenPid.has(pid)) { out.add(p.id); return }
        if (pid) seenPid.add(pid);
        dedup.push(p);
      });
      const perG = m6PerGame(list[0].start), inGame = {}, gameOf = p => (p.prop && p.prop.gid) || (p.game && p.game.gk) || p.start;
      const capped = [];
      dedup.forEach(p => { const k = gameOf(p); if ((inGame[k] || 0) >= perG) { out.add(p.id); return } inGame[k] = (inGame[k] || 0) + 1; capped.push(p) });
      const g = {}; capped.forEach(p => (g[p.start] || (g[p.start] = [])).push(p));
      let slots = m6Cap(list[0].start);
      Object.keys(g).map(Number).sort((a, b) => a - b).forEach(start => {
        const rs = g[start], lock = start - GATES.NBA_LOCK_MIN * 60;
        const early = rs.filter(p => p.firstSeen <= lock).sort((a, b) => me(b) - me(a)), late = rs.filter(p => p.firstSeen > lock).sort((a, b) => a.firstSeen - b.firstSeen);
        let used = 0;
        [...early, ...late].forEach(p => { if (used < slots) used++; else out.add(p.id) });
        slots -= used;
      });
    }
    rows.forEach(p => { if (p && p.m6CapOut) out.add(p.id) });
    /* nba-7preset: PRESET7_MAX_PER_PLAYER per player per night, the earlier tip first (then p7Rank when tips are equal), as nba-m6-edge, so a play that already locked is never dropped for a later one; then PRESET7_NIGHTLY_CAP a night, earlier tip first, then p7Rank. No limit while either is null. */
    const p7 = {};
    rows.filter(p => p && p.rule === 'nba-7preset' && p.status !== 'void' && p.firstSeen >= GATES.NBA_T15_SINCE && p.firstSeen >= GATES.NBA_7PRESET_SINCE && !p.p7CapOut && !sharedNight(p.start)).forEach(p => (p7[nightOf(p.start)] || (p7[nightOf(p.start)] = [])).push(p));
    for (const list of Object.values(p7)) {
      const seenN = {}, dedup = [];
      list.slice().sort((a, b) => a.start - b.start || p7RowRank(a, b) || a.firstSeen - b.firstSeen).forEach(p => {
        const pid = p.prop && p.prop.pid;
        if (GATES.PRESET7_MAX_PER_PLAYER != null && pid && (seenN[pid] || 0) >= GATES.PRESET7_MAX_PER_PLAYER) { out.add(p.id); return }
        if (pid) seenN[pid] = (seenN[pid] || 0) + 1;
        dedup.push(p);
      });
      const g = {}; dedup.forEach(p => (g[p.start] || (g[p.start] = [])).push(p));
      let slots = GATES.PRESET7_NIGHTLY_CAP == null ? Infinity : GATES.PRESET7_NIGHTLY_CAP;
      Object.keys(g).map(Number).sort((a, b) => a - b).forEach(start => {
        const rs = g[start], lock = start - GATES.NBA_LOCK_MIN * 60;
        const early = rs.filter(p => p.firstSeen <= lock).sort(p7RowRank), late = rs.filter(p => p.firstSeen > lock).sort((a, b) => a.firstSeen - b.firstSeen);
        let used = 0;
        [...early, ...late].forEach(p => { if (used < slots) used++; else out.add(p.id) });
        slots -= used;
      });
    }
    rows.forEach(p => { if (p && p.p7CapOut) out.add(p.id) });
    /* From NBA_SHARED_CAP_SINCE, nba-m6-edge and nba-7preset share one cap: 1 per player across both, SHARED_PER_GAME per game, SHARED_CAP a night,
       game by game in tip order, M6 Edge first in each game, then each rule's own ranking. */
    const sh = {};
    rows.filter(p => p && (p.rule === 'nba-m6-edge' || p.rule === 'nba-7preset') && p.status !== 'void' && p.firstSeen >= GATES.NBA_T15_SINCE && !p.m6CapOut && !p.p7CapOut && sharedNight(p.start))
      .forEach(p => (sh[nightOf(p.start)] || (sh[nightOf(p.start)] = [])).push(p));
    for (const list of Object.values(sh)) {
      const ord = (a, b) => sharedPri(a.rule) - sharedPri(b.rule) || (a.rule === 'nba-m6-edge' ? m6RowEdge(b) - m6RowEdge(a) : p7RowRank(a, b)) || a.firstSeen - b.firstSeen;
      const seenPid = new Set(), inGame = {}, gameOf = p => (p.prop && p.prop.gid) || (p.game && p.game.gk) || p.start, kept = [];
      list.slice().sort((a, b) => a.start - b.start || ord(a, b)).forEach(p => {
        const pid = p.prop && p.prop.pid, k = gameOf(p);
        if (pid && seenPid.has(pid)) { out.add(p.id); return }
        if ((inGame[k] || 0) >= GATES.SHARED_PER_GAME) { out.add(p.id); return }
        if (pid) seenPid.add(pid);
        inGame[k] = (inGame[k] || 0) + 1; kept.push(p);
      });
      const g = {}; kept.forEach(p => (g[p.start] || (g[p.start] = [])).push(p));
      let slots = sharedCapOf(nightOf(list[0].start));
      Object.keys(g).map(Number).sort((a, b) => a - b).forEach(start => {
        const rs = g[start], lock = start - GATES.NBA_LOCK_MIN * 60;
        const early = rs.filter(p => p.firstSeen <= lock).sort(ord), late = rs.filter(p => p.firstSeen > lock).sort((a, b) => a.firstSeen - b.firstSeen);
        let used = 0;
        [...early, ...late].forEach(p => { if (used < slots) used++; else out.add(p.id) });
        slots -= used;
      });
    }
    return out;
  }
  const bestNight = start => sharedNight(start) && start >= GATES.NBA_BEST_PRICE_SINCE;
  const sharedNight = start => start >= GATES.NBA_SHARED_CAP_SINCE;
  const sharedCapOf = nk => { const o = GATES.SHARED_CAP_NIGHT && GATES.SHARED_CAP_NIGHT[nk]; return Number.isFinite(o) ? o : GATES.SHARED_CAP };
  const sharedPri = rule => rule === 'nba-m6-edge' ? 0 : 1;
  const m6RowEdge = p => p.first && p.first.m6Edge != null ? p.first.m6Edge : (p.first && p.first.worst != null ? p.first.worst : -9);

  /* nba-7preset ranking on a stored row (first.p7Agree / first.p7Pts / first.p7Edge are written at the lock, row.presetCount is the presets matched; a missing p7Agree counts as 0). Same order as p7Rank on a live candidate. */
  const p7RowRank = (a, b) => (b.presetCount || 0) - (a.presetCount || 0) || ((b.first && b.first.p7Agree) || 0) - ((a.first && a.first.p7Agree) || 0)
    || ((b.first && b.first.p7Pts) || 0) - ((a.first && a.first.p7Pts) || 0)
    || ((b.first && b.first.p7Edge != null ? b.first.p7Edge : -9) - (a.first && a.first.p7Edge != null ? a.first.p7Edge : -9))
    || (((a.first && a.first.price && a.first.price.p) != null ? a.first.price.p : 9) - ((b.first && b.first.price && b.first.price.p) != null ? b.first.price.p : 9))
    || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

  /* ════════ Plays rules (2026-11-25, Jacob's request). One block, kept apart from the reference gates above so the two can change on their own. ════════
     Tagged rules make a Play out of a price the gates pass over. A rule play is logged with row.rule (the rule that made it a Play) and
     row.rules (every rule it matches), so each rule keeps its own record next to the gates' record. Every number below is a stored record at the
     date the rule was set; all of it is in-sample except where it says otherwise, so the live record from registration is the test.
       nba-sig5     [Retired forward-only 2026-12-10] NBA prop: all five legacy Signals checks agreed with the model. Stopped at 9-7 (-1.76u, -5.19% CLV);
                    settled rows remain in the Play Record (not in ruleHeld).
       nba-aplus    [Retired 2026-12-08] NBA prop: legacy A+ grade on PRA/RA/PA. Re-scored out of the Play Record via ruleHeld.
       nba-reb-a    [Retired forward-only 2026-12-19] NBA prop: Rebounds graded A+, A or A- (legacy Grade v1) with the grade on the Vault model's side, at the main line.
                    Rows before GATES.NBA_RULEC_RETIRED_SINCE keep their record (hidden from the main By-rule table, kept in the data). Rule C (untagged gate play) retired the same day.
                    Capped at REB_CAP (3) a night: ranked by grade (A+, then A, then A-), then by model edge (board.rules[6]), then better price.
       nba-ast-a    [Retired forward-only 2026-12-10] NBA prop: legacy Assists A- over with 3-4/5 signals. Stopped at 0-2 (-2.00u); settled rows remain
                    in the Play Record (not in ruleHeld).
       nba-m6-edge  NBA prop: M6 Symmetric Grade v2 (B+, A-, A, A+) on the M6 model's side with 75/25 closing calibrated edge >= 2% at -100 or shorter
                    (price >= 50%), at the main line (nba/scripts/prop_rules.py). Max 1 prop per player per night and capped at M6_CAP (5) a night (from
                    NBA_M6_CAP2_SINCE, Dec 19 2026: 10 a night and max 2 per game),
                    ranked by calibrated edge, then Grade v2, then better price; locks 15 min before each game's tip. Registered 2026-12-10 (docs/nba-m6-edge-prereg.md).
       nba-7preset  NBA prop: the side meets at least one of the 7 Props-board presets (nba/scripts/build_prop_grades.py PRESET_DEFS, judged in prop_rules.py by the board's own
                    preset_fail at the stored sportsbook price). Forward-only from GATES.NBA_7PRESET_SINCE (no backfill); locks 15 min before each game's tip. Volume: GATES.PRESET7_MAX_PER_PLAYER
                    and GATES.PRESET7_NIGHTLY_CAP (8 a night, 1 per player), PRESET7_MAX_PRICE_P (-233), filled by presets matched, agree, Grade v2 points, blended edge, price. A play also in an earlier rule keeps that rule
                    as its rule and lists this one in rules (docs/nba-7preset-prereg.md).
       cfb-novig    [Retired forward-only 2026-12-11] CFB game priced at Novig (exchange_edge_live.json) that beats a reference by 2%+.
                    Stopped at 47-45 (+6.56u driven by one +809 Temple ML fluke; -1.53u ex-Temple, -6.04u w/o top 5, -1.81% CLV on n=69, -15.9% H2);
                    settled rows remain in the Play Record (not in ruleHeld) and its prio=1 sort override is removed.
     A rule play still needs a live pregame price (the board's US book for NBA, Novig for CFB), keeps one side per market (against the logged
     plays and against this run's plays) and is never capped by the nightly NBA cap, which stays rule C's. */
  const RULES = {
    'nba-sig5': { label: '5 of 5 signals', why: 'All five checks (market, matchup, minutes, shot volume, form) agree with the Vault model.', rec: 'Retired forward-only 2026-12-10 (9-7, -1.76u live; legacy opp check retired).' },
    'nba-aplus': { label: 'A+ grade', why: 'A+ prop grade on a combo stat (Pts + Reb + Ast, Reb + Ast, Pts + Ast).', rec: 'NBA prop board record when the rule was set: PRA 21-11 (+20.3%) on 32, RA 16-5 (+42.3%) on 21, PA 21-9 (+21.4%) on 30. The stats were picked on these rows.' },
    'nba-reb-a': { label: 'Rebounds A grade', why: 'Rebounds graded A+, A or A-, on the Vault model\u2019s side, in tonight\u2019s top ' + 3 + ' by grade then model edge.', rec: 'Retired forward-only 2026-12-19. NBA prop board record when the rule was set: 199-133, +38.8u, ROI +12.4% on 332 (Oct 22 - Nov 24): A+ +9.1%, A +14.0%, A- +12.6%. Rebounds were picked on these rows.' },
    'nba-ast-a': { label: 'Assists A- over', why: 'Assists graded A- on the over, with the grade and the Vault model both on the over and 3 or 4 of the 5 signals agreeing.', rec: 'Retired forward-only 2026-12-10 (0-2, -2.00u live; negative on M6 restatement).' },
    'nba-m6-edge': { label: 'M6 Edge (B+ & 2%+)', why: 'M6 Symmetric Grade v2 B+ or better on the model\u2019s side with 2%+ calibrated edge (75% market / 25% M6) at -100 or shorter, max 1 prop per player, then the shared cap: 10 a night across M6 Edge and 7 Presets (one shared cap, M6 Edge first in each game), max 2 per game and 1 per player across both, from Dec 10.', rec: 'M6 46-night restatement (Oct 22 - Dec 8): 92-50 (64.8% win), +30.0u, ROI +21.1% (H1 +21.6%, H2 +20.5%, z +2.98) at 1/player, cap 5/night. In-sample restatement, so the live record from 2026-12-10 is the test.' },
    'nba-7preset': { label: '7 Presets', why: 'The side meets at least one of the seven Props board presets (grade, signals, price and matchup filters).', rec: 'Registered 2026-12-18; shares M6 Edge\u2019s cap from Dec 10 (10 a night across both, M6 Edge first in each game, 1 per player, 2 per game). Dec 10-19 plays were added later at stored lock prices. The presets\u2019 own records are largely in-sample, so the live record is the test.' },
    'cfb-novig': { label: 'CFB Novig', why: 'College football at Novig, beating a reference by ' + Math.round(GATES.MIN_EDGE * 100) + '% or more (retired forward-only 2026-12-11).', rec: null }   // rec: computed, cfbNovigRebuild (one number for this chip and the Record card)
  };
  const RULE_STATS = new Set(['pra', 'ra', 'pa']), REB_GRADES = new Set(['A+', 'A', 'A-']), REB_CAP = 3, GRADE_RANK = { 'A+': 3, 'A': 2, 'A-': 1 };
  /* nba-m6-edge volume by night (a game's tip, so every game of one night is on the same side of the cut): before NBA_M6_CAP2_SINCE 5 a night and no
     per-game limit; from it 10 a night and at most 2 per game. */
  const m6Cap = start => start >= GATES.NBA_M6_CAP2_SINCE ? M6_CAP2 : M6_CAP;
  const m6PerGame = start => start >= GATES.NBA_M6_CAP2_SINCE ? M6_PER_GAME2 : Infinity;
  const M6_GRADES = new Set(['A+', 'A', 'A-', 'B+']), M6_MIN_EDGE = 0.02, M6_MIN_PRICE = 0.50, M6_CAP = 5, M6_CAP2 = 10, M6_PER_GAME2 = 2, M6_GRADE_RANK = { 'A+': 4, 'A': 3, 'A-': 2, 'B+': 1 };
  /* CFB Novig's in-sample record, rebuilt from the stored Play, Watch and Passed rows logged before the rule (no row.rules): one row per id (its first
     sighting), CFB at the exchange, first-sight edge at least MIN_EDGE (the rule's own test), settled. Used by the Record card and by the chip below. */
  function cfbNovigRebuild(lists) {
    const cf = {};
    (lists || []).forEach(rows => (rows || []).forEach(p => {
      if (p && p.sport === 'cfb' && p.kind === 'exch' && !p.rules && p.first && p.first.best != null && p.first.best >= GATES.MIN_EDGE && (!cf[p.id] || p.firstSeen < cf[p.id].firstSeen)) cf[p.id] = p;
    }));
    let w = 0, l = 0, u = 0;
    Object.values(cf).forEach(p => { if (p.status === 'won') { w++; u += p.units || 0 } else if (p.status === 'lost') { l++; u += p.units || 0 } });
    const n = w + l;
    return { w, l, n, units: Math.round(u * 100) / 100, roi: n ? u / n : null };
  }
  const recText = (id, X) => {
    if (id !== 'cfb-novig') return RULES[id].rec;
    const r = X && X.CR;
    return r && r.n ? 'Rebuilt from the Play, Watch and Passed logs before the rule (in-sample): ' + r.w + '-' + r.l + ', ' + (r.units < 0 ? '-' : '+') + Math.abs(r.units).toFixed(1) + 'u, ROI ' + spct(r.roi, 1) + ' on ' + r.n + '.' : 'Its in-sample rebuild is on the Record card.';
  };
  const ruleUntested = (id, X) => 'Untested rule (' + RULES[id].label + '). ' + recText(id, X);
  /* The rule ids a candidate matches, from its own fields and X.N.rules (NBA). */
  function rulesOf(c, X) {
    const out = [];
    if (c.sport === 'nba' && c.kind === 'prop' && c.row) {
      const R = X.N && X.N.rules, r = R && R.rows && X.now - R.t <= GATES.MAX_AGE ? R.rows[c.row.game + '|' + c.row.espnId + '|' + c.row.mkt] : null;
      const sd = c.side === 'over' ? 'O' : 'U';
      if (r && sameLine(r[0], c.row.line)) {
        c.ruleRow = r;
        /* nba-sig5 and nba-ast-a retired forward-only (2026-12-10, docs/nba-m6-edge-prereg.md): no new plays fire; stored rows stay in the Play record.
           nba-aplus retired 2026-12-08 (re-scored out of the Play record via ruleHeld). */
        /* nba-reb-a retired forward-only (2026-12-19): no new plays fire; stored rows stay in the data and graded. */
        if (!ruleCRetired(X) && c.row.mkt === 'reb' && REB_GRADES.has(r[4]) && r[5] === sd && r[1] === sd) out.push('nba-reb-a');
        const pz = r.length >= 11 && r[10] && X.now >= GATES.NBA_7PRESET_SINCE ? r[10][sd === 'O' ? 'o' : 'u'] : null;
        /* price cap (PRESET7_MAX_PRICE_P): the stored sportsbook price this play logs at (c.price.p); worse than -233, or no price, is no preset play */
        if (pz && pz.ids && pz.ids.length && c.price && c.price.p != null && c.price.p <= GATES.PRESET7_MAX_PRICE_P + 1e-9) { c.p7 = { ids: pz.ids.slice(), n: pz.ids.length, pts: pz.pts || 0, agree: pz.agree || 0, edge: pz.edge != null ? pz.edge : null }; c.presets = c.p7.ids; c.presetCount = c.p7.n }
        if (r.length >= 10 && M6_GRADES.has(r[7]) && r[8] === sd && r[1] === sd && r[9] != null
            && c.price && c.price.p != null && c.price.p >= M6_MIN_PRICE && r[9] - c.price.p >= M6_MIN_EDGE - 1e-9) {
          c.m6Grade = r[7]; c.m6Fair = r[9]; c.m6Edge = +(r[9] - c.price.p).toFixed(4);
          out.push('nba-m6-edge');
        }
        if (c.p7) out.push('nba-7preset');      // last: a play in an earlier rule keeps that rule, and lists this one in rules
      }
    }
    /* cfb-novig retired forward-only (2026-12-11): no new plays fire; stored rows stay in the Play record. */
    return out;
  }
  /* Rule C retirement (GATES.NBA_RULEC_RETIRED_SINCE). A live NBA prop that the gates call a Play is no longer a Play by itself: it drops to a Pass, so it skips the
     Rule C cap and the side check, and applyRules below can tag it with M6 Edge, else 7 Presets (as any other Pass that matches a rule). The gate result stays on c.gateTier. */
  const RULEC_RETIRED_WHY = 'Rule C is retired (2026-12-19). A prop is a Play only when it matches M6 Edge or 7 Presets.';
  const ruleCRetired = X => X && X.now >= GATES.NBA_RULEC_RETIRED_SINCE;
  function retireRuleC(all, X) {
    if (!ruleCRetired(X)) return;
    all.forEach(c => {
      if (c.sport !== 'nba' || c.kind !== 'prop' || c.tier !== 'play') return;
      c.ruleCRetired = true; c.gateTierRuleC = 'play'; c.tier = 'pass'; c.reasons = [RULEC_RETIRED_WHY];
    });
  }
  function applyRules(all, X) {
    const kept = sideOut(Object.values((X.L && X.L.plays) || {}).filter(r => !heldLive(r).length)).kept, pick = {};
    all.forEach(c => {
      const ids = rulesOf(c, X); if (!ids.length) return;
      c.rules = ids;
      if (c.tier === 'play' || c.sideOut || !c.start || c.start <= X.now || !c.price || c.price.p == null || c.price.dfs || c.price.exch) return;
      if (c.sport === 'nba' && c.hoursOut != null && c.hoursOut >= GATES.EARLY_H) return;
      const s = sideOfCand(c), mk = mktOfCand(c);
      if ((kept[mk] || []).some(x => x.side !== s && Math.abs(x.start - c.start) <= SIDE_GAME)) return;     // the other side is already logged
      if (all.some(o => o !== c && o.tier === 'play' && mktOfCand(o) === mk && sideOfCand(o) !== s && Math.abs(o.start - c.start) <= SIDE_GAME)) return;
      let v = c.m6Edge != null ? c.m6Edge : (c.best == null ? -9 : c.best);
      if (ids.length === 1 && ids[0] === 'nba-7preset') v = (c.best != null ? c.best : c.p7.edge != null ? c.p7.edge : -9) - 1000;   // a preset-only side yields its market to any earlier rule's side
      if (!pick[mk] || v > pick[mk].v) pick[mk] = { v, c };      // one side per market among the rule plays: the better price against a reference
    });
    Object.values(pick).forEach(({ c }) => {
      c.rule = c.rules[0]; c.gateTier = c.tier; c.gateReasons = c.reasons; c.tier = 'play';
      const extra = c.rule === 'nba-m6-edge' && c.m6Edge != null ? ' Grade v2 ' + c.m6Grade + ' \u00b7 M6 fair ' + pct(c.m6Fair) + ' (' + spct(c.m6Edge) + ' cal edge).'
        : c.rule === 'nba-7preset' && c.p7 ? ' Presets: ' + c.p7.ids.join(', ') + '.' : '';
      c.reasons = ['Rule play: ' + RULES[c.rule].why + extra + (c.gateTier === 'none' ? ' No reference edge.' : ' The gates said: ' + (c.reasons || []).join(' '))];
      c.gateCautions = c.cautions; c.cautions = [ruleUntested(c.rule, X), ...(c.cautions || [])];
    });
    const picked = Object.values(pick).map(x => x.c);
    /* Every M6 Edge / 7 Presets qualifier before the shared cap cuts any, with one fair for its own side (r[9] is the fair of the model's side r[1]).
       The T-15 lock's pick list reads this (track-v2-plays.mjs novigPool). */
    picked.forEach(c => {
      const r = c.ruleRow;
      if ((c.rule === 'nba-m6-edge' || c.rule === 'nba-7preset') && sharedNight(c.start) && r && r[9] != null)
        c.qualifies = { rule: c.rule, fair: +(r[1] === (c.side === 'over' ? 'O' : 'U') ? r[9] : 1 - r[9]).toFixed(4) };
    });
    capReb(picked.filter(c => c.rule === 'nba-reb-a'), X);
    capM6(picked.filter(c => c.rule === 'nba-m6-edge' && !sharedNight(c.start)), X);
    capP7(picked.filter(c => c.rule === 'nba-7preset' && !sharedNight(c.start)), X);
    capShared(picked.filter(c => (c.rule === 'nba-m6-edge' || c.rule === 'nba-7preset') && sharedNight(c.start) && !bestNight(c.start)), X);
    capBest(picked.filter(c => (c.rule === 'nba-m6-edge' || c.rule === 'nba-7preset') && bestNight(c.start)), X);
  }
  /* nba-reb-a nightly cap: see the rule list above. */
  const REB_CAP_WHY = 'Outside tonight\u2019s top ' + REB_CAP + ' rebounds plays (ranked by grade, then the model\u2019s edge over the market). The rebounds rule is capped at ' + REB_CAP + ' a night.';
  const rebEdge = c => c.ruleRow && c.ruleRow[6] != null ? c.ruleRow[6] : -9;
  const rebRank = (a, b) => (GRADE_RANK[b.ruleRow[4]] || 0) - (GRADE_RANK[a.ruleRow[4]] || 0) || rebEdge(b) - rebEdge(a) || a.price.p - b.price.p || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  function capReb(cs, X) {
    if (!cs.length) return;
    const taken = {}, by = {}, seenReb = new Set();
    const takeReb = r => { if (r && r.rule === 'nba-reb-a' && r.status !== 'void' && !seenReb.has(r.id)) { seenReb.add(r.id); taken[nightOf(r.start)] = (taken[nightOf(r.start)] || 0) + 1 } };
    Object.values((X.L && X.L.plays) || {}).forEach(takeReb);
    lockLogRows(X).forEach(takeReb);
    cs.forEach(c => (by[nightOf(c.start)] || (by[nightOf(c.start)] = [])).push(c));
    for (const [k, list] of Object.entries(by)) {
      list.sort(rebRank);
      const slots = Math.max(0, REB_CAP - (taken[k] || 0));
      list.forEach(c => { c.capLock = gameLockOf(c) });
      if (slots === 0) {
        list.forEach(c => { c.tier = 'pass'; c.rebCapped = true; delete c.rule; c.reasons = [REB_CAP_WHY]; c.cautions = c.gateCautions || [] });
        continue;
      }
      const ready = list.filter(c => X.now >= c.capLock).sort((a, b) => a.start - b.start || rebRank(a, b));
      const wait = list.filter(c => X.now < c.capLock);
      ready.forEach((c, i) => {
        if (i >= slots) { c.tier = 'pass'; c.rebCapped = true; delete c.rule; c.reasons = [REB_CAP_WHY]; c.cautions = c.gateCautions || [] }
      });
      let left = Math.max(0, slots - ready.length);
      const groups = {};
      wait.forEach(c => (groups[c.start] || (groups[c.start] = [])).push(c));
      Object.keys(groups).map(Number).sort((a, b) => a - b).forEach(start => {
        const gs = groups[start]; /* already in rebRank order from list.sort */
        gs.forEach((c, i) => {
          if (i >= left) { c.tier = 'pass'; c.rebCapped = true; delete c.rule; c.reasons = [REB_CAP_WHY]; c.cautions = c.gateCautions || []; return }
          c.capPending = true; c.cautions = [LOCK_WHY(c.capLock), ...c.cautions];
        });
        left = Math.max(0, left - gs.length);
      });
    }
  }
  /* nba-m6-edge nightly volume controls: max 1 prop per player per night, then m6PerGame per game, then top m6Cap a night ranked by calibrated edge, locked T-15 before tip. */
  const M6_PLAYER_WHY = 'Another prop for this player has a higher calibrated edge tonight (M6 Edge allows max 1 prop per player per night).';
  const M6_CAP_WHY = n => 'Outside tonight\u2019s top ' + n + ' M6 Edge plays (ranked by calibrated edge, then Grade v2). The M6 Edge rule is capped at ' + n + ' a night.';
  const M6_GAME_WHY = n => 'Two other M6 Edge props in this game have a higher calibrated edge (M6 Edge allows max ' + n + ' props per game).';
  const m6EdgeOf = c => c.m6Edge != null ? c.m6Edge : -9;
  const m6Rank = (a, b) => m6EdgeOf(b) - m6EdgeOf(a) || (M6_GRADE_RANK[b.m6Grade] || 0) - (M6_GRADE_RANK[a.m6Grade] || 0) || a.price.p - b.price.p || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  function capM6(cs, X) {
    if (!cs.length) return;
    const done = {}, takenPid = {}, takenGame = {}, by = {}, seenM6 = new Set();
    const takeM6 = r => {
      if (!r || r.rule !== 'nba-m6-edge' || r.status === 'void' || r.m6CapOut || seenM6.has(r.id)) return;
      seenM6.add(r.id);
      const nk = nightOf(r.start);
      (done[nk] || (done[nk] = new Set())).add(r.prop ? [r.prop.pid, r.prop.mkt, r.prop.line, r.prop.side].join('|') : r.id);
      if (r.prop && r.prop.pid) (takenPid[nk] || (takenPid[nk] = new Set())).add(r.prop.pid);
      const gk = (r.prop && r.prop.gid) || (r.game && r.game.gk);
      if (gk) { const t = takenGame[nk] || (takenGame[nk] = {}); t[gk] = (t[gk] || 0) + 1 }
    };
    Object.values((X.L && X.L.plays) || {}).forEach(takeM6);
    lockLogRows(X).forEach(takeM6);
    cs.forEach(c => (by[nightOf(c.start)] || (by[nightOf(c.start)] = [])).push(c));
    const demote = (c, why) => { c.tier = 'pass'; c.m6Capped = true; delete c.rule; c.reasons = [why]; c.cautions = c.gateCautions || [] };
    const m6CandKey = c => [c.row.pid, c.row.mkt, c.row.line, c.side].join('|');
    for (const [k, list] of Object.entries(by)) {
      const logged = done[k] || new Set(), pids = new Set(takenPid[k] || []), games = { ...(takenGame[k] || {}) };
      const cap = m6Cap(list[0].start), perG = m6PerGame(list[0].start);
      const open = list.filter(c => !logged.has(m6CandKey(c))).sort(m6Rank);
      open.forEach(c => { c.capLock = gameLockOf(c) });
      const dedup = [];
      open.forEach(c => {
        if (pids.has(c.row.pid)) { demote(c, M6_PLAYER_WHY); return }
        const gk = c.row.game;
        if ((games[gk] || 0) >= perG) { demote(c, M6_GAME_WHY(perG)); return }
        pids.add(c.row.pid); games[gk] = (games[gk] || 0) + 1; dedup.push(c);
      });
      const slots = Math.max(0, cap - logged.size);
      if (slots === 0) { dedup.forEach(c => demote(c, M6_CAP_WHY(cap))); continue }
      const ready = dedup.filter(c => X.now >= c.capLock).sort((a, b) => a.start - b.start || m6Rank(a, b));
      const wait = dedup.filter(c => X.now < c.capLock);
      ready.forEach((c, i) => { if (i >= slots) demote(c, M6_CAP_WHY(cap)) });
      let left = Math.max(0, slots - Math.min(slots, ready.length));
      const groups = {};
      wait.forEach(c => (groups[c.start] || (groups[c.start] = [])).push(c));
      Object.keys(groups).map(Number).sort((a, b) => a - b).forEach(start => {
        const gs = groups[start]; /* already in m6Rank order */
        gs.forEach((c, i) => {
          if (i >= left) { demote(c, M6_CAP_WHY(cap)); return }
          c.capPending = true; c.cautions = [LOCK_WHY(c.capLock), ...c.cautions];
        });
        left = Math.max(0, left - gs.length);
      });
    }
  }
  /* nba-7preset nightly volume controls: GATES.PRESET7_MAX_PER_PLAYER per player per night, then GATES.PRESET7_NIGHTLY_CAP a night (null = no limit), locked T-15 before each tip. */
  const p7Cap = () => GATES.PRESET7_NIGHTLY_CAP == null ? Infinity : GATES.PRESET7_NIGHTLY_CAP;
  const p7Per = () => GATES.PRESET7_MAX_PER_PLAYER == null ? Infinity : GATES.PRESET7_MAX_PER_PLAYER;
  const P7_PLAYER_WHY = 'Another prop for this player ranks higher among tonight\u2019s 7 Presets plays (the rule limits plays per player per night).';
  const P7_CAP_WHY = 'Outside the 7 Presets plays the nightly cap keeps (ranked by presets matched, then agree, then grade, then edge).';
  const p7Rank = (a, b) => b.p7.n - a.p7.n || (b.p7.agree || 0) - (a.p7.agree || 0) || b.p7.pts - a.p7.pts || (b.p7.edge != null ? b.p7.edge : -9) - (a.p7.edge != null ? a.p7.edge : -9) || a.price.p - b.price.p || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  function capP7(cs, X) {
    if (!cs.length) return;
    const done = {}, takenPid = {}, by = {}, seenP7 = new Set();
    const takeP7 = r => {
      if (!r || r.rule !== 'nba-7preset' || r.status === 'void' || r.p7CapOut || seenP7.has(r.id)) return;
      seenP7.add(r.id);
      const nk = nightOf(r.start);
      (done[nk] || (done[nk] = new Set())).add(r.prop ? [r.prop.pid, r.prop.mkt, r.prop.line, r.prop.side].join('|') : r.id);
      if (r.prop && r.prop.pid) takenPid[nk] = Object.assign(takenPid[nk] || {}, { [r.prop.pid]: ((takenPid[nk] || {})[r.prop.pid] || 0) + 1 });
    };
    Object.values((X.L && X.L.plays) || {}).forEach(takeP7);
    lockLogRows(X).forEach(takeP7);
    cs.forEach(c => (by[nightOf(c.start)] || (by[nightOf(c.start)] = [])).push(c));
    const demote = (c, why) => { c.tier = 'pass'; c.p7Capped = true; delete c.rule; c.reasons = [why]; c.cautions = c.gateCautions || [] };
    const candKey = c => [c.row.pid, c.row.mkt, c.row.line, c.side].join('|');
    for (const [k, list] of Object.entries(by)) {
      const logged = done[k] || new Set(), pn = Object.assign({}, takenPid[k] || {});
      const open = list.filter(c => !logged.has(candKey(c))).sort(p7Rank);
      open.forEach(c => { c.capLock = gameLockOf(c) });
      const dedup = [];
      open.forEach(c => {
        if ((pn[c.row.pid] || 0) >= p7Per()) { demote(c, P7_PLAYER_WHY); return }
        pn[c.row.pid] = (pn[c.row.pid] || 0) + 1; dedup.push(c);
      });
      const slots = Math.max(0, p7Cap() - logged.size);
      if (slots === 0) { dedup.forEach(c => demote(c, P7_CAP_WHY)); continue }
      const ready = dedup.filter(c => X.now >= c.capLock).sort((a, b) => a.start - b.start || p7Rank(a, b));
      const wait = dedup.filter(c => X.now < c.capLock);
      ready.forEach((c, i) => { if (i >= slots) demote(c, P7_CAP_WHY) });
      let left = Math.max(0, slots - Math.min(slots, ready.length));
      const groups = {};
      wait.forEach(c => (groups[c.start] || (groups[c.start] = [])).push(c));
      Object.keys(groups).map(Number).sort((a, b) => a - b).forEach(start => {
        const gs = groups[start]; /* already in p7Rank order */
        gs.forEach((c, i) => {
          if (i >= left) { demote(c, P7_CAP_WHY); return }
          c.capPending = true; c.cautions = [LOCK_WHY(c.capLock), ...c.cautions];
        });
        left = Math.max(0, left - gs.length);
      });
    }
  }
  /* From NBA_SHARED_CAP_SINCE: one cap over nba-m6-edge and nba-7preset (see the ledger stamp in capOut). Same lock mechanics as capM6. */
  const SH_PLAYER_WHY = 'Another M6 Edge or 7 Presets prop for this player ranks higher tonight (max 1 per player a night across both rules).';
  const SH_GAME_WHY = n => 'Two other M6 Edge or 7 Presets props in this game rank higher (max ' + n + ' per game across both rules, M6 Edge first).';
  const SH_CAP_WHY = n => 'Outside tonight\u2019s ' + n + ' plays across M6 Edge and 7 Presets (one shared cap, filled game by game, M6 Edge first).';
  const shRank = (a, b) => sharedPri(a.rule) - sharedPri(b.rule) || (a.rule === 'nba-m6-edge' ? m6Rank(a, b) : p7Rank(a, b));
  function capShared(cs, X) {
    if (!cs.length) return;
    const done = {}, takenPid = {}, takenGame = {}, by = {}, seen = new Set();
    const take = r => {
      if (!r || (r.rule !== 'nba-m6-edge' && r.rule !== 'nba-7preset') || r.status === 'void' || r.m6CapOut || r.p7CapOut || seen.has(r.id) || !sharedNight(r.start)) return;
      seen.add(r.id);
      const nk = nightOf(r.start);
      (done[nk] || (done[nk] = new Set())).add(r.prop ? [r.prop.pid, r.prop.mkt, r.prop.line, r.prop.side].join('|') : r.id);
      if (r.prop && r.prop.pid) (takenPid[nk] || (takenPid[nk] = new Set())).add(r.prop.pid);
      const gk = (r.prop && r.prop.gid) || (r.game && r.game.gk);
      if (gk) { const t = takenGame[nk] || (takenGame[nk] = {}); t[gk] = (t[gk] || 0) + 1 }
    };
    Object.values((X.L && X.L.plays) || {}).forEach(take);
    lockLogRows(X).forEach(take);
    cs.forEach(c => (by[nightOf(c.start)] || (by[nightOf(c.start)] = [])).push(c));
    const demote = (c, why) => { c.tier = 'pass'; if (c.rule === 'nba-m6-edge') c.m6Capped = true; else c.p7Capped = true; delete c.rule; c.reasons = [why]; c.cautions = c.gateCautions || [] };
    const candKey = c => [c.row.pid, c.row.mkt, c.row.line, c.side].join('|');
    const perG = GATES.SHARED_PER_GAME;
    for (const [k, list] of Object.entries(by)) {
      const cap = sharedCapOf(k);
      const logged = done[k] || new Set(), pids = new Set(takenPid[k] || []), games = { ...(takenGame[k] || {}) };
      const open = list.filter(c => !logged.has(candKey(c))).sort((a, b) => a.start - b.start || shRank(a, b));
      open.forEach(c => { c.capLock = gameLockOf(c) });
      const dedup = [];
      open.forEach(c => {
        if (pids.has(c.row.pid)) { demote(c, SH_PLAYER_WHY); return }
        const gk = c.row.game;
        if ((games[gk] || 0) >= perG) { demote(c, SH_GAME_WHY(perG)); return }
        pids.add(c.row.pid); games[gk] = (games[gk] || 0) + 1; dedup.push(c);
      });
      const slots = Math.max(0, cap - logged.size);
      if (slots === 0) { dedup.forEach(c => demote(c, SH_CAP_WHY(cap))); continue }
      const ready = dedup.filter(c => X.now >= c.capLock).sort((a, b) => a.start - b.start || shRank(a, b));
      const wait = dedup.filter(c => X.now < c.capLock);
      ready.forEach((c, i) => { if (i >= slots) demote(c, SH_CAP_WHY(cap)) });
      let left = Math.max(0, slots - Math.min(slots, ready.length));
      const groups = {};
      wait.forEach(c => (groups[c.start] || (groups[c.start] = [])).push(c));
      Object.keys(groups).map(Number).sort((a, b) => a - b).forEach(start => {
        const gs = groups[start].sort(shRank);
        gs.forEach((c, i) => {
          if (i >= left) { demote(c, SH_CAP_WHY(cap)); return }
          c.capPending = true; c.cautions = [LOCK_WHY(c.capLock), ...c.cautions];
        });
        left = Math.max(0, left - gs.length);
      });
    }
  }
  /* From NBA_BEST_PRICE_SINCE the gates never lock an M6 Edge or 7 Presets play: they have no fresh Novig price. A candidate stays a Play only when the lock
     already logged it; every other one is a Pass that says what it is waiting for. */
  const BEST_WHY = 'Qualifies for M6 Edge or 7 Presets. It becomes a Play only if Novig is no more than 1 point over our fair price, after the fee, when it locks 15 minutes before tip. Best priced first, up to 2 a game and 10 a night.';
  function capBest(cs, X) {
    if (!cs.length) return;
    const logged = new Set(), key = (night, pr) => [night, pr.pid, pr.mkt, pr.line, pr.side].join('|');
    Object.values((X.L && X.L.plays) || {}).concat(lockLogRows(X)).forEach(r => { if (r && r.prop && (r.rule === 'nba-m6-edge' || r.rule === 'nba-7preset')) logged.add(key(nightOf(r.start), r.prop)) });
    cs.forEach(c => {
      if (logged.has(key(nightOf(c.start), { ...c.row, side: c.side }))) return;
      c.tier = 'pass'; if (c.rule === 'nba-m6-edge') c.m6Capped = true; else c.p7Capped = true;
      delete c.rule; c.reasons = [BEST_WHY]; c.cautions = c.gateCautions || [];
    });
  }
  /* A stored rule row re-scored from its own fields (heldBack): a price, and an NBA prop inside the early-call window. */
  function ruleHeld(p) {
    const px = (p.first && p.first.price) || {}, out = [];
    if (!RULES[p.rule] || px.p == null) out.push('rule');
    if (p.rule === 'nba-aplus') out.push('retired');
    if (p.rule === 'nba-reb-a' && p.firstSeen >= GATES.NBA_RULEC_RETIRED_SINCE) out.push('retired');   // forward-only: rows before the cut keep their record
    if (p.rule === 'nba-7preset' && !(p.firstSeen >= GATES.NBA_7PRESET_SINCE)) out.push('rule');      // forward-only: no older row carries this tag
    if (p.sport === 'nba' && hoursOut(p) != null && hoursOut(p) >= GATES.EARLY_H) out.push('early');
    if (t15Early(p)) out.push('t15');
    return out;
  }
  /* ════════ end of the Plays rules block ════════ */
  /* Every candidate with its tier, and the ones that are not 'none' ranked by worst-case edge. X.L, the Play ledger, is optional: it tells the
     nightly NBA cap how many slots are already logged. X.locks (the T-15 lock log) counts too, so a wiped ledger cannot reopen a taken slot. */
  /* Any NBA play still marked Play that has not reached T-15 of its own tip waits: shown, not logged. capNba, capReb and capM6 already stamped
     their own pending rows. This covers NBA game lines and any uncapped rule plays, which had no lock wait before NBA_T15_SINCE. */
  function nbaPending(all, X) {
    all.forEach(c => {
      if (c.sport !== 'nba' || c.tier !== 'play' || !c.start || c.capPending) return;
      const lock = c.capLock != null ? c.capLock : gameLockOf(c);
      c.capLock = lock;
      if (X.now < lock) { c.capPending = true; c.cautions = [LOCK_WHY(lock), ...(c.cautions || [])] }
    });
  }
  function build(X) {
    const all = [...propCands(X), ...nbaPropCands(X), ...gameCands(X)];
    /* contradictions: both sides of one market clearing any reference at once */
    const seen = {};
    all.forEach(c => { if (c.refs.some(r => r.p / c.price.p - 1 >= GATES.MIN_EDGE)) { const k = c.kind === 'prop' ? c.row.pid + '|' + c.row.mkt + '|' + c.row.line : c.gk + '|' + c.m; (seen[k] || (seen[k] = new Set())).add(c.side) } });
    all.forEach(c => { const k = c.kind === 'prop' ? c.row.pid + '|' + c.row.mkt + '|' + c.row.line : c.gk + '|' + c.m; c.contradicted = (seen[k] && seen[k].size > 1) || false; c.hoursOut = c.start ? (c.start - X.now) / 3600 : null; judge(c) });
    retireRuleC(all, X);                                             // Rule C retired forward-only: a gate play waits for M6 Edge or 7 Presets (applyRules), else it is a Pass
    sideLive(all, X);
    capNba(all, X);
    applyRules(all, X);                                              // Plays rules block: after the cap, which stays rule C's
    nbaPending(all, X);                                              // every remaining NBA play (game lines) waits for T-15 of its own tip
    const cand = all.filter(c => c.tier !== 'none').sort((a, b) => ((b.prio || 0) - (a.prio || 0)) || (b.worst == null ? -9 : b.worst) - (a.worst == null ? -9 : a.worst));
    cand.noneCount = all.length - cand.length;
    return { all, cand };
  }

  /* One side per market. For each prop (player, stat, line) and each game market keep the side with the better edge and drop the other, so a bet never
     shows up as both Over and Under. Candidates on the favoured side stay (the same side can be priced at a book and at an exchange). */
  function stance(list) {
    // A rule Play (Plays rules block), and a capped rule Pass (c.rebCapped / c.m6Capped, no rule tag or chip), always win their market: applyRules already kept one side per market, and its reference edge is often none or negative.
    const score = c => (c.rule && c.tier === 'play') || c.rebCapped || c.m6Capped || c.p7Capped ? Infinity : c.worst != null && c.refs.length > 1 ? c.worst : c.best != null ? c.best : -9;
    const key = c => c.kind === 'prop' ? 'p|' + c.row.pid + '|' + c.row.mkt + '|' + c.row.line : 'g|' + c.gk + '|' + c.m;
    const top = {};
    list.forEach(c => { const k = key(c), v = score(c); if (!top[k] || v > top[k].v) top[k] = { v, side: c.side } });
    return list.filter(c => top[key(c)].side === c.side);
  }

  return { GATES, US, EXCH, MKT, held, heldBack, setKalshiReads, promoted, oldGate, capOut, sideOut, capStamp, cfbNovigRebuild, nightOf, hoursOut, stance, pct, spct, sgn, imp, devig, bookP, sideP, mean, tapeIndex, refsAt, lineRefs, judge, propCands, nbaPropCands, nbaExchangeNow, gameCands, build, t15Early, gameLockOf, heldLive };
});

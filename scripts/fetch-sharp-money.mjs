#!/usr/bin/env node
/* ════════════════════════════════════════════════════════════════════════
   VAULT · SHARP MONEY WATCH  →  .claude/sharp-money/data.json

   One poll of every free, keyless source that says where informed money is
   going, for NFL, college football, NBA and college basketball. Run it every few minutes; each
   run diffs against the saved state, so line moves and new trades become
   time-stamped alerts, and every alert is graded against Pinnacle's closing
   price once its game starts.

   Sources (no ParlayAPI, no credits):
     · Pinnacle guest API   the market-making book. Main + alternate lines and
                            bet limits. A Pinnacle move is the sharpest public
                            signal there is; its alt ladder prices any number
                            a soft book is still hanging, so "behind the move"
                            EV is exact, not guessed.
     · Action Network       consensus bets % vs money %, the opening line, and
                            DraftKings / FanDuel / BetMGM / BetRivers / bet365.
     · Polymarket           public trade tape with the account on every trade.
                            Accounts are scored on their own record vs the
                            close (scripts/build_pm_wallets.py, per sport).
     · Kalshi               anonymous tape; the big tickets.
     · ESPN scoreboard      final scores for the alert record.

   What the study already showed (docs/retro/sharp-money-study.md): sharp
   Polymarket accounts beat the close, but copying them 30 min+ later does
   not. So alerts carry their age, and every alert is graded on closing line
   value (CLV) so the page can say which kinds are worth acting on.

   Usage:
     node scripts/fetch-sharp-money.mjs                # one poll
     node scripts/fetch-sharp-money.mjs --loop=120     # poll every 120 s
     node scripts/fetch-sharp-money.mjs --dir=path     # state + data folder
   ════════════════════════════════════════════════════════════════════════ */
import { readFileSync, writeFileSync, mkdirSync, existsSync, renameSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { buildPropsBoard } from './build-props-board.mjs';
import { pmPages, pmAll, pmReportDead } from './pm-data-api.mjs';
import { trackPlays, recordOf, loadLedger, overlayEspn } from './track-prop-plays.mjs';
import { makeModelProbe } from './prop-model-probe.mjs';
import { loadModelIndex, learnAbbrs, modelSideFor } from './sharp_model_side.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, '..');
const ARG = Object.fromEntries(process.argv.slice(2).map(a => { const [k, v] = a.replace(/^--/, '').split('='); return [k, v ?? true]; }));
const DIR = ARG.dir ? resolve(process.cwd(), ARG.dir) : resolve(ROOT, '.claude', 'sharp-money');
const STATE = resolve(DIR, 'state.json'), OUT = resolve(DIR, 'data.json');
const log = (...a) => console.log('[sharp]', ...a);
const UA = { 'User-Agent': 'Mozilla/5.0 (VaultFantasy sharp watch)', Accept: 'application/json' };
const PIN_KEY = 'CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R';     // Pinnacle's public web-client key
const H = 3600, DAY = 86400;
const now = () => Math.floor(Date.now() / 1000);

// Per-sport wiring and thresholds. `steam` = Pinnacle move inside ~30 min
// that fires an alert (points for spread/total, win-prob points for ML).
const SPORTS = {
  nfl: { name: 'NFL', an: 'nfl', pinSport: 15, pinLeague: 889, pm: 12185, kal: 'KXNFLGAME', nov: 'NFL', espn: 'football/nfl', ahead: 7,
         steam: { sp: 0.5, tot: 1.0, ml: 0.025 }, whale: 10000, sharpMin: 1000, sharpCard: 5000, wallets: 'pm_wallets.json', sigBig: 25000, crossAt: 25000 },
  cfb: { name: 'College Football', an: 'ncaaf', pinSport: 15, pinLeague: 880, pm: 12756, kal: 'KXNCAAFGAME', nov: 'NCAAF', espn: 'football/college-football', espnQ: '&groups=80', ahead: 5,
         steam: { sp: 1.0, tot: 1.5, ml: 0.03 }, whale: 5000, sharpMin: 1000, sharpCard: 2500, wallets: 'pm_wallets_cfb.json', sigBig: 25000, crossAt: 5000 },
  nba: { name: 'NBA', an: 'nba', pinSport: 4, pinLeague: 487, pm: 10345, kal: 'KXNBAGAME', nov: 'NBA', espn: 'basketball/nba', ahead: 3,
         steam: { sp: 1.0, tot: 1.5, ml: 0.03 }, whale: 10000, sharpMin: 1000, sharpCard: 5000, wallets: 'pm_wallets_nba.json', sigBig: 25000, crossAt: 25000 },
  // Men's college basketball (added 2026-11-12). Every threshold below is BORROWED from CFB, not measured for CBB: the CFB
  // values have no recorded fitting method to repeat. Measured CBB vs CFB Polymarket sizes (2026-11-12, games since Nov 3 vs
  // since Oct 1): median game moneyline volume $1.7k vs $28k, p90 $24k vs $670k; taker trades $50+ p99 $4.0k vs $21k. So CBB
  // markets are far thinner and these CFB lines fire rarely here (5 of 733 sampled CBB trades reach $5k). Revisit with a CBB sample.
  // ahead: 1 (today + tomorrow; not a threshold): a Thursday slate read 146 games over 3 days and added 78 s to the poll, so the
  // window is kept short to hold the run inside the workflow's time limit on a 150-game Saturday.
  cbb: { name: 'College Basketball', an: 'ncaab', anQ: '&division=D1', pinSport: 4, pinLeague: 493, pm: 10470, kal: 'KXNCAAMBGAME', nov: 'NCAAB',
         espn: 'basketball/mens-college-basketball', espnQ: '&groups=50', espnTeams: true, ahead: 1,
         steam: { sp: 1.0, tot: 1.5, ml: 0.03 }, whale: 5000, sharpMin: 1000, sharpCard: 2500, wallets: 'pm_wallets_cbb.json', sigBig: 25000, crossAt: 5000, borrowed: 'cfb', noLend: true },
};
// Sports whose signals feed Top Reads (picks, the agree ledger, data/topreads_rules.json). CBB was added after the Nov 9 rule
// freeze and is in no registered test, so its alerts show on the page but never become a Top Read.
const TOPREADS_SPORTS = new Set(['nfl', 'cfb', 'nba']);
// --sports=cbb,nba polls only those (local timing and debugging); default is every sport.
const ONLY = typeof ARG.sports === 'string' ? new Set(ARG.sports.split(',')) : null;
const WREC = {};
const WALL = {};   // every scored wallet, per sport: {w: {rec}}. Accounts page only; never feeds the sharp or dull labels.
const PROP_MIN_VOL = 300, PROP_MAX = 25;   // prop markets read per game (by Polymarket volume)
// Vault's own team ratings (scripts/build_game_model.py), NFL only. Context on the game page, never an edge.
let GM = null; try { GM = JSON.parse(readFileSync(resolve(ROOT, 'data', 'game_model.json'), 'utf8')); } catch (e) {}
function vaultModel(g) {
  const A = GM?.teams?.[g.away.abbr], Hm = GM?.teams?.[g.home.abbr]; if (!A || !Hm || g.sport !== 'nfl') return null;
  const ph = GM.base_pts + Hm.off - A.def + GM.hfa / 2, pa = GM.base_pts + A.off - Hm.def - GM.hfa / 2, mg = Hm.rate - A.rate + GM.hfa;
  const phi = z => 0.5 * (1 + Math.tanh(Math.sqrt(2 / Math.PI) * (z + 0.044715 * z ** 3)));
  const rank = Object.fromEntries(['rate', 'off', 'def'].map(k => { const xs = Object.entries(GM.teams).sort((p, q) => q[1][k] - p[1][k]).map(e => e[0]); return [k, { home: xs.indexOf(g.home.abbr) + 1, away: xs.indexOf(g.away.abbr) + 1, n: xs.length }]; }));
  return { home: { pts: +ph.toFixed(1) }, away: { pts: +pa.toFixed(1) }, margin: +mg.toFixed(1), total: +(ph + pa).toFixed(1), homeWin: +phi(mg / GM.sd_margin).toFixed(3), rank };
}
// Stored model lines, so a Pinnacle-lead read can record whether the model agreed when it was first logged.
const MODEL_BOARD = {}, MODEL_TOT = {};
for (const f of ['nfl_model', 'cfb_model']) {
  try {
    const j = JSON.parse(readFileSync(resolve(ROOT, 'data', f + '.json'), 'utf8'));
    for (const r of j.board || []) if (r.model_margin != null && !r.backfill) MODEL_BOARD[r.key] = r;
    for (const r of j.totals?.rows || []) if (r.model_total != null) MODEL_TOT[r.game_id] = r.model_total;
  } catch (e) {}
}
function modelLine(e) {
  const b = MODEL_BOARD[e.key], v = vaultModel(e);
  if (b) return { mm: b.model_margin, mt: MODEL_TOT[b.game_id] ?? v?.total ?? null };
  return v ? { mm: v.margin, mt: v.total } : null;
}
// Hourly money on each side over the last 36h (or up to kickoff), sharp vs everyone else.
function flowHours(G, start, t) {
  const t1 = Math.min(t, start), t0 = t1 - 36 * H, NB = 36, rows = {};
  const add = (x, sharp) => { if (x.ts < t0 || x.ts > t1) return; const b = Math.min(NB - 1, Math.floor((x.ts - t0) / H)), r = rows[x.m + ':' + x.side] ||= { sharp: Array(NB).fill(0), other: Array(NB).fill(0) }; r[sharp ? 'sharp' : 'other'][b] += x.usd; };
  for (const x of G.pm || []) add(x, x.cls === 'sharp');
  for (const x of G.kal || []) add(x, false);
  for (const r of Object.values(rows)) { r.sharp = r.sharp.map(Math.round); r.other = r.other.map(Math.round); }
  return Object.keys(rows).length ? { t0, t1, bins: NB, rows } : null;
}
const SOFT = { 68: 'DraftKings', 69: 'FanDuel', 75: 'BetMGM', 71: 'BetRivers', 79: 'bet365', 123: 'Caesars', 313: 'theScore Bet', 1903: 'Bally Bet', 2396: 'Fanatics' };
const AN_BOOKS = [15, 30, ...Object.keys(SOFT).map(Number)];

// ── helpers ─────────────────────────────────────────────────────────────
async function getJSON(url, headers = {}, tries = 2) {
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url, { headers: { ...UA, ...headers }, signal: AbortSignal.timeout(25000) });
      if (r.status === 429) { await new Promise(s => setTimeout(s, 1500 * (i + 1))); continue; }
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return await r.json();
    } catch (e) {
      if (i === tries - 1) throw new Error(e.message + ' ' + url.slice(0, 90));
      await new Promise(s => setTimeout(s, 1500 * (i + 1)));   // Pinnacle now and then 403s a cloud IP for a few seconds
    }
  }
}
async function pool(items, n, fn) {
  const out = new Array(items.length); let i = 0;
  await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => {
    while (i < items.length) { const k = i++; try { out[k] = await fn(items[k], k); } catch (e) { out[k] = null; } }
  }));
  return out;
}
const imp = a => a == null ? null : a < 0 ? -a / (-a + 100) : 100 / (a + 100);     // American → implied
const payout = a => a < 0 ? 100 / -a : a / 100;                                    // profit per 1 staked
// Power de-vig (x^k + y^k = 1): keeps the favorite-longshot bias out of the
// fair price, so a +900 dog isn't read as +700 fair.
const devig = (a, b) => {
  const x = imp(a), y = imp(b); if (!x || !y) return null;
  let lo = 0.5, hi = 3;
  for (let i = 0; i < 40; i++) { const k = (lo + hi) / 2; (x ** k + y ** k > 1) ? lo = k : hi = k; }
  return x ** ((lo + hi) / 2);
};
const r3 = x => x == null ? null : Math.round(x * 1000) / 1000;
const ymdET = ts => new Date((ts - 4 * H) * 1000).toISOString().slice(0, 10).replace(/-/g, '');

// ── team-name matching across sources ───────────────────────────────────
const EXP = { st: 'state', 'st.': 'state', n: 'north', s: 'south', e: 'east', w: 'west', so: 'south', no: 'north', intl: 'international', mich: 'michigan', fla: 'florida', ga: 'georgia', ky: 'kentucky', tenn: 'tennessee', miss: 'mississippi', la: 'louisiana', wash: 'washington', ark: 'arkansas', ill: 'illinois', ind: 'indiana', okla: 'oklahoma', ala: 'alabama', car: 'carolina', cent: 'central', conn: 'connecticut', mass: 'massachusetts', ariz: 'arizona', colo: 'colorado', univ: '', u: '' };
const toks = s => String(s || '').toLowerCase().replace(/\(([^)]*)\)/g, ' $1 ').replace(/&/g, ' and ').replace(/[^a-z0-9. ]/g, ' ')
  .split(/\s+/).map(t => t.replace(/\.$/, '')).map(t => EXP[t] ?? t).filter(Boolean);
function teamAliases(t) { return [t.full_name, t.display_name, t.location, t.short_name, t.abbr].filter(Boolean).map(toks); }
function sim(name, team) {
  const nt = toks(name); if (!nt.length) return 0;
  let best = 0;
  for (const al of team._al) {
    if (!al.length) continue;
    if (al.join(' ') === nt.join(' ')) return 1;
    const hit = nt.filter(x => al.includes(x)).length;
    best = Math.max(best, hit / Math.max(nt.length, al.length === 1 ? nt.length : Math.min(al.length, nt.length + 1)));
  }
  return best;
}
// Find the master game for a pair of names + a start time. Order-free.
function matchGame(games, n1, n2, ts) {
  let best = null, bs = 0;
  for (const g of games) {
    if (ts && Math.abs(g.start - ts) > 30 * H) continue;
    const a = sim(n1, g._away) + sim(n2, g._home), b = sim(n1, g._home) + sim(n2, g._away);
    const s = Math.max(a, b);
    const minPart = a >= b ? Math.min(sim(n1, g._away), sim(n2, g._home)) : Math.min(sim(n1, g._home), sim(n2, g._away));
    if (minPart >= 0.5 && s > bs) { bs = s; best = { g, flip: b > a }; }
  }
  return best;
}
const teamSide = (g, name) => sim(name, g._home) >= sim(name, g._away) ? 'home' : 'away';

// ── state ───────────────────────────────────────────────────────────────
function loadState() { try { return JSON.parse(readFileSync(STATE, 'utf8')); } catch (e) { return { games: {}, alerts: [], cursors: {} }; } }
function saveState(S) { const tmp = STATE + '.tmp'; writeFileSync(tmp, JSON.stringify(S)); renameSync(tmp, STATE); }
function loadWallets(file) {
  try {
    const j = JSON.parse(readFileSync(resolve(ROOT, 'data', file), 'utf8'));
    const rec = {};
    const sport = (/_(cfb|nba|cbb)\.json$/.exec(file) || [, 'nfl'])[1];
    for (const w of [...(j.sharp || []), ...(j.dull || [])]) {
      const pub = j.stats?.[w];
      if (pub && pub.n != null) { rec[w] = { n: pub.n, games: pub.games ?? pub.n, trades: pub.trades ?? null, clv: r3(pub.clv), t: pub.t, sport }; continue; }
      const a = j.wallets?.[w]; if (!a) continue;
      const [n, s, ss, gms] = a, m = s / n, sd = Math.sqrt(Math.max(ss / n - m * m, 0));
      rec[w] = { n, games: gms, clv: r3(m), t: sd ? +(m / (sd / Math.sqrt(n))).toFixed(1) : 0, sport };
    }
    const all = {};
    for (const [w, a] of Object.entries(j.wallets || {})) {
      const pub = j.stats?.[w];
      const [n, s, ss, gms] = a, m = s / n, sd = Math.sqrt(Math.max(ss / n - m * m, 0));
      all[w] = { rec: pub && pub.n != null ? { n: pub.n, games: pub.games ?? pub.n, trades: pub.trades ?? null, clv: r3(pub.clv), t: pub.t, sport }
        : { n, games: gms, clv: r3(m), t: sd ? +(m / (sd / Math.sqrt(n))).toFixed(1) : 0, sport } };
    }
    return { sharp: new Set(j.sharp || []), dull: new Set(j.dull || []), rec, all, n: Object.keys(j.wallets || {}).length, generated: j.generated };
  } catch (e) { return { sharp: new Set(), dull: new Set(), rec: {}, all: {}, n: 0, generated: null }; }
}

// Action Network sometimes hands one book (BetMGM, mostly) a different period's total, spread or moneyline, or a stale opener far off the live market.
// Drop any soft book line that disagrees sharply with consensus or sits far outside a tight cluster of other US books so it never creates fake +EV.
function dropBadBookLines(books) {
  const ref = books[15] || books[30];
  if (!ref) return;
  const refP = ref.ml ? devig(ref.ml.home, ref.ml.away) : null;
  const softMl = [];
  for (const [bid, b] of Object.entries(books)) {
    if (bid === '15' || bid === '30' || !b?.ml) continue;
    const p = devig(b.ml.home, b.ml.away);
    if (p != null) softMl.push([bid, p]);
  }
  for (const [bid, b] of Object.entries(books)) {
    if (bid === '15' || bid === '30') continue;
    if (b.tot && ref.tot && Math.abs(b.tot.line - ref.tot.line) > 0.15 * ref.tot.line) delete b.tot;
    if (b.sp && ref.sp && Math.abs(b.sp.line - ref.sp.line) > 10) delete b.sp;
    if (b.ml) {
      const p = devig(b.ml.home, b.ml.away);
      if (p == null) { delete b.ml; continue; }
      if (refP != null && Math.abs(p - refP) > 0.08) { delete b.ml; continue; }
      const others = softMl.filter(([id]) => id !== bid).map(([, v]) => v).sort((x, y) => x - y);
      if (others.length >= 3) {
        const span = others[others.length - 1] - others[0];
        const med = others[Math.floor(others.length / 2)];
        if (span <= 0.035 && Math.abs(p - med) > 0.04) delete b.ml;
      }
    }
  }
}

// ── 1. Action Network: master game list, splits, open line, soft books ──
async function actionGames(sk, cfg) {
  const t = now(), dates = [];
  for (let d = 0; d <= cfg.ahead; d++) dates.push(ymdET(t + d * DAY));
  const pages = await pool(dates, 4, d => getJSON(`https://api.actionnetwork.com/web/v2/scoreboard/${cfg.an}?bookIds=${AN_BOOKS.join(',')}&date=${d}&periods=event${cfg.anQ || ''}`));
  const out = [], seen = new Set();
  for (const p of pages) for (const g of (p?.games || [])) {
    if (seen.has(g.id)) continue; seen.add(g.id);
    const T = Object.fromEntries((g.teams || []).map(x => [x.id, x]));
    const away = T[g.away_team_id], home = T[g.home_team_id]; if (!away || !home) continue;
    const start = Math.floor(Date.parse(g.start_time) / 1000);
    if (start < t - 5 * H || start > t + (cfg.ahead + 1) * DAY) continue;
    const books = {};
    for (const [bid, m] of Object.entries(g.markets || {})) {
      const ev = m.event || {}, b = {};
      const pick = (arr, side) => (arr || []).find(o => o.side === side);
      const mh = pick(ev.moneyline, 'home'), ma = pick(ev.moneyline, 'away');
      if (mh && ma) b.ml = { home: mh.odds, away: ma.odds, bi: { home: mh.bet_info, away: ma.bet_info } };
      const sh = pick(ev.spread, 'home'), sa = pick(ev.spread, 'away');
      if (sh && sa) b.sp = { line: sh.value, home: sh.odds, away: sa.odds, bi: { home: sh.bet_info, away: sa.bet_info } };
      const to = pick(ev.total, 'over'), tu = pick(ev.total, 'under');
      if (to && tu) b.tot = { line: to.value, over: to.odds, under: tu.odds, bi: { over: to.bet_info, under: tu.bet_info } };
      books[bid] = b;
    }
    dropBadBookLines(books);
    const pct = bi => bi?.tickets?.percent ? { t: bi.tickets.percent, m: bi.money?.percent ?? null } : null;
    const c = books[15] || {};
    const splits = {
      ml: c.ml && pct(c.ml.bi.home) ? { home: pct(c.ml.bi.home), away: pct(c.ml.bi.away) } : null,
      sp: c.sp && pct(c.sp.bi.home) ? { home: pct(c.sp.bi.home), away: pct(c.sp.bi.away) } : null,
      tot: c.tot && pct(c.tot.bi.over) ? { over: pct(c.tot.bi.over), under: pct(c.tot.bi.under) } : null,
    };
    const strip = b => b ? { ml: b.ml ? { home: b.ml.home, away: b.ml.away } : null, sp: b.sp ? { line: b.sp.line, home: b.sp.home, away: b.sp.away } : null, tot: b.tot ? { line: b.tot.line, over: b.tot.over, under: b.tot.under } : null } : null;
    const tm = x => ({ name: x.full_name, short: x.display_name, abbr: x.abbr, color: x.primary_color ? '#' + x.primary_color : null });
    const game = {
      key: `${sk}:${g.id}`, sport: sk, anId: g.id, start, status: g.status,
      away: tm(away), home: tm(home), bets: g.num_bets || null,
      splits, open: strip(books[30]), consensus: strip(books[15]),
      soft: Object.fromEntries(Object.entries(SOFT).map(([id, nm]) => [nm, strip(books[id])]).filter(([, v]) => v && (v.ml || v.sp || v.tot))),
      _away: { _al: teamAliases(away) }, _home: { _al: teamAliases(home) },
    };
    out.push(game);
  }
  return out;
}

// ── 2. Pinnacle: main lines, alt ladders, limits ────────────────────────
async function pinnacle(cfg, games) {
  const hdr = { 'X-API-Key': PIN_KEY, Referer: 'https://www.pinnacle.com/', Origin: 'https://www.pinnacle.com' };
  const [mus, mk] = await Promise.all([
    getJSON(`https://guest.api.arcadia.pinnacle.com/0.1/sports/${cfg.pinSport}/matchups`, hdr, 4),
    getJSON(`https://guest.api.arcadia.pinnacle.com/0.1/leagues/${cfg.pinLeague}/markets/straight`, hdr, 4),
  ]);
  const byId = {};
  for (const m of mus) {
    if (m.type !== 'matchup' || m.parentId || m.league?.id !== cfg.pinLeague || (m.units && m.units !== 'Regular')) continue;
    const h = m.participants.find(p => p.alignment === 'home'), a = m.participants.find(p => p.alignment === 'away');
    if (!h || !a) continue;
    const hit = matchGame(games, a.name, h.name, Date.parse(m.startTime) / 1000);
    if (hit) byId[m.id] = { g: hit.g, flip: hit.flip };
  }
  const res = new Map();
  for (const x of mk) {
    const hit = byId[x.matchupId]; if (!hit || x.period !== 0 || x.status && x.status !== 'open') continue;
    const P = res.get(hit.g) || { spL: {}, totL: {}, lim: {} }; res.set(hit.g, P);
    const pr = d => x.prices.find(p => p.designation === d);
    const lim = x.limits?.[0]?.amount ?? null;
    const H_ = hit.flip ? 'away' : 'home', A_ = hit.flip ? 'home' : 'away';     // Pinnacle side → Vault side
    if (x.type === 'moneyline') { P.ml = { home: pr(H_)?.price, away: pr(A_)?.price }; P.lim.ml = lim; }
    else if (x.type === 'spread') {
      const h = pr(H_), a = pr(A_); if (!h || !a) continue;
      P.spL[h.points] = [h.price, a.price];
      if (!x.isAlternate) { P.sp = { line: h.points, home: h.price, away: a.price }; P.lim.sp = lim; }
    } else if (x.type === 'total') {
      const o = pr('over'), u = pr('under'); if (!o || !u) continue;
      P.totL[o.points] = [o.price, u.price];
      if (!x.isAlternate) { P.tot = { line: o.points, over: o.price, under: u.price }; P.lim.tot = lim; }
    }
  }
  return res;
}
// Fair (no-vig) prob of a side at a given number, from Pinnacle's ladder.
// Spread `line` is the HOME handicap; side 'home'|'away'. Totals: 'over'|'under'.
function pinFair(P, mkt, side, line) {
  if (!P) return null;
  if (mkt === 'ml') { const h = P.ml && devig(P.ml.home, P.ml.away); return h == null ? null : side === 'home' ? h : 1 - h; }
  const L = mkt === 'sp' ? P.spL : P.totL, row = L?.[line];
  if (!row) return null;
  const f = devig(row[0], row[1]); if (f == null) return null;
  return (side === 'home' || side === 'over') ? f : 1 - f;
}

// ── 2b. Polymarket: every sharp account's own activity ──────────────────
// The per-market tape only sees taker fills on markets we matched to a game, so
// a sharp account working a resting limit order, or betting a market we did not
// match, never shows up. Reading each sharp wallet's own activity closes that,
// and feeds the Sharp Accounts page (recent buys + current holdings).
// ── per-account settled-market ledger ──────────────────────────────────
// Polymarket's activity feed stops at ~5,500 rows per query, which for a busy account is
// about four days. So history is walked in windows (`end=` is a real upper bound), kept as
// per-market cash flow in state, and extended a window at a time on every refresh. Nothing
// already counted is dropped until it is 150 days old.
const SPORTY = /^(nfl|cfb|nba|cbb|ncaaf|mlb|nhl|wnba)-/;
const LED_KEEP = 150 * DAY, LED_PAGE = 500, LED_PAGES = 11;
const actId = x => `${(x.transactionHash || '').slice(0, 14)}:${String(x.asset || x.conditionId || '').slice(-8)}:${x.type}:${x.size ?? x.usdcSize}`;
function ledAdd(L, x) {
  if (x.type !== 'TRADE' && x.type !== 'REDEEM' && x.type !== 'MERGE' && x.type !== 'SPLIT') return;
  const c = L.m[x.conditionId] ||= [x.timestamp, x.timestamp, 0, 0, 0, SPORTY.test(x.slug || '') ? 1 : 0];
  c[0] = Math.min(c[0], x.timestamp); c[1] = Math.max(c[1], x.timestamp);
  const u = +x.usdcSize || 0;
  // MERGE hands back $1 per YES+NO pair and SPLIT spends it. A wallet that buys both sides and merges (a market maker) looks like it lost the whole stake if MERGE is ignored.
  if (x.type === 'REDEEM' || x.type === 'MERGE') c[4] += u; else if (x.type === 'SPLIT') c[4] -= u; else if (x.side === 'BUY') c[2] += u; else c[3] += u;
}
// Fold a walk's rows into the ledger. `dir` is 'new' (newer than hi) or 'old' (older than lo); a row at exactly the edge timestamp counts only if not seen.
function ledIngest(L, rows, dir) {
  const edge = new Set(dir === 'new' ? L.edgeHi : L.edgeLo), at = dir === 'new' ? L.hi : L.lo;
  const fresh = L.hi == null ? rows : rows.filter(x => dir === 'new' ? (x.timestamp > at || (x.timestamp === at && !edge.has(actId(x)))) : (x.timestamp < at || (x.timestamp === at && !edge.has(actId(x)))));
  for (const x of fresh) ledAdd(L, x);
  if (!fresh.length) return 0;
  let mx = -Infinity, mn = Infinity; for (const x of fresh) { if (x.timestamp > mx) mx = x.timestamp; if (x.timestamp < mn) mn = x.timestamp; }
  if (L.hi == null || mx > L.hi) { L.edgeHi = fresh.filter(x => x.timestamp === mx).map(actId); L.hi = mx; } else if (mx === L.hi) L.edgeHi = [...new Set([...L.edgeHi, ...fresh.filter(x => x.timestamp === mx).map(actId)])];
  if (L.lo == null || mn < L.lo) { L.edgeLo = fresh.filter(x => x.timestamp === mn).map(actId); L.lo = mn; } else if (mn === L.lo) L.edgeLo = [...new Set([...L.edgeLo, ...fresh.filter(x => x.timestamp === mn).map(actId)])];
  return fresh.length;
}
// Walk newest-first from `from` down to `stop`, at most maxWin windows of 5,500 rows (the v2 cursor has no offset cap, so a window is only a budget). Returns rows (deduped), whether it reached `stop`, and whether the account has nothing older.
async function actWalk(w, from, stop, maxWin) {
  const rows = [], seen = new Set(); let reached = false, exhausted = false;
  for await (const { rows: r, more } of pmPages(getJSON, '/activity', { user: w, limit: LED_PAGE, end: from, sort_by: 'TIMESTAMP', sort_direction: 'DESC' }, LED_PAGES * maxWin)) {
    for (const x of r) { const id = x.timestamp + '|' + actId(x); if (!seen.has(id)) { seen.add(id); rows.push(x); } }
    if (r.length && r[r.length - 1].timestamp <= stop) reached = true;
    if (!more || !r.length) { exhausted = true; break; }
    if (reached) break;
  }
  return { rows, reached, exhausted };
}
let WT = [];                                                  // new sharp-wallet trades this poll
async function walletPoll(S, wallets) {
  const t = now(); S.acct ||= {}; WT = [];
  await pool(wallets, 6, async w => {
    const A = S.acct[w] ||= { cur: 0, who: null, trades: [], pos: [] };
    const cur = A.cur || t - 3 * DAY;
    let newest = cur; const rows = [];
    for await (const { rows: r, more } of pmPages(getJSON, '/activity', { user: w, type: 'TRADE', limit: 100, sort_by: 'TIMESTAMP', sort_direction: 'DESC' }, 6)) {
      if (!r.length) break;
      let old = false;
      for (const x of r) { if (x.timestamp <= cur) { old = true; continue; } rows.push(x); newest = Math.max(newest, x.timestamp); }
      if (old || !more) break;
    }
    A.cur = newest;
    for (const x of rows) {
      A.who = x.pseudonym || x.name || A.who;
      const usd = x.usdcSize != null ? +x.usdcSize : x.price * x.size; if (usd < 25) continue;
      const tr = { ts: x.timestamp, side: x.side, usd: Math.round(usd), px: r3(x.price), title: x.title, slug: x.slug, ev: x.eventSlug, out: x.outcome, oi: x.outcomeIndex, cid: x.conditionId, size: x.size,
        id: x.transactionHash?.slice(0, 18) + ':' + x.outcomeIndex + ':' + Math.round(x.size) };
      A.trades.push(tr); WT.push({ ...tr, w });
    }
    A.trades = A.trades.filter(x => x.ts > t - 7 * DAY).sort((a, b) => b.ts - a.ts).slice(0, 200);
    // Holdings: only for accounts that traded in the last 3 days.
    if (A.trades[0] && A.trades[0].ts > t - 3 * DAY) {
      const ps = await pmAll(getJSON, '/positions', { user: w, filter_type: 'TOKENS', filter_amount: 1, limit: 40, sort_by: 'CURRENT_VALUE', sort_direction: 'DESC' });
      if (Array.isArray(ps)) A.pos = ps.filter(x => x.currentValue >= 100 && !x.redeemable).slice(0, 15)
        .map(x => ({ title: x.title, slug: x.slug, ev: x.eventSlug, out: x.outcome, size: Math.round(x.size), avg: r3(x.avgPrice), cur: r3(x.curPrice), val: Math.round(x.currentValue), cost: Math.round(x.initialValue), pnl: Math.round(x.cashPnl), end: x.endDate }));
    } else A.pos = [];
    // Results per account (refreshed every 6h, active accounts only). Polymarket's
    // closed-positions list leaves out losing bets nobody redeemed, which makes every
    // account look like a 90% winner, so this is rebuilt from the account's own
    // cash flow instead: per market, sells + redemptions - buys + what it still holds.
    // Markets still in play are skipped; only markets we saw from their first trade count.
    if (A.trades[0] && A.trades[0].ts > t - 7 * DAY && (!A.stats || !A.stats.hist || ARG.backfill || t - A.stats.ts > 6 * H)) {
      let L = A.led;
      if (!L || L.hi == null) {                                   // built whole, then stored, so a failed walk never leaves a half ledger to double count
        L = { m: {}, lo: null, hi: null, edgeHi: [], edgeLo: [], done: false };
        const r = await actWalk(w, t, t - LED_KEEP, ARG.backfill ? 40 : 1);
        ledIngest(L, r.rows, 'new'); L.done = r.exhausted; A.led = L;
      } else {
        const f = await actWalk(w, t, L.hi, 6);
        if (!f.reached && !f.exhausted) { A.led = null; return; }      // a gap we cannot close: start the ledger over next refresh rather than count half a market
        ledIngest(L, f.rows, 'new');
        if (!L.done && L.lo > t - LED_KEEP) {
          const o = await actWalk(w, L.lo, t - LED_KEEP, ARG.backfill ? 40 : 1);
          ledIngest(L, o.rows, 'old'); if (o.exhausted) L.done = true;
        }
      }
      for (const [id, c] of Object.entries(L.m)) if (c[1] < t - LED_KEEP) delete L.m[id];
      // v1 listed open and redeemable positions together; v2 splits them by status, and an unredeemed winner still holds its value.
      const hp = [];
      for (const status of ['OPEN', 'REDEEMABLE']) hp.push(...await pmAll(getJSON, '/positions', { user: w, status, filter_type: 'TOKENS', filter_amount: 1, limit: 500, sort_by: 'CURRENT_VALUE', sort_direction: 'DESC' }));
      const held = {}, live = new Set();
      for (const x of Array.isArray(hp) ? hp : []) { held[x.conditionId] = (held[x.conditionId] || 0) + x.currentValue; if (x.curPrice > 0.03 && x.curPrice < 0.97) live.add(x.conditionId); }
      const t0 = L.done ? 0 : L.lo, C = {};
      for (const [id, m] of Object.entries(L.m)) C[id] = { buy: m[2], sell: m[3], cash: m[3] + m[4] - m[2], first: m[0], sp: !!m[5] };
      const agg = xs => { let n = 0, wn = 0, buy = 0, sell = 0, pnl = 0; for (const [, c] of xs) { n++; buy += c.buy; sell += c.sell; pnl += c.pnl; if (c.pnl > 0) wn++; } return n >= 5 && buy > 0 ? { n, win: r3(wn / n), roi: r3(pnl / buy), pnl: Math.round(pnl), vol: Math.round(buy), flip: r3(sell / buy) } : null; };
      const done = Object.entries(C).filter(([id, c]) => !live.has(id) && c.first > t0 + DAY && c.buy > 0).map(([id, c]) => [id, { ...c, pnl: c.cash + (held[id] || 0) }]);
      // per-market stake and result, newest first, so the Accounts page can ask "do their bigger-than-usual bets win more?" ([first trade ts, total bought $, P&L $])
      const hist = done.filter(([, c]) => c.sp).sort((a, b) => b[1].first - a[1].first).slice(0, 400).map(([, c]) => [c.first, Math.round(c.buy), Math.round(c.pnl)]);
      A.stats = { ts: t, days: Math.round((t - (L.lo || t)) / DAY), capped: !L.done, all: agg(done), sp: agg(done.filter(([, c]) => c.sp)), hist };
    }
  });
  for (const [w, A] of Object.entries(S.acct)) if (!A.trades.length && !A.pos.length && A.cur < t - 14 * DAY) delete S.acct[w];
}

// ── 3. Polymarket: tape by account ──────────────────────────────────────
async function polymarket(sk, cfg, games, S, W) {
  const evs = await getJSON(`https://gamma-api.polymarket.com/events?series_id=${cfg.pm}&closed=false&limit=300`);
  const t = now(), out = new Map();
  const todo = [];
  for (const ev of evs || []) {
    const st = Date.parse(ev.startTime || ev.endDate) / 1000;
    if (!st || st < t - 5 * H || st > t + (cfg.ahead + 1) * DAY) continue;
    const vs = String(ev.title || '').split(/\s+vs\.?\s+/i); if (vs.length !== 2) continue;
    const hit = matchGame(games, vs[0], vs[1], st); if (!hit) continue;
    const mk = { ml: null, sp: null, tot: null }, x = { t, sp: [], tot: [] };
    for (const m of ev.markets || []) {
      const ty = m.sportsMarketType, v = +m.volumeNum || 0, outs = JSON.parse(m.outcomes || '[]'), px = JSON.parse(m.outcomePrices || '[]').map(Number);
      const k = ty === 'moneyline' ? 'ml' : ty === 'spreads' ? 'sp' : ty === 'totals' ? 'tot' : null;
      if (!k || outs.length !== 2) continue;
      if (!mk[k] || v > mk[k].vol) mk[k] = { cid: m.conditionId, outs, px, vol: v, line: m.line != null ? +m.line : null };
      // Every spread and total line with its order-book quote, for the gate's second price (sharp-money/v2/gates.js lineRefs).
      // bestBid / bestAsk are the first outcome's; turned into the home side (spreads) or the over (totals).
      const bb = +m.bestBid, ba = +m.bestAsk;
      if (k !== 'ml' && m.line != null && bb > 0 && ba > 0 && ba < 1 && m.acceptingOrders !== false && !m.closed) {
        const liq = Math.round(+m.liquidityNum || 0);
        if (k === 'tot') x.tot.push([+m.line, r3(bb), r3(ba), liq]);
        else if (teamSide(hit.g, outs[0]) === 'home') x.sp.push([+m.line, r3(bb), r3(ba), liq]);   // first outcome is home at m.line
        else x.sp.push([-m.line, r3(1 - ba), r3(1 - bb), liq]);                                     // first outcome is away: home is at -line
      }
    }
    out.set(hit.g, { slug: ev.slug, vol: Math.round(+ev.volume || 0), vol24: Math.round(+ev.volume24hr || 0), mk, x });
    for (const [k, m] of Object.entries(mk)) if (m && m.vol >= 500) todo.push([hit.g, k, m]);
  }
  // Pull each market's trades newer than the cursor (first run: 24h back).
  await pool(todo, 6, async ([g, k, m]) => {
    const cur = S.cursors['pm:' + m.cid] || t - DAY;
    let newest = cur; const rows = [];
    for await (const { rows: r, more } of pmPages(getJSON, '/trades', { condition: m.cid, taker_only: true, limit: 500 }, 10)) {
      if (!r.length) break;
      let old = false;
      for (const x of r) { if (x.timestamp <= cur) { old = true; continue; } rows.push(x); newest = Math.max(newest, x.timestamp); }
      if (old || !more) break;
    }
    S.cursors['pm:' + m.cid] = newest;
    const G = S.games[g.key] ||= {};
    const tape = G.pm ||= [];
    for (const x of rows) {
      const usd = x.price * x.size; if (usd < 50) continue;
      // Which Vault side the taker backed: BUY outcome i, or SELL = the other outcome.
      const oi = x.side === 'BUY' ? x.outcomeIndex : 1 - x.outcomeIndex;
      let side;
      if (k === 'tot') side = oi === 0 ? 'over' : 'under';
      else side = teamSide(g, m.outs[oi]);
      const px = x.side === 'BUY' ? x.price : 1 - x.price;                  // price paid for that side
      const cls = W.sharp.has(x.proxyWallet) ? 'sharp' : W.dull.has(x.proxyWallet) ? 'dull' : null;
      tape.push({ ts: x.timestamp, m: k, side, usd: Math.round(usd), px: r3(px), line: m.line, w: x.proxyWallet, who: x.pseudonym || x.name || null, cls, id: x.transactionHash?.slice(0, 18) + ':' + x.outcomeIndex + ':' + Math.round(x.size) });
    }
  });
  // Sharp accounts' own trades on these markets (resting-order fills the taker
  // tape never shows). Same row shape + id as above, so a trade seen both ways
  // is counted once; `late` makes the alert pass look at it even though it may
  // be older than the tape's newest row.
  const byCid = new Map();
  for (const [g, o] of out) for (const [k, m] of Object.entries(o.mk)) if (m) byCid.set(m.cid, [g, k, m]);
  for (const x of WT) {
    const hit = byCid.get(x.cid); if (!hit || !W.sharp.has(x.w)) continue;
    const [g, k, m] = hit, G = S.games[g.key] ||= {}, tape = G.pm ||= [];
    if (tape.some(y => y.id === x.id)) continue;
    const oi = x.side === 'BUY' ? x.oi : 1 - x.oi;
    const side = k === 'tot' ? (oi === 0 ? 'over' : 'under') : teamSide(g, m.outs[oi]);
    const px = x.side === 'BUY' ? x.px : 1 - x.px;
    tape.push({ ts: x.ts, m: k, side, usd: x.usd, px: r3(px), line: m.line, w: x.w, who: S.acct?.[x.w]?.who || null, cls: 'sharp', id: x.id, late: 1 });
  }
  // Player props. The series listing above already carries each game's separate
  // "<game slug>-player-props" event, so this costs no extra listing call: only the
  // busiest prop markets (games within 2 days) get their taker tape read, incrementally,
  // and the money per side is accumulated in state (G.props[cid]) with the sharp share.
  const bySlug = new Map([...out].map(([g, o]) => [o.slug, g]));
  const ptodo = [];
  for (const ev of evs || []) {
    if (!/-player-props$/.test(ev.slug || '')) continue;
    const g = bySlug.get(ev.slug.replace(/-player-props$/, '')); if (!g || g.start > t + 2 * DAY || g.start < t - 5 * H) continue;
    const G = S.games[g.key] ||= {}, P = G.props ||= {};
    const ms = (ev.markets || []).filter(m => +m.volumeNum >= PROP_MIN_VOL && !m.closed).sort((a, b) => +b.volumeNum - +a.volumeNum).slice(0, PROP_MAX);
    for (const m of ms) {
      const mt = /^([^:]+): (.+)$/.exec(m.question || ''); if (!mt) continue;
      const r = P[m.conditionId] ||= { player: mt[1], stat: mt[2].replace(/ O\/U [\d.]+$/, ''), line: m.line != null ? +m.line : null, usd: [0, 0], sharp: [0, 0], n: 0, cur: 0 };
      r.outs = JSON.parse(m.outcomes || '[]'); r.px = JSON.parse(m.outcomePrices || '[]').map(Number); r.vol = Math.round(+m.volumeNum);
      if (g.start > t) ptodo.push([m.conditionId, r]);
    }
  }
  await pool(ptodo, 6, async ([cid, r]) => {
    let newest = r.cur;
    try { for await (const { rows, more } of pmPages(getJSON, '/trades', { condition: cid, taker_only: true, limit: 500 }, 3)) {
      if (!rows.length) break;
      let old = false;
      for (const x of rows) {
        if (x.timestamp <= r.cur) { old = true; continue; }
        const usd = x.price * x.size; newest = Math.max(newest, x.timestamp); if (usd < 5) continue;
        const oi = x.side === 'BUY' ? x.outcomeIndex : 1 - x.outcomeIndex;
        r.usd[oi] += usd; r.ct = (r.ct || 0) + x.size; r.n++; if (W.sharp.has(x.proxyWallet)) r.sharp[oi] += usd;
      }
      if (old || !more) break;
    } } catch (e) { /* counted in PM_FAIL */ }
    r.cur = newest; r.usd = r.usd.map(Math.round); r.sharp = r.sharp.map(Math.round); if (r.ct) r.ct = Math.round(r.ct);
  });
  return out;
}

// ── 4b. Kalshi player props: a snapshot of every open prop ladder ────────
// Each Kalshi prop market is one rung ("Bijan Robinson: 90+ rushing yards"). Its event
// ticker carries the same game suffix as the winner market (KXNFLRSHYDS-26OCT05ATLNO vs
// KXNFLGAME-26OCT05ATLNO), so the join is exact. Volume is contracts ($1 at stake each,
// both sides together). Kalshi trades are anonymous, so there is no sharp read here.
const KPROPS = {
  nfl: ['KXNFLTD', 'KXNFLRSHYDS', 'KXNFLRECYDS', 'KXNFLREC', 'KXNFLPASSYDS', 'KXNFLPASSTDS', 'KXNFLRRYDS', 'KXNFLRSHATT', 'KXNFLPASSATT', 'KXNFLPASSCOMP', 'KXNFLPASSINT'],
  nba: ['KXNBAPTS', 'KXNBAREB', 'KXNBAAST', 'KXNBA3PT', 'KXNBAPRA'],
};
async function kalshiProps(sk, games, K) {
  const out = new Map(), bySfx = new Map();
  for (const g of games) { const tk = K.get(g)?.ticker; if (tk) bySfx.set(tk.split('-').slice(1).join('-'), g); }
  if (!bySfx.size || !KPROPS[sk]) return out;
  const B = 'https://api.elections.kalshi.com/trade-api/v2';
  await pool(KPROPS[sk], 4, async series => {
    let cursor = '';
    for (let p = 0; p < 4; p++) {
      const r = await getJSON(`${B}/markets?series_ticker=${series}&status=open&limit=1000${cursor ? '&cursor=' + cursor : ''}`).catch(() => null);
      for (const m of r?.markets || []) {
        const g = bySfx.get(m.event_ticker.split('-').slice(1).join('-')); if (!g) continue;
        const mt = /^([^:]+): (\d+)\+ (.+)$/.exec(m.title || ''); if (!mt) continue;
        const vol = +m.volume_fp || 0; if (vol < 100) continue;
        const bid = +m.yes_bid_dollars || 0, ask = +m.yes_ask_dollars || 0, px = bid && ask && ask - bid <= 0.2 ? (bid + ask) / 2 : +m.last_price_dollars || null;
        const key = mt[1] + '|' + mt[3], arr = out.get(g) || out.set(g, {}).get(g);
        const x = arr[key] ||= { player: mt[1], stat: mt[3], ct: 0, vol24: 0, rungs: 0, top: null };
        x.ct += vol; x.vol24 += +m.volume_24h_fp || 0; x.rungs++;
        if (!x.top || vol > x.top.vol) x.top = { k: +mt[2], vol, px: px != null ? +px.toFixed(3) : null };
      }
      cursor = r?.cursor; if (!cursor || !(r?.markets || []).length) break;
    }
  });
  for (const [g, o] of out) out.set(g, Object.values(o).map(x => ({ ...x, ct: Math.round(x.ct), vol24: Math.round(x.vol24) })).sort((a, b) => b.ct - a.ct).slice(0, 40));
  return out;
}

// ── 4. Kalshi: big tickets on the winner market ─────────────────────────
async function kalshi(sk, cfg, games, S) {
  const K = 'https://api.elections.kalshi.com/trade-api/v2';
  let evs = [], cursor = '';
  for (let p = 0; p < 5; p++) {
    const r = await getJSON(`${K}/events?series_ticker=${cfg.kal}&status=open&limit=200&with_nested_markets=true${cursor ? '&cursor=' + cursor : ''}`);
    evs.push(...(r.events || [])); cursor = r.cursor; if (!cursor || !(r.events || []).length) break;
  }
  const t = now(), out = new Map(), todo = [];
  for (const ev of evs) {
    const ms = ev.markets || []; if (ms.length !== 2) continue;
    const st = Date.parse(ms[0].occurrence_datetime || ms[0].expected_expiration_time) / 1000 - (cfg.pinSport === 4 ? 2.5 * H : 3 * H);
    const n1 = ms[0].yes_sub_title, n2 = ms[1].yes_sub_title;
    const hit = matchGame(games, n1, n2, st > 0 ? st : null); if (!hit) continue;
    const info = { ticker: ev.event_ticker, vol: 0, vol24: 0, px: {} };
    for (const m of ms) {
      const side = teamSide(hit.g, m.yes_sub_title);
      info.vol += +m.volume_fp || 0; info.vol24 += +m.volume_24h_fp || 0;
      info.px[side] = +m.last_price_dollars || null;
      if (side === 'home') { info.bid = +m.yes_bid_dollars || null; info.ask = +m.yes_ask_dollars || null; info.hm = m.ticker; }   // the line tape stores the quote, not only the last trade
      todo.push([hit.g, m.ticker, side]);
    }
    out.set(hit.g, info);
  }
  await pool(todo, 5, async ([g, tk, side]) => {
    const cur = S.cursors['k:' + tk] || t - DAY; let newest = cur;
    const r = await getJSON(`${K}/markets/trades?ticker=${tk}&limit=1000&min_ts=${cur + 1}`);
    const G = S.games[g.key] ||= {}; const tape = G.kal ||= [];
    for (const x of r.trades || []) {
      const ts = Math.floor(Date.parse(x.created_time) / 1000); if (ts <= cur) continue; newest = Math.max(newest, ts);
      const yes = x.taker_side === 'yes', px = yes ? +x.yes_price_dollars : +x.no_price_dollars, n = +x.count_fp || +x.count || 0;
      const usd = px * n; if (usd < 500) continue;
      const other = side === 'home' ? 'away' : 'home';
      tape.push({ ts, m: 'ml', side: yes ? side : other, usd: Math.round(usd), px: r3(yes ? px : 1 - +x.yes_price_dollars), id: x.trade_id });
    }
    S.cursors['k:' + tk] = newest;
  });
  return out;
}

// Second prices for spreads and totals, one block per free exchange: { kal|pm|nov: { t, sp: [[home line, bid, ask, $]], tot: [[line, over bid, over ask, $]] } }.
// Read by sharp-money/v2/gates.js lineRefs, which decides what counts. Lines more than XREF_SPAN points off the market's main line are
// dropped to keep data.json small: the books' own lines sit near it.
const XREF_SPAN = 4;
function freeRefs(g) {
  const c = g.consensus || {}, near = (m, ln) => c[m]?.line == null || Math.abs(Math.abs(ln) - Math.abs(c[m].line)) <= XREF_SPAN;
  const trim = o => o && { t: o.t, sp: (o.sp || []).filter(r => near('sp', r[0])), tot: (o.tot || []).filter(r => near('tot', r[0])) };
  const out = {};
  if (g._kx) out.kal = trim(g._kx);
  if (g._pm?.x) out.pm = trim(g._pm.x);
  const nv = g._nov;
  if (nv?.t) {
    const q = (k, a, b) => { const z = nv[k]; return z && z.line != null && z.bid != null && z.ask != null ? [[z.line, z.bid, z.ask, Math.round((z.depth?.[a] || 0) + (z.depth?.[b] || 0))]] : []; };
    out.nov = { t: nv.t, sp: q('sp', 'home', 'away'), tot: q('tot', 'over', 'under') };
  }
  return Object.keys(out).length ? out : null;
}

// ── 4b. Kalshi: spread and total ladders, for the gate's second price ──
// Same events as the winner market (the ticker after the series name matches), keyless public reads. A spread market is
// "<team> wins by over N points"; a total is "Over N points". Stored as the home side's (or the over's) bid and ask at each
// number, with the dollars resting at the top of the book on both sides as the liquidity.
async function kalshiLines(sk, cfg, games, K) {
  const out = new Map(), bySfx = new Map(), t = now();
  for (const g of games) { const tk = K.get(g)?.ticker; if (tk) bySfx.set(tk.split('-').slice(1).join('-'), g); }
  if (!bySfx.size || !/GAME$/.test(cfg.kal)) return out;
  const B = 'https://api.elections.kalshi.com/trade-api/v2';
  for (const [m, series] of [['sp', cfg.kal.replace(/GAME$/, 'SPREAD')], ['tot', cfg.kal.replace(/GAME$/, 'TOTAL')]]) {
    let cursor = '';
    for (let p = 0; p < 6; p++) {
      const r = await getJSON(`${B}/markets?series_ticker=${series}&status=open&limit=1000${cursor ? '&cursor=' + cursor : ''}`, {}, 4).catch(() => null);   // extra 429 retries: this read runs right after the winner-market and props reads
      for (const x of r?.markets || []) {
        const g = bySfx.get(String(x.event_ticker || '').split('-').slice(1).join('-')); if (!g) continue;
        const bid = +x.yes_bid_dollars, ask = +x.yes_ask_dollars, N = +x.floor_strike;
        if (!(bid > 0 && ask > 0 && ask < 1) || !Number.isFinite(N)) continue;
        const liq = Math.round(bid * (+x.yes_bid_size_fp || 0) + (1 - ask) * (+x.yes_ask_size_fp || 0));
        const o = out.get(g) || out.set(g, { t, sp: [], tot: [] }).get(g);
        if (m === 'tot') { if (/^over /i.test(x.yes_sub_title || '')) o.tot.push([N, r3(bid), r3(ask), liq]); continue; }
        const mt = /^(.+?) wins by over /i.exec(x.yes_sub_title || ''); if (!mt) continue;
        if (teamSide(g, mt[1]) === 'home') o.sp.push([-N, r3(bid), r3(ask), liq]);   // home wins by over N: home -N covers
        else o.sp.push([N, r3(1 - ask), r3(1 - bid), liq]);                          // away wins by over N: home +N covers on No
      }
      cursor = r?.cursor; if (!cursor || !(r?.markets || []).length) break;
    }
  }
  return out;
}

// ── 4a. Novig: the exchange's winner market, book depth and big tickets ──
// Novig is a peer-to-peer exchange with a public, keyless, edge-cached read API (docs.novig.com).
// One contract pays 1 cent, so dollars = price * qty / 100. Trades are anonymous, like Kalshi's.
async function novig(sk, cfg, games, S) {
  const N = 'https://api.novig.com/v3/public/catalog', J = u => getJSON(u, {}, 5);   // Novig's public throttle is unpublished: ride out 429s with longer backoff
  const evs = ((await J(`${N}/events?league=${cfg.nov}&limit=500`).catch(() => null)) || {}).items || [];
  const t = now(), out = new Map();
  // Soonest games first inside a time box: a 50-game college slate spent ~170s here and was the slowest part of every refresh.
  // Games past the box keep their cursors, so the next run picks their trades up where this one stopped.
  const stop = Date.now() + (ARG.quick ? 20 : 70) * 1000, soonest = evs.slice().sort((a, b) => a.startsTs - b.startsTs);
  await pool(soonest, 2, async ev => { try {
    if (Date.now() > stop) return;
    const m = /^(.+?) @ (.+)$/.exec(ev.description || ''); if (!m) return;
    const hit = matchGame(games, m[1], m[2], ev.startsTs / 1000); if (!hit) return;
    const all = (await J(`${N}/markets?event=${ev.eventId}&marketType=MONEY,SPREAD,TOTAL&limit=300`)).items || [];
    const open = all.filter(x => x.status === 'OPEN' && x.outcomes?.length === 2);
    const cs = hit.g.consensus?.sp?.line, ct = hit.g.consensus?.tot?.line;       // the main lines: Novig markets whose strike matches the market consensus
    const homeHcap = x => { const first = teamSide(hit.g, x.outcomes[0].name.split(' ')[0]); return first === 'home' ? +x.strike : -x.strike; };
    const pick = { ml: open.find(x => x.marketType === 'MONEY'),
      sp: cs != null ? open.find(x => x.marketType === 'SPREAD' && Math.abs(homeHcap(x) - cs) < 0.01) : null,
      tot: ct != null ? open.find(x => x.marketType === 'TOTAL' && Math.abs(+x.strike - ct) < 0.01) : null };
    if (!pick.ml) return;
    const G = S.games[hit.g.key] ||= {}, tape = G.nov ||= [], info = { id: ev.eventId, t: now(), rest: 0, vol: 0 };
    for (const [m, mk] of Object.entries(pick)) {
      if (!mk) continue;
      const [o0, o1] = mk.outcomes;
      const sideOf = o => m === 'tot' ? (/^over/i.test(o.name) ? 'over' : 'under') : teamSide(hit.g, o.name.split(' ')[0]);
      const side = { [o0.outcomeId]: sideOf(o0), [o1.outcomeId]: sideOf(o1) };
      const book = await J(`${N}/markets/${mk.marketId}/book`);
      const best = {}; let rest = 0, depth = {};
      for (const o of mk.outcomes) {
        const L = book.orders?.[o.outcomeId] || [];
        best[side[o.outcomeId]] = L.length ? Math.max(...L.map(x => +x.price)) : null;
        for (const x of L) rest += +x.price * x.qty / 100;
      }
      for (const o of mk.outcomes) depth[side[o.outcomeId]] = Math.round((book.orders?.[o.outcomeId] || []).filter(x => best[side[o.outcomeId]] - +x.price <= 0.03 + 1e-9).reduce((a, x) => a + +x.price * x.qty / 100, 0));
      const A = m === 'tot' ? 'over' : 'home', B = m === 'tot' ? 'under' : 'away';
      const bid = best[A], ask = best[B] != null ? 1 - best[B] : null;
      const cur = S.cursors['n:' + mk.marketId] || t - DAY; let newest = cur, vol = 0;
      const r = await J(`${N}/markets/${mk.marketId}/trades?limit=500`);
      for (const x of r.items || []) {
        const ts = Math.floor(x.ts / 1000); if (ts <= cur) continue; newest = Math.max(newest, ts);
        const usd = +x.price * x.qty / 100; vol += usd; if (usd < 25) continue;
        tape.push({ ts, m, side: side[x.outcomeId], usd: Math.round(usd), px: r3(+x.price), line: m === 'tot' ? +mk.strike : m === 'sp' ? cs : null, id: x.tradeId.slice(0, 18) });
      }
      S.cursors['n:' + mk.marketId] = newest;
      info[m] = { mk: mk.marketId, ho: Object.keys(side).find(k => side[k] === (m === 'tot' ? 'over' : 'home')), line: m === 'tot' ? +mk.strike : m === 'sp' ? cs : null, bid: bid != null ? r3(bid) : null, ask: ask != null ? r3(ask) : null,
        mid: bid != null && ask != null && ask - bid <= 0.10 ? r3((bid + ask) / 2) : null, depth, rest: Math.round(rest), vol: Math.round(vol) };
      info.rest += Math.round(rest); info.vol += Math.round(vol);
    }
    G.nov = tape.filter(x => x.ts > t - 3 * DAY);
    const tot = { rest: info.rest, vol: info.vol };
    Object.assign(info, info.ml, tot);   // the winner market's quote stays at the top level; rest and vol add up all three
    out.set(hit.g, info);
  } catch (e) { /* one event with no MONEY market or a bad read must not drop the sport */ } });
  return out;
}

// ── 4c. ESPN team ids + logos (sports with ~360 teams: no hand-kept logo table) ──
// ESPN's scoreboard carries each team's id and its own logo link. The pages show that link as is, so a CBB logo is never a URL
// Vault builds. A team ESPN does not list (or a game it cannot match) keeps no logo; the page shows the abbreviation badge.
async function espnTeams(sk, cfg, games) {
  const t = now(), hit = new Set();
  for (let d = 0; d <= cfg.ahead; d++) {
    let r; try { r = await getJSON(`https://site.api.espn.com/apis/site/v2/sports/${cfg.espn}/scoreboard?dates=${ymdET(t + d * DAY)}&limit=400${cfg.espnQ || ''}`); } catch (e) { continue; }
    for (const e of r.events || []) {
      const c = e.competitions?.[0]; if (!c) continue;
      const h = c.competitors?.find(x => x.homeAway === 'home'), a = c.competitors?.find(x => x.homeAway === 'away'); if (!h?.team || !a?.team) continue;
      const m = matchGame(games, a.team.displayName, h.team.displayName, Date.parse(e.date) / 1000); if (!m) continue;
      const [gh, ga] = m.flip ? [a.team, h.team] : [h.team, a.team];
      for (const [side, tm] of [['home', gh], ['away', ga]]) { if (tm.id) m.g[side].espnId = String(tm.id); if (/^https:\/\/a\.espncdn\.com\//.test(tm.logo || '')) m.g[side].logo = tm.logo; }
      hit.add(m.g);
    }
  }
  return hit.size;
}

// ── 5. ESPN finals (for the alert record) ───────────────────────────────
async function finals(sk, cfg, S) {
  const t = now(), need = Object.values(S.games).filter(G => G.meta?.sport === sk && !G.final && G.meta.start < t - 3 * H && G.meta.start > t - 5 * DAY);
  if (!need.length) return;
  const days = [...new Set(need.map(G => ymdET(G.meta.start)))];
  for (const d of days) {
    let r; try { r = await getJSON(`https://site.api.espn.com/apis/site/v2/sports/${cfg.espn}/scoreboard?dates=${d}&limit=400${cfg.espnQ || ''}`); } catch (e) { continue; }
    const fake = need.filter(G => ymdET(G.meta.start) === d).map(G => ({ G, start: G.meta.start, _away: { _al: G.meta.al.away }, _home: { _al: G.meta.al.home } }));
    for (const e of r.events || []) {
      const c = e.competitions?.[0]; if (!c?.status?.type?.completed) continue;
      const h = c.competitors.find(x => x.homeAway === 'home'), a = c.competitors.find(x => x.homeAway === 'away');
      const hit = matchGame(fake, a.team.displayName, h.team.displayName, Date.parse(e.date) / 1000);
      if (!hit) continue;
      const [hs, as] = hit.flip ? [+a.score, +h.score] : [+h.score, +a.score];
      hit.g.G.final = { home: hs, away: as };
    }
  }
}

// ── signals + alerts ────────────────────────────────────────────────────
const MK = { ml: 'Moneyline', sp: 'Spread', tot: 'Total' };
function pinSnap(P) {
  if (!P) return null;
  const s = { ts: now() };
  if (P.ml) s.ml = r3(devig(P.ml.home, P.ml.away));
  if (P.sp) { s.sp = P.sp.line; s.spP = r3(devig(P.sp.home, P.sp.away)); }
  if (P.tot) { s.tot = P.tot.line; s.oP = r3(devig(P.tot.over, P.tot.under)); }
  s.lim = P.lim; return s;
}
// A single "home-side strength" number per market so moves are comparable:
// spread in points (+ = toward home), totals in points (+ = toward over),
// ML in win prob. Prob tweaks at the same number count as 1/20 of a point.
function level(s, m) {
  if (!s) return null;
  if (m === 'ml') return s.ml;
  if (m === 'sp') return s.sp == null ? null : -s.sp + (s.spP - 0.5) * 2.5;
  if (m === 'tot') return s.tot == null ? null : s.tot + (s.oP - 0.5) * 2.5;
}
const sideOf = (m, d) => m === 'tot' ? (d > 0 ? 'over' : 'under') : (d > 0 ? 'home' : 'away');
const nameSide = (g, m, side) => m === 'tot' ? (side === 'over' ? 'Over' : 'Under') : g[side].short || g[side].abbr;
function fmtLine(g, m, side, line) {
  if (m === 'ml') return nameSide(g, m, side) + ' ML';
  if (m === 'tot') return `${nameSide(g, m, side)} ${line}`;
  const l = side === 'home' ? line : -line;
  return `${nameSide(g, m, side)} ${l > 0 ? '+' : ''}${l}`;
}
const am = p => p >= 0.5 ? Math.round(-100 * p / (1 - p)) : Math.round(100 * (1 - p) / p);

function pushAlert(S, a) {
  a.id = a.id || `${a.game}:${a.type}:${a.m}:${a.side}:${a.ts}`;
  if (S.alerts.some(x => x.id === a.id)) return false;
  S.alerts.push(a); S._new.push(a); return true;
}
// Pinnacle fair price for an alert's side, at the alert's number, right now.
// Pinnacle's last move on the number a soft book is behind on (same rule as nba/scripts/sharp.py pin_move): t = the poll that
// first saw the current row, line0 / p0 = the line and no-vig chance for `side` before it, p1 = now. Only the main number is
// in G.pin, so an alternate number or a market with no earlier row is null, never a guess.
function pinMove(hist, m, side, line, upTo = Infinity) {
  const H = (hist || []).filter(s => s.ts <= upTo);
  const cur = H[H.length - 1]; if (!cur) return null;
  const key = s => m === 'ml' ? [s.ml] : m === 'sp' ? [s.sp, s.spP] : [s.tot, s.oP];
  const lineOf = s => m === 'ml' ? null : m === 'sp' ? s.sp : s.tot;
  const pOf = s => { const p = m === 'ml' ? s.ml : m === 'sp' ? s.spP : s.oP; return p == null ? null : (side === 'home' || side === 'over') ? p : 1 - p; };
  if (line != null && lineOf(cur) !== line) return null;
  const same = (a, b) => JSON.stringify(key(a)) === JSON.stringify(key(b));
  let i = H.length - 1; while (i > 0 && same(H[i - 1], cur)) i--;
  const prev = H[i - 1]; if (!prev || pOf(cur) == null || pOf(prev) == null) return null;
  return { t: H[i].ts, line0: lineOf(prev), p0: r3(pOf(prev)), p1: r3(pOf(cur)) };
}

function fairNow(P, a) {
  if (a.m === 'ml') return pinFair(P, 'ml', a.side);
  const hl = a.m === 'sp' ? a.hline : a.line;
  return pinFair(P, a.m, a.side, hl);
}

function analyse(sk, cfg, g, P, pmInfo, kInfo, S, W) {
  const t = now(), G = S.games[g.key] ||= {};
  G.meta = { sport: sk, start: g.start, away: g.away, home: g.home, al: { away: g._away._al, home: g._home._al } };
  const live = g.start > t;
  // Pinnacle history (only while pre-game; the last pre-game snap is the close).
  const snap = pinSnap(P);
  G.pin ||= [];
  if (live && snap) {
    const last = G.pin[G.pin.length - 1];
    const same = last && last.ml === snap.ml && last.sp === snap.sp && last.spP === snap.spP && last.tot === snap.tot && last.oP === snap.oP && JSON.stringify(last.lim) === JSON.stringify(snap.lim);
    if (!same) G.pin.push(snap);
    if (G.pin.length > 400) G.pin.splice(1, G.pin.length - 400);
    G.ladder = { sp: P.spL, tot: P.totL, ml: P.ml };              // for closing grades
  }
  if (live && g.splits) {
    const sp = g.splits, last = (G.split ||= [])[G.split.length - 1];
    const row = { ts: t, ml: sp.ml?.home ? [sp.ml.home.t, sp.ml.home.m] : null, sp: sp.sp?.home ? [sp.sp.home.t, sp.sp.home.m] : null, tot: sp.tot?.over ? [sp.tot.over.t, sp.tot.over.m] : null };
    if (!last || JSON.stringify([last.ml, last.sp, last.tot]) !== JSON.stringify([row.ml, row.sp, row.tot])) G.split.push(row);
    if (G.split.length > 200) G.split.splice(1, G.split.length - 200);
  }
  // prune tapes to 3 days
  for (const k of ['pm', 'kal']) if (G[k]) { const seen = new Set(); G[k] = G[k].filter(x => x.ts > t - 3 * DAY && !seen.has(x.id) && seen.add(x.id)); }

  // Sharp side at kickoff (same read as fetch-polymarket's pm_signal_log):
  // 24h net taker money on the full-game moneyline from sharp accounts vs
  // everyone else, plus the price. Rolls forward each poll, so the last
  // pre-game read is what gets graded (+ = money on the home team).
  if (live && G.pm) {
    let sharp = 0, all = 0, sharpN = 0;
    for (const x of G.pm) if (x.m === 'ml' && x.ts > t - DAY) { const v = x.side === 'home' ? x.usd : -x.usd; all += v; if (x.cls === 'sharp') { sharp += v; sharpN++; } }
    let home_p = null;
    const ml = pmInfo?.mk?.ml;
    if (ml && ml.px?.length === 2) { const hi = teamSide(g, ml.outs[0]) === 'home' ? 0 : 1; const a = ml.px[hi], b = ml.px[1 - hi]; if (a > 0 && b > 0) home_p = r3(a / (a + b)); }
    if (home_p == null && P?.ml) home_p = r3(devig(P.ml.home, P.ml.away));
    if (sharpN) G.sig = { ts: t, sharp: Math.round(sharp), sharpN, crowd: Math.round(all - sharp), home_p };
    // Same read on the main spread and total (NFL and NBA only: docs/pm-spread-total-results.md
    // found sharp-account skill on those, none on college). Only trades at the market's
    // current line count, so a line move starts the read over. + = home (spread) / over (total).
    // `line` is the HOME handicap for spreads and the number for totals; `p` is the price of the + side.
    if (sk === 'nfl' || sk === 'nba') {
      for (const [m, key] of [['sp', 'sigSp'], ['tot', 'sigTot']]) {
        const mk = pmInfo?.mk?.[m]; if (!mk || mk.line == null || mk.px?.length !== 2) continue;
        const pos = x => m === 'tot' ? x.side === 'over' : x.side === 'home';
        let sh = 0, al = 0, n = 0;
        for (const x of G.pm) if (x.m === m && x.line === mk.line && x.ts > t - DAY) { const v = pos(x) ? x.usd : -x.usd; al += v; if (x.cls === 'sharp') { sh += v; n++; } }
        if (!n) continue;
        let p, line;
        if (m === 'tot') { p = mk.px[0]; line = mk.line; }
        else { const hi = teamSide(g, mk.outs[0]) === 'home' ? 0 : 1; p = mk.px[hi]; line = hi === 0 ? mk.line : -mk.line; }
        const q = mk.px[0] + mk.px[1]; if (!(q > 0)) continue;
        G[key] = { ts: t, sharp: Math.round(sh), sharpN: n, crowd: Math.round(al - sh), p: r3(p / q), line };
      }
    }
    // Crossed: the first poll where the sharp net on one team reaches the
    // sport's line (NFL/NBA $25k, CFB $5k: CFB markets are far thinner). One
    // alert per game per side, so a flip to the other team fires again.
    const sg = G.sig;
    if (sg && Math.abs(sg.sharp) >= cfg.crossAt && sg.home_p != null) {
      const side = sg.sharp > 0 ? 'home' : 'away', q = side === 'home' ? sg.home_p : 1 - sg.home_p;
      let best = null;
      for (const [bk, x] of Object.entries(g.soft || {})) { const pr = x.ml?.[side]; if (pr != null && (!best || pr > best.price)) best = { book: bk, price: pr }; }
      const better = best && imp(best.price) < q;
      const cr = sg.crowd, crTxt = Math.abs(cr) < 1000 ? 'crowd about even' : `crowd ${(cr > 0) === (sg.sharp > 0) ? 'with them' : 'against them'} $${Math.abs(cr).toLocaleString()}`;
      const nm = g[side].short || g[side].abbr;
      pushAlert(S, { game: g.key, sport: sk, gameLbl: `${g.away.abbr || g.away.short} @ ${g.home.abbr || g.home.short}`, start: g.start,
        ts: t, type: 'cross', m: 'ml', side, usd: Math.abs(sg.sharp), n: sg.sharpN, crowd: cr, px: r3(q), book: best?.book || null, price: best?.price ?? null, better: !!better,
        fair: r3(pinFair(P, 'ml', side)), id: `${g.key}:cross:${side}`,
        text: `Sharp accounts now have $${Math.abs(sg.sharp).toLocaleString()} net on ${nm} to win (${sg.sharpN} trade${sg.sharpN === 1 ? "" : "s"}, ${crTxt}). Exchange price ${Math.round(q * 100)}¢` +
          (best ? `; best US book ${best.book} ${best.price > 0 ? '+' : ''}${best.price}${better ? ', which pays better' : ''}` : '') });
    }
  }
  const gameLbl = `${g.away.abbr || g.away.short} @ ${g.home.abbr || g.home.short}`;
  const base = { game: g.key, sport: sk, gameLbl, start: g.start };

  if (!live) return;

  // (a) Pinnacle steam: move inside the last ~35 min past the threshold.
  // Only when the previous poll was recent: after a gap (overnight, app
  // closed) the move can't be timed, so it shows on the chart, not as steam.
  const hist = G.pin, cur = hist[hist.length - 1];
  if (cur && hist.length > 1 && t - (S.prevPoll || 0) < 25 * 60) {
    for (const m of ['sp', 'tot', 'ml']) {
      const ref = [...hist].reverse().find(s => s.ts <= t - 30 * 60) || hist[0];
      if (ref === cur) continue;
      const lv0 = level(ref, m), lv1 = level(cur, m); if (lv0 == null || lv1 == null) continue;
      const d = lv1 - lv0, thr = cfg.steam[m];
      if (Math.abs(d) < thr) continue;
      const side = sideOf(m, d);
      const line = m === 'sp' ? (side === 'home' ? cur.sp : cur.sp) : m === 'tot' ? cur.tot : null;
      const from = m === 'ml' ? `${Math.round(100 * (side === 'home' ? ref.ml : 1 - ref.ml))}%` : m === 'sp' ? fmtLine(g, m, side, ref.sp) : `${ref.tot}`;
      const to = m === 'ml' ? `${Math.round(100 * (side === 'home' ? cur.ml : 1 - cur.ml))}%` : m === 'sp' ? fmtLine(g, m, side, cur.sp) : `${cur.tot}`;
      // One steam alert per market+side per 3h, so a slow drift doesn't spam.
      const recent = S.alerts.find(a => a.game === g.key && a.type === 'steam' && a.m === m && a.side === side && a.ts > t - 3 * H);
      if (recent) continue;
      pushAlert(S, { ...base, ts: t, type: 'steam', m, side, hline: cur.sp, line: m === 'tot' ? cur.tot : m === 'sp' ? (side === 'home' ? cur.sp : -cur.sp) : null,
        fair: r3(fairNow(P, { m, side, hline: cur.sp, line: cur.tot })), text: `Pinnacle moved ${MK[m].toLowerCase()} toward ${nameSide(g, m, side)}: ${from} → ${to}`,
        size: +Math.abs(d).toFixed(m === 'ml' ? 3 : 1) });
    }
  }

  // (b) Soft books behind Pinnacle: positive EV vs Pinnacle's fair price at
  // the SAME number (alt ladder), so a stale -2.5 vs Pinnacle's -3.5 is priced
  // exactly. Fires once per book+number+price; the EV is re-checked each run.
  const behind = [];
  if (P) for (const [book, b] of Object.entries(g.soft || {})) {
    const cands = [];
    if (b.ml) for (const side of ['home', 'away']) cands.push({ m: 'ml', side, price: b.ml[side], hline: null, line: null });
    if (b.sp?.line != null) for (const side of ['home', 'away']) cands.push({ m: 'sp', side, price: b.sp[side], hline: b.sp.line, line: side === 'home' ? b.sp.line : -b.sp.line });
    if (b.tot?.line != null) for (const side of ['over', 'under']) cands.push({ m: 'tot', side, price: b.tot[side], line: b.tot.line });
    for (const c of cands) {
      if (c.price == null || c.price < -300 || c.price > 300) continue;   // long-shot fairs are too soft to call
      const f = fairNow(P, c); if (f == null) continue;
      const ev = f * (1 + payout(c.price)) - 1;
      if (ev >= 0.02 && ev < 0.25) behind.push({ book, ...c, fair: r3(f), ev: r3(ev), move: pinMove(G.pin, c.m, c.side, c.m === 'sp' ? c.hline : c.line) });
    }
  }
  behind.sort((a, b) => b.ev - a.ev);
  G.behind = behind.slice(0, 6);
  for (const x of behind.filter(x => x.ev >= 0.03)) {
    pushAlert(S, { ...base, ts: t, type: 'behind', m: x.m, side: x.side, book: x.book, price: x.price, hline: x.hline, line: x.line, fair: x.fair, ev: x.ev, move: x.move,
      id: `${g.key}:behind:${x.book}:${x.m}:${x.side}:${x.line}:${x.price}`,
      text: `${x.book} still has ${fmtLine(g, x.m, x.side, x.hline ?? x.line)} ${x.price > 0 ? '+' : ''}${x.price}; Pinnacle's fair price is ${am(x.fair) > 0 ? '+' : ''}${am(x.fair)} (${(x.ev * 100).toFixed(1)}% EV)` });
  }

  // (b2) Stale number: the market moved a line and a soft book still hangs the old one (docs/stale-number-prereg.md, the registered
  // rule). Pinnacle's number moved >= 2 pts in 90 min, >= 2 OTHER soft books moved the same way by >= 1 pt, and this book hangs a number
  // >= 1 pt better for the side Pinnacle moved toward. Context only and UNTESTED (docs/stale-number-results.md: not proven, 56 of 100
  // games): it is not a bet signal, is not in EF_KIND / BET_KINDS, and never feeds Top Reads, SM_GATE or an agree total. The EV shown is
  // Pinnacle's fair at that number, null when its ladder has no such number. History starts when this code first ran, so a base line
  // is the earliest one stored when less than 90 minutes exist.
  const staleNow = [];
  {
    const WIN = 90 * 60, THR = 2, bk = (G.bk ||= {});
    for (const [book, b] of Object.entries(g.soft || {})) for (const m of ['sp', 'tot']) {
      const ln = b[m]?.line; if (ln == null) continue;
      const a = ((bk[book] ||= {})[m] ||= []);
      if (!a.length || a[a.length - 1][1] !== ln) a.push([t, ln]);
      while (a.length > 2 && a[1][0] < t - 4 * H) a.shift();
    }
    const at = (a, ts) => { let v = a[0][1]; for (const e of a) { if (e[0] <= ts) v = e[1]; else break; } return v; };
    if (P && hist.length > 1) for (const m of ['sp', 'tot']) {
      const curL = m === 'sp' ? P.sp?.line : P.tot?.line; if (curL == null) continue;
      let b0 = null;
      for (const s of hist) { const v = m === 'sp' ? s.sp : s.tot; if (v == null) continue; if (b0 == null || s.ts <= t - WIN) b0 = v; else break; }
      const mv = curL - (b0 ?? curL); if (Math.abs(mv) < THR) continue;
      const dir = mv > 0 ? 1 : -1, side = m === 'tot' ? (dir > 0 ? 'over' : 'under') : (dir > 0 ? 'away' : 'home');
      const rows = [];
      for (const [book, b] of Object.entries(g.soft || {})) { const a = bk[book]?.[m]; const ln = b[m]?.line; if (a?.length && ln != null) rows.push({ book, b, ln, d: ln - at(a, t - WIN) }); }
      let best = null;
      for (const r of rows) {
        const gap = dir > 0 ? curL - r.ln : r.ln - curL;
        const agree = rows.filter(x => x.book !== r.book && x.d * dir >= 1).length;
        if (gap >= 1 && agree >= 2 && (!best || gap > best.gap)) best = { ...r, gap, agree };
      }
      if (!best) continue;
      const price = best.b[m][side], lims = hist.filter(s => s.lim && s.lim[m]);
      const limKnown = lims.length >= 2 && lims[lims.length - 1].ts - lims[0].ts >= 3 * H;
      const lim0 = lims[0]?.lim[m] ?? null, lim1 = lims[lims.length - 1]?.lim[m] ?? null;
      const f = price == null ? null : fairNow(P, { m, side, hline: best.ln, line: best.ln });
      const key = `${m}:${side}:${best.book}:${best.ln}`, first = (G.staleSeen ||= {})[key] ??= t;
      staleNow.push({ m, side, book: best.book, price, hline: m === 'sp' ? best.ln : null, line: m === 'sp' ? (side === 'home' ? best.ln : -best.ln) : best.ln,
        pin: { from: b0, to: curL }, gap: +best.gap.toFixed(1), agree: best.agree, limit: { known: limKnown, up: !!(limKnown && lim1 >= lim0 * 1.5), from: lim0, to: lim1 },
        fair: f == null ? null : r3(f), ev: f == null || price == null ? null : r3(f * (1 + payout(price)) - 1), since: first });
      if (price != null) pushAlert(S, { ...base, ts: t, type: 'stale', m, side, book: best.book, price, hline: m === 'sp' ? best.ln : null, line: staleNow[staleNow.length - 1].line, ctx: true,
        id: `${g.key}:stale:${key}`, text: `${best.book} still has ${fmtLine(g, m, side, m === 'sp' ? best.ln : best.ln)} ${price > 0 ? '+' : ''}${price} after the market moved: Pinnacle ${b0} → ${curL}, ${best.agree} other books moved with it` });
    }
    for (const k of Object.keys(G.staleSeen || {})) if (!staleNow.some(x => `${x.m}:${x.side}:${x.book}:${x.m === 'sp' ? x.hline : x.line}` === k)) delete G.staleSeen[k];
  }
  G.stale = staleNow;

  // (c) Polymarket sharp accounts, (d) whale tickets (PM + Kalshi).
  const cutoff = t - 40 * 60;
  const pmNew = (G.pm || []).filter(x => x.ts > (G._pmSeen || 0) || x.late);
  const groups = {};
  for (const x of pmNew.filter(x => x.cls === 'sharp')) (groups[x.m + ':' + x.side] ||= []).push(x);
  for (const [k, xs] of Object.entries(groups)) {
    const usd = xs.reduce((s, x) => s + x.usd, 0); if (usd < cfg.sharpMin) continue;
    const [m, side] = k.split(':'), top = xs.sort((a, b) => b.usd - a.usd)[0];
    const accts = [...new Set(xs.map(x => x.w))];
    pushAlert(S, { ...base, ts: Math.max(...xs.map(x => x.ts)), type: 'sharp', m, side, usd, n: xs.length, accts: accts.length,
      px: top.px, who: top.who, rec: W.rec[top.w] || null, fair: r3(fairNow(P, { m, side, hline: cur?.sp, line: cur?.tot })), hline: cur?.sp, line: m === 'tot' ? cur?.tot : m === 'sp' ? (side === 'home' ? cur?.sp : cur?.sp != null ? -cur.sp : null) : null,
      text: `${accts.length > 1 ? accts.length + ' sharp accounts' : 'Sharp account ' + (top.who || top.w.slice(0, 8))} put $${usd.toLocaleString()} on ${m === 'ml' ? nameSide(g, m, side) + ' to win' : nameSide(g, m, side) + (m === 'tot' ? ' (total)' : ' (spread)')} at ${Math.round(top.px * 100)}¢` });
  }
  const whales = [...pmNew.map(x => ({ ...x, src: 'Polymarket' })), ...(G.kal || []).filter(x => x.ts > (G._kSeen || 0)).map(x => ({ ...x, src: 'Kalshi' })), ...(G.nov || []).filter(x => x.ts > (G._nSeen || 0)).map(x => ({ ...x, src: 'Novig' }))].filter(x => x.usd >= cfg.whale);
  for (const x of whales) {
    pushAlert(S, { ...base, ts: x.ts, type: 'whale', m: x.m, side: x.side, usd: x.usd, px: x.px, src: x.src, cls: x.cls || null, who: x.who || null,
      fair: r3(fairNow(P, { m: x.m, side: x.side, hline: cur?.sp, line: cur?.tot })), hline: cur?.sp, line: x.m === 'tot' ? cur?.tot : x.m === 'sp' ? (x.side === 'home' ? cur?.sp : cur?.sp != null ? -cur.sp : null) : null,
      id: `${g.key}:whale:${x.src}:${x.id}`,
      text: `$${x.usd.toLocaleString()} ticket on ${x.m === 'ml' ? nameSide(g, x.m, x.side) + ' to win' : nameSide(g, x.m, x.side)} at ${Math.round(x.px * 100)}¢ (${x.src}${x.cls === 'sharp' ? ', sharp account' : x.cls === 'dull' ? ', usually-losing account' : ''})` });
  }
  if (G.pm?.length) G._pmSeen = Math.max(...G.pm.map(x => x.ts));
  for (const x of G.pm || []) delete x.late;
  if (G.kal?.length) G._kSeen = Math.max(...G.kal.map(x => x.ts));
  if (G.nov?.length) G._nSeen = Math.max(...G.nov.map(x => x.ts));

  // (e) Money vs tickets: big-bettor side (money % well above tickets %)
  // with the line moving their way since open (reverse line move when the
  // tickets are on the other side).
  for (const m of ['sp', 'ml', 'tot']) {
    const sp = g.splits?.[m]; if (!sp) continue;
    const sides = m === 'tot' ? ['over', 'under'] : ['home', 'away'];
    for (const side of sides) {
      const s = sp[side]; if (!s || s.m == null) continue;
      const gap = s.m - s.t;
      if (gap < 20 || s.t > 50) continue;                     // money ≥ tickets + 20 on the minority side
      const moved = lineMoveSince(G, m, side);
      pushAlert(S, { ...base, ts: t, type: 'split', m, side, tk: s.t, mo: s.m, moved,
        fair: r3(fairNow(P, { m, side, hline: cur?.sp, line: cur?.tot })), hline: cur?.sp, line: m === 'tot' ? cur?.tot : m === 'sp' ? (side === 'home' ? cur?.sp : cur?.sp != null ? -cur.sp : null) : null,
        id: `${g.key}:split:${m}:${side}`,
        text: `${s.m}% of the money but only ${s.t}% of bets on ${fmtLine(g, m, side, m === 'sp' ? g.consensus?.sp?.line : g.consensus?.tot?.line)}${moved > 0 ? ', and Pinnacle has moved their way' : ''}` });
    }
  }
}
// How far Pinnacle has moved toward `side` since the first snapshot (points / prob).
function lineMoveSince(G, m, side) {
  const h = G.pin || []; if (h.length < 2) return 0;
  const d = level(h[h.length - 1], m) - level(h[0], m);
  if (!Number.isFinite(d)) return 0;
  return +((side === 'home' || side === 'over') ? d : -d).toFixed(3);
}

// ── closing grades ──────────────────────────────────────────────────────
// Close = Pinnacle's last pre-game ladder. CLV = closing fair prob of the
// alert's side at the alert's number minus the prob when the alert fired
// (for "behind" alerts: EV of the soft-book price at the closing fair).
function grade(S) {
  const t = now();
  for (const a of S.alerts) {
    const G = S.games[a.game]; if (!G) continue;
    if (!a.close && a.start <= t && G.ladder) {
      const P = { ml: G.ladder.ml, spL: G.ladder.sp, totL: G.ladder.tot };
      const f = fairNow(P, a);
      if (f != null) {
        a.close = r3(f);
        if (a.type === 'behind') a.clv = r3(f * (1 + payout(a.price)) - 1);
        else if (a.fair != null) a.clv = r3(f - a.fair);
      } else a.close = 'n/a';
    }
    if (G.final && a.result == null && a.m) {
      const { home, away } = G.final;
      let v;
      if (a.m === 'ml') v = home === away ? 0 : (home > away) === (a.side === 'home') ? 1 : -1;
      else if (a.m === 'sp' && a.hline != null) { const d = home + a.hline - away; const r = a.side === 'home' ? d : -d; v = r > 0 ? 1 : r < 0 ? -1 : 0; }
      else if (a.m === 'tot' && a.line != null) { const d = home + away - a.line; const r = a.side === 'over' ? d : -d; v = r > 0 ? 1 : r < 0 ? -1 : 0; }
      if (v != null) a.result = v;
    }
  }
}


// ── picks: what the Top Reads card showed ─────────────────────────────────
// The card's agreement is computed live from the game's current prices and
// money. Bet signals are the line move, the money/tickets split, and a book
// still behind Pinnacle. Sharp-account money is context only: copying it at
// this poll speed has no edge, and a $1k net was one minimum trade. The card
// threshold is sharpCard on the sport ($5k NFL/NBA, $2.5k CFB).
//
// Each pick freezes the first time it is seen: price, fair prob, and time.
// Later polls do not replace it with a stronger read. Old rows that were
// kept at their peak stay readable; the first new run just stops overwriting
// them and does not pretend today's price was the entry. Graded picks carry
// result (1 / -1 / 0, as before), units (profit per 1 risked at the frozen
// American price) and clv (closing fair prob minus the frozen fair prob).
// A game/market with a pick on both sides is a conflict on both rows.
const BET_KINDS = ['line', 'money', 'behind'];
const SHARP_CARD = Object.fromEntries(Object.entries(SPORTS).map(([k, c]) => [k, c.sharpCard]));
const pdev = (a, b) => {
  const f = l => l < 0 ? -l / (-l + 100) : 100 / (l + 100), o = f(a), i = f(b);
  let s = .5, r = 3;
  for (let k = 0; k < 40; k++) { const d = (s + r) / 2; o ** d + i ** d > 1 ? s = d : r = d; }
  return o ** ((s + r) / 2) / (o ** ((s + r) / 2) + i ** ((s + r) / 2));
};
const gShort = (e, side) => e[side].short || e[side].abbr;
function cardSignals(e, m) {
  const out = { line: null, money: null, sharp: null, behind: null };
  const [i, s] = m === 'tot' ? ['over', 'under'] : ['away', 'home'];
  const hl = e.pin?.[m]?.line ?? e.consensus?.[m]?.line ?? null;
  const n = e.pin, o = e.open;
  if (n && o) {
    if (m === 'sp' && n.sp && o.sp) {
      const d = o.sp.line - n.sp.line;
      if (Math.abs(d) >= .5) out.line = { side: d > 0 ? 'home' : 'away', txt: `${gShort(e, 'home')} ${o.sp.line > 0 ? '+' : ''}${o.sp.line} → ${n.sp.line > 0 ? '+' : ''}${n.sp.line}` };
    }
    if (m === 'tot' && n.tot && o.tot) {
      const d = n.tot.line - o.tot.line;
      if (Math.abs(d) >= 1) out.line = { side: d > 0 ? 'over' : 'under', txt: `${o.tot.line} → ${n.tot.line}` };
    }
    if (m === 'ml' && n.ml && o.ml && o.ml.home && o.ml.away) {
      const v = pdev(o.ml.home, o.ml.away), y = pdev(n.ml.home, n.ml.away), d = y - v;
      if (Math.abs(d) >= .03) out.line = { side: d > 0 ? 'home' : 'away', txt: `${gShort(e, 'home')} ${Math.round(v * 100)}% → ${Math.round(y * 100)}%` };
    }
  }
  const sp = e.splits?.[m];
  if (sp) for (const p of [i, s]) { const h = sp[p]; if (h && h.m != null && h.t <= 50 && h.m - h.t >= 10) out.money = { side: p, txt: `${h.m}% of the money on ${h.t}% of bets` }; }
  const c = (e.flow?.sharp?.[m + ':' + i] || 0) - (e.flow?.sharp?.[m + ':' + s] || 0);
  const sharpAt = SHARP_CARD[e.sport] || 5000;
  if (Math.abs(c) >= sharpAt) out.sharp = { side: c > 0 ? i : s, context: true, txt: `$${Math.round(Math.abs(c)).toLocaleString('en-US')} net from sharp accounts` };
  const b = (e.behind || []).find(x => x.m === m);
  if (b) out.behind = { side: b.side, txt: `${b.book} ${b.price > 0 ? '+' : ''}${b.price}, ${(b.ev * 100).toFixed(1)}% over Pinnacle's fair` };
  return { out, hl };
}
function entryQuote(e, m, side) {
  const row = e.pin?.[m] || e.consensus?.[m];
  if (!row) return { price: null, fair: null };
  const price = row[side] ?? null;
  let fair = null;
  if (m === 'tot') { const o = devig(row.over, row.under); fair = o == null ? null : side === 'over' ? o : 1 - o; }
  else { const h = devig(row.home, row.away); fair = h == null ? null : side === 'home' ? h : 1 - h; }
  return { price, fair: fair == null ? null : r3(fair) };
}
function flagConflicts(picks) {
  const by = {};
  for (const p of Object.values(picks)) (by[`${p.game}|${p.m}`] ||= new Set()).add(p.side);
  for (const p of Object.values(picks)) {
    const sides = by[`${p.game}|${p.m}`];
    // conflictSides is a set kept as a list: rewrite it only when the members change, so a stored row (a restored graded row especially) keeps its order
    if (sides && sides.size > 1) { p.conflict = true; if (!(Array.isArray(p.conflictSides) && p.conflictSides.length === sides.size && p.conflictSides.every(x => sides.has(x)))) p.conflictSides = [...sides]; }
    else { delete p.conflict; delete p.conflictSides; }
  }
}

// Bet signals are the line, the money/tickets split, and a book behind
// Pinnacle. Sharp-account money is context: it is removed from the agree
// count, and a pick that was only sharp is taken out of the bet ledger.
// kindsLegacy keeps the old set so the previous record can sit beside the
// new one. Prices and CLV are copied from a stored alert when that alert
// already has them. Nothing here is estimated.
const BET_SET = new Set(BET_KINDS);
const sideKey = r => `${r.game}|${r.m}|${r.side}`;
function firstStored(alerts, field, ok = () => true) {
  const xs = (alerts || []).filter(a => typeof a[field] === 'number' && Number.isFinite(a[field]) && ok(a));
  if (!xs.length) return null;
  xs.sort((a, b) => (a.ts || 0) - (b.ts || 0));
  return xs[0][field];
}
function fillQuote(p, alerts) {
  if (p.price == null) {
    const price = firstStored(alerts, 'price', a => Math.abs(a.price) >= 100);
    if (price != null) p.price = price;
  }
  if (p.fair == null) {
    const fair = firstStored(alerts, 'fair', a => a.fair > 0 && a.fair < 1);
    if (fair != null) p.fair = r3(fair);
  }
  if (p.clv == null) {
    const clv = firstStored(alerts, 'clv');
    if (clv != null) p.clv = r3(clv);
    else {
      const row = (alerts || []).filter(a => typeof a.fair === 'number' && typeof a.close === 'number').sort((a, b) => (a.ts || 0) - (b.ts || 0))[0];
      if (row) p.clv = r3(row.close - row.fair);
    }
  }
  if (p.result != null && p.units == null && typeof p.price === 'number') {
    p.units = p.result === 0 ? 0 : p.result > 0 ? r3(payout(p.price)) : -1;
  }
}
function migrateLedger(S) {
  S.picks ||= {};
  S.sharpContext ||= {};
  const by = {};
  for (const a of S.alerts || []) if (a && a.game && a.m && a.side) (by[sideKey(a)] ||= []).push(a);
  for (const [k, p] of Object.entries(S.picks)) {
    if (!Array.isArray(p.kindsLegacy)) p.kindsLegacy = (p.kinds || []).slice();
    const next = p.kindsLegacy.filter(x => BET_SET.has(x));
    const hadSharp = p.kindsLegacy.includes('sharp');
    if (hadSharp && p.sig && p.sig.sharp && !p.context) p.context = p.sig.sharp;
    if (!next.length) {
      const row = { ...p, kinds: p.kindsLegacy.slice(), dropped: true, reason: 'sharp-only' };
      fillQuote(row, by[k] || []);
      S.sharpContext[k] = row;
      delete S.picks[k];
      continue;
    }
    p.kinds = next;
    p.sharpContext = hadSharp || undefined;
    if (p.sig && typeof p.sig === 'object') p.sig = Object.fromEntries(next.filter(kk => p.sig[kk]).map(kk => [kk, p.sig[kk]]));
    fillQuote(p, by[k] || []);
  }
  flagConflicts(S.picks);
  S.ledgerV = 3;
}
const EF_KIND = { steam: 'line', split: 'money', sharp: 'sharp', cross: 'sharp', behind: 'behind' };
const OPP_SIDE = { home: 'away', away: 'home', over: 'under', under: 'over' };
function quoteOf(row, alerts) {
  const als = alerts || [];
  let price = typeof row.price === 'number' ? row.price : null;
  if (price == null) price = firstStored(als, 'price', a => Math.abs(a.price) >= 100);
  let clv = typeof row.clv === 'number' ? row.clv : null;
  if (clv == null) {
    clv = firstStored(als, 'clv');
    if (clv == null) {
      const both = als.filter(a => typeof a.fair === 'number' && typeof a.close === 'number').sort((a, b) => (a.ts || 0) - (b.ts || 0))[0];
      if (both) clv = r3(both.close - both.fair);
    }
  }
  const res = row.result != null ? row.result : null;
  let units = typeof row.units === 'number' ? row.units : null;
  if (units == null && price != null && res != null) units = res === 0 ? 0 : res > 0 ? r3(payout(price)) : -1;
  return { price, clv, units };
}
function packRec(rows) {
  let w = 0, l = 0, p = 0, units = 0, unitsN = 0, clv = 0, clvN = 0, beat = 0;
  for (const r of rows) {
    const v = r.res > 0 ? 1 : r.res < 0 ? -1 : 0;
    if (v > 0) w++; else if (v < 0) l++; else p++;
    if (typeof r.units === 'number') { units += r.units; unitsN++; }
    if (r.clvs && r.clvs.length) {
      const c = r.clvs.reduce((a, b) => a + b, 0) / r.clvs.length;
      clv += c; clvN++; if (c > 0) beat++;
    }
  }
  return { n: rows.length, w, l, p, units: unitsN ? r3(units) : null, unitsN, clv: clvN ? r3(clv / clvN) : null, clvN, beat };
}
// The record the page shows. `legacy` counts sharp as a signal (the old
// rule, including "the other side had as many"). `rows` is the bet record:
// sharp removed, sharp-only picks gone, both sides flagged and held out of
// the agree buckets. Sharp context is every row that had sharp money.
function assembleLedger(picks, alerts, sharpContext) {
  const aq = {};
  for (const a of alerts || []) if (a && a.m && a.side) (aq[sideKey(a)] ||= []).push(a);
  const grouped = new Map();
  for (const r of alerts || []) {
    const kind = EF_KIND[r.type];
    if (!kind || !r.m || !r.side) continue;
    const d = sideKey(r);
    let c = grouped.get(d);
    if (!c) {
      c = { game: r.game, gameLbl: r.gameLbl, start: r.start, sport: r.sport, m: r.m, side: r.side, kinds: new Set(), res: 0, graded: false, hline: r.hline ?? null, line: r.line ?? null, alerts: [] };
      grouped.set(d, c);
    }
    c.kinds.add(kind); c.alerts.push(r);
    if (r.result != null) { c.graded = true; c.res += r.result; }
    if (r.hline != null) c.hline = r.hline;
    if (r.line != null) c.line = r.line;
  }
  const src = [...(picks || [])];
  for (const r of sharpContext || []) {
    if (!r || !r.dropped) continue;
    if (src.some(p => p.game === r.game && p.m === r.m && p.side === r.side)) continue;
    src.push(r);
  }
  const gamesWithPick = new Set(src.map(r => r.game));
  const n = [...grouped.values()].filter(r => !gamesWithPick.has(r.game));
  for (const r of src) {
    const u = grouped.get(sideKey(r));
    const kinds = new Set(r.kindsLegacy || r.kinds || []);
    const q = quoteOf(r, [...(aq[sideKey(r)] || []), ...((u && u.alerts) || [])]);
    const res = r.result != null ? r.result : (u && u.graded ? (u.res > 0 ? 1 : u.res < 0 ? -1 : 0) : null);
    n.push({
      game: r.game, gameLbl: r.gameLbl, start: r.start, sport: r.sport, m: r.m, side: r.side,
      kinds, res: res == null ? 0 : res, graded: res != null, hline: r.hline ?? (u && u.hline) ?? null, line: r.line ?? (u && u.line) ?? null,
      clvs: q.clv == null ? [] : [q.clv], units: q.units, price: q.price, from: 'pick',
    });
  }
  const bySide = new Map();
  for (const r of n) {
    const k = sideKey(r), prev = bySide.get(k);
    if (!prev || r.kinds.size > prev.kinds.size) bySide.set(k, r);
  }
  const legacy = [...bySide.values()];
  for (const r of legacy) {
    const o = bySide.get(`${r.game}|${r.m}|${OPP_SIDE[r.side]}`);
    r.contested = !!(o && o.kinds.size >= r.kinds.size);
  }
  const rows = [];
  for (const r of legacy) {
    const kinds = new Set([...r.kinds].filter(k => BET_SET.has(k)));
    if (!kinds.size) continue;
    rows.push({ ...r, kinds, legacyN: r.kinds.size, hadSharp: r.kinds.has('sharp'), clvs: r.clvs });
  }
  const both = {};
  for (const r of rows) (both[`${r.game}|${r.m}`] ||= new Set()).add(r.side);
  for (const r of rows) {
    r.conflict = both[`${r.game}|${r.m}`].size > 1;
    r.contested = r.conflict;
  }
  const dropped = legacy.filter(r => ![...r.kinds].some(k => BET_SET.has(k)));
  const regraded = rows.filter(r => r.legacyN !== r.kinds.size);
  const conflicts = rows.filter(r => r.conflict);
  const sharpRows = legacy.filter(r => r.kinds.has('sharp'));
  const was = {};
  for (const k of [1, 2, 3, 4]) was[k] = packRec(legacy.filter(r => r.graded && !r.contested && r.kinds.size === k));
  const nowB = {};
  for (const k of [1, 2, 3]) nowB[k] = packRec(rows.filter(r => r.graded && !r.contested && r.kinds.size === k));
  const slice = (list, pred) => packRec(list.filter(r => r.graded && pred(r)));
  const slices = {};
  const add = (name, predOld, predNew) => {
    slices[name] = { old: slice(legacy, r => !r.contested && predOld(r)), now: slice(rows, r => !r.contested && predNew(r)) };
  };
  add('overall', () => true, () => true);
  for (const sp of TOPREADS_SPORTS) add(sp, r => r.sport === sp, r => r.sport === sp);
  for (const m of ['sp', 'ml', 'tot']) add(m, r => r.m === m, r => r.m === m);
  for (const k of [1, 2, 3]) add(k + ' agree', r => r.kinds.size === k, r => r.kinds.size === k);
  const better = [];
  for (const [name, s] of Object.entries(slices)) {
    const od = s.old.w + s.old.l, nd = s.now.w + s.now.l;
    if (!od || !nd) continue;
    const or = s.old.w / od, nr = s.now.w / nd;
    if (nr > or + 1e-9) better.push({ name, old: `${s.old.w}-${s.old.l}${s.old.p ? '-' + s.old.p : ''}`, now: `${s.now.w}-${s.now.l}${s.now.p ? '-' + s.now.p : ''}`, oldN: s.old.n, nowN: s.now.n, decisions: nd });
  }
  const ex = rows => rows.slice(0, 6).map(r => ({ game: r.gameLbl, sport: r.sport, m: r.m, side: r.side, kinds: [...r.kinds].sort(), result: r.graded ? (r.res > 0 ? 1 : r.res < 0 ? -1 : 0) : null }));
  return {
    rows, legacy, was, now: nowB, slices, better,
    dropped: dropped.length, droppedGraded: dropped.filter(r => r.graded).length, droppedEx: ex(dropped),
    regraded: regraded.length, regradedGraded: regraded.filter(r => r.graded).length, regradedEx: ex(regraded),
    conflicts: conflicts.length, conflictPairs: Math.floor(conflicts.length / 2), conflictsGraded: conflicts.filter(r => r.graded).length, conflictEx: ex(conflicts),
    sharp: { ...packRec(sharpRows.filter(r => r.graded)), priced: sharpRows.filter(r => r.graded && typeof r.price === 'number').length },
  };
}
// ── graded rows are permanent ───────────────────────────────────────────
// graded = a result of 1, -1 or 0. Keys are the state keys (game|m|side) in S.picks and S.sharpContext.
const isGraded = p => p && p.result != null;
function gradedKeys(S) {
  const pick = Object.keys(S.picks || {}).filter(k => isGraded(S.picks[k]));
  const ctx = Object.keys(S.sharpContext || {}).filter(k => isGraded(S.sharpContext[k]));
  return { pick, ctx };
}
// Run before anything is written: the graded rows in S.picks (and S.sharpContext) must not go down during a refresh, and every graded key
// that was there at the start must still be somewhere in the ledger. Throws so the job fails and nothing is published.
function assertNoGradedLoss(before, S) {
  const now_ = gradedKeys(S), have = new Set([...Object.keys(S.picks || {}), ...Object.keys(S.sharpContext || {})]);
  const gone = [...before.pick, ...before.ctx].filter(k => !have.has(k));
  if (now_.pick.length < before.pick.length || now_.ctx.length < before.ctx.length || gone.length) {
    throw new Error(`graded ledger shrank during the refresh, refusing to publish: S.picks ${before.pick.length} -> ${now_.pick.length}, S.sharpContext ${before.ctx.length} -> ${now_.ctx.length}, ${gone.length} graded keys gone, e.g. ${JSON.stringify(gone.slice(0, 3))}`);
  }
}
// One-time restore of graded rows lost to the old 60-day prune (data/sharp_restore/picks_restore.json: the union of every graded row seen in the
// sharp-history snapshots and the sharp-data history). Adds a row only when its key is absent from BOTH S.picks and S.sharpContext and its snapshot id
// (game|m|side|hline|line) is not already there. It never overwrites or edits an existing row. The keys it added are kept in S.restored so
// gradePicks and stampModel leave them alone (a closed game's row must not pick up a new close, CLV or model stamp later).
const RESTORE_FILE = resolve(ROOT, 'data', 'sharp_restore', 'picks_restore.json');
const snapId = p => [p.game, p.m, p.side, p.hline ?? null, p.line ?? null].map(x => String(x)).join('|');
function loadRestore(file = RESTORE_FILE) {
  if (!existsSync(file)) return null;
  const R = JSON.parse(readFileSync(file, 'utf8'));
  if (!R || typeof R.version !== 'string' || typeof R.picks !== 'object' || typeof R.sharpContext !== 'object') throw new Error('restore file is malformed: ' + file);
  return R;
}
function mergeRestore(S, R) {
  S.picks ||= {}; S.sharpContext ||= {};
  if (!R) return { added: 0, picks: 0, sharpContext: 0, skipped: 0, done: false };
  if (S.restored && S.restored.v === R.version) return { added: 0, picks: 0, sharpContext: 0, skipped: 0, done: true };
  const ids = new Set([...Object.values(S.picks), ...Object.values(S.sharpContext)].map(snapId));
  const keys = new Set(S.restored ? S.restored.keys : []);
  const out = { added: 0, picks: 0, sharpContext: 0, skipped: 0, done: false };
  for (const part of ['picks', 'sharpContext']) {
    for (const [k, row] of Object.entries(R[part])) {
      if (!isGraded(row) || S.picks[k] || S.sharpContext[k] || ids.has(snapId(row))) { out.skipped++; continue; }
      S[part][k] = JSON.parse(JSON.stringify(row)); ids.add(snapId(row)); keys.add(k);
      out.added++; out[part]++;
    }
  }
  S.restored = { v: R.version, at: now(), keys: [...keys].sort() };
  return out;
}
const RESTORED = new WeakMap();
function restoredSet(S) {
  const ks = S && S.restored && S.restored.keys;
  let c = RESTORED.get(S);
  if (!c || c.src !== ks) { c = { src: ks, set: new Set(ks || []) }; RESTORED.set(S, c); }
  return c.set;
}
const lockedRow = (S, p) => isGraded(p) && restoredSet(S).has(sideKey(p));

// Our model's side on each read, stored on the pick so the record can say how it did when the model agreed. Stamped when the pick
// is first seen (the model file is what the repo held then, `asof` says when it was built). Rows from before this existed are
// filled once from the current model files and carry backfill:true, so they are never mistaken for a point-in-time read.
// Model agreement is shown beside the bet signals. It is not a bet signal and never counts toward an agree total.
let MODEL_IDX;
function modelIdx() { if (MODEL_IDX === undefined) { try { MODEL_IDX = loadModelIndex(ROOT); } catch { MODEL_IDX = null; } } return MODEL_IDX; }
function stampModel(S, games) {
  const idx = modelIdx(); if (!idx) return;
  learnAbbrs(idx, games);
  const G = Object.fromEntries((games || []).map(g => [g.key, g])), t = now();
  for (const p of Object.values(S.picks || {})) {
    if (p.model || lockedRow(S, p)) continue;
    const ms = modelSideFor(idx, p, G[p.game]);
    if (!ms) { if (p.model === undefined) p.model = null; continue; }
    p.model = p.start > t && !(p.ts && p.ts < t - 3600) ? { ...ms, at: t } : { ...ms, at: t, backfill: true };
  }
}
function snapPicks(S, games) {
  const t = now(); S.picks ||= {};
  for (const p of Object.values(S.picks)) p.frozen = true;   // a stored row is the first sight we still have
  for (const e of games) {
    if (e.start <= t || !TOPREADS_SPORTS.has(e.sport)) continue;
    for (const m of ['sp', 'tot', 'ml']) {
      const { out, hl } = cardSignals(e, m), by = {};
      for (const k of BET_KINDS) if (out[k]) (by[out[k].side] ||= []).push(k);
      for (const [side, kinds] of Object.entries(by)) {
        const key = `${e.key}|${m}|${side}`, old = S.picks[key];
        if (old) { old.frozen = true; continue; }          // first sight stands, including legacy peak rows
        const q = entryQuote(e, m, side);
        S.picks[key] = { game: e.key, gameLbl: `${e.away.abbr || e.away.short} @ ${e.home.abbr || e.home.short}`, sport: e.sport, start: e.start, m, side,
          hline: m === 'sp' ? hl : null, line: m === 'tot' ? hl : null, kinds, sig: Object.fromEntries(kinds.map(k => [k, out[k].txt])),
          ts: t, price: q.price, fair: q.fair, frozen: true,
          context: out.sharp && out.sharp.side === side ? out.sharp.txt : null, result: null };
      }
    }
  }
  flagConflicts(S.picks);
  stampModel(S, games);
  // Only a stale UNGRADED row ages out. A graded row is the permanent record and stays forever (the 60-day cut used to delete graded picks,
  // which shrank the site record every day from 2026-12-09 and made the sharp-history snapshot guard refuse). S.sharpContext is never pruned.
  for (const [k, p] of Object.entries(S.picks)) if (p.start < t - 60 * DAY && p.result == null) delete S.picks[k];
}

// ── Pinnacle lead, every sport ───────────────────────────────────────────
// Does Pinnacle lead the recreational books? The NFL scoreboard (data/game_line_history.json)
// only covers NFL, so this logs the same test for every sport this poller sees. Per game and
// market (spread / total), the FIRST read 3h+ before kickoff where Pinnacle's line sits half a
// point or more off the median of the rec books, and the rec median on the last read before
// kickoff. The page grades it: did the rec books move toward Pinnacle?
function snapLead(S, games) {
  const t = now(); S.lead ||= {};
  for (const e of games) {
    if (e.start <= t || !e.pin || !e.soft) continue;
    for (const m of ['sp', 'tot']) {
      const pl = e.pin[m]?.line; if (pl == null) continue;
      const ls = Object.values(e.soft).map(v => v[m]?.line).filter(x => x != null).sort((a, b) => a - b);
      if (ls.length < 2) continue;
      const med = ls[Math.floor(ls.length / 2)];
      const L = (S.lead[`${e.key}|${m}`] ||= { game: e.key, sport: e.sport, m, start: e.start });
      L.start = e.start;
      if (!L.first && Math.abs(pl - med) >= 0.5 && e.start - t >= 3 * H) { const ml = modelLine(e); L.first = { ts: t, b: pl, r: med, ...(ml ? { mm: ml.mm, mt: ml.mt } : {}) }; }
      if (L.first) L.close = { ts: t, r: med };
    }
  }
  for (const [k, L] of Object.entries(S.lead)) if (L.start < t - 60 * DAY) delete S.lead[k];
}
function gradePicks(S) {
  const t = now();
  // sharpContext rows left the bet ledger but stay graded: a play dropped while still pending must keep getting its raw result
  for (const p of [...Object.values(S.picks || {}), ...Object.values(S.sharpContext || {})]) {
    const G = S.games[p.game]; if (!G || p.start > t || lockedRow(S, p)) continue;
    if (p.close == null && G.ladder && p.fair != null) {
      const P = { ml: G.ladder.ml, spL: G.ladder.sp, totL: G.ladder.tot };
      const f = fairNow(P, p);
      if (f != null) { p.close = r3(f); p.clv = r3(f - p.fair); }
    }
    if (!G.final || p.result != null) continue;
    const { home, away } = G.final; let v;
    if (p.m === 'ml') v = home === away ? 0 : (home > away) === (p.side === 'home') ? 1 : -1;
    else if (p.m === 'sp' && p.hline != null) { const d = home + p.hline - away, r = p.side === 'home' ? d : -d; v = r > 0 ? 1 : r < 0 ? -1 : 0; }
    else if (p.m === 'tot' && p.line != null) { const d = home + away - p.line, r = p.side === 'over' ? d : -d; v = r > 0 ? 1 : r < 0 ? -1 : 0; }
    if (v == null) continue;
    p.result = v;
    p.units = v === 0 ? 0 : p.price == null ? null : v > 0 ? r3(payout(p.price)) : -1;
  }
}

// ── build the page payload ──────────────────────────────────────────────
function payload(S, byGame, W, status) {
  const t = now();
  const games = [];
  for (const g of byGame) {
    const G = S.games[g.key] || {}, P = g._P, pm = g._pm, K = g._k;
    const tapeSum = (tape, since, filt = () => true) => {
      const o = {};
      for (const x of tape || []) if (x.ts >= since && filt(x)) { const k = x.m + ':' + x.side; o[k] = (o[k] || 0) + x.usd; }
      return o;
    };
    const flow = {
      pmAll: tapeSum(G.pm, t - DAY), pmBig: tapeSum(G.pm, t - DAY, x => x.usd >= 1000),
      sharp: tapeSum(G.pm, t - DAY, x => x.cls === 'sharp'), dull: tapeSum(G.pm, t - DAY, x => x.cls === 'dull'),
      sharp2h: tapeSum(G.pm, t - 2 * H, x => x.cls === 'sharp'),
      kalBig: tapeSum(G.kal, t - DAY, x => x.usd >= 1000),
      novBig: tapeSum(G.nov, t - DAY, x => x.usd >= 1000), novAll: tapeSum(G.nov, t - DAY),
    };
    const tickets = [...(G.pm || []).filter(x => x.usd >= 1000 || x.cls === 'sharp').map(x => ({ ...x, src: 'PM' })), ...(G.kal || []).filter(x => x.usd >= 2000).map(x => ({ ...x, src: 'Kalshi' })), ...(G.nov || []).filter(x => x.usd >= 1000).map(x => ({ ...x, src: 'Novig' }))]
      .filter(x => x.ts > t - 2 * DAY).sort((a, b) => b.ts - a.ts).slice(0, 40)
      .map(({ w, id, ...x }) => ({ ...x, w: w ? w.slice(0, 6) + '…' + w.slice(-4) : null, rec: w && WREC[g.sport]?.[w] ? WREC[g.sport][w] : null }));
    // Per-account rollup over the same 24h as flow.sharp, so the game page's money bar adds up
    // to the sharp net it headlines (the 40-row ticket tape above is too short for that).
    const A = {};
    for (const x of G.pm || []) {
      if (x.ts < t - DAY || !x.w) continue;
      const k = x.w + '|' + x.m + ':' + x.side, a = A[k] ||= { w: x.w, who: x.who || null, cls: x.cls || null, m: x.m, side: x.side, usd: 0, n: 0, last: 0 };
      a.usd += x.usd; a.n++; a.last = Math.max(a.last, x.ts);
    }
    for (const [k, v] of Object.entries(flow.kalBig)) { const [m, side] = k.split(':'); A['kal|' + k] = { w: null, who: 'Kalshi big tickets', cls: null, m, side, usd: v, n: (G.kal || []).filter(x => x.ts >= t - DAY && x.usd >= 1000 && x.m === m && x.side === side).length, last: 0, src: 'Kalshi' }; }
    for (const [k, v] of Object.entries(flow.novBig)) { const [m, side] = k.split(':'); A['nov|' + k] = { w: null, who: 'Novig big tickets', cls: null, m, side, usd: v, n: (G.nov || []).filter(x => x.ts >= t - DAY && x.usd >= 1000 && x.m === m && x.side === side).length, last: 0, src: 'Novig' }; }
    const rolled = Object.values(A).sort((a, b) => b.usd - a.usd);
    const accts = [...rolled.filter(a => a.cls === 'sharp'), ...rolled.filter(a => a.cls !== 'sharp' && a.usd >= 1000).slice(0, 16)]
      .map(({ w, ...a }) => ({ ...a, usd: Math.round(a.usd), w: w ? w.slice(0, 6) + '…' + w.slice(-4) : null, rec: w && WREC[g.sport]?.[w] ? WREC[g.sport][w] : null }));
    games.push({
      key: g.key, sport: g.sport, start: g.start, status: g.status, away: g.away, home: g.home, bets: g.bets, accts,
      props: G.props ? Object.values(G.props).filter(r => r.usd[0] + r.usd[1] >= 100).sort((a, b) => (b.usd[0] + b.usd[1]) - (a.usd[0] + a.usd[1])).slice(0, 40).map(({ cur, vol, ...r }) => r) : null,
      kprops: g._kp || null, flowH: flowHours(G, g.start, t), model: vaultModel(g),
      splits: g.splits, open: g.open, consensus: g.consensus, soft: g.soft,
      pin: P ? { ml: P.ml, sp: P.sp, tot: P.tot, lim: P.lim } : null,
      pinHist: (G.pin || []).map(s => [s.ts, s.ml ?? null, s.sp ?? null, s.spP ?? null, s.tot ?? null, s.oP ?? null]),
      splitHist: G.split || [],
      pm: pm ? { slug: pm.slug, vol: pm.vol, vol24: pm.vol24, px: Object.fromEntries(Object.entries(pm.mk).filter(([, v]) => v).map(([k, v]) => [k, { line: v.line, outs: v.outs, px: v.px, vol: Math.round(v.vol) }])) } : null,
      kal: K || null, nov: g._nov || null, flow, tickets, behind: G.behind || [], stale: G.stale || [], final: G.final || null,
      xref: freeRefs(g),
    });
  }
  games.sort((a, b) => a.start - b.start);
  // Sharp side at kickoff: every game with a sharp read, graded once final.
  const sigRec = [];
  for (const [k, G] of Object.entries(S.games)) {
    if (!G.sig || !G.meta) continue;
    const f = G.final, m = G.meta;
    sigRec.push({ key: k, sport: m.sport, game: `${m.away.abbr} @ ${m.home.abbr}`, start: m.start, sharp: G.sig.sharp, sharpN: G.sig.sharpN, crowd: G.sig.crowd, home_p: G.sig.home_p,
      final: f ? [f.away, f.home] : null, src: 'watch' });
  }
  for (const [k, G] of Object.entries(S.games)) {          // spread / total reads, same record shape plus m + line
    if (!G.meta) continue;
    for (const [m, key] of [['sp', 'sigSp'], ['tot', 'sigTot']]) {
      const x = G[key]; if (!x) continue;
      const f = G.final, mt = G.meta;
      sigRec.push({ key: k, sport: mt.sport, game: `${mt.away.abbr} @ ${mt.home.abbr}`, start: mt.start, m, line: x.line, sharp: x.sharp, sharpN: x.sharpN, crowd: x.crowd, home_p: x.p,
        final: f ? [f.away, f.home] : null, src: 'watch' });
    }
  }
  // NFL before the watch existed: fetch-polymarket's signal log (Weeks 1-3
  // backfilled from the tape, sharp list with the game itself held out).
  try {
    const L = JSON.parse(readFileSync(resolve(ROOT, 'data', 'pm_signal_log.json'), 'utf8')).games || {};
    const BR = JSON.parse(readFileSync(resolve(ROOT, 'data', 'bet_results.json'), 'utf8')).games || [];
    const born = S.born || now();
    const sc = {}; for (const g of BR) if (g.home_score != null) sc[`${g.season}|${g.away}|${g.home}`] = [g.away_score, g.home_score];
    for (const e of Object.values(L)) {
      const st = Math.floor(Date.parse(e.commence) / 1000), r = e.last || {};
      if (!(st < born) || r.sharp == null) continue;
      sigRec.push({ sport: 'nfl', game: `${e.away} @ ${e.home}`, start: st, sharp: r.sharp, sharpN: r.sharpN, crowd: r.crowd, home_p: r.home_p,
        final: sc[`${e.commence.slice(0, 4)}|${e.away}|${e.home}`] || null, src: 'log' });
    }
  } catch (e) { /* no log */ }
  sigRec.sort((a, b) => b.start - a.start);
  const alerts = S.alerts.filter(a => a.ts > t - 10 * DAY).sort((a, b) => b.ts - a.ts).slice(0, 1500);
  // Sharp Accounts page: each sharp wallet's own buys + current holdings.
  const accounts = Object.entries(S.acct || {}).filter(([, A]) => A.trades.length || A.pos.length).map(([w, A]) => {
    const recs = Object.values(WREC).map(r => r[w]).filter(Boolean);
    const rec = recs.sort((a, b) => b.n - a.n)[0] || null;
    // Record in every sport the wallet has been scored in (not only the sport where it earned a sharp or dull label).
    const recSp = {};
    for (const [sk, M] of Object.entries(WALL)) { const e = M?.[w]; if (e) recSp[sk] = e.rec; }
    const b24 = A.trades.filter(x => x.ts > t - DAY && x.side === 'BUY');
    return { w, who: A.who, rec, recSp, last: A.trades[0]?.ts || 0, n7: A.trades.length, buy24: b24.reduce((s, x) => s + x.usd, 0), n24: b24.length,
      trades: A.trades.slice(0, 25).map(({ ts, side, usd, px, title, slug, out }) => ({ ts, side, usd, px, title, slug, out })), pos: A.pos.map(({ ev, ...x }) => x), posVal: A.pos.reduce((s, x) => s + x.val, 0), stats: A.stats ? { all: A.stats.all, sp: A.stats.sp, days: A.stats.days, capped: A.stats.capped, hist: A.stats.hist } : null };
  }).filter(a => a.last > t - 7 * DAY || a.pos.length).sort((a, b) => b.buy24 - a.buy24 || b.last - a.last).slice(0, 80);
  return { generated: new Date().toISOString(), ts: t, status, wallets: W, games, alerts, accounts, sigRec, sigBig: Object.fromEntries(Object.entries(SPORTS).map(([k, c]) => [k, c.sigBig])) };
}

function writeSplit(dir, P) {
  const heavy = ['splitHist', 'tickets', 'pinHist', 'flowH', 'props', 'kprops', 'soft'];
  const games = (P.games || []).map(g => { const slim = { ...g }; for (const k of heavy) delete slim[k]; return slim; });
  const summary = {
    generated: P.generated, ts: P.ts, status: P.status, wallets: P.wallets, sig: P.sig, sigBig: P.sigBig,
    games, picks: P.picks, lead: P.lead, sigRec: P.sigRec, ledger: P.ledger, sharpContext: P.sharpContext, split: true,
    alerts: [], accounts: [],
  };
  writeFileSync(resolve(dir, 'summary.json'), JSON.stringify(summary));
  writeFileSync(resolve(dir, 'alerts.json'), JSON.stringify({ ts: P.ts, alerts: P.alerts || [] }));
  writeFileSync(resolve(dir, 'accounts.json'), JSON.stringify({ ts: P.ts, accounts: P.accounts || [] }));
  writeFileSync(resolve(dir, 'props.json'), JSON.stringify({ ts: P.ts, props: P.props || null, propRecord: P.propRecord || null }));
  writeFileSync(resolve(dir, 'reads.json'), JSON.stringify({ ts: P.ts, picks: P.picks || [], lead: P.lead || [], sigRec: P.sigRec || [], ledger: P.ledger || null }));
  const gdir = resolve(dir, 'g');
  mkdirSync(gdir, { recursive: true });
  for (const g of P.games || []) {
    const extra = { key: g.key, ts: P.ts };
    for (const k of heavy) if (g[k] != null) extra[k] = g[k];
    writeFileSync(resolve(gdir, g.key.replace(/[^a-zA-Z0-9]+/g, '_') + '.json'), JSON.stringify(extra));
  }
}

// ── main ────────────────────────────────────────────────────────────────
async function pollOnce() {
  mkdirSync(DIR, { recursive: true });
  const S = loadState(); S.born ||= now(); S._new = []; S.prevPoll = S.lastPoll || 0; S.lastPoll = now();
  migrateLedger(S);
  const rs = mergeRestore(S, loadRestore());
  if (rs.added) { migrateLedger(S); log(`restore: added ${rs.added} graded rows (${rs.picks} picks, ${rs.sharpContext} sharpContext), ${rs.skipped} already present`); }
  const gradedBefore = gradedKeys(S);
  saveState(S);
  const status = {}, all = [], walletInfo = {};
  // Accounts are scored per sport, but skill travels: NFL-sharp accounts beat
  // the CFB close by +2.2%/trade (194 trades, t 7, 2026 season). So an account
  // with no record in this sport borrows its sharp label from another sport.
  const OWN = Object.fromEntries(Object.entries(SPORTS).map(([sk, c]) => [sk, loadWallets(c.wallets)]));
  for (const [sk, o] of Object.entries(OWN)) WALL[sk] = o.all;
  const allSharp = [...new Set(Object.values(OWN).flatMap(o => [...o.sharp]))];
  const T0 = Date.now(), lap = (st, k, p) => p.finally(() => { (st.ms ||= {})[k] = Math.round((Date.now() - T0) / 1000); });   // seconds since poll start, per source: what a Refresh click is actually waiting on
  if (ARG.quick && now() - (S.lastWallet || 0) < 15 * 60) { status.accounts = 'skipped (quick)'; } else S.lastWallet = now();
  if (status.accounts == null) await lap(status, 'accounts', walletPoll(S, allSharp).catch(e => { status.accounts = 'error: ' + e.message; }));
  for (const [sk, cfg] of Object.entries(SPORTS)) {
    if (ONLY && !ONLY.has(sk)) continue;
    const st = status[sk] = {};
    const own = OWN[sk], W = { sharp: new Set(own.sharp), dull: new Set(own.dull), rec: { ...own.rec }, n: own.n, generated: own.generated };
    // CBB borrows from the other sports but does not lend: the cross-sport test (docs/retro/sharp-money-study.md) only covered
    // NFL-labelled accounts on CFB and NBA, so a CBB label never changes an NFL, CFB or NBA read until that is tested.
    for (const [ok, o] of Object.entries(OWN)) if (ok !== sk && !SPORTS[ok].noLend) for (const w of o.sharp) {
      if (own.rec[w] || own.dull.has(w)) continue;
      W.sharp.add(w); W.rec[w] = o.rec[w];
    }
    WREC[sk] = W.rec;
    walletInfo[sk] = { sharp: own.sharp.size, borrowed: W.sharp.size - own.sharp.size, dull: W.dull.size, scored: W.n, generated: W.generated };
    let games = [];
    try { games = await actionGames(sk, cfg); st.action = games.length; } catch (e) { st.action = 'error: ' + e.message; }
    if (!games.length) { st.games = 0; await finals(sk, cfg, S).catch(() => {}); continue; }
    const [P, PM, K, NV] = await Promise.all([
      lap(st, 'pinnacle', pinnacle(cfg, games).catch(e => { st.pinnacle = 'error: ' + e.message; return new Map(); })),
      lap(st, 'polymarket', polymarket(sk, cfg, games, S, W).catch(e => { st.polymarket = 'error: ' + e.message; return new Map(); })),
      lap(st, 'kalshi', kalshi(sk, cfg, games, S).catch(e => { st.kalshi = 'error: ' + e.message; return new Map(); })),
      lap(st, 'novig', novig(sk, cfg, games, S).catch(e => { st.novig = 'error: ' + e.message; return new Map(); })),
    ]);
    st.pinnacle ??= P.size; st.polymarket ??= PM.size; st.kalshi ??= K.size; st.novig ??= NV.size; st.games = games.length;
    const KP = await kalshiProps(sk, games, K).catch(e => { st.kalshiProps = 'error: ' + e.message; return new Map(); });
    const KX = await kalshiLines(sk, cfg, games, K).catch(e => { st.kalshiLines = 'error: ' + e.message; return new Map(); });
    st.kalshiLines ??= KX.size;
    for (const g of games) g._kx = KX.get(g) || null;
    if (cfg.espnTeams) st.espnTeams = await espnTeams(sk, cfg, games).catch(e => 'error: ' + e.message);
    for (const g of games) g._kp = KP.get(g) || null;
    for (const g of games) {
      g._P = P.get(g) || null; g._pm = PM.get(g) || null; g._k = K.get(g) || null; g._nov = NV.get(g) || null;
      analyse(sk, cfg, g, g._P, g._pm, g._k, S, W);
      all.push(g);
    }
    await finals(sk, cfg, S).catch(() => {});
  }
  grade(S);
  // forget games a week after they start
  const t = now();
  for (const [k, G] of Object.entries(S.games)) if (G.meta && G.meta.start < t - 7 * DAY) delete S.games[k];
  S.alerts = S.alerts.filter(a => a.ts > t - 60 * DAY);
  // Backfill: a 'behind' alert logged before the move record existed gets it from its game's stored Pinnacle history, cut at the
  // alert's own time. One consistency check (the rebuilt chance must match the alert's stored fair to 2 points) so a row that is
  // not the price the alert used stays null. Idempotent: once an alert has the key it is never touched again.
  for (const a of S.alerts) if (a.type === 'behind' && !('move' in a)) {
    const mv = pinMove(S.games[a.game]?.pin, a.m, a.side, a.m === 'sp' ? a.hline : a.line, a.ts);
    a.move = mv && a.fair != null && Math.abs(mv.p1 - a.fair) <= 0.02 ? mv : null;
  }
  const fresh = S._new; delete S._new;
  const P = payload(S, all, { ...walletInfo }, status);
  migrateLedger(S);
  snapPicks(S, P.games); gradePicks(S); migrateLedger(S);
  assertNoGradedLoss(gradedBefore, S);
  P.picks = Object.values(S.picks);
  P.sharpContext = Object.values(S.sharpContext || {}).filter(r => r.dropped).map(({ sig, ...r }) => r);
  const led = assembleLedger(P.picks, P.alerts.filter(a => TOPREADS_SPORTS.has(a.sport)), P.sharpContext);
  const { rows, legacy, ...pub } = led;
  P.ledger = pub;
  snapLead(S, P.games); P.lead = Object.values(S.lead).filter(x => x.first);
  saveState(S);
  // `sig` changes only when something a viewer would see changes.
  // Props page: Pinnacle / books / Kalshi / Novig at the same line. Optional, never blocks the poll.
  try {
    const rj = f => { try { return JSON.parse(readFileSync(f, 'utf8')); } catch { return null; } };
    const nv = rj(resolve(DIR, 'novig_props.json')) || rj(resolve(ROOT, 'data', 'novig_props.json'));
    // The run's own fresh copies (refreshed just before this poll) win over the repo's, which can be hours old: take the newer stamp.
    const newer = (name, stamp) => { const a = rj(resolve(DIR, name)), b = rj(resolve(ROOT, 'data', name)); return !a ? b : !b ? a : (Date.parse(stamp(a)) || 0) >= (Date.parse(stamp(b)) || 0) ? a : b; };
    const feed = newer('lineup-feed.json', x => x.vegas_meta?.props_pp_generated || x.generated);
    const kal = newer('kalshi_props.json', x => x.generated);
    const shift = rj(resolve(ROOT, 'data', 'prop_line_shift.json'));
    P.props = buildPropsBoard({ feed, kalshi: kal, novig: nv, shift });
    // Track every fresh +EV call: logged at first sighting, closing price + box-score settlement later.
    const lf = resolve(DIR, 'prop_plays.json');
    const ledger = trackPlays({ board: P.props, feed, games: P.games, ledger: loadLedger(lf), stats: overlayEspn(rj(resolve(ROOT, 'data', `nflverse_stats_${feed?.season}.json`)), rj(resolve(ROOT, 'data', `espn_player_stats_${feed?.season}.json`))), nowS: now(), shift, probe: makeModelProbe(feed) });
    writeFileSync(lf, JSON.stringify(ledger));
    P.propRecord = recordOf(ledger);
  } catch (e) { log('props board failed', e.message); }
  P.sig = createHash('sha1').update(String(P.alerts.length) + ':' + (P.alerts[0]?.id || '') + ':' + all.map(g => (S.games[g.key]?.pin || []).length + '/' + (S.games[g.key]?.split || []).length).join(',')).digest('hex').slice(0, 12);
  writeFileSync(OUT, JSON.stringify(P));
  writeSplit(DIR, P);
  writeFileSync(resolve(DIR, 'new_alerts.json'), JSON.stringify(fresh));
  log(new Date().toISOString(), JSON.stringify(status), `${fresh.length} new alerts`);
  for (const a of fresh.slice(0, 12)) log('  +', a.sport, a.type, a.gameLbl, '·', a.text);
  return fresh;
}

function selftestPicks() {
  const t0 = now();
  const e = {
    key: 'nfl:1', sport: 'nfl', start: t0 + 3600,
    away: { abbr: 'A', short: 'Away' }, home: { abbr: 'H', short: 'Home' },
    pin: { sp: { line: -3, home: -110, away: -110 }, ml: { home: -150, away: 130 } },
    open: { sp: { line: -1.5, home: -110, away: -110 }, ml: { home: -150, away: 130 } },
    splits: { sp: { home: { t: 40, m: 55 }, away: { t: 60, m: 45 } } },
    flow: { sharp: { 'sp:home': 8000, 'sp:away': 500, 'ml:home': 1200 } },
    behind: [],
  };
  const S = { picks: {}, games: {} };
  snapPicks(S, [e]);
  const p = S.picks['nfl:1|sp|home'];
  if (!p || p.kinds.includes('sharp') || p.kinds.length !== 2) throw new Error('bet signals only: ' + JSON.stringify(p));
  if (p.price !== -110 || p.fair == null || !p.frozen) throw new Error('missing entry quote ' + JSON.stringify(p));
  if (S.picks['nfl:1|ml|home']) throw new Error('a $1.2k sharp net must not create a pick');
  const ts = p.ts, kinds = p.kinds.slice();
  e.behind = [{ m: 'sp', side: 'home', book: 'DraftKings', price: -105, ev: 0.04 }];
  snapPicks(S, [e]);
  if (S.picks['nfl:1|sp|home'].ts !== ts || S.picks['nfl:1|sp|home'].kinds.join() !== kinds.join()) throw new Error('pick was overwritten');
  S.picks['nfl:1|sp|away'] = { game: 'nfl:1', m: 'sp', side: 'away', start: e.start, kinds: ['line'], result: null };
  flagConflicts(S.picks);
  if (!S.picks['nfl:1|sp|home'].conflict || !S.picks['nfl:1|sp|away'].conflict) throw new Error('both sides should conflict');
  const g = S.picks['nfl:1|sp|home'];
  g.start = t0 - 10; g.fair = 0.5; g.hline = -3;
  S.games['nfl:1'] = { final: { home: 24, away: 17 }, ladder: { ml: { home: -160, away: 140 }, sp: { '-3': [-120, 100] }, tot: {} } };
  gradePicks(S);
  if (g.result !== 1 || !(g.units > 0.9 && g.units < 0.92) || typeof g.clv !== 'number') throw new Error('grade ' + JSON.stringify({ result: g.result, units: g.units, clv: g.clv }));
  // legacy peak row: freeze, do not stamp a new price over the missing one
  S.picks['nfl:9|ml|away'] = { game: 'nfl:9', m: 'ml', side: 'away', start: t0 + 100, kinds: ['sharp', 'line'], ts: 1, result: null };
  snapPicks(S, [{ ...e, key: 'nfl:9', start: t0 + 100 }]);
  const leg = S.picks['nfl:9|ml|away'];
  if (!leg.frozen || leg.price != null || leg.kinds[0] !== 'sharp') throw new Error('legacy row changed ' + JSON.stringify(leg));
  const M = { picks: {
    'a|sp|home': { game: 'a', m: 'sp', side: 'home', sport: 'nfl', gameLbl: 'A @ B', kinds: ['sharp', 'line'], result: 1, sig: { sharp: 'ctx', line: 'moved' } },
    'a|sp|away': { game: 'a', m: 'sp', side: 'away', sport: 'nfl', gameLbl: 'A @ B', kinds: ['money'], result: -1 },
    'b|ml|home': { game: 'b', m: 'ml', side: 'home', sport: 'cfb', gameLbl: 'C @ D', kinds: ['sharp'], result: -1 },
  }, alerts: [{ game: 'a', m: 'sp', side: 'home', type: 'behind', price: -110, fair: 0.5, close: 0.55, clv: 0.05, ts: 1, result: 1 }], sharpContext: {} };
  migrateLedger(M);
  const home = M.picks['a|sp|home'];
  if (!home || home.kinds.join() !== 'line' || home.kindsLegacy.join() !== 'sharp,line') throw new Error('sharp not stripped ' + JSON.stringify(home));
  if (home.price !== -110 || !(home.units > 0.9 && home.units < 0.92) || home.clv !== 0.05) throw new Error('quote not copied ' + JSON.stringify(home));
  if (!home.conflict || !M.picks['a|sp|away'].conflict) throw new Error('both sides not flagged');
  if (M.picks['b|ml|home'] || !M.sharpContext['b|ml|home'] || !M.sharpContext['b|ml|home'].dropped) throw new Error('sharp-only pick still in the bet ledger');
  migrateLedger(M);
  if (M.picks['a|sp|home'].kindsLegacy.join() !== 'sharp,line' || M.picks['a|sp|home'].kinds.join() !== 'line') throw new Error('second migrate rewrote history');
  M.sharpContext['p|ml|home'] = { game: 'p', m: 'ml', side: 'home', start: 1, kinds: ['sharp'], dropped: true, result: null };
  M.games = { p: { final: { home: 3, away: 1 } } };
  gradePicks(M);
  if (M.sharpContext['p|ml|home'].result !== 1) throw new Error('a dropped pending play must still be graded');
  delete M.sharpContext['p|ml|home'];
  const led = assembleLedger(Object.values(M.picks), M.alerts, Object.values(M.sharpContext));
  if (led.slices.overall.now.n !== 0) throw new Error('conflict counted in the bet record ' + JSON.stringify(led.slices.overall.now));
  if (led.dropped !== 1 || led.sharp.w !== 1 || led.sharp.l !== 1) throw new Error('sharp context ' + JSON.stringify({ dropped: led.dropped, sharp: led.sharp }));
  // model side: stamped at first sight against the read's own line, never on a sharp-only row, backfill flagged on old rows
  MODEL_IDX = { nfl: [{ key: 'nfl:1', home: 'H', away: 'A', kick: t0 + 3600, model_margin: 6 }], cfb: [], nba: null, logos: {}, tot: new Map(), abbr2id: {}, asof: { nfl: 'x' } };
  const S2 = { picks: {}, games: {} };
  snapPicks(S2, [e]);
  const mp = S2.picks['nfl:1|sp|home'].model;
  // home spread -3 and model margin +6: home covers by 3 on the model's number, which is a strong edge
  if (!mp || mp.side !== 'home' || mp.edge !== 3 || !mp.strong || mp.backfill) throw new Error('model side not stamped ' + JSON.stringify(mp));
  S2.picks['nfl:1|sp|home'].ts = t0 - 7200; delete S2.picks['nfl:1|sp|home'].model;
  stampModel(S2, [e]);
  if (!S2.picks['nfl:1|sp|home'].model.backfill) throw new Error('old row must be flagged backfill');
  // dropBadBookLines: drops flipped/wrong-period BetMGM moneylines while keeping real behind-Pinnacle prices
  const nbaBooks = {
    15: { ml: { home: -151, away: 126 } },
    68: { ml: { home: -149, away: 126 } },
    69: { ml: { home: -154, away: 130 } },
    71: { ml: { home: -177, away: 140 } },
    79: { ml: { home: -153, away: 128 } },
    75: { ml: { home: -115, away: -105 } },
  };
  dropBadBookLines(nbaBooks);
  if (nbaBooks[75].ml) throw new Error('outlier BetMGM -115/-105 should be dropped');
  if (!nbaBooks[68].ml || !nbaBooks[69].ml) throw new Error('in-market US books should be kept');
  const flipped = { 15: { ml: { home: -214, away: 185 } }, 75: { ml: { home: 135, away: -160 } } };
  dropBadBookLines(flipped);
  if (flipped[75].ml) throw new Error('flipped-favorite ML should be dropped even without other books');
  const validBehind = {
    15: { ml: { home: -165, away: 142 } },
    68: { ml: { home: -148, away: 128 } },
    69: { ml: { home: -166, away: 140 } },
    75: { ml: { home: -160, away: 135 } },
    79: { ml: { home: -165, away: 140 } },
  };
  dropBadBookLines(validBehind);
  if (!validBehind[68].ml) throw new Error('valid +3% behind-Pinnacle DK ML must be kept');
  selftestGradedKept(t0);
  console.log('fetch-sharp-money pick selftest ok');
}
function selftestGradedKept(t0) {
  const eq = (a, b, msg) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(msg + ': ' + JSON.stringify(a) + ' != ' + JSON.stringify(b)); };
  const old = t0 - 70 * DAY;
  const row = (game, m, side, over = {}) => ({ game, gameLbl: 'A @ B', sport: 'cfb', start: old, m, side, hline: m === 'sp' ? 3.5 : null, line: m === 'tot' ? 56.5 : null,
    kinds: ['line'], kindsLegacy: ['line'], sig: { line: 'moved' }, ts: old - 100, price: -110, fair: 0.5, frozen: true, result: 1, units: 0.909, close: 0.52, clv: 0.02, model: null, ...over });
  // 1. prune: a graded row older than 60 days stays, an ungraded one ages out, a young row stays, sharpContext is never touched
  const P = { picks: { 'g1|sp|home': row('g1', 'sp', 'home'), 'g2|ml|away': row('g2', 'ml', 'away', { result: 0, units: 0 }), 'g3|tot|over': row('g3', 'tot', 'over', { result: null, units: undefined }),
    'g4|ml|home': row('g4', 'ml', 'home', { start: t0 - DAY, result: null }) },
    sharpContext: { 'c1|ml|home': row('c1', 'ml', 'home', { kinds: ['sharp'], dropped: true, reason: 'sharp-only' }), 'c2|ml|home': row('c2', 'ml', 'home', { kinds: ['sharp'], dropped: true, result: null }) }, games: {} };
  const ctxBefore = JSON.stringify(P.sharpContext);
  snapPicks(P, []);
  eq(Object.keys(P.picks).sort(), ['g1|sp|home', 'g2|ml|away', 'g4|ml|home'], 'prune keeps graded (incl. a push) and young rows, drops the stale ungraded one');
  if (JSON.stringify(P.sharpContext) !== ctxBefore) throw new Error('sharpContext was touched by the prune');
  // 2. graded-count guard: refuses a refresh that loses a graded row, or swaps one out, and passes a refresh that only adds or grades
  const before = gradedKeys(P);
  eq([before.pick.length, before.ctx.length], [2, 1], 'graded counts');
  assertNoGradedLoss(before, P);
  const grew = JSON.parse(JSON.stringify(P)); grew.picks['g4|ml|home'].result = 1; grew.picks['n|ml|home'] = row('n', 'ml', 'home', { start: t0 - 1 }); assertNoGradedLoss(before, grew);
  const lost = JSON.parse(JSON.stringify(P)); delete lost.picks['g1|sp|home'];
  let threw = false; try { assertNoGradedLoss(before, lost); } catch (e) { threw = /refusing to publish/.test(e.message); }
  if (!threw) throw new Error('guard must throw when a graded pick disappears');
  const swapped = JSON.parse(JSON.stringify(lost)); swapped.picks['x|ml|home'] = row('x', 'ml', 'home');   // same graded count, different rows
  threw = false; try { assertNoGradedLoss(before, swapped); } catch (e) { threw = true; }
  if (!threw) throw new Error('guard must throw when a graded pick is swapped for another');
  const ctxLost = JSON.parse(JSON.stringify(P)); delete ctxLost.sharpContext['c1|ml|home'];
  threw = false; try { assertNoGradedLoss(before, ctxLost); } catch (e) { threw = true; }
  if (!threw) throw new Error('guard must throw when a graded sharpContext row disappears');
  // 3. restore merge: adds absent rows (routed to picks / sharpContext as stored), never overwrites, never duplicates, idempotent
  const R = { version: 'v-test', picks: {
      'r1|ml|home': row('r1', 'ml', 'home', { sport: 'nba', result: -1, units: -1 }),
      'r2|tot|under': row('r2', 'tot', 'under', { result: 1 }),
      'cf|sp|home': row('cf', 'sp', 'home', { conflict: true, conflictSides: ['away', 'home'] }),                 // both sides of a game, stored in a different order than flagConflicts would build
      'cf|sp|away': row('cf', 'sp', 'away', { conflict: true, conflictSides: ['away', 'home'] }),
      'g1|sp|home': row('g1', 'sp', 'home', { result: -1, units: -1, price: -999 }),                         // same key as a live row: must not overwrite
      'moved|ml|home': row('moved', 'ml', 'home'),                                                           // live copy sits in sharpContext under this key
      'dupe|sp|home': row('dupe', 'sp', 'home', { start: old }),                                             // same snapshot id as a live row under another key
      'ungraded|ml|home': row('ungraded', 'ml', 'home', { result: null }) },
    sharpContext: { 'rc|ml|home': row('rc', 'ml', 'home', { kinds: ['sharp'], kindsLegacy: ['sharp'], dropped: true, reason: 'sharp-only', sig: undefined }) } };
  const S = JSON.parse(JSON.stringify(P));
  S.sharpContext['moved|ml|home'] = row('moved', 'ml', 'home', { kinds: ['sharp'], dropped: true, hline: 1 });   // different snapshot id: only the key check can catch it
  S.picks['other-key|sp|home'] = row('dupe', 'sp', 'home');
  const live = JSON.parse(JSON.stringify(S));
  const r1 = mergeRestore(S, R);
  eq([r1.added, r1.picks, r1.sharpContext], [5, 4, 1], 'restore adds only the absent graded rows');
  eq(Object.keys(S.picks).sort(), [...Object.keys(live.picks), 'r1|ml|home', 'r2|tot|under', 'cf|sp|home', 'cf|sp|away'].sort(), 'picks after restore');
  eq(Object.keys(S.sharpContext).sort(), [...Object.keys(live.sharpContext), 'rc|ml|home'].sort(), 'sharpContext after restore');
  for (const part of ['picks', 'sharpContext']) for (const [k, v] of Object.entries(live[part])) eq(S[part][k], v, 'existing row ' + k + ' changed by the restore');
  eq(S.picks['r1|ml|home'], R.picks['r1|ml|home'], 'restored row is stored as given');
  if (S.picks['r1|ml|home'] === R.picks['r1|ml|home']) throw new Error('restored row must be a copy');
  eq(S.restored.keys, ['cf|sp|away', 'cf|sp|home', 'r1|ml|home', 'r2|tot|under', 'rc|ml|home'], 'restored keys recorded');
  const snap = JSON.stringify(S);
  const r2 = mergeRestore(S, R);
  if (r2.added || !r2.done || JSON.stringify(S) !== snap) throw new Error('second restore must change nothing');
  const S3 = JSON.parse(snap); delete S3.restored;                    // marker lost: still no duplicates, no rewrite
  const r3 = mergeRestore(S3, R);
  if (r3.added || JSON.stringify(S3.picks) !== JSON.stringify(S.picks) || JSON.stringify(S3.sharpContext) !== JSON.stringify(S.sharpContext)) throw new Error('restore without marker duplicated or rewrote rows');
  if (mergeRestore({ picks: {} }, null).added !== 0) throw new Error('no restore file is a no-op');
  // 4. nothing downstream touches a restored graded row: migrate, conflict flags, grading, model stamp, prune, and the guard
  S.games = { r1: { final: { home: 10, away: 3 }, ladder: { ml: { home: -150, away: 130 }, sp: {}, tot: {} } }, r2: { final: { home: 1, away: 2 } } };   // a close and a model side would both be available for r1
  const r2row = JSON.stringify(S.picks['r2|tot|under']), rcrow = JSON.stringify(S.sharpContext['rc|ml|home']);
  S.picks['r1|ml|home'].close = null; S.picks['r1|ml|home'].model = null;
  const r1pre = JSON.stringify(S.picks['r1|ml|home']);
  MODEL_IDX = { nfl: [], cfb: [], nba: { ratings: { A: { net: 1 }, B: { net: 5 } }, hfa: 2 }, logos: {}, tot: new Map(), abbr2id: {}, asof: { nba: 'x' } };
  const gb = gradedKeys(S);
  const live1 = JSON.stringify(S.picks['other-key|sp|home']), ctl = JSON.parse(JSON.stringify(S.picks['r1|ml|home']));
  { const T = { picks: { k: { ...ctl, game: 'z', close: null, model: undefined } }, games: { z: S.games.r1 } }; gradePicks(T); stampModel(T, []); if (!(T.picks.k.close > 0)) throw new Error('control: an unprotected graded row should get a close'); const T2 = { picks: { k: { ...ctl, game: 'z', model: null } }, games: {} }; stampModel(T2, []); if (!T2.picks.k.model) throw new Error('control: an unprotected row should get a model side'); }
  migrateLedger(S); snapPicks(S, []); gradePicks(S); migrateLedger(S); assertNoGradedLoss(gb, S);
  eq(JSON.stringify(S.picks['r1|ml|home']), r1pre, 'restored row r1 mutated by migrate/snap/grade');
  eq(JSON.stringify(S.picks['r2|tot|under']), r2row, 'restored row r2 mutated');
  eq(S.picks['cf|sp|home'].conflictSides, ['away', 'home'], 'restored conflictSides reordered by flagConflicts');
  stampModel(S, []);
  eq(JSON.stringify(S.picks['r1|ml|home']), r1pre, 'restored row r1 stamped by stampModel');
  if (JSON.stringify(S.picks['other-key|sp|home']) !== live1) throw new Error('live row changed');
  eq(JSON.stringify(S.sharpContext['rc|ml|home']), rcrow, 'restored sharpContext row mutated');
}
if (ARG.selftest) {
  selftestPicks();
  process.exit(0);
}
if (ARG['audit-dropped']) {
  // Proof that the plays removed from the bet record are still stored with their raw result. Reads a state.json, migrates a copy, and compares.
  const S = JSON.parse(readFileSync(ARG['audit-dropped'], 'utf8'));
  const before = JSON.parse(JSON.stringify(S.picks || {})), ctxBefore = JSON.parse(JSON.stringify(S.sharpContext || {}));
  const pend = (S.alerts || []).length;
  migrateLedger(S);
  const lost = [], changed = [], pendingAfter = [];
  const dropKeys = Object.entries(before).filter(([k, p]) => !(p.kinds || []).some(x => BET_SET.has(x))).map(([k]) => k);
  const by = { sport: {}, m: {} };
  for (const k of dropKeys) {
    const o = before[k], n = S.sharpContext[k];
    if (!n || !n.dropped) { lost.push(k); continue; }
    if (n.result !== o.result || n.start !== o.start || n.side !== o.side || n.m !== o.m || n.hline !== o.hline || n.line !== o.line) changed.push(k);
    const g = (by.sport[o.sport] ||= { n: 0, graded: 0, w: 0, l: 0, p: 0 });
    g.n++; if (o.result != null) { g.graded++; if (o.result > 0) g.w++; else if (o.result < 0) g.l++; else g.p++; }
    const mm = (by.m[o.m] ||= { n: 0, graded: 0 }); mm.n++; if (o.result != null) mm.graded++;
  }
  for (const k of Object.keys(ctxBefore)) if (!S.sharpContext[k]) lost.push('ctx:' + k);
  const rawGraded = Object.values(before).filter(p => p.result != null).length;
  const keptGraded = Object.values(S.picks).filter(p => p.result != null).length + Object.values(S.sharpContext).filter(p => p.result != null).length;
  const pendDrop = dropKeys.filter(k => before[k].result == null);
  const t0 = pendDrop.filter(k => S.sharpContext[k].result != null).length;
  gradePicks(S);
  const newlyGraded = pendDrop.filter(k => S.sharpContext[k].result != null).length - t0;
  const finalNoResult = pendDrop.filter(k => S.sharpContext[k].result == null && S.games[S.sharpContext[k].game] && S.games[S.sharpContext[k].game].final).length;
  console.log(JSON.stringify({
    picksBefore: Object.keys(before).length, picksAfter: Object.keys(S.picks).length, contextAfter: Object.keys(S.sharpContext).length,
    dropped: dropKeys.length, droppedGraded: dropKeys.length - pendDrop.length, droppedPending: pendDrop.length,
    droppedWins: dropKeys.filter(k => before[k].result > 0).length, droppedLosses: dropKeys.filter(k => before[k].result < 0).length, droppedPushes: dropKeys.filter(k => before[k].result === 0).length,
    missing: lost.length, resultsChanged: changed.length, rawGradedBefore: rawGraded, gradedStoredAfter: keptGraded,
    pendingGradedByFix: newlyGraded, pendingStillUngradedWithFinal: finalNoResult, bySport: by.sport, byMarket: by.m, alertsInState: pend,
  }, null, 2));
  process.exit(0);
}
if (ARG.ledger) {
  const j = JSON.parse(readFileSync(ARG.ledger, 'utf8'));
  const led = assembleLedger(j.picks || [], j.alerts || [], j.sharpContext || []);
  const { rows, legacy, ...pub } = led;
  console.log(JSON.stringify(pub, null, 2));
  process.exit(0);
}
if (ARG.loop) {
  const every = Math.max(30, +ARG.loop || 120) * 1000;
  for (;;) { try { await pollOnce(); } catch (e) { log('poll failed', e.message); } await new Promise(s => setTimeout(s, every)); }
} else {
  await pollOnce();
  // Polymarket answered nothing: the run still wrote the other books, but fail loudly so a dead API is not silent for a week (v1 retired 2026-11-02 that way).
  await pmReportDead('Sharp accounts, the Polymarket tape and prop money are empty this run.');
}

/* ════════════════════════════════════════════════════════════════════════
   VAULT · SHARP MONEY V2 PLAY LEDGER  (run by .github/workflows/update-sharp-money.yml on every refresh, after the poll)

   The V2 page (sharp-money/v2/index.html) calls a price a Play when it beats BOTH Pinnacle and the exchange by 2%+, the two references sit
   within 4 points, the edge is under 10% and the other side of the market is not also flagged. Until this script, nothing recorded those
   calls, so V2 had no record of its own. The rules are not copied here: sharp-money/v2/gates.js is the one module the page and this script
   both run (tests/v2_gates.test.mjs fails if they ever disagree).

     log     the first time a play shows, pregame, it is written ONCE: price, book, both reference fair prices and each edge, the time, the
             game or player key. Those fields live in `first` and are never touched again, even if the play later stops qualifying.
             A play is keyed on the pick (game or player, market, side, line), not on the book, so a better price at another book later
             does not become a second play.
     settle  props from the same box scores the prop ledger uses (data/nflverse_stats_<season>.json, ESPN overlay fills a week nflverse
             lacks), in the week the kickoff falls in (the board's week can lag the slate). A box score lists only players who recorded a
             stat, so a missing row is not a DNP: once the team's game is in the box, Sleeper's weekly stats say whether the player took a
             snap. Played = graded on Sleeper's number (a stat it omits is 0); not played = void. No answer 36h after kickoff = void. Games from the final score (the board's `final`, else
             data/exchange_edge_results.json; no final 72h after kickoff = void). Flat 1 unit at the stored price: win pays 1/price - 1.
     CLV     close fair of the side / stored price - 1, against the EXCHANGE close, which did not raise the call: props from
             prop_close_tape.json (mean of the Kalshi and Novig ladders at the exact line), games from data/book_tape (mean of the Kalshi
             and Novig moneyline mids; the Novig spread or total only at the exact line). The game tape stores a quote only when it changes, so the
             last row before kickoff stands as the close, provided the recorder wrote some row in the 2h before kickoff. A line that moved is
             never converted, the CLV is left empty. An exchange quote wider than 6 points is not a close.
   NBA props (nba-live/board.json, read from <dir>/nba_board.json) are logged the same way. From GATES.NBA_T15_SINCE every NBA play (rule C, the tagged
     rules, and NBA game lines) is shown pending until 15 minutes before THAT game's tip; the ledger writes it only then, at the takeable book price
     on that run. A play that no longer qualifies at lock is not logged. They settle from ESPN's box score (the same summary the NBA
     ledger reads; a game that is not final, or whose box has under 300 player minutes, is not settled yet; a player with no minutes is void) and
     their CLV is the exchange read at the exact line from the last run before tip, kept on the row as `lastRead` and frozen as the close when the
     game starts. A read older than 3 hours, or at another line, is not a close.
   Strict gates (gates.js MIN_PRICE and EARLY_H): a play at a price under 55%, or first seen 48h or more before the game, is a Pass and is logged to
     v2_passed.json, not here. Rows already in v2_plays.json that fail them are NOT moved or edited (the first-sight record is frozen and the
     snapshot guard refuses a vanished id); gates.heldBack(row) re-scores them from the stored price and first-sight time, and every record reads it.
   Sharp-account money is context only. It is not read here, does not rank a play and does not count toward an agree total.

   usage: node scripts/track-v2-plays.mjs --dir=sharp-out [--data=data] [--now=UNIX]
   ════════════════════════════════════════════════════════════════════════ */
import { readFileSync, writeFileSync, existsSync, renameSync, readdirSync } from 'node:fs';
import { execSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { tmpdir } from 'node:os';
import { actualOf, overlayEspn } from './track-prop-plays.mjs';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = resolve(HERE, '..');
const gates = createRequire(import.meta.url)(resolve(ROOT, 'sharp-money', 'v2', 'gates.js'));
const { GATES, bookP, sideP, mean, tapeIndex } = gates;

export const PROP_VOID_AFTER = 36 * 3600, GAME_VOID_AFTER = 72 * 3600;
const CLOSE_AGE = 180 * 60;          // a prop exchange read older than this before kickoff is not a close (same as scripts/regrade_prop_clv.py)
const ALIVE_WINDOW = 2 * 3600;       // the game tape stores a quote only when it changes, so the last stored row stands as the close; it is only believed if the recorder wrote some row within this long of kickoff
const MAX_SPREAD = 0.06;             // an exchange quote wider than this says where it is for sale, not where the market is
const ALIAS = { WSH: 'WAS', LA: 'LAR', JAC: 'JAX', LVR: 'LV', OAK: 'LV' };
const al = t => ALIAS[t] || t;
const r3 = x => x == null ? null : +x.toFixed(3), r4 = x => x == null ? null : +x.toFixed(4);
export const SETTLED = new Set(['won', 'lost', 'push', 'void']);

/* ---- identity: one ledger row per pick, whatever book hangs it ---- */
export function ledgerKey(c) {
  if (c.kind === 'prop') return ['p', c.start, c.row.pid, c.row.mkt, c.row.line, c.side].join('|');
  if (c.kind === 'exch') return ['e', c.gk, c.m, c.side, c.edgeRow.line].join('|');       // c.side is the exchange row's label ("KU", "ORL -2.5", "Under 44.5")
  return ['b', c.gk, c.m, c.side, c.title].join('|');
}

/* ---- one row per pick, even when the start time drifts ----
   A prop id carries the start second, and the feeds do not always agree on it: the Nov 5 2026 Thursday game read 7:15 PM from one poll and 7:16 PM
   from the next, so the same pick was logged twice (65 rows across the three ledgers, every one exactly 60 seconds apart). A prop is the same pick
   as a stored one when player, market, line and side match and the starts are within SAME_GAME of each other; no player has two games that close.
   A game pick can be logged once per kind: the sportsbook row is keyed by its title ("Raptors to win") and the exchange row by its label ("TOR"),
   so TOR @ MIL on Nov 6 2026 was logged at DraftKings -239 and again at Novig -257. A game is the same pick when game, market, side (home / away /
   over / under) and line match; a different line is a different pick. */
export const SAME_GAME = 6 * 3600;
const pickOf = r => [r.pid, r.mkt, r.line, r.side].join('|');
const gamePickOf = (gk, g) => ['g', gk, g.m, g.side, g.hline, g.line].join('|');
const rowPick = r => r.prop ? pickOf(r.prop) : r.game ? gamePickOf(r.game.gk, r.game) : null;
function pickIndex(L) {
  const ix = new Map();
  for (const r of Object.values(L.plays)) {
    const k = r && rowPick(r); if (!k) continue;
    if (!ix.has(k)) ix.set(k, []); ix.get(k).push(r);
  }
  return ix;
}
const sameGame = (rows, start) => (rows || []).find(r => Math.abs(r.start - start) <= SAME_GAME);

/* Rows already logged twice for one pick: the first sight stays (the earliest firstSeen), the later row is removed and its id is kept in
   L.merged {removed id: kept id}, which scripts/snapshot_sharp_ledgers.py reads so a merged id is not taken for lost history. If the kept row found
   no close only because its start missed the tape's kickoff by the drift, the removed row's stored close is the same exchange read at the same line
   and side, so it moves over and CLV is recomputed on the kept row's own price. Returns how many rows it merged. */
export function mergeDupPicks(L) {
  let n = 0;
  for (const rows of pickIndex(L).values()) {
    if (rows.length < 2) continue;
    rows.sort((a, b) => a.firstSeen - b.firstSeen || a.start - b.start);
    const kept = [];
    for (const r of rows) {
      const k = kept.find(x => Math.abs(x.start - r.start) <= SAME_GAME);
      if (!k) { kept.push(r); continue; }
      if (!(k.close && k.close.p != null) && r.close && r.close.p != null && k.first && k.first.price && k.first.price.p) {
        k.close = r.close; k.clv = r4(r.close.p / k.first.price.p - 1); k.closeFrom = r.id;
      }
      (L.merged || (L.merged = {}))[r.id] = k.id;
      delete L.plays[r.id]; n++;
    }
  }
  return n;
}

/* What a settled game pick needs, in one shape for both game kinds: m (ml | sp | tot), side (home | away | over | under), hline (the HOME line,
   as the board stores it) or line (the total). */
function gamePick(c) {
  const g = c.game || {};
  if (c.kind === 'book') { const b = c.bookRow; return { m: b.m, side: b.side, hline: b.m === 'sp' ? b.hline : null, line: b.m === 'tot' ? b.line : null }; }
  const r = c.edgeRow, home = r.home, up = r.sg != null ? r.sg === 1 : null;                 // sg is 1 for the home / over contract, -1 for away / under
  if (r.m === 'ml') return { m: 'ml', side: (up != null ? up : r.label === home) ? 'home' : 'away', hline: null, line: null };
  if (r.m === 'sp') return { m: 'sp', side: (up != null ? up : String(r.label).split(' ')[0] === home) ? 'home' : 'away', hline: r.line, line: null };    // the live file's line is the home line
  return { m: 'tot', side: (up != null ? up : /^over/i.test(r.label)) ? 'over' : 'under', hline: null, line: r.line };
}

/* ---- log ---- */
export function logPlays(L, cands, nowS, { edgeGenerated = null, season = null, week = null, tier = 'play' } = {}) {
  const added = [], ix = pickIndex(L);
  for (const c of cands) {
    if (c.tier !== tier || !c.start || c.start <= nowS) continue;
    if (c.capPending) continue;                                  // an NBA prop in tonight's top 5 before the lock (gates.js NBA_CAP): logged at the lock, not now
    const id = ledgerKey(c);
    if (L.plays[id]) continue;
    const pk = c.kind === 'prop' ? pickOf({ pid: c.row.pid, mkt: c.row.mkt, line: c.row.line, side: c.side }) : gamePickOf(c.gk, gamePick(c));
    if (sameGame(ix.get(pk), c.start)) continue;                 // already logged: a drifted start, or the same game pick at a sportsbook and an exchange
    const refs = c.refs.map(r => ({ n: r.n, p: r4(r.p), edge: r4(r.edge) }));
    const first = {
      title: c.title, sub: c.sub, market: c.market, price: { am: c.price.am, p: r4(c.price.p), book: c.price.book, ...(c.price.shop ? { shop: c.price.shop } : {}), ...(c.sport === 'nba' && c.kind === 'prop' ? { kal: !!c.price.kal } : {}) },
      refs, worst: r4(c.worst), best: r4(c.best), fairMean: r4(mean(c.refs.map(r => r.p))), cautions: c.cautions,
      ...(c.m6Edge != null ? { m6Edge: r4(c.m6Edge), m6Grade: c.m6Grade, m6Fair: r4(c.m6Fair) } : {}),
      ...(c.p7 ? { p7Agree: c.p7.agree || 0, p7Pts: c.p7.pts, p7Edge: c.p7.edge != null ? r4(c.p7.edge) : null } : {}),      // nba-7preset ranking inputs, frozen at the lock
      gates: { minEdge: GATES.MIN_EDGE, agree: GATES.AGREE, bigEdge: GATES.BIG_EDGE },
    };
    const row = { id, kind: c.kind, sport: c.sport, start: c.start, firstSeen: nowS, first, status: 'open' };
    if (c.kind === 'prop' && c.sport === 'nba') {
      row.prop = { season: 'nba', week: null, pid: c.row.pid, espnId: c.row.espnId, gid: c.row.game, name: c.row.name, team: c.row.team, pos: null, mkt: c.row.mkt, label: c.row.label, line: c.row.line, side: c.side };
    } else if (c.kind === 'prop') {
      row.prop = { season: String(season), week, pid: c.row.pid, name: c.row.name, team: c.row.team, pos: c.row.pos, mkt: c.row.mkt, label: c.row.label, line: c.row.line, side: c.side };
    } else {
      const g = c.game || {};
      row.game = { gk: c.gk, away: g.away ? g.away.abbr : c.edgeRow.away, home: g.home ? g.home.abbr : c.edgeRow.home, ...gamePick(c) };
      if (c.kind === 'exch') first.edgeGenerated = edgeGenerated;
    }
    if (c.p7) { row.presets = c.p7.ids; row.presetCount = c.p7.n; }                  // nba-7preset: which presets matched (Multi vs single), forward rows only
    if (c.rules && c.rules.length) { row.rules = c.rules; if (c.rule) row.rule = c.rule; }   // gates.js Plays rules block: the rule that made it a Play, and every rule it matches
    L.plays[id] = row; added.push(id);
    if (!ix.has(pk)) ix.set(pk, []); ix.get(pk).push(row);
  }
  return added;
}

/* ---- close: the exchange read nearest the start that did not raise the call ---- */
// Props: prop_close_tape.json, the entry for this game, Kalshi and Novig P(over) at the exact line.
export function propClose(T, play) {
  const p = play.prop, list = (tapeIndex(T)[p.season + '|' + p.pid + '|' + p.mkt]) || [];
  // the tape's kickoff can differ from the stored start by a feed's drift (SAME_GAME): take the nearest entry, and judge "before kickoff" by the earlier time
  const entry = list.filter(v => Math.abs(Date.parse(v.commence) / 1000 - play.start) <= SAME_GAME)
    .sort((a, b) => Math.abs(Date.parse(a.commence) / 1000 - play.start) - Math.abs(Date.parse(b.commence) / 1000 - play.start))[0];
  if (!entry || !entry.books) return null;
  const ko = Math.min(play.start, Date.parse(entry.commence) / 1000), got = [];
  for (const b of ['Kalshi', 'Novig']) {
    const e = entry.books[b]; if (!e || e.t == null || e.t >= ko || ko - e.t > CLOSE_AGE) continue;
    const v = bookP(e, p.line); if (v != null) got.push([b, v, e.t]);
  }
  if (!got.length) return null;
  return { p: r4(sideP(mean(got.map(x => x[1])), p.side)), src: got.map(x => x[0]).join('+'), n: got.length, t: Math.max(...got.map(x => x[2])) };
}

// Games: data/book_tape rows of Kalshi and Novig. NFL rows carry away, home and start; the other sports carry the game key.
export function exchIndex(rows) {
  const by = new Map(), alive = [];
  for (const r of rows) {
    if (!r.bf) alive.push(r.t);                                  // any book, any game: proof the recorder was running then
    if ((r.book !== 'Novig' && r.book !== 'Kalshi') || r.bf) continue;
    const k = r.gk || (al(r.away) + '@' + al(r.home));
    (by.get(k) || by.set(k, []).get(k)).push(r);
  }
  for (const l of by.values()) l.sort((a, b) => a.t - b.t);
  by.alive = alive.sort((a, b) => a - b);
  return by;
}
export function gameClose(idx, play) {
  const g = play.game, rows = (idx.get(g.gk) || idx.get(al(g.away) + '@' + al(g.home)) || []).filter(r => Math.abs(r.start - play.start) < 6 * 3600);
  if (!(idx.alive || []).some(t => t < play.start && play.start - t <= ALIVE_WINDOW)) return null;       // recorder dark around kickoff: no close is claimed
  const last = {};                                             // book -> field -> latest [value, t] strictly before the start
  for (const r of rows) {
    if (r.t >= play.start) break;
    for (const f of ['px', 'nsp', 'ntot']) if (r[f]) ((last[r.book] ||= {})[f] = [r[f], r.t]);
  }
  const mid = q => { const bid = q[q.length - 2], ask = q[q.length - 1]; return ask >= bid && ask - bid <= MAX_SPREAD ? (bid + ask) / 2 : null; };
  const got = [];                                              // [book, chance the HOME side / the OVER wins, t]
  for (const b of ['Kalshi', 'Novig']) {
    const l = last[b]; if (!l) continue;
    if (g.m === 'ml' && l.px) { const m = mid(l.px[0]); if (m != null) got.push([b, m, l.px[1]]); }
    else if (g.m === 'sp' && b === 'Novig' && l.nsp && l.nsp[0][0] === g.hline) { const m = mid(l.nsp[0]); if (m != null) got.push([b, m, l.nsp[1]]); }
    else if (g.m === 'tot' && b === 'Novig' && l.ntot && l.ntot[0][0] === g.line) { const m = mid(l.ntot[0]); if (m != null) got.push([b, m, l.ntot[1]]); }
  }
  if (!got.length) return null;
  const home = mean(got.map(x => x[1])), side = g.side === 'home' || g.side === 'over' ? home : 1 - home;
  return { p: r4(side), src: got.map(x => x[0]).join('+'), n: got.length, t: Math.max(...got.map(x => x[2])) };
}

/* ---- NBA props: the box score, and the exchange read kept until tip ---- */
const NBA_BOX = { pts: ['points'], reb: ['rebounds'], ast: ['assists'], '3pm': ['threePointFieldGoalsMade'], stl: ['steals'], blk: ['blocks'],
  pra: ['points', 'rebounds', 'assists'], pr: ['points', 'rebounds'], pa: ['points', 'assists'], ra: ['rebounds', 'assists'] };
export const MIN_BOX_MINUTES = 300;      // a real game has 400+ player minutes; ESPN can flip a game to completed before the box is filled in (the NBA ledger uses the same cut)
export const NBA_SUMMARY = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=';
/* ESPN summary -> { espnId: {points, rebounds, ..., minutes} | null (did not play) }, or null when the game is not final or the box is not filled in. */
export function parseNbaBox(d) {
  try { if (!d.header.competitions[0].status.type.completed) return null; } catch { return null; }
  const out = {};
  for (const team of (d.boxscore && d.boxscore.players) || []) for (const block of (team.statistics || []).slice(0, 1)) {
    const keys = block.keys || [];
    for (const a of block.athletes || []) {
      const id = String(a.athlete.id);
      if (a.didNotPlay || !a.stats || !a.stats.length) { out[id] = null; continue; }
      const v = {};
      keys.forEach((key, i) => { const raw = String(a.stats[i]).split('-'); key.split('-').forEach((name, j) => { const n = parseFloat(raw[j]); if (Number.isFinite(n)) v[name] = n; }); });
      out[id] = v;
    }
  }
  return Object.values(out).reduce((s, v) => s + ((v && v.minutes) || 0), 0) < MIN_BOX_MINUTES ? null : out;
}
export async function fetchNbaBoxes(L, nowS, fetchJson = async u => { const r = await fetch(u); return r.ok ? r.json() : null; }) {
  const gids = [...new Set(Object.values(L.plays).filter(P => P.status === 'open' && P.kind === 'prop' && P.sport === 'nba' && nowS >= P.start + 3 * 3600).map(P => P.prop.gid))], boxes = {};
  for (const g of gids) { try { const b = parseNbaBox(await fetchJson(NBA_SUMMARY + g)); if (b) boxes[g] = b; } catch { /* not final yet, or ESPN is down: tried again next run */ } }
  return boxes;
}
export const nbaActual = (box, espnId, mkt) => {
  const v = box && box[String(espnId)], ks = NBA_BOX[mkt];
  return !v || !ks || ks.some(k => v[k] == null) ? null : ks.reduce((s, k) => s + v[k], 0);
};
/* Each run before tip keeps the exchange's read at the play's exact line on the row; the last one is the close once the game starts. */
export function noteNbaReads(L, N, nowS) {
  let n = 0;
  for (const P of Object.values(L.plays)) {
    if (P.status !== 'open' || P.kind !== 'prop' || P.sport !== 'nba' || nowS >= P.start) continue;
    const r = gates.nbaExchangeNow({ N, now: nowS }, P.prop.espnId, P.prop.mkt, P.prop.line);
    if (!r) continue;
    P.lastRead = { p: r4(P.prop.side === 'over' ? r.over : 1 - r.over), src: r.src, n: r.n, t: nowS }; n++;
  }
  return n;
}
export function nbaClose(P) {
  const r = P.lastRead;
  return r && r.t < P.start && P.start - r.t <= CLOSE_AGE ? { p: r.p, src: r.src, n: r.n, t: r.t } : null;
}

/* ---- NFL props: the week a kickoff is in, and whether a player missing from the box score played ---- */
// Week 1 opens the Tuesday after Labor Day and weeks turn over Tuesday 12:00 UTC, after Monday night. Weeks 19+ are the playoffs (nflverse numbering).
export function nflWeekOf(start, season) {
  const y = +season; if (!y || !start) return null;
  const labor = Date.UTC(y, 8, 1 + (8 - new Date(Date.UTC(y, 8, 1)).getUTCDay()) % 7);
  const w = Math.floor((start * 1000 - labor - 36 * 3600e3) / (7 * 86400e3)) + 1;
  return w >= 1 && w <= 22 ? w : null;
}
export const SLEEPER_WEEK = (season, week) => `https://api.sleeper.app/v1/stats/nfl/regular/${season}/${week}`;
const SLEEPER_COL = { pass_yd: ['pass_yd'], pass_att: ['pass_att'], pass_cmp: ['pass_cmp'], pass_td: ['pass_td'], pass_int: ['pass_int'],
  rush_yd: ['rush_yd'], rush_att: ['rush_att'], rec: ['rec'], rec_yd: ['rec_yd'], anytime_td: ['rush_td', 'rec_td'], rush_rec_yd: ['rush_yd', 'rec_yd'], pass_rush_yd: ['pass_yd', 'rush_yd'] };
const BOX_TEAM = { LAR: 'LA', WSH: 'WAS', JAC: 'JAX', LVR: 'LV', OAK: 'LV', ARZ: 'ARI' }, bt = t => BOX_TEAM[t] || t;
// the team's game is in the box once any opponent has a row that week against it
const teamInBox = (stats, team, wk) => !!team && Object.values(stats || {}).some(p => (p.weeks || []).some(w => w.wk === wk && bt(w.opp) === bt(team)));
/* { val, wk, src? } graded, { dnp: true } did not play, or { wk } not known yet. Sleeper's ids are the board's pids. */
export function nflResult(P, stats, snaps = {}) {
  const wk = nflWeekOf(P.start, P.prop.season) ?? P.prop.week;
  const a = actualOf(stats, P.prop.name, wk, P.prop.mkt);
  if (a.has) return { wk, val: a.val };
  const day = snaps[P.prop.season + '|' + wk];
  if (!day || !teamInBox(stats, P.prop.team, wk)) return { wk };
  const s = day[P.prop.pid];
  if (!s || !(s.gp > 0 || s.off_snp > 0)) return { wk, dnp: true };
  const cols = SLEEPER_COL[P.prop.mkt];
  return cols ? { wk, val: cols.reduce((t, c) => t + (+s[c] || 0), 0), src: 'sleeper' } : { wk };
}
const nflOpen = (P, nowS) => P.kind === 'prop' && P.sport !== 'nba' && nowS >= P.start + 3 * 3600 && (P.status === 'open' || (P.status === 'void' && !P.voidWhy));
export async function fetchNflSnaps(L, nowS, fetchJson = async u => { const r = await fetch(u); return r.ok ? r.json() : null; }) {
  const keys = new Set(), out = {};
  for (const P of Object.values(L.plays)) if (nflOpen(P, nowS)) { const w = nflWeekOf(P.start, P.prop.season); if (w && w <= 18) keys.add(P.prop.season + '|' + w); }
  for (const k of keys) {
    try { const d = await fetchJson(SLEEPER_WEEK(...k.split('|'))); if (d && Object.values(d).some(r => r && r.gp > 0)) out[k] = d; } catch { /* Sleeper is down: tried again next run, the 36h void still applies */ }
  }
  return out;
}

/* ---- settle ---- */
export const payout = p => 1 / p - 1;
function finish(P, status, nowS) {
  P.status = status; P.settledAt = nowS; if (P.close == null) P.close = false;      // false = settled with no exchange close; it is not looked for again
  P.units = status === 'won' ? r3(payout(P.first.price.p)) : status === 'lost' ? -1 : 0;
}
function gradeProp(P, a, nowS) {
  P.actual = a;
  finish(P, a === P.prop.line ? 'push' : (P.prop.side === 'over' ? a > P.prop.line : a < P.prop.line) ? 'won' : 'lost', nowS);
}
function noteNfl(P, r) { if (r.wk !== P.prop.week) P.statWeek = r.wk; if (r.src) P.actualSrc = r.src; }
export function settlePlays(L, { statsFor, finals, T, exch, nowS, nbaBoxes = {}, nflSnaps = {} }) {
  const out = { settled: 0, void: 0, closed: 0, regraded: 0 };
  // An NFL prop voided before the snap check may be a player who played and recorded none of the stat. Each is looked at once more:
  // graded if he played, marked dnp if he did not, marked nobox once the week can be read and still says nothing.
  for (const P of Object.values(L.plays)) {
    if (P.status !== 'void' || !nflOpen(P, nowS)) continue;
    const r = nflResult(P, statsFor(P), nflSnaps);
    if (r.val != null) { noteNfl(P, r); P.regraded = { from: 'void', at: nowS }; gradeProp(P, r.val, nowS); out.regraded++; }
    else if (r.dnp) P.voidWhy = 'dnp';
    else if (nflSnaps[P.prop.season + '|' + r.wk] || !(r.wk <= 18)) P.voidWhy = 'nobox';
  }
  for (const P of Object.values(L.plays)) {
    if (P.status !== 'open' && P.close !== undefined) continue;
    if (nowS < P.start) continue;
    // close first: frozen the first time the exchange has a read, tried again each run until the play settles, then left as it is
    if (P.close == null && P.close !== false) {
      const cl = P.kind === 'prop' ? (P.sport === 'nba' ? nbaClose(P) : propClose(T, P)) : exch ? gameClose(exch(P.sport), P) : null;
      if (cl) { P.close = cl; P.clv = r4(cl.p / P.first.price.p - 1); out.closed++; }
    }
    if (P.status !== 'open') continue;
    if (P.kind === 'prop' && P.sport === 'nba') {
      if (nowS < P.start + 3 * 3600) continue;
      const box = nbaBoxes[P.prop.gid];
      if (!box) { if (nowS > P.start + PROP_VOID_AFTER) { finish(P, 'void', nowS); out.void++; } continue; }
      const a = nbaActual(box, P.prop.espnId, P.prop.mkt);
      if (a == null) { finish(P, 'void', nowS); out.void++; continue; }          // did not play, or the stat is not in the box: the prop is void
      gradeProp(P, a, nowS); out.settled++;
    } else if (P.kind === 'prop') {
      if (nowS < P.start + 3 * 3600) continue;
      const r = nflResult(P, statsFor(P), nflSnaps);
      if (r.val != null) { noteNfl(P, r); gradeProp(P, r.val, nowS); out.settled++; }
      else if (r.dnp) { noteNfl(P, r); P.voidWhy = 'dnp'; finish(P, 'void', nowS); out.void++; }
      else if (nowS > P.start + PROP_VOID_AFTER) { P.voidWhy = 'nobox'; finish(P, 'void', nowS); out.void++; }
    } else {
      const f = finals(P);
      if (!f) { if (nowS > P.start + GAME_VOID_AFTER) { finish(P, 'void', nowS); out.void++; } continue; }
      const { home, away } = f, g = P.game; P.final = { away, home };
      let v;                                                   // 1 win, -1 loss, 0 push; the same arithmetic as gradePicks in fetch-sharp-money.mjs
      if (g.m === 'ml') v = home === away ? 0 : (home > away) === (g.side === 'home') ? 1 : -1;
      else if (g.m === 'sp') { const d = home + g.hline - away, r = g.side === 'home' ? d : -d; v = r > 0 ? 1 : r < 0 ? -1 : 0; }
      else { const d = home + away - g.line, r = g.side === 'over' ? d : -d; v = r > 0 ? 1 : r < 0 ? -1 : 0; }
      finish(P, v === 0 ? 'push' : v > 0 ? 'won' : 'lost', nowS); out.settled++;
    }
  }
  return out;
}

/* Final score of a game play: the board's own `final` while the game is on it, else the stored results (gk, else teams and start). */
export function makeFinals(D, results) {
  const byKey = Object.fromEntries((D && D.games || []).filter(g => g.final).map(g => [g.key, g.final]));
  return P => {
    const g = P.game; if (byKey[g.gk]) return byKey[g.gk];
    const r = results && (results[g.gk] || Object.values(results).find(x => x.sport === P.sport && al(x.ah) === al(g.away) && al(x.hh) === al(g.home) && Math.abs(x.start - P.start) < 6 * 3600));
    return r ? { home: r.home, away: r.away } : null;
  };
}

/* ---- aggregates (the page recomputes these from the rows; this is for the run log and the tests) ---- */
export function summary(L) {
  const xs = Object.values(L.plays), done = xs.filter(x => x.status === 'won' || x.status === 'lost'), cl = xs.filter(x => x.clv != null);
  return { n: xs.length, open: xs.filter(x => x.status === 'open').length, w: done.filter(x => x.status === 'won').length, l: done.filter(x => x.status === 'lost').length,
    push: xs.filter(x => x.status === 'push').length, void: xs.filter(x => x.status === 'void').length, units: r3(done.reduce((s, x) => s + x.units, 0)), clvN: cl.length, clv: cl.length ? r4(mean(cl.map(x => x.clv))) : null,
    held: xs.filter(x => gates.heldBack(x).length).length };      // rows the strict gates (price under 55%, 48h+ out) would not log today; they stay in the file and are re-scored out of the Play record on read
}

/* ---- run ---- */
const rj = f => { try { return JSON.parse(readFileSync(f, 'utf8')); } catch { return null; } };
export function loadLedger(file) {
  if (!existsSync(file)) return { v: 1, plays: {} };
  const L = JSON.parse(readFileSync(file, 'utf8'));            // a ledger that exists but does not parse stops the run; it is never replaced by an empty one
  if (!L || typeof L.plays !== 'object') throw new Error(file + ' has no plays object');
  return L;
}
function readTape(dataDir, sport) {
  const dir = resolve(dataDir, 'book_tape', sport), rows = [];
  if (!existsSync(dir)) return rows;
  for (const f of readdirSync(dir).filter(n => n.endsWith('.jsonl') && n !== 'backfill.jsonl').sort())
    for (const l of readFileSync(resolve(dir, f), 'utf8').split('\n')) { if (!l) continue; try { rows.push(JSON.parse(l)); } catch { /* a torn last line */ } }
  return rows;
}

/* NBA prop rows logged before the board carried the Action Network books were priced against one US book: ESPN's feed is DraftKings only, so all
   1,958 settled NBA prop rows across the three ledgers have price.book DraftKings. Label them so the record splits "DraftKings only" from
   "best of several" on the stored field, not on a date. A row that already says, or names another book, is left alone. Returns how many it labelled. */
export function tagNbaShop(L) {
  let n = 0;
  for (const r of Object.values(L.plays)) {
    const px = r && r.sport === 'nba' && r.kind === 'prop' && r.first && r.first.price;
    if (px && px.shop == null && px.book === 'DraftKings') { px.shop = ['DraftKings']; n++; }
  }
  return n;
}

/* Re-read the live ledgers from sharp-data. Used at the start of a Sharp Money run and again immediately before the write, so a
   short lock-only write (nba-snapshots) that lands during a long poll (for example fetchNbaBoxes) is not overwritten. A git failure
   returns null and the caller keeps what it has. */
export const LEDGER_FILES = ['v2_plays.json', 'v2_watch.json', 'v2_passed.json'];
export function readSharpDataLedgers(root = ROOT) {
  try { execSync('git fetch -q --depth=1 origin sharp-data', { cwd: root, stdio: 'pipe' }); } catch { return null }
  const out = {};
  for (const f of LEDGER_FILES) {
    try {
      const body = execSync('git show origin/sharp-data:' + f, { cwd: root, encoding: 'utf8', maxBuffer: 80 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] });
      if (body) out[f] = JSON.parse(body);
    } catch { /* file missing on the branch, or git not available */ }
  }
  return Object.keys(out).length ? out : null;
}
export function refetchLedgers(dir, root = ROOT) {
  const got = readSharpDataLedgers(root);
  if (!got) return 0;
  let n = 0;
  for (const f of LEDGER_FILES) {
    if (got[f]) { writeFileSync(resolve(dir, f), JSON.stringify(got[f])); n++; }
  }
  return n;
}
/* Graded fields a remote (or lock-log) row may already hold. A stale local open row must not keep these when the remote is settled. */
export const GRADED_FIELDS = ['status', 'units', 'actual', 'close', 'clv', 'closeFrom', 'settledAt', 'voidWhy', 'regraded', 'actualSrc', 'statWeek'];
const clone = x => JSON.parse(JSON.stringify(x));
const isGraded = r => !!(r && SETTLED.has(r.status));
/* Incoming locked rows keep their first-sight price. Graded fields on the incoming row win over a stale local open (or older grade).
   Ids listed in L.merged (removed by mergeDupPicks) are never resurrected. A missing id is added only when it is not a same-pick
   duplicate of a row already kept. */
export function absorbLockedRows(L, incoming) {
  if (!L || !L.plays || !incoming || !incoming.plays) return 0;
  const tomb = { ...(L.merged || {}), ...(incoming.merged || {}) };
  let n = 0;
  for (const [id, row] of Object.entries(incoming.plays)) {
    if (!row) continue;
    if (tomb[id]) continue;                                      // a mergeDupPicks removal: do not bring the id back
    const have = L.plays[id];
    if (!have) {
      const pk = rowPick(row), hit = pk && sameGame(pickIndex(L).get(pk), row.start);
      if (hit) { (L.merged || (L.merged = {}))[id] = hit.id; continue; }
      L.plays[id] = clone(row); n++; continue;
    }
    if (row.first) have.first = clone(row.first);
    if (row.firstSeen != null) have.firstSeen = row.firstSeen;
    if (isGraded(row)) for (const k of GRADED_FIELDS) if (row[k] !== undefined) have[k] = clone(row[k]);
    n++;
  }
  return n;
}
/* Append-only T-15 lock log on nba-data (the long Sharp Money job never force-pushes that branch). First line for an id is the lock. */
export const LOCK_LOG = 'v2_nba_locks.jsonl';
export function parseLockLog(text) {
  const by = new Map();
  if (!text) return by;
  for (const line of String(text).split('\n')) {
    if (!line.trim()) continue;
    try {
      const e = JSON.parse(line);
      if (e && e.id && e.row && !by.has(e.id)) by.set(e.id, e);
    } catch { /* a torn last line */ }
  }
  return by;
}
export function readLockLogFiles(...paths) {
  const by = new Map();
  for (const p of paths) {
    if (!p) continue;
    try {
      if (!existsSync(p)) continue;
      for (const [id, e] of parseLockLog(readFileSync(p, 'utf8'))) if (!by.has(id)) by.set(id, e);
    } catch { /* a missing or unreadable fallback is skipped */ }
  }
  return by.size ? by : null;
}
export function lockLogFallbackPath() {
  return process.env.V2_LOCK_LOG_FALLBACK || (process.env.RUNNER_TEMP ? resolve(process.env.RUNNER_TEMP, LOCK_LOG) : resolve(tmpdir(), LOCK_LOG));
}
function gitErr(e) {
  return String((e && (e.stderr || e.message)) || e || '').slice(-300);
}
/* Assumes origin/nba-data is already fetched (trees are local under blob:none). ls-tree tells a missing
   path from a lazy-fetch failure: git show and cat-file -e return 128 for both. If the tree lists the
   file and show fails, throw so caps and reassert cannot treat that as "no locks". */
export function loadNbaDataLockLog(root = ROOT) {
  let listed;
  try {
    listed = execSync('git ls-tree --name-only origin/nba-data ' + LOCK_LOG, { cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim();
  } catch (e) {
    throw new Error('could not list origin/nba-data:' + LOCK_LOG + ': ' + gitErr(e));
  }
  if (!listed) return readLockLogFiles(lockLogFallbackPath());
  try {
    const body = execSync('git show origin/nba-data:' + LOCK_LOG, { cwd: root, encoding: 'utf8', maxBuffer: 20 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] });
    const remote = body ? parseLockLog(body) : new Map();
    const fb = readLockLogFiles(lockLogFallbackPath());
    if (fb) for (const [id, e] of fb) if (!remote.has(id)) remote.set(id, e);
    return remote.size ? remote : null;
  } catch (e) {
    throw new Error('could not read origin/nba-data:' + LOCK_LOG + ' (the tree lists it; a blob:none lazy fetch may have failed): ' + gitErr(e));
  }
}
export function readNbaDataLockLog(root = ROOT) {
  /* blob:none: the nba-data tip is ~4 GB of snapshots (2,870 files). A plain --depth=1 fetch pulled all of it and ran past the next dispatch, which cancelled
     the whole Sharp Money run (Dec 1 2026: 44 runs, no publish). Trees only, then git show below fetches the one small blob it reads. */
  try {
    execSync('git fetch -q --depth=1 --filter=blob:none origin nba-data', { cwd: root, stdio: 'pipe' });
  } catch (e) {
    throw new Error('could not fetch origin/nba-data for the T-15 lock log: ' + gitErr(e));
  }
  return loadNbaDataLockLog(root);
}
function resolveLockLog({ locks, readLockLogFn, lockLogPath, noRefetch }) {
  if (locks) return locks;
  if (readLockLogFn) return readLockLogFn();
  const files = [];
  if (lockLogPath) files.push(lockLogPath);
  files.push(lockLogFallbackPath());
  const local = readLockLogFiles(...files);
  if (local) return local;
  if (!noRefetch) return readNbaDataLockLog();
  return null;
}
/* Restore any lock-log row missing or repriced on the ledger. Never changes first-sight of a log row. Skips merge tombstones. */
export function reassertFromLockLog(L, log) {
  if (!L || !L.plays || !log) return 0;
  const list = log instanceof Map ? [...log.values()] : Array.isArray(log) ? log : [...parseLockLog(typeof log === 'string' ? log : '').values()];
  let n = 0;
  const tomb = L.merged || {};
  for (const e of list) {
    const id = e.id, row = e.row; if (!id || !row || tomb[id]) continue;
    const have = L.plays[id];
    if (!have) {
      const pk = rowPick(row), hit = pk && sameGame(pickIndex(L).get(pk), row.start);
      if (hit) { (L.merged || (L.merged = {}))[id] = hit.id; continue; }
      L.plays[id] = clone(row); n++; continue;
    }
    const want = row.first && row.first.price && row.first.price.p, got = have.first && have.first.price && have.first.price.p;
    if (row.first && (got !== want || JSON.stringify(have.first) !== JSON.stringify(row.first))) {
      have.first = clone(row.first); n++;
    }
    if (row.firstSeen != null && have.firstSeen !== row.firstSeen) { have.firstSeen = row.firstSeen; n++; }
    if (isGraded(row)) for (const k of GRADED_FIELDS) if (row[k] !== undefined) have[k] = clone(row[k]);
  }
  return n;
}
/* After a merge, stamp capOut / rebCapOut / m6CapOut / p7CapOut so a night cannot officially exceed the m6-edge cap (1/player; 5 a night, 10 a night and 2 per game from GATES.NBA_M6_CAP2_SINCE) or the 7 Presets caps. Pre-cut rows are left to capOut's old rule. Rule C (capOut) and nba-reb-a (rebCapOut) are retired forward-only (gates.js NBA_RULEC_RETIRED_SINCE, 2026-12-19): no new row of either is logged, so their stamps only ever apply to rows already in the ledger, which stay as they are. */
export function stampLedgerCaps(L) {
  if (!L || !L.plays || !gates.capOut) return 0;
  const rows = Object.values(L.plays);
  const out = gates.capOut(rows);
  let n = 0;
  for (const r of rows) {
    if (!out.has(r.id)) continue;
    if (r.firstSeen != null && r.firstSeen < GATES.NBA_T15_SINCE) continue;
    if (r.rule === 'nba-reb-a') { if (!r.rebCapOut) { r.rebCapOut = true; n++; } }
    else if (r.rule === 'nba-m6-edge') { if (!r.m6CapOut) { r.m6CapOut = true; n++; } }
    else if (r.rule === 'nba-7preset') { if (!r.p7CapOut) { r.p7CapOut = true; n++; } }
    else if (r.sport === 'nba' && r.kind === 'prop' && !r.rule) { if (!r.capOut) { r.capOut = true; n++; } }
  }
  return n;
}
export function stampLedgerFile(file) {
  const L = loadLedger(file);
  stampLedgerCaps(L);
  writeFileSync(file + '.tmp', JSON.stringify(L)); renameSync(file + '.tmp', file);
  return L;
}
/* The long-job CLI: refetch, fetch boxes (slow), then re-read sharp-data and reassert locks BEFORE settle, then run and write.
   If the re-read fails, the write is skipped (fail closed) so a stale ledger cannot overwrite a lock. */
export async function trackV2Cli({ dir, dataDir, nowS, tier = 'play', noRefetch = false, refetchLedgersFn = refetchLedgers, readFreshFn = null, readLockLogFn = null, lockLogPath = null, locks = null, fetchNbaBoxesFn = fetchNbaBoxes, fetchNflSnapsFn = fetchNflSnaps, picksPath = null }) {
  if (!noRefetch && tier === 'play') refetchLedgersFn(dir);
  const file = resolve(dir, ledgerFile(tier));
  const prev = loadLedger(file);
  const nbaBoxes = await fetchNbaBoxesFn(prev, nowS);
  const nflSnaps = await fetchNflSnapsFn(prev, nowS);
  const Lwork = loadLedger(file);
  if (!noRefetch) {
    let incoming;
    if (readFreshFn) {
      incoming = readFreshFn();
      if (incoming == null) return { L: Lwork, file, added: [], out: { settled: 0, void: 0, regraded: 0, closed: 0 }, merged: 0, skippedWrite: true, error: 'could not re-read sharp-data' };
    } else {
      const got = readSharpDataLedgers();
      if (!got) return { L: Lwork, file, added: [], out: { settled: 0, void: 0, regraded: 0, closed: 0 }, merged: 0, skippedWrite: true, error: 'could not re-read sharp-data' };
      incoming = got[ledgerFile(tier)];
    }
    if (incoming) absorbLockedRows(Lwork, incoming);
  }
  let log;
  try {
    log = resolveLockLog({ locks, readLockLogFn, lockLogPath, noRefetch });
  } catch (e) {
    return { L: Lwork, file, added: [], out: { settled: 0, void: 0, regraded: 0, closed: 0 }, merged: 0, skippedWrite: true, error: 'could not read the T-15 lock log: ' + (e && e.message ? e.message : e) };
  }
  if (log) reassertFromLockLog(Lwork, log);
  writeFileSync(file + '.tmp', JSON.stringify(Lwork)); renameSync(file + '.tmp', file);
  const result = run({ dir, dataDir, nowS, tier, nbaBoxes, nflSnaps, locks: log, picksPath });
  if (tier === 'play') stampLedgerCaps(result.L);
  result.L.updated = nowS;
  writeFileSync(result.file + '.tmp', JSON.stringify(result.L)); renameSync(result.file + '.tmp', result.file);
  return result;
}

export const ledgerFile = tier => tier === 'play' ? 'v2_plays.json' : tier === 'watch' ? 'v2_watch.json' : 'v2_passed.json';

/* The Novig bot's pick list: for every NBA game inside its lock window, each prop that qualifies under M6 Edge or 7 Presets, before the nightly cap.
   {t, games: {gid: {start, plays: [...]}}}. A game with no qualifier is listed with an empty plays, so the bot knows it was looked at. No games while the
   rules file is missing or old: the bot then waits for the next poll instead of freezing an empty list. */
export function novigPool(all, N, nowS) {
  const R = N && N.rules, games = {};
  if (!R || !R.rows || nowS - R.t > GATES.MAX_AGE) return { t: nowS, games };
  for (const c of all) {
    if (c.sport !== 'nba' || c.kind !== 'prop' || !c.row || !c.start || c.start <= nowS || nowS < c.start - GATES.NBA_LOCK_MIN * 60) continue;
    const g = games[c.row.game] ||= { start: c.start, plays: [] }, q = c.qualifies;
    if (!q) continue;
    const one = { plays: {} };                                   // the same row a ledger would hold, so a lost Passed row can be put back and graded (pool.py restore)
    const [id] = logPlays(one, [{ ...c, tier: 'pool', rule: q.rule, capPending: false }], nowS, { tier: 'pool' });
    if (id) { const row = one.plays[id]; row.first.fair = q.fair; g.plays.push(row); }
  }
  return { t: nowS, games };
}

/* Write the pick list and nothing else. */
export function writePool({ dir, dataDir, nowS, poolPath }) {
  const D = rj(resolve(dir, 'data.json')) || { games: [] }, N = rj(resolve(dir, 'nba_board.json'));
  const built = gates.build({ D, P: null, T: null, E: null, N, now: nowS, L: loadLedger(resolve(dir, ledgerFile('play'))), locks: null });
  writeFileSync(poolPath, JSON.stringify(novigPool(built.all, N, nowS)));
}
/* Log the lock's Novig picks as Plays (scripts/novig_bot/at_lock.py pick): full rows, priced at what Novig asked after its fee. Never a second row for a pick. */
export function addPicks(L, picks, nowS) {
  const added = [], ix = pickIndex(L), tomb = L.merged || {};
  for (const p of picks || []) {
    if (!p || !p.id || !p.first || !p.first.price || !(p.first.price.p > 0 && p.first.price.p < 1) || p.start <= nowS || L.plays[p.id] || tomb[p.id]) continue;
    const pk = rowPick(p); if (sameGame(ix.get(pk), p.start)) continue;
    const row = clone(p); row.firstSeen = nowS; row.status = 'open'; L.plays[p.id] = row; added.push(p.id);
    if (!ix.has(pk)) ix.set(pk, []); ix.get(pk).push(row);
  }
  return added;
}

export function run({ dir, dataDir, nowS, tier = 'play', nbaBoxes = {}, nflSnaps = {}, locks = null, picksPath = null }) {
  const D = rj(resolve(dir, 'data.json')), P = rj(resolve(dir, 'props.json')), T = rj(resolve(dir, 'prop_close_tape.json')), E = rj(resolve(dataDir, 'exchange_edge_live.json')), N = rj(resolve(dir, 'nba_board.json'));
  if (!D) throw new Error('no data.json in ' + dir);
  const file = resolve(dir, ledgerFile(tier)), L = loadLedger(file);
  tagNbaShop(L);
  const merged = mergeDupPicks(L);
  // An exchange list older than a reference may be is not a price (gates.js MAX_AGE); the page has no such check, so a play off a stale list is not logged.
  const eg = E && E.generated ? Date.parse(E.generated) / 1000 : null;
  const Eok = E && eg != null && nowS - eg <= GATES.MAX_AGE ? E : null;
  const Lp = tier === 'play' ? L : loadLedger(resolve(dir, ledgerFile('play')));   // the nightly NBA cap counts the plays already logged
  const built = gates.build({ D, P, T, E: Eok, N, now: nowS, L: Lp, locks });
  const cand = tier === 'play' ? built.cand : gates.stance(built.cand);        // Watch and Passed keep one side per market, so a bet is never logged as both Over and Under
  const season = P && P.props ? P.props.season : null, week = P && P.props ? P.props.week : null;
  const added = logPlays(L, cand, nowS, { edgeGenerated: eg, season, week, tier });
  if (picksPath && tier === 'play') added.push(...addPicks(L, rj(picksPath), nowS));
  if (tier === 'play') gates.capStamp(L, built.all, { N, now: nowS });      // NBA props logged before the nightly cap shipped: picked or capped at their night's lock
  const seasons = [...new Set(Object.values(L.plays).filter(x => x.kind === 'prop' && x.sport !== 'nba').map(x => x.prop.season))];
  const stats = {};
  for (const s of seasons) stats[s] = overlayEspn(rj(resolve(dataDir, `nflverse_stats_${s}.json`)), rj(resolve(dataDir, `espn_player_stats_${s}.json`)));
  const tapes = {}, results = rj(resolve(dataDir, 'exchange_edge_results.json'));
  if (N) noteNbaReads(L, N, nowS);
  const out = settlePlays(L, { nbaBoxes, nflSnaps,
    statsFor: P => stats[P.prop.season], finals: makeFinals(D, results), T, nowS,
    exch: sport => tapes[sport] ||= exchIndex(readTape(dataDir, sport)),
  });
  return { L, added, out, merged, skippedExch: E && !Eok, file };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) {
  const arg = n => (process.argv.find(a => a.startsWith('--' + n + '=')) || '').split('=')[1];
  const dir = resolve(arg('dir') || 'sharp-out'), dataDir = resolve(arg('data') || resolve(ROOT, 'data')), nowS = +arg('now') || Math.floor(Date.now() / 1000);
  const tier = arg('tier') || 'play';
  if (!['play', 'watch', 'pass'].includes(tier)) throw new Error('--tier must be play, watch or pass');
  if (arg('stamp-caps')) { stampLedgerFile(resolve(arg('stamp-caps'))); process.exit(0); }
  if (arg('novig-pool')) { writePool({ dir, dataDir, nowS, poolPath: resolve(arg('novig-pool')) }); process.exit(0); }     // the lock's first step: list, price, then log
  const result = await trackV2Cli({ dir, dataDir, nowS, tier, noRefetch: arg('no-refetch') === '1' && arg('refetch') !== '1', lockLogPath: arg('lock-log') || process.env.V2_LOCK_LOG || null, picksPath: arg('novig-picks') ? resolve(arg('novig-picks')) : null });
  if (result.skippedWrite) { console.error('v2 plays: skipped write: ' + result.error); process.exit(1); }
  const { L, added, out, merged, skippedExch } = result;
  const s = summary(L);
  console.log(`v2 plays: ${added.length} new, ${merged} repeat rows merged, ${out.settled} settled, ${out.void} void, ${out.regraded} old voids regraded, ${out.closed} closes frozen; ledger ${s.n} plays (${s.open} open, ${s.w}-${s.l}, ${s.push} push, ${s.void} void, ${s.units}u, CLV on ${s.clvN}${s.held ? `, ${s.held} held back by the strict gates` : ''})${skippedExch ? '; exchange list too old, game plays off it not logged this run' : ''}`);
}

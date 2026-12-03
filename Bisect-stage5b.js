// Bisect-stage5b.js (widget.json version, STAGE 5) : finds which piece of VaultPlays.js blanks the Home Screen widget. Same code as VaultPlays.js, run in stages.
// HOW TO USE: set STAGE, save, point the Home Screen widget at this script, long-press the widget and re-pick the script once so iOS redraws it.
//   1 text only, no network     2 + fetch ONLY widget.json (about 1 KB)     3 + headshot and logo images
//   4 + the full two-column layout (no bar)     5 + the DrawContext bar (demo values)     6 + the whole script
// Go up one stage at a time. The FIRST stage that turns the widget black names the culprit. Each stage shows a green "stage N ok" line.
// LAYOUT: "fixed" = centered columns with fixed widths (production). "flat" = no fixed widths (older layout). Only matters for stages 4 to 6.
// BG: "glass" = clear background (production). "solid" = dark #1c1c1e fill like the hello-world test that worked.
const STAGE = 5
const LAYOUT = "fixed"
const BG = "solid"
// Vault Plays for Scriptable v5. Prop of the Day (Vault NBA) + Game Line of the Day (Sharp Money, all sports). Picks lock at 5:00 PM CT.
// Reads the locked picks file when PUBLISHED_URL is set (see play-of-day/PUBLISH.md). With no URL it computes the same rules itself.
// After tip, live and final stats come from ESPN's public scoreboard and summary JSON (no key). A centered progress bar tracks the stat vs the line. Graded ledger results, when present, win.
// Free public data only, no keys. Prop rule pod-prop-1, game rule pod-game-1 (play-of-day/BACKTEST.md).
// APPEARANCE: "glass" (default) leaves the fill clear so iOS Clear/Tinted can apply system glass. "frosted" uses a Home Screen screenshot crop for the standard Home Screen style.
// "solid" paints a plain dark fill (#1c1c1e). If the widget is ever blank on the Home Screen but fine in the app, try "solid" first.
// Everything below, module-level code included, runs inside vpBody() under one try/catch (see the last lines of this file).
let CUR_STAGE = "module"
function vpEmergency(err) {
  try {
    const ew = new ListWidget()
    ew.backgroundColor = new Color("#1c1c1e")
    const a = ew.addText("Vault Plays"); a.font = Font.boldSystemFont(11); a.textColor = Color.white()
    const b = ew.addText("ERR at " + CUR_STAGE + ": " + String((err && err.message) || err).slice(0, 110)); b.font = Font.mediumSystemFont(9); b.textColor = new Color("#ffffff", 0.85); b.lineLimit = 5
    Script.setWidget(ew)
  } catch (e2) {}
  Script.complete()
}
async function vpBody() {
const APPEARANCE = BG === "solid" ? "solid" : "glass"
// The widget reads ONE tiny file, widget.json (about 1 to 2 KB), built by play-of-day/make_widget_json.py. Test copy first; point at the
// play-of-day branch once a routine publishes it there: .../Vault-Fantasy/play-of-day/widget.json
const WIDGET_URL = "https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/widget-script/widget.json"
const PUBLISHED_URL = "https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/play-of-day/current.json"
const GRADED_URL = "https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/play-of-day/graded.jsonl"
const PLAYS_URL = "https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/sharp-data/v2_plays.json"
const BOARD_URL = "https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/nba-live/board.json"
const CFB_SB = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard?dates="
const ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/"
const ESPN_PATH = { nba: "basketball/nba", cfb: "football/college-football", nfl: "football/nfl", cbb: "basketball/mens-college-basketball" }
const TAP = "https://vaultfantasy.com/sharp-money/#sharps"
const W = Color.white(), DIM = new Color("#ffffff", 0.82)
const HIT = new Color("#30D158"), MISS = new Color("#FF453A"), PUSH = new Color("#EBEBF5", 0.85)
const US = { Caesars: 1, FanDuel: 1, DraftKings: 1, bet365: 1, BetMGM: 1, BetRivers: 1, Fanatics: 1, "Parx Casino": 1, "Hard Rock": 1, "ESPN BET": 1, Polymarket: 1, Kalshi: 1, Novig: 1 }
const STAT = { reb: "REB", pa: "P+A", ra: "R+A", pra: "PRA", pts: "PTS", ast: "AST", "3pm": "3PM", pr: "P+R" }
const GP = { "A+": 3, A: 2, "A-": 1 }
const LOGO = { SA: "sas", NYK: "ny", UTA: "utah", PHO: "phx", NOP: "no", NOR: "no", WAS: "wsh", GSW: "gs", CHO: "cha", BRO: "bkn", BK: "bkn" }
const CFB_AB = { JVST: "JXST", WF: "WAKE", BOISE: "BOIS" }
const AB_ALIAS = { JVST: ["JXST"], JXST: ["JVST"], WF: ["WAKE"], WAKE: ["WF"], BOISE: ["BOIS"], BOIS: ["BOISE"], SA: ["SAS"], SAS: ["SA"], GS: ["GSW"], GSW: ["GS"], NO: ["NOP", "NOR"], NOP: ["NO", "NOR"], NOR: ["NO", "NOP"], NY: ["NYK"], NYK: ["NY"], PHO: ["PHX"], PHX: ["PHO"], WSH: ["WAS"], WAS: ["WSH"], UTAH: ["UTA"], UTA: ["UTAH"], NW: ["NU"], NU: ["NW"], BRO: ["BKN"], BK: ["BKN"], BKN: ["BK", "BRO"] }

function implied(am) { if (am == null || am === "") return null; const n = Number(String(am).replace("+", "")); if (!isFinite(n) || !n) return null; return n < 0 ? (-n) / ((-n) + 100) : 100 / (n + 100) }
function amTxt(n) { n = Math.round(Number(n)); return !isFinite(n) || n === 0 ? "EVEN" : (n > 0 ? "+" : "") + n }
function edgeTxt(e) { return e == null ? "" : (e >= 0 ? "+" : "") + (e * 100).toFixed(1) + "%" }
function ctParts(ts) { return new Intl.DateTimeFormat("en-US", { timeZone: "America/Chicago", year: "numeric", weekday: "short", month: "2-digit", day: "2-digit", hour: "numeric", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date(ts * 1000)).reduce((a, p) => (a[p.type] = p.value, a), {}) }
function ctDay(ts) { const p = ctParts(ts); return p.year + "-" + p.month + "-" + p.day }
function lockTs(ts) { const p = ctParts(ts); const off = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) / 1000 - Math.floor(ts / 60) * 60; return Date.UTC(+p.year, +p.month - 1, +p.day, 17, 0) / 1000 - off }
function tipTxt(ts) {
  const p = new Intl.DateTimeFormat("en-US", { timeZone: "America/Chicago", weekday: "short", hour: "numeric", minute: "2-digit", hour12: true }).formatToParts(new Date(ts * 1000)).reduce((a, x) => (a[x.type] = x.value, a), {})
  return (ctDay(ts) === ctDay(Date.now() / 1000) ? "" : p.weekday + " ") + p.hour + ":" + p.minute + " " + p.dayPeriod + " CT"
}
function tipShort(ts) {
  const p = new Intl.DateTimeFormat("en-US", { timeZone: "America/Chicago", weekday: "short", hour: "numeric", minute: "2-digit", hour12: true }).formatToParts(new Date(ts * 1000)).reduce((a, x) => (a[x.type] = x.value, a), {})
  const hm = p.minute === "00" ? p.hour : p.hour + ":" + p.minute
  const ap = String(p.dayPeriod || "").toUpperCase().replace(/\./g, "")
  return (ctDay(ts) === ctDay(Date.now() / 1000) ? "" : p.weekday + " ") + hm + " " + ap + " CT"
}
function nextTxt(line, tip) { return "Next: " + line + " " + tipShort(tip) }
function ymdET(ts) { return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ts * 1000)).replace(/-/g, "") }
function nbaLogo(abbr) { return "https://a.espncdn.com/i/teamlogos/nba/500/" + (LOGO[abbr] || String(abbr || "").toLowerCase()) + ".png" }

// ---- picks -> card objects ----
function fromPropRow(r) { return r && !r.no_play ? { kind: "prop", title: String(r.title).toUpperCase(), line: String(r.line).toUpperCase(), price: r.price, edge: r.edge, grade: r.grade, signals: r.signals, tip: r.tip, imgs: [r.headshot], date: r.date, ids: r.ids || null } : null }
function fromGameRow(r) { return r && !r.no_play ? { kind: "game", sport: r.sport, title: r.title, line: String(r.line).toUpperCase(), price: r.price, edge: r.edge, tip: r.tip, abbrs: r.market === "tot" ? [r.ids.away, r.ids.home] : [r.ids.side === "home" ? r.ids.home : r.ids.away], date: r.date, ids: r.ids || null } : null }

// Fallback prop rule. The Vault grade and the 5 Signals checks need the full season model, so the widget can only see the rows the
// board publishes in board.rules (reb A-tier, A+ combos, 5 of 5). Those rows carry grade and agree, so the same filter applies:
// A+/A/A- on the model side, 3+ signals, takeable price, tip in the 24h after the lock. This is a subset of the real candidate list.
function bestPrice(B, p) {
  const row = (B.props || []).find(x => String(x.p) === p.pid && x.s === p.stat && String(x.g) === p.gid)
  let best = null
  for (const b of [...((row && row.books) || []), ...((row && row.shop) || [])]) {
    if (!US[b[0]] || Number(b[1]) !== Number(p.line)) continue
    const ip = implied(p.side === "O" ? b[2] : b[3])
    if (ip != null && (!best || ip < best.p)) best = { book: b[0], am: Number(String(p.side === "O" ? b[2] : b[3]).replace("+", "")), p: ip }
  }
  return best
}
function pickPropFallback(B, lock) {
  if (!B || !B.rules || !B.rules.rows) return null
  const out = new Set((B.outs || []).filter(o => o[2] === "Out" || o[2] === "Doubtful").map(o => String(o[0])))
  const c = []
  for (const [k, v] of Object.entries(B.rules.rows)) {
    const [gid, pid, stat] = k.split("|"), [line, side, agree, , grade, gside, edge] = v
    const pl = B.players[pid], g = (B.games || []).find(x => String(x.id) === gid)
    if (!pl || out.has(String(pid)) || pl[2] === "Out" || pl[2] === "Doubtful" || !g || !(g.tip > lock && g.tip <= lock + 86400)) continue
    if (!GP[grade] || gside !== side || agree < 3) continue
    const pr = bestPrice(B, { pid, stat, gid, line, side }); if (!pr || pr.p > 0.70) continue
    c.push({ gid, pid, stat, line, side, agree, grade, edge, name: pl[0], g, pr })
  }
  c.sort((a, b) => (b.agree - a.agree) || (GP[b.grade] - GP[a.grade]) || (Math.min(b.edge, 0.12) - Math.min(a.edge, 0.12)))
  const p = c[0]; if (!p) return null
  return { kind: "prop", title: p.name.toUpperCase(), line: (p.side === "O" ? "OVER " : "UNDER ") + p.line + " " + (STAT[p.stat] || p.stat.toUpperCase()), price: amTxt(p.pr.am), edge: p.edge, grade: p.grade, signals: p.agree, tip: p.g.tip, imgs: ["https://a.espncdn.com/i/headshots/nba/players/full/" + p.pid + ".png"], ids: { gid: p.gid, pid: p.pid, stat: p.stat, line: p.line, side: p.side } }
}
// Game rule: Sharp Money game line (any sport) first logged by the lock, tipping in the 24h after it, every reference agrees (worst edge > 0), best worst-edge wins.
function gameCandidates(P, lock) {
  return Object.values((P && P.plays) || {}).filter(p => p.kind !== "prop" && p.firstSeen <= lock && p.start > lock && p.start <= lock + 86400 && p.first && p.first.worst != null && p.first.worst > 0 && p.first.price)
    .sort((a, b) => (b.first.worst - a.first.worst) || ((b.first.best || 0) - (a.first.best || 0)) || (a.id < b.id ? -1 : 1))
}
function toGameCard(p) {
  const gm = p.game || {}, f = p.first || {}
  return { kind: "game", sport: p.sport, title: (gm.away || "") + " @ " + (gm.home || ""), line: (f.title || "").toUpperCase(), price: amTxt(f.price.am), edge: f.worst, tip: p.start, abbrs: gm.m === "tot" ? [gm.away, gm.home] : [gm.side === "home" ? gm.home : gm.away], ids: { play_id: p.id, sport: p.sport, m: gm.m, side: gm.side, hline: gm.hline, line: gm.line, away: gm.away, home: gm.home } }
}
function pickGameFallback(P, lock) { const c = gameCandidates(P, lock); return c.length ? toGameCard(c[0]) : null }
function nextGame(P, lock) { for (let k = 1; k < 8; k++) { const c = gameCandidates(P, lock + 86400 * k); if (c.length) return { day: ctDay(lock + 86400 * k + 3600), card: toGameCard(c[0]) } } return null }

// ---- live tracking and settlement (ESPN public JSON, no key) ----
function numTxt(n) { if (n == null || n === "" || !isFinite(Number(n))) return "-"; const x = Number(n); return x === Math.round(x) ? String(Math.round(x)) : String(x) }
function fmtClock(clock) {
  if (clock == null || clock === "") return ""
  const s = String(clock).trim()
  if (/^\d+:\d{2}$/.test(s)) return s
  const n = Number(s)
  if (isFinite(n) && n >= 0 && n < 60) return "0:" + String(Math.floor(n)).padStart(2, "0")
  return s
}
function periodTxt(period, sport) {
  const p = Number(period)
  if (!isFinite(p) || p <= 0) return ""
  const fb = sport === "cfb" || sport === "nfl"
  if (p > 4) return p === 5 ? "OT" : (p - 4) + "OT"
  return (fb ? "Q" : "Q") + p
}
function parseEspnStatus(status, sport) {
  const t = (status && status.type) || {}
  const completed = !!t.completed || t.state === "post" || t.name === "STATUS_FINAL"
  const state = completed ? "post" : (t.state || "pre")
  const period = status && status.period
  const clock = fmtClock(status && status.displayClock)
  const q = periodTxt(period, sport)
  let clockTxt = ""
  if (completed) clockTxt = "FINAL"
  else if (state === "in") clockTxt = (q && clock ? q + " " + clock : (t.shortDetail || t.detail || q || t.description || "LIVE"))
  else clockTxt = ""
  return { state, completed, period, clock, clockTxt, short: t.shortDetail || t.detail || t.description || "" }
}
function parseEspnCompetitors(list) {
  const scores = { away: null, home: null, awayAb: "", homeAb: "" }
  for (const x of list || []) {
    const sc = (x.score == null || x.score === "") ? null : Number(x.score)
    const ab = ((x.team || {}).abbreviation) || ""
    if (x.homeAway === "away") { scores.away = sc; scores.awayAb = ab }
    if (x.homeAway === "home") { scores.home = sc; scores.homeAb = ab }
  }
  return scores
}
function parseEspnHeader(summary, sport) {
  const c = ((((summary || {}).header || {}).competitions) || [])[0] || {}
  return { status: parseEspnStatus(c.status || {}, sport), scores: parseEspnCompetitors(c.competitors) }
}
function parseScoreboardEvent(event, sport) {
  const c = ((event || {}).competitions || [])[0] || {}
  return { id: event && event.id, status: parseEspnStatus(c.status || event.status || {}, sport), scores: parseEspnCompetitors(c.competitors) }
}
function parseEspnBox(summary, pid) {
  const teams = (((summary || {}).boxscore) || {}).players || []
  for (const team of teams) {
    for (const grp of (team.statistics || [])) {
      const labs = grp.labels || []
      for (const a of (grp.athletes || [])) {
        if (String((a.athlete || {}).id) !== String(pid)) continue
        const st = a.stats || []
        if (!st.length) return { minutes: 0, pts: 0, reb: 0, ast: 0, tpm: 0, found: true, empty: true }
        const d = {}
        for (let i = 0; i < labs.length; i++) d[labs[i]] = st[i]
        return { minutes: Number(d.MIN || 0), pts: Number(d.PTS || 0), reb: Number(d.REB || 0), ast: Number(d.AST || 0), tpm: Number(String(d["3PT"] || "0-0").split("-")[0] || 0), found: true, empty: false }
      }
    }
  }
  return null
}
function propActual(box, stat) {
  if (!box) return null
  const map = { pts: box.pts, reb: box.reb, ast: box.ast, "3pm": box.tpm, pa: box.pts + box.ast, ra: box.reb + box.ast, pra: box.pts + box.reb + box.ast, pr: box.pts + box.reb }
  return map[stat] == null ? null : map[stat]
}
function gradePropActual(actual, line, side, minutes, completed) {
  if (!completed) return { outcome: null, actual }
  if (minutes == null || !minutes) return { outcome: "P", actual: actual == null ? null : actual }
  if (actual == null || line == null) return { outcome: null, actual }
  const a = Number(actual), ln = Number(line)
  if (a === ln) return { outcome: "P", actual: a }
  const over = a > ln
  return { outcome: ((side === "O") ? over : !over) ? "W" : "L", actual: a }
}
function spreadForSide(ids) {
  if (!ids || ids.hline == null || ids.hline === "") return null
  const h = Number(ids.hline)
  if (!isFinite(h)) return null
  return ids.side === "home" ? h : -h
}
function gradeGameScore(ids, away, home) {
  if (away == null || home == null || !ids) return { outcome: null, actual: null }
  const a = Number(away), h = Number(home)
  if (!isFinite(a) || !isFinite(h)) return { outcome: null, actual: null }
  let diff
  if (ids.m === "ml") {
    const side = ids.side === "home" ? h : a
    const opp = ids.side === "home" ? a : h
    diff = side - opp
  } else if (ids.m === "sp") {
    const side = ids.side === "home" ? h : a
    const opp = ids.side === "home" ? a : h
    const ln = spreadForSide(ids)
    if (ln == null) return { outcome: null, actual: { away: a, home: h } }
    diff = side + ln - opp
  } else {
    const tot = a + h, ln = Number(ids.line)
    if (!isFinite(ln)) return { outcome: null, actual: { away: a, home: h } }
    diff = (ids.side === "over" || ids.side === "O") ? (tot - ln) : (ln - tot)
  }
  const outcome = diff > 0 ? "W" : (diff < 0 ? "L" : "P")
  return { outcome, actual: { away: a, home: h } }
}
function propLiveTxt(stat, actual, line) { return (STAT[stat] || String(stat || "").toUpperCase()) + " " + numTxt(actual) + " / " + numTxt(line) }
function gameLiveTxt(ids, away, home) {
  if (away == null || home == null) return ""
  if (ids && (ids.m === "tot" || ids.m === "total")) return numTxt(Number(away) + Number(home)) + " / " + numTxt(ids.line)
  const aw = (ids && ids.away) || "AWY", hm = (ids && ids.home) || "HME"
  return aw + " " + numTxt(away) + "-" + numTxt(home) + " " + hm
}
function trackLine(track) { return track ? [track.liveTxt, track.clockTxt].filter(Boolean).join("  ") : "" }
function parseJsonl(text) {
  if (!text) return []
  return String(text).split("\n").map(l => { try { return l.trim() ? JSON.parse(l) : null } catch (e) { return null } }).filter(Boolean)
}
function findGraded(rows, date, type) {
  if (!rows || !date) return null
  for (let i = rows.length - 1; i >= 0; i--) if (rows[i].date === date && rows[i].type === type && rows[i].outcome) return rows[i]
  return null
}
function trackFromGraded(play, row) {
  const actual = row.actual
  let liveTxt = ""
  if (play.kind === "prop") liveTxt = propLiveTxt((play.ids && play.ids.stat) || "", actual, play.ids && play.ids.line)
  else if (actual && typeof actual === "object") liveTxt = gameLiveTxt(play.ids, actual.away, actual.home)
  return { state: "post", completed: true, clockTxt: "FINAL", liveTxt, actual, outcome: row.outcome, source: "graded" }
}
function trackPropFromSummary(summary, play) {
  const hdr = parseEspnHeader(summary, "nba")
  const box = parseEspnBox(summary, play.ids && play.ids.pid)
  const actual = box && !box.empty ? propActual(box, play.ids.stat) : (box ? 0 : null)
  const minutes = box ? box.minutes : null
  const liveTxt = (actual != null && box) ? propLiveTxt(play.ids.stat, actual, play.ids.line) : ""
  const gr = gradePropActual(actual, play.ids.line, play.ids.side, minutes, hdr.status.completed)
  return { state: hdr.status.state, completed: hdr.status.completed, clockTxt: hdr.status.clockTxt, liveTxt, actual: gr.actual, outcome: gr.outcome, source: "espn-box", scores: hdr.scores }
}
function trackGameFromParsed(parsed, play) {
  if (!parsed) return null
  const ids = play.ids || {}
  const sc = parsed.scores || {}
  const liveTxt = (sc.away != null && sc.home != null) ? gameLiveTxt(ids, sc.away, sc.home) : ""
  const gr = parsed.status.completed ? gradeGameScore(ids, sc.away, sc.home) : { outcome: null, actual: { away: sc.away, home: sc.home } }
  return { state: parsed.status.state, completed: parsed.status.completed, clockTxt: parsed.status.clockTxt, liveTxt, actual: gr.actual, outcome: gr.outcome, source: "espn-final" }
}
function teamAliases(ab) { return new Set([ab, ...((AB_ALIAS[ab] || [])), CFB_AB[ab]].filter(Boolean)) }
function abbrMatch(got, want) { if (!got || !want) return false; const s = teamAliases(want); if (s.has(got)) return true; for (const x of s) if ((AB_ALIAS[got] || []).indexOf(x) >= 0 || CFB_AB[got] === x) return true; return got === want }
function findScoreboardEvent(sb, ids) {
  for (const e of (sb && sb.events) || []) {
    const parsed = parseScoreboardEvent(e, ids.sport)
    if (abbrMatch(parsed.scores.awayAb, ids.away) && abbrMatch(parsed.scores.homeAb, ids.home)) return parsed
  }
  return null
}
function espnSummaryUrl(sport, gid) { const path = ESPN_PATH[sport]; return path && gid ? ESPN_BASE + path + "/summary?event=" + gid : null }
function espnScoreboardUrl(sport, ymd) {
  const path = ESPN_PATH[sport]
  if (!path || !ymd) return null
  return ESPN_BASE + path + "/scoreboard?dates=" + ymd + "&limit=400" + (sport === "cfb" ? "&groups=80" : "")
}
function tipDue(play, now) { return play && play.tip && play.tip <= now + 5 * 60 }


function barFrac(actual, line) {
  const a = Number(actual), ln = Number(line)
  if (!isFinite(a) || !isFinite(ln) || ln <= 0) return 0
  return Math.max(0, Math.min(1, a / ln))
}
function barFillColor(side, actual, line, outcome) {
  if (outcome === "W") return "mint"
  if (outcome === "L") return "miss"
  if (outcome === "P") return "push"
  if (actual == null || line == null || actual === "") return "live"
  const a = Number(actual), ln = Number(line)
  if (!isFinite(a) || !isFinite(ln)) return "live"
  if (side === "O" || side === "over") return a > ln ? "mint" : "live"
  if (a > ln) return "miss"
  return "live"
}
function trackStatLabel(stat) { return STAT[stat] || String(stat || "").toUpperCase() }
function propTrackModel(play) {
  const ids = (play && play.ids) || {}, track = (play && play.track) || null
  if (!track || (track.actual == null && !track.clockTxt && !track.completed && track.state !== "in")) return null
  return { kind: "bar", frac: barFrac(track.actual, ids.line), actual: track.actual, line: ids.line, stat: trackStatLabel(ids.stat), clockTxt: track.clockTxt || "", color: barFillColor(ids.side, track.actual, ids.line, track.outcome), outcome: track.outcome || null }
}
function gameTrackModel(play) {
  const ids = (play && play.ids) || {}, track = (play && play.track) || null
  if (!track) return null
  if (ids.m === "tot" || ids.m === "total") {
    const actual = (track.actual && typeof track.actual === "object") ? (Number(track.actual.away) + Number(track.actual.home)) : track.actual
    return { kind: "bar", frac: barFrac(actual, ids.line), actual, line: ids.line, stat: "TOT", clockTxt: track.clockTxt || "", color: barFillColor(ids.side, actual, ids.line, track.outcome), outcome: track.outcome || null }
  }
  return { kind: "score", liveTxt: track.liveTxt || gameLiveTxt(ids, track.actual && track.actual.away, track.actual && track.actual.home), clockTxt: track.clockTxt || "", outcome: track.outcome || null }
}

// ---- slimming: keep only the fields the widget reads, so big feeds never sit in memory or in the cache ----
function slimStatus(st) { const t = (st && st.type) || {}; return { displayClock: st && st.displayClock, period: st && st.period, type: { state: t.state, name: t.name, completed: t.completed, description: t.description, detail: t.detail, shortDetail: t.shortDetail } } }
function slimComps(list) { return (list || []).map(c => ({ homeAway: c.homeAway, score: c.score, team: { abbreviation: (c.team || {}).abbreviation } })) }
function slimSummary(j, pid) {
  const c = ((((j || {}).header || {}).competitions) || [])[0] || {}
  const out = { header: { competitions: [{ status: slimStatus(c.status), competitors: slimComps(c.competitors) }] }, boxscore: { players: [] } }
  if (pid != null) {
    for (const team of (((j || {}).boxscore || {}).players) || []) for (const grp of (team.statistics || [])) for (const a of (grp.athletes || [])) {
      if (String((a.athlete || {}).id) === String(pid)) out.boxscore.players.push({ statistics: [{ labels: grp.labels, athletes: [{ athlete: { id: a.athlete.id }, stats: a.stats }] }] })
    }
  }
  return out
}
function slimScoreboard(j) {
  return { events: ((j && j.events) || []).map(e => { const c = (e.competitions || [])[0] || {}; return { id: e.id, competitions: [{ status: slimStatus(c.status || e.status), competitors: slimComps(c.competitors) }] } }) }
}
function slimTeams(j) {
  const out = []
  for (const e of (j && j.events) || []) for (const c of (((e.competitions || [])[0] || {}).competitors || [])) if (c.team) out.push([c.team.abbreviation, c.team.id])
  return { teams: out }
}
function slimBoard(B) {
  const rows = (B && B.rules && B.rules.rows) || {}
  const gids = new Set(), pids = new Set(), keys = new Set()
  for (const k of Object.keys(rows)) { const [g, p, s] = k.split("|"); gids.add(g); pids.add(p); keys.add(g + "|" + p + "|" + s) }
  const players = {}
  for (const p of pids) if (B.players && B.players[p]) players[p] = B.players[p].slice(0, 3)
  return {
    rules: { rows },
    outs: (B.outs || []).filter(o => pids.has(String(o[0]))),
    players,
    games: (B.games || []).filter(g => gids.has(String(g.id))).map(g => ({ id: g.id, tip: g.tip, away: g.away, home: g.home })),
    props: (B.props || []).filter(x => keys.has(String(x.g) + "|" + String(x.p) + "|" + x.s)).map(x => ({ p: x.p, s: x.s, g: x.g, books: x.books, shop: x.shop }))
  }
}
function slimPlays(P, nowTs) {
  const out = {}
  for (const p of Object.values((P && P.plays) || {})) {
    if (p.kind === "prop" || !p.first || !p.first.price) continue
    if (!(p.start >= nowTs - 2 * 86400 && p.start <= nowTs + 10 * 86400)) continue
    const f = p.first, g = p.game || {}
    out[p.id] = { id: p.id, kind: p.kind, sport: p.sport, firstSeen: p.firstSeen, start: p.start, first: { title: f.title, worst: f.worst, best: f.best, price: { am: f.price.am } }, game: { away: g.away, home: g.home, m: g.m, side: g.side, hline: g.hline, line: g.line } }
  }
  return { plays: out }
}
// ESPN combiner returns a resized image. A 600x436 headshot (about 1.0 MB decoded) becomes 120x88 (about 42 KB).
function tinyImgUrl(url) {
  const m = /^https:\/\/a\.espncdn\.com(\/i\/[^?]+)$/.exec(String(url || ""))
  if (!m) return url
  return "https://a.espncdn.com/combiner/i?img=" + m[1] + (m[1].indexOf("/headshots/") >= 0 ? "&w=120&h=88" : "&w=120&h=120")
}

// ---- widget.json feed and ESPN core endpoints (tiny responses: status 0.3 KB, team score 0.25 KB, one player's game stats 23 KB) ----
function coreUrl(core, ev, tail) {
  const parts = String(core || "").split("/")
  if (parts.length !== 2 || !ev) return null
  return "https://sports.core.api.espn.com/v2/sports/" + parts[0] + "/leagues/" + parts[1] + "/events/" + ev + "/competitions/" + ev + (tail || "")
}
function slimCoreStats(j) {
  const want = { points: "pts", rebounds: "reb", assists: "ast", threePointFieldGoalsMade: "tpm", minutes: "minutes" }, out = {}
  for (const cat of (((j || {}).splits) || {}).categories || []) for (const s of cat.stats || []) if (want[s.name] && out[want[s.name]] == null) out[want[s.name]] = Number(s.value)
  return out
}
function boxFromCore(sl) {
  const n = k => (sl && isFinite(Number(sl[k]))) ? Number(sl[k]) : 0
  return { minutes: n("minutes"), pts: n("pts"), reb: n("reb"), ast: n("ast"), tpm: n("tpm"), found: true, empty: !(n("minutes") > 0) }
}
function trackPropFromCore(statusObj, stats, play) {
  const st = parseEspnStatus(statusObj || {}, "nba"), ids = (play && play.ids) || {}
  let box = null
  if (stats && stats.box) box = stats.box
  else if (stats && stats.none) box = { minutes: 0, pts: 0, reb: 0, ast: 0, tpm: 0, found: true, empty: true }   // ESPN has no stat line: has not played
  if (!box) return { state: st.state, completed: st.completed, clockTxt: st.clockTxt, liveTxt: "", actual: null, outcome: null, source: "espn-core" }
  const actual = propActual(box, ids.stat)
  const gr = gradePropActual(actual, ids.line, ids.side, box.minutes, st.completed)
  return { state: st.state, completed: st.completed, clockTxt: st.clockTxt, liveTxt: actual != null ? propLiveTxt(ids.stat, actual, ids.line) : "", actual: gr.actual, outcome: gr.outcome, source: "espn-core" }
}
function trackGameFromCore(statusObj, away, home, play) {
  const sport = (play && play.sport) || "nba"
  const num = v => (v == null || v === "" || !isFinite(Number(v))) ? null : Number(v)
  return trackGameFromParsed({ status: parseEspnStatus(statusObj || {}, sport), scores: { away: num(away), home: num(home) } }, play)
}
function cardFromFeedProp(f, date, res) {
  if (!f || !f.ids) return null
  return { kind: "prop", title: String(f.title).toUpperCase(), line: String(f.line).toUpperCase(), price: f.price, edge: f.edge, grade: f.grade, signals: f.signals, tip: f.tip, imgs: f.img ? [f.img] : [], date, ids: f.ids, live: f.live || null, res: res || null }
}
function cardFromFeedGame(f, date, res) {
  if (!f || !f.ids) return null
  return { kind: "game", sport: f.sport, title: f.title, line: String(f.line).toUpperCase(), price: f.price, edge: f.edge, tip: f.tip, imgs: f.imgs || [], date, ids: f.ids, live: f.live || null, res: res || null }
}

// ===== UI =====
const DEBUG = false   // true: print a tiny stage/timing line under the widget (home screen only shows it if it fits)
const T0 = Date.now(), STAGES = [], STATS = { json: 0, img: 0, imgs: 0, dc: 0 }
// The whole run gets a time budget. Once it is nearly spent, no new network request starts and cached copies are used instead.
const BUDGET_MS = 12000
function budgetLeft() { return BUDGET_MS - (Date.now() - T0) }
function reqTimeout() { return Math.max(1, Math.min(8, budgetLeft() / 1000)) }
let OPTS = {}      // hooks used by VaultPlays-bisect.js only: { noBar, demoBar, flat, stageText }
function stage(n) { STAGES.push(n + "@" + (Date.now() - T0) + "ms") }
function noteImg(img) { try { STATS.imgs++; STATS.img += Math.round(img.size.width * img.size.height * 4) } catch (e) {} }
function writeLog(extra) {
  try {
    const fm = FileManager.local(), dir = fm.joinPath(fm.documentsDirectory(), "vault-plays-lock")
    if (!fm.fileExists(dir)) fm.createDirectory(dir, true)
    fm.writeString(fm.joinPath(dir, config.runsInWidget ? "last-run-widget.log" : "last-run-app.log"), JSON.stringify({ at: new Date().toISOString(), runsInWidget: !!config.runsInWidget, family: config.widgetFamily || null, stages: STAGES, estBytes: STATS, extra: extra || null }))
  } catch (e) {}
}
async function cached(url, name, mins, kind) {
  const fm = FileManager.local(), dir = fm.joinPath(fm.cacheDirectory(), "vault-plays")
  if (!fm.fileExists(dir)) fm.createDirectory(dir, true)
  const path = fm.joinPath(dir, name)
  if (fm.fileExists(path) && (Date.now() - fm.modificationDate(path).getTime()) / 60000 < mins) {
    try { return kind === "img" ? fm.readImage(path) : (kind === "text" ? fm.readString(path) : JSON.parse(fm.readString(path))) } catch (e) {}
  }
  try {
    if (budgetLeft() < 1500) throw new Error("time budget spent")
    const r = new Request(url); r.timeoutInterval = reqTimeout()
    if (kind === "img") { const img = await r.loadImage(); fm.writeImage(path, img); return img }
    if (kind === "text") { const data = await r.loadString(); fm.writeString(path, data); return data }
    const raw = await r.loadString(); fm.writeString(path, raw); return JSON.parse(raw)
  } catch (e) {
    try { if (fm.fileExists(path)) return kind === "img" ? fm.readImage(path) : (kind === "text" ? fm.readString(path) : JSON.parse(fm.readString(path))) } catch (e2) {}
    return null
  }
}
// Fetch a big feed, parse it once, keep only slim(data), cache the slim form, and let the big object go.
async function cachedSlim(url, name, mins, slim) {
  const fm = FileManager.local(), dir = fm.joinPath(fm.cacheDirectory(), "vault-plays")
  if (!fm.fileExists(dir)) fm.createDirectory(dir, true)
  const path = fm.joinPath(dir, name)
  const local = () => JSON.parse(fm.readString(path))
  if (fm.fileExists(path) && (Date.now() - fm.modificationDate(path).getTime()) / 60000 < mins) { try { return local() } catch (e) {} }
  try {
    if (budgetLeft() < 1500) throw new Error("time budget spent")
    const r = new Request(url); r.timeoutInterval = reqTimeout()
    let raw = await r.loadString(); STATS.json += raw.length * 2
    let data = JSON.parse(raw); raw = null
    const s = slim(data); data = null
    fm.writeString(path, JSON.stringify(s))
    return s
  } catch (e) {
    try { if (fm.fileExists(path)) return local() } catch (e2) {}
    return null
  }
}
function espnCacheMins(data) {
  try {
    const st = parseEspnHeader(data, "nba").status
    if (st.completed) return 30
    if (st.state === "in") return 3
  } catch (e) {}
  return 3
}
async function cachedEspn(url, name, slim) {
  if (!url) return null
  const fm = FileManager.local(), dir = fm.joinPath(fm.cacheDirectory(), "vault-plays")
  const path = fm.joinPath(dir, name)
  let mins = 3
  if (fm.fileExists(path)) {
    try {
      const old = JSON.parse(fm.readString(path))
      mins = espnCacheMins(old)
      if (old && old.events) {
        const anyLive = (old.events || []).some(e => {
          const st = ((e.competitions || [])[0] || {}).status || e.status || {}
          return st.type && st.type.state === "in"
        })
        const anyOpen = (old.events || []).some(e => {
          const st = ((e.competitions || [])[0] || {}).status || e.status || {}
          return !(st.type && (st.type.completed || st.type.state === "post"))
        })
        mins = anyLive ? 3 : (anyOpen ? 10 : 30)
      }
    } catch (e) { mins = 3 }
  }
  return await cachedSlim(url, name, mins, slim)
}
async function frozen(day, name, make) {      // fallback lock: the first run after 5 PM CT stores the pick for the day on this phone
  const fm = FileManager.local(), dir = fm.joinPath(fm.documentsDirectory(), "vault-plays-lock")
  if (!fm.fileExists(dir)) fm.createDirectory(dir, true)
  const path = fm.joinPath(dir, day + "-" + name + ".json")
  if (fm.fileExists(path)) return JSON.parse(fm.readString(path)).card
  const card = await make()
  if (card === undefined) return null        // data failed to load: do not freeze a false "no play" for the day
  try { fm.writeString(path, JSON.stringify({ card, at: Date.now() })) } catch (e) {}
  return card
}
async function gameImgs(play) {
  if (!play || !play.abbrs) return []
  if (play.sport === "nba") return play.abbrs.map(nbaLogo)
  const dates = [0, -1, 1].map(d => ymdET(play.tip + d * 86400)), urls = []
  const boards = await Promise.all(dates.map(d => cachedSlim(CFB_SB + d + "&limit=400&groups=80", "cfb2-" + d + ".json", 60, slimTeams)))
  for (const ab of play.abbrs) {
    const want = CFB_AB[ab] || ab; let found = null
    for (const sb of boards) {
      const hit = ((sb && sb.teams) || []).find(x => x[0] === want || x[0] === ab)
      if (hit) { found = "https://a.espncdn.com/i/teamlogos/ncaa/500/" + hit[1] + ".png"; break }
    }
    if (found) urls.push(found)
  }
  return urls
}
async function fetchGameTrack(play) {
  const ids = play.ids || {}
  const sport = ids.sport || play.sport
  if (!ESPN_PATH[sport] || !ids.away || !ids.home) return null
  const gid = ids.gid || (ids.gk && String(ids.gk).split(":")[1])
  if (sport === "nba" && gid && String(gid).length > 8) {
    const sum = await cachedEspn(espnSummaryUrl("nba", gid), "espn2-nba-" + gid + "-x.json", j => slimSummary(j, null))
    if (sum) return trackGameFromParsed(parseEspnHeader(sum, "nba"), play)
  }
  for (const d of [0, -1, 1]) {
    const ymd = ymdET((play.tip || Date.now() / 1000) + d * 86400)
    const sb = await cachedEspn(espnScoreboardUrl(sport, ymd), "espn2-sb-" + sport + "-" + ymd + ".json", slimScoreboard)
    const ev = findScoreboardEvent(sb, ids)
    if (ev) return trackGameFromParsed(ev, play)
  }
  return null
}
async function attachTracks(prop, game, date, gradedRows, now) {
  if (prop && prop.ids) {
    const g = findGraded(gradedRows, date || prop.date, "prop")
    if (g) prop.track = trackFromGraded(prop, g)
    else if (tipDue(prop, now)) {
      try {
        const sum = await cachedEspn(espnSummaryUrl("nba", prop.ids.gid), "espn2-nba-" + prop.ids.gid + "-" + prop.ids.pid + ".json", j => slimSummary(j, prop.ids.pid))
        if (sum) prop.track = trackPropFromSummary(sum, prop)
      } catch (e) {}
    }
  }
  if (game && game.ids) {
    const g = findGraded(gradedRows, date || game.date, "game")
    if (g) game.track = trackFromGraded(game, g)
    else if (tipDue(game, now)) {
      try { game.track = await fetchGameTrack(game) } catch (e) {}
    }
  }
}
// One tiny ESPN core response, slimmed and cached. 404 is a real answer (no stat line yet), stored as { none: true }.
async function coreGet(url, name, slim, mins) {
  const fm = FileManager.local(), dir = fm.joinPath(fm.cacheDirectory(), "vault-plays")
  if (!fm.fileExists(dir)) fm.createDirectory(dir, true)
  const path = fm.joinPath(dir, name)
  const readLocal = () => { try { return JSON.parse(fm.readString(path)) } catch (e) { return null } }
  if (fm.fileExists(path) && (Date.now() - fm.modificationDate(path).getTime()) / 60000 < mins) { const c = readLocal(); if (c) return c }
  try {
    if (budgetLeft() < 1500) throw new Error("time budget spent")
    const r = new Request(url); r.timeoutInterval = reqTimeout()
    const raw = await r.loadString(); STATS.json += raw.length * 2
    const code = r.response && r.response.statusCode
    let out
    if (code === 404) out = { none: true }
    else if (code && code !== 200) throw new Error("http " + code)
    else out = { data: slim(JSON.parse(raw)) }
    try { fm.writeString(path, JSON.stringify(out)) } catch (e) {}
    return out
  } catch (e) { return readLocal() || { err: String((e && e.message) || e) } }
}
function coreTtl(ev) {          // finished games are cached for 2 hours, live and pregame for 3 minutes
  try {
    const fm = FileManager.local(), p = fm.joinPath(fm.joinPath(fm.cacheDirectory(), "vault-plays"), "core-s-" + ev + ".json")
    if (fm.fileExists(p)) { const d = JSON.parse(fm.readString(p)); if (d && d.data && d.data.type && d.data.type.completed) return 120 }
  } catch (e) {}
  return 3
}
async function fetchCoreTrack(play) {
  const L = play && play.live, ids = (play && play.ids) || {}
  if (!L || !L.core || !L.ev) return null
  const ttl = coreTtl(L.ev)
  const sP = coreGet(coreUrl(L.core, L.ev, "/status"), "core-s-" + L.ev + ".json", slimStatus, ttl)
  if (play.kind === "prop") {
    if (!L.tid || !ids.pid) return null
    const [s, st] = await Promise.all([sP, coreGet(coreUrl(L.core, L.ev, "/competitors/" + L.tid + "/roster/" + ids.pid + "/statistics/0"), "core-p-" + L.ev + "-" + ids.pid + ".json", slimCoreStats, ttl)])
    if (!s.data) return null
    return trackPropFromCore(s.data, st.data ? { box: boxFromCore(st.data) } : (st.none ? { none: true } : null), play)
  }
  if (!L.away || !L.home) return null
  const sc = j => ({ v: Number(j && j.value) })
  const [s, a, h] = await Promise.all([sP, coreGet(coreUrl(L.core, L.ev, "/competitors/" + L.away + "/score"), "core-a-" + L.ev + ".json", sc, ttl), coreGet(coreUrl(L.core, L.ev, "/competitors/" + L.home + "/score"), "core-h-" + L.ev + ".json", sc, ttl)])
  if (!s.data) return null
  return trackGameFromCore(s.data, a.data && a.data.v, h.data && h.data.v, play)
}
async function attachTracksFeed(prop, game, now) {
  await Promise.all([prop, game].map(async card => {
    if (!card) return
    if (card.res && card.res.outcome) { card.track = trackFromGraded(card, card.res); return }
    if (tipDue(card, now) && card.live) { try { card.track = await fetchCoreTrack(card) } catch (e) {} }
  }))
}
function refreshMins(prop, game) {
  const tracks = [prop && prop.track, game && game.track].filter(Boolean)
  if (tracks.some(t => t.state === "in")) return 4
  const now = Date.now() / 1000
  const tips = [prop && prop.tip, game && game.tip].filter(Boolean)
  if (tips.some(t => t <= now + 15 * 60 && t > now - 4 * 3600) && !tracks.every(t => t.completed)) return 10
  return 30
}
// Screenshot crop maps by image height. "n" is default icons with names, "l" is large icons with no names.
// Layout numbers are the public iPhone widget-slot measurements used by Scriptable wallpaper-crop scripts (14/15/16/17 Pro family).
const PHONES = {
  2868: { n: { s: 510, m: 1092, L: 114, R: 696, t: 276, mid: 912, b: 1548 }, l: { s: 530, m: 1138, L: 91, R: 699, t: 276, mid: 882, b: 1488 } },
  2796: { n: { s: 510, m: 1092, L: 98, R: 681, t: 252, mid: 888, b: 1524 }, l: { s: 530, m: 1139, L: 75, R: 684, t: 252, mid: 858, b: 1464 } },
  2622: { n: { s: 486, m: 1032, L: 87, R: 633, t: 261, mid: 872, b: 1485 }, l: { s: 495, m: 1037, L: 84, R: 626, t: 270, mid: 810, b: 1350 } },
  2556: { n: { s: 474, m: 1017, L: 81, R: 624, t: 240, mid: 828, b: 1416 }, l: { s: 495, m: 1047, L: 66, R: 618, t: 243, mid: 795, b: 1347 } }
}
async function setupFrosted(fam) {
  const have = frostImg(fam)
  const first = have
    ? await ask("Frosted mode is ready. Update the wallpaper crop, or preview as-is.", ["Preview", "Update crop"])
    : await ask("Frosted mode needs a screenshot of an empty Home Screen page. Enter jiggle mode, swipe to the blank page on the right, take a screenshot, then pick it here.", ["Pick screenshot", "Skip for now"])
  if (have ? first === 0 : first === 1) return
  const img = await Photos.fromLibrary()
  const phone = PHONES[img.size.height]
  if (!phone) { await ask("That image is not a supported iPhone screenshot (height " + img.size.height + "). Try a full Home Screen screenshot.", ["OK"]); return }
  const layout = (await ask("Are your Home Screen icons the default size (names under the icons) or large (no names)?", ["Default, with names", "Large, no names"]) === 1) ? phone.l : phone.n
  const fm = FileManager.local()
  for (const size of (fam === "small" ? ["small", "medium"] : ["medium", "small"])) {
    const posOpts = size === "small" ? ["Top left", "Top right", "Middle left", "Middle right", "Bottom left", "Bottom right", "Skip"] : ["Top", "Middle", "Bottom", "Skip"]
    const pi = await ask("Where will the " + size + " widget sit?", posOpts)
    if (pi === posOpts.length - 1) continue
    const pos = posOpts[pi].toLowerCase().split(" ")
    const row = { top: layout.t, middle: layout.mid, bottom: layout.b }[pos[0]]
    const col = size === "small" ? (pos[1] === "right" ? layout.R : layout.L) : layout.L
    const cw = size === "small" ? layout.s : layout.m, ch = layout.s
    fm.writeImage(frostPath(size), cropImage(img, col, row, cw, ch))
  }
  await ask("Saved. After you move the widget or change your wallpaper, run this script in the app and update the crop.", ["OK"])
}
const MINT = new Color("#5EEAB0")
const BAR = { mint: MINT, miss: MISS, push: PUSH, live: new Color("#ffffff", 0.55), track: new Color("#ffffff", 0.22) }
const DEMO_BAR = { kind: "bar", frac: 0.6, actual: 6, line: 10.5, stat: "REB", clockTxt: "Q3 4:12", color: "live" }   // bisect stage 5 only
let ROWW = 0   // fixed width (pt) of every centered row, set from the real widget size before anything is drawn
function fitText(t, size, color, limit, scale) {
  t.font = size; t.textColor = color; t.lineLimit = limit; t.minimumScaleFactor = scale
  t.centerAlignText()
  t.shadowColor = new Color("#000000", 0.55); t.shadowRadius = 2; t.shadowOffset = new Point(0, 0.6)
  return t
}
// Centering that works on device: the row is a horizontal stack with an explicit width (ROWW x auto height),
// flexible spacers on both sides, and the text between them. Because the row has a definite width, nothing depends on
// the parent hugging its children, and a text wider than the row shrinks via minimumScaleFactor instead of overflowing.
function centerRow(parent) {
  const wrap = parent.addStack()
  wrap.layoutHorizontally()
  wrap.centerAlignContent()
  if (ROWW) wrap.size = new Size(ROWW, 0)
  return wrap
}
function centerText(parent, s, font, color, scale) {
  const wrap = centerRow(parent)
  wrap.addSpacer()
  const t = fitText(wrap.addText(s), font, color, 1, scale)
  wrap.addSpacer()
  return t
}
function label(stack, s, tag) {
  const t = centerText(stack, s, Font.boldSystemFont(10), DIM, 0.7)
  t.textOpacity = 0.85
  if (tag) centerText(stack, tag, Font.heavySystemFont(8), W, 0.8)
}
function big(stack, s, size) { return fitText(stack.addText(s), Font.heavySystemFont(size), W, 1, 0.65) }
function centerBig(stack, s, size) { return centerText(stack, s, Font.heavySystemFont(size), W, 0.65) }
function sub(stack, s, size) { return centerText(stack, s, Font.semiboldSystemFont(size), W, 0.7) }
function foot(stack, s) { return centerText(stack, s, Font.mediumSystemFont(9), DIM, 0.65) }
function addMark(stack, outcome, size) {
  const map = { W: ["checkmark.circle.fill", HIT, "✓"], L: ["xmark.circle.fill", MISS, "✕"], P: ["minus.circle.fill", PUSH, "-"] }
  const row = map[outcome]; if (!row) return
  try {
    const sym = SFSymbol.named(row[0])
    if (sym && sym.image) {
      sym.applyFont(Font.heavySystemFont(size))
      const im = stack.addImage(sym.image)
      im.imageSize = new Size(size, size)
      im.tintColor = row[1]
      return
    }
  } catch (e) {}
  const t = stack.addText(row[2])
  fitText(t, Font.heavySystemFont(size), row[1], 1, 1)
}
// Fixed widths in points, chosen for the narrowest supported iPhone widgets (360 pt wide phones: medium 304 x 142, small 142 x 142).
// No Device.* calls: those are not needed in the widget extension. Wider phones just get a little extra margin, split evenly by spacers.
function widgetBox(family) {
  const innerW = family === "small" ? 112 : 272          // widget width minus 14 pt padding each side, minus a 2 pt safety
  const colW = family === "small" ? innerW : Math.floor((innerW - 21) / 2)   // 10 + 1 + 10 between the two columns
  return { fw: innerW + 30, innerW, colW }
}
async function face(stack, urls, size, fit) {
  if (!urls || !urls.length) return
  const imgs = await Promise.all(urls.map(u => { const tu = tinyImgUrl(u); return cached(tu, "img2-" + String(tu).replace(/[^a-zA-Z0-9]/g, "_").slice(-90), 1440, "img") }))
  const wrap = centerRow(stack); wrap.addSpacer()
  const row = wrap.addStack(); row.centerAlignContent()
  for (let i = 0; i < imgs.length; i++) {
    const img = imgs[i]
    if (!img) continue
    noteImg(img)
    if (i) row.addSpacer(4)
    if (fit) { const b = row.addStack(); b.size = new Size(size, size); b.cornerRadius = size / 2; b.backgroundColor = Color.white(); b.setPadding(2, 2, 2, 2); const im = b.addImage(img); im.imageSize = new Size(size - 4, size - 4); im.applyFittingContentMode() }
    else { const im = row.addImage(img); im.imageSize = new Size(size, size); im.cornerRadius = size / 2; im.applyFillingContentMode() }
  }
  wrap.addSpacer()
}
function fillRoundRect(d, x, y, w, h, color) {
  d.setFillColor(color)
  const r = h / 2
  if (w <= 0 || h <= 0) return
  if (w <= h) { d.fillEllipse(new Rect(x, y, h, h)); return }
  try {
    const p = new Path()
    p.addRoundedRect(new Rect(x, y, w, h), r, r)
    d.addPath(p)
    d.fillPath()
  } catch (e) {
    d.fillEllipse(new Rect(x, y, h, h))
    d.fill(new Rect(x + r, y, w - h, h))
    d.fillEllipse(new Rect(x + w - h, y, h, h))
  }
}
// One tiny DrawContext: the bar is drawn at 3x pixels (222 x 24 for the medium bar, about 21 KB) with respectScreenScale
// off, then shown at its point size, so it stays crisp without ever allocating a screen-scale bitmap.
function drawTrackBar(width, height, frac, fill) {
  const S = 3, w = width * S, h = height * S
  const d = new DrawContext()
  d.opaque = false
  d.respectScreenScale = false
  d.size = new Size(w, h)
  fillRoundRect(d, 0, 0, w, h, BAR.track)
  const fw = Math.max(frac > 0 ? h : 0, w * Math.max(0, Math.min(1, frac)))
  if (fw > 0) fillRoundRect(d, 0, 0, Math.min(w, fw), h, fill)
  STATS.dc += w * h * 4
  return d.getImage()
}
function addTrackRow(parent, model, small) {
  if (!model) return
  const wrap = centerRow(parent)
  wrap.addSpacer()
  if (model.kind === "score") {
    const col = wrap.addStack(); col.layoutVertically(); col.centerAlignContent()
    centerText(col, model.liveTxt || "", Font.semiboldSystemFont(small ? 11 : 10), W, 0.65)
    if (model.clockTxt) centerText(col, model.clockTxt, Font.mediumSystemFont(8), DIM, 0.7)
    wrap.addSpacer()
    return
  }
  const barW = small ? 62 : 74, barH = small ? 7 : 8
  const fill = BAR[model.color] || BAR.live
  const im = wrap.addImage(drawTrackBar(barW, barH, model.frac, fill))
  im.imageSize = new Size(barW, barH)
  wrap.addSpacer(5)
  const act = (model.actual == null || model.actual === "") ? "-" : numTxt(model.actual)
  fitText(wrap.addText(act), Font.heavySystemFont(small ? 12 : 11), W, 1, 0.8)
  wrap.addSpacer(7)
  const right = wrap.addStack(); right.layoutVertically(); right.centerAlignContent()
  const ln = [numTxt(model.line), model.stat].filter(Boolean).join(" ")
  fitText(right.addText(ln), Font.semiboldSystemFont(small ? 9 : 8), (model.color === "miss") ? MISS : MINT, 1, 0.7)
  if (model.clockTxt) fitText(right.addText(model.clockTxt), Font.mediumSystemFont(8), DIM, 1, 0.7)
  wrap.addSpacer()
}
async function drawPlay(parent, play, title, tag, small, note, emptyTxt) {
  const col = parent.addStack(); col.layoutVertically(); col.centerAlignContent()
  if (ROWW) col.size = new Size(ROWW, 0)
  label(col, title, tag)
  if (!play) { col.addSpacer(); centerBig(col, emptyTxt || "NO PLAY TODAY", 16); if (note) { col.addSpacer(3); foot(col, note) } col.addSpacer(); return }
  col.addSpacer()
  await face(col, play.imgs, small ? 40 : 38, play.kind === "game")
  col.addSpacer(small ? 5 : 4)
  const lineWrap = centerRow(col); lineWrap.addSpacer()
  const lineRow = lineWrap.addStack(); lineRow.centerAlignContent()
  big(lineRow, play.line, small ? 20 : 15)
  if (play.track && play.track.outcome) { lineRow.addSpacer(4); addMark(lineRow, play.track.outcome, small ? 15 : 14) }
  lineWrap.addSpacer()
  sub(col, play.title, small ? 12 : 11)
  const model = OPTS.noBar ? null : (OPTS.demoBar ? DEMO_BAR : (play.kind === "game" ? gameTrackModel(play) : propTrackModel(play)))
  if (model) { col.addSpacer(small ? 4 : 3); addTrackRow(col, model, small) }
  col.addSpacer()
  const mid = play.kind === "prop" ? (play.grade ? play.grade + " " + play.signals + "/5" : "") : (play.edge != null ? edgeTxt(play.edge) : "")
  foot(col, [play.price, mid, play.tip ? tipTxt(play.tip) : ""].filter(Boolean).join("  •  "))
}

function mark(n) { CUR_STAGE = n; stage(n); writeLog({ inProgress: n }) }   // breadcrumb: if iOS kills the widget mid-run, the log still names the last stage reached
// Hand the widget to iOS. present*() is ONLY called when the script was started inside the Scriptable app; never from the widget extension.
async function vpFinish(w) {
  try { Script.setWidget(w) } catch (e) {}
  if (config.runsInApp === true && !config.runsInWidget) {
    if ((config.widgetFamily || "medium") === "small") await w.presentSmall()
    else await w.presentMedium()
  }
  Script.complete()
}
function errorWidget(err) {
  const w = new ListWidget()
  w.setPadding(10, 12, 10, 12)
  w.backgroundColor = new Color("#1c1c1e")
  const a = w.addText("Vault Plays")
  a.font = Font.boldSystemFont(11); a.textColor = W
  const msg = "ERR at " + CUR_STAGE + ": " + String((err && err.message) || err).slice(0, 110)
  const b = w.addText(msg)
  b.font = Font.mediumSystemFont(9); b.textColor = new Color("#ffffff", 0.85); b.lineLimit = 5
  return w
}
async function buildWidget() {
  mark("start")
  const now = Date.now() / 1000, today = ctDay(now), lock = lockTs(now), locked = now >= lock
  const family = config.widgetFamily || "medium"
  const box = widgetBox(family)
  ROWW = OPTS.flat ? 0 : box.colW
  let tag = locked ? "LOCKING" : "LOCKS 5 PM"
  let prop = null, game = null, nextNote = "", feedNote = "", feedEmpty = ""
  mark("feed")
  const feed = WIDGET_URL ? await cached(WIDGET_URL, "widget-feed.json", 4) : null
  if (feed && feed.v === 1 && feed.date === today) {
    // The feed is the whole story: picks, display text, image URLs, ESPN ids, graded results. LOCKED once the lock has frozen the picks.
    prop = cardFromFeedProp(feed.prop, today, feed.res && feed.res.prop)
    game = cardFromFeedGame(feed.game, today, feed.res && feed.res.game)
    if (!game && feed.next) nextNote = nextTxt(feed.next.line, feed.next.tip)
    tag = feed.locked === true ? "LOCKED" : (locked ? "LOCKING" : "LOCKS 5 PM")
    mark("tracks")
    if (!OPTS.noBar) { try { await attachTracksFeed(prop, game, now) } catch (e) {} }
  } else if (config.runsInApp === true && !config.runsInWidget) {
    // App only: no widget.json for today, so compute the picks from the big feeds. This path is NEVER used inside the widget extension.
    mark("board")
    const lb = async () => cachedSlim(BOARD_URL, "board-s.json", 25, slimBoard)
    const lp = async () => cachedSlim(PLAYS_URL, "plays-s.json", 25, d => slimPlays(d, Date.now() / 1000))
    prop = pickPropFallback(await lb(), lock)
    game = pickGameFallback(await lp(), lock)
    if (!game) { const nx = nextGame(await lp(), lock); if (nx) nextNote = nextTxt(nx.card.line, nx.card.tip) }
    let gradedRows = []
    try { gradedRows = parseJsonl(await cached(GRADED_URL, "graded.jsonl", 10, "text")) } catch (e) { gradedRows = [] }
    mark("tracks")
    if (!OPTS.noBar) { try { await attachTracks(prop, game, today, gradedRows, now) } catch (e) {} }
    if (game) { mark("logos"); try { game.imgs = await gameImgs(game) } catch (e) { game.imgs = [] } }
  } else {
    feedEmpty = "NO FEED YET"; feedNote = "Plays post by 5 PM CT"      // widget.json missing or not today's: say so, never fall back to the big feeds
  }
  if (config.runsInApp === true && !config.runsInWidget && APPEARANCE === "frosted") await setupFrosted(family)
  mark("layout")
  const w = new ListWidget()
  w.url = TAP; w.setPadding(12, 14, 10, 14)
  w.refreshAfterDate = new Date(Date.now() + refreshMins(prop, game) * 60 * 1000)
  await applyAppearance(w, family)
  if (OPTS.stageText) { const st = w.addText(OPTS.stageText); st.font = Font.boldSystemFont(7); st.textColor = W; st.lineLimit = 1; st.minimumScaleFactor = 0.6 }
  if (family === "small") {
    const hold = w.addStack(); hold.layoutHorizontally(); hold.topAlignContent()
    hold.addSpacer()
    await drawPlay(hold, prop || game, prop || !game ? "PROP OF THE DAY" : "GAME LINE OF THE DAY", tag, true, feedNote, feedEmpty)
    hold.addSpacer()
  } else {
    const row = w.addStack(); row.layoutHorizontally(); row.topAlignContent()
    row.addSpacer()
    const left = row.addStack(); left.layoutVertically(); if (ROWW) left.size = new Size(ROWW, 0)
    await drawPlay(left, prop, "PROP OF THE DAY", tag, false, feedNote, feedEmpty)
    row.addSpacer(10)
    const div = row.addStack(); div.size = new Size(1, 118); div.backgroundColor = new Color("#ffffff", 0.35)
    row.addSpacer(10)
    const right = row.addStack(); right.layoutVertically(); if (ROWW) right.size = new Size(ROWW, 0)
    await drawPlay(right, game, "GAME LINE OF THE DAY", tag, false, nextNote || feedNote, feedEmpty)
    row.addSpacer()
  }
  mark("drawn")
  if (DEBUG && config.runsInWidget) {
    const dbg = w.addText("dbg " + family + " col" + ROWW + " " + (Date.now() - T0) + "ms img" + Math.round(STATS.img / 1024) + "K json" + Math.round(STATS.json / 1024) + "K")
    dbg.font = Font.mediumSystemFont(6); dbg.textColor = DIM
  }
  return w
}

// @@MAIN-BEGIN (bisect)
// Each stage adds ONE piece to the one before it. Whatever renders always includes a "stage N ok" line.
const BIS_T = Date.now()
function bisStageText(n) { return "stage " + n + " ok  " + (Date.now() - T0) + "ms  " + (config.runsInWidget ? "widget" : "app") + (config.runsInApp === true ? "  | " + lastWidgetRun() : "") }
function lastWidgetRun() {
  try {
    const fm = FileManager.local(), p = fm.joinPath(fm.joinPath(fm.documentsDirectory(), "vault-plays-lock"), "last-run-widget.log")
    if (!fm.fileExists(p)) return "no widget run logged yet"
    const j = JSON.parse(fm.readString(p)), last = (j.stages || []).slice(-1)[0] || "?"
    return "last widget run reached " + last + (j.extra && j.extra.failure ? " FAIL " + j.extra.failure : "") + " at " + String(j.at || "").slice(11, 19) + "Z"
  } catch (e) { return "log unreadable" }
}
function bisLine(w, s, size, color) {
  const t = w.addText(String(s)); t.font = Font.mediumSystemFont(size || 10); t.textColor = color || W; t.lineLimit = 2; t.minimumScaleFactor = 0.6
  return t
}
async function bisImg(url) { const tu = tinyImgUrl(url); return await cached(tu, "img2-" + String(tu).replace(/[^a-zA-Z0-9]/g, "_").slice(-90), 1440, "img") }
async function bisectWidget() {
  const family = config.widgetFamily || "medium", now = Date.now() / 1000
  if (STAGE >= 4) {
    OPTS = { flat: LAYOUT === "flat", stageText: bisStageText(STAGE) }
    if (STAGE === 4) OPTS.noBar = true
    if (STAGE === 5) OPTS.demoBar = true
    return await buildWidget()          // stages 4, 5, 6: the real layout (4: no bar, 5: demo bar, 6: everything)
  }
  const w = new ListWidget(); w.setPadding(12, 14, 10, 14)
  await applyAppearance(w, family)
  // ---- stage 1: text only, no network ----
  mark("s1-text")
  bisLine(w, "Vault Plays bisect  BG " + BG, 11).font = Font.boldSystemFont(11)
  bisLine(w, "runsInWidget " + config.runsInWidget + "  runsInApp " + config.runsInApp + "  family " + family, 9)
  try { bisLine(w, "Intl CT: " + ctDay(now) + "  lock " + tipTxt(lockTs(now)), 9) } catch (e) { bisLine(w, "Intl FAIL: " + e.message, 9, new Color("#FF453A")) }
  try {
    const fm = FileManager.local(), d = fm.joinPath(fm.cacheDirectory(), "vault-plays"); if (!fm.fileExists(d)) fm.createDirectory(d, true)
    const f = fm.joinPath(d, "bisect-probe.txt"); fm.writeString(f, "x" + now); bisLine(w, "FileManager.local ok (" + fm.readString(f).length + " chars)", 9)
  } catch (e) { bisLine(w, "FileManager FAIL: " + e.message, 9, new Color("#FF453A")) }
  if (STAGE >= 2) {
    // ---- stage 2: fetch ONLY widget.json (about 1 to 2 KB of text). No board, no plays feed, no current.json. ----
    mark("s2-net")
    const t1 = Date.now()
    const raw = await cached(WIDGET_URL, "widget-feed.json", 4, "text")
    let feed = null
    try { feed = JSON.parse(raw) } catch (e) {}
    bisLine(w, "widget.json " + (raw ? raw.length + " B" : "FAILED") + "  " + (Date.now() - t1) + "ms  parse " + (feed ? "ok" : "FAILED"), 9)
    bisLine(w, feed ? ("date " + feed.date + "  locked " + feed.locked + "  prop " + (feed.prop ? feed.prop.title : "none") + "  game " + (feed.game ? feed.game.line : "none")) : "no feed", 9)
    if (STAGE >= 3) {
      // ---- stage 3: headshot and logo from the feed (120 px combiner URLs), plain addImage ----
      mark("s3-img")
      const t3 = Date.now()
      const hs = await bisImg((feed && feed.prop && feed.prop.img) || "https://a.espncdn.com/i/headshots/nba/players/full/3102530.png")
      const lg = await bisImg((feed && feed.game && feed.game.imgs && feed.game.imgs[0]) || "https://a.espncdn.com/i/teamlogos/ncaa/500/55.png")
      const row = w.addStack(); row.layoutHorizontally(); row.centerAlignContent()
      for (const im of [hs, lg]) { if (!im) { bisLine(row, "img FAIL", 9); continue }; noteImg(im); const wi = row.addImage(im); wi.imageSize = new Size(38, 38); row.addSpacer(6) }
      bisLine(w, "images " + STATS.imgs + "  ~" + Math.round(STATS.img / 1024) + "K decoded  " + (Date.now() - t3) + "ms", 9)
    }
  }
  bisLine(w, bisStageText(STAGE), 8, new Color("#5EEAB0")).font = Font.boldSystemFont(8)
  return w
}
let w, failure = null
try {
  w = await bisectWidget()
} catch (e) {
  failure = "at " + CUR_STAGE + ": " + String((e && e.message) || e)
  w = errorWidget(e)
  bisLine(w, "stage " + STAGE + " FAILED " + failure, 9, new Color("#FF453A"))
}
mark("done")
writeLog({ failure, bisectStage: STAGE, layout: LAYOUT, bg: BG })
await vpFinish(w)
// @@MAIN-END

// ---- appearance: glass (default) or frosted wallpaper crop ----
function frostPath(fam) {
  const fm = FileManager.local(), dir = fm.joinPath(fm.documentsDirectory(), "vault-plays-lock")
  if (!fm.fileExists(dir)) fm.createDirectory(dir, true)
  return fm.joinPath(dir, "frost-" + fam + ".png")
}
function frostImg(fam) { const fm = FileManager.local(), p = frostPath(fam); return fm.fileExists(p) ? fm.readImage(p) : null }
function veil(w, colors) { const g = new LinearGradient(); g.locations = [0, 1]; g.colors = colors; w.backgroundGradient = g }
async function applyAppearance(w, fam) {
  if (APPEARANCE === "solid") { w.backgroundColor = new Color("#1c1c1e"); return }
  const crop = APPEARANCE === "frosted" ? frostImg(fam) : null
  if (crop) { w.backgroundImage = crop; veil(w, [new Color("#000000", 0.28), new Color("#000000", 0.4)]); return }
  // No solid fill. A very light veil only; iOS 27.2+ can replace this with a real wallpaper reveal.
  w.backgroundColor = new Color("#ffffff", 0)
  try { w.backgroundStyle = "transparent" } catch (e) {}
  veil(w, [new Color("#ffffff", 0.16), new Color("#000000", 0.12)])
}
async function ask(msg, actions) {
  const a = new Alert(); a.message = msg
  for (const x of actions) a.addAction(x)
  return await a.presentAlert()
}
function cropImage(img, x, y, w, h) {
  const d = new DrawContext(); d.size = new Size(w, h); d.drawImageAtPoint(img, new Point(-x, -y)); return d.getImage()
}
}
try { await vpBody() } catch (e) { vpEmergency(e) }

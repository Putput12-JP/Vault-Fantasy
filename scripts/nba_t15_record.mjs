/* Official Sharp Money NBA record under the T-15 restatement in gates.js.
   Usage: node scripts/nba_t15_record.mjs --plays=... --passed=... --kreads=... [--backfill=...]
   Prints current official (NBA_T15_SINCE cut) vs the same rows under the old lock (cut moved to +inf),
   and a first-seen-timing filter that is NOT a T-15 price backtest. */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const gates = createRequire(import.meta.url)(resolve(ROOT, 'sharp-money', 'v2', 'gates.js'));
const arg = (k, d) => { const a = process.argv.find(x => x.startsWith('--' + k + '=')); return a ? a.split('=').slice(1).join('=') : d; };
const load = p => { try { return JSON.parse(readFileSync(p, 'utf8')); } catch { return null } };

function payoutUnits(p) {
  if (p.status === 'won') {
    const pr = p.first && p.first.price && p.first.price.p;
    if (pr > 0 && pr < 1) return +(1 / pr - 1).toFixed(3);
    return p.units;
  }
  if (p.status === 'lost') return -1;
  if (p.status === 'push' || p.status === 'void') return 0;
  return null;
}

function official(plays, passed, backfill) {
  const playMap = { ...((plays && plays.plays) || plays || {}) };
  const passMap = { ...((passed && passed.plays) || passed || {}) };
  if (backfill && backfill.plays) Object.assign(playMap, backfill.plays);
  if (backfill && backfill.passed) Object.assign(passMap, backfill.passed);
  const playRows = Object.values(playMap);
  const seen = new Set(playRows.map(p => p.id));
  const base = playRows.filter(p => !gates.heldBack(p).length);
  for (const p of Object.values(passMap)) {
    if (gates.promoted && gates.promoted(p) && !seen.has(p.id)) { base.push(p); seen.add(p.id); }
  }
  const out = gates.capOut(base);
  return base.filter(p => !out.has(p.id));
}

function rec(rows, pred = () => true) {
  const s = rows.filter(pred);
  let w = 0, l = 0, v = 0, o = 0, pu = 0, units = 0;
  for (const p of s) {
    if (p.status === 'won') { w++; units += (p.units != null ? p.units : payoutUnits(p)); }
    else if (p.status === 'lost') { l++; units += (p.units != null ? p.units : -1); }
    else if (p.status === 'push') pu++;
    else if (p.status === 'void') v++;
    else o++;
  }
  const n = w + l;
  const roi = n ? units / n : null;
  return { logged: s.length, w, l, push: pu, void: v, open: o, n, units: +units.toFixed(2), roi, wl: `${w}-${l}`, roiPct: roi == null ? null : +(roi * 100).toFixed(1) };
}

function fmt(r) {
  return `${r.wl}, ${r.units >= 0 ? '+' : ''}${r.units.toFixed(2)}u, ROI ${r.roiPct == null ? '-' : (r.roiPct >= 0 ? '+' : '') + r.roiPct + '%'}, n=${r.n} (logged ${r.logged}, open ${r.open}, void ${r.void})`;
}

function isNba(p) { return p.sport === 'nba'; }
function isProp(p) { return p.sport === 'nba' && p.kind === 'prop'; }
function ruleOf(p) { return p.rule || (p.sport === 'nba' && p.kind === 'prop' ? 'gate' : p.kind === 'prop' ? 'prop' : 'game'); }
function after(ts) { return p => isNba(p) && p.firstSeen >= ts; }
function tipNight(p) {
  return new Date((p.start + 6 * 3600) * 1000).toISOString().slice(0, 10); // rough; official uses America/Chicago via nightOf
}

const plays = load(resolve(arg('plays', 'data/v2_plays.json')));
const passed = load(resolve(arg('passed', 'data/v2_passed.json')));
const kreads = load(resolve(arg('kreads', 'data/v2_nba_kalshi_reads.json')));
const backfill = load(arg('backfill') || resolve(ROOT, 'data/v2_backfill.json'));
if (kreads && gates.setKalshiReads) gates.setKalshiReads(kreads);

const SINCE = gates.GATES.NBA_T15_SINCE;
const CAP_SINCE = gates.GATES.NBA_CAP_SINCE;
const RULE586 = 1795630800; // Nov 25, 2026 6:00 PM CT approx (PR #586)

const current = official(plays, passed, backfill);
const saved = gates.GATES.NBA_T15_SINCE;
gates.GATES.NBA_T15_SINCE = 1e15; // old lock for every row
const oldAll = official(plays, passed, backfill);
gates.GATES.NBA_T15_SINCE = CAP_SINCE; // first-seen filter from the cap cut, NOT a price backtest
const hypCap = official(plays, passed, backfill);
gates.GATES.NBA_T15_SINCE = RULE586;
const hyp586 = official(plays, passed, backfill);
gates.GATES.NBA_T15_SINCE = saved;

const slices = [
  ['All official NBA', isNba],
  ['NBA props', isProp],
  ['NBA game lines', p => isNba(p) && p.kind !== 'prop'],
  ['gate (rule C, retired forward-only 2026-12-19)', p => isProp(p) && ruleOf(p) === 'gate'],
  ['nba-aplus', p => p.rule === 'nba-aplus'],
  ['nba-reb-a', p => p.rule === 'nba-reb-a'],
  ['nba-m6-edge', p => p.rule === 'nba-m6-edge'],
  ['nba-7preset', p => p.rule === 'nba-7preset'],
  ['nba-ast-a', p => p.rule === 'nba-ast-a'],
  ['nba-sig5', p => p.rule === 'nba-sig5'],
  ['Since cap (firstSeen >= NBA_CAP_SINCE)', p => isNba(p) && p.firstSeen >= CAP_SINCE],
  ['Since #586 (~Nov 25 6pm CT)', p => isNba(p) && p.firstSeen >= RULE586],
  ['From T-15 cut (firstSeen >= NBA_T15_SINCE)', p => isNba(p) && p.firstSeen >= SINCE],
];

function report(label, rows) {
  const r = rec(rows);
  return { label, ...r, text: fmt(r) };
}

const out = {
  NBA_T15_SINCE: SINCE,
  note: 'History before NBA_T15_SINCE is unchanged. Forward-only: already-graded rows keep their grades. The "first-seen within 15 min of tip" slices are a timing filter on first-sight rows, NOT a T-15 price backtest (prices and qualification were not rebuilt at T-15).',
  current: Object.fromEntries(slices.map(([n, f]) => [n, report(n, current.filter(f))])),
  oldRules: Object.fromEntries(slices.map(([n, f]) => [n, report(n, oldAll.filter(f))])),
  hypFirstSeenSinceCap: Object.fromEntries(slices.map(([n, f]) => [n, report(n, hypCap.filter(f))])),
  hypFirstSeenSince586: Object.fromEntries(slices.map(([n, f]) => [n, report(n, hyp586.filter(f))])),
};
function better(a, b) {
  if (!a || !b) return false;
  return (a.units > b.units + 0.001) || (a.roi != null && b.roi != null && a.roi > b.roi + 1e-6);
}
out.flags = [];
for (const n of Object.keys(out.current)) {
  if (better(out.current[n], out.oldRules[n])) out.flags.push(`current official looks better than old-rules official on "${n}"`);
  if (better(out.hypFirstSeenSinceCap[n], out.oldRules[n])) out.flags.push(`first-seen filter since cap looks better than current official on "${n}" (NOT a price backtest)`);
  if (better(out.hypFirstSeenSince586[n], out.oldRules[n])) out.flags.push(`first-seen filter since #586 looks better than current official on "${n}" (NOT a price backtest)`);
}
console.log(JSON.stringify(out, null, 2));

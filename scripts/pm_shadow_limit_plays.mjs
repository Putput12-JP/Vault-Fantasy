// Official-set NBA prop plays (Rule C and the nba-* rules), as the Plays page builds them, written as JSON for
// scripts/pm_shadow_limit.py. Read-only. Usage: node scripts/pm_shadow_limit_plays.mjs <ledger dir> <out.json>
// <ledger dir> holds v2_plays.json and v2_passed.json (branch sharp-data). Kalshi reads and the backfill come from data/ in this checkout.
import {readFileSync, writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {dirname, resolve} from 'node:path';
const R = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [D, OUT] = process.argv.slice(2);
if (!D || !OUT) { console.error('usage: node pm_shadow_limit_plays.mjs <ledger dir> <out.json>'); process.exit(2); }
const g = createRequire(import.meta.url)(R + '/sharp-money/v2/gates.js');
const L = p => JSON.parse(readFileSync(p, 'utf8'));
const plays = L(D + '/v2_plays.json'), passed = L(D + '/v2_passed.json'), kr = L(R + '/data/v2_nba_kalshi_reads.json'), bf = L(R + '/data/v2_backfill.json');
g.setKalshiReads(kr);
const pm = {...(plays.plays || plays)}, ps = {...(passed.plays || passed)};
if (bf.plays) Object.assign(pm, bf.plays);
if (bf.passed) Object.assign(ps, bf.passed);
const base = Object.values(pm).filter(p => !g.heldBack(p).length);
const seen = new Set(base.map(p => p.id));
for (const p of Object.values(ps)) if (g.promoted && g.promoted(p) && !seen.has(p.id)) { base.push(p); seen.add(p.id); }
const out = g.capOut(base);
const off = base.filter(p => !out.has(p.id) && p.sport === 'nba' && p.kind === 'prop' && p.status !== 'void');
const row = p => ({id: p.id, rule: p.rule || null, start: p.start, firstSeen: p.firstSeen, name: p.prop.name, mkt: p.prop.mkt, line: p.prop.line,
  side: p.prop.side, status: p.status, price: p.first.price.p, book: p.first.price.book || null});
off.sort((a, b) => a.id < b.id ? -1 : 1);
writeFileSync(OUT, JSON.stringify(off.map(row)));
console.error('official NBA prop plays:', off.length);

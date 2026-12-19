/* Reads a v2_plays.json document on stdin, prints {"ids": [...]}: the plays the Sharp Money / NBA Plays page counts (nba/ui/projections.template.html smPlaySet).
   Same functions, from the same module the page loads. No network, no writes. */
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
const G = createRequire(import.meta.url)('../../sharp-money/v2/gates.js');
const doc = JSON.parse(readFileSync(0, 'utf8'));
const rows = Object.values((doc && doc.plays) || {}).filter(p => p && typeof p === 'object');
const base = rows.filter(p => !G.heldBack(p).length);
const out = G.capOut(base);
process.stdout.write(JSON.stringify({ ids: base.filter(p => !out.has(p.id)).map(p => p.id) }));

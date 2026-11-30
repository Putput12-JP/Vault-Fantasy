/* Unit tests for the Polymarket ask fact line (v2.pm_ask) in the Price section of sv2-sharps.js.
   No dependencies: node sharp-money/sharps-v2/tests/sv2-novig.test.mjs. Every fixture is synthetic: no network, no _dev files. */
import vm from 'node:vm';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.join(HERE, '..');
const NOW = 1795278675;

function load() {
  const sandbox = {
    console, Intl, Date, Math, JSON, Object, Array, String, Number, RegExp, Promise, setTimeout, clearTimeout, setInterval, clearInterval,
    module: { exports: {} },
    location: { hostname: 'localhost', search: '?now=' + NOW, hash: '' },
    localStorage: { getItem: () => null, setItem() {} },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  for (const f of ['sv2-core.js', 'sv2-sharps.js']) vm.runInContext(fs.readFileSync(path.join(ROOT, f), 'utf8'), sandbox);
  return sandbox.module.exports;
}

let pass = 0, fail = 0;
function ok(name, cond, extra) { if (cond) { pass++; console.log('  ok   ' + name); } else { fail++; console.log('  FAIL ' + name + (extra !== undefined ? '  ' + JSON.stringify(extra) : '')); } }
function eq(name, a, b) { ok(name, JSON.stringify(a) === JSON.stringify(b), { got: a, want: b }); }

const SV2 = load();
SV2.sizesOk = () => true;
const P = SV2.sharpsPage;
const EM = String.fromCharCode(0x2014), EN = String.fromCharCode(0x2013);
const strip = (h) => h.replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
const NOT_WORDS = /Diamond|Odds Drop|\blean\b|\bleans\b|\bleaned\b/i;

const mkp = (v2, frozen) => ({ game: { ev: 'e1', sport: 'nba', gst: NOW + 7200, cut: NOW + 6300, frozen: !!frozen, vault: { away: 'MEM', home: 'CHA', teams: { away: ['Memphis Grizzlies', 'Grizzlies'], home: ['Charlotte Hornets', 'Hornets'] } },
  markets: { spread: { v2: Object.assign({ side: 'Hornets' }, v2) } } }, g: 'spread', sf: { side: 'Hornets', line: -3.5, price: 0.525 }, key: 'e1|spread', sport: 'nba', units: 1, tier: 'mixed', cut: NOW + 6300, facts: { tiered: true } });
const PIN = (state) => ({ state, pts: 2.3, t_a: 1.5, from: 105, to: -129, line: -3.5, rows: 12 });
const FL = (pin, line, extra) => Object.assign({ rule: 'v2f-2', span_min: 1290, window_min: 1440, pin, line, limit: null }, extra || {});
const NOVIG = (px, extra) => Object.assign({ px, t: NOW - 1200, since_min: 14 }, extra || {});   /* 10:11 AM CT, Sat Nov 21 */
const VF = (fair, why) => ({ pts: 0.4, fair, line: -3.5, why: why === undefined ? null : why });
const play = (o, frozen) => mkp(Object.assign({ flags: FL(PIN('quiet'), null) }, o), frozen);
const GRADE_A = { rule: 'mg-1', letter: 'A', against: false, basis: 'a_mark', a: 'toward', c: 'quiet', a_pts: 2.31, c_pts: null, cut: { m_a: 0.5, t_a: 1.5, x_a: 2.0, m_c: 1.0, t_c: 2.0, x_c: 3.5 }, why: null };

const ASK = (px, extra) => Object.assign({ px, t: NOW - 420, since_min: 7 }, extra || {});   /* 10:24 AM CT, Sat Nov 21 */
const withAsk = (a, frozen, extra) => play(Object.assign({ pm_ask: a }, extra || {}), frozen);
const price = (p) => strip(P.priceHtml(p));

console.log('the text: value, read time, and the age rule');
{
  eq('a live read 7 minutes old: the time and the age', P.pmAskText(ASK(0.44), false), 'Polymarket ask 44c, read 10:24 AM CT (7 min old)');
  eq('exactly 30 minutes is still the age wording', P.pmAskText(ASK(0.44, { since_min: 30 }), false), 'Polymarket ask 44c, read 10:24 AM CT (30 min old)');
  eq('31 minutes: the plain value with its date', P.pmAskText(ASK(0.44, { since_min: 31 }), false), 'Polymarket ask 44c, read Nov 21, 10:24 AM CT');
  eq('a frozen card is always the value with its date, even at 1 minute', P.pmAskText(ASK(0.44, { since_min: 1 }), true), 'Polymarket ask 44c, read Nov 21, 10:24 AM CT');
  eq('no since_min is not fresh', P.pmAskText({ px: 0.44, t: NOW - 420 }, false), 'Polymarket ask 44c, read Nov 21, 10:24 AM CT');
  eq('a price outside (0, 1) or not a number is nothing', [P.pmAskText(ASK(0), false), P.pmAskText(ASK(1), false), P.pmAskText(ASK(-0.2), false), P.pmAskText(ASK('0.4'), false), P.pmAskText(ASK(null), false), P.pmAskText(ASK(NaN), false), P.pmAskText(ASK(true), false)], [null, null, null, null, null, null, null]);
  eq('no time is nothing', [P.pmAskText({ px: 0.44, since_min: 3 }, false), P.pmAskText(null, false), P.pmAskText(undefined, false), P.pmAskText('x', false)], [null, null, null, null]);
}

console.log('the Price section');
{
  ok('a live play shows the ask line with its age', /Polymarket ask 44c, read 10:24 AM CT \(7 min old\)/.test(price(withAsk(ASK(0.44)))), price(withAsk(ASK(0.44))));
  ok('a frozen play shows the plain value and the date', /Polymarket ask 44c, read Nov 21, 10:24 AM CT/.test(price(withAsk(ASK(0.44), true))) && !/min old/.test(price(withAsk(ASK(0.44), true))));
  ok('an old live read shows the date and no age', /Polymarket ask 44c, read Nov 21, 10:24 AM CT/.test(price(withAsk(ASK(0.44, { since_min: 95 })))) && !/min old/.test(price(withAsk(ASK(0.44, { since_min: 95 })))));
  ok('v2.pm_ask null (not logged, older card) gives no line, no placeholder', !/Polymarket ask/.test(price(withAsk(null))) && !/Polymarket ask/.test(price(play({}))));
  ok('v2.pm_ask with the reason key only gives no line', !/Polymarket ask/.test(price(play({ pm_ask: null, pm_ask_why: 'not_logged' }))));
  ok('a bad stored ask (px 1, a string, no time) gives no line', ['1', '"0.5"', 'null'].every((x) => !/Polymarket ask/.test(price(play({ pm_ask: { px: JSON.parse(x), t: NOW - 60, since_min: 1 } })))) && !/Polymarket ask/.test(price(play({ pm_ask: { px: 0.5 } }))));
  const withNv = price(play({ pm_ask: ASK(0.44), exec: { novig: { px: 0.735, t: NOW - 1200, since_min: 14 } }, vs_fair: VF(0.7363) }));
  ok('it sits beside the Novig line and neither changes the other', /Polymarket ask 44c, read 10:24 AM CT \(7 min old\)/.test(withNv) && /Novig 73\.5c \(-277\), unchanged since 10:11 AM CT \(14 min old\); 0\.[0-9]% (above|below) Pinnacle's fair price, before fees/.test(withNv), withNv);
  ok('the ask line carries no gap, fair, edge or fee wording', !/Polymarket ask[^.]*(above|below|fair|edge|EV|gap|fee)/i.test(withNv.replace(/Novig[\s\S]*$/, '')));
}

ok('pmAskOf: a stored ask reads, a price at 0 or 1, a string, no time or no block is null', P.pmAskOf(withAsk(ASK(0.44))).px === 0.44 && [ASK(1), ASK(0), ASK('0.4'), { px: 0.4 }, null].every((a) => P.pmAskOf(withAsk(a)) === null) && P.pmAskOf(play({})) === null);

console.log('the legacy sf.exec shape still reads as before (no since_min)');
{
  eq('legacy line', P.execLines({ exec: { pm_ask: { px: 0.56, t: 1795278420 } } })[0], 'Polymarket ask 56c (10:27 AM CT)');
  eq('malformed legacy gives nothing', P.execLines({ exec: { pm_ask: { px: null } } }), []);
}

console.log('it stays out of the tier, the grade, the size, the write-up, the chips and the share image');
{
  const a = play({ pm_ask: ASK(0.44) }), b = play({ pm_ask: null });
  const blob = (p) => JSON.stringify([P.tileFacts(p), P.flagChips(p), P.movesOf(p), P.sizeCell(p), P.vsFairCell(p)]);
  eq('the tiles, chips, size and vs-fair cells are identical with and without an ask', blob(a), blob(b));
  ok('the write-up never names the ask', !/Polymarket ask|bestAsk|pm_ask/.test(strip(P.writeupHtml(a, {}))));
  ok('the tile facts never name the ask', !/ask/i.test(JSON.stringify(P.tileFacts(a))));
  const share = fs.readFileSync(path.join(ROOT, 'sv2-share.js'), 'utf8');
  ok('the share module does not read pm_ask', !/pm_ask|pmAsk/.test(share));
  const texts = [P.pmAskText(ASK(0.44), false), P.pmAskText(ASK(0.44), true)].join(' ');
  ok('no em or en dash, no unfilled slot, none of the forbidden words, no book other than Polymarket', !texts.includes(EM) && !texts.includes(EN) && !/[{}]|undefined|\bnull\b|NaN/.test(texts) && !new RegExp('\\b(' + SV2.copy.forbidden.join('|') + ')\\b', 'i').test(texts) && !/Pinnacle|Kalshi|Novig|DraftKings/.test(texts), texts);
  ok('"read" is the scan read time: no wording that makes the ask a quote you can take', !/lift|take it|available|executable/i.test(texts));
}

console.log('\n' + pass + ' pass, ' + fail + ' fail');
process.exit(fail ? 1 : 0);

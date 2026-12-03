/* Wiring test for the Sharps page on the NBA page's Sharps tab. No dependencies: node sharp-money/sharps-v2/tests/nba-embed-wiring.test.mjs
   The NBA page (nba/projections.html, generated from nba/ui/projections.template.html) loads sharp-money/sharps-v2/embed.js after side-cards.js, which swaps the tab's
   mount for the Sharps page. This file checks that both NBA files carry the same wiring, that the cache key matches the two Sharp Money shells, that the page's own
   element rules cannot reach the Sharps page, and that the ?legacy=1 escape hatch still keeps the classic card. Static checks on purpose: a broken edit must fail here. */
import vm from 'node:vm';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.join(HERE, '..', '..', '..');
const read = (...p) => fs.readFileSync(path.join(REPO, ...p), 'utf8');
const NBA = { 'nba/projections.html': read('nba', 'projections.html'), 'nba/ui/projections.template.html': read('nba', 'ui', 'projections.template.html') };
const SHELLS = { 'sharp-money/index.html': read('sharp-money', 'index.html'), 'sharp-money/new/index.html': read('sharp-money', 'new', 'index.html') };
const EMBED = read('sharp-money', 'sharps-v2', 'embed.js');

let pass = 0, fail = 0;
function ok(name, cond, extra) { if (cond) { pass++; console.log('  ok   ' + name); } else { fail++; console.log('  FAIL ' + name + (extra !== undefined ? '  ' + JSON.stringify(extra) : '')); } }

const tagOf = (html, file) => { const m = new RegExp('<script src="[^"]*' + file.replace(/[.]/g, '\\.') + '\\?v=([A-Za-z0-9]+)"[^>]*></script>').exec(html); return m ? { v: m[1], at: m.index, tag: m[0] } : null; };

console.log('embed.js is loaded by the NBA page, after side-cards.js and following.js');
for (const [name, html] of Object.entries(NBA)) {
  const sc = tagOf(html, 'side-cards.js'), fo = tagOf(html, 'following.js'), em = tagOf(html, 'sharps-v2/embed.js');
  ok(name + ': has the embed.js tag', !!em);
  ok(name + ': embed.js comes after side-cards.js and following.js', !!(em && sc && fo && em.at > sc.at && em.at > fo.at), { sc: sc && sc.at, fo: fo && fo.at, em: em && em.at });
  ok(name + ': the tag is deferred, like side-cards.js, so VaultSideCards exists before the Sharps tab mounts', !!(em && /\sdefer>/.test(em.tag) && sc && /\sdefer>/.test(sc.tag)));
  ok(name + ': the Sharps tab still mounts through VaultSideCards.mountPage with sport nba', /VaultSideCards\.mountPage\(\$\('provsharps'\), \{skin: 'nba', sport: 'nba'\}\)/.test(html));
  ok(name + ': nothing else on the page calls VaultSideCards or VaultFollowing (the swap changes only that mount)', (html.match(/VaultSideCards\b/g) || []).length === 2 && !/VaultFollowing\./.test(html.replace(/<script src="[^"]*following\.js[^"]*"[^>]*>/, '')), (html.match(/VaultSideCards\b/g) || []).length);
}

console.log('the embed cache key matches the two Sharp Money shells');
{
  const shellKeys = Object.entries(SHELLS).map(([n, h]) => [n, (tagOf(h, 'sharps-v2/embed.js') || {}).v]);
  ok('both shells carry an embed.js key', shellKeys.every(([, v]) => !!v), shellKeys);
  ok('the two shells carry the same key', new Set(shellKeys.map(([, v]) => v)).size === 1, shellKeys);
  for (const [name, html] of Object.entries(NBA)) ok(name + ': same embed.js key as the shells', (tagOf(html, 'sharps-v2/embed.js') || {}).v === shellKeys[0][1], { nba: (tagOf(html, 'sharps-v2/embed.js') || {}).v, shell: shellKeys[0][1] });
}

console.log('the two NBA files carry identical wiring');
{
  const grab = html => {
    const css = /\/\* Sharps page \(sharp-money\/sharps-v2\) on the Sharps tab[\s\S]*?<\/style>/.exec(html);
    const js = /\/\/ sharp-money\/sharps-v2\/embed\.js \(loaded after side-cards\.js\)[\s\S]*?const go = \(\) => window\.VaultSideCards/.exec(html);
    return { css: css && css[0], js: js && js[0], tag: (tagOf(html, 'sharps-v2/embed.js') || {}).tag };
  };
  const a = grab(NBA['nba/projections.html']), b = grab(NBA['nba/ui/projections.template.html']);
  ok('the CSS block exists in both', !!a.css && !!b.css);
  ok('the script block exists in both', !!a.js && !!b.js);
  ok('the CSS block is identical', a.css === b.css);
  ok('the script block is identical', a.js === b.js);
  ok('the script tag is identical', !!a.tag && a.tag === b.tag);
}

console.log('the page\'s own element rules cannot reach the Sharps page');
for (const [name, html] of Object.entries(NBA)) {
  const css = (/\/\* Sharps page \(sharp-money\/sharps-v2\) on the Sharps tab[\s\S]*?<\/style>/.exec(html) || [''])[0];
  ok(name + ': main, table, th, td, footer, headings, p and li go back to the browser default inside .sv2', /:where\(\.sv2\) :is\(main,table,th,td,footer,footer b,h1,h2,h3,h4,p,li\)\{all:revert\}/.test(css));
  ok(name + ': it is (0,0,2) (:where adds nothing, :is takes footer b), lower than every .sv2-* rule on those elements ((0,1,1) or higher), so the Sharps page\'s own rules still win', !/(^|\n)\.sv2 /.test(css) && !/#provsharps\s+(main|table|td|th|footer|p|li|h[1-4])\b/.test(css));
  ok(name + ': it comes after the page\'s own bare main, table, td and footer rules', html.indexOf('\ntable{width:100%;border-collapse:collapse;min-width:820px}') > 0 && html.indexOf('\ntable{width:100%;border-collapse:collapse;min-width:820px}') < html.indexOf('/* Sharps page (sharp-money/sharps-v2) on the Sharps tab') && html.indexOf('\nfooter{') < html.indexOf('/* Sharps page (sharp-money/sharps-v2) on the Sharps tab'));
  ok(name + ': the sticky rail and day bands start below the page bar (--nba-bar-h)', /#provsharps\{--sv2-sticky-top:var\(--nba-bar-h,56px\)\}/.test(css) && /\.sv2-col-rail\{top:calc\(var\(--nba-bar-h,56px\) \+ 12px\)\}/.test(css) && /document\.documentElement\.style\.setProperty\('--nba-bar-h'/.test(html));
  ok(name + ': the Sharps page root is isolated, so its z-index 30 popovers stay below the page bar (z 10) and the phone dock (z 20)', /#provsharps \.sv2-root\{isolation:isolate\}/.test(css));
  ok(name + ': Appearance > Compact does not shrink the Sharps page cells (10px table cells, 7px Record stat tables)', /:root\[data-density="compact"\] :where\(\.sv2 \.sv2-tb-c\):is\(td,th\)\{padding-top:10px;padding-bottom:10px\}/.test(css) && /:root\[data-density="compact"\] :where\(\.sv2-rec-st\) :is\(td,th\)\{padding-top:7px;padding-bottom:7px\}/.test(css));
  ok(name + ': the Compact override is after the page\'s own Compact td rule, same specificity', html.indexOf(':root[data-density="compact"] td') > 0 && html.indexOf(':root[data-density="compact"] td') < html.indexOf(':root[data-density="compact"] :where(.sv2 .sv2-tb-c)'));
  ok(name + ': the bar height is zero when the bar is not sticky (phone) and is set every time the tab opens', /getComputedStyle\(bar\)\.position === 'sticky' \? bar\.offsetHeight : 0/.test(html) && /\n    window\.__svBarH\(\);\n/.test(html));
}

console.log('links the Sharps page draws that this page does not have');
for (const [name, html] of Object.entries(NBA)) {
  ok(name + ': a wallet link goes to the standalone Sharps page, in a new tab, with the sport and wallet kept', /a\[href\^="#following\/acct\/"\]/.test(html) && html.includes("'../sharp-money/sharps-v2/index.html' + h") && html.includes("a.target = '_blank'; a.rel = 'noopener'") && /__svSharpsLinks\.observe\(\$\('provsharps'\), \{childList: true, subtree: true\}\)/.test(html));
  ok(name + ': Play record goes to the Sharp Money record page, not to the site root', html.includes('a[href="../new/#vrecord"]') && html.includes("'../sharp-money/new/#vrecord'"));
  ok(name + ': the load-failure link keeps the Sharps tab', html.includes('a[href="?legacy=1"]') && html.includes("'?legacy=1#sharps'"));
  ok(name + ': the page title stays Vault NBA while the Sharps page runs', /__svTitleGuard\.observe\(tt, \{childList: true, characterData: true, subtree: true\}\)/.test(html) && /document\.title !== keep\) document\.title = keep/.test(html));
  ok(name + ': the Sharps page has no sport strip here, because the host passes a sport', /sport: 'nba'\}\)/.test(html));
}
{
  const idx = EMBED.indexOf("a[href^=\"#following/acct/\"]");
  ok('embed.js only takes over a link whose href still starts with #following/acct/, so a link this page rewrote is left to the browser', idx > 0);
}

console.log('the legacy escape hatch keeps the classic card');
function runEmbed({ search, stored, pathname }) {
  const classic = function (el, o) { return 'classic'; };
  const store = Object.assign({}, stored), attrs = {};
  const sandbox = {
    console, URL, Promise, RegExp, setTimeout, clearTimeout,
    location: { search, pathname: pathname || '/nba/projections.html', href: 'http://x/nba/projections.html' + search },
    sessionStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
    document: { currentScript: { src: 'http://x/sharp-money/sharps-v2/embed.js?v=31' }, addEventListener() {}, documentElement: { hasAttribute: () => false, setAttribute: (k, v) => { attrs[k] = v; } } },
  };
  sandbox.window = sandbox;
  sandbox.VaultSideCards = { mountPage: classic, Page: undefined };
  sandbox.VaultFollowing = { mountPage: classic };
  vm.createContext(sandbox);
  vm.runInContext(EMBED, sandbox);
  return { classic, SC: sandbox.VaultSideCards, FO: sandbox.VaultFollowing, store, attrs };
}
{
  const a = runEmbed({ search: '?legacy=1', stored: {} });
  ok('?legacy=1 leaves VaultSideCards.mountPage as the classic card', a.SC.mountPage === a.classic);
  ok('?legacy=1 leaves VaultFollowing.mountPage alone too', a.FO.mountPage === a.classic);
  ok('?legacy=1 is remembered for the browser tab (sessionStorage sm-legacy)', a.store['sm-legacy'] === '1');
  const b = runEmbed({ search: '', stored: { 'sm-legacy': '1' } });
  ok('a remembered legacy tab keeps the classic card without the query', b.SC.mountPage === b.classic);
  const c = runEmbed({ search: '', stored: {} });
  ok('without legacy the Sharps tab mount is swapped for the Sharps page', c.SC.mountPage !== c.classic && typeof c.SC.mountPage === 'function');
  ok('without legacy nothing is written to sessionStorage', Object.keys(c.store).length === 0);
  ok('the NBA page keeps its own theme: embed.js does not pin data-theme on /nba/projections.html', !('data-theme' in c.attrs), c.attrs);
  const e = runEmbed({ search: '', stored: {}, pathname: '/sharp-money/new/' });
  ok('control: the phone shell path still pins the dark theme, so the check above can fail', e.attrs['data-theme'] === 'dark', e.attrs);
}

console.log('\n' + pass + ' pass, ' + fail + ' fail');
process.exit(fail ? 1 : 0);

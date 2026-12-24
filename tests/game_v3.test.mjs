import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const G = require('../sharp-money/game-v3.js');

function makeGame(over = {}) {
  return {
    key: 'nba:295148',
    sport: 'nba',
    start: 1798250000,
    status: 'scheduled',
    away: { name: 'Oklahoma City Thunder', short: 'Thunder', abbr: 'OKC', color: '#007ac1' },
    home: { name: 'Minnesota Timberwolves', short: 'Timberwolves', abbr: 'MIN', color: '#0c2340' },
    open: { sp: { line: -4.0, away: -110, home: -110 }, tot: { line: 224.5, over: -110, under: -110 }, ml: { away: 145, home: -170 } },
    pin: { sp: { line: -5.5, away: -108, home: -108 }, tot: { line: 225.5, over: -105, under: -111 }, ml: { away: 165, home: -195 }, lim: { ml: 5000, sp: 10000, tot: 5000 } },
    soft: {
      DraftKings: { sp: { line: -5.5, away: -110, home: -110 }, tot: { line: 225.5, over: -110, under: -110 }, ml: { away: 160, home: -192 } },
      FanDuel: { sp: { line: -4.5, away: -104, home: -118 }, tot: { line: 225.5, over: -106, under: -114 }, ml: { away: 162, home: -194 } },
      BetMGM: { sp: { line: -5.5, away: -110, home: -110 }, tot: { line: 225.5, over: -110, under: -110 }, ml: { away: -115, home: -105 } },
      BetRivers: { sp: { line: -5.5, away: -110, home: -110 }, tot: { line: 225.5, over: -110, under: -110 }, ml: { away: 158, home: -190 } }
    },
    behind: [
      { book: 'FanDuel', m: 'sp', side: 'home', price: -118, hline: -4.5, line: -4.5, fair: 0.553, ev: 0.021 },
      { book: 'BetMGM', m: 'ml', side: 'home', price: -105, fair: 0.65, ev: 0.27 }
    ],
    stale: [],
    xref: {
      kal: {
        t: 1798150013,
        sp: [[-9.5, 0.38, 0.39, 1], [-7.5, 0.43, 0.44, 3278], [-5.5, 0.52, 0.53, 12892], [-3.5, 0.59, 0.60, 2360], [-1.5, 0.64, 0.65, 66]],
        tot: [[221.5, 0.55, 0.57, 1282], [223.5, 0.52, 0.54, 5912], [225.5, 0.47, 0.48, 337], [227.5, 0.42, 0.44, 3151]]
      },
      pm: {
        t: 1798149983,
        sp: [[-7.5, 0.44, 0.45, 28528], [-5.5, 0.52, 0.53, 39518], [-4.5, 0.55, 0.56, 25751], [-3.5, 0.58, 0.60, 28823]],
        tot: [[223.5, 0.52, 0.54, 29271], [225.5, 0.48, 0.49, 31246], [227.5, 0.43, 0.44, 28988]]
      },
      nov: {
        t: 1798149991,
        sp: [[-5.5, 0.51, 0.53, 7926]],
        tot: [[225.5, 0.47, 0.48, 8532]]
      }
    },
    splits: { sp: { away: { t: 58, m: 42 }, home: { t: 42, m: 58 } } },
    flow: { sharp: { 'ml:home': 12500, 'ml:away': 0, 'sp:home': 0, 'sp:away': 0 } },
    accts: [{ who: 'sharp1', m: 'ml', side: 'home', usd: 12500 }],
    tickets: [{ src: 'Kalshi', m: 'ml', side: 'home', px: 0.64, usd: 15000, ts: 1798249000 }],
    props: [{ player: 'Anthony Edwards', stat: 'Points', line: 26.5, outs: ['Over', 'Under'], px: [0.54, 0.46], usd: [4200, 3100] }],
    kprops: [{ player: 'Shai Gilgeous-Alexander', stat: 'Points', top: { k: 30, px: 0.52 }, vol24: 18500, rungs: 5 }],
    pinHist: [[1798200000, 0.61, -4.0, 0.50, 224.5, 0.50], [1798230000, 0.65, -5.5, 0.50, 225.5, 0.51]],
    ...over
  };
}

test('candidatesForGame matches game plays AND NBA/NFL prop plays, separates held-back rows, and drops bad BetMGM ML', () => {
  const gNba = makeGame();
  const gNfl = makeGame({
    key: 'nfl:2026:kc-pit',
    sport: 'nfl',
    start: 1798240000,
    away: { name: 'Chiefs', short: 'Chiefs', abbr: 'KC' },
    home: { name: 'Steelers', short: 'Steelers', abbr: 'PIT' }
  });
  const D = { games: [gNba, gNfl] };
  const built = {
    all: [
      { id: 'g1', tier: 'play', kind: 'book', sport: 'nba', gk: gNba.key, m: 'sp', price: { book: 'FanDuel', am: -118 }, worst: 0.021, title: 'MIN -4.5' },
      { id: 'p1', tier: 'play', kind: 'prop', sport: 'nba', start: gNba.start, matchup: { away: 'OKC', home: 'MIN' }, worst: 0.052, title: 'Anthony Edwards Over 26.5 Pts', price: { book: 'DraftKings', am: -110 } },
      { id: 'bad1', tier: 'play', kind: 'book', sport: 'nba', gk: gNba.key, m: 'ml', price: { book: 'BetMGM', am: -105 }, worst: 0.27, title: 'Bad BetMGM ML' },
      { id: 'w1', tier: 'watch', kind: 'exch', sport: 'nba', gk: gNba.key, worst: 0.025, title: 'Novig Over 225.5', reasons: ['One reference only'] },
      { id: 'nfl1', tier: 'play', kind: 'prop', sport: 'nfl', start: gNfl.start, row: { team: 'KC' }, worst: 0.041, title: 'Travis Kelce Over 5.5 Rec', price: { book: 'FanDuel', am: -115 } }
    ]
  };

  const nbaRes = G.candidatesForGame(D, gNba, built);
  assert.equal(nbaRes.plays.length, 2);
  assert.equal(nbaRes.plays[0].id, 'p1'); // prop play ranked first by edge
  assert.equal(nbaRes.plays[1].id, 'g1');
  assert.equal(nbaRes.held.length, 1);
  assert.equal(nbaRes.held[0].id, 'w1');

  const nflRes = G.candidatesForGame(D, gNfl, built);
  assert.equal(nflRes.plays.length, 1);
  assert.equal(nflRes.plays[0].id, 'nfl1');
});

test('bookLagRows merges book_age.json, puts behind books first, and strips bad BetMGM ML', () => {
  const g = makeGame();
  const now = 1798245000;
  const ageFile = {
    games: {
      [g.key]: {
        sp: {
          pin: -5.5,
          pin_moved: now - 600,
          books: {
            DraftKings: { v: -5.5, changed: now - 500, same: true },
            FanDuel: { v: -4.5, changed: now - 1800, same: false },
            BetRivers: { v: -5.0, changed: now - 300, same: false }
          }
        },
        ml: {
          pin: 0.65,
          pin_moved: now - 600,
          books: {
            DraftKings: { v: 0.65, changed: now - 500, same: true },
            BetMGM: { v: 0.50, changed: now - 2000, same: false }
          }
        }
      }
    }
  };

  const rows = G.bookLagRows(g, ageFile, now);
  assert.equal(rows.length, 2);
  const sp = rows.find(r => r.m === 'sp');
  assert.equal(sp.behindCount, 1);
  assert.equal(sp.books[0].book, 'FanDuel');
  assert.equal(sp.books[0].behind, true);
  assert.equal(sp.books[1].book, 'BetRivers');
  assert.equal(sp.books[2].book, 'DraftKings');

  const ml = rows.find(r => r.m === 'ml');
  assert.equal(ml.books.some(b => b.book === 'BetMGM'), false);
});

test('altLadderRows parses real g.xref Kalshi/Polymarket/Novig ladders and flags the main Pinnacle rung', () => {
  const g = makeGame();
  const sp = G.altLadderRows(g, 'sp');
  assert.ok(sp.rows.length >= 5);
  const main = sp.rows.find(r => r.isMain);
  assert.ok(main);
  assert.equal(main.line, -5.5);
  assert.ok(main.kal && main.pm && main.nov);
  assert.ok(Math.abs(main.kal.mid - 0.525) < 1e-6);
  assert.ok(Math.abs(main.avgMid - 0.52333) < 1e-3);

  const tot = G.altLadderRows(g, 'tot');
  const tMain = tot.rows.find(r => r.isMain);
  assert.ok(tMain);
  assert.equal(tMain.line, 225.5);
  assert.equal(tMain.nov.depth, 8532);
});

test('gameAlerts drops corrupt BetMGM ML alerts and nonZeroFlow hides $0 markets', () => {
  const g = makeGame();
  const now = 1798249500;
  const D = {
    games: [g],
    alerts: [
      { id: '1', game: g.key, ts: now - 100, type: 'behind', m: 'ml', book: 'BetMGM', ev: 0.27, text: 'bad mgm' },
      { id: '2', game: g.key, ts: now - 200, type: 'behind', m: 'sp', book: 'FanDuel', ev: 0.021, text: 'good fd' },
      { id: '3', game: 'other:game', ts: now - 50, type: 'behind', m: 'sp', book: 'FanDuel', ev: 0.03, text: 'other game' }
    ]
  };
  const al = G.gameAlerts(D, g, now);
  assert.equal(al.length, 1);
  assert.equal(al[0].id, '2');

  const nz = G.nonZeroFlow(g);
  assert.equal(nz.length, 1);
  assert.equal(nz[0].m, 'ml');
  assert.equal(nz[0].rightUsd, 12500);
});

test('Game V3 wiring, copy hygiene, deep-link hydration fix, and Board go prop fix', () => {
  const js = fs.readFileSync('sharp-money/game-v3.js', 'utf8');
  assert.equal(/[—–]/.test(js), false, 'game-v3.js must not contain em/en dashes');
  assert.equal(/\b(proven|elite|lock|best bet|guaranteed)\b/i.test(js), false, 'game-v3.js must not use banned hype words');

  const desk = fs.readFileSync('sharp-money/index.html', 'utf8');
  assert.match(desk, /game-v3\.css\?v=\d+/);
  assert.match(desk, /game-v3\.js\?v=\d+/);
  assert.match(desk, /window\.VaultGame\?\(0,a\.jsx\)\(window\.VaultGame\.Game/);
  assert.match(desk, /!dn\[k\.key\]&&\(!\(gg\.pinHist&&gg\.pinHist\.length\)\|\|gg\.accts==null\)/);
  assert.match(desk, /window\.VaultBoard\.Board,\{D:o,inSport:C,st:y,set:f,gm:u,openGame:L,go:O=>\{location\.hash=O\},narrow:!smBW\}/);

  const mob = fs.readFileSync('sharp-money/new/index.html', 'utf8');
  assert.match(mob, /\.\.\/game-v3\.js\?v=\d+/);
  assert.match(mob, /vg\.candidatesForGame\(D,g,built\)/);
  assert.match(mob, /vg\.altLadderRows\(g,'sp'\)/);
  assert.match(mob, /vg\.nonZeroFlow\(g\)/);
  assert.match(mob, /vb\.rlmSummary\(g\)/);
  assert.match(mob, /#\(plays\|signals\|vrecord\|board\|game\\\//);
});

test('Game V3 React component renders cleanly in wide and narrow modes with zero runtime errors', () => {
  const g = makeGame({
    start: Math.floor(Date.now() / 1000) + 7200,
    bets: 9400,
    splits: { sp: { away: { t: 66, m: 42 }, home: { t: 34, m: 58 } } },
    model: { away: { pts: 109.2 }, home: { pts: 114.6 }, margin: 5.4, total: 223.8, homeWin: 0.64 }
  });
  const now = Math.floor(Date.now() / 1000);
  const D = {
    ts: now - 90,
    games: [g],
    alerts: [
      { id: 'a1', game: g.key, ts: now - 200, type: 'behind', m: 'sp', book: 'FanDuel', ev: 0.021, text: 'FD MIN -4.5 -118' },
      { id: 'a2', game: g.key, ts: now - 100, type: 'behind', m: 'ml', book: 'BetMGM', ev: 0.27, text: 'MGM -105' }
    ]
  };
  const mockU = {
    createElement(type, props, ...children) { return { type, props, children }; },
    useState(init) { return [typeof init === 'function' ? init() : init, () => {}]; },
    useEffect() {},
    useMemo(fn) { return fn(); },
    useRef(init) { return { current: init }; }
  };
  const prevWin = globalThis.window;
  globalThis.window = { __smKit: () => ({ U: mockU }) };
  try {
    const wideTree = G.Game({ D, gameK: g.key, openGame: () => {}, go: () => {}, goBoard: () => {}, narrow: false });
    const wideText = JSON.stringify(wideTree);
    assert.match(wideText, /1\. Active Plays & \+EV Edges/);
    assert.match(wideText, /Market Move & Reverse Line Movement/);
    assert.match(wideText, /Against 66% of US bets on OKC/);
    assert.match(wideText, /Book behind: FD MIN -4\.5 -118/);
    assert.match(wideText, /2\. Cross-Book Price Matrix/);
    assert.match(wideText, /3\. Alternate-Line Exchange Ladders/);
    assert.match(wideText, /Line Movement/);
    assert.match(wideText, /Filtered outlier moneyline feed from BetMGM/);
    assert.equal(wideText.includes('MGM -105'), false, 'corrupt BetMGM ML alert should be stripped');

    const narrowTree = G.Game({ D, gameK: g.key, openGame: () => {}, go: () => {}, goBoard: () => {}, narrow: true });
    assert.match(JSON.stringify(narrowTree), /is-narrow/);
  } finally {
    if (prevWin === undefined) delete globalThis.window;
    else globalThis.window = prevWin;
  }
});

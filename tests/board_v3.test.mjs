import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const B = require('../sharp-money/board-v3.js');

function makeGame(over = {}) {
  return {
    key: 'nba:2026-12-25:hou-lal',
    sport: 'nba',
    start: 1798250000,
    status: 'scheduled',
    away: { name: 'Houston Rockets', short: 'Rockets', abbr: 'HOU', color: '#ce1141' },
    home: { name: 'Los Angeles Lakers', short: 'Lakers', abbr: 'LAL', color: '#552583' },
    open: { sp: { line: 2.5, away: -110, home: -110 }, tot: { line: 230.5, over: -110, under: -110 }, ml: { away: -145, home: 125 } },
    pin: { sp: { line: 3.0, away: -108, home: -108 }, tot: { line: 232.0, over: -105, under: -111 }, ml: { away: -162, home: 141 } },
    soft: {
      DraftKings: { sp: { line: 3.0, away: -110, home: -110 }, tot: { line: 232.0, over: -110, under: -110 }, ml: { away: -142, home: 124 } },
      FanDuel: { sp: { line: 3.0, away: -108, home: -112 }, tot: { line: 232.0, over: -104, under: -116 }, ml: { away: -158, home: 134 } },
      BetMGM: { sp: { line: 3.0, away: -110, home: -110 }, tot: { line: 232.0, over: -110, under: -110 }, ml: { away: -115, home: -105 } },
      BetRivers: { sp: { line: 3.0, away: -112, home: -108 }, tot: { line: 232.0, over: -110, under: -110 }, ml: { away: -160, home: 135 } },
      bet365: { sp: { line: 3.0, away: -110, home: -110 }, tot: { line: 232.0, over: -110, under: -110 }, ml: { away: -160, home: 135 } }
    },
    behind: [
      { book: 'BetMGM', m: 'ml', side: 'away', price: -115, fair: 0.605, ev: 0.132 },
      { book: 'DraftKings', m: 'ml', side: 'away', price: -148, fair: 0.605, ev: 0.014 }
    ],
    stale: [],
    nov: { ml: { bid: 0.40, ask: 0.41, mid: 0.405 }, sp: { line: 3.0, bid: 0.49, ask: 0.51, mid: 0.50 }, tot: { line: 232.0, bid: 0.50, ask: 0.52, mid: 0.51 } },
    kal: { vol: 120000, px: { away: 0.60, home: 0.40 } },
    pm: { vol: 250000, px: { ml: { outs: ['Rockets', 'Lakers'], px: [0.61, 0.39], vol: 250000 } } },
    pinHist: [[1798200000, 0.43, 2.5, 0.50, 230.5, 0.50], [1798230000, 0.41, 3.0, 0.50, 232.0, 0.51]],
    ...over
  };
}

test('badMlBooks catches period-mismatched BetMGM moneyline while keeping valid DK edge', () => {
  const g = makeGame();
  const bad = B.badMlBooks(g);
  assert.equal(bad.has('BetMGM'), true);
  assert.equal(bad.has('DraftKings'), false);

  const cs = B.cleanSoft(g);
  assert.equal(cs.BetMGM.ml, undefined);
  assert.deepEqual(cs.BetMGM.sp, g.soft.BetMGM.sp);
  assert.deepEqual(cs.DraftKings.ml, g.soft.DraftKings.ml);

  const cb = B.cleanBehind(g);
  assert.equal(cb.length, 1);
  assert.equal(cb[0].book, 'DraftKings');
});

test('badMlBooks catches flipped favorite/underdog moneyline via cluster guard even without Pinnacle', () => {
  const g = makeGame({
    pin: null,
    soft: {
      DraftKings: { ml: { away: -165, home: 140 } },
      FanDuel: { ml: { away: -162, home: 136 } },
      BetRivers: { ml: { away: -160, home: 135 } },
      bet365: { ml: { away: -165, home: 138 } },
      BetMGM: { ml: { away: 135, home: -160 } }
    }
  });
  const bad = B.badMlBooks(g);
  assert.equal(bad.has('BetMGM'), true);
  assert.equal(bad.size, 1);
});

test('playsByGame matches game plays, NBA props, NFL props and filters bad-ML book plays', () => {
  const gNba = makeGame();
  const gNfl = makeGame({
    key: 'nfl:2026-12-25:kc-pit',
    sport: 'nfl',
    start: 1798240000,
    away: { name: 'Kansas City Chiefs', short: 'Chiefs', abbr: 'KC' },
    home: { name: 'Pittsburgh Steelers', short: 'Steelers', abbr: 'PIT' }
  });
  const D = { games: [gNba, gNfl] };
  const built = {
    all: [
      { id: '1', tier: 'play', kind: 'exch', sport: 'nba', gk: gNba.key, worst: 0.042, title: 'Rockets ML' },
      { id: '2', tier: 'play', kind: 'prop', sport: 'nba', start: gNba.start, matchup: { away: 'HOU', home: 'LAL' }, worst: 0.055, title: 'Alperen Sengun Over 9.5 Reb' },
      { id: '3', tier: 'play', kind: 'prop', sport: 'nfl', start: gNfl.start, row: { team: 'KC' }, worst: 0.038, title: 'Patrick Mahomes Over 265.5 Pass Yds' },
      { id: '4', tier: 'play', kind: 'book', sport: 'nba', gk: gNba.key, m: 'ml', price: { book: 'BetMGM', am: -115 }, worst: 0.132, title: 'Bad BetMGM ML' },
      { id: '5', tier: 'watch', kind: 'exch', sport: 'nba', gk: gNba.key, worst: 0.02, title: 'Watch only' }
    ]
  };
  const map = B.playsByGame(D, built);
  assert.equal(map[gNba.key].length, 2);
  assert.equal(map[gNba.key][0].id, '2'); // highest edge first
  assert.equal(map[gNba.key][1].id, '1');
  assert.equal(map[gNfl.key].length, 1);
  assert.equal(map[gNfl.key][0].id, '3');
});

test('filterGames and sortGames prioritize V2 Plays, +EV books, Stale, Priced, then Move/Kickoff', () => {
  const gPlay = makeGame({ key: 'g-play', start: 1798290000, behind: [] });
  const gEv = makeGame({ key: 'g-ev', start: 1798280000 });
  const gStale = makeGame({ key: 'g-stale', start: 1798270000, behind: [], stale: [{ book: 'FanDuel', m: 'sp', side: 'home', line: 4.0, price: -110 }] });
  const gQuiet = makeGame({ key: 'g-quiet', start: 1798260000, behind: [], open: { sp: { line: 3.0 }, tot: { line: 232.0 } } });
  const gUnpriced = makeGame({ key: 'g-unpriced', start: 1798250000, pin: null, soft: {}, behind: [], open: null });
  const gLive = makeGame({ key: 'g-live', start: 1798245000, status: 'inprogress', behind: [] });

  const all = [gUnpriced, gQuiet, gStale, gEv, gPlay, gLive];
  const playsMap = { 'g-play': [{ id: 'p1', tier: 'play', worst: 0.04 }] };

  assert.equal(B.filterGames(all, 'actionable', playsMap).length, 3);
  assert.equal(B.filterGames(all, 'priced', playsMap).length, 5);
  assert.equal(B.filterGames(all, 'live', playsMap).length, 1);
  assert.equal(B.filterGames(all, 'moved', playsMap).some(g => g.key === 'g-quiet'), false);

  const byEdge = B.sortGames(all, 'edge', playsMap).map(g => g.key);
  assert.equal(byEdge[0], 'g-play');
  assert.equal(byEdge[1], 'g-ev');
  assert.equal(byEdge[2], 'g-stale');
  assert.equal(byEdge[byEdge.length - 1], 'g-unpriced');

  const byKick = B.sortGames(all, 'kickoff', playsMap).map(g => g.key);
  assert.equal(byKick[0], 'g-live');
  assert.equal(byKick[byKick.length - 1], 'g-play');
});

test('priceMatrix aligns same-line US best book, excludes bad BetMGM ML, and flips Novig sides correctly', () => {
  const g = makeGame();
  const mx = B.priceMatrix(g);
  assert.equal(mx.rows.length, 6);
  assert.deepEqual(mx.filteredMlBooks, ['BetMGM']);

  const mlAway = mx.rows.find(r => r.key === 'ml:away');
  const mlHome = mx.rows.find(r => r.key === 'ml:home');
  assert.equal(mlAway.bestUs.book, 'DraftKings'); // NOT BetMGM -115!
  assert.equal(mlAway.bestUs.price, -142);
  assert.equal(mlAway.bestUs.beatsFair, true);
  assert.ok(mlAway.bestUs.ev > 0.015);
  assert.equal(mlHome.bestUs.book, 'BetRivers'); // +135 (or bet365 +135), NOT BetMGM -105
  // Novig mid is 0.405 for HOME -> 0.595 for AWAY
  assert.ok(Math.abs(mlHome.novig.p - 0.405) < 1e-6);
  assert.ok(Math.abs(mlAway.novig.p - 0.595) < 1e-6);
  assert.equal(mlAway.kalshi.p, 0.60);
  assert.equal(mlAway.pm.p, 0.61);

  const totOver = mx.rows.find(r => r.key === 'tot:over');
  assert.equal(totOver.bestUs.book, 'FanDuel'); // -104 beats -110
  assert.ok(Math.abs(totOver.novig.p - 0.51) < 1e-6);
});

test('filterFeed defaults to +EV & Stale and drops corrupt BetMGM ML alerts and Polymarket whale noise', () => {
  const g = makeGame();
  const now = 1798240000;
  const alerts = [
    { game: g.key, sport: 'nba', start: g.start, ts: now - 300, type: 'behind', m: 'ml', book: 'BetMGM', ev: 0.132, text: 'bad mgm' },
    { game: g.key, sport: 'nba', start: g.start, ts: now - 600, type: 'behind', m: 'ml', book: 'DraftKings', ev: 0.014, text: 'good dk' },
    { game: g.key, sport: 'nba', start: g.start, ts: now - 900, type: 'stale', m: 'sp', book: 'FanDuel', text: 'stale fd' },
    { game: g.key, sport: 'nba', start: g.start, ts: now - 100, type: 'whale', text: 'polymarket whale' },
    { game: g.key, sport: 'nba', start: g.start, ts: now - 200, type: 'sharp', text: 'sharp wallet' }
  ];
  const gm = { [g.key]: g };

  const evFeed = B.filterFeed(alerts, { bucket: 'ev', now, gm });
  assert.equal(evFeed.length, 2);
  assert.deepEqual(evFeed.map(a => a.book), ['DraftKings', 'FanDuel']);

  const allFeed = B.filterFeed(alerts, { bucket: 'all', now, gm });
  assert.equal(allFeed.some(a => a.book === 'BetMGM'), false);
  assert.equal(allFeed.length, 4);
});

test('Board V3 wiring, copy hygiene (no em dashes or banned hype words), and mobile sync', () => {
  const js = fs.readFileSync('sharp-money/board-v3.js', 'utf8');
  assert.equal(/[—–]/.test(js), false, 'board-v3.js must not contain em/en dashes');
  assert.equal(/\b(proven|elite|lock|best bet|guaranteed)\b/i.test(js), false, 'board-v3.js must not use banned hype words');

  const desk = fs.readFileSync('sharp-money/index.html', 'utf8');
  assert.match(desk, /board-v3\.css\?v=\d+/);
  assert.match(desk, /board-v3\.js\?v=\d+/);
  assert.match(desk, /window\.VaultBoard\?\(0,a\.jsx\)\(window\.VaultBoard\.Board/);

  const mob = fs.readFileSync('sharp-money/new/index.html', 'utf8');
  assert.match(mob, /\.\.\/board-v3\.js\?v=\d+/);
  assert.equal(mob.includes('Hot right now'), false, 'mobile board should not render Hot right now');
  assert.equal(mob.includes('<span>Sharp net</span>'), false, 'mobile board should not render Sharp net widget');
  assert.match(mob, /vb\.cleanBehind\(g\)/);
  assert.match(mob, /b\.A\+b\.H>0/);
});

test('marketMoves and rlmSummary detect RLM, money divergence, behind books vs priced-in, and filterGames(rlm)', () => {
  const gRlm = makeGame({
    key: 'nfl:hou-phi',
    sport: 'nfl',
    away: { name: 'Houston Texans', short: 'Texans', abbr: 'HOU' },
    home: { name: 'Philadelphia Eagles', short: 'Eagles', abbr: 'PHI' },
    bets: 83248,
    open: { sp: { line: -5.5, away: -110, home: -110 }, tot: { line: 38.5, over: -110, under: -110 }, ml: { away: 200, home: -240 } },
    pin: { sp: { line: -6.0, away: -108, home: -108 }, tot: { line: 36.0, over: -108, under: -108 }, ml: { away: 205, home: -245 }, lim: { sp: 20000, tot: 20000, ml: 10000 } },
    soft: {
      FanDuel: { sp: { line: -6.0, away: -110, home: -110 }, tot: { line: 36.5, over: -110, under: -110 }, ml: { away: 200, home: -240 } },
      DraftKings: { sp: { line: -6.0, away: -110, home: -110 }, tot: { line: 36.0, over: -110, under: -110 }, ml: { away: 200, home: -240 } }
    },
    splits: {
      sp: { away: { t: 45, m: 40 }, home: { t: 55, m: 60 } }, // public on PHI too -> NOT RLM
      tot: { over: { t: 74, m: 57 }, under: { t: 26, m: 43 } } // 74% public on Over while Pinnacle moved Under -> RLM + money div +17
    }
  });
  const gNoRlm = makeGame({ key: 'nba:quiet', open: { sp: { line: 3.0 }, tot: { line: 232.0 } }, splits: {} });

  const sum = B.rlmSummary(gRlm);
  assert.equal(sum.hasRlm, true);
  assert.equal(sum.rlmMoves.length, 1);
  assert.equal(sum.topRlm.m, 'tot');
  assert.equal(sum.topRlm.moveSide, 'under');
  assert.equal(sum.topRlm.isRlm, true);
  assert.equal(sum.topRlm.pubOnOther, 74);
  assert.equal(sum.topRlm.isMoneyDiv, true);
  assert.equal(sum.topRlm.moneyGap, 17);
  assert.equal(sum.topRlm.behindBooks.length, 1);
  assert.equal(sum.topRlm.behindBooks[0].book, 'FanDuel');
  assert.equal(sum.topRlm.behindBooks[0].gapPts, 0.5);
  assert.equal(sum.topRlm.pricedIn, false);

  const spMove = sum.moves.find(x => x.m === 'sp');
  assert.equal(spMove.isRlm, false);
  assert.equal(spMove.pricedIn, true);

  assert.deepEqual(B.filterGames([gRlm, gNoRlm], 'rlm', {}).map(g => g.key), ['nfl:hou-phi']);
});

test('Board React component renders cleanly in wide and narrow modes with zero runtime errors', () => {
  const g = makeGame({
    start: Math.floor(Date.now() / 1000) + 7200,
    bets: 12400,
    splits: { sp: { away: { t: 62, m: 44 }, home: { t: 38, m: 56 } } },
    accts: [{ who: 'tester', m: 'ml', side: 'away', usd: 5200 }],
    model: { away: { pts: 112.4 }, home: { pts: 108.9 }, margin: -3.5, total: 221.3, homeWin: 0.41 }
  });
  const now = Math.floor(Date.now() / 1000);
  const D = {
    ts: now - 120,
    games: [g],
    alerts: [
      { id: 'a1', game: g.key, gameLbl: 'HOU @ LAL', sport: 'nba', start: g.start, ts: now - 300, type: 'behind', m: 'ml', book: 'DraftKings', ev: 0.02, text: 'DK -142' },
      { id: 'a2', game: g.key, gameLbl: 'HOU @ LAL', sport: 'nba', start: g.start, ts: now - 200, type: 'behind', m: 'ml', book: 'BetMGM', ev: 0.13, text: 'MGM -115' }
    ]
  };
  const mockU = {
    createElement(type, props, ...children) { return { type, props, children }; },
    useState(init) { return [typeof init === 'function' ? init() : init, () => {}]; },
    useEffect() {},
    useMemo(fn) { return fn(); }
  };
  const prevWin = globalThis.window;
  globalThis.window = { __smKit: () => ({ U: mockU }) };
  try {
    const wideTree = B.Board({ D, inSport: () => true, st: { sport: 'all' }, set: () => {}, gm: { [g.key]: g }, openGame: () => {}, go: () => {}, narrow: false });
    const wideText = JSON.stringify(wideTree);
    assert.match(wideText, /1\. Active Plays & \+EV Prices/);
    assert.match(wideText, /2\. Cross-Book Price Matrix/);
    assert.match(wideText, /3\. Market Context/);
    assert.match(wideText, /Filtered outlier moneyline feed from BetMGM/);
    assert.match(wideText, /Context only/);
    assert.equal(wideText.includes('MGM -115'), false, 'corrupt BetMGM ML alert should be filtered out of feed');

    const narrowTree = B.Board({ D, inSport: () => true, st: { sport: 'all' }, set: () => {}, gm: { [g.key]: g }, openGame: () => {}, go: () => {}, narrow: true });
    assert.match(JSON.stringify(narrowTree), /bv3-mnav/);
  } finally {
    if (prevWin === undefined) delete globalThis.window;
    else globalThis.window = prevWin;
  }
});


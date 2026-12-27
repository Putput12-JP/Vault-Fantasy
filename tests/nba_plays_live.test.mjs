/* Live tracker on open plays: ESPN's box score against the line. Display only, never a grade. node --test tests/nba_plays_live.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = f => fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8');
const NOW = Date.now() / 1000;
// the shape and the Jenkins line are ESPN's own answer for Detroit at Oklahoma City at halftime, Dec 22 2026
const KEYS = ['minutes', 'points', 'fieldGoalsMade-fieldGoalsAttempted', 'threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'freeThrowsMade-freeThrowsAttempted', 'rebounds', 'assists', 'turnovers', 'steals', 'blocks', 'offensiveRebounds', 'defensiveRebounds', 'fouls', 'plusMinus'];
const JENKINS = ['16', '11', '4-7', '3-4', '0-0', '3', '5', '0', '0', '1', '1', '2', '2', '+7'];
const TYPE = { half: { state: 'in', completed: false, description: 'Halftime', shortDetail: 'Halftime' }, q4: { state: 'in', completed: false, description: 'In Progress', shortDetail: '8:02 - 4th' }, final: { state: 'post', completed: true, description: 'Final', shortDetail: 'Final' },
  pre: { state: 'pre', completed: false, description: 'Scheduled', shortDetail: '12/22 - 10:30 PM EST' }, ppd: { state: 'post', completed: false, description: 'Postponed', shortDetail: 'Postponed' } };
const box = (type, stats, extra) => ({ header: { competitions: [{ status: { type: TYPE[type] } }] }, boxscore: { players: [{ statistics: [{ keys: KEYS, athletes: [{ athlete: { id: '5107199' }, didNotPlay: false, stats, ...extra },
  ...Array.from({ length: type === 'final' ? 10 : 0 }, (_, i) => ({ athlete: { id: 'f' + i }, didNotPlay: false, stats: ['40', ...JENKINS.slice(1)] }))] }] }] } });
const play = o => { const { prop, ...r } = o || {}; return { id: 'p1', sport: 'nba', kind: 'prop', rule: 'nba-7preset', status: 'open', start: NOW - 3600, prop: { gid: '401910170', espnId: 5107199, mkt: 'ra', line: 8.5, side: 'under', name: 'Daniss Jenkins', ...prop }, ...r }; };

function load(f, o = {}) {
  const h = src(f), a = h.indexOf('const NPV = {'), b = h.indexOf('function npcList(all){');
  assert.ok(a > 0 && b > a, 'live block present in ' + f);
  const seen = [], timers = [];
  const ctx = { NPL_LBL: { pts: 'Pts', reb: 'Reb', ast: 'Ast', '3pm': '3PM', rec: 'Rec', rec_yd: 'Rec Yds', rush_yd: 'Rush Yds', pass_td: 'Pass TD' }, esc: s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])), etFmt: () => '8:20:05 PM', TZL: 'CT', view: 'plays', SMP: { play: o.plays || [] },
    npcAll: () => o.plays || [], $: () => null, document: { hidden: !!o.hidden, addEventListener() {}, querySelectorAll: () => [] }, AbortController, setTimeout: (fn, ms) => { timers.push(ms); return timers.length; }, clearTimeout() {},
    fetch: async u => { seen.push(u); if (o.fail && (o.fail === true || u.endsWith(o.fail))) throw new Error('down'); const body = typeof o.route === 'function' ? o.route(u) : o.box; return { ok: body != null, json: async () => body }; } };
  vm.createContext(ctx); vm.runInContext(h.slice(a, b) + ';this.api={NPV,npvParse,npvParseNfl,npvParseSb,npvRead,npvCell,npvBig,npvTick,npvNote,npvOn,npvOver}', ctx);
  return Object.assign(ctx.api, { seen, timers });
}

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('reads each stat against the line: ' + f, () => {
    const A = load(f), read = (type, stats, prop, extra) => { A.NPV.g['401910170'] = A.npvParse(box(type, stats, extra)); return A.npvRead(play({ prop })); };
    let v = read('half', JENKINS);
    assert.deepEqual([v.cur, v.head, v.sub, v.k], [8, 'No room left', 'Halftime', 'amber']);
    assert.match(A.npvBig(play()), /3 Reb \+ 5 Ast\. 16 minutes played/);
    const at = (reb) => { const s = [...JENKINS]; s[5] = String(reb); return s; };
    assert.deepEqual([read('q4', at(2)).head, read('q4', at(2)).sub], ['Room for 1 more', '4th 8:02']);
    assert.deepEqual([read('q4', at(4)).head, read('q4', at(4)).k], ['Over the line', 'red'], 'an under past its line is lost');
    assert.deepEqual([read('q4', at(4), { side: 'over' }).head, read('q4', at(4), { side: 'over' }).k], ['Over the line', 'green']);
    assert.equal(read('q4', at(3), { side: 'over' }).head, 'Needs 1 more');
    assert.equal(read('q4', JENKINS, { mkt: '3pm', line: 3.5, side: 'over' }).cur, 3, 'made threes, not attempts');
    for (const [mkt, n] of [['pts', 11], ['reb', 3], ['ast', 5], ['pra', 19], ['pa', 16], ['pr', 14], ['stl', 0], ['blk', 1]]) assert.equal(read('q4', JENKINS, { mkt, line: 30.5 }).cur, n, mkt);
    // whole-number lines can push
    assert.equal(read('q4', JENKINS, { line: 8 }).head, 'At the line'); assert.equal(read('q4', JENKINS, { line: 8, side: 'over' }).head, 'Needs 1 more');
    assert.equal(read('final', JENKINS, { line: 8 }).head, 'Push');
    assert.deepEqual([read('final', JENKINS).head, read('final', JENKINS).k], ['Looks won', 'green']); assert.equal(read('final', at(4)).head, 'Looks lost');
    assert.match(A.npvCell(play()), /not graded yet/);
  });
  test('never shows a number it does not have: ' + f, () => {
    const A = load(f), read = (d, o) => { A.NPV.g['401910170'] = A.npvParse(d); return A.npvRead(play(o)); };
    const none = { didNotPlay: true, reason: "COACH'S DECISION" };
    let v = read(box('q4', [], none)); assert.deepEqual([v.cur, v.head], [null, 'Not in yet'], 'ESPN marks everyone yet to enter this way');
    v = read(box('final', [], none)); assert.deepEqual([v.cur, v.head], [null, 'Did not play']);
    assert.equal(read(box('q4', JENKINS), { prop: { espnId: 1 } }).head, 'No stats yet');
    assert.equal(read(box('q4', JENKINS), { prop: { mkt: 'tov' } }).head, 'No live stat');
    v = read(box('pre', []), { start: NOW + 600 }); assert.deepEqual([v.cur, v.head, v.sub], [null, 'Not started', '']); assert.doesNotMatch(A.npvCell(play({ start: NOW + 600 })), /EST/);
    assert.equal(read(box('ppd', [])).head, 'Postponed');
    assert.equal(read({ header: box('half', []).header }).head, 'No stats yet');
    A.NPV.g['401910170'] = A.npvParse(box('q4', JENKINS)); A.NPV.g['401910170'].clock = '<img src=x>'; assert.doesNotMatch(A.npvCell(play()) + A.npvBig(play()), /<img/);
  });
  test('reads only games that are on, and stops when hidden or final: ' + f, async () => {
    let A = load(f, { plays: [play(), play({ id: 'p2' }), play({ id: 'late', start: NOW + 7200, prop: { gid: '2' } }), play({ id: 'done', status: 'won', prop: { gid: '3' } })], box: box('q4', JENKINS) });
    await A.npvTick(); assert.deepEqual(A.seen.map(u => u.split('event=')[1]), ['401910170'], 'one read a game'); assert.ok(A.timers.includes(15000));
    A = load(f, { plays: [play()], box: box('final', JENKINS) }); await A.npvTick(); assert.ok(!A.timers.includes(15000) && !A.timers.includes(60000), 'a final game is not read again');
    A = load(f, { plays: [play()], hidden: true }); await A.npvTick(); assert.equal(A.seen.length, 0);
    A = load(f, { plays: [play()], fail: true }); await A.npvTick(); assert.match(A.npvNote([play()]), /not updating right now/); assert.equal(A.npvRead(play()).head, 'No live stats'); assert.ok(A.timers.includes(15000), 'it keeps trying');
    // one of two games stops loading: its row carries the time of its last read, and the note says one game
    const two = [play(), play({ id: 'q', prop: { gid: '77' } })];
    A = load(f, { plays: two, box: box('q4', JENKINS), fail: '77' }); A.NPV.g['77'] = A.npvParse(box('q4', JENKINS)); A.NPV.g['77'].at = NOW - 600; await A.npvTick();
    assert.match(A.npvNote(two), /not updating for 1 game\./); assert.match(A.npvRead(two[1]).sub, /^as of /); assert.equal(A.npvRead(two[0]).sub, '4th 8:02');
    A.NPV.g['77'] = A.npvParse(box('final', JENKINS)); assert.match(A.npvNote(two), /Live stats from ESPN/); assert.equal(A.npvNote([two[1]]), '', 'nothing left to read, nothing to warn about');
    // ESPN can say final before the box is filled in: keep reading, and call nothing
    const o = { plays: [play()], box: { header: box('final', []).header, boxscore: { players: [] } } }; A = load(f, o); await A.npvTick();
    assert.equal(A.npvRead(play()).head, 'Final, stats loading'); assert.ok(A.timers.includes(15000)); o.box = box('final', JENKINS); await A.npvTick(); assert.equal(A.npvRead(play()).head, 'Looks won'); assert.equal(A.seen.length, 2);
    A = load(f, { plays: [play({ prop: { gid: '1&x=2' } })] }); await A.npvTick(); assert.equal(A.seen.length, 0, 'only a plain game id goes in the address');
    assert.equal(A.npvOn(play({ start: NOW - 6 * 3600 }), NOW), true, 'an ungraded play stays listed'); assert.equal(A.npvOn(play({ start: NOW - 19 * 3600 }), NOW), false);
  });
  test('tracks NFL props and CBB/CFB/NBA game lines live from ESPN: ' + f, async () => {
    const start = NOW - 3600, iso = new Date(start * 1000).toISOString();
    const nflPlay = { id: 'p|nfl|otton', sport: 'nfl', kind: 'prop', status: 'open', start, prop: { name: 'Cade Otton', team: 'TB', mkt: 'rec', line: 3.5, side: 'under' } };
    const nflZero = { id: 'p|nfl|evans', sport: 'nfl', kind: 'prop', status: 'open', start, prop: { name: 'Mike Evans', team: 'TB', mkt: 'rec_yd', line: 55.5, side: 'over' } };
    const cbbSp = { id: 'b|cbb|sp', sport: 'cbb', kind: 'book', status: 'open', start, game: { away: 'GAST', home: 'JMU', m: 'sp', side: 'away', hline: -9.5, line: null } };
    const cbbMl = { id: 'b|cbb|ml', sport: 'cbb', kind: 'book', status: 'open', start, game: { away: 'GAST', home: 'JMU', m: 'ml', side: 'home', hline: null, line: null } };
    const cfbTot = { id: 'b|cfb|tot', sport: 'cfb', kind: 'book', status: 'open', start, game: { away: 'NAVY', home: 'ARMY', m: 'tot', side: 'under', hline: null, line: 37.5 } };
    const sbEv = (id, away, aSc, home, hSc, type) => ({ id, date: iso, competitions: [{ status: { type: TYPE[type] }, competitors: [
      { homeAway: 'away', score: String(aSc), team: { abbreviation: away, location: away, displayName: away, shortDisplayName: away } },
      { homeAway: 'home', score: String(hSc), team: { abbreviation: home, location: home, displayName: home, shortDisplayName: home } }
    ] }] });
    const nflBox = type => ({ header: { competitions: [{ status: { type: TYPE[type] } }] }, boxscore: { players: [{ statistics: [
      { name: 'receiving', keys: ['receptions', 'receivingYards', 'receivingTouchdowns'], athletes: [{ athlete: { displayName: 'Cade Otton' }, stats: ['2', '26', '0'] }] }
    ] }] } });
    const A = load(f, {
      plays: [nflPlay, nflZero, cbbSp, cbbMl, cfbTot],
      route: u => {
        if (u.includes('football/nfl/scoreboard')) return { events: [sbEv('401873146', 'ATL', 17, 'TB', 20, 'q4')] };
        if (u.includes('football/nfl/summary?event=401873146')) return nflBox('q4');
        if (u.includes('mens-college-basketball/scoreboard')) return { events: [sbEv('401999001', 'GAST', 50, 'JMU', 55, 'q4')] };
        if (u.includes('college-football/scoreboard')) return { events: [sbEv('401999002', 'NAVY', 14, 'ARMY', 21, 'final')] };
        return null;
      }
    });
    await A.npvTick();
    assert.ok(A.seen.some(u => u.includes('football/nfl/scoreboard')), 'fetches NFL scoreboard');
    assert.ok(A.seen.some(u => u.includes('football/nfl/summary?event=401873146')), 'fetches NFL boxscore');
    assert.ok(A.seen.some(u => u.includes('mens-college-basketball/scoreboard')), 'fetches CBB scoreboard');
    assert.ok(A.seen.some(u => u.includes('college-football/scoreboard')), 'fetches CFB scoreboard');
    // NFL prop (Cade Otton 2 of 3.5 under -> Room for 1 more)
    const vNfl = A.npvRead(nflPlay);
    assert.deepEqual([vNfl.cur, vNfl.line, vNfl.head, vNfl.sub, vNfl.k], [2, 3.5, 'Room for 1 more', '4th 8:02', 'blue']);
    assert.match(A.npvCell(nflPlay), /<b>2<\/b> of 3\.5/);
    // NFL player with 0 stats so far defaults to 0 instead of hiding the tracker
    const vZero = A.npvRead(nflZero);
    assert.deepEqual([vZero.cur, vZero.head], [0, 'Needs 56 more']);
    // CBB Spread: GAST +9.5 (hline -9.5), trailing by 5 -> Covering by 4.5
    const vSp = A.npvRead(cbbSp);
    assert.deepEqual([vSp.score, vSp.head, vSp.k], ['GAST 50-55 JMU', 'Covering by 4.5', 'green']);
    assert.match(A.npvCell(cbbSp), /GAST 50-55 JMU/);
    // CBB Moneyline: JMU leading by 5
    const vMl = A.npvRead(cbbMl);
    assert.deepEqual([vMl.score, vMl.head, vMl.k], ['GAST 50-55 JMU', 'Leading by 5', 'green']);
    // CFB Total: 14 + 21 = 35 under 37.5, final -> Looks won
    const vTot = A.npvRead(cfbTot);
    assert.deepEqual([vTot.cur, vTot.line, vTot.head, vTot.k], [35, 37.5, 'Looks won', 'green']);
    assert.match(A.npvBig(cfbTot), /14 NAVY \+ 21 ARMY/);
    assert.match(A.npvNote([nflPlay, cbbSp]), /Live stats from ESPN/);
  });
}

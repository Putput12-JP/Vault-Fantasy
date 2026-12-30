/* Bought orders whose play is not in v2_plays.json (NBA Steam, v2_passed plays) still get a Plays row with live-tracking fields. node --test tests/nba_plays_orphans.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('bought orphan rows: ' + f, () => {
    const h = fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8'), a = h.indexOf('function npcBoughtOrphans'), b = h.indexOf('const npcAll = ');
    const rows = [
      { play_id: 'p1', filled: 10, start: 1, status: 'open', trigger: 'nba_steam', kind: 'prop', sport: 'nba', name: 'Jaylen Brown', mkt: 'ast', line: 3.5, side: 'over', avg_px: .45, gid: '401910223', espnId: 3917376, team: 'PHI' },
      { play_id: 'b1', filled: 10, start: 2, status: 'open', trigger: 'cbb_book', kind: 'book', sport: 'cbb', name: 'Michigan -23.5', mkt: 'sp', line: -23.5, side: 'home', gk: 'cbb:298587', avg_px: .52 },
      { play_id: 'b2', filled: 10, start: 3, status: 'open', trigger: 'cfb_book', kind: 'book', sport: 'cfb', name: 'Kentucky to win', mkt: 'ml', side: 'home', gk: 'cfb:310338', avg_px: .54 },
      { play_id: 'b3', filled: 10, start: 3, status: 'open', trigger: 'cfb_book', kind: 'book', sport: 'cfb', name: 'Under 44.5', mkt: 'tot', line: 44.5, side: 'under', gk: 'cfb:310338', avg_px: .50 },
      { play_id: 'b4', filled: 10, start: 4, status: 'open', trigger: 'cbb_book', kind: 'book', sport: 'cbb', name: 'Under 154.5', mkt: 'tot', line: 154.5, side: 'under', gk: 'cbb:301335', away: 'Duke', home: 'UNC', avg_px: .52 },
      { play_id: 'known', filled: 10, start: 5, status: 'open', kind: 'prop' }, { play_id: 'x', filled: 0, start: 6 }, { play_id: 'y', filled: 5, start: 7, failed: true }
    ];
    const ctx = { nvLiveRows: () => rows, NV_TRG: { nba_steam: 'nba-steam', cbb_book: 'cbb-book', cfb_book: 'cfb-book' } };
    vm.createContext(ctx); vm.runInContext(h.slice(a, b) + ';this.f=npcBoughtOrphans', ctx);
    const o = ctx.f([{ id: 'known' }]);
    assert.equal(o.map(p => p.id).join(), 'p1,b1,b2,b3,b4');
    assert.equal(o[0].rule, 'nba-steam'); assert.equal(o[0].prop.gid, '401910223'); assert.equal(o[0].prop.espnId, 3917376); assert.equal(o[0].prop.team, 'PHI');
    assert.equal(o[1].game.home, 'Michigan'); assert.equal(o[1].game.hline, -23.5);
    assert.equal(o[2].game.home, 'Kentucky');
    assert.equal(o[3].game.home, 'Kentucky');
    assert.equal(o[4].game.away, 'Duke'); assert.equal(o[4].game.home, 'UNC');
  });
}

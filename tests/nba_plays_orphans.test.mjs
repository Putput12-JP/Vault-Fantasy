/* Bought orders whose play is not in v2_plays.json (NBA Steam, v2_passed plays) still get a Plays row. node --test tests/nba_plays_orphans.test.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
for (const f of ['ui/projections.template.html', 'projections.html']) {
  test('bought orphan rows: ' + f, () => {
    const h = fs.readFileSync(new URL('../nba/' + f, import.meta.url), 'utf8'), a = h.indexOf('function npcBoughtOrphans'), b = h.indexOf('const npcAll = ');
    const rows = [
      { play_id: 'p1', filled: 10, start: 1, status: 'open', trigger: 'nba_steam', kind: 'prop', sport: 'nba', name: 'Jaylen Brown', mkt: 'ast', line: 3.5, side: 'over', avg_px: .45 },
      { play_id: 'b1', filled: 10, start: 2, status: 'open', trigger: 'cbb_book', kind: 'book', sport: 'cbb', name: 'Under 154.5', mkt: 'tot', side: 'under', avg_px: .52 },
      { play_id: 'known', filled: 10, start: 3, status: 'open', kind: 'prop' }, { play_id: 'x', filled: 0, start: 4 }, { play_id: 'y', filled: 5, start: 5, failed: true }];
    const ctx = { nvLiveRows: () => rows, NV_TRG: { nba_steam: 'nba-steam', cbb_book: 'cbb-book' } };
    vm.createContext(ctx); vm.runInContext(h.slice(a, b) + ';this.f=npcBoughtOrphans', ctx);
    const o = ctx.f([{ id: 'known' }]);
    assert.deepEqual(o.map(p => p.id), ['p1', 'b1']);
    assert.equal(o[0].rule, 'nba-steam'); assert.equal(o[0].prop.name, 'Jaylen Brown'); assert.equal(o[1].kind, 'book'); assert.equal(o[1].first.title, 'Under 154.5');
  });
}

"""build_prop_signals.py & build_prop_grades.py: 4 clean checks, Symmetric Grade v2, units, clustered record."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'nba', 'scripts'))
import build_prop_signals as P
import build_prop_grades as G
import lean_record as LR


class PropSignalsAndGrades(unittest.TestCase):
    def test_lock_drops_props_pulled_before_the_lock(self):
        # a prop whose last change at or before the lock is a removal (v null) gets no lock row and is listed as pulled
        import json
        tip = 1_800_000_000
        lock = tip - P.LOCK_MIN * 60
        v = [10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', 'books']
        log = [{'t': lock - 3600, 'k': 'g1|1|pts', 'v': v}, {'t': lock - 600, 'k': 'g1|1|pts', 'v': None},
               {'t': lock - 3600, 'k': 'g1|2|pts', 'v': v}, {'t': lock - 600, 'k': 'g1|2|pts', 'v': None}, {'t': lock - 300, 'k': 'g1|2|pts', 'v': v},
               {'t': lock - 3600, 'k': 'g1|3|pts', 'v': v}, {'t': lock + 300, 'k': 'g1|3|pts', 'v': None}]
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price',
                'book', 'held', 'flip', 'y', 'res', 'units']
        row = lambda pid: ['g1', pid, 'X', 'BOS', 'pts', 'c', 10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', None, 0, 8.0, 'W', 0.909]
        days = {'2027-01-05': {'cols': cols, 'games': {'g1': ['A @ B', tip]}, 'rows': [row(1), row(2), row(3)]}}
        base = P.snap_read
        P.snap_read = lambda day, name: '\n'.join(json.dumps(e) for e in log) if day == '2027-01-05' else ''
        try:
            out = P.add_lock(days)['2027-01-05']
        finally:
            P.snap_read = base
        locked = sorted(r[1] for r in out['rows'] if r[5] == P.CLOCK)
        self.assertEqual(locked, [2, 3])                      # 1 pulled before the lock; 2 came back before it; 3 left only after it
        self.assertEqual(out['pulled'], [['g1', 1, 'pts']])

    def test_stale_feed_quotes_are_not_a_price(self):
        import pricing as PX
        now = 1_800_000_000
        ok = {'espn': {'ok': now - 60}, 'actionprops': {'ok': now - PX.STALE_SRC_S - 60}}
        self.assertTrue(PX.src_stale('Fanatics', ok, now))
        self.assertTrue(PX.src_stale('Caesars', ok, now))
        self.assertFalse(PX.src_stale('DraftKings', ok, now))
        self.assertFalse(PX.src_stale('Pinnacle', ok, now))            # no status for a feed is not stale
        e = {'books': [], 'shop': [['Fanatics', 1.5, '+120', '-150'], ['FanDuel', 1.5, '-105', '-115']]}
        self.assertEqual(LR.best_price(e, 1.5, 'O', {'src_ok': ok, 't': now}), (None, None))
        self.assertEqual(LR.best_price(e, 1.5, 'O'), ('+120', 'Fanatics'))   # no board status: unchanged
        ok['actionprops']['ok'] = now - 60
        self.assertEqual(LR.best_price(e, 1.5, 'O', {'src_ok': ok, 't': now}), ('+120', 'Fanatics'))

    def test_lock_drops_a_price_whose_feed_was_stale(self):
        import json
        tip = 1_800_000_000
        lock = tip - P.LOCK_MIN * 60
        v = lambda bk: [10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', bk, 'books']
        log = [{'t': lock - 3600, 'k': 'g1|1|pts', 'v': v('Fanatics')}, {'t': lock - 3600, 'k': 'g1|2|pts', 'v': v('DraftKings')}]
        polls = [{'t': lock - 3600, 'src': 'actionprops', 'ok': True}, {'t': lock - 1200, 'src': 'actionprops', 'ok': False},
                 {'t': lock - 600, 'src': 'espn', 'ok': True}]
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price',
                'book', 'held', 'flip', 'y', 'res', 'units']
        row = lambda pid: ['g1', pid, 'X', 'BOS', 'pts', 'c', 10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', None, 0, 8.0, 'W', 0.909]
        days = {'2027-01-05': {'cols': cols, 'games': {'g1': ['A @ B', tip]}, 'rows': [row(1), row(2)]}}
        files = {'leans.jsonl': log, 'polls.jsonl': polls}
        base = P.snap_read
        P.snap_read = lambda day, name: '\n'.join(json.dumps(e) for e in files.get(name, [])) if day == '2027-01-05' else ''
        try:
            out = P.add_lock(days)['2027-01-05']
        finally:
            P.snap_read = base
        k = {r[1]: r for r in out['rows'] if r[5] == P.CLOCK}
        self.assertEqual((k[1][15], k[1][16], k[1][21]), (None, None, None))   # Fanatics: its feed last answered an hour before the lock
        self.assertEqual((k[2][15], k[2][16]), ('-110', 'DraftKings'))
        self.assertEqual(k[1][20], 'W')                                     # still graded, just unpriced

    def test_lock_reads_the_hold_and_spread_at_the_lock(self):
        import json
        tip = 1_800_000_000
        lock = tip - P.LOCK_MIN * 60
        v = lambda held: [10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', 'books'] + ([held] if held != 'old' else [])
        log = [{'t': lock - 7200, 'k': 'g1|1|pts', 'v': v('team')}, {'t': lock - 600, 'k': 'g1|1|pts', 'v': v(None)},     # cleared before the lock
               {'t': lock - 7200, 'k': 'g1|2|pts', 'v': v(None)}, {'t': lock - 600, 'k': 'g1|2|pts', 'v': v('returning')},
               {'t': lock - 7200, 'k': 'g1|3|pts', 'v': v('old')}]                                                     # a 12-field row from before the change
        espn = [{'t': lock - 7200, 'k': 'g1|100|game', 'v': ['-3.5', '-110', '-110', '-160', '+140', '220.5', '-110', '-110']},
                {'t': lock - 300, 'k': 'g1|100|game', 'v': ['-5', '-110', '-110', '-200', '+170', '221', '-110', '-110']},
                {'t': lock + 300, 'k': 'g1|100|game', 'v': ['-7', '-110', '-110', '-260', '+215', '221', '-110', '-110']}]   # after the lock: not used
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price',
                'book', 'held', 'flip', 'y', 'res', 'units']
        row = lambda pid: ['g1', pid, 'X', 'BOS', 'pts', 'c', 10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', 'team', 0, 8.0, 'W', 0.909]
        days = {'2027-01-05': {'cols': cols, 'games': {'g1': ['A @ B', tip]}, 'rows': [row(1), row(2), row(3)]}}
        files = {'leans.jsonl': log, 'espn.jsonl': espn}
        base = P.snap_read
        P.snap_read = lambda day, name: '\n'.join(json.dumps(e) for e in files.get(name, [])) if day == '2027-01-05' else ''
        try:
            out = P.add_lock(days)['2027-01-05']
            sp = G.load_lock_spreads(days)
        finally:
            P.snap_read = base
        k = {r[1]: r[17] for r in out['rows'] if r[5] == P.CLOCK}
        self.assertEqual(k, {1: None, 2: 'returning', 3: 'team'})     # 3 keeps the first-seen hold: no per-poll status was logged then
        self.assertEqual(sp, {'g1': -5.0})

    def test_counted_and_context_checks(self):
        self.assertEqual(P.COUNTED, ('market', 'matchup', 'minutes', 'form'))
        self.assertEqual(P.CONTEXT, ('opp', 'move'))
        self.assertEqual(P.SIG_FWD, G.SIG_FWD)

    def test_tiers_are_the_frozen_rules(self):
        self.assertEqual(P.tier_of(4, 3, 0), 'strong')
        self.assertEqual(P.tier_of(2, 3, 0), 'lean')          # level 2 cannot be strong
        self.assertEqual(P.tier_of(3, 3, 1), 'lean')          # any check against drops strong
        self.assertEqual(P.tier_of(3, 1, 0), 'split')
        self.assertEqual(P.tier_of(4, 1, 2), 'against')

    def test_levels_use_props_sim_cuts(self):
        self.assertEqual((P.level(0.51), P.level(0.54), P.level(0.43), P.level(0.65)), (1, 2, 3, 4))

    def test_units_only_at_a_stored_price(self):
        self.assertEqual(P.units('-110', True), 100 / 110)
        self.assertEqual(P.units('+150', True), 1.5)
        self.assertEqual(P.units('-110', False), -1.0)
        self.assertIsNone(P.units(None, True))
        self.assertIsNone(P.units('', False))
        self.assertIsNone(P.units('-9900', True, 'Polymarket'))
        self.assertIsNone(P.units('-851', False, 'Polymarket'))
        self.assertEqual(P.units('-110', True, 'DraftKings'), 100 / 110)

    def test_lean_best_price_excludes_polymarket(self):
        # Polymarket in e['books'] must be skipped so e['shop'] sportsbooks are used instead
        e = {
            'books': [['Polymarket', 1.5, '-110', '-947']],
            'shop': [['FanDuel', 1.5, '-115', '-105'], ['BetMGM', 1.5, '-110', '-110']],
        }
        self.assertEqual(LR.best_price(e, 1.5, 'U'), ('-105', 'FanDuel'))
        # When only Polymarket quotes the line, no sportsbook price is returned
        e_pm_only = {'books': [['Polymarket', 1.5, '-110', '-10421']], 'shop': []}
        self.assertEqual(LR.best_price(e_pm_only, 1.5, 'U'), (None, None))
        # DraftKings/Pinnacle in e['books'] still take precedence over e['shop']
        e_dk = {
            'books': [['Polymarket', 1.5, '+120', '-947'], ['DraftKings', 1.5, '-115', '-115']],
            'shop': [['FanDuel', 1.5, '-105', '-105']],
        }
        self.assertEqual(LR.best_price(e_dk, 1.5, 'O'), ('-115', 'DraftKings'))

    def test_record_counts_and_expected(self):
        r = P.Rec()
        r.add(True, 0.6, ('g', 1), -1.0 + 2)      # win at +100
        r.add(False, 0.5, ('g', 2), -1.0)
        n, w, e, se, pn, u = r.out()
        self.assertEqual((n, w, e, pn, u), (2, 1, 1.1, 2, 0.0))

    def test_symmetric_grade_v2(self):
        # Symmetric Over A+: rank 28 (+2), L4 Over (+3), +5 min (+2), form 0.8 (+1) = +8 -> A+
        self.assertEqual(G.points(28, 0.68, 5.5, 0.8, 0, -2.0), (2, 3, 2, 1, 0, 8))
        self.assertEqual(G.grade_of(8), 'A+')
        # Symmetric Under A+: rank 3 (-2), L4 Under (-3), -5 min (-2), form 0.2 (-1), fav -6.5 (-1) = -9 -> A+
        self.assertEqual(G.points(3, 0.32, -5.5, 0.2, 0, -6.5), (-2, -3, -2, -1, -1, -9))
        self.assertEqual(G.grade_of(-9), 'A+')
        # Fav -4.5..-8.5 gives -1, outside range gives 0
        self.assertEqual(G.points(15, 0.51, 0.0, 0.5, 0, -4.5)[4], -1)
        self.assertEqual(G.points(15, 0.51, 0.0, 0.5, 0, -8.5)[4], -1)
        self.assertEqual(G.points(15, 0.51, 0.0, 0.5, 0, -3.5)[4], 0)
        self.assertEqual(G.points(15, 0.51, 0.0, 0.5, 0, -9.5)[4], 0)

    def test_starter_flip(self):
        bench_hist = [[0] * 22 for _ in range(10)]
        start_hist = [[0] * 21 + [1] for _ in range(10)]
        self.assertEqual(G.starter_flip(1, bench_hist), 1)
        self.assertEqual(G.starter_flip(0, bench_hist), 0)
        self.assertEqual(G.starter_flip(0, start_hist), -1)
        self.assertEqual(G.starter_flip(1, start_hist), 0)
        self.assertEqual(G.starter_flip(None, start_hist), 0)
        self.assertEqual(G.starter_flip(1, bench_hist[:4]), 0)   # fewer than 5 games -> 0

    def test_preset_edge_and_odds_only_at_a_stored_price(self):
        ev = {'total': 6, 'over_side': True, 'gr': 'A', 'ms': 'O', 'kf': 3, 'lv': 4, 'tier': 'strong', 'rank': 24}
        row = {'p_mkt': 0.50, 'p': 0.60, 'stat': 'pts', 'price': '+105'}
        sm = G.side_metrics(row, ev, '2026-11-01')            # same answer on any night: no flat 4.5% cut before the forward date
        fair = G.PX.blend(G.PRESET_BLEND, 0.50, 0.60)
        self.assertAlmostEqual(sm['o']['edge'], fair - 100 / 205)
        self.assertEqual(sm['o']['am'], 105.0)
        self.assertTrue(sm['o']['priced'])
        self.assertIsNone(sm['u']['edge'])                     # the other side has no stored price
        self.assertIsNone(sm['u']['am'])
        unpriced = G.side_metrics(dict(row, price=None), ev, '2026-12-12')['o']
        self.assertIsNone(unpriced['edge'])
        edge_gate = ('t', None, None, 5, None, 0, 0, 0.02, None, G.WIDE, 0)
        odds_gate = ('t', 'pts', None, 0, None, 0, 0, None, None, G.EVEN, 0)
        no_price_gate = ('t', 'pts', 'o', 5, None, 0, 0, None, None, None, 0)
        self.assertEqual(G.preset_fail(edge_gate, unpriced), 'no stored price, so no edge or odds')
        self.assertEqual(G.preset_fail(odds_gate, unpriced), 'no stored price, so no edge or odds')
        self.assertIsNone(G.preset_fail(no_price_gate, unpriced))    # no edge or odds gate: a price is not needed
        self.assertIsNone(G.preset_fail(edge_gate, sm['o']))

    def test_preset_soft_matchup_is_the_boards_filter(self):
        ev = {'total': -6, 'over_side': False, 'gr': 'A', 'ms': 'U', 'kf': 2, 'lv': 3, 'tier': 'lean', 'rank': 8}
        row = {'p_mkt': 0.62, 'p': 0.40, 'stat': '3pm', 'price': '-190'}
        sm = G.side_metrics(row, ev)
        self.assertTrue(sm['u']['soft'])                       # rank 10 or better is soft for an Under
        self.assertFalse(sm['o']['soft'])
        self.assertIsNone(G.preset_fail(G.PDEF['3pm_un_a_soft'], sm['u']))
        hard = G.side_metrics(row, dict(ev, rank=15))['u']
        self.assertEqual(G.preset_fail(G.PDEF['3pm_un_a_soft'], hard), 'matchup not soft')
        self.assertFalse(G.side_metrics(row, dict(ev, rank=None))['u']['soft'])
        self.assertTrue(G.side_metrics(row, dict(ev, rank=21))['o']['soft'])    # rank 21+ is soft for an Over

    def test_preset_forward_dates(self):
        self.assertEqual(G.preset_fwd('ast_un_a_fav'), G.MPRESET_FWD)
        self.assertEqual(G.preset_fwd('3pm_un_a_soft'), '2026-12-14')
        self.assertEqual(G.preset_fwd('_mkt65'), '2026-12-14')
        self.assertTrue(all(d[1] for d in G.PRESET_DEFS))      # per-market presets only: the global ones were removed on 2026-12-14


if __name__ == '__main__':
    unittest.main()

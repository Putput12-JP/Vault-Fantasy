"""build_prop_signals.py & build_prop_grades.py: 4 clean checks, Symmetric Grade v2, units, clustered record."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'nba', 'scripts'))
import build_prop_signals as P
import build_prop_grades as G
import lean_record as LR


class PropSignalsAndGrades(unittest.TestCase):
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
        ev = {'total': 6, 'over_side': True, 'gr': 'A', 'ms': 'O', 'kf': 3, 'lv': 4, 'tier': 'strong'}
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
        top, three = G.PDEF['top'], G.PDEF['3pm_un_bp_l4']
        self.assertEqual(G.preset_fail(top, unpriced), 'no stored price, so no edge or odds')
        self.assertEqual(G.preset_fail(G.PDEF['pra_3ag_even'], dict(unpriced, stat='pra')), 'no stored price, so no edge or odds')   # odds gate too
        self.assertIsNone(G.preset_fail(three, dict(unpriced, stat='3pm', side='u', sig_on=True)))   # no edge or odds gate: a price is not needed
        self.assertIsNone(G.preset_fail(top, sm['o']))

    def test_preset_forward_dates(self):
        self.assertEqual(G.preset_fwd('top'), G.PRESET_FWD)
        self.assertEqual(G.preset_fwd('pts_ov_c_l4_e1'), G.MPRESET_FWD)
        self.assertEqual(G.preset_fwd('_mkt65'), G.MPRESET_FWD)
        self.assertLess(G.PRESET_FWD, G.MPRESET_FWD)


if __name__ == '__main__':
    unittest.main()

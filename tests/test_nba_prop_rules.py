"""nba/scripts/prop_rules.py: the Sharp Money V2 Plays rule groups (nba-sig5, nba-aplus) written onto the NBA board.
    python3 -m unittest tests.test_nba_prop_rules"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'nba', 'scripts'))
import prop_rules as R          # noqa: E402
import build_prop_signals as S  # noqa: E402

TIP = 1795600000
DAY = R.night(TIP)


def g(day, mins, fga, pts=20, reb=8, ast=6, tpa=5):
    r = [0] * 21
    r[0], r[1], r[2], r[5], r[6], r[7], r[8], r[14], r[17] = day, '2026', 0, mins, pts, reb, ast, fga, tpa
    return r


class FakeLogs:
    """20 earlier games: shot volume up 20% in the last 5, 30 minutes, PRA 34 every night."""
    def __init__(self, rank=25):
        self.grp, self._rank = {1: 'F'}, rank
        self.games = [g(DAY - 1 - i, 30, 12 if i < 5 else 10) for i in range(20)]

    def before(self, pid, day):
        return [x for x in self.games if x[0] < day] if pid == 1 else []

    def rank(self, team, grp, stat, day):
        return self._rank


def lean(stat='pra', line=30.5, p=0.62, p_mkt=0.56, mins=33.0):
    k = f'g1|1|{stat}'
    return {k: [line, 31, 5, p, 'O' if p > .5 else 'U', None, p_mkt, mins, 1, '-110', 'DraftKings', 'books']}, \
           {k: {'game': 'g1', 'tip': TIP, 'matchup': 'DET @ BOS', 'pid': 1, 'player': 'X', 'team': 'BOS', 'stat': stat, 'kind': 'lean'}}


class PropRules(unittest.TestCase):
    def test_five_of_five_on_the_model_side(self):
        rows, meta = lean()
        out = R.evaluate(rows, meta, {}, {}, FakeLogs())
        self.assertEqual(out['g1|1|pra'][:4], [30.5, 'O', 5, 0])

    def test_four_of_five_is_left_off_unless_in_m6_or_v1(self):
        rows, meta = lean(p=0.55, p_mkt=0.50, mins=30.0)   # level 2 (+1), neutral rank, flat minutes -> B/C, below M6 B+ floor
        out = R.evaluate(rows, meta, {}, {}, FakeLogs(rank=15))
        self.assertEqual(out, {})

    def test_a_plus_only_on_the_combo_stats_for_v1(self):
        # rank 28 (+2), level 4 projection (+3), minutes +3 (+1), a 30-minute teammate out (+2) = 8: v1 A+ over
        for stat, want in (('pra', True), ('ra', True), ('pa', True)):
            rows, meta = lean(stat=stat, p=0.70, p_mkt=0.5)
            out = R.evaluate(rows, meta, {2: 'Out'}, {'BOS': [(1, 33), (2, 30)]}, FakeLogs(rank=28))
            k = f'g1|1|{stat}'
            self.assertEqual(k in out and out[k][4] == 'A+', want, stat)

    def test_rebounds_a_grades_on_the_model_side(self):
        # rank 28 (+2), level 3 projection (+2), minutes +3 (+1) = 5: v1 A- over, model over
        rows, meta = lean(stat='reb', line=7.5, p=0.62, p_mkt=0.5)
        out = R.evaluate(rows, meta, {}, {}, FakeLogs(rank=28))
        self.assertEqual(out['g1|1|reb'][4:7], ['A-', 'O', 0.12])     # v1 fields: grade, side, model edge
        self.assertEqual(out['g1|1|reb'][7:9], ['A', 'O'])           # v2 fields: +1 form (10/10 > 7.5) lifts A- -> A
        self.assertAlmostEqual(out['g1|1|reb'][9], 0.5306, places=4) # 75/25 log-odds blend of 0.50 and 0.62
        rows, meta = lean(stat='reb', line=9.5, p=0.55, p_mkt=0.5, mins=30.0)  # level 2 (+1), rank 15 (0), form 0/10 (-1)
        self.assertEqual(R.evaluate(rows, meta, {}, {}, FakeLogs(rank=15)), {}, 'below B+ is left off')

    def test_m6_edge_emits_grade_v2_and_calibrated_prob_with_spread(self):
        # Under with mid-favorite spread (-6.5): rank 3 (-2), level 3 (-2), minutes -3 (-1), form 0/10 (-1), fav (-1) = -7 -> A+ under
        rows, meta = lean(stat='pts', line=25.5, p=0.35, p_mkt=0.50, mins=27.0)
        out = R.evaluate(rows, meta, {}, {}, FakeLogs(rank=3), spreads={'g1': -6.5})
        self.assertIn('g1|1|pts', out)
        r = out['g1|1|pts']
        self.assertEqual(r[1], 'U')
        self.assertEqual(r[7:9], ['A+', 'U'])
        self.assertGreater(r[9], 0.53)                               # p_cal on Under side

    def test_m6_pcal_floor_drops_low_prob_underdogs(self):
        # Model 0.55 vs market 0.40 -> p_cal_over ~ 0.437 < 0.515 floor (cannot clear price >= 0.50 & cal_edge >= 0.02)
        rows, meta = lean(stat='pts', line=18.5, p=0.55, p_mkt=0.40, mins=33.0)
        out = R.evaluate(rows, meta, {}, {}, FakeLogs(rank=28))
        # the row is only written because a preset (nba-7preset, index 10) matches it; the M6 columns still hold p_cal under the floor, so gates.js plays no M6 on it
        self.assertEqual(list(out), ['g1|1|pts'])
        self.assertLess(out['g1|1|pts'][9], R.M6_PCAL_FLOOR)
        self.assertEqual(len(out['g1|1|pts']), 11)

    def test_assists_a_minus_over_needs_3_or_4_signals(self):
        # same A- setup as the rebounds test (rank 28, level 3, minutes +3), on assists
        rows, meta = lean(stat='ast', line=5.5, p=0.62, p_mkt=0.5)
        out = R.evaluate(rows, meta, {}, {}, FakeLogs(rank=28))
        self.assertEqual(out['g1|1|ast'][:6], [5.5, 'O', 3, 0, 'A-', 'O'])

    def test_no_market_chance_no_row(self):
        rows, meta = lean(p_mkt=None)
        self.assertEqual(R.evaluate(rows, meta, {}, {}, FakeLogs()), {})


if __name__ == '__main__':
    unittest.main()

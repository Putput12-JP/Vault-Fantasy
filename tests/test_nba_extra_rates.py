"""The extra markets' daily per-minute rates (nba/scripts/refresh_extra_rates.py): rates only, live board only, never a bet."""
import datetime as dt, json, os, sys, unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
import build_prop_model_extra as X
import pricing
import refresh_extra_rates as RX
import render_app as RA

DATA = os.path.join(ROOT, 'nba', 'data')
load = lambda n: json.load(open(os.path.join(DATA, n)))


def row(aid, minutes, **kw):
    r = {c: 0.0 for c in X.C.STAT_COLS}
    r.update(athlete_id=aid, name=f'P{aid}', team='AAA', starter=True, pos='G', played=minutes > 0, minutes=minutes, **kw)
    return r


def games(n):
    t0 = dt.datetime(2026, 10, 21, tzinfo=dt.timezone.utc)
    return [{'game_id': i, 'season': 2027, 'tip': t0 + dt.timedelta(days=i), 'tip_et': (t0 + dt.timedelta(days=i)).replace(tzinfo=None)} for i in range(n)]


class Rates(unittest.TestCase):
    def test_hook_sees_only_earlier_games(self):
        box = {0: [row(1, 30, steals=3.0)], 1: [row(1, 30, steals=9.0)]}
        seen = []
        with mock.patch.object(X.C, 'games', lambda s: games(2)):
            out = X.final_rates(box, [2027], lambda g, rt, prior: seen.append((g['game_id'], rt[1]['rate']['stl'] if 1 in rt else None)))
            first = X.final_rates({0: box[0]}, [2027])
        self.assertIsNone(seen[0][1])
        self.assertAlmostEqual(seen[1][1], first['1']['stl'], places=5)
        self.assertGreater(out['1']['stl'], seen[1][1])

    def test_no_minutes_no_rate(self):
        with mock.patch.object(X.C, 'games', lambda s: games(1)):
            self.assertNotIn('2', X.final_rates({0: [row(1, 30), row(2, 0)]}, [2027]))

    def test_file_holds_rates_only(self):
        d = load('extra_rates.json')
        self.assertEqual(set(d), {'generated', 'seasons', 'through', 'rates'})
        self.assertTrue(all(set(r) == set(X.P.BASE) for r in d['rates'].values()))

    def test_older_box_scores_never_replace_newer(self):
        with mock.patch.object(RX, 'seasons_on_disk', lambda: [2027]), mock.patch.object(RX, 'build', lambda s: {'through': '2000-01-01'}), \
             mock.patch.object(RX.json, 'dump') as dump:
            RX.main()
        dump.assert_not_called()


class Page(unittest.TestCase):
    def setUp(self):
        self.st, self.new = load('prop_model_extra.json'), load('extra_rates.json')['rates']

    def test_live_uses_daily_rates_and_example_keeps_stored(self):
        m = RA.model_state()
        n = 0
        for pid, p in m['live']['players'].items():
            if pid in self.new and p.get('r'):
                n += 1
                self.assertEqual({k: p['r'][k] for k in self.new[pid]}, self.new[pid])
        self.assertGreater(n, 300)
        for pid, p in m['example']['players'].items():
            if pid in self.st['rates'] and p.get('r'):
                self.assertEqual(p['r']['stl'], self.st['rates'][pid]['stl'])

    def test_variance_and_no_go_come_from_the_build(self):
        d = RA.pricing()
        for m in X.P.MARKETS:
            self.assertEqual(d['verdict'][m], 'NO-GO')
            self.assertEqual(d['variance'][m], self.st['variance'][m])

    def test_without_the_daily_file_the_stored_rates_stand(self):
        real = RA.load
        with mock.patch.object(RA, 'load', lambda n: None if n == 'extra_rates.json' else real(n)):
            self.assertEqual(RA.extra_rates(), self.st['rates'])

    def test_python_never_logs_these_markets(self):
        self.assertEqual(pricing.EXTRA, set(X.P.MARKETS))


if __name__ == '__main__':
    unittest.main()

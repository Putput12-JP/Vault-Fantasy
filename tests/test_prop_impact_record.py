#!/usr/bin/env python3
"""The impact check reads one opponent rotation everywhere, and a past night's value never changes (2027-01-01 fixes)."""
import json, os, shutil, subprocess, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
import build_prop_grades as G
import build_prop_signals as S
import granular_props as GP
import pricing as PX

TPL = open(os.path.join(ROOT, 'nba', 'ui', 'projections.template.html')).read()


def js_fn(name):
    a = TPL.index(f'function {name}(')
    return TPL[a:TPL.index('\n}\n', a) + 3]


class TestOneRotation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.L = S.Logs()
        pr = cls.pr = PX.Pricer.__new__(PX.Pricer)
        pr.D = cls.pp = json.load(open(os.path.join(S.DATA, 'player_projections.json')))
        pr.NB, pr.GI = cls.L.nb, cls.L.gi
        cls.cases = []                                    # every team: full strength, and its top two Out and Doubtful
        for t, T in cls.pp['teams'].items():
            top = [p['id'] for p in sorted(T['players'], key=lambda p: -(p.get('min0') or 0))[:2]]
            cls.cases += [(t, {}), (t, {top[0]: 'Out', top[1]: 'Doubtful'})]

    def test_player_with_no_projected_minutes_stays_out(self):
        for t, T in self.pp['teams'].items():
            m = GP.rotation_minutes(self.L.team_roster[t], (), self.L.nb)
            for p in T['players']:
                self.assertEqual(m[int(p['id'])], float(p.get('min0') or 0), p['name'])   # never last season's minutes

    def test_recorder_equals_pricing(self):
        for t, st in self.cases:
            a, b = self.L.opp_env(t, list(st)), self.pr.opp_gi_env(t, outs={}, status=st)
            self.assertIsNotNone(a, t)                    # ratings missing or unreadable must fail, not pass as None == None
            for side in ('def', 'off'):
                for k in a[side]:
                    self.assertAlmostEqual(a[side][k], b[side][k], places=9, msg=f'{t} {st}')

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_page_equals_recorder_with_doubtful(self):
        js = f"""const D = {json.dumps({'teams': self.pp['teams']})}, NB = {self.L.nb}, edits = {{}}, CASES = {json.dumps([[t, {str(k): v for k, v in st.items()}] for t, st in self.cases])};
let PS = {{}};
const mins = t => Object.fromEntries(D.teams[t].players.map(p => [p.id, p.min0]));
{js_fn('rebalance')}{js_fn('statusFromBoard')}{js_fn('oppMins')}
console.log(JSON.stringify(CASES.map(([t, st]) => {{ PS = {{mode: 'live', board: {{outs: Object.entries(st).map(([id, s]) => [+id, t, s])}}}}; return oppMins(t); }})));"""
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        for (t, st), page in zip(self.cases, json.loads(r.stdout)):
            rec = GP.rotation_minutes(self.L.team_roster[t], list(st), self.L.nb)
            for pid, m in rec.items():
                self.assertAlmostEqual(m, page[str(pid)] or 0, places=9, msg=f'{t} {st} {pid}')

    def test_page_reads_the_recorders_cuts(self):
        g = GP.load_gterms()
        self.assertEqual(g['sig_cuts'], GP.SIG_CUTS)
        self.assertEqual({k: tuple(v) for k, v in g['grade_cuts'].items()}, GP.GRADE_CUTS)


class TestStoredValue(unittest.TestCase):
    def setUp(self):
        self.L = S.Logs()
        self.day = (S.dt.date(2026, 12, 1) - S.EPOCH).days
        self.row = {'pid': 1, 'stat': 'pts'}
        self.L.pit = {'2026-12-01': {'1': {'pts': 0.05}}}

    def test_past_night_reads_what_was_stored(self):
        self.L.opp_env = lambda *a, **k: self.fail('a past night was recomputed from later ratings')
        self.assertEqual(self.L.impact_idx(self.row, 'BOS', self.day), 0.05)
        self.assertEqual(self.L.impact_idx({**self.row, 'gi': -0.07}, 'BOS', self.day), -0.07)      # the recorder's own value wins
        self.assertIsNone(self.L.impact_idx(self.row, 'BOS', self.day + 1))                          # nothing stored: no check

    def test_off_switch_removes_the_check_and_the_grade_point(self):
        self.L.gterms = {'enabled': False}
        self.assertIsNone(self.L.impact_idx(self.row, 'BOS', self.day))
        self.assertIsNone(self.L.impact_idx(self.row, 'BOS', self.day, opp_outs=[]))
        self.assertIn('!GTERMS.enabled) return x._gi = null', open(os.path.join(ROOT, 'nba', 'ui', 'props_board.js')).read())

    def test_every_settled_night_is_frozen(self):
        pit = json.load(open(os.path.join(S.DATA, 'prop_impact_pit.json')))['days']
        nights = json.load(open(G.OUT))['grade_days']
        self.assertEqual([d for d in nights if d <= '2026-12-31' and d not in pit], [])

    def test_add_lock_carries_the_logged_value(self):
        v = [20.5, 21.0, 5.0, .55, 'O', None, .5, 30.0, 1, '-110', 'DraftKings', 'books', None, 0.041, 0.3]
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price', 'book', 'held', 'flip', 'y', 'res', 'units']
        base = ['1', 7, 'A', 'BOS', 'pts', 'c', 20.5, 21.0, 5.0, .55, 'O', None, .5, 30.0, 1, '-110', 'DraftKings', None, 0, 25, 'W', .9]
        d = {'cols': cols, 'games': {'1': ['NY @ BOS', 1_800_000_000]}, 'rows': [base]}
        old = S.snap_read
        S.snap_read = lambda day, name: json.dumps({'t': 1_800_000_000 - 7200, 'k': '1|7|pts', 'v': v}) if name == 'leans.jsonl' and day == '2027-01-14' else ''
        try:
            S.add_lock({'2027-01-14': d})
        finally:
            S.snap_read = old
        i = d['cols'].index('gi')
        self.assertEqual({r[i] for r in d['rows']}, {0.041})
        self.assertEqual(len(d['rows']), 2)


if __name__ == '__main__':
    unittest.main()

import datetime as dt
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
sys.path.insert(0, ROOT)

import types
if 'numpy' not in sys.modules:
    try:
        import numpy  # noqa: F401
    except ImportError:
        sys.modules['numpy'] = types.ModuleType('numpy')

import build_game_model as GM
import sim_engine as SE
from scripts.paper_bot.signals.nba_total import project_total


class Option1GameModelFixes(unittest.TestCase):
    def test_rot_days_180_keeps_long_term_injured_star_in_rotation(self):
        P = dict(GM.DEFAULT, ROT_DAYS=180, C=0.5, REP=0.4, ROT_MIN=12.0)
        m = GM.Model(P)
        t0 = dt.datetime(2026, 10, 25, 0, 0, tzinfo=dt.timezone.utc)
        t_later = t0 + dt.timedelta(days=45)
        m.pl[4433255] = {'mpg': 30.0, 'gs': 18.0, 'n': 10, 'team': 'OKC', 'last': t0, 's': 2027}
        rot = m.rotation('OKC', t_later)
        self.assertIn(4433255, rot)
        miss = m.missing('OKC', t_later, {4433255: 1.0})
        self.assertAlmostEqual(miss, 18.0 - 0.4 * 30.0, places=6)

        # Confirm old 21-day cutoff would have dropped him
        m_old = GM.Model(dict(P, ROT_DAYS=21))
        m_old.pl = dict(m.pl)
        self.assertEqual(m_old.missing('OKC', t_later, {4433255: 1.0}), 0.0)

    def test_apply_roster_moves_ratings_and_records_moves(self):
        P = dict(GM.DEFAULT, CARRY=0.5, C=0.5, REP=0.4, ROSTER_K=0.5)
        m = GM.Model(P)
        m.season = 2026
        m.R['AAA'] = 4.0
        m.R['BBB'] = -2.0
        t0 = dt.datetime(2026, 4, 10, 0, 0, tzinfo=dt.timezone.utc)
        # Star with value = 20 - 0.4 * 35 = 6.0 moves from AAA -> BBB
        m.pl[101] = {'mpg': 35.0, 'gs': 20.0, 'n': 50, 'team': 'AAA', 'last': t0, 's': 2026}
        m.new_season(2027, {101: 'BBB'})
        # Carry: AAA 4*0.5=2.0, BBB -2*0.5=-1.0; Roster move: 0.5 * 0.5 * 6.0 = 1.5
        self.assertAlmostEqual(m.R['AAA'], 2.0 - 1.5, places=6)
        self.assertAlmostEqual(m.R['BBB'], -1.0 + 1.5, places=6)
        self.assertEqual(m.pl[101]['team'], 'BBB')
        self.assertIn('BBB', m.moves)
        self.assertEqual(len(m.moves['BBB']['in']), 1)

    def test_asymmetric_b2b_parity_python_and_js(self):
        tip = 1796000000
        g_state = {
            'R': {'HOM': 3.0, 'AWY': -1.0},
            'O': {'HOM': 2.0, 'AWY': 0.5},
            'D': {'HOM': 1.0, 'AWY': -0.5},
            'base': 112.0,
            'hfa': 1.5,
            'sd_margin': 13.15,
            'P': {'C': 0.5, 'CT': 0.0, 'B2B': 2.0, 'B2B_H': 1.0, 'B2B_A': 2.5, 'REP': 0.4, 'ROT_MIN': 12.0, 'ROT_DAYS': 180},
            'p_out': {'Out': 1.0, 'Questionable': 0.5},
            'players': {'999': [20.0, 30.0, 'HOM', tip - 45 * 86400]},
            'team_last': {'HOM': tip - 24 * 3600, 'AWY': tip - 24 * 3600},
        }
        g = {'id': '1', 'home': 'HOM', 'away': 'AWY', 'tip': tip, 'season_type': 2}
        board = {'games': [g], 'players': {}, 'outs': [['999', 'HOM', 'Out']]}

        class DummyPricer:
            MS_all = {'game': g_state}

        # Python sim_engine.vault_mean
        vm = SE.vault_mean(DummyPricer(), g, board)
        # Expected: R(h)-R(a)+hfa = 5.5; Hm = 20 - 0.4*30 = 8 -> -0.5*8 = -4.0; rest = +2.5 - 1.0 = +1.5 -> margin = 3.0
        self.assertAlmostEqual(vm['m'], 3.0, places=6)
        # Expected total: ph = 112+2-(-0.5)+0.75-0.5 = 114.75; pa = 112+0.5-1-0.75-1.25 = 109.5 -> 224.25
        self.assertAlmostEqual(vm['t'], 224.25, places=6)

        # Paper bot project_total parity
        tot, bh, ba = project_total(g_state, 'HOM', 'AWY', tip, [])
        self.assertAlmostEqual(tot, vm['t'], places=6)
        self.assertEqual((bh, ba), (1.0, 1.0))

        # JS vaultLine exact parity via node
        tpl = open(os.path.join(ROOT, 'nba', 'ui', 'projections.template.html')).read()
        m = re.search(r'function vaultLine\(g, B, status\)\{.*?\n\}', tpl, re.S)
        self.assertIsNotNone(m)
        js = f"""
        const MS = {{game: {json.dumps(g_state)}}};
        const Phi = x => 0.5 * (1 + Math.tanh(x * 0.7978845608));
        {m.group(0)}
        const out = vaultLine({json.dumps(g)}, {json.dumps(board)}, {{999: 'Out'}});
        console.log(JSON.stringify({{m: -out.spread, t: out.total, rest: out.parts.rest, inj: out.parts.inj}}));
        """
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True)
        jout = json.loads(r.stdout.strip())
        self.assertAlmostEqual(jout['m'], vm['m'], places=9)
        self.assertAlmostEqual(jout['t'], vm['t'], places=9)
        self.assertAlmostEqual(jout['rest'], 1.5, places=9)
        self.assertAlmostEqual(jout['inj'], -4.0, places=9)

    def test_rebuilt_model_state_has_option1_fixes(self):
        ms = json.load(open(os.path.join(ROOT, 'nba', 'data', 'model_state.json')))['game']
        self.assertEqual(ms['P']['ROT_DAYS'], 180)
        self.assertEqual(ms['roster_k'], 0.5)
        self.assertGreater(sum(len(v['in']) + len(v['out']) for v in ms['moves'].values()), 0)
        # Verify Kawhi, Ant, Banchero, Chet, Jalen Williams are retained in players within 180d
        max_ts = max(ms['team_last'].values())
        for pid in ('6450', '4594268', '4432573', '4433255', '4593803'):
            self.assertIn(pid, ms['players'])
            self.assertLessEqual((max_ts - ms['players'][pid][3]) / 86400, 180)

    def test_best_line_shopping_and_js_parity(self):
        import game_pick_record as G
        g = {
            'mk': {
                'books': [
                    ['DraftKings', -5.5, '-112', '-108', '-220', '+180'],
                    ['FanDuel', -5.0, '-110', '-110', '-205', '+172'],
                    ['BetMGM', -6.0, '-105', '-115', '-230', '+190'],
                    ['Pinnacle', -5.5, '-104', '-104', '-210', '+188'],
                ]
            }
        }
        # Model likes HOME by 8.0 vs -5.5 ref -> HOME wants highest spread (-5.0 on FanDuel) and best home ML (-205 on FanDuel)
        ln_h = G.best_line(g, 8.0, 0.78)
        self.assertEqual((ln_h['book'], ln_h['spread'], ln_h['home_px']), ('FanDuel', -5.0, '-110'))
        self.assertEqual((ln_h['ml_book'], ln_h['home_ml']), ('FanDuel', '-205'))

        # Model likes AWAY (home by 2.0 vs -5.5 ref) -> AWAY wants lowest home spread (-6.0 on BetMGM => Away +6.0)
        # Winner side is still HOME (p_home 0.56 > 0.5) -> best home ML is FanDuel -205; if p_home 0.40 -> best away ML is BetMGM +190
        ln_a = G.best_line(g, 2.0, 0.40)
        self.assertEqual((ln_a['book'], ln_a['spread'], ln_a['away_px']), ('BetMGM', -6.0, '-115'))
        self.assertEqual((ln_a['ml_book'], ln_a['away_ml']), ('BetMGM', '+190'))

        # Verify JS gpBestLine matches Python best_line identically
        with open(os.path.join(ROOT, 'nba', 'ui', 'projections.template.html')) as f:
            tpl = f.read()
        m1 = re.search(r'function gpLine\(g\)\{.*?\n\}', tpl, re.S)
        m2 = re.search(r'function gpAmDec\(px\)\{.*?\n\}', tpl, re.S)
        m3 = re.search(r'function gpBestLine\(g, margin, pHome\)\{.*?\n\}', tpl, re.S)
        self.assertTrue(m1 and m2 and m3)
        js = f"""
        const GP_BOOKS = {json.dumps(G.BOOK_ORDER)};
        const GP_SHOP = {json.dumps(G.SHOP_BOOKS)};
        {m1.group(0)}
        {m2.group(0)}
        {m3.group(0)}
        const g = {json.dumps(g)};
        console.log(JSON.stringify([gpBestLine(g, 8.0, 0.78), gpBestLine(g, 2.0, 0.40)]));
        """
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True)
        jh, ja = json.loads(r.stdout.strip())
        self.assertEqual((jh['book'], jh['spread'], jh['home_ml']), (ln_h['book'], ln_h['spread'], ln_h['home_ml']))
        self.assertEqual((ja['book'], ja['spread'], ja['away_ml']), (ln_a['book'], ln_a['spread'], ln_a['away_ml']))

    def test_rebuilt_game_picks_json_is_valid(self):
        import game_pick_record as G
        with open(os.path.join(ROOT, 'nba', 'data', 'game_picks.json')) as f:
            gp = json.load(f)
        self.assertEqual(gp['cols'], G.COLS)
        self.assertEqual(gp['sd_margin'], 13.15)
        n_games = sum(len(d['games']) for d in gp['days'].values())
        self.assertGreaterEqual(n_games, 342)


if __name__ == '__main__':
    unittest.main()

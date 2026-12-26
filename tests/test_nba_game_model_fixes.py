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
        self.assertEqual(ms['mkt_w'], 0.5)
        self.assertEqual(ms['P']['K'], 0.07)
        self.assertGreater(sum(len(v['in']) + len(v['out']) for v in ms['moves'].values()), 0)
        # Verify Kawhi, Ant, Banchero, Chet, Jalen Williams are retained in players within 180d
        max_ts = max(ms['team_last'].values())
        for pid in ('6450', '4594268', '4432573', '4433255', '4593803'):
            self.assertIn(pid, ms['players'])
            self.assertLessEqual((max_ts - ms['players'][pid][3]) / 86400, 180)

    def test_action_select_main_preserves_betmgm_main_over_alt_spread(self):
        import snapshot as SN
        outs = [
            {'side': 'home', 'value': 4.5, 'odds': -108},
            {'side': 'away', 'value': -4.5, 'odds': -112},
            {'side': 'home', 'value': -5.5, 'odds': 290},
            {'side': 'away', 'value': 5.5, 'odds': -425},
        ]
        sel = SN._an_select_main('spread', outs)
        self.assertEqual(len(sel), 2)
        by_side = {o['side']: (o['value'], o['odds']) for o in sel}
        self.assertEqual(by_side['home'], (4.5, -108))
        self.assertEqual(by_side['away'], (-4.5, -112))

    def test_market_anchored_update_blends_result_with_prior_close(self):
        P = dict(GM.DEFAULT, K=0.07, MKT_W=0.5, C=0.5, REP=0.4, B2B=2.0, ROT_DAYS=180)
        m = GM.Model(P)
        t0 = dt.datetime(2026, 11, 10, 0, 0, tzinfo=dt.timezone.utc)
        g = {'home': 'HOM', 'away': 'AWY', 'hs': 120, 'as': 100, 'tip': t0, 'neutral': False, 'playoff': False}
        # Prior close had HOM -4.0 (+4.0 home margin), actual margin +20.0 -> 50/50 target = +12.0
        # Initial pred = hfa (2.5) -> err = 12.0 - 2.5 = 9.5 -> R['HOM'] = 0.07 * 9.5 = 0.665
        m.update(g, [], close_spread=-4.0)
        self.assertAlmostEqual(m.R['HOM'], 0.07 * (12.0 - 2.5), places=6)
        self.assertAlmostEqual(m.R['AWY'], -0.07 * (12.0 - 2.5), places=6)

    def test_best_line_nba_juice_and_zero_edge_shopping_parity(self):
        import game_pick_record as G
        # Under NBA_JUICE_PTS=35.0, +0.5 pt is worth ~1.43% (~6-7 cents), so -5.0 (-108) beats -4.5 (-120)
        g_juice = {
            'mk': {
                'books': [
                    ['DraftKings', -5.0, '-108', '-112', '-200', '+170'],
                    ['BetRivers', -4.5, '-120', '+100', '-195', '+165'],
                ]
            }
        }
        ln_j = G.best_line(g_juice, 7.0, 0.70)
        self.assertEqual((ln_j['book'], ln_j['spread'], ln_j['home_px']), ('DraftKings', -5.0, '-108'))

        # Zero-edge on DraftKings (-5.0 vs model +5.0) still shops FanDuel (-4.5) for +0.5 pt edge
        g_zero = {
            'mk': {
                'books': [
                    ['DraftKings', -5.0, '-110', '-110', '-200', '+170'],
                    ['FanDuel', -4.5, '-110', '-110', '-195', '+165'],
                ]
            }
        }
        ln_z = G.best_line(g_zero, 5.0, 0.65)
        self.assertEqual((ln_z['book'], ln_z['spread'], ln_z['home_px']), ('FanDuel', -4.5, '-110'))

        # Verify JS gpBestLine matches Python on both fixtures
        with open(os.path.join(ROOT, 'nba', 'ui', 'projections.template.html')) as f:
            tpl = f.read()
        fns = [re.search(rf'function {n}\(.*?\n\}}', tpl, re.S) for n in ('gpAmNum', 'gpAmDec', 'gpMainSpread', 'gpLine', 'gpBestLine')]
        self.assertTrue(all(fns))
        js = f"""
        const GP_BOOKS = {json.dumps(G.BOOK_ORDER)};
        const GP_SHOP = {json.dumps(G.SHOP_BOOKS)};
        {'\n'.join(m.group(0) for m in fns)}
        console.log(JSON.stringify([gpBestLine({json.dumps(g_juice)}, 7.0, 0.70), gpBestLine({json.dumps(g_zero)}, 5.0, 0.65)]));
        """
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True)
        jj, jz = json.loads(r.stdout.strip())
        self.assertEqual((jj['book'], jj['spread'], jj['home_px']), (ln_j['book'], ln_j['spread'], ln_j['home_px']))
        self.assertEqual((jz['book'], jz['spread'], jz['home_px']), (ln_z['book'], ln_z['spread'], ln_z['home_px']))

    def test_best_line_shopping_and_js_parity(self):
        import game_pick_record as G
        g = {
            'mk': {
                'books': [
                    ['DraftKings', -5.5, '-112', '-108', '-220', '+180'],
                    ['FanDuel', -5.0, '-110', '-110', '-205', '+172'],
                    ['BetMGM', -6.0, '-108', '-112', '-230', '+190'],
                    ['Pinnacle', -5.5, '-104', '-104', '-210', '+188'],
                ]
            }
        }
        # Model likes HOME by 8.0 vs -5.5 ref -> HOME wants highest spread (-5.0 on FanDuel) and best home ML (-205 on FanDuel)
        ln_h = G.best_line(g, 8.0, 0.78)
        self.assertEqual((ln_h['book'], ln_h['spread'], ln_h['home_px']), ('FanDuel', -5.0, '-110'))
        self.assertEqual((ln_h['ml_book'], ln_h['home_ml']), ('FanDuel', '-205'))

        # Model likes AWAY (home by 2.0 vs -5.5 ref) -> AWAY wants lowest home spread (-6.0 on BetMGM => Away +6.0 at -112 vs DK +5.5 at -108)
        # Winner side is still HOME (p_home 0.56 > 0.5) -> best home ML is FanDuel -205; if p_home 0.40 -> best away ML is BetMGM +190
        ln_a = G.best_line(g, 2.0, 0.40)
        self.assertEqual((ln_a['book'], ln_a['spread'], ln_a['away_px']), ('BetMGM', -6.0, '-112'))
        self.assertEqual((ln_a['ml_book'], ln_a['away_ml']), ('BetMGM', '+190'))

        # Verify JS gpBestLine matches Python best_line identically
        with open(os.path.join(ROOT, 'nba', 'ui', 'projections.template.html')) as f:
            tpl = f.read()
        fns = [re.search(rf'function {n}\(.*?\n\}}', tpl, re.S) for n in ('gpAmNum', 'gpAmDec', 'gpMainSpread', 'gpLine', 'gpBestLine')]
        self.assertTrue(all(fns))
        js_fns = '\n'.join(m.group(0) for m in fns)
        js = f"""
        const GP_BOOKS = {json.dumps(G.BOOK_ORDER)};
        const GP_SHOP = {json.dumps(G.SHOP_BOOKS)};
        {js_fns}
        const g = {json.dumps(g)};
        console.log(JSON.stringify([gpBestLine(g, 8.0, 0.78), gpBestLine(g, 2.0, 0.40)]));
        """
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True)
        jh, ja = json.loads(r.stdout.strip())
        self.assertEqual((jh['book'], jh['spread'], jh['home_ml']), (ln_h['book'], ln_h['spread'], ln_h['home_ml']))
        self.assertEqual((ja['book'], ja['spread'], ja['away_ml']), (ln_a['book'], ln_a['spread'], ln_a['away_ml']))

    def test_best_line_rejects_alt_spreads_python_and_js(self):
        import game_pick_record as G
        # Reproduces Action Network BetMGM alt spread bug (-5.5 at +290/-425 vs main +4.5 at -105/-115)
        g = {
            'mk': {
                'books': [
                    ['DraftKings', 4.5, '-105', '-115', '+165', '-197'],
                    ['FanDuel', 4.5, '-108', '-112', '+160', '-190'],
                    ['BetRivers', 4.5, '-106', '-115', '+163', '-205'],
                    ['BetMGM', -5.5, '+290', '-425', None, None],
                    ['bet365', 4.5, '-106', '-114', '+163', '-196'],
                ]
            }
        }
        ln = G.best_line(g, -5.9, 0.33)
        self.assertEqual((ln['book'], ln['spread'], ln['away_px']), ('FanDuel', 4.5, '-112'))
        self.assertEqual((ln['ml_book'], ln['away_ml']), ('FanDuel', '-190'))

        # Also rejects closer alt line like BetMGM -5.5 (+130/-175) when main is -1.5
        g2 = {
            'mk': {
                'books': [
                    ['DraftKings', -1.5, '+100', '-121', '-110', '-110'],
                    ['BetMGM', -5.5, '+130', '-175', None, None],
                ]
            }
        }
        ln2 = G.best_line(g2, 1.4, 0.54)
        self.assertEqual((ln2['book'], ln2['spread'], ln2['away_px']), ('DraftKings', -1.5, '-121'))

        # Verify JS gpBestLine matches Python on both alt-spread fixtures
        with open(os.path.join(ROOT, 'nba', 'ui', 'projections.template.html')) as f:
            tpl = f.read()
        fns = [re.search(rf'function {n}\(.*?\n\}}', tpl, re.S) for n in ('gpAmNum', 'gpAmDec', 'gpMainSpread', 'gpLine', 'gpBestLine')]
        self.assertTrue(all(fns))
        js = f"""
        const GP_BOOKS = {json.dumps(G.BOOK_ORDER)};
        const GP_SHOP = {json.dumps(G.SHOP_BOOKS)};
        {'\n'.join(m.group(0) for m in fns)}
        console.log(JSON.stringify([gpBestLine({json.dumps(g)}, -5.9, 0.33), gpBestLine({json.dumps(g2)}, 1.4, 0.54)]));
        """
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True)
        j1, j2 = json.loads(r.stdout.strip())
        self.assertEqual((j1['book'], j1['spread'], j1['away_px']), ('FanDuel', 4.5, '-112'))
        self.assertEqual((j2['book'], j2['spread'], j2['away_px']), ('DraftKings', -1.5, '-121'))

    def test_prop_board_drops_action_alt_spreads(self):
        import prop_board as PB
        start = 1796947200  # 2026-12-10 19:00 ET
        games = [{'id': '401937107', 'home': 'CHA', 'away': 'NY', 'home_name': 'Charlotte Hornets', 'away_name': 'New York Knicks'}]
        gkey = {('2026-12-10', 'CHA'): games[0]}
        last = {
            'action': {
                'g|15|spread|home': [4.5, -106, 0, 0],
                'g|15|spread|away': [-4.5, -115, 0, 0],
                'g|68|spread|home': [4.5, -105, 0, 0],
                'g|68|spread|away': [-4.5, -115, 0, 0],
                'g|75|spread|home': [-5.5, 290, 0, 0],
                'g|75|spread|away': [5.5, -425, 0, 0],
            }
        }
        meta = {
            'action': {
                k: {'book': int(k.split('|')[1]), 'type': 'spread', 'side': k.split('|')[3], 'start': start, 'home': 'CHA'}
                for k in last['action']
            }
        }
        mk = PB.game_markets(games, last, meta, gkey, {})['401937107']
        by = {r[0]: r for r in mk['books']}
        self.assertEqual((by['DraftKings'][1], by['DraftKings'][2], by['DraftKings'][3]), (4.5, '-105', '-115'))
        self.assertIsNone(by['BetMGM'][1])
        self.assertIsNone(by['BetMGM'][2])
        self.assertIsNone(by['BetMGM'][3])

    def test_rebuilt_game_picks_json_is_valid(self):
        import game_pick_record as G
        with open(os.path.join(ROOT, 'nba', 'data', 'game_picks.json')) as f:
            gp = json.load(f)
        self.assertEqual(gp['cols'], G.COLS)
        self.assertEqual(gp['sd_margin'], 13.15)
        n_games = sum(len(d['games']) for d in gp['days'].values())
        self.assertGreaterEqual(n_games, 458)
        self.assertGreaterEqual(len(gp.get('px_meta') or {}), 450)
        for day, d in gp['days'].items():
            for r in d['rows']:
                if r[1] == 'f' and r[9] not in (None, ''):
                    p = float(r[9])
                    self.assertGreaterEqual(p, G.MAIN_SP_MIN, f'{day} {r[0]} {r[5]} px={p}')
                    self.assertLessEqual(p, G.MAIN_SP_MAX, f'{day} {r[0]} {r[5]} px={p}')


if __name__ == '__main__':
    unittest.main()

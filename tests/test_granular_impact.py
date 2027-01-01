#!/usr/bin/env python3
"""Unit tests for nba/scripts/build_granular_impact.py."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))

import build_granular_impact as GI


def _make_roster():
    """Minimal 12-player roster: 6 home (team 1, 5 starters + 1 bench), 6 away (team 2, 5 starters + 1 bench)."""
    r = {}
    for i in range(1, 7):
        r[100 + i] = (1, 'HOM', f'Home{i}', i <= 5, 24.0, False, (10, 4, 2, 1))
    for i in range(1, 7):
        r[200 + i] = (2, 'AWY', f'Away{i}', i <= 5, 24.0, False, (10, 4, 2, 1))
    return r


class TestGranularImpact(unittest.TestCase):
    def test_shot_bucket_geometry_and_mirroring(self):
        # Rim <= 6 ft (near and mirrored far hoop)
        self.assertEqual(GI._shot_bucket(25.0, 2.0, False), 'rim')
        self.assertEqual(GI._shot_bucket(28.0, 5.0, False), 'rim')  # hypot(3,5)=5.83 <= 6
        self.assertEqual(GI._shot_bucket(25.0, 81.5, False), 'rim')  # 83.5 - 81.5 = 2.0
        # Short mid: 6 < d <= 14
        self.assertEqual(GI._shot_bucket(25.0, 10.0, False), 'smid')
        self.assertEqual(GI._shot_bucket(25.0, 14.0, False), 'smid')
        # Long mid: d > 14 (2PT)
        self.assertEqual(GI._shot_bucket(25.0, 17.5, False), 'lmid')
        # Corner 3 vs Above-the-break 3
        self.assertEqual(GI._shot_bucket(2.0, 5.0, True), 'c3')
        self.assertEqual(GI._shot_bucket(2.0, 78.5, True), 'c3')   # 83.5 - 78.5 = 5.0 <= 8.5
        self.assertEqual(GI._shot_bucket(25.0, 25.0, True), 'ab3')

    def test_parse_game_stints_events_rebounds_and_subs(self):
        roster = _make_roster()
        # Tuple format: (typ, text, per_n, tid, a1, a2, a3, scoring, sval, shoot, x, y)
        rows = [
            # 1. Made rim shot + and-1 FT (1 rim FGA, 1 rim FGM, 0 FT trips, 1 and1, 3 pts)
            ('Driving Layup Shot', 'Home1 makes driving layup', 1, 1, 101, None, None, True, 2, True, 25.0, 2.0),
            ('Free Throw - 1 of 1', 'Home1 makes free throw 1 of 1', 1, 1, 101, None, None, True, 1, True, float('nan'), float('nan')),
            # 2. Shooting foul FT trip (1 of 2 miss -> dead-ball team ORB MUST be ignored; 2 of 2 miss -> live ORB counted)
            ('Free Throw - 1 of 2', 'Home2 misses free throw 1 of 2', 1, 1, 102, None, None, False, 0, True, float('nan'), float('nan')),
            ('Offensive Rebound', 'HOM offensive team rebound', 1, 1, None, None, None, False, 0, False, float('nan'), float('nan')),
            ('Free Throw - 2 of 2', 'Home2 misses free throw 2 of 2', 1, 1, 102, None, None, False, 0, True, float('nan'), float('nan')),
            ('Offensive Rebound', 'Home3 offensive rebound', 1, 1, 103, None, None, False, 0, False, float('nan'), float('nan')),
            # 3. Technical FT MUST be ignored completely
            ('Free Throw - Technical', 'Home1 makes technical free throw', 1, 1, 101, None, None, True, 1, True, float('nan'), float('nan')),
            # 4. Missed corner 3 -> sub -> timeout -> live DRB MUST be counted on new lineup (or live rebound window stays open)
            ('Jump Shot', 'Home4 misses three point jumper', 1, 1, 104, None, None, False, 0, True, 2.0, 4.0),
            ('Defensive Rebound', 'Away1 defensive rebound', 1, 2, 201, None, None, False, 0, False, float('nan'), float('nan')),
            # 5. Traveling + Bad Pass Turnover -> both counted for away offense
            ('Traveling', 'Away2 traveling', 1, 2, 202, None, None, False, 0, False, float('nan'), float('nan')),
            ('Bad Pass\nTurnover', 'Away3 bad pass', 1, 2, 203, None, None, False, 0, False, float('nan'), float('nan')),
            # 6. Substitution on Home: Home6 enters for Home5; subsequent AB3 shot belongs to new lineup
            ('Substitution', 'Home6 enters the game for Home5', 1, 1, 106, 105, None, False, 0, False, float('nan'), float('nan')),
            ('Jump Shot', 'Home6 makes three point jumper', 1, 1, 106, None, None, True, 3, True, 25.0, 26.0),
        ]
        stints, diag = GI.parse_game_stints(rows, roster, home_tid=1, away_tid=2)
        h_start = (101, 102, 103, 104, 105)
        h_sub = (101, 102, 103, 104, 106)
        a_start = (201, 202, 203, 204, 205)

        # Home starting lineup offense
        v_h1 = stints[(h_start, a_start, 1)]
        self.assertEqual(v_h1[GI.S_RIM], 1)
        self.assertEqual(v_h1[GI.S_RIM_M], 1)
        self.assertEqual(v_h1[GI.S_C3], 1)
        self.assertEqual(v_h1[GI.S_C3_M], 0)
        self.assertEqual(v_h1[GI.S_FTTRIP], 1)   # 1-of-2 only, NOT 1-of-1 and NOT technical
        self.assertEqual(v_h1[GI.S_AND1], 1)
        self.assertEqual(v_h1[GI.S_FTA], 3)      # 1 of 1 + 1 of 2 + 2 of 2 (tech excluded)
        self.assertEqual(v_h1[GI.S_FTM], 1)
        self.assertEqual(v_h1[GI.S_ORB], 1)      # dead-ball team ORB after 1-of-2 excluded!
        self.assertEqual(v_h1[GI.S_DRB], 1)
        self.assertEqual(v_h1[GI.S_PTS], 3)      # 2pt layup + 1pt and-1 (tech excluded)

        # Away offense: Traveling + Bad Pass both counted
        v_a1 = stints[(a_start, h_start, 0)]
        self.assertEqual(v_a1[GI.S_TOV], 2)

        # Home post-sub lineup: AB3 make attributed to new lineup
        v_h2 = stints[(h_sub, a_start, 1)]
        self.assertEqual(v_h2[GI.S_AB3], 1)
        self.assertEqual(v_h2[GI.S_AB3_M], 1)
        self.assertEqual(v_h2[GI.S_PTS], 3)

        # Diagnostics check
        self.assertEqual(diag['dead_reb_ignored'], 1)
        self.assertEqual(diag['tech_ft_ignored'], 1)
        self.assertEqual(diag.get('skipped_non5', 0), 0)

    def test_synthetic_fit_softmax_conservation_and_signal_recovery(self):
        """Synthetic stints where defender 10 strongly suppresses Rim FG% and Rim Freq%."""
        rng = np.random.default_rng(42)
        players = list(range(1, 21))
        pmeta = {p: (f'P{p}', 'TM', 'C' if p == 10 else 'G') for p in players}
        records = []
        for g in range(1, 61):
            for s in range(6):
                perm = rng.permutation(players)
                off5 = tuple(sorted(int(x) for x in perm[:5]))
                def5 = tuple(sorted(int(x) for x in perm[5:10]))
                vec = [0] * GI.N_SLOTS
                has_anchor = 10 in def5
                # Base counts per stint (~20 plays)
                rim_a = 3 if has_anchor else 7
                rim_m = int(round(rim_a * (0.45 if has_anchor else 0.65)))
                ab3_a = 8 if has_anchor else 4
                ab3_m = int(round(ab3_a * 0.36))
                vec[GI.S_RIM] = rim_a
                vec[GI.S_RIM_M] = rim_m
                vec[GI.S_SMID] = 3
                vec[GI.S_SMID_M] = 1
                vec[GI.S_LMID] = 2
                vec[GI.S_LMID_M] = 1
                vec[GI.S_C3] = 2
                vec[GI.S_C3_M] = 1
                vec[GI.S_AB3] = ab3_a
                vec[GI.S_AB3_M] = ab3_m
                vec[GI.S_FTTRIP] = 2
                vec[GI.S_TOV] = 3
                vec[GI.S_ORB] = 3
                vec[GI.S_DRB] = 7
                vec[GI.S_FTA] = 4
                vec[GI.S_FTM] = 3
                records.append((g, f'2026-01-{(g % 28) + 1:02d}', 2026, off5, def5, s % 2, tuple(vec)))

        fixed_lams = {
            'softmax': ([10.0] * GI.N_PLAY_CATS, [10.0] * GI.N_PLAY_CATS),
            'bin': {k: (10.0, 10.0) for k in GI.BIN_FACTORS},
        }
        res = GI.fit_all(records, pmeta, fixed_lams=fixed_lams)
        by_id = {r['id']: r for r in res['rows']}

        # 1. Softmax frequency deltas sum to ~0 for every player (both off and def)
        for r in res['rows']:
            for side in ('off', 'def'):
                sm_sum = sum(r[side][k] for k in ('rim_freq', 'smid_freq', 'lmid_freq', 'c3_freq', 'ab3_freq', 'ft_trip_freq', 'tov'))
                self.assertAlmostEqual(sm_sum, 0.0, delta=0.06)
            self.assertEqual(r['def']['ft_fg'], 0.0)

        # 2. Defender 10 is #1 in Rim Contest (lowest opp rim_fg) and #1 in Rim Deterrence (lowest opp rim_freq)
        best_contest = min(res['rows'], key=lambda x: x['def']['rim_fg'])
        best_deter = min(res['rows'], key=lambda x: x['def']['rim_freq'])
        self.assertEqual(best_contest['id'], 10)
        self.assertEqual(best_deter['id'], 10)
        self.assertLess(by_id[10]['def']['rim_fg'], -2.0)
        self.assertLess(by_id[10]['def']['rim_freq'], -2.0)
        # Softmax spillover into AB-3 should be strongly positive for defender 10
        self.assertGreater(by_id[10]['def']['ab3_freq'], 2.0)

        # 3. Holdout evaluator does not mutate fitted parameters
        b_def_before = res['bin_models']['rim_fg']['b_def'].copy()
        ho = GI.evaluate_holdout(res, records[:20])
        self.assertTrue(np.array_equal(b_def_before, res['bin_models']['rim_fg']['b_def']))
        self.assertGreater(ho['softmax']['gain_bps'], 0.0)
        self.assertGreater(ho['rim_fg']['gain_bps'], 0.0)


class TestGranularPropsIntegration(unittest.TestCase):
    def test_opp_env_index_signal_and_grade_points(self):
        import granular_props as GP
        gi_by_id = {
            '1': {'def': {'rim_fg': -3.0, 'orb': -2.0, 'rim_freq': -3.5, 'ab3_freq': 3.2, 'c3_freq': 0.2,
                          'tov': 1.5, 'smid_fg': -0.4, 'lmid_fg': -0.2, 'ft_trip_freq': -0.5},
                  'off': {'rim_fg': 1.0, 'orb': 3.0, 'rim_freq': 2.0, 'ab3_freq': -1.0, 'c3_freq': 0.0, 'tov': -1.2}},
            '2': {'def': {k: 0.0 for k in GP.DEF_KEYS}, 'off': {k: 0.0 for k in GP.OFF_KEYS}},
        }
        # 5-man lineup with anchor defender 1 playing 48 min and four neutral players (192 min)
        env_with = GP.opp_env(gi_by_id, {'1': 48.0, '2': 192.0})
        self.assertIsNotNone(env_with)
        self.assertAlmostEqual(env_with['def']['rim_fg'], -3.0, places=6)
        self.assertAlmostEqual(env_with['def']['ab3_freq'], 3.2, places=6)

        # Rim-heavy scorer faces a harsh negative PTS index; 3PT shooter gets positive spillover
        rim_diet = {'fga': 300, 'zone': {'ra': 0.70, 'paint': 0.15, 'mid': 0.05, 'c3': 0.05, 'ab3': 0.05}}
        three_diet = {'fga': 300, 'zone': {'ra': 0.05, 'paint': 0.05, 'mid': 0.05, 'c3': 0.15, 'ab3': 0.70}}
        pts_rim = GP.granular_idx('pts', env_with, diet_p=rim_diet)
        pts_3pt = GP.granular_idx('pts', env_with, diet_p=three_diet)
        tpm_idx = GP.granular_idx('3pm', env_with, diet_p=three_diet)
        self.assertLess(pts_rim, -0.10)
        self.assertGreater(pts_3pt, pts_rim)
        self.assertGreater(tpm_idx, 0.08)

        # Signals & Grade points reflect direction cleanly (+/-1)
        self.assertEqual(GP.granular_signal('pts', pts_rim), 'U')
        self.assertEqual(GP.granular_grade_pts('pts', pts_rim), -1)
        self.assertEqual(GP.granular_signal('3pm', tpm_idx), 'O')
        self.assertEqual(GP.granular_grade_pts('3pm', tpm_idx), 1)

        # Clipping bounds projection adjustment cleanly
        gt = {'enabled': True, 'clip': [0.85, 1.15], 'stats': {'pts': {'beta': 5.0}}}
        delta = GP.granular_term('pts', 20.0, env_with, gt, diet_p=rim_diet)
        self.assertAlmostEqual(delta, -3.0, places=6)

    def test_pricing_reprices_when_rim_protector_sits(self):
        import pricing as PX
        m = PX.Pricer()
        if not m.GI or not m.GT or not m.GT.get('enabled'):
            self.skipTest('granular_impact.json or granular_terms.json unavailable')
        # Pick SA (Victor Wembanyama) and verify sitting top rim protector softens opp rim defense
        team = 'SA' if 'SA' in m.D['teams'] else 'SAS'
        sas = m.D['teams'].get(team)
        if not sas:
            self.skipTest('SA roster missing')
        # Find team player with most negative rim_fg + rim_freq in gi
        sas_def = []
        for pl in sas['players']:
            rec = m.GI['by_id'].get(str(pl['id']))
            if rec and (pl.get('min0') or 0) >= 20:
                sas_def.append((rec['def']['rim_fg'] + rec['def']['rim_freq'], pl['id']))
        if not sas_def:
            self.skipTest('No qualified SA defender in gi')
        _, anchor_id = min(sas_def)
        env_full = m.opp_gi_env(team, set())
        env_out = m.opp_gi_env(team, {anchor_id})
        self.assertIsNotNone(env_full)
        self.assertIsNotNone(env_out)
        # Sitting the anchor defender softens opp rim defense (higher rim_fg + rim_freq allowed)
        self.assertGreater(
            env_out['def']['rim_fg'] + env_out['def']['rim_freq'],
            env_full['def']['rim_fg'] + env_full['def']['rim_freq'],
        )


if __name__ == '__main__':
    unittest.main()

"""Tests for scripts/backfill_edge_results.py CBB/CFB ESPN alias matching and kickoff preservation."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import backfill_edge_results as mod


def _event(date_iso, away_abbr, away_score, home_abbr, home_score, completed=True):
    return {
        'date': date_iso,
        'competitions': [{
            'status': {'type': {'completed': completed}},
            'competitors': [
                {'homeAway': 'away', 'team': {'abbreviation': away_abbr}, 'score': str(away_score)},
                {'homeAway': 'home', 'team': {'abbreviation': home_abbr}, 'score': str(home_score)},
            ],
        }],
    }


class BackfillEdgeResultsTests(unittest.TestCase):
    def test_cbb_and_cfb_aliases_do_not_collide_with_nba(self):
        self.assertEqual(mod.n('AF', 'cbb'), 'AFA')
        self.assertEqual(mod.n('APSU', 'cbb'), 'PEAY')
        self.assertEqual(mod.n('LUC', 'cbb'), 'L-IL')
        self.assertEqual(mod.n('UAPB', 'cbb'), 'ARPB')
        self.assertEqual(mod.n('MUR', 'cbb'), 'MURR')
        self.assertEqual(mod.n('NCSU', 'cfb'), 'NCST')
        self.assertEqual(mod.n('ARIZ', 'cfb'), 'ARI')
        self.assertEqual(mod.n('BOIS', 'cfb'), 'BOISE')
        # NBA CHA (Hornets) must not map to CFB Charlotte (CLT)
        self.assertEqual(mod.n('CHA', 'cfb'), 'CLT')
        self.assertEqual(mod.n('CHA', 'nba'), 'CHA')

    def test_main_scores_cbb_cfb_aliases_and_preserves_open_play_kickoff(self):
        with tempfile.TemporaryDirectory() as td:
            plays_path = os.path.join(td, 'v2_plays.json')
            rec_path = os.path.join(td, 'exchange_edge_record.json')
            res_path = os.path.join(td, 'exchange_edge_results.json')

            # Three missing games:
            # 1) cbb:299771 AFA@PEAY -> ESPN uses AF@APSU
            # 2) cfb:289606 NCST@STAN -> ESPN uses NCSU@STAN
            # 3) cfb:290039 TTU@OKST -> open_plays has flexed 02:30Z kickoff, edge record has TBD 16:00Z (-10.5h)
            json.dump({'plays': {
                'p1': {'status': 'open', 'kind': 'book', 'sport': 'cbb', 'start': 1796950800,
                       'game': {'gk': 'cbb:299771', 'away': 'AFA', 'home': 'PEAY'}},
                'p2': {'status': 'void', 'kind': 'exch', 'sport': 'cfb', 'start': 1792809000,
                       'game': {'gk': 'cfb:289606', 'away': 'NCST', 'home': 'STAN'}},
                'p3': {'status': 'void', 'kind': 'book', 'sport': 'cfb', 'start': 1794709800,
                       'game': {'gk': 'cfb:290039', 'away': 'TTU', 'home': 'OKST'}},
            }}, open(plays_path, 'w'))
            json.dump({'by_sport': {'cfb': {'calls': [
                {'graded': True, 'gk': 'cfb:290039', 'game': 'TTU@OKST', 'start': 1794672000},
            ]}}}, open(rec_path, 'w'))
            json.dump({}, open(res_path, 'w'))

            def fake_board(sport, day):
                if sport == 'cbb' and day == '20261210':
                    return [_event('2026-12-11T01:00Z', 'AF', 68, 'APSU', 76)]
                if sport == 'cfb' and day == '20261023':
                    return [_event('2026-10-24T02:30Z', 'NCSU', 28, 'STAN', 31)]
                if sport == 'cfb' and day == '20261114':
                    return [_event('2026-11-15T02:30Z', 'TTU', 52, 'OKST', 27)]
                return []

            with mock.patch.object(mod, 'REC', rec_path), \
                 mock.patch.object(mod, 'RES', res_path), \
                 mock.patch.object(mod, 'board', side_effect=fake_board):
                mod.main(['--plays', plays_path])

            out = json.load(open(res_path))
            self.assertEqual(out['cbb:299771']['away'], 68)
            self.assertEqual(out['cbb:299771']['home'], 76)
            self.assertEqual(out['cfb:289606']['away'], 28)
            self.assertEqual(out['cfb:289606']['home'], 31)
            self.assertEqual(out['cfb:290039']['away'], 52)
            self.assertEqual(out['cfb:290039']['home'], 27)
            self.assertEqual(out['cfb:290039']['start'], 1794709800)


if __name__ == '__main__':
    unittest.main()

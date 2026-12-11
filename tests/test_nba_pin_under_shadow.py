"""Unit tests for scripts/nba_pin_under_shadow.py."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import nba_pin_under_shadow as mod


def _game(gk, start, open_tot, pin_tot, soft, final=None, status='scheduled'):
    return {
        'key': gk,
        'sport': 'nba',
        'start': start,
        'status': status,
        'away': {'abbr': 'BOS'},
        'home': {'abbr': 'NYK'},
        'pinHist': [[start - 7200, 0.5, -2.5, 0.5, open_tot, 0.5]],
        'open': {'tot': {'line': open_tot, 'over': -110, 'under': -110}},
        'pin': {'tot': {'line': pin_tot, 'over': -105, 'under': -105}},
        'soft': soft,
        'final': final,
    }


class NbaPinUnderShadowTests(unittest.TestCase):
    def test_log_freezes_best_us_price_respects_floor_and_is_immutable(self):
        with tempfile.TemporaryDirectory() as td:
            log_p = os.path.join(td, 'shadow.json')
            now = mod.REGISTERED_FROM + 100
            start = now + 3600

            data = {'games': [
                # Drops 2.0 pts (225 -> 223): FanDuel hangs 223.5 -112 (best line), DK 223.0 -108, Pinnacle ignored, MGM -125 rejected
                _game('nba:1', start, 225.0, 223.0, {
                    'Pinnacle': {'tot': {'line': 224.0, 'under': -102, 'over': -108}},
                    'BetMGM': {'tot': {'line': 224.0, 'under': -125, 'over': +105}},
                    'DraftKings': {'tot': {'line': 223.0, 'under': -108, 'over': -112}},
                    'FanDuel': {'tot': {'line': 223.5, 'under': -112, 'over': -108}},
                }),
                # Drops only 1.0 pt -> below 1.5 threshold -> ignored
                _game('nba:2', start, 220.0, 219.0, {
                    'DraftKings': {'tot': {'line': 219.5, 'under': -110, 'over': -110}},
                }),
                # Drops 2.0 pts but only -120 available -> tracked in missed_price
                _game('nba:3', start, 230.0, 228.0, {
                    'DraftKings': {'tot': {'line': 228.0, 'under': -120, 'over': +100}},
                }),
                # Rises 2.0 pts (215 -> 217) -> logged in over_control
                _game('nba:4', start, 215.0, 217.0, {
                    'BetRivers': {'tot': {'line': 216.5, 'over': -114, 'under': -106}},
                }),
            ]}

            added = mod.do_log(data, now=now, log_path=log_p)
            self.assertEqual(added, {'under': 1, 'over_control': 1})

            d = mod.read_log(log_p)
            r1 = d['rows']['nba:1|under']
            self.assertEqual(r1['us']['book'], 'FanDuel')
            self.assertEqual(r1['us']['line'], 223.5)
            self.assertEqual(r1['us']['px'], -112)
            self.assertEqual(r1['move'], -2.0)
            self.assertTrue(r1['counts'])
            self.assertIn('nba:3|under', d['missed_price'])
            self.assertEqual(d['rows']['nba:4|over_control']['us']['book'], 'BetRivers')
            self.assertEqual(d['rows']['nba:4|over_control']['us']['line'], 216.5)

            # Reversal later (line moves back UP to 226): frozen row MUST stay untouched (zero hindsight filtering)
            data_rev = {'games': [
                _game('nba:1', start, 225.0, 226.0, {
                    'FanDuel': {'tot': {'line': 226.0, 'under': -110, 'over': -110}},
                }),
            ]}
            mod.do_log(data_rev, now=now + 600, log_path=log_p)
            d2 = mod.read_log(log_p)
            self.assertEqual(d2['rows']['nba:1|under']['us']['line'], 223.5)
            self.assertEqual(d2['rows']['nba:1|under']['move'], -2.0)

    def test_settle_and_report_compute_units_clv_and_splits(self):
        with tempfile.TemporaryDirectory() as td:
            log_p = os.path.join(td, 'shadow.json')
            rec_p = os.path.join(td, 'record.json')
            tape_d = os.path.join(td, 'tape')
            os.makedirs(tape_d)
            res_p = os.path.join(td, 'results.json')

            now = mod.REGISTERED_FROM + 100
            starts = [now + 3600 + i * 3600 for i in range(4)]
            games = [
                _game(f'nba:{i}', starts[i], 225.0, 223.0 if i < 2 else 222.0, {
                    'DraftKings': {'tot': {'line': 223.5 if i < 2 else 222.5, 'under': -110, 'over': -110}},
                })
                for i in range(4)
            ]
            mod.do_log({'games': games}, now=now, log_path=log_p)

            # Book tape Pinnacle closing totals (all lower than frozen US line -> positive CLV)
            with open(os.path.join(tape_d, '2026-12.jsonl'), 'w') as fh:
                for i in range(4):
                    fh.write(json.dumps({'gk': f'nba:{i}', 'book': 'Pinnacle', 't': starts[i] - 60, 'tot': [222.0, -105, -105]}) + '\n')

            # Finals: 3 wins (210, 215, 220), 1 loss (230)
            finals = {
                'nba:0': {'away': 100, 'home': 110},
                'nba:1': {'away': 105, 'home': 110},
                'nba:2': {'away': 110, 'home': 110},
                'nba:3': {'away': 115, 'home': 115},
            }
            json.dump(finals, open(res_p, 'w'))

            settled = mod.do_settle({'games': []}, log_path=log_p, tape_dir=tape_d, res_path=res_p)
            self.assertEqual(settled, 4)

            rep = mod.do_report(log_path=log_p, rec_path=rec_p)
            u = rep['under']
            self.assertEqual(u['w'], 3)
            self.assertEqual(u['l'], 1)
            self.assertEqual(u['p'], 0)
            self.assertAlmostEqual(u['units'], 3 * (100.0 / 110.0) - 1.0, places=2)
            self.assertGreater(u['clv_mean_pts'], 0)
            self.assertEqual(u['beat_close'], 1.0)
            self.assertIsNotNone(u['h1_roi'])
            self.assertIsNotNone(u['h2_roi'])
            self.assertEqual(rep['under_by_move']['1.5_to_2.0']['decided'], 2)
            self.assertEqual(rep['under_by_move']['2.5_plus']['decided'], 2)


if __name__ == '__main__':
    unittest.main()

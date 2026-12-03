"""Polymarket shadow limit logger (docs/pm-shadow-limit-prereg.md). Synthetic day files, no network.

Run from the repo root: python3 -m unittest discover -s tests -p 'test_pm_shadow_limit.py'
"""
import json, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import pm_shadow_limit as S

TIP = 1_800_000_000            # after T15_SINCE
FS = TIP - 6 * 3600            # first seen
LOCK = TIP - 900


def play(i='a', mkt='pts', line=24.5, side='over', p=0.51, rule=None, fs=FS, name='Test Player', status='won', start=TIP):
    return dict(id=i, rule=rule, start=start, firstSeen=fs, name=name, mkt=mkt, line=line, side=side, status=status, price=p, book='DK')


def make_snaps(d, readings, mkt_type='points', line=24.5, start=TIP, name='Test Player', day='2027-01-10'):
    os.makedirs(os.path.join(d, day), exist_ok=True)
    meta = [{'k': '900', 'src': 'polymarket', 'event': 'nba-a-b', 'q': name + ': Points O/U %s' % line, 'type': mkt_type, 'line': line, 'start': start, 'fee': 0.05},
            {'k': '1', 'src': 'polymarket', 'event': 'nba-a-b', 'q': 'A vs. B', 'type': 'moneyline', 'line': None, 'start': start, 'fee': 0.05}]
    with open(os.path.join(d, day, 'meta.jsonl'), 'w') as f:
        f.write('\n'.join(json.dumps(m) for m in meta) + '\n')
    with open(os.path.join(d, day, 'polymarket.jsonl'), 'w') as f:
        for t, v in readings:
            f.write(json.dumps({'t': t, 'k': '900', 'v': v}, separators=(',', ':')) + '\n')
        f.write(json.dumps({'t': start + 5, 'k': '1', 'v': [0.5, 0.5, 0.5]}, separators=(',', ':')) + '\n')   # keeps asof past the tip


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, plays, window=0, **kw):
        doc, why = S.run(plays, self.d, window, **kw)
        return doc, why

    def test_limit_price_rounds_down_to_cent(self):
        self.assertEqual(S.limit_price(0.52), 0.51)     # 0.52 - 0.033*0.2496 = 0.51176
        self.assertEqual(S.limit_price(0.51), 0.50)     # 0.51 - 0.0082 = 0.50175
        self.assertEqual(S.limit_price(0.50), 0.49)     # 0.50 - 0.00825 = 0.49175
        self.assertEqual(S.limit_price(0.60), 0.59)     # 0.60 - 0.007920 = 0.59208
        for p in (0.4, 0.45, 0.5, 0.55, 0.6):
            q = S.limit_price(p)
            self.assertLessEqual(q + S.fee(q, S.FEE_A), p + 1e-9)   # all-in cost at or under the logged price

    def test_over_uses_yes_ask_under_uses_one_minus_yes_bid(self):
        self.assertEqual(S.side_prices([1, 0.40, 0.55, None], 'over')[0], 0.55)
        self.assertAlmostEqual(S.side_prices([1, 0.40, 0.55, None], 'under')[0], 0.60)
        self.assertIsNone(S.side_prices([1, None, 0.55, None], 'under')[0])

    def test_over_fill_and_time(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.60, None]), (LOCK + 60, [0.45, 0.50, None])])
        doc, _ = self.run_([play()])
        r = doc['rows'][0]
        self.assertEqual((r['q'], r['status'], r['fill_t'], r['fill_ask']), (0.50, 'logged', LOCK + 60, 0.50))
        self.assertIsNone(r['fill_strict_t'])            # ask == q is not strictly below
        self.assertEqual(doc['groups']['primary']['filled'], 1)

    def test_strict_variant_fills_below_q(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.60, None]), (LOCK + 60, [0.45, 0.49, None])])
        r = self.run_([play()])[0]['rows'][0]
        self.assertEqual((r['fill_t'], r['fill_strict_t']), (LOCK + 60, LOCK + 60))

    def test_under_fills_on_yes_bid(self):
        # under p 0.51 -> q 0.50: No ask 1 - yes bid <= 0.50 needs yes bid >= 0.50
        make_snaps(self.d, [(LOCK - 100, [0.45, 0.60, None]), (LOCK + 30, [0.51, 0.60, None])])
        r = self.run_([play(side='under')])[0]['rows'][0]
        self.assertEqual((r['group'], r['fill_t'], r['fill_ask']), ('rule_c_other', LOCK + 30, 0.49))

    def test_no_fill_when_ask_stays_above_q(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.60, None]), (LOCK + 60, [0.45, 0.55, None])])
        r = self.run_([play()])[0]['rows'][0]
        self.assertEqual((r['status'], r['fill_t'], r['best_ask']), ('logged', None, 0.55))

    def test_quote_standing_at_lock_counts_and_pre_lock_fill_does_not_move_it(self):
        make_snaps(self.d, [(LOCK - 500, [0.40, 0.48, None])])      # change-only: still standing at the lock
        r = self.run_([play()])[0]['rows'][0]
        self.assertEqual(r['fill_t'], LOCK)

    def test_reading_after_tip_ignored(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.60, None]), (TIP + 10, [0.45, 0.40, None])])
        r = self.run_([play()])[0]['rows'][0]
        self.assertIsNone(r['fill_t'])

    def test_window_filter_and_no_backfill(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.45, None])])
        doc, _ = self.run_([play('old', fs=FS - 1000), play('new', fs=FS)], window=FS)
        self.assertEqual([r['id'] for r in doc['rows']], ['new'])
        self.assertEqual(doc['before_window'], 1)
        doc, _ = self.run_([play('before', fs=S.WINDOW_START - 1), play('at', fs=S.WINDOW_START)], window=S.WINDOW_START)   # the registered window
        self.assertEqual([r['id'] for r in doc['rows']], ['at'])
        self.assertEqual(S.WINDOW_START, 1796313857)              # PR 627 merge, 2026-12-03 10:04:17 AM CT

    def test_reason_codes(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.45, None])])
        doc, _ = self.run_([play('c', mkt='pra'), play('w', line=24.0), play('m', name='Nobody Here'), play('ok')])
        why = {r['id']: r['reason'] for r in doc['rows']}
        self.assertEqual(why, {'c': 'combo_stat', 'm': 'no_market', 'ok': None, 'w': 'whole_number_line'})

    def test_no_quote_and_pending(self):
        make_snaps(self.d, [(LOCK - 100, [None, None, None])])
        r = self.run_([play()])[0]['rows'][0]
        self.assertEqual((r['status'], r['reason']), ('skipped', 'no_quote'))
        r = self.run_([play()], asof=TIP - 1)[0]['rows'][0]
        self.assertEqual((r['status'], r['reason']), ('pending', 'before_tip'))

    def test_groups(self):
        self.assertEqual(S.group_of(play(side='over', mkt='3pm')), 'primary')
        self.assertEqual(S.group_of(play(side='over', mkt='reb')), 'rule_c_other')
        self.assertEqual(S.group_of(play(side='under', mkt='pts')), 'rule_c_other')
        self.assertEqual(S.group_of(play(rule='nba-reb-a', side='under', mkt='reb')), 'primary')
        self.assertEqual(S.group_of(play(rule='nba-sig5')), 'nba-sig5')

    def test_old_lock_is_hour_before_nights_first_tip(self):
        tips = {S.night(TIP): TIP - 3 * 3600}
        self.assertEqual(S.lock_of(play(fs=S.T15_SINCE - 1), tips), TIP - 3 * 3600 - 3600)
        self.assertEqual(S.lock_of(play(fs=S.T15_SINCE), tips), TIP - 900)

    def test_read_gate_refuses_early_and_default_has_no_results(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.45, None])])
        doc, _ = self.run_([play()])
        self.assertNotIn('read', doc)
        self.assertNotIn('result', doc['rows'][0])
        self.assertNotIn('_status', doc['rows'][0])
        doc, why = self.run_([play()], read=True, now=TIP)       # before 2027-02-01? TIP is 2027-01-14, so the date gate fails
        self.assertIsNone(doc)
        self.assertTrue(any('read date' in w for w in why) and any('filled primary' in w for w in why))

    def test_read_gate_needs_both_date_and_count(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.45, None])])
        late = 1_800_000_000 + 60 * 86400                          # after 2027-02-01
        doc, why = self.run_([play()], read=True, now=late)        # date ok, 1 filled < 60
        self.assertIsNone(doc)
        self.assertEqual(len(why), 1)
        self.assertIn('need 60', why[0])

    def test_read_block_when_gate_passes(self):
        plays = [play('p%d' % i, status='won' if i % 2 else 'lost') for i in range(60)]
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.45, None])])
        doc, why = self.run_(plays, read=True, now=1_800_000_000 + 60 * 86400)
        self.assertIsNone(why)
        pr = doc['read']['primary']
        self.assertEqual((pr['filled'], pr['fee_033']['W'], pr['fee_033']['L']), (60, 30, 30))
        self.assertIn('fee_0695', pr)
        self.assertIn('strict_fee_033', pr)
        self.assertIn(pr['verdict'], ('SUPPORTS', 'CONTRADICTS', 'INCONCLUSIVE'))
        # win pays 1 - c, loss costs c, c = q + fee(q): 30 wins at 0.45... q=0.50 here
        c = 0.50 + S.fee(0.50, S.FEE_A)
        self.assertAlmostEqual(pr['fee_033']['roi'], round((30 * (1 - c) - 30 * c) / (60 * c), 4))

    def test_idempotent(self):
        make_snaps(self.d, [(LOCK - 100, [0.40, 0.45, None]), (LOCK + 5, [0.40, 0.47, None])])
        a = self.run_([play(), play('b', side='under')])[0]
        b = self.run_([play('b', side='under'), play()])[0]
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))


if __name__ == '__main__':
    unittest.main()

"""build_prop_signals.py & build_prop_grades.py: 4 clean checks, Symmetric Grade v2, units, clustered record."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'nba', 'scripts'))
import build_prop_signals as P
import build_prop_grades as G
import lean_record as LR


# retired presets kept as local tuples so the gates stay covered
LINE_VAL = ('line_val_bp', None, None, 4, None, 0, 0, 0.01, None, (-160.0, 115.0), 0, 1, 0)
SOFT_NOPRICE = ('3pm_un_a_soft', '3pm', 'u', 6, None, 0, 0, None, None, None, 1, 0, 0)


class PropSignalsAndGrades(unittest.TestCase):
    def test_lock_drops_props_pulled_before_the_lock(self):
        # a prop whose last change at or before the lock is a removal (v null) gets no lock row and is listed as pulled
        import json
        tip = 1_800_000_000
        lock = tip - P.LOCK_MIN * 60
        v = [10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', 'books']
        log = [{'t': lock - 3600, 'k': 'g1|1|pts', 'v': v}, {'t': lock - 600, 'k': 'g1|1|pts', 'v': None},
               {'t': lock - 3600, 'k': 'g1|2|pts', 'v': v}, {'t': lock - 600, 'k': 'g1|2|pts', 'v': None}, {'t': lock - 300, 'k': 'g1|2|pts', 'v': v},
               {'t': lock - 3600, 'k': 'g1|3|pts', 'v': v}, {'t': lock + 300, 'k': 'g1|3|pts', 'v': None}]
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price',
                'book', 'held', 'flip', 'y', 'res', 'units']
        row = lambda pid: ['g1', pid, 'X', 'BOS', 'pts', 'c', 10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', None, 0, 8.0, 'W', 0.909]
        days = {'2027-01-05': {'cols': cols, 'games': {'g1': ['A @ B', tip]}, 'rows': [row(1), row(2), row(3)]}}
        base = P.snap_read
        P.snap_read = lambda day, name: '\n'.join(json.dumps(e) for e in log) if day == '2027-01-05' else ''
        try:
            out = P.add_lock(days)['2027-01-05']
        finally:
            P.snap_read = base
        locked = sorted(r[1] for r in out['rows'] if r[5] == P.CLOCK)
        self.assertEqual(locked, [2, 3])                      # 1 pulled before the lock; 2 came back before it; 3 left only after it
        self.assertEqual(out['pulled'], [['g1', 1, 'pts']])

    def test_stale_feed_quotes_are_not_a_price(self):
        import pricing as PX
        now = 1_800_000_000
        ok = {'espn': {'ok': now - 60}, 'actionprops': {'ok': now - PX.STALE_SRC_S - 60}}
        self.assertTrue(PX.src_stale('Fanatics', ok, now))
        self.assertTrue(PX.src_stale('Caesars', ok, now))
        self.assertFalse(PX.src_stale('DraftKings', ok, now))
        self.assertFalse(PX.src_stale('Pinnacle', ok, now))            # no status for a feed is not stale
        e = {'books': [], 'shop': [['Fanatics', 1.5, '+120', '-150'], ['FanDuel', 1.5, '-105', '-115']]}
        self.assertEqual(LR.best_price(e, 1.5, 'O', {'src_ok': ok, 't': now}), (None, None))
        self.assertEqual(LR.best_price(e, 1.5, 'O'), ('+120', 'Fanatics'))   # no board status: unchanged
        ok['actionprops']['ok'] = now - 60
        self.assertEqual(LR.best_price(e, 1.5, 'O', {'src_ok': ok, 't': now}), ('+120', 'Fanatics'))

    def test_lock_drops_a_price_whose_feed_was_stale(self):
        import json
        tip = 1_800_000_000
        lock = tip - P.LOCK_MIN * 60
        v = lambda bk: [10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', bk, 'books']
        log = [{'t': lock - 3600, 'k': 'g1|1|pts', 'v': v('Fanatics')}, {'t': lock - 3600, 'k': 'g1|2|pts', 'v': v('DraftKings')}]
        polls = [{'t': lock - 3600, 'src': 'actionprops', 'ok': True}, {'t': lock - 1200, 'src': 'actionprops', 'ok': False},
                 {'t': lock - 600, 'src': 'espn', 'ok': True}]
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price',
                'book', 'held', 'flip', 'y', 'res', 'units']
        row = lambda pid: ['g1', pid, 'X', 'BOS', 'pts', 'c', 10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', None, 0, 8.0, 'W', 0.909]
        days = {'2027-01-05': {'cols': cols, 'games': {'g1': ['A @ B', tip]}, 'rows': [row(1), row(2)]}}
        files = {'leans.jsonl': log, 'polls.jsonl': polls}
        base = P.snap_read
        P.snap_read = lambda day, name: '\n'.join(json.dumps(e) for e in files.get(name, [])) if day == '2027-01-05' else ''
        try:
            out = P.add_lock(days)['2027-01-05']
        finally:
            P.snap_read = base
        k = {r[1]: r for r in out['rows'] if r[5] == P.CLOCK}
        self.assertEqual((k[1][15], k[1][16], k[1][21]), (None, None, None))   # Fanatics: its feed last answered an hour before the lock
        self.assertEqual((k[2][15], k[2][16]), ('-110', 'DraftKings'))
        self.assertEqual(k[1][20], 'W')                                     # still graded, just unpriced

    def test_lock_reads_the_hold_and_spread_at_the_lock(self):
        import json
        tip = 1_800_000_000
        lock = tip - P.LOCK_MIN * 60
        v = lambda held: [10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', 'books'] + ([held] if held != 'old' else [])
        log = [{'t': lock - 7200, 'k': 'g1|1|pts', 'v': v('team')}, {'t': lock - 600, 'k': 'g1|1|pts', 'v': v(None)},     # cleared before the lock
               {'t': lock - 7200, 'k': 'g1|2|pts', 'v': v(None)}, {'t': lock - 600, 'k': 'g1|2|pts', 'v': v('returning')},
               {'t': lock - 7200, 'k': 'g1|3|pts', 'v': v('old')}]                                                     # a 12-field row from before the change
        espn = [{'t': lock - 7200, 'k': 'g1|100|game', 'v': ['-3.5', '-110', '-110', '-160', '+140', '220.5', '-110', '-110']},
                {'t': lock - 300, 'k': 'g1|100|game', 'v': ['-5', '-110', '-110', '-200', '+170', '221', '-110', '-110']},
                {'t': lock + 300, 'k': 'g1|100|game', 'v': ['-7', '-110', '-110', '-260', '+215', '221', '-110', '-110']}]   # after the lock: not used
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price',
                'book', 'held', 'flip', 'y', 'res', 'units']
        row = lambda pid: ['g1', pid, 'X', 'BOS', 'pts', 'c', 10.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', 'team', 0, 8.0, 'W', 0.909]
        days = {'2027-01-05': {'cols': cols, 'games': {'g1': ['A @ B', tip]}, 'rows': [row(1), row(2), row(3)]}}
        files = {'leans.jsonl': log, 'espn.jsonl': espn}
        base = P.snap_read
        P.snap_read = lambda day, name: '\n'.join(json.dumps(e) for e in files.get(name, [])) if day == '2027-01-05' else ''
        try:
            out = P.add_lock(days)['2027-01-05']
            sp = G.load_lock_spreads(days)
        finally:
            P.snap_read = base
        k = {r[1]: r[17] for r in out['rows'] if r[5] == P.CLOCK}
        self.assertEqual(k, {1: None, 2: 'returning', 3: 'team'})     # 3 keeps the first-seen hold: no per-poll status was logged then
        self.assertEqual(sp, {'g1': -5.0})

    def test_counted_and_context_checks(self):
        self.assertEqual(P.COUNTED, ('market', 'matchup', 'minutes', 'form', 'impact'))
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

    def test_symmetric_grade_v3(self):
        # Symmetric Over A+: rank 28 (+2), L4 Over (+3), +5 min (+2), form 0.8 (+1), ctx 0, gi +1 = +9 -> A+
        self.assertEqual(G.points(28, 0.68, 5.5, 0.8, 0, -2.0, 1), (2, 3, 2, 1, 0, 1, 9))
        self.assertEqual(G.points(28, 0.68, 5.5, 0.8, 0, -2.0), (2, 3, 2, 1, 0, 0, 8))
        self.assertEqual(G.grade_of(8), 'A+')
        # Symmetric Under A+: rank 3 (-2), L4 Under (-3), -5 min (-2), form 0.2 (-1), fav -6.5 (-1), gi -2 = -11 -> A+
        self.assertEqual(G.points(3, 0.32, -5.5, 0.2, 0, -6.5, -2), (-2, -3, -2, -1, -1, -2, -11))
        self.assertEqual(G.grade_of(-11), 'A+')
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
        ev = {'total': 6, 'over_side': True, 'gr': 'A', 'ms': 'O', 'kf': 3, 'lv': 4, 'tier': 'strong', 'rank': 24}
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
        edge_gate = ('t', None, None, 5, None, 0, 0, 0.02, None, G.WIDE, 0)
        odds_gate = ('t', 'pts', None, 0, None, 0, 0, None, None, G.EVEN, 0)
        no_price_gate = ('t', 'pts', 'o', 5, None, 0, 0, None, None, None, 0)
        self.assertEqual(G.preset_fail(edge_gate, unpriced), 'no stored price, so no edge or odds')
        self.assertEqual(G.preset_fail(odds_gate, unpriced), 'no stored price, so no edge or odds')
        self.assertIsNone(G.preset_fail(no_price_gate, unpriced))    # no edge or odds gate: a price is not needed
        self.assertIsNone(G.preset_fail(edge_gate, sm['o']))

    def test_preset_soft_matchup_is_the_boards_filter(self):
        ev = {'total': -6, 'over_side': False, 'gr': 'A', 'ms': 'U', 'kf': 2, 'lv': 3, 'tier': 'lean', 'rank': 8}
        row = {'p_mkt': 0.62, 'p': 0.40, 'stat': '3pm', 'price': '-190'}
        sm = G.side_metrics(row, ev)
        self.assertTrue(sm['u']['soft'])                       # rank 10 or better is soft for an Under
        self.assertFalse(sm['o']['soft'])
        self.assertIsNone(G.preset_fail(SOFT_NOPRICE, sm['u']))
        hard = G.side_metrics(row, dict(ev, rank=15))['u']
        self.assertEqual(G.preset_fail(SOFT_NOPRICE, hard), 'matchup not soft')
        self.assertFalse(G.side_metrics(row, dict(ev, rank=None))['u']['soft'])
        self.assertTrue(G.side_metrics(row, dict(ev, rank=21))['o']['soft'])    # rank 21+ is soft for an Over

    def test_preset_forward_dates(self):
        self.assertEqual(G.preset_fwd('pra_3ag_even'), G.MPRESET_FWD)
        self.assertEqual(G.preset_fwd('pts_am_soft_even'), '2027-01-02')
        self.assertEqual(G.preset_fwd('reb_un_am_strong'), '2026-12-17')
        self.assertEqual(G.preset_fwd('_mkt65'), '2027-01-02')
        self.assertEqual(G.preset_fwd('ctx_un_am_l1'), '2027-01-02')
        self.assertEqual(G.preset_fwd('ra_a_pace'), '2027-01-02')
        self.assertEqual([d[0] for d in G.PRESET_DEFS], ['all_ap_un_val', 'ctx_un_am_l1', 'pts_am_soft_even', 'pts_am_lean_even', 'reb_un_am_strong', 'pra_un_am_lean', 'pra_3ag_even', 'ra_un_am_strong', 'ra_a_pace'])

    def _sm(self, **kw):
        sm = {'stat': 'ra', 'side': 'u', 'gr_pts': 5, 'sig_on': True, 'tier': 'lean', 'kf': 2, 'lv': 1, 'edge': 0.03, 'am': -110.0, 'priced': True,
              'soft': False, 'moved': 0, 'pace_l10': 5}
        sm.update(kw)
        return sm

    def test_preset_fail_sim_l1_only(self):
        d = G.PDEF['ctx_un_am_l1']
        self.assertEqual(d[6], -1)
        self.assertIsNone(G.preset_fail(d, self._sm(lv=1)))
        self.assertEqual(G.preset_fail(d, self._sm(lv=2)), 'Props Sim above L1')
        self.assertEqual(G.preset_fail(d, self._sm(lv=4)), 'Props Sim above L1')
        self.assertEqual(G.preset_fail(d, self._sm(lv=1, sig_on=False)), 'signals below Lean')
        self.assertEqual(G.preset_fail(('t', None, None, 0, None, 0, -1, None, None, None, 0, 0, 0), self._sm(lv=1, sig_on=False)), 'Props Sim above L1')
        self.assertEqual(G.preset_fail(('t', None, None, 0, None, 0, 2, None, None, None, 0, 0, 0), self._sm(lv=1)), 'Props Sim fell below L2')   # lvl > 0 keeps >=

    def test_preset_fail_l10_pace_top_n_aligned(self):
        d = G.PDEF['ra_a_pace']
        self.assertEqual(d[-1], 10)
        self.assertEqual(G.preset_fail(d, self._sm(pace_l10=10)), 'grade fell below A')
        d = (*d[:3], 5, *d[4:])
        self.assertIsNone(G.preset_fail(d, self._sm(side='u', pace_l10=10)))        # Under: slowest 10 (rank <= 10)
        self.assertIsNone(G.preset_fail(d, self._sm(side='u', pace_l10=1)))
        self.assertEqual(G.preset_fail(d, self._sm(side='u', pace_l10=11)), 'L10 pace outside top 10')
        self.assertEqual(G.preset_fail(d, self._sm(side='u', pace_l10=None)), 'L10 pace outside top 10')
        over = ('t', 'ra', None, 0, None, 0, 0, None, None, None, 0, 0, 10)
        self.assertIsNone(G.preset_fail(over, self._sm(side='o', pace_l10=21)))     # Over: fastest 10 (rank >= 21)
        self.assertIsNone(G.preset_fail(over, self._sm(side='o', pace_l10=30)))
        self.assertEqual(G.preset_fail(over, self._sm(side='o', pace_l10=20)), 'L10 pace outside top 10')
        self.assertEqual(G.preset_fail(over, self._sm(side='o', pace_l10=None)), 'L10 pace outside top 10')
        self.assertEqual(G.preset_fail(over, self._sm(side='o')), 'L10 pace outside top 10')   # rank 5 is the wrong end for an Over

    def test_pit_opp_ranks_lookup_and_latest_fallback(self):
        mk = ['pace', 'defrtg', 'ast', 'paint', 'tpa', 'fta']
        doc = {'through': '2026-12-10', 'metrics': mk,
               'days': {'2026-12-05': {'all': {'IND': [1, 2, 3, 4, 5, 6]}, 'L10': {'IND': [7, 8, 9, 10, 11, 12]}}},
               'latest': {'all': {'IND': [30, 29, 28, 27, 26, 25]}, 'L10': {'IND': [21, 22, 23, 24, 25, 26]}}}
        r = G.pit_opp_ranks(doc, '2026-12-05', 'IND')
        self.assertEqual(r['L10']['pace'], 7)
        self.assertEqual(r['all']['fta'], 6)
        self.assertEqual(G.pit_opp_ranks(doc, '2026-12-11', 'IND')['L10']['pace'], 21)      # after 'through': the latest snapshot
        self.assertEqual(G.pit_opp_ranks(doc, '2026-12-08', 'IND'), {})                      # inside the season but unranked that day: no fallback
        self.assertEqual(G.pit_opp_ranks(doc, '2026-12-05', 'BOS'), {})
        self.assertEqual(G.pit_opp_ranks(doc, '2026-12-05', None), {})
        self.assertEqual(G.pit_opp_ranks(None, '2026-12-05', 'IND'), {})
        sm = G.side_metrics({'p_mkt': 0.5, 'p': 0.6, 'stat': 'ra', 'price': '-110'}, {'total': 5, 'over_side': True, 'gr': 'A-', 'ms': 'O', 'kf': 2, 'lv': 1, 'tier': 'lean', 'rank': 15, 'opp': 'IND'}, '2026-12-05', pit_doc=doc)
        self.assertEqual(sm['o']['pace_l10'], 7)

    def test_team_ranks_pit_zero_lookahead(self):
        import build_team_ranks as TR
        self.assertEqual((TR.MIN_PIT_GAMES, TR.MIN_PIT_TEAMS), (5, 20))
        teams = [f'T{i:02d}' for i in range(24)]
        gm = lambda v: {m: v for m, _, _ in TR.METRICS}
        # 6 games each on 2026-12-01..06; team i has pace i in every game, except a 7th game on 12-07 with a wild value
        games = {t: [(f'2026-12-0{d}', gm(float(i))) for d in range(1, 7)] + [('2026-12-07', gm(1000.0 - 40 * i))] for i, t in enumerate(teams)}
        before = TR.pit_for_day(games, '2026-12-07')
        self.assertEqual(set(before), {'all', 'L5', 'L10', 'L15'})
        self.assertEqual(before['all']['T00'][0], 1)
        self.assertEqual(before['all']['T23'][0], 30)                   # 24 teams: ranks spread onto 1..30
        # the day's own game is never read: a game ON day_s does not move the ranks before it
        same = TR.pit_for_day({t: gl[:-1] for t, gl in games.items()}, '2026-12-07')
        self.assertEqual(before, same)
        # after the 7th game the wild value flips the order, proving it is read only strictly after
        after = TR.pit_for_day(games, '2026-12-08')
        self.assertEqual((after['L5']['T23'][0], after['L5']['T00'][0]), (1, 30))
        # min_games: day with only 5 prior games qualifies (>= 5); 4 prior does not
        self.assertTrue(TR.pit_for_day(games, '2026-12-06'))
        self.assertEqual(TR.pit_for_day(games, '2026-12-05'), {})
        # min_teams: 19 eligible teams is not enough
        self.assertEqual(TR.pit_for_day({t: games[t] for t in teams[:19]}, '2026-12-07'), {})
        self.assertTrue(TR.pit_for_day({t: games[t] for t in teams[:20]}, '2026-12-07'))

    def test_side_metrics_excludes_polymarket_and_scores_line_move(self):
        ev = {'total': 4, 'over_side': True, 'gr': 'B+', 'ms': 'O', 'kf': 2, 'lv': 3, 'tier': 'lean', 'rank': 15}
        pm_row = {'p_mkt': 0.50, 'p': 0.62, 'stat': 'pts', 'line': 24.5, 'price': '+115', 'book': 'Polymarket'}
        sm_pm = G.side_metrics(pm_row, ev, '2026-11-10', first_line=25.5)['o']
        self.assertFalse(sm_pm['priced'])
        self.assertIsNone(sm_pm['edge'])
        self.assertIsNone(sm_pm['am'])
        self.assertEqual(G.preset_fail(LINE_VAL, sm_pm), 'no stored price, so no edge or odds')

        dk_row = {'p_mkt': 0.50, 'p': 0.62, 'stat': 'pts', 'line': 24.5, 'price': '-105', 'book': 'DraftKings'}
        # Line fell 25.5 -> 24.5: moved toward Over (+1) -> passes line_val_bp
        sm_with = G.side_metrics(dk_row, ev, '2026-11-10', first_line=25.5)['o']
        self.assertEqual(sm_with['moved'], 1)
        self.assertIsNone(G.preset_fail(LINE_VAL, sm_with))
        # Flat line (24.5 -> 24.5) or adverse move (23.5 -> 24.5) fails line_val_bp
        sm_flat = G.side_metrics(dk_row, ev, '2026-11-10', first_line=24.5)['o']
        sm_against = G.side_metrics(dk_row, ev, '2026-11-10', first_line=23.5)['o']
        self.assertEqual(G.preset_fail(LINE_VAL, sm_flat), 'line did not move toward this side')
        self.assertEqual(G.preset_fail(LINE_VAL, sm_against), 'line did not move toward this side')

    def test_hybrid_lock_waits_for_both_starting_fives_up_to_t10_floor(self):
        import json
        tip = 1_800_000_000
        t15, t12, t10 = tip - 15 * 60, tip - 12 * 60, tip - 10 * 60
        v = lambda line, st: [line, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, st, '-110', 'DraftKings', 'books', None]
        # g1: both teams confirmed before T-15 -> locks at T-15 (line 10.5), ignores T-12 move to 11.5
        # g2: home unconfirmed at T-15, confirms at T-12 -> locks at T-12 (line 21.5), ignores T-8 move to 22.5
        # g3: home never confirms before T-10 -> locks at T-10 floor (line 31.5), ignores T-7 move to 32.5
        log = [
            {'t': t15 - 60, 'k': 'g1|1|pts', 'v': v(10.5, 1)}, {'t': t15 - 60, 'k': 'g1|2|pts', 'v': v(10.5, 1)},
            {'t': t12,      'k': 'g1|1|pts', 'v': v(11.5, 1)},
            {'t': t15 - 60, 'k': 'g2|3|pts', 'v': v(20.5, 1)}, {'t': t15 - 60, 'k': 'g2|4|pts', 'v': v(20.5, None)},
            {'t': t12,      'k': 'g2|3|pts', 'v': v(21.5, 1)}, {'t': t12,      'k': 'g2|4|pts', 'v': v(21.5, 1)},
            {'t': tip - 480,'k': 'g2|3|pts', 'v': v(22.5, 1)},
            {'t': t15 - 60, 'k': 'g3|5|pts', 'v': v(30.5, 1)}, {'t': t15 - 60, 'k': 'g3|6|pts', 'v': v(30.5, None)},
            {'t': t10 - 30, 'k': 'g3|5|pts', 'v': v(31.5, 1)},
            {'t': tip - 420,'k': 'g3|5|pts', 'v': v(32.5, 1)}, {'t': tip - 420,'k': 'g3|6|pts', 'v': v(32.5, 1)},
        ]
        cols = ['game', 'pid', 'player', 'team', 'stat', 'clock', 'line', 'mu', 'sd', 'p', 'side', 'p_blend', 'p_mkt', 'min', 'starter', 'price',
                'book', 'held', 'flip', 'y', 'res', 'units']
        row = lambda g, pid, tm: [g, pid, 'X', tm, 'pts', 'c', 99.5, 9.0, 3.0, 0.4, 'U', 0.45, 0.5, 28.0, 1, '-110', 'DraftKings', None, 0, 8.0, 'W', 0.909]
        days = {'2027-01-05': {
            'cols': cols,
            'games': {'g1': ['A @ B', tip], 'g2': ['C @ D', tip], 'g3': ['E @ F', tip]},
            'rows': [row('g1', 1, 'A'), row('g1', 2, 'B'), row('g2', 3, 'C'), row('g2', 4, 'D'), row('g3', 5, 'E'), row('g3', 6, 'F')],
        }}
        base = P.snap_read
        P.snap_read = lambda day, name: '\n'.join(json.dumps(e) for e in log) if (day == '2027-01-05' and name == 'leans.jsonl') else ''
        try:
            out = P.add_lock(days)['2027-01-05']
        finally:
            P.snap_read = base
        locked_line = {r[1]: r[6] for r in out['rows'] if r[5] == P.CLOCK}
        self.assertEqual(locked_line[1], 10.5)
        self.assertEqual(locked_line[3], 21.5)
        self.assertEqual(locked_line[5], 31.5)

    def test_board_lock_freezes_game_spread_starters_and_src_ok_under_hybrid_rule(self):
        import json, tempfile
        import board_lock as BL
        tip = 1_800_000_000
        with tempfile.TemporaryDirectory() as tmp:
            bp = os.path.join(tmp, 'board.json')
            mk = lambda t, sp, st_b, line, ok_t: {
                't': t,
                'src_ok': {'actionprops': {'ok': ok_t}},
                'games': [{'id': 'g1', 'tip': tip, 'away': 'A', 'home': 'B', 'spread': sp, 'total': 225.5}],
                'starters': {'A': [1, 2, 3, 4, 5], **({'B': [6, 7, 8, 9, 10]} if st_b else {})},
                'props': [{'g': 'g1', 'p': 1, 's': 'pts', 'books': [['DraftKings', line, '-110', '-110']]}],
                'players': {'1': ['P1', 'A', None, 'S']},
                'outs': [[99, 'A', 'Out']],
            }
            # 1) Pre-T15 poll with only team A confirmed
            json.dump(mk(tip - 960, -4.5, False, 20.5, tip - 970), open(bp, 'w'))
            self.assertEqual(BL.apply(tmp, bp, tip - 960), {})
            # 2) At T-14m, team B still unconfirmed -> waits (not locked yet!)
            json.dump(mk(tip - 840, -5.0, False, 21.5, tip - 850), open(bp, 'w'))
            self.assertEqual(BL.apply(tmp, bp, tip - 840), {})
            # 3) At T-12m, team B confirms -> locks immediately at T-12m!
            json.dump(mk(tip - 720, -5.5, True, 22.5, tip - 730), open(bp, 'w'))
            fz = BL.apply(tmp, bp, tip - 720)
            self.assertIn('g1', fz)
            # 4) At T-5m, spread moves to -8.0, starters change, props move to 25.5, src_ok moves -> all stay frozen at T-12m!
            b_late = mk(tip - 300, -8.0, True, 25.5, tip - 310)
            b_late['starters']['B'] = [6, 7, 8, 9, 99]
            json.dump(b_late, open(bp, 'w'))
            BL.apply(tmp, bp, tip - 300)
            out = json.load(open(bp))
            self.assertEqual(out['games'][0]['spread'], -5.5)
            self.assertEqual(out['starters']['B'], [6, 7, 8, 9, 10])
            self.assertEqual(out['props'][0]['books'][0][1], 22.5)
            self.assertEqual(out['locks']['g1']['t'], tip - 720)
            self.assertEqual(out['locks']['g1']['src_ok']['actionprops']['ok'], tip - 730)


if __name__ == '__main__':
    unittest.main()

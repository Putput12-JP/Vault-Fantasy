"""nba-7preset: the preset evaluation on the board's own code (nba/scripts/prop_rules.py -> build_prop_grades.preset_fail), the one-place caps
(nba/scripts/preset7_config.py vs sharp-money/v2/gates.js), and the Polymarket bot taking only the official Plays set.
    python3 -m unittest tests.test_nba_7preset
The gates side (forward-only, caps, history) is tests/v2_7preset.test.mjs."""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
import prop_rules as R          # noqa: E402
import build_prop_grades as GR  # noqa: E402
import build_prop_signals as S  # noqa: E402
import preset7_config as P7     # noqa: E402

from scripts.polymarket_bot import config as C, engine, feed, play_set, preset7 as BP7  # noqa: E402

TIP = 1795600000
PIT = {'metrics': ['pace', 'defrtg', 'ast', 'paint', 'tpa', 'fta'], 'through': '0000-00-00', 'days': {},
       'latest': {'L10': {'DET': [3, 1, 1, 1, 1, 1], 'BOS': [25, 1, 1, 1, 1, 1]}, 'all': {}}}


def ev(total=5, tier='lean', lv=1, kf=3, rank=None, ms=None):
    over = total > 0
    return {'gr': GR.grade_of(total), 'over_side': over, 'total': total, 'ms': ms or ('O' if over else 'U'), 'kf': kf, 'ka': 0, 'lv': lv, 'tier': tier, 'rank': rank, 'opp': 'DET'}


def lean(stat, line=10.5, p=0.60, p_mkt=0.58, price='-110', book='DraftKings'):
    k = 'g1|1|' + stat
    return k, [line, 20, 5, p, 'O' if p > .5 else 'U', None, p_mkt, 30.0, 1, price, book, 'books'], \
        {'game': 'g1', 'tip': TIP, 'matchup': 'DET @ BOS', 'pid': 1, 'player': 'X', 'team': 'BOS', 'stat': stat, 'kind': 'lean'}


def sides(stat, e, first_line=None, pit=None, **kw):
    k, v, m = lean(stat, **kw)
    with mock.patch.object(GR, 'grade_eval', return_value=e):
        return R.preset_sides(k, v, m, None, {}, first_line, pit)


class NewPresets(unittest.TestCase):
    """reb_un_bench, ra_bp_ast_l3 and pr_un_3ag (docs/nba-new-presets-prereg.md): their own record, never the nba-7preset rule."""
    USE = {'o': 0.4, 'u': 0.6, 'mpg': 24.0, 'st10': 0.5}

    def sm(self, stat, p_mkt=0.40, rank=10, use=None, total=1, p=0.55, kf=1, ast_all=None, price='-110', **kw):
        row = {'stat': stat, 'line': 4.5, 'p': p, 'p_mkt': p_mkt, 'price': price, 'book': 'DraftKings'}
        e = dict(ev(total, None, kf=kf, rank=rank), ms='O' if p > 0.5 else 'U', use={**self.USE, **(use or {})})
        if ast_all is not None:
            e['ast_all'] = ast_all
        return GR.side_metrics(row, e)['u']

    def why(self, i, stat, **kw):
        return GR.preset_fail(GR.NEW_PRESET_DEFS[i], self.sm(stat, **kw))

    def test_bench_rebounds(self):
        self.assertIsNone(self.why(0, 'reb'))
        self.assertIsNone(self.why(0, 'reb', p_mkt=0.45))
        self.assertEqual(self.why(0, 'reb', p_mkt=0.46), 'market chance below 55%')
        self.assertIn('price too steep', self.why(0, 'reb', p_mkt=0.31))
        self.assertEqual(self.why(0, 'reb', use={'u': 0.59}), 'season hit rate below 60%')
        self.assertEqual(self.why(0, 'reb', use={'st10': 0.6}), 'started more than 5 of his last 10')
        self.assertEqual(self.why(0, 'reb', rank=11), 'matchup not soft')
        self.assertEqual(self.why(0, 'ra'), 'other stat')
        for k in ('u', 'st10'):
            self.assertIsNotNone(self.why(0, 'reb', use={k: None}))                  # a missing number fails

    def test_ra_ast_allowed_sim_l3_either_side(self):
        def why(side, **kw):
            e = dict(ev(kw.pop('total'), None, lv=kw.pop('lv', 3)), ms=side.upper(), use=self.USE, ast_all=kw.pop('ast_all'))
            row = {'stat': 'ra', 'line': 4.5, 'p': 0.55 if side == 'o' else 0.45, 'p_mkt': 0.5, 'price': kw.pop('price', '-110'), 'book': 'DraftKings'}
            return GR.preset_fail(GR.NEW_PRESET_DEFS[1], GR.side_metrics(row, e)[side])
        self.assertIsNone(why('u', total=-4, ast_all=6))
        self.assertIsNone(why('o', total=4, ast_all=25))                             # an Over needs the 6 that allow the most
        self.assertEqual(why('o', total=4, ast_all=24), 'opp assists allowed outside top 6')
        self.assertEqual(why('u', total=-4, ast_all=7), 'opp assists allowed outside top 6')
        self.assertEqual(why('u', total=-4, ast_all=None), 'opp assists allowed outside top 6')
        self.assertEqual(why('u', total=-3, ast_all=6), 'grade fell below B+')
        self.assertEqual(why('u', total=-4, ast_all=6, lv=2), 'Props Sim fell below L3')
        self.assertIn('price outside', why('u', total=-4, ast_all=6, price='-130'))

    def test_pr_under_3ag(self):
        self.assertIsNone(self.why(2, 'pr', total=-1, p=0.45, kf=3))
        self.assertEqual(self.why(2, 'pr', total=-1, p=0.45, kf=2), 'fewer than 3 signals agree')
        self.assertEqual(self.why(2, 'pr', total=-1, p=0.55, kf=3), 'fewer than 3 signals agree')
        self.assertIn('price outside', self.why(2, 'pr', total=-1, p=0.45, kf=3, price='+120'))

    def test_never_in_the_7_preset_rule(self):
        suite = {d[0] for d in GR.PRESET_DEFS}
        self.assertEqual(len(suite), 9)
        self.assertFalse(suite & set(GR.NEW_IDS))
        got = sides('reb', dict(ev(1, None, rank=3), use=self.USE), p=0.55, p_mkt=0.40)      # meets reb_un_bench and none of the 9
        self.assertEqual(got, {})
        row = {'stat': 'reb', 'line': 4.5, 'p': 0.55, 'p_mkt': 0.40, 'price': '-110', 'book': 'DraftKings'}
        e = dict(ev(1, None, rank=3), use=self.USE)
        ids = {m['side']: m['ids'] for m in GR.preset_matches(row, e, '2026-12-23', defs=GR.ALL_PRESET_DEFS)}
        self.assertEqual(ids['u'], ['reb_un_bench'])
        for pid in ('reb_un_bench', 'pr_un_3ag'):
            self.assertEqual(GR.preset_fwd(pid), '2026-12-23')
        self.assertEqual(GR.preset_fwd('ra_bp_ast_l3'), '2027-01-02')

    def test_prior_use_counts_only_this_season_and_no_ties(self):
        def g(reb, season=2027, start=0, mins=20.0):
            z = [0] * 22
            z[1], z[5], z[7], z[21] = season, mins, reb, start
            return z
        u = GR.prior_use([g(3), g(4), g(5), g(3), g(6)] + [g(1, 2026, 1)] * 5, 'reb', 4, 2027)
        self.assertEqual((u['u'], u['o'], u['mpg'], u['st10']), (0.4, 0.4, 20.0, 0.5))        # the 4 is a tie: a hit for neither side
        u = GR.prior_use([g(3)] * 4, 'reb', 4.5, 2027)
        self.assertEqual((u['u'], u['mpg'], u['st10']), (None, None, None))


class EachPreset(unittest.TestCase):
    def test_ctx_un_am_l1(self):
        u = dict(p=0.40, p_mkt=0.42)
        self.assertIn('ctx_un_am_l1', sides('ast', ev(-5, 'lean', lv=1), **u)['u']['ids'])
        self.assertNotIn('o', sides('ast', ev(5, 'lean', lv=1)))                      # Unders only
        self.assertNotIn('u', sides('ast', ev(-5, 'lean', lv=2), **u))                # Props Sim above L1
        self.assertNotIn('u', sides('ast', ev(-5, 'lean', lv=1), price='-200', **u))  # price outside -160..+115

    def test_pts_am_lean_even(self):
        self.assertIn('pts_am_lean_even', sides('pts', ev(5, 'lean', lv=2))['o']['ids'])
        self.assertNotIn('pts_am_lean_even', (sides('reb', ev(5, 'lean', lv=2)).get('o') or {}).get('ids', []))   # other stat
        self.assertNotIn('pts_am_lean_even', (sides('pts', ev(5, 'lean', lv=2), price='-140').get('o') or {}).get('ids', []))   # outside -125..+125

    def test_reb_un_am_strong(self):
        self.assertIn('reb_un_am_strong', sides('reb', ev(-5, 'strong', lv=2), p=0.40, p_mkt=0.42)['u']['ids'])
        self.assertNotIn('u', sides('reb', ev(-5, 'lean', lv=2), p=0.40, p_mkt=0.42))
        self.assertNotIn('reb_un_am_strong', (sides('reb', ev(5, 'strong', lv=2)).get('o') or {}).get('ids', []))   # over: the preset is under only

    def test_retired_presets_are_gone(self):
        ids = [d[0] for d in GR.PRESET_DEFS]
        self.assertNotIn('3pm_un_a_soft', ids)
        self.assertNotIn('line_val_bp', ids)
        self.assertFalse({'ctx_am_l1', 'ra_un_am_pace', 'ra_un_bp_ast'} & {GR.pre_id(d) for d in GR.ALL_PRESET_DEFS})

    def test_ra_un_am_strong(self):
        self.assertIn('ra_un_am_strong', sides('ra', ev(-5, 'strong', lv=2), p=0.40, p_mkt=0.42)['u']['ids'])
        self.assertNotIn('ra_un_am_strong', (sides('ra', ev(-5, 'lean', lv=2), p=0.40, p_mkt=0.42).get('u') or {}).get('ids', []))

    def test_all_ap_un_val_needs_a_plus_under(self):
        self.assertIn('all_ap_un_val', sides('ast', ev(-7, None, lv=2), p=0.40, p_mkt=0.42)['u']['ids'])
        self.assertNotIn('all_ap_un_val', (sides('ast', ev(-5, None, lv=2), p=0.40, p_mkt=0.42).get('u') or {}).get('ids', []))

    def test_pra_3ag_even(self):
        self.assertIn('pra_3ag_even', sides('pra', ev(2, None, lv=2, kf=3))['o']['ids'])
        self.assertNotIn('o', sides('pra', ev(2, None, lv=2, kf=2)))

    def test_ra_a_pace_uses_the_live_opponent_l10_pace_rank(self):
        e, u = ev(-6, None, lv=2), dict(p=0.40, p_mkt=0.42)
        self.assertIn('ra_a_pace', sides('ra', e, pit=PIT, **u)['u']['ids'])                           # DET L10 pace rank 3: top 10 of the slowest
        self.assertNotIn('u', sides('ra', ev(-5, None, lv=2), pit=PIT, **u))                           # A- is not enough
        slow = json.loads(json.dumps(PIT)); slow['latest']['L10']['DET'][0] = 20
        self.assertNotIn('u', sides('ra', e, pit=slow, **u))
        self.assertNotIn('u', sides('ra', e, pit=None, **u))                                           # no rank: no play
        self.assertNotIn('o', sides('ra', ev(6, None, lv=2), pit=PIT))                                 # a slow opponent never helps an Over
        fast = json.loads(json.dumps(PIT)); fast['latest']['L10']['DET'][0] = 21
        self.assertIn('ra_a_pace', sides('ra', ev(6, None, lv=2), pit=fast)['o']['ids'])

    def test_a_polymarket_price_never_meets_an_edge_or_odds_gate(self):
        self.assertNotIn('o', sides('pts', ev(5, 'lean', lv=1), book='Polymarket'))

    def test_a_held_lean_is_skipped(self):
        k, v, m = lean('pts'); m['held'] = 'injury'
        with mock.patch.object(GR, 'grade_eval', return_value=ev(5, 'lean')):
            self.assertEqual(R.preset_sides(k, v, m, None, {}, None, PIT), {})

    def test_matches_the_board_function_exactly(self):
        k, v, m = lean('pts')
        e = ev(5, 'lean', lv=1)
        row = {'game': 'g1', 'pid': 1, 'stat': 'pts', 'team': 'BOS', 'line': v[0], 'p': v[3], 'p_mkt': v[6], 'min': v[7], 'starter': 1, 'price': v[9], 'book': v[10]}
        want = {x['side']: x['ids'] for x in GR.preset_matches(row, e, '2026-12-19', 11.5, PIT) if x['ids']}
        with mock.patch.object(GR, 'grade_eval', return_value=e):
            got = {sd: d['ids'] for sd, d in R.preset_sides(k, v, m, None, {}, 11.5, PIT).items()}
        self.assertEqual(got, want)
        self.assertTrue(want)


class EvaluateIntegration(unittest.TestCase):
    def test_the_frozen_columns_do_not_move_and_index_10_carries_the_presets(self):
        from tests.test_nba_prop_rules import FakeLogs, lean as plain_lean
        rows, meta = plain_lean(stat='pra', line=30.5, p=0.62, p_mkt=0.56, mins=33.0)
        before = R.evaluate(rows, meta, {}, {}, FakeLogs())
        after = R.evaluate(rows, meta, {}, {}, FakeLogs(), first_lines={'g1|1|pra': 30.5}, pit_doc=PIT)
        self.assertEqual(set(before), set(after))
        for k in before:
            self.assertEqual(after[k][:10], before[k][:10])
        for k, r in after.items():
            if len(r) > 10:
                for sd, d in r[10].items():
                    self.assertIn(sd, ('o', 'u')); self.assertTrue(d['ids'])
                    self.assertTrue(set(d['ids']) <= {x[0] for x in GR.PRESET_DEFS})


class LivePitDoc(unittest.TestCase):
    def test_built_from_team_ranks_json(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump({'metrics': ['pace', 'defrtg'], 'teams': {'DET': {'L10': {'pace': [3, 99.0], 'defrtg': [8, 110.0]}}}}, open(os.path.join(d, 'team_ranks.json'), 'w'))
            with mock.patch.object(S, 'DATA', d):
                doc = R.live_pit_doc()
            self.assertEqual(GR.pit_opp_ranks(doc, '2099-01-01', 'DET')['L10']['pace'], 3)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(S, 'DATA', d):
            self.assertIsNone(R.live_pit_doc())

    def test_metrics_as_labelled_dicts(self):
        # the shape nba/data/team_ranks.json actually has; bare keys above are the old shape
        with tempfile.TemporaryDirectory() as d:
            json.dump({'metrics': [{'k': 'pace', 'l': 'Pace', 'h': 'x'}, {'k': 'defrtg', 'l': 'DefRtg', 'h': 'y'}],
                       'teams': {'DET': {'L10': {'pace': [3, 99.0], 'defrtg': [8, 110.0]}}}}, open(os.path.join(d, 'team_ranks.json'), 'w'))
            with mock.patch.object(S, 'DATA', d):
                doc = R.live_pit_doc()
            self.assertEqual(doc['metrics'], ['pace', 'defrtg'])
            self.assertEqual(GR.pit_opp_ranks(doc, '2099-01-01', 'DET')['L10']['pace'], 3)

    def test_the_committed_team_ranks_file(self):
        # the real file the recorder reads: must build a doc, never raise
        doc = R.live_pit_doc()
        self.assertIsNotNone(doc)
        self.assertTrue(all(isinstance(k, str) for k in doc['metrics']))
        self.assertTrue(doc['latest'].get('L10'))


class Caps(unittest.TestCase):
    def js_gates(self):
        src = open(os.path.join(ROOT, 'sharp-money', 'v2', 'gates.js')).read()
        g = lambda name: re.search(name + r':\s*(null|\d+(?:\.\d+)?)', src).group(1)
        return [None if x == 'null' else float(x) if '.' in x else int(x) for x in (g('PRESET7_NIGHTLY_CAP'), g('PRESET7_MAX_PER_PLAYER'), g('PRESET7_MAX_PRICE_P'))]

    def test_python_and_js_copies_match(self):
        self.assertEqual(self.js_gates(), [P7.PRESET7_NIGHTLY_CAP, P7.PRESET7_MAX_PER_PLAYER, P7.PRESET7_MAX_PRICE_P])

    def test_chosen_defaults(self):
        self.assertEqual([P7.PRESET7_NIGHTLY_CAP, P7.PRESET7_MAX_PER_PLAYER, P7.PRESET7_MAX_PRICE_P], [8, 1, 0.70])
        self.assertEqual(P7.PRESET7_RANK, ('preset_count', 'agree', 'grade_points', 'blended_edge', 'price', 'id'))

    def test_price_cap_boundary(self):
        am_p = lambda a: -a / (-a + 100)
        self.assertTrue(P7.price_ok(0.70))                       # exactly 0.70 passes (<=)
        self.assertTrue(P7.price_ok(round(am_p(-233), 4)))       # -233 = 0.6997
        self.assertFalse(P7.price_ok(round(am_p(-234), 4)))      # -234 = 0.7006
        self.assertFalse(P7.price_ok(0.7001))
        self.assertFalse(P7.price_ok(None))                      # no stored price, no play
        self.assertTrue(P7.price_ok(0.5))

    def test_rank_key_puts_agree_between_presets_and_grade(self):
        k = P7.rank_key
        self.assertLess(k(1, 4, 4, .01, .5, 'a'), k(1, 2, 7, .09, .5, 'b'))      # more agree beats better grade
        self.assertLess(k(2, 0, 4, 0, .5, 'a'), k(1, 4, 7, .09, .5, 'b'))        # more presets beats agree
        self.assertEqual(k(1, None, 5, .02, .5, 'a'), k(1, 0, 5, .02, .5, 'a'))  # missing agree = 0
        self.assertLess(k(1, 1, 5, .02, .5, 'a'), k(1, None, 5, .02, .5, 'a'))

    def test_the_bot_default_and_the_committed_config_match_the_page(self):
        cfg = C.load(os.path.join(ROOT, 'polymarket-bot', 'config.json'))
        self.assertEqual([cfg['preset7_caps']['nightly_cap'], cfg['preset7_caps']['max_per_player']], self.js_gates()[:2])
        self.assertNotIn('preset7_caps', json.load(open(os.path.join(ROOT, 'polymarket-bot', 'config.json'))))

    def test_prop_rules_reexports_the_module(self):
        self.assertIs(R.P7, P7)

    def test_apply_caps_ranking_and_per_player(self):
        k = P7.rank_key
        items = [{'id': 'single', 'night': 'n', 'pid': 1, 'start': 1, 'rank': k(1, 0, 7, .09, .52, 'single')},
                 {'id': 'multi2', 'night': 'n', 'pid': 2, 'start': 1, 'rank': k(2, 0, 5, .02, .52, 'multi2')},
                 {'id': 'multi2b', 'night': 'n', 'pid': 3, 'start': 1, 'rank': k(2, 0, 6, .01, .52, 'multi2b')},
                 {'id': 'multi3', 'night': 'n', 'pid': 4, 'start': 1, 'rank': k(3, 0, 5, 0, .52, 'multi3')},
                 {'id': 'dup', 'night': 'n', 'pid': 4, 'start': 1, 'rank': k(2, 0, 7, .1, .52, 'dup')}]
        self.assertEqual(set(P7.apply_caps(items, None, None)), {i['id'] for i in items})
        self.assertEqual(set(P7.apply_caps(items, 2, None)), {'multi3', 'dup'})
        self.assertEqual(set(P7.apply_caps(items, 3, 1)), {'multi3', 'multi2b', 'multi2'})
        self.assertEqual(P7.apply_caps(items, 0, None), [])
        # Agree outranks grade inside the same preset count
        ag = [{'id': 'g7', 'night': 'n', 'pid': 1, 'start': 1, 'rank': k(1, 1, 7, .09, .5, 'g7')}, {'id': 'a4', 'night': 'n', 'pid': 2, 'start': 1, 'rank': k(1, 4, 4, .0, .5, 'a4')}]
        self.assertEqual(P7.apply_caps(ag, 1, None), ['a4'])
        # chosen rule: 8 a night, 1 a player
        many = [{'id': f'p{i}', 'night': 'n', 'pid': i // 2, 'start': 1, 'rank': k(1, 0, 5, .01 * i, .5, f'p{i}')} for i in range(24)]
        kept = P7.apply_caps(many, P7.PRESET7_NIGHTLY_CAP, P7.PRESET7_MAX_PER_PLAYER)
        self.assertEqual(len(kept), 8); self.assertEqual(len({int(i[1:]) // 2 for i in kept}), 8)

    def test_a_later_tip_never_takes_an_earlier_tips_slot(self):
        k = P7.rank_key
        items = [{'id': 'late', 'night': 'n', 'pid': 1, 'start': 2, 'rank': k(3, 0, 7, .1, .5, 'late')}, {'id': 'early', 'night': 'n', 'pid': 2, 'start': 1, 'rank': k(1, 0, 5, 0, .5, 'early')}]
        self.assertEqual(P7.apply_caps(items, 1, None), ['early'])


def play(i, rule, mkt='pts', pid=None, status='open', start=2000000000, side='over', line=9.5, **kw):
    d = {'id': i, 'kind': 'prop', 'sport': 'nba', 'rule': rule, 'firstSeen': start - 700, 'status': status, 'start': start, 'first': {'price': {'p': 0.55}},
         'prop': {'pid': pid or 'nba:' + i, 'name': 'Jamal Murray', 'mkt': mkt, 'line': line, 'side': side}}
    d.update(kw)
    return d


def doc_of(*ps):
    return {'plays': {p['id']: p for p in ps}}


class BotFilter(unittest.TestCase):
    CFG = C.load(None)
    NOW = 1999990000

    def pick(self, doc, official=None, cfg=None):
        official = set(doc['plays']) if official is None else official
        return [(p['id'], t) for p, t in feed.open_plays(doc, cfg or self.CFG, self.NOW, official)]

    def test_active_rules_trade_and_retired_ones_do_not(self):
        d = doc_of(play('c', None), play('m', 'nba-m6-edge'), play('r', 'nba-reb-a', 'reb'), play('p', 'nba-7preset'),
                   play('a', 'nba-aplus', 'pra'), play('s', 'nba-ast-a', 'ast'), play('g', 'nba-sig5'))
        self.assertEqual(sorted(self.pick(d)), [('m', 'm6_edge'), ('p', 'preset7')])      # Rule C and Rebounds A retired 2026-12-19

    def test_only_the_official_set_trades(self):
        d = doc_of(play('c', None), play('m', 'nba-m6-edge'))
        self.assertEqual(self.pick(d, official={'m'}), [('m', 'm6_edge')])
        self.assertEqual(feed.open_plays(d, self.CFG, self.NOW, None), [])        # unknown set: nothing

    def test_retired_triggers_never_trade_even_if_a_config_enables_them(self):
        d = doc_of(play('c1', None, 'pts'), play('c2', None, 'reb'), play('r', 'nba-reb-a', 'reb'))
        cfg = copy.deepcopy(C.load(None))      # C.load(None) shares the nested trigger dicts with C.DEFAULTS: never mutate them in place
        for k in ('rule_c', 'reb_a'):
            cfg['triggers'][k]['enabled'] = True
        cfg['triggers']['rule_c']['markets'] = ['pts', 'reb']
        self.assertEqual(self.pick(d), [])
        self.assertEqual(self.pick(d, cfg=cfg), [])

    def test_one_order_per_prop_and_m6_edge_wins_over_7preset(self):
        d = doc_of(play('x1', 'nba-7preset', pid='nba:9', mkt='pts'), play('x2', 'nba-m6-edge', pid='nba:9', mkt='pts'), play('x3', None, pid='nba:9', mkt='pts'))
        self.assertEqual(self.pick(d), [('x2', 'm6_edge')])

    def test_a_capped_out_row_never_trades(self):
        for f in ('capOut', 'rebCapOut', 'm6CapOut', 'p7CapOut'):
            d = doc_of(play('c', None, **{f: True}), play('m', 'nba-m6-edge', **{f: True}), play('p', 'nba-7preset', **{f: True}), play('r', 'nba-reb-a', 'reb', **{f: True}))
            self.assertEqual(self.pick(d), [], f)

    def test_preset7_caps_are_mirrored_and_settled_plays_hold_slots(self):
        cfg = C.load(None); cfg['preset7_caps'] = {'nightly_cap': 2, 'max_per_player': 1}
        d = doc_of(play('done', 'nba-7preset', status='won', presetCount=1), play('a', 'nba-7preset', presetCount=3), play('b', 'nba-7preset', presetCount=2),
                   play('a2', 'nba-7preset', 'ast', pid='nba:a', presetCount=1))
        # earlier tip first: the settled play 'done' and the rest share a start, so rank decides: a (3), b (2) beat done (1); a2 is a's second prop
        self.assertEqual(sorted(self.pick(d, cfg=cfg)), [('a', 'preset7'), ('b', 'preset7')])
        self.assertEqual(sorted(i for i, _ in self.pick(d)), ['a', 'b'])            # default: 8 a night, 1 per player (a2 is a's second prop)
        over = doc_of(play('far', 'nba-7preset', presetCount=3, first={'price': {'p': 0.7006}}), play('edge', 'nba-7preset', presetCount=1, first={'price': {'p': 0.70}}))
        self.assertEqual(self.pick(over), [('edge', 'preset7')])                    # the -233 price cap, in the bot too

    def test_unsupported_market_is_skipped_with_a_reason_not_guessed(self):
        gw = mock.Mock()
        row = engine.decide(play('r', 'nba-reb-a', 'reb'), 'reb_a', self.CFG, {'rows': {}}, gw, 1999990000, 'dry', None)
        self.assertEqual((row['action'], row['why']), ('skip', 'no Polymarket market type for reb'))
        cfg = C.load(None); cfg['sports_market_types'] = {'reb': 'x'}
        self.assertNotIn('no Polymarket market type', engine.decide(play('r', 'nba-reb-a', 'reb'), 'reb_a', cfg, {'rows': {}}, mock.Mock(events=lambda: []), 1999990000, 'dry', None).get('why', ''))


class SafetyDefaults(unittest.TestCase):
    def test_dry_run_default_and_live_stays_off(self):
        cfg = json.load(open(os.path.join(ROOT, 'polymarket-bot', 'config.json')))
        self.assertIs(cfg['live_allowed'], False)
        self.assertIs(C.load(None)['live_allowed'], False)
        self.assertEqual(set(cfg['triggers']), {'rule_c', 'm6_edge', 'reb_a', 'preset7'})

    def test_run_is_dry_without_live_and_trades_nothing_when_the_set_is_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            plays = os.path.join(d, 'p.json'); json.dump(doc_of(play('c', None)), open(plays, 'w'))
            a = type('A', (), {'live': False, 'config': None, 'state': os.path.join(d, 's.json'), 'plays': plays})()
            with mock.patch('builtins.print'):
                self.assertEqual(engine.run(a, fetch=lambda u: self.fail('no network when nothing qualifies'), now=1999990000, official_fn=lambda doc: None), 0)
            led = json.load(open(a.state))
            self.assertEqual(led['last_mode'], 'dry'); self.assertEqual(led['rows'], {})

    def test_live_still_refused_with_config_off(self):
        a = type('A', (), {'live': True, 'config': os.path.join(ROOT, 'polymarket-bot', 'config.json'), 'state': '/tmp/x', 'plays': None})()
        with mock.patch('sys.stderr'):
            self.assertEqual(engine.run(a), 2)


class OfficialSetBridge(unittest.TestCase):
    """official_set.mjs is the page's own smPlaySet (heldBack minus capOut), run under node."""
    def test_retired_and_held_rows_are_out_and_a_failure_fails_closed(self):
        ok = {'id': 'ok', 'sport': 'nba', 'kind': 'prop', 'status': 'open', 'start': 2000000000, 'firstSeen': 1999999500, 'rule': 'nba-m6-edge', 'first': {'price': {'p': 0.52}}, 'prop': {'pid': 'n:1', 'mkt': 'pts', 'side': 'over', 'line': 9.5}}
        retired = dict(ok, id='ret', rule='nba-aplus')
        held = dict(ok, id='held', rule=None, first={'price': {'p': 0.52, 'kal': True}, 'refs': [{'n': 'Exchange', 'p': .56, 'edge': .07}, {'n': 'Pinnacle', 'p': .56, 'edge': .07}]}, prop=dict(ok['prop'], side='under'))
        ids = play_set.official_ids(doc_of(ok, retired, held))
        self.assertEqual(ids, {'ok'})
        self.assertIsNone(play_set.official_ids(doc_of(ok), node='/nonexistent/node'))
        self.assertIsNone(play_set.official_ids(doc_of(ok), run=lambda *a, **k: subprocess.CompletedProcess(a, 1, '', 'boom')))


if __name__ == '__main__':
    unittest.main()

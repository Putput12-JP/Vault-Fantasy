import json
import os
import tempfile
import unittest
from decimal import Decimal

from scripts.polymarket_bot import config as C, engine, feed, ledger as L, match, pricing, server

CFG = C.load(None)


def play(rule=None, mkt='pts', first=1796000000, status='open', start=2000000000, line=9.5, side='over', p=0.6, pid='p1'):
    return {'id': pid, 'kind': 'prop', 'sport': 'nba', 'rule': rule, 'firstSeen': first, 'status': status, 'start': start,
            'first': {'price': {'p': p}}, 'prop': {'name': 'Jamal Murray', 'mkt': mkt, 'line': line, 'side': side}}


class Preset7Rule(unittest.TestCase):
    def p7(self, pid, agree, pts, n=1, p=0.6, start=2000000000, name='A'):
        d = play('nba-7preset', pid=pid, p=p, start=start); d['presetCount'] = n; d['prop']['name'] = name; d['prop']['pid'] = 'pl-' + name
        d['first'].update(p7Agree=agree, p7Pts=pts, p7Edge=0.02); return d

    def test_top8_one_per_player_price_cap_and_agree_ranking(self):
        from scripts.polymarket_bot import preset7
        plays = [self.p7(f'x{i}', 0, 5, name=f'N{i // 2}') for i in range(24)]          # 12 players x 2 props
        got = preset7.keep_ids(plays, CFG['preset7_caps']['nightly_cap'], CFG['preset7_caps']['max_per_player'])
        self.assertEqual(len(got), 8)
        self.assertEqual(len({p['prop']['name'] for p in plays if p['id'] in got}) , 8)
        pair = [self.p7('lowagree', 1, 7), self.p7('hiagree', 4, 4)]
        self.assertEqual(preset7.keep_ids(pair, 1, None), {'hiagree'})                     # Agree before grade
        self.assertLess(preset7.rank_of(self.p7('a', 2, 5)), preset7.rank_of(self.p7('b', None, 5)))   # missing agree = 0
        edge = [self.p7('in', 0, 5, p=0.70), self.p7('out', 4, 7, n=3, p=0.7006), self.p7('none', 4, 7, n=3, p=None)]
        self.assertEqual(preset7.keep_ids(edge, 8, None), {'in'})                          # 0.70 passes, 0.7006 and no price do not


class Match(unittest.TestCase):
    def test_ladder(self):
        self.assertEqual(match.ladder_n(16.5, 'over'), (17, 'YES'))
        self.assertEqual(match.ladder_n(16.5, 'under'), (17, 'NO'))
        self.assertIsNone(match.ladder_n(16.0, 'over')[0])

    def test_names(self):
        self.assertEqual(match.norm_name('Jaren Jackson Jr.'), 'jaren jackson')
        self.assertEqual(match.norm_name('Nikola Jokić'), 'nikola jokic')
        self.assertEqual(match.norm_name('P.J. Washington'), match.norm_name('PJ Washington'))
        self.assertEqual(match.norm_name("D'Angelo Russell"), match.norm_name('DAngelo Russell'))

    def test_find_market(self):
        ms = [{'title': 'Jamal Murray 10+ points', 'sportsMarketType': 'basketball_player_points', 'status': 'MARKET_STATUS_OPEN'},
              {'title': 'Jamal Murray 15+ points', 'sportsMarketType': 'basketball_player_points'},
              {'title': 'Jamal Murray 10+ points + rebounds + assists',
               'sportsMarketType': 'basketball_player_points_rebounds_assists'}]
        self.assertEqual(len(match.find_market(ms, 'Jamal Murray', 'pts', 10)), 1)
        self.assertEqual(len(match.find_market(ms, 'Jamal Murray', 'pra', 10)), 1)
        self.assertEqual(len(match.find_market(ms, 'Jamal Murray', 'pra', 15)), 0)
        ast = [{'title': 'Josh Giddey 4+ assists', 'sportsMarketType': 'basketball_player_assists', 'status': 'MARKET_STATUS_OPEN'}]
        self.assertEqual(len(match.find_market(ast, 'Josh Giddey', 'ast', 4)), 1)


class Triggers(unittest.TestCase):
    def test_which_plays_trade(self):
        self.assertIsNone(feed.trigger_of(play(), CFG))                             # Rule C (an untagged gate play) is retired 2026-12-19: never trades
        self.assertIsNone(feed.trigger_of(play(first=1793000000), CFG))
        legacy = json.loads(json.dumps(CFG)); legacy['triggers']['rule_c']['enabled'] = True; legacy['triggers']['reb_a']['enabled'] = True
        self.assertIsNone(feed.trigger_of(play(), legacy))                          # an old config that still enables the retired keys does not trade them either
        self.assertIsNone(feed.trigger_of(play('nba-reb-a', 'reb'), legacy))
        for k in ('rule_c', 'reb_a'):
            self.assertIs(CFG['triggers'][k]['enabled'], False)                     # the keys stay (old configs load) but are off by default
        for retired, mkt in (('nba-aplus', 'pra'), ('nba-aplus', 'pts'), ('nba-ast-a', 'ast'), ('nba-sig5', 'pts')):
            self.assertIsNone(feed.trigger_of(play(retired, mkt), CFG), retired)       # retired 2026-12-08 / 2026-12-10
        self.assertEqual(feed.trigger_of(play('nba-m6-edge', 'ast'), CFG), 'm6_edge')
        self.assertIsNone(feed.trigger_of(play('nba-reb-a', 'reb'), CFG))           # Rebounds A retired 2026-12-19
        self.assertEqual(feed.trigger_of(play('nba-7preset', '3pm'), CFG), 'preset7')
        self.assertEqual(C.DEFAULTS['preset7_caps'], {'nightly_cap': 8, 'max_per_player': 1})      # the page's Top 8, 1 per player (preset7_config.py)
        self.assertIsNone(feed.trigger_of(play(None, 'ast'), CFG))                  # an untagged assists Play stays off: Rule C is Pts and PRA here
        out = play(); out['capOut'] = True
        self.assertIsNone(feed.trigger_of(out, CFG))                                # passed over by the nightly cap


class Pricing(unittest.TestCase):
    BOOK = {'marketData': {'offers': [{'px': {'value': '0.40'}, 'qty': '5'}, {'px': {'value': '0.45'}, 'qty': '100'}],
                           'bids': [{'px': {'value': '0.60'}, 'qty': '50'}, {'px': {'value': '0.20'}, 'qty': '50'}]}}

    def test_levels(self):
        self.assertEqual(pricing.ask_levels(self.BOOK, 'YES')[0], (Decimal('0.40'), Decimal('5')))
        no = pricing.ask_levels(self.BOOK, 'NO')
        self.assertEqual(no[0], (Decimal('0.40'), Decimal('50')))                   # 1 - 0.60
        self.assertEqual(no[1][0], Decimal('0.80'))

    def test_plan_stops_at_logged_price(self):
        fee = lambda px: pricing.fee_per_contract(px, 0.11, 0.7)
        q, limit, avg, f, why = pricing.plan_fill(pricing.ask_levels(self.BOOK, 'YES'), 0.50, 10, 10, fee, .05, .95)
        self.assertIsNone(why)
        self.assertLessEqual(limit + fee(limit), 0.50)
        q2 = pricing.plan_fill(pricing.ask_levels(self.BOOK, 'YES'), 0.39, 10, 10, fee, .05, .95)
        self.assertEqual(q2[0], 0)

    def test_fee(self):
        self.assertAlmostEqual(pricing.fee_per_contract(0.5, 0.11, 0.7), 0.11 * 0.25 * 0.3)


class Engine(unittest.TestCase):
    def test_live_refused_without_config(self):
        a = type('A', (), {'live': True, 'config': None, 'state': '/tmp/x', 'plays': None})()
        self.assertEqual(engine.run(a), 2)

    def test_settle_pnl_net_of_fee(self):
        led = {'rows': {'dry|p1': {'mode': 'live', 'play_id': 'p1', 'filled': 10, 'avg_px': 0.4, 'avg_fee': 0.01,
                                   'cost_usd': 4.1, 'trigger': 'rule_c'}}}
        led['rows']['dry|p1']['mode'] = 'live'
        L.settle(led, {'plays': {'p1': {'status': 'won'}}}, 'live')
        self.assertAlmostEqual(led['rows']['dry|p1']['pnl_usd'], 10 * 0.6 - 0.1)

    def test_decide_end_to_end(self):
        ev = {'slug': 'nba-a-b', 'startTime': '2033-05-18T03:33:20Z'}
        mk = {'title': 'Jamal Murray 10+ points', 'slug': 'm1', 'sportsMarketType': 'basketball_player_points',
              'status': 'MARKET_STATUS_OPEN', 'feeCoefficient': 0.11}
        book = {'marketData': {'offers': [{'px': {'value': '0.50'}, 'qty': '100'}], 'bids': []}}

        def fetch(url):
            return {'events': [ev]} if '/v2/leagues' in url else {'event': {'markets': [mk]}} if '/events/slug/' in url else book
        start = match.iso_epoch(ev['startTime'])
        p = play(start=start, line=9.5, p=0.6)
        gw = engine.Gateway(fetch)
        led = {'rows': {}}
        row = engine.decide(p, 'rule_c', CFG, led, gw, start - 3600, 'dry', None)
        self.assertEqual(row['action'], 'order')
        self.assertLessEqual(row['cost_usd'], CFG['caps']['max_per_play_usd'])
        halted = engine.decide(p, 'rule_c', CFG, led, gw, start - 3600, 'dry', 'kill switch')
        self.assertEqual(halted['action'], 'skip')
        late = engine.decide(p, 'rule_c', CFG, led, gw, start - 60, 'dry', None)
        self.assertEqual(late['action'], 'skip')


class Sizing(unittest.TestCase):
    def test_unit_is_one_percent_of_bankroll(self):
        self.assertEqual(CFG['unit_usd'], 10.0)
        self.assertEqual(CFG['caps']['max_per_night_usd'], 100.0)    # 10 plays a night across M6 Edge and 7 Presets (one shared cap)
        self.assertEqual(CFG['caps']['max_open_usd'], 100.0)
        self.assertEqual(CFG['caps']['daily_loss_stop_usd'], 30.0)
        big = C.load(None); big['bankroll_usd'] = 500
        self.assertEqual(round(500 * big['unit_pct'], 2), 5.0)

    def test_status_never_carries_orders_or_responses(self):
        led = {'last_run': 1, 'rows': {'live|p': {'mode': 'live', 'play_id': 'p', 'filled': 3, 'cost_usd': 1.2,
                                                'order': {'secret': 1}, 'response': {'x': 1}}}}
        st = server.state(led, CFG)
        self.assertNotIn('order', st['rows'][0])
        self.assertNotIn('response', st['rows'][0])
        self.assertEqual(st['unit_usd'], 10.0)
        self.assertEqual(st['open_usd'], 1.2)


if __name__ == '__main__':
    unittest.main()


class NightCapParity(unittest.TestCase):
    def test_m6_cap_matches_gates_js(self):
        import re
        js = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sharp-money', 'v2', 'gates.js')).read()
        m = re.search(r'SHARED_CAP: (\d+)', js)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), C.SHARED_CAP, 'gates.js SHARED_CAP changed: update scripts/polymarket_bot/config.py SHARED_CAP')
        self.assertEqual(C.NIGHT_PLAYS, C.SHARED_CAP)

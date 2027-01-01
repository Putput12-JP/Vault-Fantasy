import base64
import json
import os
import tempfile
import unittest
from unittest import mock
from decimal import Decimal

from scripts.novig_bot import config as C, engine, exec_live, ledger as L, markets as M
from scripts.polymarket_bot import feed, play_set

CFG = C.load(None, {})
START = 2000000000
EVENT = {'eventId': 'ev1', 'description': 'A @ B', 'status': 'OPEN_PREGAME', 'startsTs': START * 1000}


def play(rule='nba-m6-edge', mkt='pts', first=1796000000, status='open', start=START, line=24.5, side='over', p=0.6, pid='p1', name='Jamal Murray', **kw):
    d = {'id': pid, 'kind': 'prop', 'sport': 'nba', 'rule': rule, 'firstSeen': first, 'status': status, 'start': start,
         'first': {'price': {'p': p}}, 'prop': {'name': name, 'mkt': mkt, 'line': line, 'side': side, 'pid': name}}
    d.update(kw)
    return d


def market(name='Jamal Murray', stat='POINTS', strike='24.5', mid='m1', fee=None, status='OPEN'):
    mk = {'marketId': mid, 'description': '%s %s %s' % (name, strike, stat), 'marketType': stat, 'strike': strike, 'status': status,
          'outcomes': [{'outcomeId': mid + '-over', 'name': 'Over ' + strike, 'side': 'OVER', 'status': 'TBD'},
                       {'outcomeId': mid + '-under', 'name': 'Under ' + strike, 'side': 'UNDER', 'status': 'TBD'}]}
    if fee is not False:
        mk['fee'] = fee if fee is not None else {'preGame': None, 'live': {'coefficient': '0.06', 'makerCredit': '0.1'}}
    return mk


def book(mid='m1', over_bids=(), under_bids=()):
    return {'marketId': mid, 'seq': 1, 'orders': {mid + '-over': [{'price': p, 'qty': q} for p, q in over_bids],
                                                  mid + '-under': [{'price': p, 'qty': q} for p, q in under_bids]}}


def fetcher(mks, books, events=(EVENT,), calls=None):
    def fetch(url):
        if calls is not None:
            calls.append(url)
        assert url.startswith('https://api.paper.novig.com/v3/public/catalog/'), url      # public reads only, on the trading host
        if '/events?' in url:
            return {'items': list(events)}
        if '/markets?' in url:
            return {'items': mks}
        return books[url.split('/markets/')[1].split('/')[0]]
    return fetch


class Args:
    def __init__(self, tmp, live=False, plays=None):
        self.live, self.config, self.state, self.plays = live, None, os.path.join(tmp, 'ledger.json'), plays


class Mapping(unittest.TestCase):
    def test_all_ten_stats(self):
        want = {'pts': 'POINTS', 'reb': 'REBOUNDS', 'ast': 'ASSISTS', '3pm': 'THREE_POINTERS_MADE', 'pra': 'POINTS_REBOUNDS_ASSISTS',
                'pr': 'POINTS_REBOUNDS', 'pa': 'POINTS_ASSISTS', 'ra': 'REBOUNDS_ASSISTS', 'stl': 'STEALS', 'blk': 'BLOCKS'}
        self.assertEqual(M.STAT_TYPE, want)
        for stat, typ in want.items():
            ms = [market(stat=typ, mid='x'), market(stat='POINTS' if typ != 'POINTS' else 'ASSISTS', mid='y')]
            hit = M.find_markets(ms, 'Jamal Murray', stat, 24.5)
            self.assertEqual([m['marketId'] for m in hit], ['x'], stat)

    def test_match_needs_name_strike_open_and_two_sides(self):
        ms = [market(), market(strike='25.5', mid='m2'), market(name='Other Guy', mid='m3'), market(status='SUSPENDED', mid='m4')]
        self.assertEqual([m['marketId'] for m in M.find_markets(ms, 'Jamal Murray', 'pts', 24.5)], ['m1'])
        self.assertEqual(len(M.find_markets([market(name='Jaren Jackson Jr.')], 'Jaren Jackson', 'pts', 24.5)), 1)
        self.assertEqual(len(M.find_markets([market(name='Nikola Jokić')], 'Nikola Jokic', 'pts', 24.5)), 1)
        bad = market(); bad['outcomes'] = bad['outcomes'][:1]
        self.assertEqual(M.find_markets([bad], 'Jamal Murray', 'pts', 24.5), [])

    def test_side_to_outcome(self):
        mk = market()
        self.assertEqual(M.outcome_ids(mk, 'over'), ('m1-over', 'm1-under'))
        self.assertEqual(M.outcome_ids(mk, 'under'), ('m1-under', 'm1-over'))

    def test_event_window(self):
        far = dict(EVENT, eventId='far', startsTs=(START + 5 * 3600) * 1000)
        live = dict(EVENT, eventId='live', status='OPEN_INGAME')
        self.assertEqual([e['eventId'] for e in M.pick_events([far, live, EVENT], START)], ['ev1'])

    def test_book_is_other_sides_bids(self):
        lv = M.ask_levels(book(under_bids=[('0.40', 50), ('0.30', 10)]), 'm1-under')
        self.assertEqual(lv, [(Decimal('0.60'), Decimal('50')), (Decimal('0.70'), Decimal('10'))])   # ask on Over = 1 - bid on Under
        self.assertEqual(M.ask_levels(book(), 'm1-under'), [])

    def test_fee_and_grid(self):
        self.assertEqual(M.fee_coef(market(), CFG['fee']), 0.0)                                       # preGame null: not charged
        self.assertEqual(M.fee_coef(market(fee={'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}), CFG['fee']), 0.03)
        self.assertEqual(M.fee_coef(market(fee=False), CFG['fee']), 0.03)                             # no fee object: documented fallback
        self.assertEqual(M.fee_coef(market(fee={'charged': 'WHEN_LIVE', 'coefficient': '0.06'}), CFG['fee']), 0.0)
        self.assertEqual(M.snap_down(0.667), '0.665')
        self.assertEqual(M.snap_down(0.665), '0.665')
        self.assertEqual(M.snap_down(0.0537), '0.050')
        self.assertEqual(M.snap_down(0.9529), '0.952')


class PlaySet(unittest.TestCase):
    def test_official_set_filters_and_triggers(self):
        plays = {p['id']: p for p in [play(pid='keep'), play(pid='held'), play('nba-aplus', pid='retired'), play('nba-m6-edge', pid='m6', name='A B'),
                                      play('nba-reb-a', 'reb', pid='reb', name='C D'), play('nba-7preset', '3pm', pid='p7', name='E F'),
                                      play(pid='cap', name='G H', capOut=True), play(None, pid='rulec', name='I J'), play(pid='old', first=1793000000, name='K L')]}
        got = feed.open_plays({'plays': plays}, CFG, START - 3600, official={'keep', 'retired', 'm6', 'reb', 'p7', 'cap', 'rulec', 'old'})
        self.assertEqual(sorted(p['id'] for p, _ in got), ['keep', 'm6', 'old', 'p7'])                # held (not official), retired, capOut, Rule C and Rebounds A (retired 2026-12-19): none trade
        self.assertEqual(feed.open_plays({'plays': plays}, CFG, START, official=None), [])         # cannot compute the set: nothing trades
        self.assertIsNone(play_set.official_ids({}, run=lambda *a, **k: (_ for _ in ()).throw(OSError())))

    def test_preset7_caps_and_ranking(self):
        def p7(pid, name, n, pts, agree=0, p=.6):
            return play('nba-7preset', 'pts', pid=pid, name=name, presetCount=n, **{'first': 1796000000}) | {'first': {'price': {'p': p}, 'p7Agree': agree, 'p7Pts': pts, 'p7Edge': .05}}
        plays = {p['id']: p for p in [p7('lo', 'A A', 1, 5), p7('hi', 'B B', 3, 4), p7('mid', 'C C', 1, 7), p7('dup', 'B B', 1, 9)]}
        cfg = dict(CFG, preset7_caps={'nightly_cap': 2, 'max_per_player': 1})
        got = feed.open_plays({'plays': plays}, cfg, START - 3600, official=set(plays))
        self.assertEqual(sorted(p['id'] for p, _ in got), ['hi', 'mid'])                           # most presets first, then grade; one per player
        self.assertEqual(len(feed.open_plays({'plays': plays}, CFG, START - 3600, official=set(plays))), 3)   # default caps (8, 1): hi and dup are one prop key: one play
        ag = {p['id']: p for p in [p7('g7', 'D D', 1, 7, agree=1), p7('a4', 'E E', 1, 4, agree=4), p7('far', 'F F', 3, 7, agree=4, p=.7006), p7('line', 'G G', 1, 4, agree=0, p=.70)]}
        got = feed.open_plays({'plays': ag}, dict(CFG, preset7_caps={'nightly_cap': 2, 'max_per_player': 1}), START - 3600, official=set(ag))
        self.assertEqual(sorted(p['id'] for p, _ in got), ['a4', 'g7'])                            # agree beats grade; -233 cap drops 'far' (0.7006), 0.70 'line' would rank last
        self.assertEqual(C.DEFAULTS['preset7_caps'], {'nightly_cap': 8, 'max_per_player': 1})
        self.assertEqual(C.DEFAULTS['preset7_caps'], feed.preset7.P7 and {'nightly_cap': feed.preset7.P7.PRESET7_NIGHTLY_CAP,
                                                                         'max_per_player': feed.preset7.P7.PRESET7_MAX_PER_PLAYER})
        with open('novig-bot/config.json') as f:
            self.assertNotIn('preset7_caps', json.load(f))                                           # the committed config does not override the page's caps


class Rails(unittest.TestCase):
    ENV = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': '/x.pem'}

    def test_defaults(self):
        self.assertFalse(CFG['live_allowed'])
        self.assertEqual(C.host({}), 'https://api.paper.novig.com')
        self.assertFalse(json.load(open('novig-bot/config.json'))['live_allowed'])
        self.assertEqual(CFG['unit_usd'], 10.0)

    def test_live_gates(self):
        on = dict(CFG, live_allowed=True)
        self.assertIsNotNone(C.live_refusal(False, on, self.ENV))                                   # no --live
        self.assertIsNotNone(C.live_refusal(True, CFG, self.ENV))                                   # live_allowed false
        self.assertIsNotNone(C.live_refusal(True, on, {'NOVIG_KEY_ID': 'k'}))                       # no key path
        self.assertIsNotNone(C.live_refusal(True, on, {'NOVIG_KEY_PATH': '/x'}))                    # no key id
        self.assertIsNone(C.live_refusal(True, on, self.ENV))

    def test_production_guard(self):
        on = dict(CFG, live_allowed=True)
        for h in ('https://api.novig.com', 'https://api.novig.com/', 'HTTPS://API.NOVIG.COM'):
            env = dict(self.ENV, NOVIG_HOST=h)
            self.assertIn('production', C.live_refusal(True, on, env))
            self.assertIn('production', C.live_refusal(True, on, dict(env, NOVIG_ALLOW_PRODUCTION='true')))   # exactly "1"
            self.assertIsNone(C.live_refusal(True, on, dict(env, NOVIG_ALLOW_PRODUCTION='1')))
        self.assertIsNone(C.live_refusal(True, on, dict(self.ENV, NOVIG_HOST='https://api.paper.novig.com')))

    def test_kill_switch(self):
        self.assertTrue(C.killed({'kill_switch': True}, {}))
        self.assertTrue(C.killed({}, {'NOVIG_BOT_KILL': '1'}))
        self.assertFalse(C.killed({}, {}))
        self.assertTrue(C.load(None, {'NOVIG_BOT_KILL': 'yes'})['kill_switch'])

    def test_run_live_refused_and_never_posts(self):
        with tempfile.TemporaryDirectory() as t:
            a = Args(t, live=True, plays=None)
            a.config = None
            posts = []
            self.assertEqual(engine.run(a, env={}, post=lambda *x, **k: posts.append(x)), 2)         # live_allowed false
            self.assertEqual(posts, [])
            self.assertFalse(os.path.exists(a.state))


def _doc(*plays):
    return {'plays': {p['id']: p for p in plays}}


GEO_OK = {'code': None, 'expiresAt': '2099-01-01T00:00:00Z'}


def no_reads(method, url, headers, data):
    """Default signed-read fake: the location check passes, no outcome has fills or open orders, nothing is known about an order, and nothing goes to the network."""
    path, _, q = url.partition('?')
    if path.endswith('/v3/account/geolocation'):
        return 200, GEO_OK
    if path.endswith('/v3/portfolio/fills') and 'outcome=' in q:
        return 200, {'items': []}
    if path.endswith('/v3/orders') and 'status=OPEN' in q:
        return 200, {'items': []}
    return 404, {'code': 'ORDER_NOT_FOUND'}


def _run(t, plays, fetch, live=False, env=None, post=None, cfg=None, now=START - 3600, http=no_reads):
    a = Args(t, live=live)
    pf = os.path.join(t, 'plays.json')
    json.dump(_doc(*plays), open(pf, 'w'))
    a.plays = pf
    if cfg is not None:
        a.config = os.path.join(t, 'c.json')
        json.dump(cfg, open(a.config, 'w'))
    rc = engine.run(a, fetch=fetch, now=now, post=post, official_fn=lambda d: set(d['plays']), env=env or {}, pace=0, http=http,
                    sleep=lambda s: None)
    return rc, L.load(a.state)


class Decide(unittest.TestCase):
    def _decide(self, p, mks, books, now=START - 3600, led=None, trg='rule_c', halted=None, calls=None):
        cat = engine.Catalog('https://api.paper.novig.com', fetcher(mks, books, calls=calls), pace=0)
        return engine.decide(p, trg, CFG, led or {'rows': {}}, cat, now, 'dry', halted)

    def test_price_rule(self):
        # logged 0.60, no fee: Over asks are 1 - Under bids. 0.40 bid -> 0.60 ask (ok, equal), 0.35 bid -> 0.65 (too dear)
        r = self._decide(play(p=0.6), [market()], {'m1': book(under_bids=[('0.400', 5000), ('0.350', 5000)])})
        self.assertEqual(r['action'], 'order')
        self.assertEqual(r['price'], '0.600')
        self.assertEqual(r['outcome_id'], 'm1-over')
        r2 = self._decide(play(p=0.6), [market()], {'m1': book(under_bids=[('0.350', 5000)])})
        self.assertEqual((r2['action'], r2['why']), ('skip', 'no ask at or under the logged price'))
        # with a fee the same 0.60 ask no longer clears a 0.60 logged price
        fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
        r3 = self._decide(play(p=0.6), [market(fee=fee)], {'m1': book(under_bids=[('0.400', 5000)])})
        self.assertEqual(r3['action'], 'skip')

    def test_any_price_test_night(self):
        # Test-night override is retired (empty set by default). When enabled via ANY_PRICE_NIGHTS, it buys over fair; off it, it skips.
        from scripts.polymarket_bot.engine import night_of
        self.assertEqual(engine.ANY_PRICE_NIGHTS, set())
        fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
        harris = play(p=0.5)
        harris['first']['m6Fair'] = 0.5426
        bk = {'m1': book(under_bids=[('0.440', 5000)])}
        old = engine.ANY_PRICE_NIGHTS
        try:
            engine.ANY_PRICE_NIGHTS = {night_of(START)}
            r = self._decide(harris, [market(fee=fee)], bk)
            self.assertEqual((r['action'], r['ceiling_src'], r['price']), ('order', 'any price (test night)', '0.560'))
            r3 = self._decide(play(p=0.5), [market()], {'m1': book(under_bids=[('0.030', 5000)])})   # max_price 0.95 still holds
            self.assertEqual(r3['action'], 'skip')
        finally:
            engine.ANY_PRICE_NIGHTS = old
        r2 = self._decide(harris, [market(fee=fee)], bk)
        self.assertEqual((r2['action'], r2['why']), ('skip', 'no ask at or under the fair price'))

    def test_fair_price_rule(self):
        # With fair_buffer=0.0, a play buys when ask + fee is at or under fair (Castle: logged 0.5122, fair 0.5565, ask 0.54 + fee = 0.5475)
        # and skips above it (Harris: logged 0.50, fair 0.5426, ask 0.56 + fee = 0.5674).
        fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
        castle = play(p=0.5122)
        castle['first']['m6Fair'] = 0.5565
        r = self._decide(castle, [market(fee=fee)], {'m1': book(under_bids=[('0.460', 5000)])})
        self.assertEqual((r['action'], r['ceiling_src'], r['p_ceiling'], r['p_logged']), ('order', 'fair', 0.5565, 0.5122))
        self.assertEqual(r['price'], '0.540')
        harris = play(p=0.5)
        harris['first']['m6Fair'] = 0.5426
        r2 = self._decide(harris, [market(fee=fee)], {'m1': book(under_bids=[('0.440', 5000)])})
        self.assertEqual((r2['action'], r2['why']), ('skip', 'no ask at or under the fair price'))
        # the same Castle book with no stored fair falls back to the logged price, and skips
        r3 = self._decide(play(p=0.5122), [market(fee=fee)], {'m1': book(under_bids=[('0.460', 5000)])})
        self.assertEqual((r3['action'], r3['why'], r3['ceiling_src']), ('skip', 'no ask at or under the logged price', 'logged'))
        # a fair below the logged price is the ceiling too
        low = play(p=0.6)
        low['first']['m6Fair'] = 0.55
        r4 = self._decide(low, [market()], {'m1': book(under_bids=[('0.420', 5000)])})
        self.assertEqual((r4['action'], r4['why']), ('skip', 'no ask at or under the fair price'))
        r4 = self._decide(play(p=0.62), [market(fee=fee)], {'m1': book(under_bids=[('0.400', 5000)])})
        self.assertEqual(r4['action'], 'order')
        self.assertLessEqual(r4['avg_px'] + r4['avg_fee'], 0.62)

    def test_fair_buffer(self):
        # fair 0.54, ask 0.54 + fee 0.0075 = 0.5475: 0.75 pt over fair. Out with default 0.0 buffer, in with 1 pt buffer, out at 0.55 (1.74 pt over).
        global CFG
        fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
        p = play(p=0.5)
        p['first']['fair'] = 0.54
        at = lambda bid: self._decide(p, [market(fee=fee)], {'m1': book(under_bids=[(bid, 5000)])})
        r0 = at('0.460')
        self.assertEqual((r0['action'], r0['why'], r0['p_ceiling']), ('skip', 'no ask at or under the fair price', 0.54))
        keep = CFG
        try:
            CFG = dict(keep, fair_buffer=0.01)
            r = at('0.460')
            self.assertEqual((r['action'], r['ceiling_src'], r['p_ceiling'], r['fair_buffer']), ('order', 'fair', 0.55, 0.01))
            self.assertAlmostEqual(r['net'], 0.54 - 0.54 - 0.03 * 0.54 * 0.46, places=4)      # measured from fair, not from fair + buffer
            self.assertEqual(at('0.450')['action'], 'skip')
        finally:
            CFG = keep
        # no stored fair: the logged price stays the limit, with no buffer
        r = self._decide(play(p=0.545), [market(fee=fee)], {'m1': book(under_bids=[('0.460', 5000)])})
        self.assertEqual((r['action'], r['ceiling_src'], r['fair_buffer']), ('skip', 'logged', 0.0))

    def test_a_bad_buffer_means_none(self):
        self.assertEqual(C.load(None, {})['fair_buffer'], 0.0)
        cfg = C.load('novig-bot/config.json', {})
        self.assertEqual(cfg['fair_buffer'], 0.0)
        self.assertEqual(cfg['triggers']['m6_edge']['fair_buffer'], 0.0)
        self.assertEqual(cfg['triggers']['m6_edge']['markets'], ['pts', 'reb', '3pm'])
        self.assertEqual((cfg['triggers']['preset7']['fair_buffer'], cfg['triggers']['preset7']['min_edge']), (0.0, 0.02))
        self.assertFalse(cfg['triggers']['cfb_book']['enabled'])
        self.assertEqual(cfg['equity_unit_pct'], 0.03)
        self.assertTrue(cfg['edge_sizing']['enabled'])
        self.assertEqual((cfg['edge_sizing']['clv_gate_min_n'], cfg['edge_sizing']['clv_gate_min_clv'], cfg['edge_sizing']['require_sharp_confirm']), (30, 0.015, True))
        self.assertEqual((cfg['caps_units']['per_play'], cfg['caps_units']['per_market'], cfg['caps_units']['per_night'], cfg['caps_units']['open']), (2.0, 2.0, 10.0, 10.0))
        self.assertNotIn('ast', cfg['triggers']['m6_edge']['markets'])
        for bad in (2, 0.06, -0.01, '0.02', None, True, float('nan'), float('inf')):
            self.assertEqual(C.buffer_of(bad), 0.0, bad)
        self.assertEqual((C.buffer_of(0), C.buffer_of(0.03), C.buffer_of(0.05)), (0.0, 0.03, 0.05))

    def test_per_trigger_fair_buffer(self):
        global CFG
        keep = CFG
        try:
            base = C.load('novig-bot/config.json', {})
            trgs = dict(base['triggers'], preset7={'enabled': True, 'weight': 1.0, 'fair_buffer': 0.02, 'min_edge': 0.0})
            CFG = dict(base, maker={'enabled': False}, triggers=trgs)
            fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
            bk = {'m1': book(under_bids=[('0.460', 100000)])}  # ask 0.54, fee 0.00745 -> cost 0.54745
            p = play(p=0.50); p['first']['fair'] = 0.535       # 1.25 pt over fair: rejected on m6_edge (0 pt), accepted on preset7 (2 pt override)
            r_m6 = self._decide(p, [market(fee=fee)], bk, trg='m6_edge')
            self.assertEqual((r_m6['action'], r_m6['fair_buffer']), ('skip', 0.0))
            r_p7 = self._decide(p, [market(fee=fee)], bk, trg='preset7')
            self.assertEqual((r_p7['action'], r_p7['fair_buffer'], r_p7['p_ceiling'], r_p7['tif']), ('order', 0.02, 0.555, 'IOC'))
            p['first']['fair'] = 0.52                          # 2.75 pt over fair: rejected even on preset7
            self.assertEqual(self._decide(p, [market(fee=fee)], bk, trg='preset7')['action'], 'skip')
        finally:
            CFG = keep

    def test_maker_post_only_hybrid(self):
        global CFG
        keep = CFG
        try:
            CFG = C.load('novig-bot/config.json', {})
            self.assertFalse(CFG['maker']['enabled'])
            CFG['maker']['enabled'] = True
            self.assertEqual(CFG['triggers']['m6_edge']['min_edge'], 0.02)
            self.assertEqual(CFG['maker']['max_over_ceiling'], 0.04)
            self.assertEqual(CFG['maker']['min_edge'], 0.01)
            fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
            bk = {'m1': book(under_bids=[('0.460', 100000)])}  # best ask 0.540 (fee ~0.00745 -> taker cost 0.54745)
            now = START - 3600
            # 1) M6 Edge with >= 2% net edge after taker fee (fair 0.57 -> ceiling 0.55 >= 0.54745) -> immediate IOC
            p = play(p=0.50); p['first']['fair'] = 0.57
            r_ioc = self._decide(p, [market(fee=fee)], bk, now=now, trg='m6_edge')
            self.assertEqual((r_ioc['action'], r_ioc['tif']), ('order', 'IOC'))
            # 2) M6 Edge with fair 0.555 -> IOC ceiling 0.535, PO maker_cap 0.545; capped 1 tick under ask 0.540 -> PO resting bid at 0.535 ($0 fee)
            p = play(p=0.50); p['first']['fair'] = 0.555
            r_po = self._decide(p, [market(fee=fee)], bk, now=now, trg='m6_edge')
            self.assertEqual((r_po['action'], r_po['tif'], r_po['price'], r_po['avg_fee']), ('order', 'PO', '0.535', 0.0))
            self.assertAlmostEqual(r_po['net'], 0.02, places=4)
            self.assertEqual(r_po['ttl_ms'], (p['start'] - 120 - now) * 1000)
            # 3) M6 Edge with thin fair 0.505 (maker_cap 0.495, ask 0.540 is 4.5c > 4c max_over_ceiling) -> skipped
            p = play(p=0.50); p['first']['fair'] = 0.505
            self.assertEqual(self._decide(p, [market(fee=fee)], bk, now=now, trg='m6_edge')['action'], 'skip')
            # 4) Preset7 with min_edge=0.02, maker.min_edge=0.01 and fair 0.555 -> PO at 0.535 (1 tick under ask, never above fair!)
            p = play(p=0.50); p['first']['fair'] = 0.555
            r_p7_po = self._decide(p, [market(fee=fee)], bk, now=now, trg='preset7')
            self.assertEqual((r_p7_po['action'], r_p7_po['tif'], r_p7_po['price'], r_p7_po['avg_fee']), ('order', 'PO', '0.535', 0.0))
            # 5) Inside T-3m (ttl < min_ttl_s=60) -> skipped (no fresh resting order right before tip)
            p = play(p=0.50); p['first']['fair'] = 0.555
            self.assertEqual(self._decide(p, [market(fee=fee)], bk, now=START - 150, trg='m6_edge')['action'], 'skip')
        finally:
            CFG = keep

    def test_sharp_consensus_fair_cap_and_cfb_book(self):
        global CFG
        keep = CFG
        try:
            CFG = C.load('novig-bot/config.json', {})
            fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
            bk = {'m1': book(under_bids=[('0.510', 100000)])}  # ask 0.490 + fee 0.0075 = 0.4975
            # Model says 0.544, but sharp exchange fairMean says 0.480 -> capped at 0.480 (IOC ceiling 0.460): refuses IOC at 0.4975 and skips (IOC-only, maker off)
            p = play(p=0.50); p['first']['fair'] = 0.544; p['first']['fairMean'] = 0.480
            r = self._decide(p, [market(fee=fee)], bk, trg='m6_edge')
            self.assertEqual((r['action'], r['p_ceiling']), ('skip', 0.46))
            # When sharp fairMean agrees (0.560 >= 0.544), model fair 0.544 stands -> IOC order!
            p['first']['fairMean'] = 0.560
            r_ok = self._decide(p, [market(fee=fee)], bk, trg='m6_edge')
            self.assertEqual((r_ok['action'], r_ok['tif']), ('order', 'IOC'))
            # CFB game line maps to NCAAF and executes cleanly
            from scripts.novig_bot import pool as P
            cfb_p = {'id': 'cfb-1', 'sport': 'cfb', 'kind': 'book', 'start': START, 'status': 'open',
                     'game': {'gk': 'cfb:1', 'away': 'OSU', 'home': 'MICH', 'm': 'ml', 'side': 'home', 'hline': None, 'line': None},
                     'first': {'title': 'Michigan to win', 'price': {'p': 0.52}, 'fairMean': 0.58}}
            self.assertEqual(P.trigger_of(cfb_p), 'cfb_book')
            self.assertEqual(M.LEAGUE['cfb'], 'NCAAF')
            # CBB/CFB school-name matching when ESPN abbr differs from Novig description
            ev_cbb = {'eventId': 'e-unc', 'description': 'North Carolina Tar Heels @ Duke Blue Devils', 'status': 'OPEN_PREGAME', 'startsTs': START * 1000}
            mk_cbb = {'marketId': 'm-unc', 'marketType': 'SPREAD', 'status': 'OPEN', 'strike': -3.5, 'description': 'DUKE -3.5',
                      'outcomes': [{'outcomeId': 'o-h', 'side': 'HOME'}, {'outcomeId': 'o-a', 'side': 'AWAY'}]}
            gm_cbb = {'away': 'UNC', 'home': 'DUKE', 'm': 'sp', 'side': 'away', 'hline': -3.5, 'line': None}
            self.assertEqual(len(M.find_game_markets(ev_cbb, [mk_cbb], gm_cbb, title='North Carolina +3.5')), 1)
        finally:
            CFG = keep

    def test_clv_gated_edge_sizing(self):
        cfg = C.load('novig-bot/config.json', {})
        p_sharp = play(p=0.50); p_sharp['first']['fair'] = 0.57; p_sharp['first']['fairMean'] = 0.58
        p_nosharp = play(p=0.50); p_nosharp['first']['fair'] = 0.57
        lvls = [(0.52, 100000)]   # +5% net edge (0.57 - 0.52) with 0 fee -> 2.0x when unlocked
        # 1) Empty / <30 fills -> gate closed -> flat 1.0x
        led_small = {'rows': {f'k{i}': {'mode': 'live', 'filled': 100, 'avg_px': 0.50, 'avg_fee': 0.0, 'close_px': 0.53} for i in range(29)}}
        self.assertFalse(engine.clv_gate_open(cfg, led_small, 'live'))
        self.assertEqual(engine.edge_mult(cfg, p_sharp, 'fair', 0.57, lvls, lambda _p: 0.0, led=led_small, mode='live'), 1.0)
        # 2) 30 fills with +1.0% avg CLV (< 1.5%) -> gate stays closed -> 1.0x
        led_low = {'rows': {f'k{i}': {'mode': 'live', 'filled': 100, 'avg_px': 0.50, 'avg_fee': 0.0, 'close_px': 0.505} for i in range(30)}}
        self.assertFalse(engine.clv_gate_open(cfg, led_low, 'live'))
        self.assertEqual(engine.edge_mult(cfg, p_sharp, 'fair', 0.57, lvls, lambda _p: 0.0, led=led_low, mode='live'), 1.0)
        # 3) 30 fills with +2.0% avg CLV (>= 1.5%) -> gate OPENS: 2.0x on sharp-confirmed play, still 1.0x when fairMean absent!
        led_ok = {'rows': {f'k{i}': {'mode': 'live', 'filled': 100, 'avg_px': 0.50, 'avg_fee': 0.0, 'close_px': 0.51} for i in range(30)}}
        self.assertTrue(engine.clv_gate_open(cfg, led_ok, 'live'))
        self.assertEqual(engine.edge_mult(cfg, p_sharp, 'fair', 0.57, lvls, lambda _p: 0.0, led=led_ok, mode='live'), 2.0)
        self.assertEqual(engine.edge_mult(cfg, p_nosharp, 'fair', 0.57, lvls, lambda _p: 0.0, led=led_ok, mode='live'), 1.0)


    def test_profit_unlocked_night_cap(self):
        from scripts.novig_bot import settings as S
        cfg = C.load('novig-bot/config.json', {})
        u = cfg['unit_usd']
        self.assertEqual((cfg['caps']['max_per_night_usd'], cfg['caps']['max_per_night_profit_usd'], cfg['caps']['max_open_usd']), (10 * u, 15 * u, 10 * u))
        scaled = S.scale(cfg, 11.21)
        self.assertAlmostEqual(scaled['caps']['max_per_night_profit_usd'], round(15 * 11.21, 2))
        cfg_none = C.load(None, {})
        self.assertIsNone(S.scale(cfg_none, 11.21)['caps']['max_per_night_profit_usd'])
        night = engine.night_of(START)
        # No settled bets -> base 10u
        self.assertAlmostEqual(engine.night_cap_usd(cfg, {'rows': {}}, 'live', night), 10 * u)
        # Settled net loss -> stays at base 10u
        led_loss = {'rows': {'a': {'mode': 'live', 'settled': True, 'start': START, 'pnl_usd': -2 * u}}}
        self.assertAlmostEqual(engine.night_cap_usd(cfg, led_loss, 'live', night), 10 * u)
        # Settled +3u profit same night -> unlocks 13u; different night and unsettled are ignored
        led_win = {'rows': {
            'a': {'mode': 'live', 'settled': True, 'start': START, 'pnl_usd': 3 * u},
            'b': {'mode': 'live', 'settled': True, 'start': START - 86400, 'pnl_usd': 4 * u},
            'c': {'mode': 'live', 'settled': False, 'start': START, 'pnl_usd': 4 * u},
        }}
        self.assertAlmostEqual(engine.night_cap_usd(cfg, led_win, 'live', night), 13 * u)
        # Settled +8u profit -> capped at 15u max
        led_big = {'rows': {'a': {'mode': 'live', 'settled': True, 'start': START, 'pnl_usd': 8 * u}}}
        self.assertAlmostEqual(engine.night_cap_usd(cfg, led_big, 'live', night), 15 * u)

    def test_nfl_props_and_game_lines(self):
        from scripts.novig_bot import pool as P
        cfg = C.load('novig-bot/config.json', {})
        self.assertTrue(cfg['triggers']['nba_steam']['enabled'])
        self.assertTrue(cfg['triggers']['nfl_prop']['enabled'])
        self.assertFalse(cfg['triggers']['cbb_book']['enabled'])
        self.assertFalse(cfg['triggers']['cfb_book']['enabled'])
        self.assertFalse(cfg['triggers']['nba_book']['enabled'])
        self.assertFalse(cfg['triggers']['m6_edge']['live_enabled'])
        self.assertFalse(cfg['triggers']['preset7']['live_enabled'])
        fee = {'preGame': {'coefficient': '0.03', 'makerCredit': '0'}}
        now = START - 3600
        # 1) NFL prop (pass_td) using fairMean + league=NFL
        nfl_p = {'id': 'nfl-1', 'sport': 'nfl', 'kind': 'prop', 'start': START, 'status': 'open',
                 'prop': {'name': 'Josh Allen', 'mkt': 'pass_td', 'line': 1.5, 'side': 'over'},
                 'first': {'price': {'p': 0.54}, 'fairMean': 0.58}}
        nfl_ev = {'eventId': 'ev-nfl', 'description': 'Buffalo Bills @ Miami Dolphins', 'status': 'OPEN_PREGAME', 'startsTs': START * 1000}
        nfl_mk = {'marketId': 'm-nfl', 'marketType': 'PASSING_TOUCHDOWNS', 'status': 'OPEN', 'strike': 1.5,
                  'description': 'Josh Allen 1.5 PASSING_TOUCHDOWNS', 'fee': fee,
                  'outcomes': [{'outcomeId': 'o-ov', 'side': 'OVER'}, {'outcomeId': 'o-un', 'side': 'UNDER'}]}
        nfl_bk = {'orders': {'o-un': [{'price': '0.460', 'qty': 100000}]}}   # ask 0.540 + fee 0.00745 = 0.54745 <= 0.56 (0.58 - 0.02)
        # 2) CBB spread game line (sp) using fairMean + league=NCAAB
        cbb_p = {'id': 'cbb-1', 'sport': 'cbb', 'kind': 'book', 'start': START, 'status': 'open',
                 'game': {'gk': 'cbb:1', 'away': 'WCU', 'home': 'CHAR', 'm': 'sp', 'side': 'home', 'hline': -9.5, 'line': None},
                 'first': {'title': 'Charlotte -9.5', 'price': {'p': 0.52}, 'fairMean': 0.58}}
        cbb_ev = {'eventId': 'ev-cbb', 'description': 'Western Carolina @ Charlotte', 'status': 'OPEN_PREGAME', 'startsTs': START * 1000}
        cbb_mk = {'marketId': 'm-cbb', 'marketType': 'SPREAD', 'status': 'OPEN', 'strike': -9.5,
                  'description': 'CHAR -9.5', 'fee': fee,
                  'outcomes': [{'outcomeId': 'o-h', 'side': 'HOME'}, {'outcomeId': 'o-a', 'side': 'AWAY'}]}
        cbb_ml = {'marketId': 'm-cbb-ml', 'marketType': 'MONEY', 'status': 'OPEN', 'strike': 0,
                  'description': 'CHAR', 'fee': fee,
                  'outcomes': [{'outcomeId': 'o-h2', 'side': 'HOME'}, {'outcomeId': 'o-a2', 'side': 'AWAY'}]}
        cbb_bk = {'orders': {'o-a': [{'price': '0.470', 'qty': 100000}]}}    # ask 0.530 + fee 0.00747 = 0.53747 <= 0.56
        # 3) NBA moneyline game line (ml) using fairMean + league=NBA
        nba_p = {'id': 'nba-1', 'sport': 'nba', 'kind': 'book', 'start': START, 'status': 'open',
                 'game': {'gk': 'nba:1', 'away': 'OKC', 'home': 'SAS', 'm': 'ml', 'side': 'away', 'hline': None, 'line': None},
                 'first': {'title': 'Thunder to win', 'price': {'p': 0.45}, 'fairMean': 0.52}}
        nba_ev = {'eventId': 'ev-nba', 'description': 'Oklahoma City Thunder @ San Antonio Spurs', 'status': 'OPEN_PREGAME', 'startsTs': START * 1000}
        nba_mk = {'marketId': 'm-nba', 'marketType': 'MONEY', 'status': 'OPEN', 'strike': 0,
                  'description': 'SAS', 'fee': fee,
                  'outcomes': [{'outcomeId': 'o-nh', 'side': 'HOME'}, {'outcomeId': 'o-na', 'side': 'AWAY'}]}
        nba_bk = {'orders': {'o-nh': [{'price': '0.530', 'qty': 100000}]}}   # ask 0.470 + fee 0.00747 = 0.47747 <= 0.50

        def multi_fetch(url):
            if 'league=NFL' in url: return {'items': [nfl_ev]}
            if 'league=NCAAB' in url: return {'items': [cbb_ev]}
            if 'league=NBA' in url: return {'items': [nba_ev]}
            if 'event=ev-nfl' in url: return {'items': [nfl_mk]}
            if 'event=ev-cbb' in url: return {'items': [cbb_ml, cbb_mk]}
            if 'event=ev-nba' in url: return {'items': [nba_mk]}
            if 'm-nfl/book' in url: return nfl_bk
            if 'm-cbb/book' in url: return cbb_bk
            if 'm-nba/book' in url: return nba_bk
            return {'items': []}

        cat = engine.Catalog('https://api.paper.novig.com', multi_fetch, pace=0)
        led = {'rows': {}}
        r_nfl = engine.decide(nfl_p, 'nfl_prop', cfg, led, cat, now, 'dry', None)
        self.assertEqual((r_nfl['action'], r_nfl['tif'], r_nfl['outcome_id']), ('order', 'IOC', 'o-ov'))
        r_cbb = engine.decide(cbb_p, 'cbb_book', cfg, led, cat, now, 'dry', None)
        self.assertEqual((r_cbb['action'], r_cbb['tif'], r_cbb['outcome_id']), ('order', 'IOC', 'o-h'))
        r_nba = engine.decide(nba_p, 'nba_book', cfg, led, cat, now, 'dry', None)
        self.assertEqual((r_nba['action'], r_nba['tif'], r_nba['outcome_id']), ('order', 'IOC', 'o-na'))
        # pool.extra_plays selects NFL props + CBB/NBA game lines and skips NFL game lines
        skip_nfl_book = {'id': 'nfl-b', 'sport': 'nfl', 'kind': 'book', 'start': START, 'status': 'open'}
        ext = P.extra_plays({'plays': {'a': nfl_p, 'b': cbb_p, 'c': nba_p, 'd': skip_nfl_book}}, cfg, now)
        self.assertEqual(sorted(p['id'] for p in ext), ['nfl-1'])
        self.assertIsNone(P.full(led, 'dry', cbb_p, 'ev-cbb'))

    def test_edge_tiered_sizing(self):
        global CFG
        keep = CFG
        try:
            CFG = dict(keep, edge_sizing={'enabled': True, 't15': 0.03, 't20': 0.05, 'max_mult': 2.0},
                       caps=dict(keep['caps'], max_per_play_usd=20.0, max_per_market_usd=20.0))
            bk = {'m1': book(under_bids=[('0.500', 100000)])}  # ask 0.50, fee 0.0075 -> cost 0.5075
            # <3% net edge -> 1.0x ($10)
            p1 = play(p=0.50); p1['first']['fair'] = 0.525
            r1 = self._decide(p1, [market()], bk)
            self.assertEqual((r1['action'], r1['size_mult']), ('order', 1.0))
            self.assertAlmostEqual(r1['cost_usd'], 10.0, delta=0.05)
            # 3-5% net edge -> 1.5x ($15)
            p2 = play(p=0.50); p2['first']['fair'] = 0.545
            r2 = self._decide(p2, [market()], bk)
            self.assertEqual((r2['action'], r2['size_mult']), ('order', 1.5))
            self.assertAlmostEqual(r2['cost_usd'], 15.0, delta=0.05)
            # 5%+ net edge -> 2.0x ($20)
            p3 = play(p=0.50); p3['first']['fair'] = 0.57
            r3 = self._decide(p3, [market()], bk)
            self.assertEqual((r3['action'], r3['size_mult']), ('order', 2.0))
            self.assertAlmostEqual(r3['cost_usd'], 20.0, delta=0.05)
            # M6 Edge + 7 Presets overlap with <3% net edge -> 1.5x ($15)
            p4 = play(p=0.50); p4['first']['fair'] = 0.525; p4['rules'] = ['nba-m6-edge', 'nba-7preset']
            r4 = self._decide(p4, [market()], bk)
            self.assertEqual((r4['action'], r4['size_mult']), ('order', 1.5))
            self.assertAlmostEqual(r4['cost_usd'], 15.0, delta=0.05)
        finally:
            CFG = keep

    def test_under_buys_under_outcome_and_sizing_is_cents(self):
        r = self._decide(play(side='under', p=0.55), [market()], {'m1': book(over_bids=[('0.500', 100000)])})
        self.assertEqual((r['action'], r['outcome_id'], r['price']), ('order', 'm1-under', '0.500'))
        self.assertEqual(r['qty'], 2000)                                    # $10 unit at 0.50 a contract of 1 cent = 2000 contracts
        self.assertAlmostEqual(r['cost_usd'], 10.0)

    def test_skips(self):
        books = {'m1': book(under_bids=[('0.400', 5000)])}
        self.assertEqual(self._decide(play(), [market(), market(mid='dup')], {'m1': books['m1'], 'dup': books['m1']})['why'], '2 matching markets')
        self.assertEqual(self._decide(play(), [], {})['why'], '0 matching markets')
        self.assertEqual(self._decide(play(), [market()], {'m1': book()})['why'], 'no ask (book empty or one-sided)')
        self.assertEqual(self._decide(play(), [market()], {'m1': book(over_bids=[('0.600', 100)])})['why'], 'no ask (book empty or one-sided)')   # only our own side bids
        self.assertEqual(self._decide(play(p=None), [market()], books)['why'], 'no logged price')
        self.assertIn('time window', self._decide(play(), [market()], books, now=START - 60)['why'])
        self.assertIn('time window', self._decide(play(), [market()], books, now=START - 30 * 3600)['why'])
        self.assertEqual(self._decide(play(), [market()], books, halted='kill switch')['why'], 'kill switch')
        self.assertIn('no Novig market type', self._decide(play(mkt='fantasy'), [market()], books)['why'])
        self.assertEqual(self._decide(play(), [market()], books, led={'rows': {L.key('dry', play()['prop'], START): {'mode': 'dry'}}})['why'], 'already handled')

    def test_caps(self):
        big = {'m1': book(under_bids=[('0.400', 100000)])}
        led = {'rows': {'dry|x': {'mode': 'dry', 'start': START, 'cost_usd': 5.0, 'market_id': 'other'}}}
        self.assertEqual(self._decide(play(), [market()], big, led=led)['action'], 'order')           # $5 of a $100 night (10u: 10 a night across M6 Edge and 7 Presets)
        led['rows']['dry|x']['cost_usd'] = 100.0
        self.assertEqual(self._decide(play(), [market()], big, led=led)['why'], 'cap reached')         # night full
        led['rows']['dry|x'].update(cost_usd=10.0, market_id='m1')
        self.assertEqual(self._decide(play(), [market()], big, led=led)['why'], 'cap reached')         # market full
        led['rows']['dry|x'].update(market_id='o', start=START + 86400 * 3, cost_usd=10.0, mode='dry', filled=1)
        for i in range(9):                                                                           # with x: 10 x $10 = the $100 open cap
            led['rows']['dry|y%d' % i] = {'mode': 'dry', 'start': START + 86400 * (4 + i), 'cost_usd': 10.0, 'filled': 1, 'market_id': 'z%d' % i}
        self.assertEqual(self._decide(play(), [market()], big, led=led)['why'], 'cap reached')         # open exposure full


class Runs(unittest.TestCase):
    MKS = [market()]
    BOOKS = {'m1': book(under_bids=[('0.400', 100000)])}

    def test_dry_run_default_needs_no_keys_and_places_nothing(self):
        calls, posts = [], []
        with tempfile.TemporaryDirectory() as t:
            rc, led = _run(t, [play()], fetcher(self.MKS, self.BOOKS, calls=calls), post=lambda *a, **k: posts.append(a))
        self.assertEqual(rc, 0)
        self.assertEqual(posts, [])
        (row,) = led['rows'].values()
        self.assertEqual((row['mode'], row['filled'], row['dry_qty']), ('dry', 0, 1666))
        self.assertTrue(all('/v3/public/catalog/' in c for c in calls))

    def test_idempotent_across_runs(self):
        with tempfile.TemporaryDirectory() as t:
            f = fetcher(self.MKS, self.BOOKS)
            _run(t, [play()], f)
            _, led = _run(t, [play(pid='again')], f)        # same (player, stat, line, side), even under a new play id
            self.assertEqual(len(led['rows']), 1)
            rc, led = _run(t, [play(pid='again', side='under')], f)         # the other side is a different key (here the market cap, 1u, stops it)
            self.assertEqual(len(led['rows']), 1)
            self.assertEqual(L.prop_key(play()['prop']), 'jamal murray|pts|24.5|over')
            self.assertNotEqual(L.prop_key(play()['prop']), L.prop_key(play(side='under')['prop']))
            self.assertNotEqual(L.prop_key(play()['prop']), L.prop_key(play(line=25.5)['prop']))
            self.assertNotEqual(L.prop_key(play()['prop']), L.prop_key(play(mkt='pra')['prop']))

    def test_same_key_two_plays_one_order_in_a_run(self):
        a, b = play(pid='a'), play('nba-reb-a', 'pts', pid='b')       # one prop under rule C and nba-reb-a
        with tempfile.TemporaryDirectory() as t:
            _, led = _run(t, [a, b], fetcher(self.MKS, self.BOOKS))
        self.assertEqual(len(led['rows']), 1)

    def test_live_posts_one_signed_order_and_never_again(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        key = ed25519.Ed25519PrivateKey.generate()
        posts = []

        class Resp:
            status_code = 201
            def json(self):
                return {'orderId': 'o-1', 'clientId': 'c'}

        def post(url, headers=None, data=None, timeout=None):
            posts.append((url, headers, data))
            return Resp()

        with tempfile.TemporaryDirectory() as t:
            pem = os.path.join(t, 'k.pem')
            open(pem, 'wb').write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            env = {'NOVIG_KEY_ID': 'key-1', 'NOVIG_KEY_PATH': pem}
            f = fetcher(self.MKS, self.BOOKS)
            rc, _ = _run(t, [play()], f, live=True, env=env, post=post)                       # live_allowed false: refused
            self.assertEqual((rc, posts), (2, []))
            cfg = {'live_allowed': True}
            rc, led = _run(t, [play()], f, live=True, env=env, post=post, cfg=cfg)
            self.assertEqual((rc, len(posts)), (0, 1))
            url, h, data = posts[0]
            self.assertEqual(url, 'https://api.paper.novig.com/v3/orders')
            body = json.loads(data)
            self.assertEqual(sorted(body), ['clientId', 'outcomeId', 'price', 'qty', 'tif'])
            self.assertEqual((body['outcomeId'], body['price'], body['tif']), ('m1-over', '0.600', 'IOC'))
            self.assertIsInstance(body['qty'], int)
            self.assertLessEqual(body['qty'] * 0.6 / 100, CFG['caps']['max_per_play_usd'] + 1e-9)
            self.assertEqual(h['Novig-Key-Id'], 'key-1')
            self.assertTrue(h['Novig-Timestamp'].isdigit())
            import hashlib
            s = '\n'.join(['NOVIG-V3', h['Novig-Timestamp'], 'POST', '/v3/orders', '', hashlib.sha256(data).hexdigest()])
            key.public_key().verify(base64.b64decode(h['Novig-Signature']), s.encode())      # signature is over the exact bytes sent
            (row,) = led['rows'].values()
            self.assertEqual((row['mode'], row['order_id'], row['unconfirmed']), ('live', 'o-1', True))
            rc, led = _run(t, [play()], f, live=True, env=env, post=post, cfg=cfg)           # next run: same prop, no second order
            self.assertEqual(len(posts), 1)

    def test_live_kill_switch_and_production_guard(self):
        posts = []
        post = lambda *a, **k: posts.append(a)
        with tempfile.TemporaryDirectory() as t:
            env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': os.path.join(t, 'nokey.pem')}
            f = fetcher(self.MKS, self.BOOKS)
            rc, _ = _run(t, [play()], f, live=True, env=dict(env, NOVIG_HOST='https://api.novig.com'), post=post, cfg={'live_allowed': True})
            self.assertEqual((rc, posts), (2, []))
            for cfg, e in (({'live_allowed': True, 'kill_switch': True}, env), ({'live_allowed': True}, dict(env, NOVIG_BOT_KILL='1'))):
                from cryptography.hazmat.primitives import serialization
                from cryptography.hazmat.primitives.asymmetric import ed25519
                pem = os.path.join(t, 'k.pem')
                open(pem, 'wb').write(ed25519.Ed25519PrivateKey.generate().private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
                rc, led = _run(t, [play()], f, live=True, env=dict(e, NOVIG_KEY_PATH=pem), post=post, cfg=cfg)
                self.assertEqual((rc, posts), (0, []))
                self.assertEqual(led['rows'], {})

    def test_4xx_is_retryable_but_capped_and_5xx_blocks(self):
        for code, retry in ((400, True), (500, False)):
            n = []

            class R:
                status_code = code
                text = 'x'
                def json(self):
                    return {'error': 'x'}
            with tempfile.TemporaryDirectory() as t:
                from cryptography.hazmat.primitives import serialization
                from cryptography.hazmat.primitives.asymmetric import ed25519
                pem = os.path.join(t, 'k.pem')
                open(pem, 'wb').write(ed25519.Ed25519PrivateKey.generate().private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
                env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': pem}
                f = fetcher(self.MKS, self.BOOKS)
                for _ in range(5):
                    _run(t, [play()], f, live=True, env=env, post=lambda *a, **k: n.append(1) or R(), cfg={'live_allowed': True})
            self.assertEqual(len(n), 3 if retry else 1, code)


def _pem(t):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    pem = os.path.join(t, 'k.pem')
    open(pem, 'wb').write(ed25519.Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return pem


class LiveGuards(unittest.TestCase):
    """Before a live order: Novig's location check must pass, and the outcome must have no fills on Novig the ledger does not know about."""
    MKS = [market()]
    BOOKS = {'m1': book(under_bids=[('0.400', 100000)])}

    def _live(self, t, http):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        posts = []

        class Resp:
            status_code = 201
            def json(self):
                return {'orderId': 'o-1', 'clientId': 'c'}

        def post(url, headers=None, data=None, timeout=None):
            posts.append(url)
            return Resp()
        pem = os.path.join(t, 'k.pem')
        open(pem, 'wb').write(ed25519.Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                                                serialization.NoEncryption()))
        rc, led = _run(t, [play()], fetcher(self.MKS, self.BOOKS), live=True, env={'NOVIG_KEY_ID': 'key-1', 'NOVIG_KEY_PATH': pem},
                       post=post, cfg={'live_allowed': True}, http=http)
        return rc, led, posts

    def test_a_failing_location_check_places_nothing(self):
        def http(method, url, headers, data):
            if url.split('?')[0].endswith('/v3/account/geolocation'):
                return 200, {'code': 'GEOLOCATION_EXPIRED', 'expiresAt': '2026-12-01T00:00:00Z'}
            return no_reads(method, url, headers, data)
        with tempfile.TemporaryDirectory() as t:
            rc, led, posts = self._live(t, http)
            self.assertEqual((rc, posts), (0, []))
            self.assertEqual(led['geo']['code'], 'GEOLOCATION_EXPIRED')
            self.assertIn('location check', led['last_skips'][0]['why'])

    def test_a_live_pass_saves_the_bot_wallet(self):
        def http(method, url, headers, data):
            path = url.split('?')[0]
            if '/v3/account/subaccounts/' in path and path.endswith('/balance'):
                return 200, {'balance': '95.00000'}
            if path.endswith('/v3/account/positions'):
                return 200, {'positions': [{'qty': 900, 'cost': '5.00', 'last': '0.60'}]}
            if path.endswith('/v3/orders'):
                return 200, {'items': []}
            if path.endswith('/v3/portfolio/fills') and 'outcome=' not in url:
                return 200, {'items': []}
            return no_reads(method, url, headers, data)
        with tempfile.TemporaryDirectory() as t:
            rc, led, posts = self._live(t, http)
            w = led['wallet']
            self.assertEqual((w['wallet'], w['cash_usd'], w['open_positions'], w['open_exposure_usd'], w['positions_value_usd']), ('subaccount', 95.0, 1, 5.0, 5.4))
            self.assertNotIn('fills_by_order', w); self.assertIn('at', w)
        with tempfile.TemporaryDirectory() as t:                   # reads fail: the pass still runs, the snapshot says why
            rc, led, posts = self._live(t, no_reads)
            self.assertEqual(rc, 0); self.assertIn('error', led['wallet'])

    def test_a_trading_key_that_cannot_read_the_location_check_still_orders(self):
        # A subaccount trading key may get 403 SCOPE_INSUFFICIENT on the account's location check; Novig still judges each order (451 refuses it).
        def http(method, url, headers, data):
            if url.split('?')[0].endswith('/v3/account/geolocation'):
                return 403, {'code': 'SCOPE_INSUFFICIENT', 'message': 'api key scope is insufficient for this route'}
            return no_reads(method, url, headers, data)
        with tempfile.TemporaryDirectory() as t:
            rc, led, posts = self._live(t, http)
            self.assertEqual((rc, len(posts)), (0, 1))
            self.assertEqual((led['geo']['code'], led['geo']['unread']), (None, 'not readable with this key'))

    def test_fills_on_novig_without_a_ledger_row_block_a_second_order(self):
        def http(method, url, headers, data):
            path, _, q = url.partition('?')
            if path.endswith('/v3/portfolio/fills') and 'outcome=m1-over' in q:
                return 200, {'items': [{'outcomeId': 'm1-over', 'orderId': 'old', 'qty': 100, 'cost': '0.60'}]}
            return no_reads(method, url, headers, data)
        with tempfile.TemporaryDirectory() as t:
            rc, led, posts = self._live(t, http)
            self.assertEqual((rc, posts), (0, []))
            row = next(iter(led['rows'].values()))
            self.assertEqual((row['recovered'], row.get('unconfirmed'), row['filled'], row['cost_usd'], row['avg_px']), (True, None, 100, 0.6, 0.6))   # its real fill
            self.assertIn('already filled on Novig', led['last_skips'][0]['why'])

    def test_an_unreadable_fills_list_places_nothing(self):
        def http(method, url, headers, data):
            path, _, q = url.partition('?')
            if path.endswith('/v3/portfolio/fills') and 'outcome=' in q:
                return 503, {'code': 'UNAVAILABLE'}
            return no_reads(method, url, headers, data)
        with tempfile.TemporaryDirectory() as t:
            rc, led, posts = self._live(t, http)
            self.assertEqual((rc, posts), (0, []))
            self.assertEqual(led['rows'], {})
            self.assertIn('could not check Novig fills', led['last_skips'][0]['why'])


class Exchange:
    """Fake signed reads: GET /v3/orders/{id} and GET /v3/portfolio/fills?order={id}. `orders` maps id -> status (or a list of
    statuses, one per read), `fills` maps id -> fill rows (or a list of answers, one per read)."""
    def __init__(self, orders=None, fills=None, wrap=None, open_orders=None):
        self.orders, self.fills, self.wrap, self.open_orders, self.calls = dict(orders or {}), dict(fills or {}), wrap, list(open_orders or []), []

    @staticmethod
    def _next(v):
        return v.pop(0) if isinstance(v, list) and v and isinstance(v[0], (str, list)) else v

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url))
        assert method == 'GET', method                                # confirmation only reads
        assert headers['Novig-Signature'] and headers['Novig-Key-Id']
        path, _, q = url.partition('?')
        if path.endswith('/v3/account/geolocation'):
            return 200, GEO_OK
        if path.endswith('/v3/portfolio/fills') and 'outcome=' in q:
            return 200, {'items': []}
        if path.endswith('/v3/orders'):
            return 200, {'items': list(self.open_orders)}
        if '/v3/orders/' in path:
            oid = path.rsplit('/', 1)[1]
            if oid not in self.orders:
                return 404, {'code': 'ORDER_NOT_FOUND'}
            o = {'orderId': oid, 'status': self._next(self.orders[oid]), 'qty': 1, 'remaining': 0}
            return 200, ({self.wrap: o} if self.wrap else o)
        if path.endswith('/v3/portfolio/fills'):
            oid = dict(x.split('=') for x in q.split('&'))['order']
            items = self._next(self.fills.get(oid, []))
            return 200, ({self.wrap: {'items': items}} if self.wrap else {'items': items})
        return 404, {'code': 'NOT_FOUND'}


def fill(oid, qty, cost, fee=None):
    f = {'fillId': 'f-%s-%s' % (oid, qty), 'orderId': oid, 'qty': qty, 'cost': cost, 'taker': True, 'ts': 1}
    if fee is not None:
        f['fee'] = fee
    return f


class Confirm(unittest.TestCase):
    def reader(self, t, ex):
        from scripts.novig_bot.account import Reader
        return Reader({'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': _pem(t)}, ex)

    def confirm(self, ex, qty=1000, **kw):
        with tempfile.TemporaryDirectory() as t:
            return exec_live.confirm(self.reader(t, ex), 'o-1', qty, sleep=lambda s: None, **kw)

    def test_filled_reads_real_price_and_fee(self):
        ex = Exchange({'o-1': 'FILLED'}, {'o-1': [fill('o-1', 600, '3.48000', '0.07308'), fill('o-1', 400, '2.36000', '0.04838')]})
        r = self.confirm(ex)
        self.assertEqual((r['status'], r['filled']), ('FILLED', 1000))
        self.assertAlmostEqual(r['avg_px'], 0.584)                      # 100 x $5.84 / 1000 contracts
        self.assertAlmostEqual(r['avg_fee'], 0.012146)                  # 100 x $0.12146 / 1000, price units per contract
        self.assertEqual(r['cost_usd'], 5.96)

    def test_partial_cancel_rejected_and_management_key_shape(self):
        r = self.confirm(Exchange({'o-1': 'CANCELED'}, {'o-1': [fill('o-1', 250, '1.50000')]}, wrap='k'))
        self.assertEqual((r['status'], r['filled'], r['avg_fee'], r['cost_usd']), ('CANCELED', 250, 0.0, 1.5))   # no fee field: uncharged
        self.assertEqual(self.confirm(Exchange({'o-1': 'REJECTED'})), {'status': 'REJECTED', 'filled': 0, 'cost_usd': 0.0})
        self.assertEqual(self.confirm(Exchange({'o-1': 'CANCELED'}, {'o-1': []}))['filled'], 0)

    def test_unclear_stays_unconfirmed(self):
        self.assertIsNone(self.confirm(Exchange({'o-1': 'PENDING'}), polls=3))                        # never final
        self.assertIsNone(self.confirm(Exchange()))                                                    # cannot read the order
        self.assertIsNone(self.confirm(Exchange({'o-1': 'FILLED'}, {'o-1': [fill('o-1', 400, '2.4')]})))   # fills trail the status
        lag = Exchange({'o-1': 'CANCELED'}, {'o-1': [[fill('o-1', 100, '0.6')], [fill('o-1', 100, '0.6'), fill('o-1', 50, '0.3')]]})
        self.assertIsNone(self.confirm(lag))                                                           # two reads disagree
        self.assertIsNone(self.confirm(Exchange({'o-1': 'CANCELED'}, {'o-1': [fill('o-1', 1500, '9')]})))  # more than ordered

    def test_waits_for_a_final_status(self):
        ex = Exchange({'o-1': ['PENDING', 'PENDING', 'FILLED']}, {'o-1': [fill('o-1', 1000, '6')]})
        self.assertEqual(self.confirm(ex)['filled'], 1000)


class Audit(unittest.TestCase):
    """Bugs found in the Dec 22 2026 audit."""
    MKS = [market(), market(name='B B', mid='m2')]
    BOOKS = {'m1': book(under_bids=[('0.400', 100000)]), 'm2': book('m2', under_bids=[('0.400', 100000)])}
    PLAYS = [play(), play(pid='p2', name='B B')]

    def go(self, t, status=201, ans=None, http=None, plays=None, env=None, **kw):
        posts = []

        class R:
            status_code = status
            text = ''
            def json(self):
                return ans if ans is not None else {'orderId': 'o-1'}
        def post(*a, **k):
            posts.append(json.loads(k['data']))
            if status is None:
                raise OSError('timeout')
            return R()
        e = dict({'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': _pem(t), 'NOVIG_RUN_ID': 'r1'}, **(env or {}))
        rc, led = _run(t, plays or self.PLAYS, fetcher(self.MKS, self.BOOKS), live=True, env=e, cfg={'live_allowed': True}, post=post, http=http or no_reads, **kw)
        self.assertEqual(rc, 0)
        return led, posts

    def test_a_451_stops_every_signed_call_for_this_run(self):
        calls = []
        def http(method, url, headers, data):
            calls.append(url)
            return no_reads(method, url, headers, data)
        with tempfile.TemporaryDirectory() as t:
            led, posts = self.go(t, 451, {'code': 'RESTRICTED_NETWORK_REGION'}, http)
            self.assertEqual((len(posts), led['blocked']['code']), (1, 'RESTRICTED_NETWORK_REGION'))       # the second play is not tried
            self.assertEqual([r['attempts'] for r in led['rows'].values()], [0])                            # and no attempt is used up
            calls.clear()
            led, posts = self.go(t, 201, None, http)
            self.assertEqual((posts, calls), ([], []))                                                     # same run: nothing at all goes to Novig
            led, posts = self.go(t, 201, None, http, env={'NOVIG_RUN_ID': 'r2'})
            self.assertEqual(len(posts), 2); self.assertNotIn('blocked', led)                               # a new run (new server) tries again

    def test_a_451_on_a_read_places_nothing_and_turning_live_on_again_clears_it(self):
        def http(method, url, headers, data):
            return 451, {'code': 'GEOLOCATION_NOT_FOUND'}
        with tempfile.TemporaryDirectory() as t:
            led, posts = self.go(t, http=http)
            self.assertEqual((posts, led['blocked']['code']), ([], 'GEOLOCATION_NOT_FOUND'))
            led, posts = self.go(t, env={'NOVIG_SETTINGS_T': str(START + 1)})
            self.assertEqual(len(posts), 2)

    def test_503_is_not_a_bet_and_account_refusals_cost_no_attempt(self):
        for status, code in ((503, 'EXCHANGE_UNAVAILABLE'), (403, 'SCOPE_INSUFFICIENT'), (422, 'INSUFFICIENT_BALANCE')):
            with tempfile.TemporaryDirectory() as t:
                led, posts = self.go(t, status, {'code': code})
                (r,) = led['rows'].values()
                self.assertEqual((len(posts), r['filled'], r['attempts'], r.get('unconfirmed'), r['cost_usd']), (1, 0, 0, None, 0), code)
                self.assertNotIn('blocked', led)

    def test_an_order_with_no_answer_is_settled_by_the_outcomes_fills(self):
        for items, want in (([], 0), ([{'outcomeId': 'm1-over', 'orderId': 'x', 'qty': 500, 'cost': '2.90', 'fee': '0.07'}], 500)):
            with tempfile.TemporaryDirectory() as t:
                led, posts = self.go(t, None, plays=[play()])
                (r,) = led['rows'].values()
                self.assertTrue(r['unconfirmed']); self.assertTrue(r['client_id'])

                class Rd:
                    def outcome_fills(self, o):
                        return items
                self.assertEqual(engine.reconcile(led, Rd(), now=r['t'] + 10), 0)       # too soon to call it not placed
                self.assertEqual(engine.reconcile(led, Rd(), now=r['t'] + 300), 1)
                self.assertEqual((r['filled'], r.get('unconfirmed')), (want, None))

    def test_the_row_is_on_disk_before_the_order_is_sent(self):
        seen = []
        with tempfile.TemporaryDirectory() as t:
            def post(*a, **k):
                seen.append(L.load(os.path.join(t, 'ledger.json'))['rows'])
                raise KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                _run(t, [play()], fetcher(self.MKS, self.BOOKS), live=True, env={'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': _pem(t)},
                     cfg={'live_allowed': True}, post=post, http=no_reads)
        (r,) = seen[0].values()
        self.assertTrue(r['unconfirmed'])

    def test_live_turned_off_mid_pass_stops_the_next_order(self):
        import scripts.novig_bot.engine as E
        on = iter([True, False])
        real = E.run
        with tempfile.TemporaryDirectory() as t:
            E.run = lambda *a, **k: real(*a, live_check=lambda: next(on), **k)
            try:
                led, posts = self.go(t)
            finally:
                E.run = real
        self.assertEqual(len(posts), 1)
        self.assertIn('turned off', led['last_skips'][0]['why'])

    def test_the_same_prop_can_be_bought_in_a_later_game_and_old_rows_migrate(self):
        self.assertNotEqual(L.key('live', play()['prop'], START), L.key('live', play()['prop'], START + 3 * 86400))
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'l.json')
            row = {'mode': 'live', 'name': 'Jamal Murray', 'mkt': 'pts', 'line': 24.5, 'side': 'over', 'start': START}
            json.dump({'v': 1, 'rows': {'live|jamal murray|pts|24.5|over': row}}, open(p, 'w'))
            self.assertEqual(list(L.load(p)['rows']), [L.key('live', play()['prop'], START)])

    def test_loss_stop_counts_tonight_net_and_not_last_night(self):
        def rows(start, pnls):
            return {'x%d' % i: {'mode': 'live', 'settled': True, 'settled_at': START - 3600, 'start': start, 'pnl_usd': x} for i, x in enumerate(pnls)}
        for start, pnls, n in ((START - 86400, [-10] * 5, 2), (START - 7200, [-9.98] * 3, 0), (START - 7200, [-10, -10, -10, 9], 2)):
            with tempfile.TemporaryDirectory() as t:
                json.dump({'v': 1, 'rows': rows(start, pnls)}, open(os.path.join(t, 'ledger.json'), 'w'))
                _, posts = self.go(t)
                self.assertEqual(len(posts), n, pnls)

    def test_novig_name_alias_and_readable_block_code(self):
        self.assertEqual(len(M.find_markets([market(name='Alexandre Sarr')], 'Alex Sarr', 'pts', 24.5)), 1)
        from scripts.novig_bot.account import ReadError
        from scripts.novig_bot.safe_error import safe_error
        self.assertEqual(safe_error(ReadError('RESTRICTED_NETWORK_REGION', 451)), 'ReadError: RESTRICTED_NETWORK_REGION')


class LiveConfirm(unittest.TestCase):
    MKS = [market(fee={'preGame': {'coefficient': '0.03'}})]
    BOOKS = {'m1': book(under_bids=[('0.42', 100000)])}                # Over ask 0.58 + fee 0.0073 is under the logged 0.60

    class Resp:
        status_code = 201
        def json(self):
            return {'orderId': 'o-1'}

    def live(self, t, ex, posts):
        env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': _pem(t)}
        return _run(t, [play()], fetcher(self.MKS, self.BOOKS), live=True, env=env, cfg={'live_allowed': True}, http=ex,
                    post=lambda *a, **k: posts.append(1) or self.Resp())

    def test_order_is_confirmed_with_real_fills(self):
        posts = []
        with tempfile.TemporaryDirectory() as t:
            rc, led = self.live(t, Exchange({'o-1': 'CANCELED'}, {'o-1': [fill('o-1', 500, '2.90000', '0.07308')]}), posts)
            (row,) = led['rows'].values()
            self.assertEqual((rc, len(posts)), (0, 1))
            self.assertNotIn('unconfirmed', row)
            self.assertEqual((row['confirmed'], row['order_status'], row['filled'], row['cost_usd']), (True, 'CANCELED', 500, 2.97))
            self.assertAlmostEqual(row['avg_px'], 0.58)
            self.assertLess(row['filled'], row['qty'])                    # a partial fill: the caps now count $2.97, not the full order
            self.live(t, Exchange(), posts)
            self.assertEqual(len(posts), 1)                               # filled: never ordered again

    def test_unconfirmed_order_is_reconciled_next_run_and_settles_at_its_fill(self):
        posts = []
        with tempfile.TemporaryDirectory() as t:
            _, led = self.live(t, Exchange({'o-1': 'PENDING'}), posts)
            (row,) = led['rows'].values()
            self.assertTrue(row['unconfirmed'])
            ex = Exchange({'o-1': 'FILLED'}, {'o-1': [fill('o-1', row['qty'], '%.5f' % (row['qty'] * 0.57 / 100))]})
            _, led = self.live(t, ex, posts)
            (row,) = led['rows'].values()
            self.assertEqual((len(posts), row.get('unconfirmed'), row['confirmed']), (1, None, True))
            self.assertAlmostEqual(row['avg_px'], 0.57)
            L.settle(led, {'plays': {'p1': {'status': 'lost'}}}, 'live')
            self.assertAlmostEqual(row['pnl_usd'], -row['qty'] * 0.57 / 100, places=3)   # the real fill, not the 0.58 limit

    def test_bet_graded_before_it_was_confirmed_is_regraded_at_its_real_fill(self):
        from scripts.novig_bot import engine
        for got, want in ((600, 1), (0, 0)):                              # filled 600 of 1000, or nothing at all
            posts = []
            with tempfile.TemporaryDirectory() as t:
                _, led = self.live(t, Exchange({'o-1': 'PENDING'}), posts)
                (row,) = led['rows'].values()
                L.settle(led, {'plays': {'p1': {'status': 'lost'}}}, 'live')
                self.assertTrue(row['settled'] and row['unconfirmed'])
                worst = row['pnl_usd']
                state = dict(row)
                led = {'rows': {'k': state}}
                from scripts.novig_bot import exec_live
                with mock.patch.object(exec_live, 'confirm', return_value={'status': 'CANCELED', 'filled': got, 'cost_usd': round(got * .57 / 100, 2), 'avg_px': .57, 'avg_fee': 0.0}):
                    self.assertEqual(engine.reconcile(led, None), 1)
                self.assertNotIn('settled', state)
                L.settle(led, {'plays': {'p1': {'status': 'lost'}}}, 'live')
                self.assertEqual(bool(state.get('settled')), bool(want))
                if want:
                    self.assertAlmostEqual(state['pnl_usd'], -600 * .57 / 100, places=3)
                    self.assertGreater(state['pnl_usd'], worst)

    def test_rejected_ioc_frees_the_prop_for_a_retry(self):
        posts = []
        with tempfile.TemporaryDirectory() as t:
            _, led = self.live(t, Exchange({'o-1': 'REJECTED'}), posts)
            (row,) = led['rows'].values()
            self.assertEqual((row['filled'], row['cost_usd'], row['order_status']), (0, 0.0, 'REJECTED'))
            self.live(t, Exchange({'o-1': 'REJECTED'}), posts)
            self.assertEqual(len(posts), 2)                               # nothing filled: the next run may try again, up to the cap

    def test_maker_po_body_and_cancel_resting(self):
        from scripts.novig_bot import engine, exec_live
        # body_for includes ttl for PO and omits it for IOC
        b_po = exec_live.body_for('out-1', '0.535', 500, 'c-1', tif='PO', ttl_ms=300000)
        self.assertEqual((b_po['tif'], b_po['ttl']), ('PO', 300000))
        self.assertNotIn('ttl', exec_live.body_for('out-1', '0.535', 500, 'c-1', tif='IOC', ttl_ms=300000))
        # cancel_resting cancels PO orders inside T-2m or when halted, and confirms partial/zero fills
        deleted = []
        class FakeResp:
            status_code = 200
            def json(self): return {'status': 'CANCELED'}
        def fake_del(url, headers=None, timeout=15):
            deleted.append(url)
            return FakeResp()
        now = START - 3600
        led = {'rows': {
            'far': {'mode': 'live', 'unconfirmed': True, 'resting': True, 'tif': 'PO', 'order_id': 'o-far', 'start': now + 600, 'qty': 500, 'filled': 500, 'cost_usd': 2.68},
            'near': {'mode': 'live', 'unconfirmed': True, 'resting': True, 'tif': 'PO', 'order_id': 'o-near', 'start': now + 90, 'qty': 500, 'filled': 500, 'cost_usd': 2.68},
        }}
        from cryptography.hazmat.primitives.asymmetric import ed25519
        k = ed25519.Ed25519PrivateKey.generate()
        cl = (k, 'key-1')
        with mock.patch.object(exec_live, 'confirm', return_value={'status': 'CANCELED', 'filled': 0, 'cost_usd': 0.0}):
            n = engine.cancel_resting(led, cl, 'https://api.paper.novig.com', None, CFG, now, halted=False, delete=fake_del, sleep=lambda _: None)
        self.assertEqual(n, 1)
        self.assertEqual(deleted, ['https://api.paper.novig.com/v3/orders/o-near'])
        self.assertFalse(led['rows']['near'].get('unconfirmed'))
        self.assertFalse(led['rows']['near'].get('resting'))
        self.assertEqual(led['rows']['near']['filled'], 0)
        self.assertTrue(led['rows']['far'].get('resting'))            # far-from-tip stays resting
        # When halted (e.g. kill switch or live turned off), cancel_resting cancels even far-from-tip resting orders
        with mock.patch.object(exec_live, 'confirm', return_value={'status': 'CANCELED', 'filled': 200, 'cost_usd': 1.07, 'avg_px': 0.535, 'avg_fee': 0.0}):
            n2 = engine.cancel_resting(led, cl, 'https://api.paper.novig.com', None, CFG, now, halted=True, delete=fake_del, sleep=lambda _: None)
        self.assertEqual(n2, 1)
        self.assertEqual(deleted[-1], 'https://api.paper.novig.com/v3/orders/o-far')
        self.assertEqual((led['rows']['far']['filled'], led['rows']['far']['cost_usd'], led['rows']['far']['avg_fee']), (200, 1.07, 0.0))
        self.assertFalse(led['rows']['far'].get('resting'))

    def test_cancel_resting_stops_on_451_and_saves_state(self):
        from scripts.novig_bot import engine, exec_live
        from cryptography.hazmat.primitives.asymmetric import ed25519
        cl = (ed25519.Ed25519PrivateKey.generate(), 'key-1')
        deleted = []
        class Resp451:
            status_code = 451
            def json(self): return {'code': 'RESTRICTED_NETWORK_REGION'}
        class FakeReader:
            blocked = None
        now = START - 60
        led = {'rows': {
            'a': {'mode': 'live', 'unconfirmed': True, 'resting': True, 'tif': 'PO', 'order_id': 'o-1', 'start': START, 'qty': 500, 'filled': 500},
            'b': {'mode': 'live', 'unconfirmed': True, 'resting': True, 'tif': 'PO', 'order_id': 'o-2', 'start': START, 'qty': 500, 'filled': 500},
        }}
        rd = FakeReader()
        n = engine.cancel_resting(led, cl, 'https://api.paper.novig.com', rd, CFG, now, halted=True,
                                  delete=lambda u, **kw: deleted.append(u) or Resp451(), sleep=lambda _: None)
        self.assertEqual((n, len(deleted), rd.blocked), (0, 1, 'RESTRICTED_NETWORK_REGION'))

    def test_open_order_on_novig_without_ledger_row_blocks_duplicate_order(self):
        posts = []
        ex = Exchange(open_orders=[{'orderId': 'o-rest', 'outcomeId': 'm1-over', 'tif': 'PO', 'qty': 800, 'remaining': 800, 'price': '0.575'}])
        with tempfile.TemporaryDirectory() as t:
            rc, led = self.live(t, ex, posts)
            self.assertEqual((rc, posts), (0, []))
            (row,) = led['rows'].values()
            self.assertEqual((row['recovered'], row['resting'], row['unconfirmed'], row['order_id'], row['filled']), (True, True, True, 'o-rest', 800))
            self.assertIn('already resting on Novig', led['last_skips'][0]['why'])

    def test_edge_mult_requires_positive_edge_for_overlap_and_checks_depth_avg(self):
        cfg = C.load(None, {})
        cfg['edge_sizing'] = {'enabled': True, 't15': 0.03, 't20': 0.05, 'max_mult': 2.0}
        cfg['caps_units']['per_play'] = 2.0
        cfg['caps']['max_per_play_usd'] = 20.0
        p_both = play(rules=['nba-m6-edge', 'nba-7preset'], first={'price': {'p': 0.55}, 'fair': 0.55})
        # Overlap with non-positive or thin (<1.5%) net edge stays 1.0x; >=1.5% net edge bumps to 1.5x
        self.assertEqual(engine.edge_mult(cfg, p_both, 'fair', 0.55, [(0.56, 1000)], lambda _p: 0.0), 1.0)
        self.assertEqual(engine.edge_mult(cfg, p_both, 'logged', 0.55, [(0.50, 1000)], lambda _p: 0.0), 1.0)
        self.assertEqual(engine.edge_mult(cfg, p_both, 'fair', 0.55, [(0.54, 1000)], lambda _p: 0.0), 1.0)
        self.assertEqual(engine.edge_mult(cfg, p_both, 'fair', 0.55, [(0.535, 1000)], lambda _p: 0.0), 1.5)
        # Thin top level (+6% edge for 10 contracts = $5) followed by huge level at +1% edge:
        # avg edge drops below 3%, so decide() downsizes from 2.0x to 1.0x (not $20 into thin edge)
        p_solo = play(rules=['nba-m6-edge'], first={'price': {'p': 0.55}, 'fair': 0.56})
        mks = [market()]
        bks = {'m1': book(under_bids=[('0.500', 10), ('0.450', 100000)])}     # asks: 0.500 (qty 10, +6% edge) then 0.550 (+1% edge)
        with tempfile.TemporaryDirectory() as t:
            _, led = _run(t, [p_solo], fetcher(mks, bks), cfg={'edge_sizing': {'enabled': True, 't15': 0.03, 't20': 0.05, 'max_mult': 2.0}, 'caps_units': {'per_play': 2.0, 'per_market': 2.0}})
            (row,) = led['rows'].values()
            self.assertEqual(row['size_mult'], 1.0)
            self.assertLessEqual(row['cost_usd'], 10.05)

    def test_maker_min_edge_separates_po_from_ioc(self):
        # Fair = 0.60, trigger min_edge = 0.02 (IOC ceiling = 0.58), maker min_edge = 0.01 (PO ceiling = 0.59).
        # Best ask = 0.595: too expensive for IOC (0.595 + fee > 0.58), so it falls back to PO bidding 0.590 (1 tick under ask, +1.0% zero-fee edge).
        p = play(p=0.58, rules=['nba-m6-edge'])
        p['first']['fair'] = 0.60
        p['first']['fairMean'] = 0.60
        mks = [market()]
        bks = {'m1': book(under_bids=[('0.405', 10000)])}     # best ask = 1 - 0.405 = 0.595
        with tempfile.TemporaryDirectory() as t:
            _, led = _run(t, [p], fetcher(mks, bks), cfg={
                'triggers': {'m6_edge': {'enabled': True, 'markets': ['pts'], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.02}},
                'maker': {'enabled': True, 'max_over_ceiling': 0.04, 'cancel_before_start_s': 120, 'min_ttl_s': 60, 'min_edge': 0.01},
            })
            (row,) = led['rows'].values()
            self.assertEqual(row['tif'], 'PO')
            self.assertAlmostEqual(row['limit'], 0.59, places=4)
            self.assertAlmostEqual(row['p_ceiling'], 0.59, places=4)
            self.assertAlmostEqual(row['min_edge'], 0.01, places=4)
            self.assertAlmostEqual(row['net'], 0.01, places=4)
            self.assertEqual(row['avg_fee'], 0.0)

    def test_dust_ioc_ask_falls_back_to_po(self):
        # Only 39 contracts ($0.21) on ask at 0.525 under ceiling -> reject <$1 IOC dust fill and rest a full-size PO bid instead.
        p = play(p=0.525, rules=['nba-m6-edge'])
        p['first']['fair'] = 0.56
        p['first']['fairMean'] = 0.56
        mks = [market()]
        bks = {'m1': book(under_bids=[('0.475', 39)])}     # best ask = 0.525, qty = 39 (~$0.21 dust)
        with tempfile.TemporaryDirectory() as t:
            _, led = _run(t, [p], fetcher(mks, bks), cfg={
                'triggers': {'m6_edge': {'enabled': True, 'markets': ['pts'], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.02}},
                'maker': {'enabled': True, 'max_over_ceiling': 0.04, 'cancel_before_start_s': 120, 'min_ttl_s': 60, 'min_edge': 0.01},
            })
            (row,) = led['rows'].values()
            self.assertEqual(row['tif'], 'PO')
            self.assertGreaterEqual(row['cost_usd'], 9.0)

    def test_nba_steam_and_passed_pinnacle_sourcing(self):
        from scripts.novig_bot import pool as P
        cfg = C.load('novig-bot/config.json', {})
        now = START - 3600
        # 1) NBA Over Steam in v2_passed: Exchange 0.52 vs Pinnacle 0.46 (+6% steam >= 4%) -> qualifies as nba_steam
        steam_over = {'id': 'p|nba|steam', 'sport': 'nba', 'kind': 'prop', 'status': 'open', 'start': START,
                      'prop': {'name': 'Jamal Murray', 'mkt': 'pts', 'line': 24.5, 'side': 'over'},
                      'first': {'price': {'p': 0.50}, 'refs': [{'n': 'Exchange', 'p': 0.52}, {'n': 'Pinnacle', 'p': 0.46}]}}
        # 2) NBA Under with Ex > Pin -> must NOT qualify as nba_steam (Overs only)
        steam_under = {'id': 'p|nba|under', 'sport': 'nba', 'kind': 'prop', 'status': 'open', 'start': START,
                       'prop': {'name': 'Jamal Murray', 'mkt': 'pts', 'line': 24.5, 'side': 'under'},
                       'first': {'price': {'p': 0.50}, 'refs': [{'n': 'Exchange', 'p': 0.52}, {'n': 'Pinnacle', 'p': 0.46}]}}
        # 3) CBB Total in v2_passed with Pinnacle 0.56 -> qualifies as cbb_book with _pin_fair = 0.56
        cbb_tot = {'id': 'b|cbb|tot', 'sport': 'cbb', 'kind': 'book', 'status': 'open', 'start': START,
                   'game': {'gk': 'cbb:9', 'away': 'DUKE', 'home': 'UNC', 'm': 'tot', 'side': 'under', 'line': 145.5},
                   'first': {'price': {'p': 0.52}, 'refs': [{'n': 'Pinnacle', 'p': 0.56}, {'n': 'Exchange', 'p': 0.53}]}}
        # 4) NFL rec_yd Over in v2_passed with Pinnacle 0.58 -> qualifies as nfl_prop with _min_edge=0.025
        nfl_rec = {'id': 'p|nfl|recyd', 'sport': 'nfl', 'kind': 'prop', 'status': 'open', 'start': START,
                   'prop': {'name': 'Mike Evans', 'mkt': 'rec_yd', 'line': 65.5, 'side': 'over'},
                   'first': {'price': {'p': 0.53}, 'refs': [{'n': 'Pinnacle', 'p': 0.58}]}}
        # 5) NFL rush_yd Over in v2_passed -> filtered out (only Unders + rec_yd/pass_yd from v2_passed)
        nfl_rush = {'id': 'p|nfl|rush', 'sport': 'nfl', 'kind': 'prop', 'status': 'open', 'start': START,
                    'prop': {'name': 'Bucky Irving', 'mkt': 'rush_yd', 'line': 65.5, 'side': 'over'},
                    'first': {'price': {'p': 0.53}, 'refs': [{'n': 'Pinnacle', 'p': 0.58}]}}
        passed_doc = {'plays': {x['id']: x for x in (steam_over, steam_under, cbb_tot, nfl_rec, nfl_rush)}}
        extra = P.extra_plays({'plays': {}}, cfg, now, passed_doc=passed_doc)
        ids = {p['id']: p for p in extra}
        self.assertEqual(set(ids.keys()), {'p|nba|steam', 'p|nfl|recyd'})
        self.assertEqual(P.trigger_of(ids['p|nba|steam']), 'nba_steam')
        self.assertEqual(ids['p|nfl|recyd']['_min_edge'], 0.025)
        cfg_cbb = dict(cfg, triggers=dict(cfg['triggers'], cbb_book={'enabled': True, 'min_edge': 0.02}))
        ids_cbb = {p['id']: p for p in P.extra_plays({'plays': {}}, cfg_cbb, now, passed_doc=passed_doc)}
        self.assertEqual(ids_cbb['b|cbb|tot']['_pin_fair'], 0.56)
        # Rebounds excluded from nba_steam; m6_high selects m6Edge >= 4% on pts/reb/3pm only
        steam_reb = {'id': 'p|nba|steam_reb', 'sport': 'nba', 'kind': 'prop', 'start': START, 'status': 'open',
                     'prop': {'name': 'Player R', 'gid': 'g1', 'mkt': 'reb', 'line': 7.5, 'side': 'over'},
                     'first': {'price': {'p': 0.50}, 'refs': [{'n': 'Exchange', 'p': 0.55}, {'n': 'Pinnacle', 'p': 0.49}]}}
        m6h_pts = {'id': 'p|nba|m6h_pts', 'sport': 'nba', 'kind': 'prop', 'start': START, 'status': 'open',
                   'prop': {'name': 'Player M', 'gid': 'g1', 'mkt': 'pts', 'line': 18.5, 'side': 'over'},
                   'first': {'price': {'p': 0.50}, 'm6Edge': 0.045, 'm6Fair': 0.56, 'fairMean': 0.55, 'refs': []}}
        m6h_ast = {'id': 'p|nba|m6h_ast', 'sport': 'nba', 'kind': 'prop', 'start': START, 'status': 'open',
                   'prop': {'name': 'Player A', 'gid': 'g1', 'mkt': 'ast', 'line': 4.5, 'side': 'over'},
                   'first': {'price': {'p': 0.50}, 'm6Edge': 0.06, 'm6Fair': 0.58, 'refs': []}}
        m6h_low = {'id': 'p|nba|m6h_low', 'sport': 'nba', 'kind': 'prop', 'start': START, 'status': 'open',
                   'prop': {'name': 'Player L', 'gid': 'g1', 'mkt': 'pts', 'line': 14.5, 'side': 'over'},
                   'first': {'price': {'p': 0.50}, 'm6Edge': 0.03, 'm6Fair': 0.54, 'refs': []}}
        extra2 = P.extra_plays({'plays': {}}, cfg, now, passed_doc={'plays': {x['id']: x for x in (steam_reb, m6h_pts, m6h_ast, m6h_low)}})
        self.assertEqual([p['id'] for p in extra2], ['p|nba|m6h_pts'])
        self.assertEqual(P.trigger_of(extra2[0]), 'm6_high')
        # Verify nba_steam IOC executes up to ex + max_slip (0.52 + 0.015 = 0.535) and skips if ask > 0.535
        mks = [market()]
        bks = {'m1': book(under_bids=[('0.475', 10000)])}     # best ask = 0.525 (+fee ~0.5325 <= 0.535) -> IOC order!
        cat = engine.Catalog(engine.C.PAPER, fetch=fetcher(mks, bks), pace=0.0)
        row = engine.decide(ids['p|nba|steam'], 'nba_steam', cfg, {'rows': {}}, cat, now, 'dry', None)
        self.assertEqual((row['action'], row['trigger'], row['tif'], row['ceiling_src']), ('order', 'nba_steam', 'IOC', 'steam'))
        self.assertAlmostEqual(row['p_ceiling'], 0.535, places=4)
        # If ask already ran to 0.545 (> 0.535 ceiling), refuse to chase (skip, no PO)
        cat_hi = engine.Catalog(engine.C.PAPER, fetch=fetcher(mks, {'m1': book(under_bids=[('0.455', 10000)])}), pace=0.0)
        row_hi = engine.decide(ids['p|nba|steam'], 'nba_steam', cfg, {'rows': {}}, cat_hi, now, 'dry', None)
        self.assertEqual(row_hi['action'], 'skip')


class Settle(unittest.TestCase):
    def test_pnl_in_cents(self):
        led = {'rows': {'a': {'mode': 'live', 'play_id': 'p1', 'filled': 1000, 'avg_px': 0.4, 'avg_fee': 0.0, 'cost_usd': 4.0, 'trigger': 'rule_c'},
                        'b': {'mode': 'live', 'play_id': 'p2', 'filled': 1000, 'avg_px': 0.4, 'avg_fee': 0.0, 'limit': 0.5, 'unconfirmed': True,
                              'cost_usd': 5.0, 'trigger': 'rule_c'}}}
        L.settle(led, {'plays': {'p1': {'status': 'won'}, 'p2': {'status': 'lost'}}}, 'live')
        self.assertAlmostEqual(led['rows']['a']['pnl_usd'], 6.0)         # 1000 contracts x 0.6 x 1 cent
        self.assertAlmostEqual(led['rows']['b']['pnl_usd'], -5.0)        # unconfirmed: the limit price, the worst case


if __name__ == '__main__':
    unittest.main()

"""The Novig bot's dry run inside the NBA recorder's T-15 lock (scripts/novig_bot/at_lock.py, nba/scripts/lock_v2_plays.py). No network."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

from scripts.novig_bot import at_lock, ledger as L

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'nba', 'scripts'))
import lock_v2_plays  # noqa: E402

START = 2000000000
EVENT = {'eventId': 'ev1', 'description': 'A @ B', 'status': 'OPEN_PREGAME', 'startsTs': START * 1000}
MARKET = {'marketId': 'm1', 'description': 'Jamal Murray 24.5 POINTS', 'marketType': 'POINTS', 'strike': '24.5', 'status': 'OPEN',
          'fee': {'preGame': {'coefficient': '0.03'}},
          'outcomes': [{'outcomeId': 'm1-over', 'side': 'OVER'}, {'outcomeId': 'm1-under', 'side': 'UNDER'}]}
BOOK = {'marketId': 'm1', 'orders': {'m1-over': [], 'm1-under': [{'price': '0.42', 'qty': 100000}]}}     # Over ask 0.58


def play(pid='p1', p=0.6, start=START):
    return {'id': pid, 'kind': 'prop', 'sport': 'nba', 'rule': 'nba-m6-edge', 'firstSeen': 1796000000, 'status': 'open', 'start': start,
            'first': {'price': {'p': p}}, 'prop': {'name': 'Jamal Murray', 'mkt': 'pts', 'line': 24.5, 'side': 'over', 'pid': 'jm'}}


def fetcher(calls):
    def fetch(url):
        calls.append(url)
        assert url.startswith('https://api.novig.com/v3/public/catalog/'), url      # keyless public reads on the real books, nothing else
        if '/events?' in url:
            return {'items': [EVENT]}
        if '/markets?' in url:
            return {'items': [MARKET]}
        return BOOK
    return fetch


def write_plays(d, *plays):
    p = os.path.join(d, 'v2_plays.json')
    with open(p, 'w') as f:
        json.dump({'plays': {x['id']: x for x in plays}}, f)
    return p


class Run(unittest.TestCase):
    def test_prices_a_play_dry_and_times_it(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, 'novig', 'bot_dry_ledger.json')
            poll_t = time.time() - 3
            out = at_lock.run(write_plays(d, play()), poll_t, state, fetch=fetcher(calls), official_fn=lambda doc: set(doc['plays']),
                              now=START - 20 * 60, pace=0)
            (row,) = L.load(state)['rows'].values()
        self.assertEqual(out, 'novig dry: 1 would-buy, 0 skips')
        self.assertEqual((row['mode'], row['at'], row['filled'], row['limit'], row['poll_t']), ('dry', 'lock', 0, 0.58, int(poll_t)))
        self.assertGreater(row['dry_qty'], 0)
        self.assertGreaterEqual(row['quote_s'], 3)                 # seconds from the lock poll to the price check
        self.assertLess(row['quote_s'], 60)
        self.assertTrue(calls)

    def test_a_row_rewritten_this_pass_is_stamped_again(self):
        # Dec 21 2026: refused live orders were retried, the engine rewrote their rows, and the speed stamp from the first try was lost.
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, 'novig', 'bot_dry_ledger.json')
            kw = dict(fetch=fetcher([]), official_fn=lambda doc: set(doc['plays']), pace=0)
            at_lock.run(write_plays(d, play()), time.time(), state, now=START - 20 * 60, **kw)
            led = L.load(state)
            (k,) = led['rows']
            t1 = START - 10 * 60
            led['rows'][k].pop('quote_s')
            L.save(state, led)
            real = at_lock.engine.run
            def rewrite(args, **ekw):                                           # the engine rewrites the row at t1, as a live retry does
                rc = real(args, **ekw)
                l2 = L.load(args.state); l2['rows'][k] = dict(l2['rows'][k], t=int(t1), attempts=2); l2['rows'][k].pop('quote_s', None); L.save(args.state, l2)
                return rc
            with mock.patch.object(at_lock.engine, 'run', rewrite):
                at_lock.run(write_plays(d, play()), t1 - 5, state, now=t1, **kw)
            self.assertEqual(L.load(state)['rows'][k]['poll_t'], int(t1 - 5))
            self.assertIn('quote_s', L.load(state)['rows'][k])
            led = L.load(state); led['rows'][k].pop('quote_s'); L.save(state, led)
            at_lock.run(write_plays(d, play()), t1 + 55, state, now=t1 + 60, **kw)   # a later pass that did not touch it leaves it alone
            self.assertNotIn('quote_s', L.load(state)['rows'][k])

    def test_never_live_even_with_keys_in_the_environment(self):
        calls = []
        env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': '/nope.pem', 'NOVIG_ALLOW_PRODUCTION': '1'}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, env):
            with mock.patch('scripts.novig_bot.exec_live.place', side_effect=AssertionError('placed an order')) as place:
                state = os.path.join(d, 'l.json')
                at_lock.run(write_plays(d, play()), time.time(), state, fetch=fetcher(calls), official_fn=lambda doc: set(doc['plays']),
                            now=START - 20 * 60, pace=0)
                place.assert_not_called()
            self.assertFalse(at_lock._Args('a', 'b', 'c').live)
            self.assertEqual({r['mode'] for r in L.load(state)['rows'].values()}, {'dry'})

    def test_a_play_is_logged_once_and_a_price_above_the_logged_one_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, 'l.json')
            kw = dict(fetch=fetcher([]), official_fn=lambda doc: set(doc['plays']), now=START - 20 * 60, pace=0)
            at_lock.run(write_plays(d, play()), time.time(), state, **kw)
            out = at_lock.run(write_plays(d, play()), time.time(), state, **kw)        # next poll: already handled
            self.assertEqual(out, 'novig dry: 0 would-buy, 1 skips')
            out = at_lock.run(write_plays(d, play('p2', p=0.55, start=START + 7200)), time.time(), os.path.join(d, 'l2.json'), **kw)
            self.assertEqual(out, 'novig dry: 0 would-buy, 1 skips')                    # 0.58 + fee is over the logged 0.55

    def test_thread_writes_under_nba_data_and_leaves_no_copy(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, 'nba-data')
            os.makedirs(root)
            src = write_plays(d, play())
            seen = {}

            def fake_run(plays, poll_t, state, config, pool=None):
                seen.update(plays=plays, exists=os.path.isfile(plays), state=state, config=config)
                return 'novig dry: 0 would-buy, 0 skips'
            with mock.patch.object(at_lock, 'run', fake_run):
                th = at_lock.start(src, 123, root, d)
                os.remove(src)                                      # the lock deletes its temp dir right away; the copy must survive
                self.assertEqual(at_lock.finish(th), 'novig dry: 0 would-buy, 0 skips')
            self.assertTrue(seen['exists'])
            self.assertFalse(seen['plays'].startswith(root))       # the copy never sits inside nba-data, so it is never committed
            self.assertFalse(os.path.exists(seen['plays']))
            self.assertEqual(seen['state'], os.path.join(root, 'novig', 'bot_dry_ledger.json'))
            self.assertEqual(seen['config'], os.path.join(d, 'novig-bot', 'config.json'))
            self.assertIsNone(at_lock.start(src, 123, root, d))      # no ledger: nothing to do
            self.assertIsNone(at_lock.start(src, 123, None, d))

    def test_a_crash_or_a_hang_never_reaches_the_lock(self):
        with tempfile.TemporaryDirectory() as d:
            src = write_plays(d, play())
            with mock.patch.object(at_lock, 'run', side_effect=SystemExit(3)):
                self.assertIn('novig dry skipped SystemExit', at_lock.finish(at_lock.start(src, 1, d, d)))
            gate = __import__('threading').Event()
            with mock.patch.object(at_lock, 'run', lambda *a, **k: gate.wait(5) or 'late'):
                th = at_lock.start(src, 1, d, d)
                self.assertEqual(at_lock.finish(th, timeout=0.05), 'novig still running after 0s')
                gate.set()
                th.join(5)


class Hook(unittest.TestCase):
    def test_off_switch_no_log_path_and_import_failure_return_none(self):
        with tempfile.TemporaryDirectory() as d:
            src = write_plays(d, play())
            self.assertIsNone(lock_v2_plays._novig_dry_start(src, 1, None, d))
            with mock.patch.dict(os.environ, {'NOVIG_DRY_AT_LOCK': '0'}):
                self.assertIsNone(lock_v2_plays._novig_dry_start(src, 1, os.path.join(d, 'v2_nba_locks.jsonl'), d))
            with mock.patch.object(at_lock, 'start', side_effect=ImportError('no module')):
                self.assertIsNone(lock_v2_plays._novig_dry_start(src, 1, os.path.join(d, 'v2_nba_locks.jsonl'), d))
            lock_v2_plays._novig_dry_finish(None)

    def test_hook_starts_on_the_nba_data_root(self):
        with tempfile.TemporaryDirectory() as d:
            src = write_plays(d, play())
            with mock.patch.object(at_lock, 'start', return_value=None) as st:
                lock_v2_plays._novig_dry_start(src, 77, os.path.join(d, 'nba-data', 'v2_nba_locks.jsonl'), d)
            st.assert_called_once_with(src, 77, os.path.join(d, 'nba-data'), d)

    def test_runner_checks_out_what_the_bot_imports(self):
        ws = os.path.join(os.path.dirname(__file__), '..')
        for f in lock_v2_plays.NOVIG_NEEDED:
            self.assertTrue(os.path.isfile(os.path.join(ws, f)), f)
        with open(os.path.join(ws, '.github', 'workflows', 'nba-snapshots.yml')) as f:
            wf = f.read()
        for d in ('/scripts/novig_bot/', '/scripts/polymarket_bot/', '/novig-bot/config.json'):
            self.assertIn(d, wf)


if __name__ == '__main__':
    unittest.main()


class LiveSwitches(unittest.TestCase):
    """Live at the lock needs the owner's variable and both secrets here, then live_allowed and NOVIG_ALLOW_PRODUCTION in the engine."""
    def test_live_wanted_needs_the_variable_and_both_secrets(self):
        full = {'NOVIG_LIVE': '1', 'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': 'not-a-real-key'}   # any non-blank text; a PEM header here trips check_secrets
        self.assertTrue(at_lock.live_wanted(full))
        for k in full:
            self.assertFalse(at_lock.live_wanted({x: v for x, v in full.items() if x != k}), k)
        self.assertFalse(at_lock.live_wanted(dict(full, NOVIG_LIVE='true')), 'only the exact value 1 turns it on')
        self.assertFalse(at_lock.live_wanted(dict(full, NOVIG_KEY_PEM='  ')))

    def test_the_key_file_is_private(self):
        with tempfile.TemporaryDirectory() as d:
            path = at_lock._key_file('PEM', d)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(open(path).read(), 'PEM\n')

    def test_switches_on_without_allow_production_places_nothing_and_says_so(self):
        env = {'NOVIG_LIVE': '1', 'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': 'PEM', 'NOVIG_ALLOW_PRODUCTION': ''}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, env), \
                mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 1}), \
                mock.patch.object(at_lock.S, 'read_firestore', return_value=None):
            src = write_plays(d, play())
            out = at_lock.finish(at_lock.start(src, 1, d, d))           # the engine refuses the production host before any network read
            self.assertIn('novig live refused', out)
            self.assertFalse(os.path.exists(os.path.join(d, at_lock.LIVE_LEDGER)))
            self.assertFalse(os.path.exists(os.path.join(d, at_lock.LEDGER)))

    def test_geo_note(self):
        now = 1_800_000_000
        iso = lambda t: __import__('datetime').datetime.fromtimestamp(t, __import__('datetime').timezone.utc).isoformat().replace('+00:00', 'Z')
        self.assertIsNone(at_lock.geo_note({'code': None, 'expiresAt': iso(now + 48 * 3600)}, now))
        self.assertIn('expires in 5.0 h', at_lock.geo_note({'code': None, 'expiresAt': iso(now + 5 * 3600)}, now))
        self.assertIn('GEOLOCATION_EXPIRED', at_lock.geo_note({'code': 'GEOLOCATION_EXPIRED', 'expiresAt': None}, now))
        self.assertIn('no location pass', at_lock.geo_note({'code': None, 'expiresAt': None}, now))


    def test_settings_off_or_unreadable_places_no_live_order(self):
        env = {'NOVIG_LIVE': '1', 'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': 'PEM', 'NOVIG_ALLOW_PRODUCTION': '1'}
        for st, why in ((None, 'settings unreadable'), ({'live': False, 'unit_usd': 5.0, 't': 1}, 'turned off')):
            with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, env), \
                    mock.patch.object(at_lock.S, 'read_remote', return_value=st), \
                    mock.patch.object(at_lock, 'run', return_value='novig dry: 0 would-buy, 0 skips') as r:
                src = write_plays(d, play())
                out = at_lock.finish(at_lock.start(src, 1, d, d))
                self.assertIn('live off: ' + why, out)
                self.assertNotIn('live_env', r.call_args.kwargs)
                self.assertFalse(os.path.exists(os.path.join(d, at_lock.LIVE_LEDGER)))

    def test_live_config_sets_the_unit_through_the_bankroll(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, 'c.json')
            with open(cfg, 'w') as f:
                json.dump({'unit_pct': 0.01, 'bankroll_usd': 1000}, f)
            self.assertEqual(json.load(open(at_lock.live_config(cfg, d, 5.0)))['bankroll_usd'], 500.0)


class SkipLog(unittest.TestCase):
    def test_reasons_survive_later_passes(self):
        led = {'rows': {}, 'last_skips': [{'play_id': 'a', 'why': 'price rule: ask above logged', 'best_ask': 0.61, 'name': 'X'},
                                          {'play_id': 'b', 'why': 'already handled'}]}
        at_lock.keep_skips(led, 100)
        led['last_skips'] = [{'play_id': 'a', 'why': 'outside the time window (1 min to start)'}]
        at_lock.keep_skips(led, 400)
        e = led['skip_log']['a']
        self.assertEqual((e['first_t'], e['last_t'], e['best_ask']), (100, 400, 0.61))
        self.assertEqual(e['whys'], ['price rule: ask above logged', 'outside the time window'])
        self.assertNotIn('b', led['skip_log'])

    def test_bounded(self):
        led = {'rows': {}, 'last_skips': [{'play_id': str(i), 'why': 'x'} for i in range(at_lock.SKIP_LOG_MAX + 5)]}
        at_lock.keep_skips(led, 1)
        self.assertEqual(len(led['skip_log']), at_lock.SKIP_LOG_MAX)

    def test_window_reaches_late_locks(self):
        from scripts.novig_bot import config as C
        self.assertLessEqual(C.load(None, {})['min_minutes_before_start'], 4)


class LiveConfig(unittest.TestCase):
    def test_keeps_the_repo_settings_and_only_turns_live_allowed_on(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'c.json')
            json.dump({'live_allowed': False, 'kill_switch': True, 'bankroll_usd': 500}, open(src, 'w'))
            out = json.load(open(at_lock.live_config(src, d)))
            self.assertEqual(out, {'live_allowed': True, 'kill_switch': True, 'bankroll_usd': 500})
            self.assertEqual(json.load(open(at_lock.live_config(None, d))), {'live_allowed': True})


def q(pid, name, fair, rule='nba-m6-edge', gid='g1', start=START, mkt='pts', line=24.5, side='over'):
    """One qualifier, as novigPool writes it."""
    return {'id': pid, 'kind': 'prop', 'sport': 'nba', 'rule': rule, 'status': 'open', 'start': start, 'first': {'price': {'p': 0.5}, 'fair': fair},
            'prop': {'pid': pid, 'gid': gid, 'name': name, 'mkt': mkt, 'line': line, 'side': side}}


def books(plays, asks):
    """Novig's books: one market per qualifier, its Over asked at asks[id]."""
    ev = {}
    for p in plays:
        ev.setdefault((p['prop']['gid'], p['start']), []).append(p)

    def fetch(url):
        if '/events?' in url:
            return {'items': [{'eventId': g, 'description': 'A @ B', 'status': 'OPEN_PREGAME', 'startsTs': st * 1000} for g, st in ev]}
        if '/markets?' in url:
            gid = url.split('event=')[1].split('&')[0]
            return {'items': [{'marketId': p['id'], 'description': '%s 24.5 POINTS' % p['prop']['name'], 'marketType': 'POINTS', 'strike': '24.5', 'status': 'OPEN',
                               'fee': {'preGame': {'coefficient': '0.03'}}, 'outcomes': [{'outcomeId': p['id'] + '-o', 'side': 'OVER'}, {'outcomeId': p['id'] + '-u', 'side': 'UNDER'}]}
                              for (g, _), ps in ev.items() if g == gid for p in ps]}
        pid = url.split('/markets/')[1].split('/')[0]
        return {'marketId': pid, 'orders': {pid + '-o': [], pid + '-u': [{'price': '%.2f' % (1 - asks[pid]), 'qty': 100000}]}}
    return fetch


class BestPrice(unittest.TestCase):
    """Either rule, best Novig price first (pool.py, owner's decision Dec 22 2026)."""
    def go(self, d, pool, asks, now=START - 800, **kw):
        state = os.path.join(d, 'l.json')
        at_lock.run(write_plays(d), now, state, fetch=books(pool, asks), official_fn=lambda doc: self.fail('the page list must not be read'), now=now, pace=0, pool=pool, **kw)
        led = L.load(state)
        return [r['play_id'] for r in led['rows'].values()], {r['play_id']: r['why'] for r in led['last_skips']}, led

    def test_a_better_priced_7_presets_play_beats_m6(self):
        pool = [q('m1', 'A A', 0.55), q('m2', 'B B', 0.56), q('p1', 'C C', 0.60, 'nba-7preset')]
        with tempfile.TemporaryDirectory() as d:
            got, skips, led = self.go(d, pool, {'m1': .50, 'm2': .50, 'p1': .50})
        self.assertEqual(sorted(got), ['m2', 'p1'])
        self.assertEqual(skips, {'m1': '2 plays already bought in this game'})
        r = next(x for x in led['rows'].values() if x['play_id'] == 'p1')
        self.assertEqual((r['trigger'], r['rule'], r['gid'], r['ceiling_src']), ('preset7', 'nba-7preset', 'g1', 'fair'))
        self.assertAlmostEqual(r['net'], 0.60 - 0.50 - 0.03 * 0.25, places=4)
        self.assertEqual(float(led['skip_log']['m1']['best_ask']), 0.5)

    def test_never_past_the_buffer_and_the_fee_counts(self):
        with tempfile.TemporaryDirectory() as d:
            got, skips, _ = self.go(d, [q('a', 'A A', 0.50), q('b', 'B B', 0.51)], {'a': .50, 'b': .50})     # cost 0.5075: 0.75 pt over and 0.25 pt under fair
        self.assertEqual(got, ['b'])
        self.assertEqual(skips['a'], 'no ask at or under the fair price')

    def test_first_order_night(self):
        # Retired (empty set by default); when patched on for a night, nothing inside the limit picks the closest to fair once.
        from unittest import mock
        self.assertEqual(at_lock.engine.FIRST_ORDER_NIGHTS, set())
        night = at_lock.engine.night_of(START)
        pool = [q('a', 'A A', 0.47), q('b', 'B B', 0.48), q('c', 'C C', 0.40)]         # cost 0.5075: 3.75, 2.75 and 10.75 pt over
        asks, now = {'a': .50, 'b': .50, 'c': .50}, START - 800
        fn = lambda pp, t, state, cfg, pool=None: at_lock.run(pp, t, state, cfg, fetch=books(pool, asks), now=t, pace=0, pool=pool)

        def pick(d, t, pool=pool):
            src = write_plays(d)
            json.dump({'t': int(t), 'games': {'g1': {'start': START, 'plays': pool}}}, open(os.path.join(os.path.dirname(src), 'novig_pool.json'), 'w'))
            out = os.path.join(d, 'picks.json')
            at_lock.pick(src, t, d, d, out, run_fn=fn)
            return [p['id'] for p in json.load(open(out))]
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(pick(d, now), [])                                         # any other night: the 1 pt limit stands
        with mock.patch.object(at_lock.engine, 'FIRST_ORDER_NIGHTS', {night}):
            with tempfile.TemporaryDirectory() as d:
                self.assertEqual(pick(d, now), ['b'])
                self.assertEqual(pick(d, now + 300), ['b'])                            # one at a time
                r = list(L.load(os.path.join(d, at_lock.LEDGER))['rows'].values())[0]
                self.assertEqual((r['ceiling_src'], r['p_ceiling']), (at_lock.engine.FIRST_ORDER, 0.58))
                self.assertAlmostEqual(r['net'], 0.48 - 0.5075, places=4)
                got, _, led = self.go(os.path.join(d), [dict(pool[1], first_order=True), pool[0]], asks)
                self.assertEqual(got, ['b'])
            with tempfile.TemporaryDirectory() as d:                                   # something is inside the limit: no extra
                asks['u'] = .50
                self.assertEqual(pick(d, now, pool + [q('u', 'U U', 0.55)]), ['u'])
            for row, want in (({'filled': 900}, []), ({'filled': 0, 'unconfirmed': True}, []), ({'filled': 0, 'failed': True}, ['b'])):
                with tempfile.TemporaryDirectory() as d:                               # a live bet already in tonight closes it; a refused one does not
                    os.makedirs(os.path.join(d, 'novig'))
                    L.save(os.path.join(d, at_lock.LIVE_LEDGER), {'v': 1, 'rows': {'x': dict(row, mode='live', start=START - 3600)}})
                    self.assertEqual(pick(d, now), want, row)

    def test_a_play_under_fair_goes_before_one_inside_the_buffer(self):
        pool = [q('o', 'A A', 0.50), q('u1', 'B B', 0.55), q('u2', 'C C', 0.52)]
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, 'cfg.json')
            json.dump({'fair_buffer': 0.01}, open(cfg, 'w'))
            got, skips, _ = self.go(d, pool, {'o': .50, 'u1': .50, 'u2': .50}, config=cfg)
        self.assertEqual(sorted(got), ['u1', 'u2'])
        self.assertEqual(skips, {'o': '2 plays already bought in this game'})

    def test_pick_uses_settings_unit_usd(self):
        pool = [q('u1', 'P.J. Washington', 0.55)]
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            json.dump({'live': True, 'unit_usd': 5.0, 't': 100}, open(os.path.join(d, 'novig', 'settings.json'), 'w'))
            src = write_plays(d)
            json.dump({'t': int(START - 800), 'games': {'g1': {'start': START, 'plays': pool}}}, open(os.path.join(os.path.dirname(src), 'novig_pool.json'), 'w'))
            out = os.path.join(d, 'picks.json')
            fn = lambda pp, t, state, cfg, pool=None: at_lock.run(pp, t, state, cfg, fetch=books(pool, {'u1': .50}), now=t, pace=0, pool=pool)
            at_lock.pick(src, START - 800, d, d, out, run_fn=fn)
            rows = list(L.load(os.path.join(d, at_lock.LEDGER))['rows'].values())
            self.assertEqual(len(rows), 1)
            self.assertLessEqual(rows[0]['cost_usd'], 5.01)

    def test_equity_unit_compounds_from_wallet(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            json.dump({'total_equity_usd': 250.0}, open(os.path.join(d, at_lock.WALLET_FILE), 'w'))
            self.assertEqual(at_lock.equity_unit({'equity_unit_pct': 0.03}, d), 7.5)
            json.dump({'total_equity_usd': 20.0}, open(os.path.join(d, at_lock.WALLET_FILE), 'w'))
            self.assertEqual(at_lock.equity_unit({'equity_unit_pct': 0.03}, d), 1.0)     # $1 floor
            self.assertIsNone(at_lock.equity_unit({'equity_unit_pct': None}, d))

    def test_one_per_player_across_rules_and_the_better_price_wins(self):
        pool = [q('m1', 'A A', 0.55), dict(q('p1', 'A A', 0.60, 'nba-7preset'))]
        pool[1]['prop'] = dict(pool[1]['prop'], line=24.5, name='A A Jr.')
        with tempfile.TemporaryDirectory() as d:
            got, skips, _ = self.go(d, [pool[0], q('x', 'Z Z', 0.52)], {'m1': .50, 'x': .50})
            self.assertEqual(got, ['m1', 'x'])
        from scripts.novig_bot import pool as P
        led = {'rows': {'k': {'mode': 'live', 'start': START, 'name': 'A. A', 'filled': 5, 'event_id': 'e'}}}
        self.assertIn('player', P.full(led, 'live', q('z', 'A A', .6), 'other'))

    def test_ten_a_night_in_tip_order(self):
        pool = [q('g%dp%d' % (g, i), 'P%s %s' % ('abcdefg'[g], 'xyz'[i]), 0.6, gid='g%d' % g, start=START + g) for g in range(6) for i in range(3)]
        with tempfile.TemporaryDirectory() as d:
            got, skips, _ = self.go(d, pool, {p['id']: .50 for p in pool})
        self.assertEqual(len(got), 10)
        self.assertEqual({x[:2] for x in got}, {'g0', 'g1', 'g2', 'g3', 'g4'})
        self.assertEqual(skips['g5p0'], 'already at 10 plays tonight')

    def test_later_polls_hold_the_slots(self):
        pool = [q('a', 'A A', 0.6), q('b', 'B B', 0.6), q('c', 'C C', 0.7)]
        with tempfile.TemporaryDirectory() as d:
            self.go(d, pool, {'a': .50, 'b': .50, 'c': .80})
            got, skips, _ = self.go(d, pool, {'a': .50, 'b': .50, 'c': .50}, now=START - 500)
        self.assertEqual(sorted(got), ['a', 'b'])
        self.assertEqual(skips['c'], '2 plays already bought in this game')

    def test_a_refused_order_holds_no_slot_and_an_unanswered_one_does(self):
        from scripts.novig_bot import pool as P
        rows = lambda **k: {'rows': {str(i): dict({'mode': 'live', 'start': START, 'name': 'N%d' % i, 'gid': 'g1'}, **k) for i in range(2)}}
        self.assertIsNone(P.full(rows(filled=0, failed=True), 'live', q('z', 'Z Z', .6), None))
        self.assertIn('already bought in this game', P.full(rows(unconfirmed=True, filled=0), 'live', q('z', 'Z Z', .6), None))
        self.assertIsNone(P.full(rows(filled=3), 'dry', q('z', 'Z Z', .6), None), 'live bets do not fill dry slots')

    def test_no_list_buys_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            got, _, _ = self.go(d, [], {})
        self.assertEqual(got, [])

    def test_a_trigger_that_is_off_never_trades(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, 'c.json')
            json.dump({'triggers': {'preset7': {'enabled': False}}}, open(c, 'w'))
            got, _, _ = self.go(d, [q('m', 'A A', .6), q('p', 'B B', .6, 'nba-7preset')], {'m': .5, 'p': .5}, config=c)
        self.assertEqual(got, ['m'])

    def test_the_list_is_frozen_at_a_games_first_poll(self):
        from scripts.novig_bot import pool as P
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'novig', 'qualifiers.jsonl')
            one = {'t': 1, 'games': {'g1': {'start': START, 'plays': [q('a', 'A A', .6)]}, 'g2': {'start': START, 'plays': []}}}
            two = {'t': 2, 'games': {'g1': {'start': START, 'plays': [q('b', 'B B', .6)]}, 'g2': {'start': START, 'plays': [q('c', 'C C', .6)]},
                                     'g3': {'start': START + 60, 'plays': [q('d', 'D D', .6)]}}}
            self.assertEqual([p['id'] for p in P.freeze(f, one, START - 900)], ['a'])
            open(f, 'a').write('{"torn')
            self.assertEqual([p['id'] for p in P.freeze(f, two, START - 600)], ['a', 'd'])
            self.assertEqual([p['id'] for p in P.freeze(f, None, START - 500)], ['a', 'd'], 'a poll with no list keeps the frozen ones')
            self.assertEqual([p['id'] for p in P.freeze(f, None, START + 1)], ['d'], 'tipped games drop out')

    def test_caps_match_the_page(self):
        from scripts.novig_bot import pool as P
        js = open(os.path.join(os.path.dirname(__file__), '..', 'sharp-money', 'v2', 'gates.js')).read()
        num = lambda k: int(__import__('re').search(r'\b%s: (\d+)' % k, js).group(1))
        self.assertEqual((P.NIGHT_MAX, P.GAME_MAX), (num('SHARED_CAP'), num('SHARED_PER_GAME')))

    def test_a_bet_the_page_cut_settles_from_the_passed_ledger(self):
        past = int(time.time()) - 8 * 3600
        row = {'mode': 'live', 'play_id': 'cut', 'name': 'A A', 'mkt': 'pts', 'line': 24.5, 'side': 'over', 'start': past, 'filled': 1000, 'avg_px': .5, 'avg_fee': .0075, 'limit': .5}
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, 'live.json')
            L.save(state, {'rows': {L.key('live', row, past): row}})
            src = write_plays(d)
            json.dump({'plays': {'other-id': dict(q('x', 'A A', .6, start=past + 60), status='won'), 'n': {'sport': 'nfl', 'status': 'won'}}}, open(os.path.join(d, 'v2_passed.json'), 'w'))
            at_lock.settle_live(src, state)
            (r,) = L.load(state)['rows'].values()
        self.assertEqual((r['result'], r['pnl_usd']), ('won', 4.925))

    def test_the_lock_picks_and_the_bot_gets_only_the_picks(self):
        pool = [q('a', 'A A', .6), q('b', 'B B', .58, 'nba-7preset'), q('c', 'C C', .55), q('d', 'D D', .505)]
        asks = {'a': .50, 'b': .50, 'c': .50, 'd': .50}
        now = START - 800
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as root:
            src, out = write_plays(d, play()), os.path.join(d, 'picks.json')
            os.makedirs(os.path.join(d, 'novig-bot'))
            json.dump({'kill_switch': True, 'bankroll_usd': 1000}, open(os.path.join(d, 'novig-bot', 'config.json'), 'w'))
            json.dump({'t': now, 'games': {'g1': {'start': START, 'plays': pool}}}, open(os.path.join(d, 'novig_pool.json'), 'w'))
            fn = lambda pl, t, st, cfg, pool: at_lock.run(pl, t, st, cfg, fetch=books(pool, asks), now=now, pace=0, pool=pool)
            self.assertEqual(at_lock.pick(src, now, root, d, out, run_fn=fn), out)
            P = json.load(open(out))
            self.assertEqual([p['id'] for p in P], ['a', 'b'], 'the kill switch stops bets, not the record')
            self.assertEqual(P[0]['first']['price'], {'am': -103, 'p': 0.5075, 'book': 'Novig', 'ask': 0.5, 'fee': 0.0075, 'kal': False})
            self.assertEqual(P[0]['first']['us'], {'p': 0.5})
            os.remove(os.path.join(d, 'novig_pool.json'))
            at_lock.pick(src, now + 60, root, d, out, run_fn=fn)
            self.assertEqual([p['id'] for p in json.load(open(out))], ['a', 'b'], 'the picks stand on later polls')
            with mock.patch.object(at_lock, 'run', return_value='ok') as r:
                at_lock.finish(at_lock.start(src, now, root, d))
                self.assertEqual([p['id'] for p in r.call_args.kwargs['pool']], ['a', 'b'])
            at_lock.pick(src, now, root, d, out, run_fn=mock.Mock(side_effect=SystemExit(1)))
            self.assertTrue(at_lock._running.acquire(blocking=False)); at_lock._running.release()

    def test_american(self):
        self.assertEqual([at_lock._american(x) for x in (.5, .6, .4)], [-100, -150, 150])

    def test_markets_limit_in_the_config_is_honoured(self):
        from scripts.novig_bot import pool as P
        cfg = {'triggers': {'m6_edge': {'enabled': True, 'markets': ['pts']}}}
        self.assertEqual([p['id'] for p, _ in P.plays([q('a', 'A A', .6), q('b', 'B B', .6, mkt='reb')], cfg)], ['a'])

    def test_a_lost_passed_row_is_put_back_once(self):
        from scripts.novig_bot import pool as P
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'novig', 'qualifiers.jsonl')
            rows = [q(x, x + ' X', .6) for x in ('lost', 'inplays', 'tomb', 'kept')]
            P.freeze(f, {'t': 1, 'games': {'g1': {'start': START, 'plays': rows}}}, START - 900)
            json.dump({'plays': {'inplays': {}}}, open(os.path.join(d, 'v2_plays.json'), 'w'))
            json.dump({'v': 1, 'plays': {'kept': {'status': 'won'}}, 'merged': {'tomb': 'kept'}}, open(os.path.join(d, 'v2_passed.json'), 'w'))
            self.assertEqual(P.restore(f, d, START + 9), 1)
            led = json.load(open(os.path.join(d, 'v2_passed.json')))
            self.assertEqual((sorted(led['plays']), led['plays']['kept'], led['merged']), (['kept', 'lost'], {'status': 'won'}, {'tomb': 'kept'}))
            self.assertEqual(P.restore(f, d, START + 9), 0)
            self.assertEqual(P.restore(f, d, START + 4 * 86400), 0, 'only recent nights')
            self.assertEqual(P.restore(os.path.join(d, 'none'), d, START), 0)


class LostLedger(unittest.TestCase):
    """A recorder run that dies after its orders and before its commit: the next run must not buy two more in the same game."""
    def go(self, fills, fail=False):
        from scripts.novig_bot import engine, exec_live, account
        pool = [q(x, x.upper() + ' X', .60) for x in 'abcd']
        asks = {'a': .65, 'b': .55, 'c': .50, 'd': .50}
        asked, sent = [], []

        class Rd:
            blocked = None
            def __init__(self, *a): pass
            def geolocation(self): return {'code': None, 'expiresAt': None}
            def outcome_fills(self, oid):
                asked.append(oid)
                if fail:
                    raise account.ReadError('timeout')
                return [{'qty': 1000, 'cost': '5.00', 'fee': '0.07'}] if oid in fills else []

        def place(cl, host, oid, price, qty, post=None, client_id=None):
            sent.append(oid)
            return {}, 201, {'orderId': 'o' + oid}
        env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': '/x', 'NOVIG_ALLOW_PRODUCTION': '1', 'NOVIG_RUN_ID': 'r2'}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(account, 'Reader', Rd), mock.patch.object(account, 'snapshot', return_value={}), \
                mock.patch.object(exec_live, 'client', return_value=None), mock.patch.object(exec_live, 'place', place), \
                mock.patch.object(exec_live, 'confirm', return_value={'status': 'FILLED', 'filled': 900, 'avg_px': .5, 'avg_fee': .0075, 'cost_usd': 4.57}):
            c = os.path.join(d, 'c.json'); json.dump({'live_allowed': True, 'bankroll_usd': 500}, open(c, 'w'))
            state = os.path.join(d, 'live.json')
            for i in range(2):
                at_lock.run(write_plays(d), START - 700, state, config=c, fetch=books(pool, asks), now=START - 700, pace=0, live_env=env, pool=pool)
            return sent, asked, L.load(state)

    def test_lost_bets_are_put_back_before_slots_are_counted(self):
        sent, asked, led = self.go({'a-o', 'b-o'})               # a now costs more than fair, b ranks last: both still hold their slots
        self.assertEqual(sent, [])
        self.assertEqual(sorted((r['play_id'], r['filled'], r['cost_usd'], r['avg_px'], r['recovered']) for r in led['rows'].values()),
                         [('a', 1000, 5.07, 0.5, True), ('b', 1000, 5.07, 0.5, True)])
        self.assertEqual(len(asked), 4, 'asked once per outcome in a run')

    def test_nothing_lost_buys_the_best_two(self):
        sent, asked, led = self.go(set())
        self.assertEqual(sent, ['c-o', 'd-o'])
        self.assertEqual(len(led['rows']), 2)

    def test_unreadable_fills_buy_nothing(self):
        sent, asked, led = self.go(set(), fail=True)
        self.assertEqual((sent, led['rows']), ([], {}))
        self.assertIn('could not check Novig fills', led['last_skips'][-1]['why'])

    def test_lost_open_po_order_is_recovered_before_slots_are_counted(self):
        from scripts.novig_bot import account, exec_live
        pool = [q(x, x.upper() + ' X', .60) for x in 'abc']
        asks = {'a': .62, 'b': .50, 'c': .50}
        sent = []

        class Rd:
            blocked = None
            def __init__(self, *a): pass
            def geolocation(self): return {'code': None, 'expiresAt': None}
            def outcome_fills(self, oid): return []
            def open_orders(self):
                return [{'orderId': 'o-rest-a', 'outcomeId': 'a-o', 'tif': 'PO', 'qty': 800, 'remaining': 800, 'price': '0.600'}]

        def place(cl, host, oid, price, qty, post=None, client_id=None, **kw):
            sent.append(oid)
            return {}, 201, {'orderId': 'o' + oid}
        env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PATH': '/x', 'NOVIG_ALLOW_PRODUCTION': '1', 'NOVIG_RUN_ID': 'r3'}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(account, 'Reader', Rd), mock.patch.object(account, 'snapshot', return_value={}), \
                mock.patch.object(exec_live, 'client', return_value=None), mock.patch.object(exec_live, 'place', place), \
                mock.patch.object(exec_live, 'confirm', return_value={'status': 'FILLED', 'filled': 900, 'avg_px': .5, 'avg_fee': .0075, 'cost_usd': 4.57}):
            c = os.path.join(d, 'c.json'); json.dump({'live_allowed': True, 'bankroll_usd': 500}, open(c, 'w'))
            state = os.path.join(d, 'live.json')
            at_lock.run(write_plays(d), START - 700, state, config=c, fetch=books(pool, asks), now=START - 700, pace=0, live_env=env, pool=pool)
            led = L.load(state)
        self.assertEqual(len(sent), 1, 'recovered resting PO occupies 1 of the 2 game slots')
        rec = next(r for r in led['rows'].values() if r['play_id'] == 'a')
        self.assertEqual((rec['recovered'], rec['resting'], rec['order_id']), (True, True, 'o-rest-a'))


class RestingMaintenance(unittest.TestCase):
    def test_ioc_outranks_po_even_when_po_has_higher_zero_fee_net(self):
        # Play p_ioc: fair 0.56, ask 0.545 + 0.0074 fee = 0.5524 (IOC, net +0.0076)
        # Play p_po:  fair 0.56, ask 0.555 + 0.0074 fee = 0.5624 > 0.56 (PO bid at 0.550, $0 fee, net +0.0100)
        # Play p_ioc2: fair 0.57, ask 0.550 + 0.0074 fee = 0.5574 (IOC, net +0.0126)
        pool = [q('p_ioc', 'A A', 0.56), q('p_po', 'B B', 0.56), q('p_ioc2', 'C C', 0.57)]
        asks = {'p_ioc': .545, 'p_po': .555, 'p_ioc2': .550}
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, 'c.json')
            json.dump({'maker': {'enabled': True, 'max_over_ceiling': 0.04, 'cancel_before_start_s': 120, 'min_ttl_s': 60}}, open(cfg, 'w'))
            state = os.path.join(d, 'l.json')
            at_lock.run(write_plays(d), START - 800, state, config=cfg, fetch=books(pool, asks), now=START - 800, pace=0, pool=pool)
            rows = L.load(state)['rows'].values()
            got = sorted(r['play_id'] for r in rows)
        self.assertEqual(got, ['p_ioc', 'p_ioc2'])

    def test_maintain_live_cancels_on_live_off_and_reconciles_after_tip(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        pem = ed25519.Ed25519PrivateKey.generate().private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': pem, 'NOVIG_ALLOW_PRODUCTION': '1', 'GITHUB_RUN_ID': 'r1'}
        deleted = []
        class Resp200:
            status_code = 200
            def json(self): return {'status': 'CANCELED'}
        def fake_http(method, url, headers, data):
            if '/v3/orders/o-live-off' in url:
                return 200, {'orderId': 'o-live-off', 'status': 'CANCELED', 'qty': 500, 'remaining': 500}
            if '/v3/orders/o-post-tip' in url:
                return 200, {'orderId': 'o-post-tip', 'status': 'FILLED', 'qty': 500, 'remaining': 0}
            if '/v3/portfolio/fills' in url and 'order=o-post-tip' in url:
                return 200, {'items': [{'orderId': 'o-post-tip', 'qty': 500, 'cost': '2.65', 'fee': '0.00'}]}
            if '/v3/portfolio/fills' in url:
                return 200, {'items': []}
            return 404, {'code': 'NOT_FOUND'}
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            live_state = os.path.join(d, at_lock.LIVE_LEDGER)
            # Case 1: live turned off with a far-from-tip resting PO order -> cancel immediately
            L.save(live_state, {'v': 1, 'rows': {
                'live|2033-05-18|a a|pts|24.5|over': {'mode': 'live', 'play_id': 'p1', 'name': 'A A', 'mkt': 'pts', 'line': 24.5, 'side': 'over',
                                                      'start': START, 'tif': 'PO', 'order_id': 'o-live-off', 'qty': 500, 'filled': 500, 'unconfirmed': True, 'resting': True}
            }})
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': False, 'unit_usd': 5.0, 't': 10}):
                out = at_lock.maintain_live(d, now=START - 1200, environ=env, http=fake_http, delete=lambda u, **k: deleted.append(u) or Resp200(), sleep=lambda _: None)
            self.assertIn('canceled 1 resting', out)
            self.assertEqual(len(deleted), 1)
            (r1,) = L.load(live_state)['rows'].values()
            self.assertEqual((r1['filled'], r1.get('resting'), r1.get('unconfirmed')), (0, None, None))

            # Case 2: after last game tips (tips_soon is False), maintain_live reconciles resting PO fill
            L.save(live_state, {'v': 1, 'rows': {
                'live|2033-05-18|b b|pts|24.5|over': {'mode': 'live', 'play_id': 'p2', 'name': 'B B', 'mkt': 'pts', 'line': 24.5, 'side': 'over',
                                                      'start': START, 'tif': 'PO', 'order_id': 'o-post-tip', 'qty': 500, 'filled': 500, 'unconfirmed': True, 'resting': True}
            }})
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 10}):
                out2 = at_lock.maintain_live(d, now=START + 300, environ=env, http=fake_http, delete=lambda u, **k: Resp200(), sleep=lambda _: None)
            self.assertIsNotNone(out2)
            (r2,) = L.load(live_state)['rows'].values()
            self.assertEqual((r2['filled'], r2['avg_px'], r2['avg_fee'], r2.get('resting'), r2.get('unconfirmed')), (500, 0.53, 0.0, None, None))

    def test_trade_extra_writes_snapshot_and_calls_run(self):
        nfl_play = {'id': 'p|nfl-1', 'sport': 'nfl', 'kind': 'prop', 'status': 'open', 'start': START,
                    'prop': {'name': 'Josh Allen', 'mkt': 'pass_td', 'line': 1.5, 'side': 'over'},
                    'first': {'price': {'p': 0.56}, 'fairMean': 0.59}}
        doc = {'plays': {'p|nfl-1': nfl_play}}
        seen = {}
        def fake_run(snap, t, state, cfg_live, live_env=None, pool=None):
            with open(snap) as f:
                seen['snap'] = json.load(f)
            seen['pool'] = [p['id'] for p in (pool or [])]
            return 'novig extra: ok'
        env = {'NOVIG_LIVE': '1', 'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': 'PEM\n', 'NOVIG_ALLOW_PRODUCTION': '1'}
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 10}), \
                 mock.patch.object(at_lock.S, 'read_firestore', return_value=None), \
                 mock.patch.object(at_lock, 'run', side_effect=fake_run):
                out = at_lock.trade_extra(d, config='novig-bot/config.json', now=START - 3600, environ=env, fetch=lambda _: doc)
        self.assertEqual(out, 'novig extra: ok')
        self.assertEqual(seen['pool'], ['p|nfl-1'])
        self.assertIn('p|nfl-1', seen['snap']['plays'])

    def test_capture_closes_records_midpoint(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            live_state = os.path.join(d, at_lock.LIVE_LEDGER)
            L.save(live_state, {'v': 1, 'rows': {
                'live|2033-05-18|a a|pts|24.5|over': {
                    'mode': 'live', 'play_id': 'p1', 'name': 'A A', 'mkt': 'pts', 'line': 24.5, 'side': 'over',
                    'start': START, 'market_id': 'm-close', 'outcome_id': 'o-buy', 'filled': 500, 'avg_px': 0.52, 'avg_fee': 0.0075
                }
            }})
            # Other side best bid 0.44 -> our best ask 0.56; our best bid 0.54 -> midpoint 0.55
            fake_bk = {'orders': {'o-buy': [{'price': '0.540', 'qty': 1000}], 'o-other': [{'price': '0.440', 'qty': 1000}]}}
            urls = []
            def fake_fetch(url):
                urls.append(url)
                return fake_bk
            out = at_lock.capture_closes(d, now=START - 120, fetch=fake_fetch)
            self.assertEqual(out, 'novig closes: captured 1')
            self.assertEqual(urls, ['https://api.novig.com/v3/public/catalog/markets/m-close/book'])
            (r,) = L.load(live_state)['rows'].values()
            self.assertEqual((r['close_px'], r['close_src']), (0.55, 'novig_book'))

    def test_trade_extra_settles_graded_live_rows_between_locks(self):
        env = {'NOVIG_LIVE': '1', 'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': 'PEM\n', 'NOVIG_ALLOW_PRODUCTION': '1'}
        doc = {'plays': {'p|nba-won': {'id': 'p|nba-won', 'sport': 'nba', 'kind': 'prop', 'status': 'won', 'start': START - 7200}}}
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            live_state = os.path.join(d, at_lock.LIVE_LEDGER)
            L.save(live_state, {'v': 1, 'rows': {
                'live|2033-05-18|a a|pra|21.5|under': {
                    'mode': 'live', 'play_id': 'p|nba-won', 'name': 'A A', 'mkt': 'pra', 'line': 21.5, 'side': 'under',
                    'start': START - 7200, 'filled': 2000, 'avg_px': 0.5, 'avg_fee': 0.0, 'cost_usd': 10.0, 'trigger': 'preset7'
                }
            }})
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 10}):
                out = at_lock.trade_extra(d, config='novig-bot/config.json', now=START, environ=env, fetch=lambda _: doc)
            self.assertEqual(out, 'novig settle: 1 settled')
            (r,) = L.load(live_state)['rows'].values()
            self.assertEqual((r['settled'], r['result'], r['pnl_usd']), (True, 'won', 10.0))

    def test_maintain_live_cancels_on_adverse_price_drop(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        pem = ed25519.Ed25519PrivateKey.generate().private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        env = {'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': pem, 'NOVIG_ALLOW_PRODUCTION': '1', 'GITHUB_RUN_ID': 'r1'}
        deleted = []
        class Resp200:
            status_code = 200
            def json(self): return {'status': 'CANCELED'}
        def fake_http(method, url, headers, data):
            if '/v3/orders/o-adv' in url:
                st = 'CANCELED' if deleted else 'OPEN'
                return 200, {'orderId': 'o-adv', 'status': st, 'qty': 500, 'remaining': 500}
            if '/v3/orders/o-filled-early' in url:
                return 200, {'orderId': 'o-filled-early', 'status': 'FILLED', 'qty': 500, 'remaining': 0}
            if '/v3/portfolio/fills' in url and 'order=o-filled-early' in url:
                return 200, {'items': [{'orderId': 'o-filled-early', 'qty': 500, 'cost': '3.025', 'fee': '0.00'}]}
            return 200, {'items': []}
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            live_state = os.path.join(d, at_lock.LIVE_LEDGER)
            L.save(live_state, {'v': 1, 'rows': {
                'live|2033-05-18|a a|pts|24.5|over': {
                    'mode': 'live', 'play_id': 'p1', 'name': 'A A', 'mkt': 'pts', 'line': 24.5, 'side': 'over',
                    'start': START, 'tif': 'PO', 'order_id': 'o-adv', 'market_id': 'm-adv', 'outcome_id': 'o-buy',
                    'limit': 0.55, 'qty': 500, 'filled': 500, 'unconfirmed': True, 'resting': True
                }
            }})
            # 1) Healthy book (mid 0.56 >= bid 0.55) far from tip -> still OPEN, NOT canceled
            bk_ok = {'orders': {'o-buy': [{'price': '0.550', 'qty': 500}], 'o-other': [{'price': '0.430', 'qty': 500}]}}
            bk_urls = []
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 10}):
                out0 = at_lock.maintain_live(d, now=START - 1800, environ=env, http=fake_http,
                                             delete=lambda u, **k: deleted.append(u) or Resp200(), sleep=lambda _: None,
                                             book_fetch=lambda u: bk_urls.append(u) or bk_ok)
            self.assertIsNone(out0)
            self.assertEqual(len(deleted), 0)
            self.assertEqual(bk_urls, ['https://api.novig.com/v3/public/catalog/markets/m-adv/book'])
            # 2) Adverse book move (other bid 0.47 -> ask 0.53; our side bid 0.51 -> mid 0.52 < 0.55) -> CANCELED immediately!
            bk_bad = {'orders': {'o-buy': [{'price': '0.510', 'qty': 500}], 'o-other': [{'price': '0.470', 'qty': 500}]}}
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 10}):
                out1 = at_lock.maintain_live(d, now=START - 1800, environ=env, http=fake_http,
                                             delete=lambda u, **k: deleted.append(u) or Resp200(), sleep=lambda _: None, book_fetch=lambda _u: bk_bad)
            self.assertIn('canceled 1 resting', out1)
            self.assertEqual(len(deleted), 1)
            (r1,) = L.load(live_state)['rows'].values()
            self.assertIn('adverse_price', r1.get('cancel_reason', ''))
            # 3) Resting PO order that gets FILLED 2 hours before kickoff -> confirmed immediately on next poll!
            L.save(live_state, {'v': 1, 'rows': {
                'live|2033-05-18|c c|rec|3.5|under': {
                    'mode': 'live', 'play_id': 'p3', 'name': 'C C', 'mkt': 'rec', 'line': 3.5, 'side': 'under',
                    'start': START, 'tif': 'PO', 'order_id': 'o-filled-early', 'market_id': 'm-fill', 'outcome_id': 'o-buy',
                    'limit': 0.605, 'qty': 500, 'filled': 500, 'unconfirmed': True, 'resting': True
                }
            }})
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 10}):
                out2 = at_lock.maintain_live(d, now=START - 7200, environ=env, http=fake_http,
                                             delete=lambda u, **k: Resp200(), sleep=lambda _: None, book_fetch=lambda _u: bk_ok)
            self.assertIn('confirmed 1', out2)
            (r2,) = L.load(live_state)['rows'].values()
            self.assertEqual((r2['filled'], r2.get('resting'), r2.get('unconfirmed')), (500, None, None))

    def test_fast_settle_espn_books_and_nba_props(self):
        env = {'NOVIG_LIVE': '1', 'NOVIG_KEY_ID': 'k', 'NOVIG_KEY_PEM': 'PEM\n', 'NOVIG_ALLOW_PRODUCTION': '1'}
        def fake_espn(url):
            if 'mens-college-basketball/scoreboard' in url:
                return {'events': [{'competitions': [{
                    'status': {'type': {'state': 'post', 'completed': True}},
                    'competitors': [
                        {'homeAway': 'away', 'score': '82', 'team': {'abbreviation': 'ORE', 'location': 'Oregon'}},
                        {'homeAway': 'home', 'score': '88', 'team': {'abbreviation': 'OSU', 'location': 'Ohio State'}},
                    ]
                }]}]}
            if 'college-football/scoreboard' in url:
                return {'events': [{'competitions': [{
                    'status': {'type': {'state': 'in', 'completed': False}},
                    'competitors': [
                        {'homeAway': 'away', 'score': '27', 'team': {'abbreviation': 'PSU', 'location': 'Penn State'}},
                        {'homeAway': 'home', 'score': '20', 'team': {'abbreviation': 'UK', 'location': 'Kentucky'}},
                    ]
                }]}]}
            if 'nba/summary?event=401910223' in url:
                return {
                    'header': {'competitions': [{'status': {'type': {'state': 'post', 'completed': True}}}]},
                    'boxscore': {'players': [{'statistics': [{
                        'keys': ['minutes', 'points', 'rebounds', 'assists'],
                        'athletes': [
                            {'athlete': {'id': '3917376'}, 'didNotPlay': False, 'stats': ['34', '28', '6', '5']},
                            {'athlete': {'id': '1'}, 'didNotPlay': False, 'stats': ['180', '10', '5', '5']},
                        ]
                    }]}]}
                }
            return {}
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'novig'))
            live_state = os.path.join(d, at_lock.LIVE_LEDGER)
            L.save(live_state, {'v': 1, 'rows': {
                'live|2033-05-18|game|cbb:301581|tot|over': {
                    'mode': 'live', 'play_id': 'b1', 'kind': 'book', 'sport': 'cbb', 'name': 'Over 160.5',
                    'mkt': 'tot', 'line': 160.5, 'side': 'over', 'away': 'ORE', 'home': 'OSU',
                    'start': START - 7200, 'filled': 2000, 'avg_px': 0.50, 'avg_fee': 0.0, 'cost_usd': 10.0
                },
                'live|2033-05-18|game|cfb:310338|ml|home': {
                    'mode': 'live', 'play_id': 'b2', 'kind': 'book', 'sport': 'cfb', 'name': 'Kentucky to win',
                    'mkt': 'ml', 'line': None, 'side': 'home', 'away': 'PSU', 'home': 'UK',
                    'start': START - 7200, 'filled': 1900, 'avg_px': 0.55, 'avg_fee': 0.0, 'cost_usd': 10.45
                },
                'live|2033-05-18|jaylen brown|ast|3.5|over': {
                    'mode': 'live', 'play_id': 'p1', 'kind': 'prop', 'sport': 'nba', 'name': 'Jaylen Brown',
                    'mkt': 'ast', 'line': 3.5, 'side': 'over', 'gid': '401910223', 'espnId': 3917376,
                    'start': START - 9000, 'filled': 2000, 'avg_px': 0.45, 'avg_fee': 0.0, 'cost_usd': 9.0
                }
            }})
            with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 10}):
                out = at_lock.trade_extra(d, config='novig-bot/config.json', now=START, environ=env,
                                          fetch=lambda _: {'plays': {}}, espn_fetch=fake_espn)
            self.assertEqual(out, 'novig settle: 2 settled')
            rows = {r['play_id']: r for r in L.load(live_state)['rows'].values()}
            self.assertEqual((rows['b1']['settled'], rows['b1']['result'], rows['b1']['pnl_usd']), (True, 'won', 10.0))
            self.assertEqual((rows['p1']['settled'], rows['p1']['result'], rows['p1']['pnl_usd']), (True, 'won', 11.0))
            self.assertIsNone(rows['b2'].get('settled'))

    def test_small_partial_fill_does_not_take_slot(self):
        led = {'rows': {
            f'live|2033-05-18|g{i}|sp|home': {
                'mode': 'live', 'kind': 'book', 'gid': f'g{i}', 'event_id': f'e{i}',
                'start': START, 'filled': 2000, 'cost_usd': 10.0
            } for i in range(at_lock.P.NIGHT_MAX - 1)
        }}
        led['rows']['live|2033-05-18|smu|tot|under'] = {
            'mode': 'live', 'kind': 'book', 'gid': 'cfb:310356', 'event_id': 'ev-smu',
            'start': START, 'filled': 263, 'cost_usd': 1.31
        }
        play = {'id': 'next', 'start': START, 'sport': 'nba', 'kind': 'prop',
                'prop': {'name': 'New Player', 'gid': 'g-new', 'mkt': 'pts', 'line': 20.5, 'side': 'over'}}
        self.assertIsNone(at_lock.P.full(led, 'live', play, 'ev-new'), '$1.31 partial fill must not fill the 10th nightly slot')
        game_play = {'id': 'smu2', 'start': START, 'sport': 'cfb', 'kind': 'book',
                     'game': {'gk': 'cfb:310356', 'm': 'sp', 'side': 'home', 'hline': -4.5}}
        self.assertIsNone(at_lock.P.full(led, 'live', game_play, 'ev-smu'))

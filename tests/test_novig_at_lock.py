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

            def fake_run(plays, poll_t, state, config):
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
            with mock.patch.object(at_lock, 'run', lambda *a: gate.wait(5) or 'late'):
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
        self.assertEqual(e['whys'], ['price rule: ask above logged', 'outside the time window (1 min to start)'])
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

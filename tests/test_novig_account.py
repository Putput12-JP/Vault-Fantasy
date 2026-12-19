import io
import json
import os
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from contextlib import redirect_stdout
from http.server import HTTPServer

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from scripts.novig_bot import account as A, config as C, engine, ledger as L, server as S

KID = '11111111-2222-3333-4444-555555555555'
TMP = tempfile.mkdtemp()
PEM = os.path.join(TMP, 'k.pem')
with open(PEM, 'wb') as f:
    f.write(ed25519.Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
ENV = {'NOVIG_KEY_ID': KID, 'NOVIG_KEY_PATH': PEM}
CFG = C.load(None, {})


def fake(calls=None, fail=None, mgmt=False):
    def http(method, url, headers, data):
        if calls is not None:
            calls.append((method, url))
        assert url.startswith('https://api.paper.novig.com/'), url          # never production
        path = url.split('novig.com', 1)[1]
        if fail and fail[0] in path:
            return fail[1], {'code': 'SCOPE_INSUFFICIENT', 'message': 'secret-ish detail'}
        if path == '/v3/echo':
            return 200, json.loads(data)
        if '/subaccounts/' in path:
            return (400, {'code': 'NOT_A_SUBACCOUNT_KEY'}) if mgmt else (200, {'balance': '950.25000', 'keyId': KID})
        if path == '/v3/account/balance':
            return 200, {'balance': '1000.00000'}
        if path.startswith('/v3/account/positions'):
            ps = [{'marketId': 'm', 'outcomeId': 'o', 'qty': 10, 'cost': '4.00', 'last': '0.5'}]
            return 200, ({KID: {'seq': 1, 'positions': ps}} if mgmt else {'seq': 1, 'positions': ps})
        if path.startswith('/v3/orders'):
            return 200, {'items': [{'orderId': 'x', 'price': '0.5', 'qty': 4, 'remaining': 4, 'status': 'OPEN'}]}
        if path.startswith('/v3/portfolio/fills'):
            return 200, {'items': [{'fillId': 'f', 'orderId': 'ord1', 'qty': 10, 'cost': '4.00', 'taker': True, 'ts': 1}]}
        raise AssertionError(path)
    return http


class Check(unittest.TestCase):
    def run_check(self, env, http):
        lines = []
        rc = A.check(env, http, lines.append)
        return rc, '\n'.join(lines)

    def test_connected(self):
        calls = []
        rc, out = self.run_check(ENV, fake(calls))
        self.assertEqual(rc, 0)
        self.assertIn('balance: $950.25 (subaccount)', out)
        self.assertNotIn(KID, out)
        self.assertNotIn(PEM, out)
        self.assertEqual([m for m, _ in calls].count('POST'), 1)             # the echo only
        self.assertTrue(all(m == 'GET' or u.endswith('/v3/echo') for m, u in calls))

    def test_management_key_falls_back_and_reads_keyed_map(self):
        rc, out = self.run_check(ENV, fake(mgmt=True))
        self.assertEqual(rc, 0)
        self.assertIn('$1000.00 (primary wallet)', out)
        self.assertIn('open positions: 1, cost $4.00, marked $0.05', out)      # 10 contracts x 0.5 / 100

    def test_unconnected_makes_no_call(self):
        calls = []
        rc, out = self.run_check({}, fake(calls))
        self.assertEqual((rc, calls), (1, []))
        self.assertIn('not connected', out)
        self.assertIn('"host": "https://api.paper.novig.com"', out)

    def test_failure_reports_code_only(self):
        rc, out = self.run_check(ENV, fake(fail=('/positions', 403)))
        self.assertEqual(rc, 1)
        self.assertIn('SCOPE_INSUFFICIENT (HTTP 403)', out)
        self.assertNotIn('secret-ish', out)

    def test_production_refused_without_gate(self):
        calls = []
        rc, out = self.run_check(dict(ENV, NOVIG_HOST='https://api.novig.com'), fake(calls))
        self.assertEqual((rc, calls), (1, []))
        self.assertIn('production_not_allowed', out)

    def test_cli_parses_and_defaults(self):
        for argv in (['check'], ['--check-auth']):
            buf = io.StringIO()
            old = {k: os.environ.pop(k, None) for k in ('NOVIG_KEY_ID', 'NOVIG_KEY_PATH')}
            try:
                with redirect_stdout(buf):
                    self.assertEqual(engine.main(argv), 1)
            finally:
                os.environ.update({k: v for k, v in old.items() if v})
            self.assertIn('not connected', buf.getvalue())
        self.assertFalse(C.load(None, {})['live_allowed'])
        self.assertEqual(C.host({}), C.PAPER)


def ledger():
    return {'v': 1, 'last_run': 100, 'last_mode': 'live', 'host': C.PAPER, 'last_skips': [{'play_id': 's', 'name': 'A B', 'mkt': 'pts', 'line': 20.5, 'side': 'over', 'why': 'cap reached', 'action': 'skip', 'market_id': 'zzz'}],
            'rows': {'k': {'play_id': 'p', 'mode': 'live', 'name': 'A B', 'mkt': 'pts', 'line': 20.5, 'side': 'over', 'start': 1, 'qty': 10, 'filled': 10, 'unconfirmed': True,
                           'order_id': 'ord1', 'cost_usd': 4.0, 'order': {'secret': 1}, 'response': {'raw': 1}, 'outcome_id': 'o'}}}


class State(unittest.TestCase):
    def test_connected_no_secrets(self):
        bal = S.balances(A.Reader(ENV, fake()), ENV)
        st = S.state(ledger(), CFG, bal, ENV)
        self.assertEqual((st['mode'], st['host_kind'], st['key_configured']), ('paper', 'paper', True))
        self.assertEqual(st['balances']['cash_usd'], 950.25)
        self.assertEqual(st['balances']['open_exposure_usd'], 4.0)
        self.assertEqual(st['rows'][0]['status'], 'order_sent')
        self.assertEqual(st['rows'][0]['exchange_fill'], {'qty': 10, 'cost_usd': 4.0})
        self.assertEqual(st['skipped'][0]['why'], 'cap reached')
        blob = json.dumps(st)
        for bad in (KID, PEM, 'secret', 'raw', 'order_id', 'outcome_id', 'market_id', 'ord1', 'fills_by_order'):
            self.assertNotIn(bad, blob)

    def test_unconnected(self):
        st = S.state({'v': 1, 'rows': {}}, CFG, S.balances(A.Reader({}, fake()), {}), {})
        self.assertEqual((st['mode'], st['key_configured'], st['balances']), ('dry-run', False, {'connected': False, 'reason': 'not_configured', 'daily_pnl_usd': 0, 'daily_pnl_source': 'bot ledger, plays settled in the last 24 h'}))

    def test_failed_read_is_graceful(self):
        b = S.balances(A.Reader(ENV, fake(fail=('/balance', 403))), ENV)
        self.assertEqual(b, {'connected': False, 'reason': 'SCOPE_INSUFFICIENT'})


class Serve(unittest.TestCase):
    def test_read_only_localhost(self):
        h = S.make_handler(None, os.path.join(TMP, 'none.json'), env={}, http=fake())
        srv = HTTPServer(('127.0.0.1', 0), h)
        self.assertEqual(srv.server_address[0], '127.0.0.1')
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = 'http://127.0.0.1:%d' % srv.server_address[1]
        try:
            r = urllib.request.urlopen(urllib.request.Request(base + '/state', headers={'Origin': 'https://vaultfantasy.com'}))
            self.assertEqual(r.headers['Access-Control-Allow-Origin'], 'https://vaultfantasy.com')
            self.assertEqual(json.load(r)['balances']['connected'], False)
            r = urllib.request.urlopen(urllib.request.Request(base + '/state', headers={'Origin': 'https://evil.example'}))
            self.assertIsNone(r.headers['Access-Control-Allow-Origin'])
            for m in ('POST', 'PUT', 'DELETE'):
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.urlopen(urllib.request.Request(base + '/state', data=b'{}', method=m))
                self.assertEqual(e.exception.code, 501)
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + '/orders')
            self.assertEqual(e.exception.code, 404)
        finally:
            srv.shutdown()

    def test_binds_loopback_in_source(self):
        import inspect
        self.assertIn("('127.0.0.1', port)", inspect.getsource(S.serve))


class SafeErrors(unittest.TestCase):
    RAW = ('POST https://api.paper.novig.com/v3/orders?key=%s failed\n'
           'Authorization: NOVIG-V3 signature=c2lnbmF0dXJlLXZhbHVlLWFiY2RlZmdoaWprbG1ub3A9\n'
           'Novig-Key-Id: %s token=abcdef ' % (KID, KID)) + 'x' * 300

    def assertSafe(self, text):
        self.assertLessEqual(len(text), 120)
        for bad in (KID, 'api.paper.novig.com', 'https://', 'c2lnbmF0dXJl', 'abcdef', '\n'):
            self.assertNotIn(bad, text)

    def test_safe_error_strips_urls_headers_tokens_and_caps_length(self):
        from scripts.novig_bot.safe_error import safe_error
        out = safe_error(RuntimeError(self.RAW))
        self.assertTrue(out.startswith('RuntimeError: '), out)
        self.assertSafe(out)
        self.assertEqual(safe_error(TimeoutError('timed out')), 'TimeoutError: timed out')
        self.assertEqual(safe_error(ValueError()), 'ValueError')

    def test_order_exception_is_sanitized_in_ledger_and_state(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        from tests.test_novig_bot import Runs, _run, fetcher, play
        raw = self.RAW

        def post(url, headers=None, data=None, timeout=None):
            raise ConnectionError(raw)

        with tempfile.TemporaryDirectory() as t:
            pem = os.path.join(t, 'k.pem')
            with open(pem, 'wb') as f:
                f.write(ed25519.Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            env = {'NOVIG_KEY_ID': 'key-1', 'NOVIG_KEY_PATH': pem}
            rc, led = _run(t, [play()], fetcher(Runs.MKS, Runs.BOOKS), live=True, env=env, post=post, cfg={'live_allowed': True})
        (row,) = led['rows'].values()
        self.assertTrue(row['unconfirmed'])
        self.assertTrue(row['error'].startswith('ConnectionError: '), row['error'])
        self.assertSafe(row['error'])
        led['last_skips'] = [{'play_id': 's', 'name': 'A B', 'why': 'error: ' + raw, 'action': 'skip'},      # as an older ledger could hold it
                             {'play_id': 't', 'name': 'C D', 'why': 'cap reached', 'action': 'skip'}]
        st = S.state(led, CFG, None, {})
        self.assertSafe(st['skipped'][0]['why'])
        self.assertEqual(st['skipped'][1]['why'], 'cap reached')
        self.assertNotIn('error', st['rows'][0])
        blob = json.dumps([st['rows'], st['skipped']])
        for bad in (KID, 'api.paper.novig.com', 'c2lnbmF0dXJl'):
            self.assertNotIn(bad, blob)


if __name__ == '__main__':
    unittest.main()

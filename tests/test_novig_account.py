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


def fake(calls=None, fail=None, mgmt=False, host='https://api.paper.novig.com/'):
    def http(method, url, headers, data):
        if calls is not None:
            calls.append((method, url))
        assert url.startswith(host), url          # never production unless a test asks for it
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
            for m, code in (('POST', 404), ('PUT', 501), ('DELETE', 501)):          # the only POST routes are /connect, /disconnect and /live_off (class Connect)
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.urlopen(urllib.request.Request(base + '/state', data=b'{}', method=m))
                self.assertEqual(e.exception.code, code)
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + '/orders')
            self.assertEqual(e.exception.code, 404)
        finally:
            srv.shutdown()

    def test_binds_loopback_in_source(self):
        import inspect
        self.assertIn("('127.0.0.1', port)", inspect.getsource(S.serve))


ORIGIN = 'https://vaultfantasy.com'


def exchange(registered, calls=None, production=False, down=False):
    """A fake Novig that really checks the NOVIG-V3 signature on POST /v3/echo against the one key it has registered, as the exchange does."""
    import scripts.novig_client as nc
    host = 'https://api.novig.com/' if production else 'https://api.paper.novig.com/'

    def http(method, url, headers, data):
        if calls is not None:
            calls.append((method, url))
        if down:
            raise OSError('connection refused to https://api.paper.novig.com key=secret')
        assert url.startswith(host), url
        path = url.split('novig.com', 1)[1]
        if path == '/v3/echo':
            _, want = nc.sign(registered, 'POST', '/v3/echo', '', data, ts=headers['Novig-Timestamp'])
            return (200, json.loads(data)) if headers['Novig-Signature'] == want else (401, {'code': 'INVALID_SIGNATURE', 'message': 'bad sig for ' + headers['Novig-Key-Id']})
        return fake(host=host)(method, url, headers, data)
    return http


def new_key():
    k = ed25519.Ed25519PrivateKey.generate()
    return k, k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


class Connect(unittest.TestCase):
    """POST /connect and /disconnect for the Connect Novig modal."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.key, self.pem = new_key()
        self.calls = []
        self.srv = None

    def tearDown(self):
        if self.srv:
            self.srv.shutdown()
            self.srv.server_close()

    def start(self, http=None, env=None, arm=None, put_fail=False):
        self.puts = []
        self.put_fail = put_fail
        def put(st):
            self.puts.append(dict(st))
            if self.put_fail:
                raise RuntimeError('gh down')
            return st
        kw = {'put_settings': put, 'read_cloud': False} if arm is None else {'arm': arm, 'put_settings': put, 'read_cloud': False}
        h = S.make_handler(None, os.path.join(self.dir, 'ledger.json'), env={} if env is None else env, http=http or exchange(self.key, self.calls), **kw)
        self.srv = HTTPServer(('127.0.0.1', 0), h)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def send(self, path, body=None, method='POST', origin=ORIGIN, ctype='application/json', raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else b'{}')
        hd = {'Content-Type': ctype} if ctype else {}
        if origin:
            hd['Origin'] = origin
        try:
            r = urllib.request.urlopen(urllib.request.Request(self.base + path, data=None if method == 'OPTIONS' else data, headers=hd, method=method))
        except urllib.error.HTTPError as e:
            r = e
        raw_body = r.read()
        try:
            parsed = json.loads(raw_body) if raw_body else None
        except ValueError:                                  # the stdlib's own 501 page is HTML
            parsed = None
        return r.status if hasattr(r, 'status') else r.code, r.headers, parsed, raw_body

    def good(self, **kw):
        return dict({'key_id': KID, 'private_key_pem': self.pem, 'host': 'https://api.paper.novig.com'}, **kw)

    def files(self):
        return sorted(f for f in os.listdir(self.dir) if f.startswith('novig_'))

    def test_valid_connect_verifies_echo_saves_0600_and_state_reflects_it(self):
        self.start()
        st, h, body, raw = self.send('/connect', self.good())
        self.assertEqual((st, body), (200, {'ok': True, 'connected': True, 'host_kind': 'paper'}))
        self.assertEqual(h['Access-Control-Allow-Origin'], ORIGIN)
        self.assertEqual([m for m, _ in self.calls], ['POST'])                          # the read-only echo, nothing else, before saving
        self.assertTrue(self.calls[0][1].endswith('/v3/echo'))
        self.assertEqual(self.files(), ['novig_connection.json', 'novig_key.pem'])
        for f in self.files():
            self.assertEqual(os.stat(os.path.join(self.dir, f)).st_mode & 0o777, 0o600, f)
        self.assertEqual(os.stat(self.dir).st_mode & 0o777, 0o700)
        self.assertEqual(open(os.path.join(self.dir, 'novig_key.pem')).read(), self.pem)
        self.assertEqual(json.load(open(os.path.join(self.dir, 'novig_connection.json'))), {'key_id': KID, 'host': 'https://api.paper.novig.com'})
        st, h, state, rawstate = self.send('/state', method='GET')
        self.assertEqual((state['key_configured'], state['host_kind'], state['mode'], state['connection_source']), (True, 'paper', 'dry-run', 'saved'))
        self.assertEqual(state['host'], 'https://api.paper.novig.com')
        b = state['balances']
        self.assertEqual((b['connected'], b['cash_usd'], b['open_exposure_usd'], b['open_positions']), (True, 950.25, 4.0, 1))
        self.assertIs(state['live_allowed'], False)                                      # connecting never turns live trading on
        body_pem = ''.join(self.pem.strip().split('\n')[1:-1])
        for blob in (raw, rawstate):
            for bad in (KID.encode(), body_pem.encode(), b'PRIVATE KEY', os.path.join(self.dir, 'novig_key.pem').encode(), b'Signature'):
                self.assertNotIn(bad, blob)

    def test_default_host_is_paper_and_production_only_when_selected(self):
        self.start()
        st, _, body, _ = self.send('/connect', {k: v for k, v in self.good().items() if k != 'host'})
        self.assertEqual((st, body['host_kind']), (200, 'paper'))
        self.send('/disconnect', {})
        for bad in ('https://api.novig.com.evil.example', 'http://api.paper.novig.com', 'https://evil.example', 'api.novig.com', 5):
            st, _, body, _ = self.send('/connect', self.good(host=bad))
            self.assertEqual((st, body['error']), (400, 'invalid_host'), bad)
        self.assertEqual(self.files(), [])
        self.srv.shutdown()
        self.start(http=exchange(self.key, self.calls, production=True))
        st, _, body, _ = self.send('/connect', self.good(host='https://api.novig.com'))
        self.assertEqual((st, body['host_kind']), (200, 'production'))
        _, _, state, _ = self.send('/state', method='GET')
        self.assertEqual((state['host_kind'], state['balances']['connected'], state['live_allowed']), ('production', True, False))
        self.assertTrue(all(m == 'GET' or u.endswith('/v3/echo') for m, u in self.calls))           # reads and the echo only, never an order

    def test_invalid_pem_and_key_id_are_400_and_nothing_is_saved(self):
        self.start()
        for pem in ('', 'not a key', '-----BEGIN ' + 'PRIVATE KEY-----\nAAAA\n-----END ' + 'PRIVATE KEY-----', 'x' * 5000, None, 7):
            st, _, body, raw = self.send('/connect', self.good(private_key_pem=pem))
            self.assertEqual((st, body['error']), (400, 'invalid_pem'), repr(pem)[:30])
            self.assertNotIn(b'AAAA', raw)
        for kid in ('', 'short', 'has space in it here', 'x' * 100, None):
            st, _, body, _ = self.send('/connect', self.good(key_id=kid))
            self.assertEqual((st, body['error']), (400, 'invalid_key_id'))
        st, _, body, _ = self.send('/connect', raw=b'{not json')
        self.assertEqual((st, body['error']), (400, 'invalid_json'))
        st, _, body, _ = self.send('/connect', raw=b'[1,2]')
        self.assertEqual((st, body['error']), (400, 'invalid_json'))
        self.assertEqual((self.files(), self.calls), ([], []))                           # nothing saved, nothing sent to Novig

    def test_bad_signature_or_unreachable_exchange_saves_nothing(self):
        other, _ = new_key()
        self.start(http=exchange(other, self.calls))                                     # Novig knows a different key: the signature does not verify
        st, _, body, raw = self.send('/connect', self.good())
        self.assertEqual((st, body['error']), (400, 'key_rejected'))
        self.assertNotIn(KID.encode(), raw)
        self.assertEqual(self.files(), [])
        self.srv.shutdown()
        self.start(http=exchange(self.key, down=True))
        st, _, body, raw = self.send('/connect', self.good())
        self.assertEqual((st, body['error']), (502, 'network'))
        for leak in (b'secret', b'refused', b'novig.com', KID.encode()):
            self.assertNotIn(leak, raw)
        self.assertEqual(self.files(), [])

    def test_unsupported_key_type_is_refused(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        rsa_pem = rsa.generate_private_key(65537, 2048).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        enc = self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(b'pw')).decode()
        self.start()
        self.assertEqual(self.send('/connect', self.good(private_key_pem=rsa_pem))[2]['error'], 'unsupported_key_type')
        self.assertEqual(self.send('/connect', self.good(private_key_pem=enc))[2]['error'], 'invalid_pem')
        self.assertEqual(self.files(), [])

    def test_cors_preflight_for_the_two_write_routes_only(self):
        self.start()
        for path in ('/connect', '/disconnect'):
            st, h, _, _ = self.send(path, method='OPTIONS')
            self.assertEqual(st, 204)
            self.assertEqual((h['Access-Control-Allow-Origin'], h['Access-Control-Allow-Methods'], h['Access-Control-Allow-Headers'], h['Access-Control-Allow-Private-Network']),
                             (ORIGIN, 'POST', 'Content-Type', 'true'))
        st, h, _, _ = self.send('/state', method='OPTIONS')
        self.assertEqual((st, h['Access-Control-Allow-Methods'], h['Access-Control-Allow-Headers']), (204, 'GET', None))
        self.assertEqual(self.send('/orders', method='OPTIONS')[0], 404)
        for bad in ('https://evil.example', 'null', 'https://vaultfantasy.com.evil.example', None):
            st, h, _, _ = self.send('/connect', method='OPTIONS', origin=bad)
            self.assertEqual(st, 403)
            self.assertIsNone(h['Access-Control-Allow-Origin'])
        for o in ('http://localhost:4188', 'http://127.0.0.1:4173', 'https://www.vaultfantasy.com'):
            self.assertEqual(self.send('/connect', method='OPTIONS', origin=o)[1]['Access-Control-Allow-Origin'], o)

    def test_disallowed_origin_content_type_and_size_are_rejected_before_anything_runs(self):
        self.start()
        for o in ('https://evil.example', 'null', None):
            st, h, body, _ = self.send('/connect', self.good(), origin=o)
            self.assertEqual((st, body['error']), (403, 'origin_not_allowed'), o)
            self.assertIsNone(h['Access-Control-Allow-Origin'])
            self.assertEqual(self.send('/disconnect', {}, origin=o)[0], 403)
        for ct in ('text/plain', 'application/x-www-form-urlencoded', 'multipart/form-data', None):
            st, _, body, _ = self.send('/connect', raw=json.dumps(self.good()).encode(), ctype=ct)
            self.assertEqual((st, body['error']), (415, 'content_type_must_be_json'), ct)
        self.assertEqual(self.send('/connect', ctype='application/json; charset=utf-8')[2]['error'], 'invalid_key_id')       # parameters on the type are fine
        st, _, body, _ = self.send('/connect', raw=b'{"private_key_pem":"' + b'a' * 20000 + b'"}')
        self.assertEqual((st, body['error']), (413, 'body_too_large'))
        self.assertEqual((self.files(), self.calls), ([], []))

    def test_unknown_paths_and_methods_stay_404_501(self):
        self.start()
        self.assertEqual(self.send('/orders', {}, method='POST')[0], 404)
        self.assertEqual(self.send('/state', {}, method='POST')[0], 404)
        self.assertEqual(self.send('/connect', method='GET')[0], 404)
        for m in ('PUT', 'DELETE', 'PATCH'):
            self.assertEqual(self.send('/connect', {}, method=m)[0], 501, m)

    def test_disconnect_removes_the_saved_key_and_state_follows(self):
        self.start()
        self.send('/connect', self.good())
        self.assertEqual(len(self.files()), 2)
        st, _, body, _ = self.send('/disconnect', {})
        self.assertEqual((st, body), (200, {'ok': True, 'connected': False, 'removed': True}))
        self.assertEqual(self.files(), [])
        _, _, state, _ = self.send('/state', method='GET')
        self.assertEqual((state['key_configured'], state['connection_source'], state['balances']['connected']), (False, None, False))
        self.assertEqual(self.send('/disconnect', {})[2]['removed'], False)              # a second call is harmless

    def test_saved_connection_beats_the_environment_and_disconnect_restores_it(self):
        env = {'NOVIG_KEY_ID': 'env-key-id-0000', 'NOVIG_KEY_PATH': PEM}
        self.start(env=env)
        _, _, state, _ = self.send('/state', method='GET')
        self.assertEqual((state['key_configured'], state['connection_source']), (True, 'env'))
        self.send('/connect', self.good())
        self.assertEqual(self.send('/state', method='GET')[2]['connection_source'], 'saved')
        self.send('/disconnect', {})
        self.assertEqual(self.send('/state', method='GET')[2]['connection_source'], 'env')

    def test_a_half_written_pair_counts_as_not_connected(self):
        from scripts.novig_bot import credentials as K
        st = K.Store(self.dir)
        st.save(KID, self.pem, 'https://api.paper.novig.com')
        os.unlink(st.key_path)
        self.assertIsNone(st.load())

    def test_the_key_never_reaches_stdout_stderr_or_the_environment(self):
        import contextlib
        out, err = io.StringIO(), io.StringIO()
        self.start()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.send('/connect', self.good())
            self.send('/connect', self.good(private_key_pem='junk ' + self.pem))
        for blob in (out.getvalue(), err.getvalue()):
            self.assertNotIn(KID, blob)
            self.assertNotIn('PRIVATE KEY', blob)
        self.assertNotIn(KID, ''.join(os.environ.values()))

    def test_saved_files_are_git_ignored(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run(['git', 'check-ignore', 'novig-bot/state/novig_key.pem', 'novig-bot/state/novig_connection.json'], cwd=root, capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ['novig-bot/state/novig_key.pem', 'novig-bot/state/novig_connection.json'])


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


class CryptoMissing(unittest.TestCase):
    def test_missing_package_is_not_called_a_bad_key(self):
        import builtins
        from scripts.novig_bot import credentials
        real = builtins.__import__
        def fake(name, *a, **k):
            if name.startswith('cryptography'):
                raise ImportError(name)
            return real(name, *a, **k)
        pem = '-----BEGIN ' + 'PRIVATE KEY-----\nabc\n-----END ' + 'PRIVATE KEY-----\n'
        builtins.__import__ = fake
        try:
            with self.assertRaises(credentials.Invalid) as cm:
                credentials.parse_pem(pem)
        finally:
            builtins.__import__ = real
        self.assertEqual(str(cm.exception.args[0]), 'crypto_missing')



class FakeArm:
    """Stands in for scripts/novig_bot/arm.py: records calls, never runs gh."""
    from scripts.novig_bot.arm import ArmError

    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def arm(self, key_id, pem):
        self.calls.append(('arm', key_id, 'BEGIN' in pem))
        if self.fail:
            raise self.ArmError(self.fail)

    def disarm(self):
        self.calls.append(('disarm',))
        if self.fail == 'disarm':
            raise self.ArmError('gh_failed')


class LiveConnect(Connect):
    """POST /connect with live: true arms the recorder through arm.py; /live_off and /disconnect turn it off first."""
    def live(self, **kw):
        return self.good(host='https://api.novig.com', live=True, **kw)

    def test_live_connect_checks_the_key_then_arms_and_state_says_so(self):
        a = FakeArm()
        self.start(http=exchange(self.key, self.calls, production=True), arm=a)
        st, _, body, raw = self.send('/connect', self.live())
        self.assertEqual((st, body), (200, {'ok': True, 'connected': True, 'host_kind': 'production', 'live': True, 'trading_key': False}))
        self.assertEqual(a.calls, [('arm', KID, True)])
        self.assertNotIn(self.pem.encode(), raw); self.assertNotIn(KID.encode(), raw)
        self.assertIn('novig_live.json', self.files())
        st, _, s, _ = self.send('/state', method='GET')
        self.assertTrue(s['live_armed'])

    def test_live_needs_the_production_host_and_arms_nothing(self):
        a = FakeArm()
        self.start(arm=a)
        st, _, body, _ = self.send('/connect', self.good(live=True))
        self.assertEqual((st, body['error']), (400, 'live_needs_production'))
        self.assertEqual(a.calls, []); self.assertEqual(self.files(), [])

    def test_a_rejected_key_never_reaches_github(self):
        a = FakeArm()
        other, _ = new_key()
        self.start(http=exchange(other, self.calls, production=True), arm=a)
        st, _, body, _ = self.send('/connect', self.live())
        self.assertEqual((st, body['error']), (400, 'key_rejected'))
        self.assertEqual(a.calls, [])

    def test_gh_failure_keeps_the_local_key_and_says_live_is_off(self):
        a = FakeArm(fail='gh_not_signed_in')
        self.start(http=exchange(self.key, self.calls, production=True), arm=a)
        st, _, body, _ = self.send('/connect', self.live())
        self.assertEqual((st, body['error'], body['live'], body['connected']), (502, 'gh_not_signed_in', False, True))
        self.assertNotIn('novig_live.json', self.files())

    def test_live_off_and_disconnect_disarm_first(self):
        a = FakeArm()
        self.start(http=exchange(self.key, self.calls, production=True), arm=a)
        self.send('/connect', self.live())
        st, _, body, _ = self.send('/live_off')
        self.assertEqual((st, body), (200, {'ok': True, 'live': False, 'immediate': True}))
        self.assertEqual(a.calls[-1], ('disarm',))
        self.assertIn('novig_key.pem', self.files()); self.assertNotIn('novig_live.json', self.files())
        self.send('/connect', self.live())
        st, _, body, _ = self.send('/disconnect')
        self.assertEqual((st, body['connected']), (200, False))
        self.assertEqual(a.calls[-1], ('disarm',)); self.assertEqual(self.files(), [])

    def test_disconnect_keeps_everything_if_live_cannot_be_turned_off(self):
        a = FakeArm()
        self.start(http=exchange(self.key, self.calls, production=True), arm=a)
        self.send('/connect', self.live())
        a.fail = 'disarm'
        st, _, body, _ = self.send('/disconnect')
        self.assertEqual((st, body['error']), (502, 'gh_failed'))
        self.assertIn('novig_live.json', self.files()); self.assertIn('novig_key.pem', self.files())


class Arm(unittest.TestCase):
    """arm.py drives gh with the values on stdin, sets NOVIG_LIVE last, and turns it off first."""
    def run_log(self, fail_on=None, stderr=''):
        calls = []

        def run(cmd, input=None, capture_output=None, text=None, timeout=None):
            calls.append((cmd, input))
            class R: pass
            r = R(); r.returncode = 1 if fail_on and fail_on in cmd else 0; r.stderr = stderr; r.stdout = ''
            return r
        return calls, run

    def test_arm_order_and_stdin(self):
        from scripts.novig_bot import arm as AR
        calls, run = self.run_log()
        AR.arm('kid-123456789', '-----PEM-----', run=run)
        names = [c[0][1:4] for c in calls]
        self.assertEqual([n[:3] for n in names][:2], [['secret', 'set', 'NOVIG_KEY_ID'], ['secret', 'set', 'NOVIG_KEY_PEM']])
        self.assertEqual(calls[-1][0][1:5], ['variable', 'set', 'NOVIG_LIVE', '--body'])
        self.assertEqual(calls[-1][0][5], '1')
        self.assertEqual((calls[0][1], calls[1][1]), ('kid-123456789', '-----PEM-----\n'))
        for cmd, _ in calls:
            self.assertNotIn('-----PEM-----', ' '.join(cmd)); self.assertNotIn('kid-123456789', ' '.join(cmd))
            self.assertEqual(cmd[-2:], ['--repo', AR.REPO])

    def test_disarm_turns_live_off_first(self):
        from scripts.novig_bot import arm as AR
        calls, run = self.run_log()
        AR.disarm(run=run)
        self.assertEqual(calls[0][0][1:6], ['variable', 'set', 'NOVIG_LIVE', '--body', '0'])
        self.assertEqual([c[0][1:4] for c in calls[1:]], [['secret', 'delete', 'NOVIG_KEY_PEM'], ['secret', 'delete', 'NOVIG_KEY_ID']])

    def test_errors_are_codes(self):
        from scripts.novig_bot import arm as AR
        _, run = self.run_log(fail_on='secret', stderr='To get started with GitHub CLI, please run:  gh auth login')
        with self.assertRaises(AR.ArmError) as e:
            AR.arm('kid-123456789', 'x', run=run)
        self.assertEqual(e.exception.code, 'gh_not_signed_in')
        def missing(*a, **k):
            raise FileNotFoundError('gh')
        with self.assertRaises(AR.ArmError) as e:
            AR.disarm(run=missing)
        self.assertEqual(e.exception.code, 'gh_missing')


class LiveSettings(unittest.TestCase):
    def test_parse_unit_bounds(self):
        from scripts.novig_bot import settings as S
        self.assertEqual(S.parse_unit('5'), 5.0)
        for bad in (0, 0.5, 101, 'x', None, True):
            with self.assertRaises(ValueError):
                S.parse_unit(bad)

    def test_scale_moves_unit_bankroll_and_every_cap(self):
        from scripts.novig_bot import settings as S
        cfg = {'unit_usd': 10.0, 'bankroll_usd': 1000.0, 'caps': {'max_per_night_usd': 100.0, 'daily_loss_stop_usd': 30.0}}
        out = S.scale(cfg, 5.0)
        self.assertEqual((out['unit_usd'], out['bankroll_usd']), (5.0, 500.0))
        self.assertEqual(out['caps'], {'max_per_night_usd': 50.0, 'daily_loss_stop_usd': 15.0})
        self.assertEqual(cfg['unit_usd'], 10.0)

    def test_read_remote_fails_closed(self):
        from scripts.novig_bot import settings as S
        class R:
            def __init__(self, rc, out=''):
                self.returncode, self.stdout = rc, out
        self.assertIsNone(S.read_remote('/x', run=lambda *a, **k: R(1)))
        calls = iter([R(0), R(0, 'not json')])
        self.assertIsNone(S.read_remote('/x', run=lambda *a, **k: next(calls)))
        calls = iter([R(0), R(0, '{"live": "yes", "unit_usd": 5}')])
        self.assertIsNone(S.read_remote('/x', run=lambda *a, **k: next(calls)))
        calls = iter([R(0), R(0, '{"live": true, "unit_usd": 5}')])
        self.assertEqual(S.read_remote('/x', run=lambda *a, **k: next(calls))['unit_usd'], 5.0)

    def test_write_remote_puts_json_on_nba_data(self):
        import base64
        from scripts.novig_bot import settings as S
        seen = []
        def gh(args, stdin=None):
            seen.append((args, stdin))
            return 'abc123\n' if '-q' in args else ''
        S.write_remote({'live': True, 'unit_usd': 5}, gh)
        put = json.loads(seen[1][1])
        self.assertEqual(put['branch'], 'nba-data')
        self.assertEqual(put['sha'], 'abc123')
        body = json.loads(base64.b64decode(put['content']))
        self.assertEqual((body['live'], body['unit_usd']), (True, 5.0))

    def test_firestore_unit_and_newest_wins(self):
        from scripts.novig_bot import settings as S
        class R:
            status_code = 200
            def json(self):
                return {'fields': {'unit_usd': {'integerValue': '7'}, 't': {'integerValue': '200'}}}
        fs = S.read_firestore(get=lambda u: R())
        self.assertEqual(fs, {'unit_usd': 7.0, 't': 200})
        self.assertEqual(S.unit_of({'live': True, 'unit_usd': 5.0, 't': 100}, fs), 7.0)
        self.assertEqual(S.unit_of({'live': True, 'unit_usd': 5.0, 't': 300}, fs), 5.0)
        self.assertEqual(S.unit_of(None, None), None)
        class Bad(R):
            def json(self):
                return {'fields': {'unit_usd': {'integerValue': '500'}, 't': {'integerValue': '1'}}}
        self.assertIsNone(S.read_firestore(get=lambda u: Bad()))
        class Missing:
            status_code = 404
        self.assertIsNone(S.read_firestore(get=lambda u: Missing()))


class TradingKey(LiveConnect):
    """POST /trading_key: the management key opens the bot's subaccount and trading key (Novig's Profile key can never place an order: 403
    SCOPE_INSUFFICIENT on the first live order, Dec 21 2026), funds it with the confirmed amount, and the TRADING key goes to the recorder."""
    TKID = '01a2bbbb-0000-7000-8000-00000000abcd'

    def novig(self, transfer_status='Applied', open_code=201, subs=None):
        self.subs = [] if subs is None else subs
        self.opened, self.transfers = [], []
        base = exchange(self.key, self.calls, production=True)
        from cryptography.hazmat.primitives import serialization as ser

        def http(method, url, headers, data):
            path = url.split('novig.com', 1)[1].split('?')[0]
            if path == '/v3/account/subaccounts' and method == 'GET':
                return 200, list(self.subs)
            if path == '/v3/account/subaccounts' and method == 'POST':
                b = json.loads(data)
                ser.load_pem_public_key(b['publicKey'].encode())             # a real SPKI PEM, never a private key
                self.assertNotIn('PRIVATE', b['publicKey'])
                self.opened.append(b)
                if open_code != 201:
                    return open_code, {'code': 'ACCOUNT_RULE_REFUSED', 'message': 'too many'}
                self.subs.append({'keyId': self.TKID, 'label': b['label'], 'balance': '0.00000'})
                return 201, {'keyId': self.TKID, 'label': b['label'], 'balance': '0.00000'}
            if path == '/v3/account/subaccounts/%s/transfer' % self.TKID:
                b = json.loads(data)
                self.transfers.append(b)
                if transfer_status == 'Applied':
                    from decimal import Decimal as D
                    sign = 1 if b['direction'] == 'fund' else -1
                    self.subs[-1]['balance'] = '%.5f' % (D(self.subs[-1]['balance']) + sign * D(b['amount']))
                return 202, {'transferId': 'tr1', 'status': 'Requested', 'amount': b['amount']}
            if path == '/v3/account/subaccounts/%s/transfers/tr1' % self.TKID:
                return 200, {'transferId': 'tr1', 'status': transfer_status}
            return base(method, url, headers, data)
        return http

    def connect(self, a, **kw):
        self.start(http=self.novig(**kw), arm=a)
        st, _, body, _ = self.send('/connect', self.live())
        self.assertEqual(st, 200)

    def test_opens_funds_and_arms_the_trading_key(self):
        a = FakeArm()
        self.connect(a)
        st, _, body, raw = self.send('/trading_key', {'fund_usd': 50, 'confirm': True})
        self.assertEqual(st, 200, body)
        self.assertEqual((body['created'], body['live'], body['key_tail'], body['label'], body['balance_usd'], body['transfer']),
                         (True, True, 'abcd', 'Vault bot', 50.0, {'status': 'Applied', 'amount': '50.00000', 'direction': 'fund'}))
        self.assertEqual([(o['label'], o['algorithm']) for o in self.opened], [('Vault bot', 'Ed25519')])
        self.assertEqual((self.transfers[0]['direction'], self.transfers[0]['amount']), ('fund', '50.00000'))
        self.assertEqual(a.calls[-1], ('arm', self.TKID, True))           # the recorder gets the trading key, not the management key
        self.assertNotIn(b'PRIVATE', raw); self.assertNotIn(self.TKID.encode(), raw)
        k = os.path.join(self.dir, 'trading', 'novig_key.pem')
        self.assertEqual(oct(os.stat(k).st_mode & 0o777), '0o600')
        st, _, s, _ = self.send('/state', method='GET')
        self.assertEqual(s['trading_key'], {'key_tail': 'abcd', 'label': 'Vault bot', 'balance_usd': 50.0})
        # again: no second subaccount, a top-up only
        st, _, body, _ = self.send('/trading_key', {'fund_usd': '10', 'confirm': True})
        self.assertEqual((st, body['created'], len(self.opened), len(self.transfers)), (200, False, 1, 2))
        # a later live Connect arms the trading key too
        st, _, body, _ = self.send('/connect', self.live())
        self.assertEqual((body['trading_key'], a.calls[-1]), (True, ('arm', self.TKID, True)))

    def test_money_needs_confirm_and_a_sane_amount(self):
        a = FakeArm()
        self.connect(a)
        for bad in ({'fund_usd': 50}, {'fund_usd': 50, 'confirm': 'yes'}):
            st, _, body, _ = self.send('/trading_key', bad)
            self.assertEqual((st, body['error']), (400, 'confirm_required'))
        for amt in (-5, 'abc', 5000, 1.234, True):
            st, _, body, _ = self.send('/trading_key', {'fund_usd': amt, 'confirm': True})
            self.assertEqual((st, body['error']), (400, 'invalid_amount'), amt)
        self.assertEqual((self.opened, self.transfers), ([], []))

    def test_no_money_still_opens_the_key(self):
        a = FakeArm()
        self.connect(a)
        st, _, body, _ = self.send('/trading_key', {})
        self.assertEqual((st, body['created'], body['transfer']), (200, True, None))
        self.assertEqual(self.transfers, [])

    def test_add_money_never_turns_live_back_on(self):
        a = FakeArm()
        self.connect(a)
        self.send('/trading_key', {})
        self.send('/live_off')
        n, m = len(a.calls), len(self.puts)
        st, _, body, _ = self.send('/trading_key', {'fund_usd': 10, 'confirm': True})
        self.assertEqual((st, body['live'], body['transfer']['status']), (200, False, 'Applied'))
        self.assertEqual((len(a.calls), len(self.puts)), (n, m))

    def test_a_transfer_with_no_answer_is_not_called_a_failure(self):
        from scripts.novig_bot import subaccount as SA
        from scripts.novig_bot.account import ReadError

        class Rd:
            def __init__(self, post, get): self.p, self.g = post, get
            def call(self, *a, **k):
                if isinstance(self.p, Exception): raise self.p
                return self.p
            def get(self, *a): raise self.g
        r = SA.fund_and_wait(Rd({'transferId': 'x', 'status': 'Requested'}, ReadError('network')), 'k', '5.00000', 'c', sleep=lambda s: None, tries=2)
        self.assertEqual(r['status'], 'Requested')                       # accepted: a failed status read does not undo it
        for e, want in ((ReadError('network'), 'transfer_unknown'), (ReadError('http_504', 504), 'transfer_unknown'), (ReadError('INSUFFICIENT_FUNDS', 422), 'INSUFFICIENT_FUNDS')):
            with self.assertRaises(ReadError) as cm:
                SA.fund_and_wait(Rd(e, e), 'k', '5.00000', 'c', sleep=lambda s: None)
            self.assertEqual(cm.exception.reason, want)

    def test_novig_refusal_arms_nothing(self):
        a = FakeArm()
        self.connect(a, open_code=400)
        n = len(a.calls)
        st, _, body, _ = self.send('/trading_key', {'fund_usd': 50, 'confirm': True})
        self.assertEqual((st, body['error']), (400, 'ACCOUNT_RULE_REFUSED'))
        self.assertEqual((len(a.calls), self.transfers), (n, []))
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'trading', 'novig_key.pem')))

    def test_needs_a_saved_connection(self):
        self.start(http=self.novig(), arm=FakeArm())
        st, _, body, _ = self.send('/trading_key', {})
        self.assertEqual((st, body['error']), (400, 'not_connected'))

    def test_a_key_closed_on_novig_is_replaced(self):
        a = FakeArm()
        self.connect(a)
        self.send('/trading_key', {})
        self.subs.clear()                                                   # revoked on Novig's site
        st, _, body, _ = self.send('/trading_key', {})
        self.assertEqual((st, body['created'], len(self.opened)), (200, True, 2))

    def test_withdraw_moves_money_back_after_confirm(self):
        a = FakeArm()
        self.connect(a)
        self.send('/trading_key', {'fund_usd': 100, 'confirm': True})
        n = len(a.calls)
        st, _, body, _ = self.send('/trading_withdraw', {'amount_usd': 25})
        self.assertEqual((st, body['error']), (400, 'confirm_required'))
        st, _, body, raw = self.send('/trading_withdraw', {'amount_usd': 25, 'confirm': True})
        self.assertEqual(st, 200, body)
        self.assertEqual((body['transfer'], body['balance_usd']), ({'status': 'Applied', 'amount': '25.00000', 'direction': 'defund'}, 75.0))
        self.assertEqual((self.transfers[-1]['direction'], self.transfers[-1]['amount']), ('defund', '25.00000'))
        st, _, body, _ = self.send('/trading_withdraw', {'amount_usd': 'all', 'confirm': True})
        self.assertEqual((st, body['transfer']['amount'], body['balance_usd']), (200, '75.00000', 0.0))
        self.assertEqual(len(a.calls), n)                                  # withdrawing never touches GitHub
        self.assertNotIn(self.TKID.encode(), raw)

    def test_withdraw_refuses_bad_amounts_and_an_empty_wallet(self):
        a = FakeArm()
        self.connect(a)
        st, _, body, _ = self.send('/trading_withdraw', {'amount_usd': 5, 'confirm': True})
        self.assertEqual((st, body['error']), (400, 'no_trading_key'))
        self.send('/trading_key', {'fund_usd': 20, 'confirm': True})
        for amt in (50, -1, 'abc', None, True, 1.234):
            st, _, body, _ = self.send('/trading_withdraw', {'amount_usd': amt, 'confirm': True})
            self.assertEqual((st, body['error']), (400, 'invalid_amount'), amt)
        self.send('/trading_withdraw', {'amount_usd': 'all', 'confirm': True})
        st, _, body, _ = self.send('/trading_withdraw', {'amount_usd': 'all', 'confirm': True})
        self.assertEqual((st, body['error']), (400, 'nothing_to_withdraw'))
        self.assertEqual([t['direction'] for t in self.transfers], ['fund', 'defund'])

    def test_disconnect_keeps_the_trading_key(self):
        a = FakeArm()
        self.connect(a)
        self.send('/trading_key', {})
        self.send('/disconnect')
        self.assertTrue(os.path.exists(os.path.join(self.dir, 'trading', 'novig_key.pem')))


class SettingsRoutes(LiveConnect):
    def go(self, arm=None, put_fail=False):
        self.start(http=exchange(self.key, self.calls, production=True), arm=arm or FakeArm(), put_fail=put_fail)

    def test_live_connect_writes_live_on_with_the_pages_unit(self):
        self.go()
        st, _, body, _ = self.send('/connect', self.live(unit_usd=5))
        self.assertEqual(st, 200, body)
        self.assertEqual(self.puts[-1], {'live': True, 'unit_usd': 5.0})
        _, _, s, _ = self.send('/state', method='GET')
        self.assertEqual(s['unit_usd'], 5.0)
        self.assertEqual(s['caps']['max_per_night_usd'], 50.0)

    def test_unit_route_and_live_off_writes_live_false_first(self):
        a = FakeArm()
        self.go(arm=a)
        self.send('/connect', self.live(unit_usd=10))
        st, _, j, _ = self.send('/unit', {'unit_usd': 5})
        self.assertEqual((st, j['unit_usd'], j['live']), (200, 5.0, True))
        self.assertEqual(self.puts[-1], {'live': True, 'unit_usd': 5.0})
        self.assertEqual(self.send('/unit', {'unit_usd': 500})[0], 400)
        n = len(a.calls)
        st, _, j, _ = self.send('/live_off', {})
        self.assertEqual((st, j['immediate']), (200, True))
        self.assertEqual(self.puts[-1], {'live': False, 'unit_usd': 5.0})
        self.assertEqual(a.calls[n][0], 'disarm')

    def test_live_off_says_so_when_the_recorder_was_not_told(self):
        self.go()
        self.send('/connect', self.live())
        self.put_fail = True
        st, _, j, _ = self.send('/live_off', {})
        self.assertEqual((st, j['error']), (502, 'live_off_incomplete'))
        self.assertTrue(self.send('/state', method='GET')[2]['live_armed'])                # the button stays, so it can be pressed again
        self.put_fail = False
        self.assertEqual(self.send('/live_off', {})[0], 200)

    def test_reconnect_keeps_the_saved_unit(self):
        self.go()
        self.send('/connect', self.live(unit_usd=5))
        self.send('/connect', self.live(unit_usd=10))
        self.assertEqual(self.puts[-1]['unit_usd'], 5.0)

    def test_settings_write_failure_means_live_is_not_on(self):
        self.go(put_fail=True)
        st, _, j, _ = self.send('/connect', self.live())
        self.assertEqual((st, j['error'], j['live']), (502, 'settings_failed', False))


if __name__ == '__main__':
    unittest.main()

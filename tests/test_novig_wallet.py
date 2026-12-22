"""The Novig bot's balance between locks (scripts/novig_bot/at_lock.py wallet). No network, no real key. run: python3 -m unittest tests.test_novig_wallet"""
import json
import os
import tempfile
import unittest
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from scripts.novig_bot import at_lock

PEM = ec.generate_private_key(ec.SECP256R1()).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
ENV = {'NOVIG_LIVE': '1', 'NOVIG_KEY_ID': 'kid-secret-1', 'NOVIG_KEY_PEM': PEM, 'NOVIG_ALLOW_PRODUCTION': '1', 'GITHUB_RUN_ID': '7'}
NOW = 1798000000


def novig(calls, balance='10000', status=200, code=None):
    def http(method, url, headers, data):
        calls.append((method, url))
        if status != 200:
            return status, {'code': code}
        if url.endswith('/balance'):
            return 200, {'balance': balance}
        if '/positions' in url:
            return 200, {'positions': []}
        return 200, {'items': []}
    return http


class Wallet(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d, self.path = t.name, os.path.join(t.name, 'novig', 'wallet.json')
        self.calls = []

    def go(self, now=NOW, live=True, env=ENV, st='x', **kw):
        s = {'live': live, 'unit_usd': 5.0, 't': 1} if st == 'x' else st
        with mock.patch.object(at_lock.S, 'read_remote', return_value=s):
            return at_lock.wallet(self.d, now, env, novig(self.calls, **kw))

    def doc(self):
        with open(self.path) as f:
            return json.load(f)

    def test_reads_only_and_saves_no_key(self):
        self.assertEqual(self.go(), 'novig wallet: read')
        d = self.doc()
        self.assertEqual((d['at'], len(d['hist'])), (NOW, 1))
        self.assertEqual(d['hist'][0][1:], [d['total_equity_usd'], d['cash_usd'], d['open_exposure_usd']])
        self.assertTrue(self.calls and all(m == 'GET' for m, _ in self.calls), self.calls)
        self.assertNotIn('kid-secret-1', open(self.path).read())
        self.assertNotIn('PRIVATE', open(self.path).read())
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ['wallet.json'])       # it never writes the ledger the orders use

    def test_throttled_then_reads_again(self):
        self.go()
        n = len(self.calls)
        self.assertIsNone(self.go(NOW + 60))
        self.assertEqual(len(self.calls), n)
        self.go(NOW + at_lock.WALLET_S, balance='9500')
        self.assertEqual(len(self.doc()['hist']), 2)
        self.go(NOW + 2 * at_lock.WALLET_S, balance='9500')
        self.assertEqual(len(self.doc()['hist']), 2, 'an unchanged balance adds no point')

    def test_no_call_when_off_unreadable_or_no_key(self):
        self.assertIsNone(self.go(live=False))
        self.assertIsNone(self.go(st=None))
        self.assertIsNone(self.go(env=dict(ENV, NOVIG_LIVE='0')))
        self.assertIsNone(self.go(env=dict(ENV, NOVIG_KEY_PEM='')))
        self.assertEqual(self.calls, [])

    def test_failed_read_keeps_the_last_balance(self):
        self.go()
        cash = self.doc()['cash_usd']
        self.go(NOW + 1000, status=500)
        d = self.doc()
        self.assertEqual((d['cash_usd'], d['at'], d['tried']), (cash, NOW, NOW + 1000))
        self.assertIn('error', d)
        self.go(NOW + 2000)
        self.assertNotIn('error', self.doc())

    def test_a_block_stops_every_later_read_this_run(self):
        self.go(status=451, code='RESTRICTED_NETWORK_REGION')
        self.assertEqual(len(self.calls), 1, 'no second call after a 451')
        self.assertIsNone(self.go(NOW + 1000))
        self.assertEqual(len(self.calls), 1)

    def test_a_block_the_bot_met_also_stops_reads(self):
        os.makedirs(os.path.dirname(self.path))
        with open(os.path.join(self.d, at_lock.LIVE_LEDGER), 'w') as f:
            json.dump({'v': 1, 'rows': {}, 'blocked': {'code': 'X', 'at': NOW - 60, 'run': '7'}}, f)
        self.assertIsNone(self.go())
        self.assertEqual(self.calls, [])

    def test_never_beside_a_bot_pass_and_never_holds_its_lock(self):
        with at_lock._running:
            self.assertIsNone(self.go())
        self.assertEqual(self.calls, [])
        held = []
        base = novig([])
        with mock.patch.object(at_lock.S, 'read_remote', return_value={'live': True, 'unit_usd': 5.0, 't': 1}):
            at_lock.wallet(self.d, NOW, ENV, lambda *a: (held.append(at_lock._running.locked()), base(*a))[1])
        self.assertTrue(held and not any(held))


if __name__ == '__main__':
    unittest.main()

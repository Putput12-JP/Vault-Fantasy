"""Read-only Novig account reads: echo (signature check), balance, positions, resting orders, fills. GET routes only, signed NOVIG-V3
(scripts/novig_client.py). Nothing here can place, cancel or amend an order.

Routes (docs.novig.com/api-reference):
    POST /v3/echo                                  signature check, echoes the body
    GET  /v3/account/subaccounts/{keyId}/balance   a trading key reads its own subaccount: {balance, keyId}
    GET  /v3/account/balance                       management key only (primary wallet): {balance}; the fallback when the key is not a trading key
    GET  /v3/account/positions                     {seq, positions: [{marketId, outcomeId, qty, cost, last?}]}
    GET  /v3/orders?status=OPEN                    {items: [{orderId, price, qty, remaining, status, ...}], next?}
    GET  /v3/portfolio/fills?limit=N               {items: [{fillId, orderId, qty, cost, fee?, taker, ts}], next?}
Units: balance, cost and fee are decimal strings in dollars; price is a probability 0-1; qty is contracts and 1 contract pays 1 cent, so
dollars = contracts x price / 100 (the bot ledger uses the same). A management key answers with a map keyed by key id; a trading key with a bare page.

The production host (real money) is refused here unless NOVIG_ALLOW_PRODUCTION=1, the same gate as orders."""
import json
import os
import re
from decimal import Decimal, InvalidOperation

from . import config as C

CODE = re.compile(r'^[A-Z][A-Z_]{2,40}$')
ONE_MARKET = ('EVENT_LOCKED', 'MARKET_LOCKED')            # 423 codes about one event or market, not the account


def block_code(status, ans):
    """The code when an answer means 'stop calling': any 451, or a 423 on the account. Novig locks accounts whose client keeps retrying a 451."""
    code = ans.get('code') if isinstance(ans, dict) else None
    code = code if isinstance(code, str) and CODE.match(code) else 'http_%s' % status
    return code if status in (451, 423) and code not in ONE_MARKET else None


class ReadError(Exception):
    """Carries only a short safe reason, never a response body, key id or path."""
    def __init__(self, reason, http=None):
        super().__init__(reason)
        self.reason, self.http = reason, http


def env_report(env=None):
    """Which settings exist. Booleans and the host only; never a key id, a path or key contents."""
    env = os.environ if env is None else env
    h = C.host(env)
    path = env.get('NOVIG_KEY_PATH')
    return {'NOVIG_KEY_ID': bool(env.get('NOVIG_KEY_ID')), 'NOVIG_KEY_PATH': bool(path), 'key_file_exists': bool(path and os.path.isfile(path)),
            'NOVIG_HOST': bool(env.get('NOVIG_HOST')), 'host': h, 'host_kind': 'production' if C.is_production(h) else 'paper' if h == C.PAPER else 'other',
            'production_allowed': env.get('NOVIG_ALLOW_PRODUCTION') == '1'}


def configured(env=None):
    r = env_report(env)
    return r['NOVIG_KEY_ID'] and r['NOVIG_KEY_PATH']


def _dollars(s):
    try:
        return Decimal(str(s))
    except (InvalidOperation, TypeError):
        raise ReadError('bad_number')


class Reader:
    def __init__(self, env=None, http=None):
        """http(method, url, headers, data) -> (status, json or text). Tests pass a fake; the default uses requests."""
        self.env = os.environ if env is None else env
        self.host = C.host(self.env)
        self.http = http or self._requests
        self._key = None
        self.blocked = None                               # set by the first 451/423: every later signed call fails here, without the network

    @staticmethod
    def _requests(method, url, headers, data):
        import requests
        r = requests.request(method, url, headers=headers, data=data, timeout=15)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, r.text[:200]

    def _guard(self):
        if not configured(self.env):
            raise ReadError('not_configured')
        if C.is_production(self.host) and self.env.get('NOVIG_ALLOW_PRODUCTION') != '1':
            raise ReadError('production_not_allowed')
        if self._key is None:
            import scripts.novig_client as nc
            try:
                self._key = nc._load_key(self.env['NOVIG_KEY_PATH'])
            except Exception:
                raise ReadError('key_unreadable')
        return self._key

    def call(self, method, path, query='', body=b'', ts=None):
        if self.blocked:
            raise ReadError(self.blocked, 451)
        key = self._guard()
        import scripts.novig_client as nc
        stamp, sig = nc.sign(key, method, path, query, body, ts=ts)
        headers = {'Novig-Key-Id': self.env['NOVIG_KEY_ID'], 'Novig-Timestamp': stamp, 'Novig-Signature': sig, 'Content-Type': 'application/json'}
        try:
            status, ans = self.http(method, self.host + path + ('?' + query if query else ''), headers, body)
        except ReadError:
            raise
        except Exception:
            raise ReadError('network')
        self.blocked = block_code(status, ans)
        if not 200 <= status < 300:                       # 201 (subaccount opened) and 202 (transfer accepted) are answers too
            code = ans.get('code') if isinstance(ans, dict) else None
            raise ReadError(code if isinstance(code, str) and CODE.match(code) else 'http_%s' % status, status)
        return ans

    def get(self, path, query=''):
        return self.call('GET', path, query)

    def echo(self):
        body = json.dumps({'hello': 'vault'}, separators=(',', ':')).encode()
        return self.call('POST', '/v3/echo', body=body) == {'hello': 'vault'}

    def balance(self):
        """Cash balance in dollars (Decimal) and which wallet it is. A trading key reads its own subaccount."""
        try:
            d = self.get('/v3/account/subaccounts/%s/balance' % self.env['NOVIG_KEY_ID'])
            return _dollars(d['balance']), 'subaccount'
        except ReadError as e:
            if e.reason != 'NOT_A_SUBACCOUNT_KEY':
                raise
        return _dollars(self.get('/v3/account/balance')['balance']), 'primary wallet'

    @staticmethod
    def _page(d, key):
        """Bare page for a trading key; a map keyed by key id for a management key. Returns the merged list."""
        if isinstance(d, dict) and key in d:
            return list(d[key] or [])
        out = []
        if isinstance(d, dict):
            for v in d.values():
                if isinstance(v, dict) and key in v:
                    out += v[key] or []
        return out

    def positions(self):
        return self._page(self.get('/v3/account/positions'), 'positions')

    def open_orders(self):
        return self._page(self.get('/v3/orders', 'limit=200&status=OPEN'), 'items')

    def fills(self, limit=100):
        return self._page(self.get('/v3/portfolio/fills', 'limit=%d' % limit), 'items')

    def outcome_fills(self, outcome_id, limit=100):
        """This account's fills on one outcome. The bot's ledger is its only guard against a second order (Novig never checks clientId), and on
        the recorder that ledger is only as safe as the last nba-data commit, so a live order first asks Novig whether this outcome already filled."""
        rows = self._page(self.get('/v3/portfolio/fills', 'outcome=%s&limit=%d' % (outcome_id, limit)), 'items')
        return [f for f in rows if f.get('outcomeId') in (None, outcome_id)]

    def geolocation(self):
        """{'code', 'expiresAt'}: the 451 code a placement would answer now (None while placements pass) and when the newest device pass expires.
        A key has no location of its own: it uses the account's newest device check (open the Novig app in a permitted state at least every 3 days)."""
        d = self.get('/v3/account/geolocation')
        return {'code': d.get('code'), 'expiresAt': d.get('expiresAt')}


def snapshot(reader):
    """One read of the account, as plain numbers in dollars. Raises ReadError. Never carries ids or raw responses."""
    cash, wallet = reader.balance()
    pos = reader.positions()
    cost = sum((_dollars(p.get('cost', 0)) for p in pos), Decimal(0))
    marked = sum((Decimal(int(p.get('qty', 0))) * _dollars(p['last']) / 100 if p.get('last') is not None else _dollars(p.get('cost', 0)) for p in pos), Decimal(0))
    resting = sum((Decimal(int(o.get('remaining', 0))) * _dollars(o.get('price', 0)) / 100 for o in reader.open_orders()), Decimal(0))
    fills = reader.fills()
    by_order = {}
    for f in fills:
        a = by_order.setdefault(f.get('orderId'), {'qty': 0, 'cost': Decimal(0)})
        a['qty'] += int(f.get('qty', 0))
        a['cost'] += _dollars(f.get('cost', 0))
    return {'wallet': wallet, 'cash_usd': float(cash), 'open_exposure_usd': float(cost), 'positions_value_usd': float(marked),
            'resting_orders_usd': float(resting), 'total_equity_usd': float(cash + marked), 'open_positions': len(pos),
            'fills_by_order': {k: {'qty': v['qty'], 'cost_usd': float(v['cost'])} for k, v in by_order.items() if k}}


def check(env=None, http=None, out=print):
    """--check-auth: setting report, signature check, then the four reads. Returns an exit code (0 all good)."""
    env = os.environ if env is None else env
    rep = env_report(env)
    out('settings: ' + json.dumps(rep))
    if not configured(env):
        out('not connected: set NOVIG_KEY_ID and NOVIG_KEY_PATH (and NOVIG_HOST, default %s). See novig-bot/README.md.' % C.PAPER)
        return 1
    r = Reader(env, http)
    try:
        out('echo (signature): %s' % ('ok' if r.echo() else 'answered, but the body did not match'))
        snap = snapshot(r)
    except ReadError as e:
        out('failed: %s%s' % (e.reason, ' (HTTP %s)' % e.http if e.http else ''))
        return 1
    out('balance: $%.2f (%s)' % (snap['cash_usd'], snap['wallet']))
    out('open positions: %d, cost $%.2f, marked $%.2f' % (snap['open_positions'], snap['open_exposure_usd'], snap['positions_value_usd']))
    out('resting orders: $%.2f' % snap['resting_orders_usd'])
    out('recent fills read: %d orders' % len(snap['fills_by_order']))
    return 0

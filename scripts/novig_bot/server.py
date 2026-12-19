"""Read-only local status for the Plays page, the Novig twin of scripts/polymarket_bot/server.py. Binds to 127.0.0.1 only (port 8766, the Polymarket
bot has 8765), serves GET /state, never accepts an order, and returns no key id, key path, signature, order id or raw exchange response. Only these
sites may read it from a browser:

    python3 -m scripts.novig_bot serve            # http://127.0.0.1:8766/state

Balances come from read-only account reads (account.py) when keys are set, cached for 30 s; otherwise `balances` is {"connected": false, ...}. Plays,
skips and results come from the bot ledger (novig-bot/state, git-ignored); when keys are set, each placed order is also matched to its exchange fills."""
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from scripts.polymarket_bot.server import ORIGINS

from . import account as A, config as C, ledger as L
from .safe_error import safe_text

KEEP = ('play_id', 'trigger', 'mode', 'name', 'mkt', 'line', 'side', 'start', 'qty', 'dry_qty', 'filled', 'avg_px', 'avg_fee', 'cost_usd', 'limit',
        'p_logged', 'fee_coef', 'settled', 'result', 'pnl_usd', 'unconfirmed', 'failed', 't')
SKIP_KEEP = ('play_id', 'trigger', 'name', 'mkt', 'line', 'side', 'start', 'why')
TTL = 30


def mode_of(led, cfg, env):
    """dry-run: no orders were ever sent. paper / live: the last run sent orders, to the practice or the production host."""
    if led.get('last_mode') != 'live':
        return 'dry-run'
    return 'live' if C.is_production(led.get('host') or C.host(env)) else 'paper'


def row_status(r):
    if r.get('mode') == 'dry':
        return 'would_buy'
    if r.get('failed'):
        return 'refused'
    if r.get('settled'):
        return r.get('result') or 'settled'
    return 'order_sent' if r.get('unconfirmed') else 'filled' if r.get('filled') else 'no_fill'


def balances(reader, env):
    if not A.configured(env):
        return {'connected': False, 'reason': 'not_configured'}
    try:
        s = A.snapshot(reader)
    except A.ReadError as e:
        return {'connected': False, 'reason': e.reason}
    return dict({k: v for k, v in s.items() if k != 'fills_by_order'}, connected=True, units='dollars', fills_by_order=s['fills_by_order'])


def safe_skip(s):
    """A skipped play for /state; an 'error: ...' reason is shortened and stripped of URLs, headers and tokens (also for ledgers written before this)."""
    d = {k: s[k] for k in SKIP_KEEP if k in s}
    if isinstance(d.get('why'), str) and d['why'].startswith('error: '):
        d['why'] = 'error: ' + safe_text(d['why'][7:])
    return d


def state(led, cfg, bal, env=None, now=None):
    env = os.environ if env is None else env
    now = now or time.time()
    rows = []
    fills = (bal or {}).get('fills_by_order') or {}
    for r in led['rows'].values():
        d = {k: r[k] for k in KEEP if k in r}
        d['status'] = row_status(r)
        f = fills.get(r.get('order_id'))
        if f:          # reconciled with the exchange's own fill report
            d['exchange_fill'] = {'qty': f['qty'], 'cost_usd': round(f['cost_usd'], 2)}
        rows.append(d)
    mode = mode_of(led, cfg, env)
    own = 'live' if mode != 'dry-run' else 'dry'
    pnl = sum(r['pnl_usd'] for r in led['rows'].values() if r.get('mode') == own and r.get('settled') and now - r.get('settled_at', 0) < 86400)
    out_bal = None
    if bal is not None:
        out_bal = {k: v for k, v in bal.items() if k != 'fills_by_order'}
        out_bal['daily_pnl_usd'] = round(pnl, 2)
        out_bal['daily_pnl_source'] = 'bot ledger, plays settled in the last 24 h'
        if bal.get('connected'):
            out_bal['open_exposure_usd'] = round(bal['open_exposure_usd'], 2)
    return {
        'v': 1, 'now': int(now), 'mode': mode, 'host': C.host(env), 'host_kind': A.env_report(env)['host_kind'], 'key_configured': A.configured(env),
        'live_allowed': bool(cfg['live_allowed']), 'kill_switch': bool(cfg['kill_switch']), 'last_run': led.get('last_run'), 'last_mode': led.get('last_mode'),
        'bankroll_usd': cfg['bankroll_usd'], 'unit_usd': cfg['unit_usd'], 'caps': cfg['caps'], 'balances': out_bal,
        'ledger_open_usd': round(sum(r.get('cost_usd', 0) for r in led['rows'].values() if r.get('mode') == 'live' and r.get('filled') and not r.get('settled')), 2),
        'rows': rows, 'skipped': [safe_skip(s) for s in (led.get('last_skips') or [])],
        'source': 'bot ledger' + (' + exchange fills' if bal and bal.get('connected') else ' (not connected: no exchange reads)'),
    }


def make_handler(config_path, state_path, extra_origins=(), env=None, http=None):
    allowed = ORIGINS | set(extra_origins)
    cache = {'t': 0, 'v': None}

    def bal():
        if time.time() - cache['t'] > TTL:
            cache.update(t=time.time(), v=balances(A.Reader(env, http), os.environ if env is None else env))
        return cache['v']

    class H(BaseHTTPRequestHandler):
        def _cors(self):
            o = self.headers.get('Origin')
            if o in allowed:
                self.send_header('Access-Control-Allow-Origin', o)
                self.send_header('Vary', 'Origin')
                self.send_header('Access-Control-Allow-Private-Network', 'true')

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.send_header('Access-Control-Allow-Methods', 'GET')
            self.end_headers()

        def do_GET(self):
            if self.path.split('?')[0] != '/state':
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(state(L.load(state_path), C.load(config_path, env), bal(), env)).encode()
            self.send_response(200)
            self._cors()
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    return H


def serve(config_path, state_path, port=8766, extra_origins=()):
    srv = HTTPServer(('127.0.0.1', port), make_handler(config_path, state_path, extra_origins))
    print('serving http://127.0.0.1:%d/state (read only, local). Ctrl+C to stop.' % port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass

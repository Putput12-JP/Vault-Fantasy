"""Local status for the Plays page, the Novig twin of scripts/polymarket_bot/server.py. Binds to 127.0.0.1 only (port 8766, the Polymarket
bot has 8765), serves GET /state, never accepts an order, and returns no key id, key path, signature, order id or raw exchange response. Only these
sites may read it from a browser:

    python3 -m scripts.novig_bot serve            # http://127.0.0.1:8766/state

Two write routes exist for the Connect Novig modal, and only these two (credentials.py has the storage rules and the precedence):
    POST /connect     {"key_id", "private_key_pem", "host"}  verifies with a read-only POST /v3/echo, then saves the key (0600, git-ignored)
    POST /disconnect  deletes the saved key and connection
    POST /connect     with "live": true (production host only): after the check and the local save, arm.py saves the key to the repo's encrypted
                      GitHub secrets through the signed-in `gh` and turns on live trading at the recorder's T-15 lock
    POST /unit        sets the bot's 1u in dollars (novig/settings.json on nba-data; the recorder uses it from the next lock poll)
    POST /live_off    turns live trading off (NOVIG_LIVE=0) and deletes the key from GitHub; the local read-only key stays
    POST /trading_key {"fund_usd", "confirm": true}  with the saved management key: opens the bot's own subaccount and its trading key once
                      (subaccount.py; the key pair is made here), moves fund_usd into it if given, then puts the TRADING key on the recorder
                      (arm.py) and turns live on. A management key can never place an order; this is the key the recorder orders with.
    POST /trading_withdraw {"amount_usd" (dollars, or "all"), "confirm": true}  moves money from the bot subaccount back to the main Novig
                      balance (a defund transfer, signed by the management key). Withdrawing to a bank is done on Novig's own site.
All need an allowed Origin (the same list as GET /state), Content-Type: application/json and a small body; the answer never carries the key or
the key id. None places an order: orders are placed only by the recorder (at_lock.py), under its caps, loss stop and kill switch.

Balances come from read-only account reads (account.py) when keys are set, cached for 30 s; otherwise `balances` is {"connected": false, ...}. Plays,
skips and results come from the bot ledger (novig-bot/state, git-ignored); when keys are set, each placed order is also matched to its exchange fills."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scripts.polymarket_bot.server import ORIGINS

from . import account as A, arm as ARM, config as C, credentials as K, ledger as L, settings as S, subaccount as SA
from .safe_error import safe_text

KEEP = ('play_id', 'trigger', 'mode', 'name', 'mkt', 'line', 'side', 'start', 'qty', 'dry_qty', 'filled', 'avg_px', 'avg_fee', 'cost_usd', 'limit',
        'p_logged', 'fee_coef', 'size_mult', 'tif', 'resting', 'settled', 'result', 'pnl_usd', 'unconfirmed', 'failed', 't')
SKIP_KEEP = ('play_id', 'trigger', 'name', 'mkt', 'line', 'side', 'start', 'why')
TTL = 30
MAX_BODY = 8192
WRITE_PATHS = ('/connect', '/disconnect', '/live_off', '/unit', '/trading_key', '/trading_withdraw')
SETTINGS_FILE = 'novig_settings.json'   # local copy of what was last written to novig/settings.json on nba-data
LIVE_FILE = 'novig_live.json'          # local note that this computer armed live trading on the recorder (no secret in it)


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
    if r.get('unconfirmed'):
        return 'resting' if r.get('resting') else 'order_sent'
    return 'filled' if r.get('filled') else 'no_fill'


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


def state(led, cfg, bal, env=None, now=None, source=None):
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
        'connection_source': source or ('env' if A.configured(env) else None),
        'live_allowed': bool(cfg['live_allowed']), 'kill_switch': bool(cfg['kill_switch']), 'last_run': led.get('last_run'), 'last_mode': led.get('last_mode'),
        'bankroll_usd': cfg['bankroll_usd'], 'unit_usd': cfg['unit_usd'], 'caps': cfg['caps'], 'balances': out_bal,
        'ledger_open_usd': round(sum(r.get('cost_usd', 0) for r in led['rows'].values() if r.get('mode') == 'live' and r.get('filled') and not r.get('settled')), 2),
        'rows': rows, 'skipped': [safe_skip(s) for s in (led.get('last_skips') or [])],
        'source': 'bot ledger' + (' + exchange fills' if bal and bal.get('connected') else ' (not connected: no exchange reads)'),
    }


def _real_put(s):
    return S.write_remote(s, lambda a, stdin=None: ARM.gh_api(a, stdin=stdin))


def make_handler(config_path, state_path, extra_origins=(), env=None, http=None, arm=ARM, put_settings=None, read_cloud=True):
    allowed = ORIGINS | set(extra_origins)
    live_file = os.path.join(os.path.dirname(os.path.abspath(state_path)), LIVE_FILE)
    settings_file = os.path.join(os.path.dirname(os.path.abspath(state_path)), SETTINGS_FILE)
    put_settings = put_settings or _real_put

    def local_settings():
        try:
            with open(settings_file) as f:
                return S.valid(json.load(f))
        except (OSError, ValueError):
            return None

    def save_local(s):
        os.makedirs(os.path.dirname(settings_file), exist_ok=True)
        with open(settings_file, 'w') as f:
            json.dump(s, f)

    def push(live, unit):
        """Write novig/settings.json on nba-data and keep a local copy. Returns True, or False if GitHub could not be written."""
        s = {'live': bool(live), 'unit_usd': unit}
        try:
            s = put_settings(s) or s
            ok = True
        except Exception:
            return False                                  # the recorder still reads the old file, so the local copy must not claim the new one
        save_local(dict(s, t=int(time.time())))
        return ok

    def unit_now(cfg_unit):
        return S.unit_of(local_settings(), cloud['v']) or cfg_unit       # a live-off write keeps the newest 1u, wherever it was set

    def armed():
        try:
            with open(live_file) as f:
                return bool(json.load(f).get('armed'))
        except (OSError, ValueError):
            return False

    def set_armed(on):
        if on:
            os.makedirs(os.path.dirname(live_file), exist_ok=True)
            with open(live_file, 'w') as f:
                json.dump({'armed': True, 'at': int(time.time())}, f)
        elif os.path.exists(live_file):
            os.remove(live_file)
    cache = {'t': 0, 'v': None}
    cloud = {'t': 0 if read_cloud else float('inf'), 'v': None}
    store = K.Store(os.path.dirname(os.path.abspath(state_path)))
    tstore = K.Store(os.path.join(os.path.dirname(os.path.abspath(state_path)), 'trading'))   # the bot subaccount's trading key (kept on Disconnect: it is the only copy)
    sub = {'t': 0, 'v': None}

    def trading_info(e):
        """{'key_tail', 'label', 'balance_usd'} of the saved trading key's subaccount, None if there is none; read with the management key, cached."""
        t = tstore.load()
        if not t:
            return None
        if time.time() - sub['t'] > TTL:
            info = {'key_tail': t['key_id'][-4:], 'label': SA.LABEL, 'balance_usd': None}
            try:
                for s in SA.list_subs(A.Reader(e, http)):
                    if s['keyId'] == t['key_id']:
                        info.update(label=s.get('label') or SA.LABEL, balance_usd=float(A._dollars(s.get('balance') or '0')))
            except Exception:
                pass
            sub.update(t=time.time(), v=info)
        return sub['v']
    base = lambda: os.environ if env is None else env

    def effective():
        return K.effective_env(base(), store)

    def bal():
        if time.time() - cache['t'] > TTL:
            e, _ = effective()
            cache.update(t=time.time(), v=balances(A.Reader(e, http), e))
        return cache['v']

    def verify(key, key_id, host):
        """The read-only signature check (POST /v3/echo) with the pasted key, before anything is saved. Returns None when it passes, else (status, code)."""
        probe = {'NOVIG_KEY_ID': key_id, 'NOVIG_KEY_PATH': 'in-memory', 'NOVIG_HOST': host, 'NOVIG_ALLOW_PRODUCTION': '1'}   # reads only: echo and GETs
        r = A.Reader(probe, http)
        r._key = key
        try:
            return None if r.echo() else (400, 'echo_mismatch')
        except A.ReadError as e:
            if e.reason == 'network':
                return 502, 'network'
            return (400, 'key_rejected') if e.http in (400, 401, 403) else (502, 'exchange_error')
        except Exception:
            return 502, 'exchange_error'

    money = threading.Lock()                              # one transfer at a time: a double click must not move the money twice

    class H(BaseHTTPRequestHandler):
        timeout = 20                                      # an idle connection is dropped

        def _cors(self):
            o = self.headers.get('Origin')
            if o in allowed:
                self.send_header('Access-Control-Allow-Origin', o)
                self.send_header('Vary', 'Origin')
                self.send_header('Access-Control-Allow-Private-Network', 'true')

        def _json(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self._cors()
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _path(self):
            return self.path.split('?')[0]

        def do_OPTIONS(self):
            path = self._path()
            if path not in ('/state',) + WRITE_PATHS:
                self.send_response(404)
                self.end_headers()
                return
            if self.headers.get('Origin') not in allowed:        # a preflight from anywhere else gets no CORS headers, so the browser stops there
                self.send_response(403)
                self.end_headers()
                return
            self.send_response(204)
            self._cors()
            self.send_header('Access-Control-Allow-Methods', 'POST' if path in WRITE_PATHS else 'GET')
            if path in WRITE_PATHS:
                self.send_header('Access-Control-Allow-Headers', 'Content-Type')
                self.send_header('Access-Control-Max-Age', '600')
            self.end_headers()

        def do_GET(self):
            if (self.headers.get('Host') or '').rsplit(':', 1)[0] not in ('127.0.0.1', 'localhost') or self._path() != '/state':
                self.send_response(404)
                self.end_headers()
                return
            e, src = effective()
            cfg = C.load(config_path, e)
            ls = local_settings()
            if time.time() - cloud['t'] > 60:                 # the page's 1u from any device (Firestore), at most once a minute
                cloud.update(t=time.time(), v=S.read_firestore())
            u = S.unit_of(ls, cloud['v'])
            st = state(L.load(state_path), S.scale(cfg, u) if u else cfg, bal(), e, source=src)
            st['unit_cloud'] = cloud['v']
            st['live_settings'] = ls
            st['live_armed'] = armed()
            st['trading_key'] = trading_info(e) if src else None
            self._json(200, st)

        def _body(self):
            """The JSON object of a write request, or None after answering the error (origin, content type, size, shape)."""
            if self.headers.get('Origin') not in allowed:
                self._json(403, {'ok': False, 'error': 'origin_not_allowed'})
                return None
            if (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json':
                self._json(415, {'ok': False, 'error': 'content_type_must_be_json'})
                return None
            try:
                n = int(self.headers.get('Content-Length') or '')
            except ValueError:
                n = -1
            if n < 0:
                self._json(411, {'ok': False, 'error': 'length_required'})
                return None
            if n > MAX_BODY:
                self._json(413, {'ok': False, 'error': 'body_too_large'})
                return None
            try:
                d = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
            except (ValueError, UnicodeDecodeError):
                self._json(400, {'ok': False, 'error': 'invalid_json'})
                return None
            if not isinstance(d, dict):
                self._json(400, {'ok': False, 'error': 'invalid_json'})
                return None
            return d

        def do_POST(self):
            path = self._path()
            if path not in WRITE_PATHS:
                self.send_response(404)
                self.end_headers()
                return
            d = self._body()
            if d is None:
                return
            if path == '/unit':
                try:
                    unit = S.parse_unit(d.get('unit_usd'))
                except ValueError:
                    self._json(400, {'ok': False, 'error': 'invalid_unit', 'message': 'invalid unit'})
                    return
                on = armed()
                ok = push(on, unit)
                cache['t'] = 0
                if not ok:
                    self._json(502, {'ok': False, 'error': 'settings_failed', 'message': 'settings failed', 'unit_usd': unit})
                    return
                self._json(200, {'ok': True, 'unit_usd': unit, 'live': on})
                return
            if path in ('/trading_key', '/trading_withdraw'):
                if not money.acquire(blocking=False):
                    self._json(409, {'ok': False, 'error': 'transfer_running', 'message': 'transfer running'})
                    return
                try:
                    self._trading_key(d) if path == '/trading_key' else self._trading_withdraw(d)
                finally:
                    money.release()
                return
            immediate = None
            if path == '/live_off' or path == '/disconnect' and armed():
                immediate = push(False, unit_now(C.load(config_path, base())['unit_usd']))   # the recorder stops at the next lock poll
                try:
                    arm.disarm()
                except arm.ArmError as e:                     # live could not be turned off: keep everything as it is and say so
                    self._json(502, {'ok': False, 'error': e.code, 'message': safe_text(e.code.replace('_', ' '))})
                    return
                if not immediate:                             # a running recorder reads only that file, so it is still trading: say so, and keep Turn off live on the page
                    self._json(502, {'ok': False, 'error': 'live_off_incomplete', 'message': 'live off incomplete'})
                    return
                set_armed(False)
            if path == '/live_off':
                self._json(200, {'ok': True, 'live': False, 'immediate': immediate})
                return
            if path == '/disconnect':
                gone = store.clear()
                if os.path.exists(settings_file):
                    os.remove(settings_file)
                cache['t'] = 0
                self._json(200, {'ok': True, 'connected': False, 'removed': gone})
                return
            try:
                key_id, host = K.parse_key_id(d.get('key_id')), K.parse_host(d.get('host'))
                key, pem = K.parse_pem(d.get('private_key_pem'))
            except K.Invalid as e:
                self._json(400, {'ok': False, 'error': e.code, 'message': safe_text(e.code.replace('_', ' '))})
                return
            live = d.get('live') is True
            if live and not C.is_production(host):
                self._json(400, {'ok': False, 'error': 'live_needs_production', 'message': 'live needs production'})
                return
            bad = verify(key, key_id, host)
            if bad:
                self._json(bad[0], {'ok': False, 'error': bad[1], 'message': safe_text(bad[1].replace('_', ' '))})
                return
            try:
                store.save(key_id, pem, host)
            except OSError as e:
                self._json(500, {'ok': False, 'error': 'could_not_save', 'message': safe_text(type(e).__name__)})
                return
            cache['t'] = 0                                       # the next /state reads the new account at once
            tk = tstore.load() if live else None
            if live:
                try:
                    if tk:                                        # the recorder orders with the bot subaccount's trading key when there is one
                        with open(tstore.key_path) as f:
                            arm.arm(tk['key_id'], f.read())
                    else:
                        arm.arm(key_id, pem)
                except arm.ArmError as e:                     # the key is saved here (read-only works); live is not on
                    self._json(502, {'ok': False, 'connected': True, 'live': False, 'error': e.code, 'message': safe_text(e.code.replace('_', ' '))})
                    return
                try:                                           # a saved bot unit wins: the page's box starts at $10 in a new browser
                    unit = S.unit_of(local_settings(), cloud['v'] or (S.read_firestore() if read_cloud else None))
                    if not unit:
                        unit = S.parse_unit(d['unit_usd']) if d.get('unit_usd') is not None else C.load(config_path, base())['unit_usd']
                except ValueError:
                    unit = unit_now(C.load(config_path, base())['unit_usd'])
                if not push(True, unit):                       # secrets are set, but the recorder trades only once this file says live
                    self._json(502, {'ok': False, 'connected': True, 'live': False, 'error': 'settings_failed', 'message': 'settings failed'})
                    return
                set_armed(True)
            out = {'ok': True, 'connected': True, 'host_kind': 'production' if C.is_production(host) else 'paper'}
            if live:
                out['live'] = True
                out['trading_key'] = bool(tk)                  # False: orders will be refused until Create trading key is run
            self._json(200, out)

        def _trading_withdraw(self, d):
            def err(code, status=400):
                self._json(status, {'ok': False, 'error': code, 'message': safe_text(code.replace('_', ' ').lower())})
            e, src = effective()
            t = tstore.load()
            if not src:
                return err('not_connected')
            if not t:
                return err('no_trading_key')
            if d.get('confirm') is not True:
                return err('confirm_required')
            r = A.Reader(e, http)
            try:
                bal = SA.balance_of(r, t['key_id'])
                try:
                    amount = SA.withdraw_amount(d.get('amount_usd'), bal)
                except ValueError as x:
                    return err('nothing_to_withdraw' if str(x) == 'empty' else 'invalid_amount')
                transfer = SA.fund_and_wait(r, t['key_id'], amount, 'vault-bot-out-%s-%d' % (t['key_id'][:8], int(time.time())), direction='defund')
            except A.ReadError as x:
                return err(x.reason if x.http and x.http < 500 or x.reason == 'transfer_unknown' else 'exchange_error', 400 if x.http and x.http < 500 else 502)
            except (OSError, ValueError):
                return err('exchange_error', 502)
            sub['t'] = 0
            cache['t'] = 0
            info = trading_info(e) or {}
            self._json(200, {'ok': True, 'transfer': transfer, 'balance_usd': info.get('balance_usd')})

        def _trading_key(self, d):
            def err(code, status=400):
                self._json(status, {'ok': False, 'error': code, 'message': safe_text(code.replace('_', ' ').lower())})
            e, src = effective()
            if not src:
                return err('not_connected')
            if not C.is_production(e.get('NOVIG_HOST', '')):
                return err('live_needs_production')
            try:
                amount = SA.parse_amount(d.get('fund_usd'))
            except ValueError:
                return err('invalid_amount')
            if amount and d.get('confirm') is not True:
                return err('confirm_required')
            r = A.Reader(e, http)
            created = False
            try:
                t = tstore.load()
                if t and not any(s['keyId'] == t['key_id'] for s in SA.list_subs(r)):
                    keep = os.path.join(os.path.dirname(os.path.abspath(state_path)), 'trading-old-%d' % int(time.time()))
                    os.rename(os.path.dirname(tstore.key_path), keep)   # not listed on Novig: make a new one, but never delete the only copy of a key
                    t = None
                if not t:
                    priv, pub = SA.new_keypair()
                    kid = SA.open_sub(r, pub)
                    tstore.save(kid, priv, e['NOVIG_HOST'])
                    t, created = tstore.load(), True
                transfer = SA.fund_and_wait(r, t['key_id'], amount, 'vault-bot-%s-%d' % (t['key_id'][:8], int(time.time()))) if amount else None
            except A.ReadError as x:
                return err(x.reason if x.http and x.http < 500 or x.reason == 'transfer_unknown' else 'exchange_error', 400 if x.http and x.http < 500 else 502)
            except (OSError, ValueError):
                return err('exchange_error', 502)
            sub['t'] = 0
            cache['t'] = 0
            if not created and not armed():                   # adding money never turns live trading on
                info = trading_info(e) or {}
                self._json(200, {'ok': True, 'created': False, 'live': False, 'key_tail': t['key_id'][-4:], 'label': info.get('label', SA.LABEL),
                                 'balance_usd': info.get('balance_usd'), 'transfer': transfer})
                return
            try:
                with open(tstore.key_path) as f:
                    arm.arm(t['key_id'], f.read())
            except arm.ArmError as x:
                self._json(502, {'ok': False, 'created': created, 'live': False, 'error': x.code, 'message': safe_text(x.code.replace('_', ' '))})
                return
            if not push(True, unit_now(C.load(config_path, base())['unit_usd'])):
                self._json(502, {'ok': False, 'created': created, 'live': False, 'error': 'settings_failed', 'message': 'settings failed'})
                return
            set_armed(True)
            info = trading_info(e) or {}
            self._json(200, {'ok': True, 'created': created, 'live': True, 'key_tail': t['key_id'][-4:], 'label': info.get('label', SA.LABEL),
                             'balance_usd': info.get('balance_usd'), 'transfer': transfer})

        def log_message(self, *a):
            pass
    return H


def crypto_ok():
    try:
        import cryptography, requests  # noqa: F401
        return True
    except ImportError:
        return False


def serve(config_path, state_path, port=8766, extra_origins=()):
    if not crypto_ok():
        # Without it every Connect fails; stop here with the fix instead of a confusing modal error.
        raise SystemExit('This Python is missing the "cryptography" or "requests" package, so the bot cannot check your Novig key.\n'
                         'Start the bot with:  bash novig-bot/serve.sh')
    srv = ThreadingHTTPServer(('127.0.0.1', port), make_handler(config_path, state_path, extra_origins))
    print('serving http://127.0.0.1:%d/state (read only, local). Ctrl+C to stop.' % port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass

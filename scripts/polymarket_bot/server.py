"""Read-only local status for the Plays page. Binds to 127.0.0.1 only, serves GET /state, never accepts an order,
and never returns keys, raw orders or raw exchange responses. Only these sites may read it from a browser, so
another page you happen to visit cannot read your fills:

    python3 -m scripts.polymarket_bot serve            # http://127.0.0.1:8765/state
"""
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import config as C, ledger as L

ORIGINS = {'https://vaultfantasy.com', 'https://www.vaultfantasy.com', 'http://localhost:4188', 'http://localhost:4173',
           'http://127.0.0.1:4188', 'http://127.0.0.1:4173'}
KEEP = ('play_id', 'trigger', 'mode', 'name', 'mkt', 'line', 'side', 'start', 'slug', 'outcome', 'qty', 'dry_qty', 'filled',
        'avg_px', 'avg_fee', 'cost_usd', 'limit', 'p_logged', 'fee_coef', 'settled', 'result', 'pnl_usd', 'unconfirmed', 't')


def state(led, cfg, now=None):
    now = now or time.time()
    rows = [{k: r[k] for k in KEEP if k in r} for r in led['rows'].values()]
    live = [r for r in rows if r.get('mode') == 'live']
    return {
        'v': 1, 'now': int(now), 'last_run': led.get('last_run'), 'last_mode': led.get('last_mode'),
        'live_allowed': bool(cfg['live_allowed']), 'kill_switch': bool(cfg['kill_switch']),
        'bankroll_usd': cfg['bankroll_usd'], 'unit_usd': cfg['unit_usd'], 'caps': cfg['caps'],
        'open_usd': round(sum(r.get('cost_usd', 0) for r in live if r.get('filled') and not r.get('settled')), 2),
        'rows': rows,
    }


def make_handler(config_path, state_path, extra_origins=()):
    allowed = ORIGINS | set(extra_origins)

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
            body = json.dumps(state(L.load(state_path), C.load(config_path))).encode()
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


def serve(config_path, state_path, port=8765, extra_origins=()):
    srv = HTTPServer(('127.0.0.1', port), make_handler(config_path, state_path, extra_origins))
    print('serving http://127.0.0.1:%d/state (read only, local). Ctrl+C to stop.' % port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass

"""Settings. Live trading needs three separate yeses: --live on the command line, live_allowed true in
the config file, and the key pair in the environment. The kill switch (config or POLYMARKET_BOT_KILL)
stops new orders in either mode."""
import json
import os

DEFAULTS = {
    'live_allowed': False,
    'kill_switch': False,
    # configuration, not fitted numbers: pick them for your own bankroll
    'unit_usd': 10.0,
    'caps': {
        'max_per_play_usd': 10.0,
        'max_per_market_usd': 10.0,
        'max_per_night_usd': 50.0,
        'max_open_usd': 100.0,
        'daily_loss_stop_usd': 30.0,
    },
    'triggers': {
        'rule_c': {'enabled': True},
        'aplus': {'enabled': True, 'markets': ['pts', 'pra']},
    },
    'min_minutes_before_start': 10,
    'max_hours_before_start': 24,
    'min_price': 0.05,
    'max_price': 0.95,
    'max_attempts_per_play': 3,
    'fee': {'coefficient': 'market', 'fallback_coefficient': 0.0695, 'taker_rebate': 0.70},
}


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(out.get(k), dict) and isinstance(v, dict) else v
    return out


def load(path):
    over = {}
    if path and os.path.exists(path):
        with open(path) as f:
            over = json.load(f)
    cfg = _merge(DEFAULTS, over)
    if os.environ.get('POLYMARKET_BOT_KILL', '').lower() in ('1', 'true', 'yes'):
        cfg['kill_switch'] = True
    return cfg

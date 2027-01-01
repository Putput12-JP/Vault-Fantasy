"""Settings. Live trading needs ALL of: --live on the command line, live_allowed true in the config file, and the key pair in the environment
(NOVIG_KEY_ID, NOVIG_KEY_PATH). The production host (https://api.novig.com, real money) also needs NOVIG_ALLOW_PRODUCTION=1. The kill switch (config
or NOVIG_BOT_KILL) stops new orders in either mode."""
import json
import os

from scripts.polymarket_bot.config import NIGHT_PLAYS
from scripts.polymarket_bot.preset7 import P7

PAPER = 'https://api.paper.novig.com'
PRODUCTION = 'https://api.novig.com'

DEFAULTS = {
    'live_allowed': False,
    'kill_switch': False,
    # Flat staking in units, as the Polymarket bot: 1u = bankroll_usd x unit_pct, held fixed in dollars. Configuration, not fitted.
    'bankroll_usd': 1000.0,
    'unit_pct': 0.01,
    'equity_unit_pct': None,
    'edge_sizing': {'enabled': False, 't15': 0.03, 't20': 0.05, 'max_mult': 2.0, 'overlap_min_edge': 0.015,
                    'clv_gate_min_n': 0, 'clv_gate_min_clv': 0.015, 'require_sharp_confirm': False},
    'maker': {'enabled': False, 'max_over_ceiling': 0.02, 'cancel_before_start_s': 120, 'min_ttl_s': 60, 'adverse_drop_tol': 0.005, 'min_edge': None},
    'caps_units': {'per_play': 1.0, 'per_market': 1.0, 'per_night': float(NIGHT_PLAYS), 'per_night_profit_max': None, 'open': float(NIGHT_PLAYS), 'daily_loss_stop': 3.0},
    # Only m6_edge and preset7 trade. rule_c and reb_a were retired 2026-12-19: the keys stay so an old config loads, but polymarket_bot.feed.RETIRED_TRIGGERS keeps them off even if a file says enabled.
    'triggers': {
        'rule_c': {'enabled': False, 'markets': ['pts', 'pra'], 'weight': 1.0},
        'm6_edge': {'enabled': True, 'markets': [], 'weight': 1.0},
        'reb_a': {'enabled': False, 'markets': [], 'weight': 1.0},
        'preset7': {'enabled': True, 'markets': [], 'weight': 1.0},
        'nfl_prop': {'enabled': False, 'markets': [], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.02},
        'cbb_book': {'enabled': False, 'markets': [], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.02},
        'nba_book': {'enabled': False, 'markets': [], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.02},
        'cfb_book': {'enabled': False, 'markets': [], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.02},
        'm6_high': {'enabled': False, 'markets': ['pts', 'reb', '3pm'], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.02, 'min_m6_edge': 0.04},
        'nba_steam': {'enabled': False, 'markets': [], 'weight': 1.0, 'fair_buffer': 0.0, 'min_edge': 0.0, 'min_steam': 0.04, 'max_slip': 0.015, 'max_price': 0.70},
    },
    # The same caps the page and the Polymarket bot use (nba/scripts/preset7_config.py). Overriding them makes the bot trade a different set from the page.
    'preset7_caps': {'nightly_cap': P7.PRESET7_NIGHTLY_CAP, 'max_per_player': P7.PRESET7_MAX_PER_PLAYER},
    # The recorder's pick: 'best_price' = every M6 Edge and 7 Presets qualifier priced on Novig, biggest edge under fair first (pool.py). 'page' = the page's
    # Plays list, M6 Edge first (the rule until Dec 22 2026). Runs outside the recorder have no qualifier list and always use the page's.
    'pick': 'best_price',
    # How far over the play's stored fair the bot may pay, in price (0.0 = strictly at or under fair after fees). Returned to 0.0 on Dec 22 2026:
    # paying over fair is negative EV by our own fair and consumes nightly/game cap slots. Never above MAX_FAIR_BUFFER.
    'fair_buffer': 0.0,
    'min_minutes_before_start': 2,       # plays lock from T-15 to about T-5 (5 min polls); 10 dropped late locks (Dec 20: 2 of 12)
    'max_hours_before_start': 24,
    'min_price': 0.05,
    'max_price': 0.95,
    'max_attempts_per_play': 3,
    # Taker fee = coefficient x p x (1 - p), read per market from market.fee.preGame (null = not charged). fallback_coefficient is used only when a
    # market has no fee object at all: 0.03 is the documented pre-game coefficient for game lines (docs.novig.com/api/concepts/fees), the harsher reading.
    # No rebate is assumed: the Taker Rebate Program is tiered by 30-day volume, so it is not modelled.
    'fee': {'fallback_coefficient': 0.03, 'taker_rebate': 0.0},
}


MAX_FAIR_BUFFER = 0.05


def buffer_of(v):
    """The buffer to use: a number from 0 to MAX_FAIR_BUFFER. Anything else (text, nan, negative, a 2 meant as 2 points) means no buffer, the strict rule."""
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= MAX_FAIR_BUFFER
    return float(v) if ok else 0.0


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(out.get(k), dict) and isinstance(v, dict) else v
    return out


def host(env=None):
    env = os.environ if env is None else env
    return (env.get('NOVIG_HOST') or PAPER).rstrip('/')


def is_production(h):
    return h.rstrip('/').lower() == PRODUCTION


def killed(cfg, env=None):
    env = os.environ if env is None else env
    return bool(cfg.get('kill_switch')) or env.get('NOVIG_BOT_KILL', '').lower() in ('1', 'true', 'yes')


def load(path, env=None):
    over = {}
    if path and os.path.exists(path):
        with open(path) as f:
            over = json.load(f)
    cfg = _merge(DEFAULTS, over)
    cfg['fair_buffer'] = buffer_of(cfg.get('fair_buffer'))
    for tc in (cfg.get('triggers') or {}).values():
        if isinstance(tc, dict):
            if 'fair_buffer' in tc:
                tc['fair_buffer'] = buffer_of(tc['fair_buffer'])
            if 'min_edge' in tc:
                tc['min_edge'] = buffer_of(tc['min_edge'])
    cfg['unit_usd'] = round(cfg['bankroll_usd'] * cfg['unit_pct'], 2)
    cu = cfg['caps_units']
    pmax = cu.get('per_night_profit_max')
    cfg['caps'] = {'max_per_play_usd': cu['per_play'] * cfg['unit_usd'], 'max_per_market_usd': cu['per_market'] * cfg['unit_usd'],
                   'max_per_night_usd': cu['per_night'] * cfg['unit_usd'],
                   'max_per_night_profit_usd': (float(pmax) * cfg['unit_usd']) if pmax is not None else None,
                   'max_open_usd': cu['open'] * cfg['unit_usd'],
                   'daily_loss_stop_usd': cu['daily_loss_stop'] * cfg['unit_usd']}
    if killed(cfg, env):
        cfg['kill_switch'] = True
    return cfg


def live_refusal(live, cfg, env=None):
    """Why a run may not go live, or None when every gate is open. Dry runs never call this."""
    env = os.environ if env is None else env
    if not live:
        return 'not --live'
    if not cfg.get('live_allowed'):
        return 'live_allowed is false in the config'
    if not (env.get('NOVIG_KEY_ID') and env.get('NOVIG_KEY_PATH')):
        return 'NOVIG_KEY_ID and NOVIG_KEY_PATH must be set'
    if is_production(host(env)) and env.get('NOVIG_ALLOW_PRODUCTION') != '1':
        return 'NOVIG_HOST is the production exchange (real money); set NOVIG_ALLOW_PRODUCTION=1 to allow it'
    return None

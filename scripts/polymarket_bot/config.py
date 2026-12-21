"""Settings. Live trading needs three separate yeses: --live on the command line, live_allowed true in
the config file, and the key pair in the environment. The kill switch (config or POLYMARKET_BOT_KILL)
stops new orders in either mode."""
import json
import os

from .preset7 import P7

# The most plays the official set can hold in one night: nba-m6-edge's cap (sharp-money/v2/gates.js M6_CAP2, 10 a night from Dec 19 2026)
# plus nba-7preset's (nba/scripts/preset7_config.py). The nightly and open caps match it at 1u a play, so the bot can take every official play.
# tests/test_polymarket_bot.py fails if gates.js changes M6_CAP2 without this.
M6_NIGHTLY_CAP = 10
SHARED_CAP = 10              # gates.js GATES.SHARED_CAP: M6 Edge and 7 Presets share 10 a night (Dec 20 2026 decision)
NIGHT_PLAYS = SHARED_CAP

DEFAULTS = {
    'live_allowed': False,
    'kill_switch': False,
    # Sizing is in units. 1u = bankroll_usd x unit_pct, held fixed as dollars and re-based by hand (monthly), so a
    # losing streak does not quietly shrink the unit mid-night. Flat staking only: the records are flat 1u, and the
    # old 1u to 5u ladder did not predict results forward (docs/sharps-audit-2026-11-18.md). Configuration, not fitted.
    'bankroll_usd': 1000.0,
    'unit_pct': 0.01,
    'caps_units': {
        'per_play': 1.0,
        'per_market': 1.0,
        'per_night': float(NIGHT_PLAYS),   # every official play of a night (was 5, the old nightly top 5)
        'open': float(NIGHT_PLAYS),        # was 10
        'daily_loss_stop': 3.0,
    },
    'triggers': {
        # Only m6_edge and preset7 trade. rule_c and reb_a were retired 2026-12-19: the keys stay so an old config loads, but feed.RETIRED_TRIGGERS keeps them off even if a file says enabled. m6_edge and preset7 trade every market the exchange lists (markets: [] = all); set a list to narrow one.
        'rule_c': {'enabled': False, 'markets': ['pts', 'pra'], 'weight': 1.0},
        'm6_edge': {'enabled': True, 'markets': [], 'weight': 1.0},
        'reb_a': {'enabled': False, 'markets': [], 'weight': 1.0},
        'preset7': {'enabled': True, 'markets': [], 'weight': 1.0},
    },
    # nba-7preset volume caps. Default: the same values the page uses (nba/scripts/preset7_config.py, mirrored in gates.js). Overriding them
    # here is allowed but makes the bot trade a different set from the page: tests/test_nba_7preset.py fails if polymarket-bot/config.json does.
    'preset7_caps': {'nightly_cap': P7.PRESET7_NIGHTLY_CAP, 'max_per_player': P7.PRESET7_MAX_PER_PLAYER},
    # Extra Polymarket market types by Vault stat (merged over match.SPORT_TYPE). Empty: only the types verified against the public gateway are used.
    'sports_market_types': {},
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
    cfg['unit_usd'] = round(cfg['bankroll_usd'] * cfg['unit_pct'], 2)
    cu = cfg['caps_units']
    cfg['caps'] = {'max_per_play_usd': cu['per_play'] * cfg['unit_usd'], 'max_per_market_usd': cu['per_market'] * cfg['unit_usd'],
                   'max_per_night_usd': cu['per_night'] * cfg['unit_usd'], 'max_open_usd': cu['open'] * cfg['unit_usd'],
                   'daily_loss_stop_usd': cu['daily_loss_stop'] * cfg['unit_usd']}
    if os.environ.get('POLYMARKET_BOT_KILL', '').lower() in ('1', 'true', 'yes'):
        cfg['kill_switch'] = True
    return cfg

"""The nba-7preset caps for the bot. The values come from nba/scripts/preset7_config.py, the one Python copy (gates.js holds the JS copy, and
tests/test_nba_7preset.py fails if the two differ). Loaded by file path so the bot does not import the NBA pipeline."""
import importlib.util
import os
from datetime import datetime, timedelta, timezone

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'nba', 'scripts', 'preset7_config.py')
_spec = importlib.util.spec_from_file_location('preset7_config', PATH)
P7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P7)

try:
    from zoneinfo import ZoneInfo
    CT = ZoneInfo('America/Chicago')
except Exception:                                   # no tz database: a fixed CST offset is right for the NBA season outside the Mar-Nov DST weeks
    CT = timezone(timedelta(hours=-6))


def night_ct(start):
    """The night a game belongs to: its Central date, as gates.js nightOf."""
    return datetime.fromtimestamp(start, CT).strftime('%Y-%m-%d')


def rank_of(play):
    """P7.rank_key for a ledger row: presets matched, agree (missing = 0), Grade v2 points, blended edge, price, id (nba/scripts/preset7_config.py)."""
    f = play.get('first') or {}
    return P7.rank_key(play.get('presetCount'), f.get('p7Agree'), f.get('p7Pts'), f.get('p7Edge'), (f.get('price') or {}).get('p'), play.get('id'))


def keep_ids(plays, nightly_cap, per_player):
    """Ids of the nba-7preset plays that fit the price cap and the caps. Same ranking and slot order as gates.js (earlier tip first, then rank)."""
    plays = [p for p in plays if P7.price_ok(((p.get('first') or {}).get('price') or {}).get('p'))]      # the -233 price cap, as the page's rule (a tagged forward row is already inside it)
    items = [{'id': p['id'], 'night': night_ct(p['start']), 'pid': (p.get('prop') or {}).get('pid') or p['id'], 'start': p['start'], 'rank': rank_of(p)}
             for p in plays]
    return set(P7.apply_caps(items, nightly_cap, per_player))

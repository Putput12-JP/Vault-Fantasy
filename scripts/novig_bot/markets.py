"""Find the Novig market for a play. Public catalog reads, no key. A prop market is one (player, stat, strike) with two outcomes, side OVER and UNDER.

Over at line L buys the OVER outcome of the strike-L market, Under buys UNDER. Matching is by game start time, normalised name, stat and strike; zero or
more than one match is a skip. The book is keyed by outcome: a bid on outcome A at p is liquidity to buy B at 1 - p, so B's asks are 1 minus A's bids.
One contract pays 1 cent, so a dollar cost is price x qty / 100."""
import re
from decimal import Decimal

from scripts.polymarket_bot.match import norm_name

STAT_TYPE = {'pts': 'POINTS', 'reb': 'REBOUNDS', 'ast': 'ASSISTS', '3pm': 'THREE_POINTERS_MADE', 'pra': 'POINTS_REBOUNDS_ASSISTS',
             'pr': 'POINTS_REBOUNDS', 'pa': 'POINTS_ASSISTS', 'ra': 'REBOUNDS_ASSISTS', 'stl': 'STEALS', 'blk': 'BLOCKS'}
ALIAS = {'alex sarr': 'alexandre sarr', 'nic claxton': 'nicolas claxton', 'herb jones': 'herbert jones', 'bub carrington': 'carlton carrington'}
DESC = re.compile(r'^(?P<name>.+?)\s+(?P<k>-?[\d.]+)\s+[A-Z_]+$')


def _canon(name):
    n = norm_name(name)
    return ALIAS.get(n, n)


def player_of(mk):
    m = DESC.match(mk.get('description') or '')
    return m.group('name') if m else None


def pick_events(events, start, window=2 * 3600):
    """Pregame events whose start (ms) is within the window of the play's start (s), closest first."""
    ok = [e for e in events if e.get('startsTs') and str(e.get('status', 'OPEN_PREGAME')).startswith('OPEN_PREGAME')
          and abs(e['startsTs'] / 1000 - start) <= window]
    return sorted(ok, key=lambda e: abs(e['startsTs'] / 1000 - start))


def find_markets(markets, name, stat, line):
    want = _canon(name)
    mtype = STAT_TYPE.get(stat)
    hits = []
    for m in markets:
        if mtype is None or m.get('marketType') != mtype or m.get('status') != 'OPEN':
            continue
        who = player_of(m)
        try:
            k = float(m.get('strike'))
        except (TypeError, ValueError):
            continue
        if who is None or _canon(who) != want or abs(k - float(line)) > 1e-9:
            continue
        if sorted(o.get('side') for o in m.get('outcomes') or []) != ['OVER', 'UNDER']:
            continue
        hits.append(m)
    return hits


def outcome_ids(mk, side):
    """(outcomeId to buy, outcomeId of the other side)."""
    want = 'OVER' if side == 'over' else 'UNDER'
    buy = next(o['outcomeId'] for o in mk['outcomes'] if o['side'] == want)
    other = next(o['outcomeId'] for o in mk['outcomes'] if o['side'] != want)
    return buy, other


def ask_levels(book, other_id):
    """[(price, qty)] we can buy at, cheapest first: 1 minus the bids resting on the opposite outcome. [] when that side is empty (one-sided or missing book)."""
    bids = ((book or {}).get('orders') or {}).get(other_id) or []
    return sorted((Decimal(1) - Decimal(str(b['price'])), Decimal(str(b['qty']))) for b in bids if int(b.get('qty') or 0) > 0)


def fee_coef(mk, fee_cfg):
    """Taker coefficient for a pre-game fill. fee.preGame null = not charged (0). No fee object: the documented fallback. Old shape (no preGame key):
    charged WHEN_LIVE = not charged before the game, ALWAYS = the market's coefficient."""
    fee = mk.get('fee')
    if not isinstance(fee, dict):
        return float(fee_cfg['fallback_coefficient'])
    if 'preGame' in fee:
        pg = fee['preGame']
        return float(pg['coefficient']) if pg else 0.0
    if fee.get('charged') == 'ALWAYS':
        return float(fee.get('coefficient') or 0)
    return 0.0 if fee.get('charged') == 'WHEN_LIVE' else float(fee_cfg['fallback_coefficient'])


def snap_down(price):
    """Largest price on the Novig grid at or below `price` (0.001 steps to 0.050, 0.005 to 0.945, 0.001 above). None below 0.001."""
    milli = int(float(price) * 1000 + 1e-6)
    if milli < 1:
        return None
    if milli > 999:
        milli = 999
    if 51 <= milli <= 949:
        milli -= milli % 5
    return '%.3f' % (milli / 1000)

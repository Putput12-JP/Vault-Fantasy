"""Find the Novig market for a play. Public catalog reads, no key. A prop market is one (player, stat, strike) with two outcomes, side OVER and UNDER.

Over at line L buys the OVER outcome of the strike-L market, Under buys UNDER. Matching is by game start time, normalised name, stat and strike; zero or
more than one match is a skip. The book is keyed by outcome: a bid on outcome A at p is liquidity to buy B at 1 - p, so B's asks are 1 minus A's bids.
One contract pays 1 cent, so a dollar cost is price x qty / 100."""
import re
from decimal import Decimal

from scripts.polymarket_bot.match import norm_name

LEAGUE = {'nba': 'NBA', 'nfl': 'NFL', 'cbb': 'NCAAB', 'cfb': 'NCAAF'}
STAT_TYPE = {'pts': 'POINTS', 'reb': 'REBOUNDS', 'ast': 'ASSISTS', '3pm': 'THREE_POINTERS_MADE', 'pra': 'POINTS_REBOUNDS_ASSISTS',
             'pr': 'POINTS_REBOUNDS', 'pa': 'POINTS_ASSISTS', 'ra': 'REBOUNDS_ASSISTS', 'stl': 'STEALS', 'blk': 'BLOCKS'}
NFL_STAT_TYPE = {
    'pass_td': 'PASSING_TOUCHDOWNS', 'rec': 'RECEPTIONS', 'rec_yd': 'RECEIVING_YARDS', 'rush_yd': 'RUSHING_YARDS',
    'pass_yd': 'PASSING_YARDS', 'rush_att': 'RUSHING_ATTEMPTS', 'pass_att': 'PASSING_ATTEMPTS',
    'pass_cmp': 'PASSING_COMPLETIONS', 'rush_rec': 'RUSHING_AND_RECEIVING_YARDS',
    'pass_rush': 'PASSING_AND_RUSHING_YARDS', 'td': 'TOUCHDOWNS',
}
GAME_TYPE = {'ml': 'MONEY', 'sp': 'SPREAD', 'tot': 'TOTAL'}
SIDE_MAP = {'over': 'OVER', 'under': 'UNDER', 'home': 'HOME', 'away': 'AWAY'}
ALIAS = {'alex sarr': 'alexandre sarr', 'nic claxton': 'nicolas claxton', 'herb jones': 'herbert jones', 'bub carrington': 'carlton carrington'}
DESC = re.compile(r'^(?P<name>.+?)\s+(?P<k>-?[\d.]+)\s+[A-Z_]+$')


def stat_type(stat, sport='nba'):
    return NFL_STAT_TYPE.get(stat) if sport == 'nfl' else STAT_TYPE.get(stat)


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


def find_markets(markets, name, stat, line, sport='nba'):
    want = _canon(name)
    mtype = stat_type(stat, sport)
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


TEAM_ABBR_ALIAS = {
    'GS': 'GSW', 'GSW': 'GS', 'SA': 'SAS', 'SAS': 'SA', 'NO': 'NOP', 'NOP': 'NO',
    'NY': 'NYK', 'NYK': 'NY', 'UTAH': 'UTA', 'UTA': 'UTAH', 'WSH': 'WAS', 'WAS': 'WSH',
    'PHX': 'PHO', 'PHO': 'PHX', 'BKN': 'BRK', 'BRK': 'BKN', 'JAX': 'JAC', 'JAC': 'JAX',
    'LA': 'LAR', 'LAR': 'LA', 'LV': 'LVR', 'LVR': 'LV', 'BLT': 'BAL', 'BAL': 'BLT',
    'CLV': 'CLE', 'CLE': 'CLV', 'HST': 'HOU', 'HOU': 'HST', 'ARZ': 'ARI', 'ARI': 'ARZ',
}


def _abbrs(code):
    c = (code or '').strip().upper()
    if not c:
        return set()
    alt = TEAM_ABBR_ALIAS.get(c)
    return {c, alt} if alt else {c}


def _name_tokens(text):
    """Normalized alphabetic tokens (len >= 3) from a team/school title, dropping betting suffixes."""
    drop = {'OVER', 'UNDER', 'WIN', 'TO', 'ML', 'THE', 'AT', 'VS', 'ST', 'STATE', 'UNIVERSITY'}
    s = ''.join(ch if ch.isalnum() else ' ' for ch in (text or '').upper())
    return {w for w in s.split() if len(w) >= 3 and w.isalpha() and w not in drop}


def _event_matches_game(ev, markets, game, title=None):
    """True when a Novig event matches a V2 game-line play ({away, home}) via home abbr on MONEY/SPREAD or team/school tokens in event description."""
    aways = _abbrs(game.get('away'))
    homes = _abbrs(game.get('home'))
    if not aways or not homes:
        return False
    # Novig MONEY/SPREAD descriptions start with the home abbr (e.g. 'GB', 'GB +2.5', 'LAC'), and TOTAL is 'AWAY @ HOME t...'
    for m in markets:
        d = (m.get('description') or '').strip().upper()
        mt = m.get('marketType')
        if mt == 'TOTAL' and any(d.startswith('%s @ %s ' % (a, h)) for a in aways for h in homes):
            return True
        if mt == 'MONEY' and d in homes:
            desc = (ev.get('description') or '').upper()
            if '@' in desc:
                return True
    desc = (ev.get('description') or '').upper()
    if '@' in desc:
        a_part, _, h_part = desc.partition('@')
        a_toks, h_toks = _name_tokens(a_part), _name_tokens(h_part)
        if (aways & set(a_part.split())) and (homes & set(h_part.split())):
            return True
        # CBB/CFB fallback: match school name tokens from play title (e.g. 'North Carolina -3.5' or 'Michigan to win') on the chosen side
        side = str(game.get('side') or '').lower()
        t_toks = _name_tokens(title)
        if t_toks and side in ('home', 'away'):
            target = h_toks if side == 'home' else a_toks
            other = a_toks if side == 'home' else h_toks
            if (t_toks & target) and not (t_toks & other):
                return True
    return False


def find_game_markets(ev, markets, game, title=None):
    """Match a V2 game-line play ({away, home, m, side, hline, line}) to OPEN Novig MONEY/SPREAD/TOTAL markets."""
    mtype = GAME_TYPE.get(game.get('m'))
    if not mtype or not _event_matches_game(ev, markets, game, title=title):
        return []
    want_sides = ['OVER', 'UNDER'] if mtype == 'TOTAL' else ['AWAY', 'HOME']
    want_strike = game.get('line') if mtype == 'TOTAL' else game.get('hline') if mtype == 'SPREAD' else None
    hits = []
    for m in markets:
        if m.get('marketType') != mtype or m.get('status') != 'OPEN':
            continue
        if sorted(o.get('side') for o in m.get('outcomes') or []) != want_sides:
            continue
        if want_strike is not None:
            try:
                if abs(float(m.get('strike')) - float(want_strike)) > 1e-9:
                    continue
            except (TypeError, ValueError):
                continue
        hits.append(m)
    return hits


def outcome_ids(mk, side):
    """(outcomeId to buy, outcomeId of the other side)."""
    want = SIDE_MAP.get(str(side).lower(), 'UNDER')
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

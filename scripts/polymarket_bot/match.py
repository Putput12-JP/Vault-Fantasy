"""Find the Polymarket US market for a play. Markets are 'at least N' ladders (Yes = N or more).

A play 'over 16.5' is Yes on 17+; 'under 16.5' is No on 17+. Whole-number lines can push, which the
Yes/No ladder cannot express, so they are skipped. Players are matched by normalised name inside the
game whose start time is closest to the play's, never by parsing a slug."""
import math
import re
import unicodedata
from datetime import datetime

SPORT_TYPE = {'pts': 'basketball_player_points', 'pra': 'basketball_player_points_rebounds_assists',
             'ast': 'basketball_player_assists'}
SUFFIX = {'jr', 'sr', 'ii', 'iii', 'iv', 'v'}
TITLE = re.compile(r'^(?P<name>.+?)\s+(?P<n>\d+)\+\s')


def norm_name(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    s = s.replace('.', '').replace("'", '')
    parts = [w for w in re.sub(r"[^a-z\s]", ' ', s).split() if w not in SUFFIX]
    return ' '.join(parts)


def ladder_n(line, side):
    """(threshold N, outcome to buy) or (None, reason)."""
    x = float(line)
    if abs(x * 2 - round(x * 2)) > 1e-9 or abs(x - round(x)) < 1e-9:
        return None, 'whole-number or odd line'
    return int(math.ceil(x)), ('YES' if side == 'over' else 'NO')


def iso_epoch(s):
    return int(datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp())


def pick_event(events, start, window=2 * 3600):
    best = [e for e in events if e.get('startTime') and abs(iso_epoch(e['startTime']) - start) <= window]
    return sorted(best, key=lambda e: abs(iso_epoch(e['startTime']) - start))


def find_market(event_markets, name, mkt, n, types=None):
    want = norm_name(name)
    stype = (types or SPORT_TYPE).get(mkt)
    hits = []
    for m in event_markets:
        if m.get('sportsMarketType') != stype or m.get('status') not in (None, 'MARKET_STATUS_OPEN'):
            continue
        t = TITLE.match(m.get('title') or '')
        if not t or int(t.group('n')) != n or norm_name(t.group('name')) != want:
            continue
        hits.append(m)
    return hits

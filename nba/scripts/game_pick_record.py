#!/usr/bin/env python3
"""
Game picks: the Vault line's side against the spread and straight up, locked before tip and graded in public. Rules: docs/game-picks.md and docs/game-pick-lock.md
(the lock: when both teams' starting fives are confirmed, no later than LOCK_FALLBACK_MIN before tip; it was 4 hours before tip until 2026-11-23).

The model is the game model already on the Slate page (build_game_model.py, shipped as model_state.json `game`, scored live by
sim_engine.vault_mean): team ratings, home court, back-to-back, and the value of whoever the injury report says is out. Nothing here
changes it and nothing here adds a constant to it. This module only writes down what it said and what the market said at that moment,
then scores both against the final.

  log(board, now, lineups) -> (rows, meta) for Day.record('gpick', ...), called by snapshot.py after each poll, for regular-season games
                       that have reached their lock (lock_open). One row per game (change-only, like every other source):
                         gid  [margin, total, p_home, book, spread, home_px, away_px, home_ml, away_ml]   (written only once a spread is posted)
                           margin   the model's home margin (positive = home wins by that many)
                           total    the model's total, context only: no total pick is made
                           p_home   Normal(margin / sd_margin), the sd measured on the tune seasons (model_state game.sd_margin)
                           book     the sportsbook the line came from (BOOK_ORDER, first with a spread)
                           spread   that book's HOME spread (negative = home favoured); prices are American strings as posted
                           home_ml, away_ml   moneyline from the first book in BOOK_ORDER that posted both, never inferred
                       The first row for a game is the `first` clock, the last before tip is `close`.
  record(...)       -> per tip day: each final game's two clocks graded against the final score. Called by ledger.settle.

Definitions (fixed in docs/game-picks.md before any pick was graded):
  ATS pick   edge = margin + spread. Edge above 0: home covers by the model, so the pick is HOME at `spread`; below 0: AWAY at -spread.
             Result is the final margin + spread against 0, a push at exactly 0. Units: 1 unit at the posted price of the picked side, null
             when none was stored (a price is never inferred); a push is 0.
  Winner     the team the model gives better than even odds. Graded straight up. Units: 1 unit at the stored moneyline of that team.
  CLV        ATS: how far the spread moved from `first` to `close` in the picked side's favour (points; positive = we got the better number).
             Winner: the no-vig chance of the picked team at close minus at first, when both clocks carry both moneylines.
"""
import math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

LOCK_FALLBACK_MIN = 20                         # a game is picked when both fives are confirmed, or from this many minutes before tip if they are not (docs/game-pick-lock.md)
LOCK_V2_FROM = '2026-12-26'                    # first ET tip day written under V3 (market-anchored ratings + NBA-calibrated best-book shopping + BetMGM main-line fix); earlier days rebuilt in game_picks_backfill.json
BOOK_ORDER = ['DraftKings', 'Pinnacle', 'FanDuel', 'BetMGM', 'bet365', 'Consensus']   # reference book order when no preferred side is supplied
SHOP_BOOKS = ['DraftKings', 'FanDuel', 'BetMGM', 'BetRivers', 'bet365']               # US retail books shopped for the best spread and moneyline on the model's picked side
DAY_KEYS = ('f', 'c')                          # clock: first sighting (the headline) and last before tip
COLS = ['game', 'clock', 'margin', 'total', 'p_home', 'book', 'spread', 'ats_side', 'ats_edge', 'ats_px', 'ats_res', 'ats_units',
        'ml_side', 'ml_px', 'ml_res', 'ml_units', 'ml_book', 'am', 'clv_pts', 'clv_p', 'src']


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


MAIN_SP_MIN = -135
MAIN_SP_MAX = 125
MAX_SP_DEV = 4.0
# NBA spread half-point worth ~1.4-1.5% win prob (sd_margin ~ 13.15): 0.5 / 0.0143 ~= 35.0 (~6-7 cents of juice, not 10 cents)
NBA_JUICE_PTS = 35.0


def _am_num(px):
    if px in (None, ''):
        return None
    try:
        p = float(px)
    except (TypeError, ValueError):
        return None
    return p if p != 0 else None


def _am_dec(px):
    """American price -> decimal payout multiplier, or None when missing/unreadable."""
    p = _am_num(px)
    if p is None:
        return None
    return (1.0 + p / 100.0) if p > 0 else (1.0 + 100.0 / (-p))


def _is_main_spread(home_px, away_px):
    """True when both sides carry standard main-line juice (rejects alternate spreads like +290/-425)."""
    hp, ap = _am_num(home_px), _am_num(away_px)
    return hp is not None and ap is not None and MAIN_SP_MIN <= hp <= MAIN_SP_MAX and MAIN_SP_MIN <= ap <= MAIN_SP_MAX


def pick_line(g):
    """{'book', 'spread', 'home_px', 'away_px', 'home_ml', 'away_ml', 'ml_book'} from the board game g's books, or None with no spread.
    The spread and its prices come from ONE book row; the moneyline from the first book in order that posted both sides."""
    books = ((g.get('mk') or {}).get('books')) or []
    by = {r[0]: r for r in books}
    order = BOOK_ORDER + [b for b in by if b not in BOOK_ORDER]
    sp = next((by[b] for b in order if b in by and by[b][1] is not None
               and ((by[b][2] in (None, '') and by[b][3] in (None, '')) or _is_main_spread(by[b][2], by[b][3]))), None)
    if not sp:
        sp = next((by[b] for b in order if b in by and by[b][1] is not None), None)
    if not sp:
        return None
    ml = next((by[b] for b in order if b in by and by[b][4] not in (None, '') and by[b][5] not in (None, '')), None)
    return {'book': sp[0], 'spread': float(sp[1]), 'home_px': sp[2], 'away_px': sp[3],
            'home_ml': ml[4] if ml else None, 'away_ml': ml[5] if ml else None, 'ml_book': ml[0] if ml else None}


def best_line(g, margin, p_home):
    """Shop across SHOP_BOOKS for the best available main spread and moneyline for the model's picked sides.
    Uses pick_line(g) as the reference line to decide ATS side (or checks both sides when the reference spread agrees exactly)
    and as fallback when no SHOP_BOOKS row has valid main prices."""
    ref = pick_line(g)
    if not ref:
        return None
    books = ((g.get('mk') or {}).get('books')) or []
    by = {r[0]: r for r in books}
    ats = ats_pick(margin, ref['spread'])
    best_sp = None
    sides = (ats[0],) if ats else ('H', 'A')
    for side in sides:
        for b in SHOP_BOOKS:
            r = by.get(b)
            if not r or r[1] is None or not _is_main_spread(r[2], r[3]):
                continue
            sp_val = float(r[1])
            if abs(sp_val - ref['spread']) > MAX_SP_DEV:
                continue
            if not ats:
                # Only promote a zero-edge reference game if another shop book actually offers positive model edge on this side
                ed = (margin + sp_val) if side == 'H' else -(margin + sp_val)
                if ed <= 0:
                    continue
            px = r[2] if side == 'H' else r[3]
            dec = _am_dec(px)
            if dec is None:
                continue
            # NBA half-point ~= 1.4-1.5% win prob -> NBA_JUICE_PTS = 35.0 (~6-7 cents of juice, not 10 cents)
            eff = (margin + sp_val) if side == 'H' else -(margin + sp_val)
            score = eff - (1.0 / dec - 110.0 / 210.0) * NBA_JUICE_PTS
            if best_sp is None or score > best_sp[0]:
                best_sp = (score, r)
    mside = winner_pick(p_home)
    best_ml = None
    if mside:
        idx = 4 if mside == 'H' else 5
        for b in SHOP_BOOKS:
            r = by.get(b)
            if not r or r[4] in (None, '') or r[5] in (None, ''):
                continue
            dec = _am_dec(r[idx])
            if dec is None:
                continue
            if best_ml is None or dec > best_ml[0]:
                best_ml = (dec, r)
    sp_row = best_sp[1] if best_sp else None
    ml_row = best_ml[1] if best_ml else None
    return {
        'book': sp_row[0] if sp_row else ref['book'],
        'spread': float(sp_row[1]) if sp_row else ref['spread'],
        'home_px': sp_row[2] if sp_row else ref['home_px'],
        'away_px': sp_row[3] if sp_row else ref['away_px'],
        'home_ml': ml_row[4] if ml_row else ref['home_ml'],
        'away_ml': ml_row[5] if ml_row else ref['away_ml'],
        'ml_book': ml_row[0] if ml_row else ref['ml_book'],
    }


def ats_pick(margin, spread):
    """('H' | 'A', edge in points) for a model home margin and a home spread, or None when they agree exactly (no lean)."""
    e = margin + spread
    if e == 0:
        return None
    return ('H' if e > 0 else 'A'), abs(e)


def ats_grade(side, spread, am):
    """'W' / 'L' / 'P' for a pick on side 'H' or 'A' given the home spread and the actual home margin am."""
    cover = am + spread
    if cover == 0:
        return 'P'
    return 'W' if (cover > 0) == (side == 'H') else 'L'


def winner_pick(p_home):
    """'H' / 'A' for the team the model gives better than even odds, None at exactly even."""
    return None if p_home == 0.5 else ('H' if p_home > 0.5 else 'A')


def winner_grade(side, am):
    return 'W' if (am > 0) == (side == 'H') else 'L'


def devig(a, b):
    """No-vig chance of the first side from two American prices, or None when either is missing / unreadable."""
    import pricing as PX
    pa, pb = PX.am_p(a), PX.am_p(b)
    if pa is None or pb is None or pa + pb <= 0:
        return None
    return pa / (pa + pb)


def fives_confirmed(lineups):
    """{(day, team): True/False} from the lineups source's current rows ('YYYY-MM-DD|TEAM|player' -> [slot, Expected / Confirmed, Active / Inactive] or None).
    A team's five is confirmed when at least five players carry a starting slot and every one of them is Confirmed. A row that was removed (None) counts for nothing."""
    st = {}
    for k, v in (lineups or {}).items():
        if not v or not v[0]:
            continue
        day, team = k.split('|', 2)[:2]
        st[(day, team)] = st.get((day, team), [0, True])
        st[(day, team)][0] += 1
        st[(day, team)][1] = st[(day, team)][1] and v[1] == 'Confirmed'
    return {key: n >= 5 and ok for key, (n, ok) in st.items()}


def lock_open(g, now, confirmed):
    """True once the game's pick may be written: both teams' fives are confirmed (`confirmed` is fives_confirmed's map), or tip is within LOCK_FALLBACK_MIN minutes.
    Never after tip. Official injury statuses are final by the time NBA.com confirms a five, so this is the first moment the model's inputs are settled."""
    if not (now < g['tip']):
        return False
    if g['tip'] - now <= LOCK_FALLBACK_MIN * 60:
        return True
    return bool(confirmed.get((g.get('day'), g.get('away'))) and confirmed.get((g.get('day'), g.get('home'))))


def log(board, now, lineups=None):
    rows, meta = {}, {}
    if not board or not board.get('games'):
        return rows, meta
    confirmed = fives_confirmed(lineups)
    import pricing as PX, sim_engine as SE
    pr = PX.Pricer(example=bool(board.get('example')))
    G = (pr.MS_all or {}).get('game')
    if not G or not G.get('sd_margin'):
        return rows, meta
    for g in board['games']:
        if not lock_open(g, now, confirmed):
            continue
        try:
            mean = SE.vault_mean(pr, g, board)               # None before the regular season, or with no game model state
            if not mean:
                continue
            m = float(mean['m'])
            p_home = phi(m / G['sd_margin'])
            ln = best_line(g, m, p_home)
            if not ln:                                       # no book has posted a spread yet: wait, so the first look is a pick with a line, never a bare lean
                continue
            k = str(g['id'])
            rows[k] = [round(m, 2), round(float(mean['t']), 1), round(p_home, 4), ln.get('book'), ln.get('spread'),
                       ln.get('home_px'), ln.get('away_px'), ln.get('home_ml'), ln.get('away_ml')]
            meta[k] = {'game': k, 'tip': g['tip'], 'matchup': f"{g['away']} @ {g['home']}", 'away': g['away'], 'home': g['home'],
                       'ml_book': ln.get('ml_book'), 'kind': 'gpick'}
        except Exception as ex:                              # one game's failure never stops the recorder
            PX.row_error(f"gpick {g.get('id')}", ex)
    return rows, meta


def write_open(root, day, now, sub='gpicks'):
    """<root>/<sub>/open.json: today's picks that have not settled yet, for the Game Picks page. {'t', 'games': {gid: {'m': meta, 'f': first row,
    'c': last row so far, 'ft': when the first row was written}}}. The first row is the locked pick and never changes once written; `c` follows the market until tip. Settled games move to
    <sub>/<day>.json (record), so this file only ever holds the current day's folder. Rows come from the Day object the recorder already holds."""
    import json as _json
    meta, first, last = day.meta.get('gpick') or {}, day.first.get('gpick') or {}, day.last.get('gpick') or {}
    hist = day.hist.get('gpick') or {}
    games = {}
    for k, m in meta.items():
        if k in first:
            games[k] = {'m': {x: m.get(x) for x in ('game', 'tip', 'matchup', 'away', 'home', 'ml_book')}, 'f': first[k], 'c': last.get(k, first[k]),
                        'ft': (hist.get(k) or [None])[0]}                       # when the first look was written (epoch s): the lock time the page shows
    os.makedirs(os.path.join(root, sub), exist_ok=True)
    with open(os.path.join(root, sub, 'open.json'), 'w') as f:
        _json.dump({'t': now, 'cols': COLS, 'games': games}, f, separators=(',', ':'))
    return len(games)


# ── settling ─────────────────────────────────────────────────────────────────────────────────
def grade_row(v, am, clock, first=None, profit=None):
    """One graded line for the stored row v at a clock. profit(price_string, won) -> units, injected so tests need no ledger.
    Returns the COLS values after 'game' and before 'src' are the caller's to add: [clock, margin, ..., clv_p]."""
    margin, total, p_home, book, spread, hpx, apx, hml, aml = v[:9]
    ats = ats_pick(margin, spread) if spread is not None else None
    side = edge = px = res = units = None
    if ats:
        side, edge = ats
        px = hpx if side == 'H' else apx
        res = ats_grade(side, spread, am)
        if res != 'P' and px not in (None, '') and profit:
            units = round(profit(px, res == 'W'), 4)
        elif res == 'P':
            units = 0.0
    mside = winner_pick(p_home)
    mpx = mres = munits = None
    if mside:
        mpx = hml if mside == 'H' else aml
        mres = winner_grade(mside, am)
        if mpx not in (None, '') and profit:
            munits = round(profit(mpx, mres == 'W'), 4)
    clv_pts = clv_p = None
    if first is not None and clock == 'c':                   # CLV is a close-clock number: how the line moved after we locked
        f_spread = first[4]
        if ats and f_spread is not None and spread is not None:
            f_ats = ats_pick(first[0], f_spread)
            if f_ats:
                fs = f_ats[0]                                # the side the LOCKED pick took, at the locked number
                clv_pts = round((f_spread - spread) if fs == 'H' else (spread - f_spread), 2)
        if mside:
            p_first, p_close = devig(first[7], first[8]), devig(hml, aml)
            fm = winner_pick(first[2])
            if fm and p_first is not None and p_close is not None:
                clv_p = round((p_close - p_first) * (1 if fm == 'H' else -1), 4)
    return [clock, margin, total, p_home, book, spread, side, None if edge is None else round(edge, 2), px, res, units,
            mside, mpx, mres, munits, None, am, clv_pts, clv_p]


def record(root, now, prev, rescan_days, games, L, sub='gpicks'):
    """Settle every final game's pick from the box score. Writes <root>/<sub>/<tip ET day>.json for each day in the rescan window:
        {'day', 'cols': COLS, 'games': {gid: [matchup, tip, away, home, away score, home score]}, 'rows': [[...COLS]]}
    two rows per game (clock 'f' first sighting, 'c' last before tip), each graded against its own line. The pick is the FIRST clock's;
    the close row is the same game re-read at the close, kept for the CLV and for "did the pick flip" (compare ats_side across clocks).
    Returns {day: {'f': {'ats': [n, w, l, p], 'ml': [n, w, l]}, 'c': {...}}}, merged over `prev`. `games` picks which games count."""
    import json as _json
    out = dict(prev or {})
    since = L.tip_day(now - rescan_days * 86400)
    per = {}
    for gid, x in L.load_src(root, 'gpick', since).items():
        m = x['meta']
        pre = [v for t, v in sorted(x['series'], key=lambda z: (z[0], z[1] is None)) if v is not None and m and t < m['tip']]
        if not m or not pre or L.tip_day(m['tip']) < since or now < m['tip'] + L.SETTLE_AFTER_S or (games and not games(str(m['game']))):
            continue
        per[gid] = (m, pre[0], pre[-1])
    days = {}
    for gid, (m, first, close) in per.items():
        if L.box(root, gid) is None:
            continue
        sc = (L.box_meta(root, gid).get('score')) or {}
        if m['home'] not in sc or m['away'] not in sc:
            continue
        am = sc[m['home']] - sc[m['away']]
        day = L.tip_day(m['tip'])
        d = days.setdefault(day, {'games': {}, 'rows': []})
        d['games'][gid] = [m['matchup'], m['tip'], m['away'], m['home'], sc[m['away']], sc[m['home']]]
        for clock, v in (('f', first), ('c', close)):
            r = grade_row(v, am, clock, first, lambda px, won: L.profit('book', px, won))
            r[COLS.index('ml_book') - 1] = m.get('ml_book')          # grade_row's list starts after 'game'
            d['rows'].append([gid] + r + ['live'])
    os.makedirs(os.path.join(root, sub), exist_ok=True)
    for day, d in days.items():
        d['rows'].sort(key=lambda r: (r[0], r[1]))
        with open(os.path.join(root, sub, f'{day}.json'), 'w') as f:
            _json.dump({'day': day, 'cols': COLS, 'games': d['games'], 'rows': d['rows']}, f, separators=(',', ':'))
        out[day] = summarize(d['rows'])
    return out


def summarize(rows):
    """{'f': {'ats': [n, w, l, p], 'ml': [n, w, l]}, 'c': {...}} for a list of COLS rows."""
    i = {c: COLS.index(c) for c in COLS}
    s = {k: {'ats': [0, 0, 0, 0], 'ml': [0, 0, 0]} for k in DAY_KEYS}
    for r in rows:
        c = s[r[i['clock']]]
        if r[i['ats_res']]:
            c['ats'][0] += 1
            c['ats'][{'W': 1, 'L': 2, 'P': 3}[r[i['ats_res']]]] += 1
        if r[i['ml_res']]:
            c['ml'][0] += 1
            c['ml'][{'W': 1, 'L': 2}[r[i['ml_res']]]] += 1
    return s


if __name__ == '__main__':
    import json, subprocess, time
    src = sys.argv[1] if len(sys.argv) > 1 else None
    board = json.load(open(src)) if src else json.loads(subprocess.run(['git', 'show', 'origin/nba-live:board.json'], capture_output=True, text=True).stdout)
    now = int(sys.argv[2]) if len(sys.argv) > 2 else int(min(g['tip'] for g in board['games'] if g['tip'] > board['t']) - 2 * 3600)
    t0 = time.time()
    rows, meta = log(board, now)
    print(len(rows), 'game picks in', round(time.time() - t0, 1), 's  (now = tip - %.1fh)' % ((min(g['tip'] for g in board['games'] if g['tip'] > now) - now) / 3600))
    for k, v in rows.items():
        m = meta[k]
        ats = ats_pick(v[0], v[4]) if v[4] is not None else None
        print(f"{m['matchup']:12s} model home {v[0]:+6.1f}  p_home {v[2]:.3f}  {v[3]} spread {v[4]}  px {v[5]}/{v[6]}  ml {v[7]}/{v[8]}  -> ATS {ats}  winner {winner_pick(v[2])}")

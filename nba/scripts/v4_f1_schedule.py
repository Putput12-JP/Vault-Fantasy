#!/usr/bin/env python3
"""
Prop model V4, feature family F1 (schedule load). docs/prop-model-v4-prereg.md fixes the definition; docs/prop-model-v4-f1.md
documents it.  Mostly acts through minutes.

Every column is STATE BEFORE the game: it reads only the schedule rows and player box rows of games that tipped earlier than
the game being described (a game's own result, and every later game, never enters its row). A game's own row does use the
schedule fact of where and when it is played (venue, tip time), because that is known in advance.

Sources: nba/raw/hoopr/schedule_*.csv (everything team level) and player_box_*.csv (only "did this player appear" for the
player rest columns). Seasons are the hoopR year (2025 = 2024-25, 2027 = the live 2026-27). Arena coordinates are in ARENAS below.

  build(season)                 -> DataFrame keyed (game_id, team_id, player_id), one row per player-game in the box
  team_table(season)            -> DataFrame keyed (game_id, team_id), includes scheduled games that have not been played
  python3 nba/scripts/v4_f1_schedule.py build [SEASON ...]     write nba/raw/v4/f1/f1_<season>.parquet (+ .csv)
  python3 nba/scripts/v4_f1_schedule.py test                    unit checks, leak test, coverage
  python3 nba/scripts/v4_f1_schedule.py eval --rows WALK.json --fit 2025 --test 2026 --confirm-look N     the prereg bars (see docs)
  python3 nba/scripts/v4_f1_schedule.py eval --rows WALK.json --fit 2024 --test 2025     sanity run inside the fit window
Use nba/.venv/bin/python (pandas, numpy).
"""
import argparse, bisect, datetime as dt, json, math, os, sys
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, '..', 'raw', 'hoopr')
OUTDIR = os.path.join(HERE, '..', 'raw', 'v4', 'f1')
FIRST_SEASON = 2022
KEEP_TYPES = {'STD', 'CC', 'RD16', 'QTR', 'SEMI', 'FINAL'}      # same as nba_common.KEEP_TYPES: no All-Star, no preseason
OFFSEASON_GAP_DAYS = 60                                          # a longer gap means "started the season at home"
REST_CAP, P_REST_CAP, MISSED_CAP = 7, 14, 30
ALT_HIGH_FT = 4000

# venue_id (ESPN) -> (arena, lat, lon, IANA tz, altitude ft). Coordinates are public arena locations written to ~0.001 degrees
# (about 100 m, far finer than the distance feature needs); altitude is the city or site elevation to ~50 ft. Source: public
# location and elevation figures for each arena as listed on Wikipedia / OpenStreetMap, entered by hand from that public
# record (NOT machine-fetched or cross-checked in this build; see docs/prop-model-v4-f1.md "Known gaps").
ARENAS = {
    516:   ('American Airlines Center', 32.790, -96.810, 'America/Chicago', 430),
    780:   ('Frost Bank Center', 29.427, -98.438, 'America/Chicago', 650),
    892:   ('Ball Arena', 39.749, -105.008, 'America/Denver', 5280),
    985:   ('Smoothie King Center', 29.949, -90.082, 'America/Chicago', 5),
    1392:  ('FedExForum', 35.138, -90.051, 'America/Chicago', 260),
    1394:  ('Toyota Center', 29.751, -95.362, 'America/Chicago', 40),
    1823:  ('Capital One Arena', 38.898, -77.021, 'America/New_York', 25),
    1824:  ('TD Garden', 42.366, -71.062, 'America/New_York', 20),
    1827:  ('State Farm Arena', 33.757, -84.396, 'America/New_York', 1050),
    1830:  ('Madison Square Garden', 40.751, -73.993, 'America/New_York', 40),
    1838:  ('Scotiabank Arena', 43.644, -79.379, 'America/Toronto', 250),
    1841:  ('crypto.com Arena', 34.043, -118.267, 'America/Los_Angeles', 270),
    1845:  ('Wells Fargo Center', 39.901, -75.172, 'America/New_York', 10),
    1847:  ('United Center', 41.881, -87.674, 'America/Chicago', 595),
    1893:  ('Spectrum Center', 35.225, -80.839, 'America/New_York', 750),
    1949:  ('Footprint Center / PHX Arena', 33.446, -112.071, 'America/Phoenix', 1086),
    2029:  ('Target Center', 44.980, -93.276, 'America/Chicago', 830),
    2183:  ('Gainbridge Fieldhouse', 39.764, -86.156, 'America/Indiana/Indianapolis', 715),
    2559:  ('Paycom Center', 35.463, -97.515, 'America/Chicago', 1200),
    3093:  ('Delta Center', 40.768, -111.901, 'America/Denver', 4226),
    3417:  ('Rocket Arena', 41.497, -81.688, 'America/New_York', 650),
    3423:  ('Moda Center', 45.532, -122.667, 'America/Los_Angeles', 50),
    3432:  ('Kia Center', 28.539, -81.384, 'America/New_York', 100),
    3438:  ('Kaseya Center', 25.781, -80.187, 'America/New_York', 10),
    3559:  ('Barclays Center', 40.683, -73.975, 'America/New_York', 30),
    5310:  ('Golden 1 Center', 38.580, -121.500, 'America/Los_Angeles', 30),
    5404:  ('Little Caesars Arena', 42.341, -83.055, 'America/New_York', 600),
    5777:  ('Fiserv Forum', 43.045, -87.917, 'America/Chicago', 600),
    6270:  ('Chase Center', 37.768, -122.388, 'America/Los_Angeles', 10),
    10642: ('Intuit Dome', 33.996, -118.342, 'America/Los_Angeles', 100),
    # neutral sites that appear in the schedule files
    2032:  ('Hinkle Fieldhouse', 39.840, -86.170, 'America/Indiana/Indianapolis', 720),
    3604:  ('Alamodome', 29.417, -98.478, 'America/Chicago', 650),
    4008:  ('Mexico City Arena', 19.404, -99.097, 'America/Mexico_City', 7300),
    5779:  ('Arena CDMX', 19.404, -99.097, 'America/Mexico_City', 7300),
    5060:  ('T-Mobile Arena', 36.103, -115.178, 'America/Los_Angeles', 2030),
    6271:  ('Accor Arena (Bercy)', 48.839, 2.379, 'Europe/Paris', 115),
    10660: ('Accor Arena (Bercy)', 48.839, 2.379, 'Europe/Paris', 115),
    6272:  ('The O2', 51.503, 0.003, 'Europe/London', 10),
    9050:  ('Co-op Live', 53.488, -2.200, 'Europe/London', 150),
    11593: ('Uber Arena', 52.508, 13.443, 'Europe/Berlin', 110),
    7317:  ('Moody Center', 30.285, -97.734, 'America/Chicago', 500),
}
# team_id -> home venue id (static fallback; a team's own last home venue seen in the data is used first, so a move such as the
# Clippers to Intuit Dome is picked up from state, never from a look at later games)
TEAM_HOME = {1: 1827, 2: 1824, 3: 985, 4: 1847, 5: 3417, 6: 516, 7: 892, 8: 5404, 9: 6270, 10: 1394, 11: 2183, 12: 1841, 13: 1841, 14: 3438,
             15: 5777, 16: 2029, 17: 3559, 18: 1830, 19: 3432, 20: 1845, 21: 1949, 22: 3423, 23: 5310, 24: 780, 25: 2559, 26: 3093,
             27: 1823, 28: 1838, 29: 1392, 30: 1893}
_TZ = {}


def _tz(name):
    if name not in _TZ:
        _TZ[name] = ZoneInfo(name)
    return _TZ[name]


def miles(a, b):
    """Great-circle miles between two (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def et_date(tip):
    """Calendar date in US Eastern (zoneinfo, so DST is exact) for a UTC tip."""
    return tip.astimezone(_tz('America/New_York')).date()


# ── loading ────────────────────────────────────────────────────────────────
def load_inputs(upto):
    """(schedule frame, player box frame) for seasons FIRST_SEASON..upto, from the canonical files (not the ' 2.csv' copies)."""
    sch, box = [], []
    for s in range(FIRST_SEASON, upto + 1):
        d = pd.read_csv(os.path.join(RAW, f'schedule_{s}.csv'), low_memory=False,
                        usecols=['game_id', 'season', 'date', 'type_abbreviation', 'season_type', 'neutral_site', 'status_type_completed',
                                 'venue_id', 'home_id', 'away_id', 'home_abbreviation', 'away_abbreviation'])
        d['file_season'] = s
        sch.append(d)
        b = pd.read_csv(os.path.join(RAW, f'player_box_{s}.csv'), low_memory=False,
                        usecols=['game_id', 'athlete_id', 'team_id', 'minutes', 'did_not_play'])
        b = b[b.athlete_id.notna() & b.game_id.notna()].copy()
        box.append(b)
    sch = pd.concat(sch, ignore_index=True)
    box = pd.concat(box, ignore_index=True)
    box['athlete_id'] = box.athlete_id.astype('int64')
    box['game_id'] = box.game_id.astype('int64')
    box['team_id'] = box.team_id.astype('int64')
    box['played'] = (box.did_not_play.astype(str).str.lower() != 'true') & (box.minutes.fillna(0) > 0)
    return sch, box


def _games(sch):
    """Real NBA games (30 teams, KEEP_TYPES) with a parsed tip, sorted by (tip, game_id). done = completed flag."""
    d = sch[sch.type_abbreviation.isin(KEEP_TYPES) & sch.home_id.between(1, 30) & sch.away_id.between(1, 30)].copy()
    d = d[d.date.notna()]
    out = []
    for r in d.itertuples(index=False):
        tip = dt.datetime.fromisoformat(str(r.date).replace('Z', '+00:00'))
        out.append({'gid': int(r.game_id), 'season': int(r.file_season), 'tip': tip, 'date': et_date(tip),
                    'home': int(r.home_id), 'away': int(r.away_id), 'neutral': str(r.neutral_site).lower() == 'true',
                    'venue': None if pd.isna(r.venue_id) else int(r.venue_id), 'done': str(r.status_type_completed).lower() == 'true',
                    'playoff': int(r.season_type) == 3})
    out.sort(key=lambda g: (g['tip'], g['gid']))
    return out


# ── the walk ───────────────────────────────────────────────────────────────
TEAM_COLS = ['is_home', 'neutral', 'playoff', 'team_gn', 'season_open', 'rest_days', 'b2b', 'g_3in4', 'g_4in6', 'n_prior_7d',
             'road_n', 'home_n', 'tz_shift', 'travel_mi', 'travel_7d_mi', 'alt_ft', 'alt_high', 'alt_delta', 'venue_fb',
             'opp_rest_days', 'opp_b2b', 'opp_travel_mi', 'rest_adv']
PLAYER_COLS = ['p_rest_days', 'p_b2b', 'p_games_missed', 'p_apps_last7', 'p_first']


class _Team:
    __slots__ = ('home_venue', 'dates', 'venue_ll', 'prev_tz', 'prev_alt', 'prev_ven', 'run_kind', 'run_n', 'legs', 'last_date', 'season')

    def __init__(self):
        self.home_venue = None
        self.dates, self.venue_ll, self.prev_tz, self.prev_alt = [], None, None, None
        self.run_kind, self.run_n, self.legs, self.last_date, self.season = None, 0, [], None, None


def _venue(g, home_state):
    """(arena tuple, fallback flag). An unknown venue id falls back to the home team's own arena (its last home venue seen, else static)."""
    v = ARENAS.get(g['venue'])
    if v:
        return v, 0
    return ARENAS[home_state.home_venue or TEAM_HOME[g['home']]], 1


def _team_feats(g, team, st, venue, fb):
    """Features of `team` for game g from its own pre-game state `st`. opp_* are filled by the caller."""
    d = g['date']
    f = {}
    is_home = int(team == g['home'] and not g['neutral'])
    f['is_home'], f['neutral'], f['playoff'] = is_home, int(g['neutral']), int(g['playoff'])
    f['team_gn'] = len(st.dates) + 1 if st.season == g['season'] else 1
    prev = st.last_date
    season_open = prev is None or (d - prev).days >= OFFSEASON_GAP_DAYS
    f['season_open'] = int(season_open)
    if prev is None:
        rest = REST_CAP
    else:
        rest = min(REST_CAP, (d - prev).days - 1)
    f['rest_days'] = rest
    f['b2b'] = int(prev is not None and (d - prev).days == 1)
    # games on the 3 / 5 calendar nights before d (ET dates) -> this game is the 3rd in 4 / 4th in 6 when >= 2 / >= 3
    lo3, lo5, lo7 = d - dt.timedelta(days=3), d - dt.timedelta(days=5), d - dt.timedelta(days=7)
    ds = st.dates
    n_since = lambda lo: len(ds) - bisect.bisect_left(ds, lo)
    f['g_3in4'] = int(n_since(lo3) >= 2)
    f['g_4in6'] = int(n_since(lo5) >= 3)
    f['n_prior_7d'] = n_since(lo7)
    kind = 'H' if is_home else 'A'
    if season_open:
        run_kind, run_n = None, 0
    else:
        run_kind, run_n = st.run_kind, st.run_n
    n = (run_n + 1) if run_kind == kind else 1
    f['road_n'] = n if kind == 'A' else 0
    f['home_n'] = n if kind == 'H' else 0
    here = (venue[1], venue[2])
    off_here = dt.datetime.fromtimestamp(g['tip'].timestamp(), _tz(venue[3])).utcoffset().total_seconds() / 3600.0
    if season_open or st.venue_ll is None:
        ba = ARENAS[st.home_venue or TEAM_HOME[team]]             # starts the season at its own arena (state, not the season's schedule)
        src_ll, src_tz, src_alt = (ba[1], ba[2]), ba[3], ba[4]
    else:
        src_ll, src_tz, src_alt = st.venue_ll, st.prev_tz, st.prev_alt
    off_src = dt.datetime.fromtimestamp(g['tip'].timestamp(), _tz(src_tz)).utcoffset().total_seconds() / 3600.0
    f['tz_shift'] = off_here - off_src                           # + = moved east (body clock now behind the local clock)
    f['travel_mi'] = round(miles(src_ll, here), 1)
    legs = [] if season_open else st.legs
    f['travel_7d_mi'] = round(sum(m for dd, m in legs if dd >= lo7) + f['travel_mi'], 1)
    f['alt_ft'] = venue[4]
    f['alt_high'] = int(venue[4] >= ALT_HIGH_FT)
    f['alt_delta'] = venue[4] - src_alt
    f['venue_fb'] = fb
    return f


def _update(st, g, team, venue, f):
    st.dates.append(g['date'])
    st.last_date, st.season = g['date'], g['season']
    st.venue_ll, st.prev_tz, st.prev_alt = (venue[1], venue[2]), venue[3], venue[4]
    if f['is_home'] and not f['venue_fb']:
        st.home_venue = g['venue']
    kind = 'H' if f['is_home'] else 'A'
    if f['season_open']:
        st.run_kind, st.run_n, st.legs = kind, 1, []
    else:
        st.run_n = st.run_n + 1 if st.run_kind == kind else 1
        st.run_kind = kind
    st.legs = [x for x in st.legs if x[0] >= g['date'] - dt.timedelta(days=7)] + [(g['date'], f['travel_mi'])]


def _walk(sch, box, season, candidates=None):
    """Replay the schedule in order. Returns (team rows, player rows) for `season` only."""
    games = _games(sch)
    teams = {}
    # player history: aid -> sorted list of ET dates he appeared in (played, minutes > 0), from the box
    pb = box.sort_values('game_id')
    by_game = {}
    for gid, aid, tid, played in zip(pb.game_id.values, pb.athlete_id.values, pb.team_id.values, pb.played.values):
        by_game.setdefault(int(gid), []).append((int(aid), int(tid), bool(played)))
    apps = {}
    trows, prows = [], []
    for g in games:
        home, away = g['home'], g['away']
        venue, fb = _venue(g, teams.setdefault(home, _Team()))
        feats = {}
        for team in (home, away):
            st = teams.setdefault(team, _Team())
            feats[team] = _team_feats(g, team, st, venue, fb)
        for team, opp in ((home, away), (away, home)):
            f, o = feats[team], feats[opp]
            f['opp_rest_days'], f['opp_b2b'], f['opp_travel_mi'] = o['rest_days'], o['b2b'], o['travel_mi']
            f['rest_adv'] = f['rest_days'] - o['rest_days']
        if g['season'] == season:
            for team in (home, away):
                trows.append({'game_id': g['gid'], 'team_id': team, 'tip': g['tip'].strftime('%Y-%m-%dT%H:%MZ'), 'season': season,
                              'done': g['done'], **feats[team]})
            players = []
            if g['done'] and g['gid'] in by_game:
                players = by_game[g['gid']]
            elif candidates and (g['gid'] in candidates):
                players = [(a, t, False) for t, al in candidates[g['gid']].items() for a in al]
            for aid, tid, played in players:
                if tid not in feats:
                    continue
                st = teams[tid]
                ap = apps.get(aid, [])
                p = {'game_id': g['gid'], 'team_id': tid, 'player_id': aid, 'tip': g['tip'].strftime('%Y-%m-%dT%H:%MZ'), 'season': season,
                     'played': played if g['done'] else None, **feats[tid]}
                d = g['date']
                if ap:
                    last = ap[-1]
                    p['p_first'] = 0
                    p['p_rest_days'] = min(P_REST_CAP, (d - last).days - 1)
                    p['p_b2b'] = int((d - last).days == 1)
                    p['p_games_missed'] = min(MISSED_CAP, len(st.dates) - bisect.bisect_right(st.dates, last))
                    p['p_apps_last7'] = len(ap) - bisect.bisect_left(ap, d - dt.timedelta(days=7))
                else:
                    p['p_first'], p['p_rest_days'], p['p_b2b'], p['p_games_missed'], p['p_apps_last7'] = 1, np.nan, 0, np.nan, 0
                prows.append(p)
        if g['done']:                                   # state learns this game only now
            for team in (home, away):
                _update(teams[team], g, team, venue, feats[team])
            for aid, tid, played in by_game.get(g['gid'], []):
                if played:
                    apps.setdefault(aid, []).append(g['date'])
    return pd.DataFrame(trows), pd.DataFrame(prows)


def team_table(season, _inputs=None):
    sch, box = _inputs or load_inputs(season)
    return _walk(sch, box, season)[0]


def build(season, _inputs=None, candidates=None):
    """One row per player-game of `season` in the box, keyed (game_id, team_id, player_id). Deterministic. `candidates`
    {game_id: {team_id: [player ids]}} adds rows for a scheduled game with no box yet (live use)."""
    sch, box = _inputs or load_inputs(season)
    t, p = _walk(sch, box, season, candidates)
    cols = ['game_id', 'team_id', 'player_id', 'tip', 'season', 'played'] + TEAM_COLS + PLAYER_COLS
    return p[cols].sort_values(['tip', 'game_id', 'team_id', 'player_id'], kind='stable').reset_index(drop=True)


# ── tests ──────────────────────────────────────────────────────────────────
def _eq(a, b, what):
    a = a.sort_values(['game_id', 'team_id', 'player_id']).reset_index(drop=True)
    b = b.sort_values(['game_id', 'team_id', 'player_id']).reset_index(drop=True)
    assert list(a.columns) == list(b.columns), what
    assert len(a) == len(b), f'{what}: row count {len(a)} vs {len(b)}'
    pd.testing.assert_frame_equal(a, b, check_dtype=False, obj=what)


def unit_checks():
    # haversine: Boston to Los Angeles is about 2,600 miles; NY to Philadelphia about 80
    d = miles((42.366, -71.062), (34.043, -118.267))
    assert 2550 < d < 2650, d
    assert 70 < miles((40.751, -73.993), (39.901, -75.172)) < 100
    # a synthetic 4-game schedule for team 1 (home), vs team 2 away trip
    mk = lambda gid, day, h, a, venue: {'game_id': gid, 'season': 2023, 'date': f'2023-01-{day:02d}T00:30Z', 'type_abbreviation': 'STD',
                                        'season_type': 2, 'neutral_site': False, 'status_type_completed': True, 'venue_id': venue,
                                        'home_id': h, 'away_id': a, 'home_abbreviation': 'X', 'away_abbreviation': 'Y', 'file_season': 2023}
    # ET dates are the day before the 00:30Z stamps: Jan 9, 10, 11, 14 (venue 1824 Boston home, 3417 Cleveland home)
    sch = pd.DataFrame([mk(1, 10, 2, 5, 1824), mk(2, 11, 2, 6, 1824), mk(3, 12, 5, 2, 3417), mk(4, 15, 2, 7, 1824)])
    box = pd.DataFrame({'game_id': [1, 1, 2, 3, 4], 'athlete_id': [10, 11, 10, 10, 10], 'team_id': [2, 2, 2, 2, 2],
                        'minutes': [30., 20., 30., 30., 30.], 'did_not_play': [False] * 5, 'played': [True] * 5})
    _, p = _walk(sch, box, 2023)
    t = p[p.player_id == 10].set_index('game_id')
    assert t.loc[1, 'season_open'] == 1 and t.loc[1, 'rest_days'] == REST_CAP and t.loc[1, 'p_first'] == 1
    assert t.loc[2, 'b2b'] == 1 and t.loc[2, 'rest_days'] == 0 and t.loc[2, 'p_b2b'] == 1 and t.loc[2, 'home_n'] == 2
    assert t.loc[3, 'b2b'] == 1 and t.loc[3, 'g_3in4'] == 1 and t.loc[3, 'road_n'] == 1 and t.loc[3, 'home_n'] == 0
    assert t.loc[3, 'travel_mi'] > 400 and t.loc[3, 'tz_shift'] == 0     # Boston -> Cleveland, both Eastern
    assert t.loc[4, 'rest_days'] == 2 and t.loc[4, 'p_games_missed'] == 0 and t.loc[4, 'g_3in4'] == 0
    # player 11 missed games 2 and 3 (team games), appears in none of them: only a row in game 1 exists, so no check beyond first
    assert p[(p.player_id == 11)].shape[0] == 1
    # Denver is high altitude and is two zones behind Eastern
    assert ARENAS[892][4] >= ALT_HIGH_FT and ARENAS[3093][4] >= ALT_HIGH_FT and ARENAS[1830][4] < ALT_HIGH_FT
    print('unit checks: ok')


def leak_test(seasons=(2024, 2025, 2026, 2027), sample=12):
    """(1) Delete every game after g from the schedule and box files; every row for games up to and including g must be identical.
    (2) Scramble g's own outcome (mark it not completed, erase its box rows); the team features of g must be identical.
    Run for a spread of cut points in each season."""
    n_checked = 0
    for season in seasons:
        sch, box = load_inputs(season)
        full_t, full_p = _walk(sch, box, season)
        games = [g for g in _games(sch) if g['season'] == season and g['done']]
        if not games:
            continue
        rng = np.random.RandomState(season)
        cuts = sorted(set(rng.choice(len(games), size=min(sample, len(games)), replace=False).tolist() + [len(games) // 2]))
        tipkey = pd.to_datetime(sch.date, utc=True)
        for ci in cuts:
            g = games[ci]
            cut = pd.Timestamp(g['tip'])
            keep_ids = set(sch.loc[tipkey <= cut, 'game_id'])
            # same-tip games with a larger game id sort after g, so they too must not matter: cut strictly by (tip, gid)
            keep_ids -= set(sch.loc[(tipkey == cut) & (sch.game_id > g['gid']), 'game_id'])
            s2 = sch[sch.game_id.isin(keep_ids)]
            b2 = box[box.game_id.isin(keep_ids)]
            t2, p2 = _walk(s2, b2, season)
            ref_t = full_t[full_t.game_id.isin(keep_ids)]
            ref_p = full_p[full_p.game_id.isin(keep_ids)]
            _eq(ref_p, p2, f'truncate {season} at game {g["gid"]} (players)')
            ref_t = ref_t.sort_values(['game_id', 'team_id']).reset_index(drop=True)
            t2 = t2.sort_values(['game_id', 'team_id']).reset_index(drop=True)
            pd.testing.assert_frame_equal(ref_t, t2, check_dtype=False, obj=f'truncate {season} at {g["gid"]} (teams)')
            # (2) own outcome scrambled
            s3 = s2.copy()
            s3.loc[s3.game_id == g['gid'], 'status_type_completed'] = False
            b3 = b2[b2.game_id != g['gid']]
            t3, _ = _walk(s3, b3, season)
            a = ref_t[ref_t.game_id == g['gid']].drop(columns=['done']).reset_index(drop=True)
            b = t3[t3.game_id == g['gid']].sort_values('team_id').drop(columns=['done']).reset_index(drop=True)
            pd.testing.assert_frame_equal(a, b, check_dtype=False, obj=f'own-result removal {season} game {g["gid"]}')
            n_checked += 1
        print(f'leak test {season}: {len(cuts)} cut points, truncation + own-result checks identical', flush=True)
    print(f'leak test: PASS ({n_checked} cut points)')


def coverage(seasons=(2023, 2024, 2025, 2026, 2027)):
    rows = []
    for s in seasons:
        sch, box = load_inputs(s)
        t, p = _walk(sch, box, s)
        done = t[t.done]
        nb = int(box[box.game_id.isin(done.game_id)].shape[0])
        r = {'season': s, 'team_games_done': len(done), 'team_games_sched_only': int((~t.done).sum()), 'player_rows': len(p),
             'box_rows_done': nb, 'venue_fallback': int(t.venue_fb.sum()), 'season_open_rows': int(done.season_open.sum()),
             'p_first_share': round(float(p.p_first.mean()), 4) if len(p) else None,
             'b2b_share': round(float(done.b2b.mean()), 4), 'g_3in4_share': round(float(done.g_3in4.mean()), 4),
             'g_4in6_share': round(float(done.g_4in6.mean()), 4), 'alt_high_share': round(float(done.alt_high.mean()), 4),
             'travel_mi_mean': round(float(done.travel_mi.mean()), 1), 'tz_shift_nonzero': round(float((done.tz_shift != 0).mean()), 4),
             'nan_cells': int(p[TEAM_COLS + PLAYER_COLS].drop(columns=['p_rest_days', 'p_games_missed']).isna().sum().sum())}
        rows.append(r)
        # every box row of a completed game gets a row (one per game_id, team, player)
        dup = int(p.duplicated(['game_id', 'team_id', 'player_id']).sum())
        r['dup_keys'] = dup
    print(pd.DataFrame(rows).to_string(index=False))
    return rows


# ── eval: the prereg bars as a ridge add-on on the incumbent walk rows ─────
STATS = ['pts', 'reb', 'ast', '3pm']
EVAL_FEATS = ['b2b', 'rest_days', 'g_3in4', 'g_4in6', 'road_n', 'home_n', 'tz_shift', 'travel_mi', 'travel_7d_mi', 'alt_high',
              'alt_delta', 'rest_adv', 'opp_b2b', 'p_rest_days', 'p_b2b', 'p_games_missed', 'p_apps_last7']
BASE_IDX = {'actual': 0, 'frozen': 1, 'refit': 2}


def _ridge(X, y, lam, unpenalized=2):
    k = X.shape[1]
    P = np.eye(k) * lam
    P[k - unpenalized:, k - unpenalized:] = 0.0
    return np.linalg.solve(X.T @ X + P, X.T @ y)


def clustered_t(d, groups):
    """t of mean(d) with game-clustered standard error (sum of d within a game is the cluster score)."""
    s = pd.Series(d).groupby(np.asarray(groups)).agg(['sum', 'count'])
    n = s['count'].sum()
    dbar = s['sum'].sum() / n
    u = s['sum'] - dbar * s['count']
    se = math.sqrt((u ** 2).sum()) / n
    return dbar / se if se > 0 else 0.0


def load_walk(path):
    rows = json.load(open(path))
    recs = []
    for gid, aid, season, pm, st in rows:
        recs.append({'game_id': gid, 'player_id': aid, 'season': season, 'pm': pm, **{f'{s}_{k}': st[s][i] for s in STATS for k, i in BASE_IDX.items()}})
    return pd.DataFrame(recs)


def eval_mode(rows_path, fit, test, base='refit', lam_scale=0.002, out_path=None, confirm_look=None):
    if test == 2026 and not confirm_look:
        sys.exit('REFUSED: scoring 2025-26 is a logged look (prop-model-v4-prereg.md, experiment-log.md). Log the look, then pass --confirm-look N with the running count.')
    W = load_walk(rows_path)
    F = pd.concat([build(s) for s in sorted({fit, test})], ignore_index=True)
    F = F.drop(columns=['season', 'played'])
    D = W.merge(F, on=['game_id', 'player_id'], how='inner')
    nW = int(W.season.isin([fit, test]).sum())
    print(f'walk rows in fit+test seasons {nW:,}  joined to F1 {len(D):,}  dropped {nW - len(D):,} (rows without a feature row are dropped from BOTH arms)')
    fitD, tstD = D[D.season == fit].copy(), D[D.season == test].copy()
    if not len(fitD) or not len(tstD):
        sys.exit(f'no rows for fit {fit} or test {test}')
    # standardize on the fit season only; missing -> fit mean (z = 0)
    mu_, sd_ = fitD[EVAL_FEATS].mean(), fitD[EVAL_FEATS].std().replace(0, 1.0)
    Z = lambda d: ((d[EVAL_FEATS] - mu_) / sd_).fillna(0.0).values
    Zf, Zt = Z(fitD), Z(tstD)
    tip = pd.to_datetime(tstD.tip, utc=True)
    half = (tip > tip.quantile(0.5)).astype(int).values            # 0 = first half of the test season by tip time, 1 = second
    res, newproj = {}, {}
    for s in STATS:
        b0f, b0t = fitD[f'{s}_{base}'].values, tstD[f'{s}_{base}'].values
        yf, yt = fitD[f'{s}_actual'].values, tstD[f'{s}_actual'].values
        # add-on: residual of the incumbent ~ projection x each standardized F1 feature
        # No free scale or constant: the incumbent's own calibration is left alone, so only F1 can move the projection (the features are
        # centered on the fit season, so the add-on has mean ~0 there).
        Xf = Zf * b0f[:, None]
        Xt = Zt * b0t[:, None]
        beta = _ridge(Xf, yf - b0f, lam=len(Xf) * lam_scale, unpenalized=0)
        b1t = np.maximum(0.0, b0t + Xt @ beta)
        newproj[s] = b1t
        e0, e1 = b0t - yt, b1t - yt
        d = e0 ** 2 - e1 ** 2
        r = {'n': len(yt), 'rmse0': math.sqrt((e0 ** 2).mean()), 'rmse1': math.sqrt((e1 ** 2).mean()), 'mae0': np.abs(e0).mean(), 'mae1': np.abs(e1).mean(),
             'bias0': e0.mean(), 'bias1': e1.mean(), 'top': sorted(zip(EVAL_FEATS, beta[:len(EVAL_FEATS)]), key=lambda x: -abs(x[1]))[:4]}
        r['drmse_pct'] = 100 * (r['rmse1'] / r['rmse0'] - 1)
        r['t'] = clustered_t(d, tstD.game_id.values)
        for h in (0, 1):
            m = half == h
            rm0, rm1 = math.sqrt((e0[m] ** 2).mean()), math.sqrt((e1[m] ** 2).mean())
            r[f'h{h}_drmse_pct'] = 100 * (rm1 / rm0 - 1)
            r[f'h{h}_t'] = clustered_t(d[m], tstD.game_id.values[m])
        res[s] = r
    print(f'\nF1 add-on: fit {fit} ({len(fitD):,} rows), test {test} ({len(tstD):,} rows), base = {base}, ridge lambda = n*{lam_scale}')
    print(f"{'stat':5s} {'RMSE0':>7s} {'RMSE1':>7s} {'d%':>7s} {'t':>6s} | half1 d% t | half2 d% t | {'MAE0':>6s} {'MAE1':>6s} {'bias0':>7s} {'bias1':>7s}")
    for s in STATS:
        r = res[s]
        print(f"{s:5s} {r['rmse0']:7.4f} {r['rmse1']:7.4f} {r['drmse_pct']:+7.3f} {r['t']:6.2f} | {r['h0_drmse_pct']:+6.3f} {r['h0_t']:5.2f} | "
              f"{r['h1_drmse_pct']:+6.3f} {r['h1_t']:5.2f} | {r['mae0']:6.4f} {r['mae1']:6.4f} {r['bias0']:+7.4f} {r['bias1']:+7.4f}")
    # prereg bar (RMSE parts). Improvement means d% <= -0.5 and t >= 2.5 on BOTH halves; no other stat worse by > +0.3% (checked on both halves).
    verdict = {}
    for s in STATS:
        r = res[s]
        good = all(r[f'h{h}_drmse_pct'] <= -0.5 and r[f'h{h}_t'] >= 2.5 for h in (0, 1))
        worst_other = max(max(res[o]['h0_drmse_pct'], res[o]['h1_drmse_pct']) for o in STATS if o != s)
        verdict[s] = {'rmse_bar': good, 'others_ok': worst_other <= 0.3, 'worst_other_pct': worst_other}
    rmse_pass = any(v['rmse_bar'] and v['others_ok'] for v in verdict.values())
    print('\nprereg bar, RMSE parts:', 'PASS (RMSE parts only)' if rmse_pass else 'FAIL', {s: v for s, v in verdict.items()})
    print('blended log loss vs close (third bar condition): NOT COMPUTED HERE. Needs the ESPN close / Kalshi blend pipeline; the new projections are written for it.')
    print('top add-on terms:', {s: [(k, round(v, 4)) for k, v in res[s]['top']] for s in STATS})
    out = out_path or os.path.join(OUTDIR, f'eval_fit{fit}_test{test}.json')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    dump = {'fit': fit, 'test': test, 'base': base, 'confirm_look': confirm_look, 'stats': {s: {k: v for k, v in res[s].items() if k != 'top'} for s in STATS},
            'verdict_rmse_parts': verdict, 'rmse_pass': rmse_pass, 'log_loss': 'not computed',
            'projections': {'game_id': tstD.game_id.tolist(), 'player_id': tstD.player_id.tolist(), **{s: np.round(newproj[s], 4).tolist() for s in STATS}}}
    json.dump(dump, open(out, 'w'), default=float)
    print('wrote', os.path.relpath(out))
    return res


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    b = sp.add_parser('build'); b.add_argument('seasons', nargs='*', type=int)
    sp.add_parser('test')
    e = sp.add_parser('eval')
    e.add_argument('--rows', required=True); e.add_argument('--fit', type=int, required=True); e.add_argument('--test', type=int, required=True)
    e.add_argument('--base', default='refit', choices=list(BASE_IDX)[1:]); e.add_argument('--confirm-look', type=int, default=None); e.add_argument('--out')
    a = ap.parse_args()
    if a.cmd == 'build':
        os.makedirs(OUTDIR, exist_ok=True)
        for s in a.seasons or [2023, 2024, 2025, 2026, 2027]:
            df = build(s)
            df.to_csv(os.path.join(OUTDIR, f'f1_{s}.csv'), index=False)
            try:
                df.to_parquet(os.path.join(OUTDIR, f'f1_{s}.parquet'), index=False)
            except Exception as ex:
                print('parquet skipped:', ex)
            print(s, len(df), 'rows', flush=True)
    elif a.cmd == 'test':
        unit_checks(); leak_test(); coverage()
    else:
        eval_mode(a.rows, a.fit, a.test, a.base, out_path=a.out, confirm_look=a.confirm_look)


if __name__ == '__main__':
    main()

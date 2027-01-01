#!/usr/bin/env python3
"""
Factorized 10-man player impact model from free ESPN hoopR play-by-play.

Decomposes each player's on-court offensive and defensive impact into granular
possession-event outcomes while controlling simultaneously for all 10 players on
the floor and home-court advantage:

  1. 7-outcome play-ending multinomial (softmax):
       Rim Freq% (<=6 ft), Short Mid Freq% (6-14 ft), Long Mid Freq% (>14 ft 2PT),
       Corner 3 Freq%, Above-the-Break 3 Freq%, FT-Trip Freq%, TOV Freq%
  2. 5 conditional binary efficiency / glass models (logistic):
       Rim FG%, Short Mid FG%, Long Mid FG%, 3PT FG%, ORB% (live rebounds)
     (Opponent FT FG% is locked to 0.00% on defense by construction — exogenous luck.)
  3. Structural points-per-100 synthesis (offense, defense, net) plus component
     attribution (rim contest, rim deterrence, glass, turnovers, shooting, FT trips).

Regularization (L2 ridge penalty) is tuned independently per factor and per side
(offense vs. defense) via game-grouped K-fold cross-validation on held-out
log-loss, so noisy factors (e.g. opponent 3PT FG%) are automatically shrunk near
zero while real signals (rim contest, rim deterrence, ORB%, forced TOV%) retain
full strength.

Usage:
  nba/.venv/bin/python nba/scripts/build_granular_impact.py \\
      --seasons 2024 2025 2026 2027 --out nba/data/granular_impact.json
  nba/.venv/bin/python nba/scripts/build_granular_impact.py \\
      --seasons 2024 2025 --test 2026     # out-of-sample holdout validation
"""
import argparse
import datetime as dt
import json
import math
import os
import pickle
import re
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_diet_defense as DD
import v4_f2_lineups as F2
import v4_f4_shot_state as F4

RAW = os.path.join(HERE, '..', 'raw', 'hoopr')
CACHE_DIR = os.path.join(HERE, '..', 'raw', 'granular_impact')

# Geometry cutoffs (feet, hoop at x=25, y=0, far hoop mirrored at y=83.5).
# <= 6.0 ft matches NBA's rim-defense zone (~27.5% of plays, ~62% FG);
# 6-14 ft is short midrange / paint non-rim; >14 ft 2PT is long midrange.
RIM_FT = 6.0
SMID_FT = 14.0
SENTINEL = -1000.0

# Play-ending 7-category multinomial order
PLAY_CATS = ['rim', 'smid', 'lmid', 'c3', 'ab3', 'ft_trip', 'tov']
PLAY_IDX = {k: i for i, k in enumerate(PLAY_CATS)}
N_PLAY_CATS = len(PLAY_CATS)

# Conditional binary outcomes
BIN_FACTORS = ['rim_fg', 'smid_fg', 'lmid_fg', 'fg3', 'orb']

# Event classification helpers
FT_TRIP_STARTS = {
    'Free Throw - 1 of 2',
    'Free Throw - 1 of 3',
    'Free Throw - Flagrant 1 of 2',
    'Free Throw - Flagrant 1 of 3',
    'Free Throw - Clear Path 1 of 2',
}
FINAL_FT_TYPES = {
    'Free Throw - 2 of 2',
    'Free Throw - 3 of 3',
    'Free Throw - 1 of 1',
    'Free Throw - Flagrant 2 of 2',
    'Free Throw - Flagrant 3 of 3',
    'Free Throw - Flagrant 1 of 1',
    'Free Throw - Clear Path 2 of 2',
}
NON_LIVE_BREAK_TYPES = {
    'Substitution',
    'Official Timeout',
    'Full Timeout',
    'Short Timeout',
    '20 Sec. Timeout',
    'End Period',
    'Delay of Game',
    'Instant Replay',
}

PBP_COLS = [
    'season_type', 'game_id', 'game_date', 'game_play_number', 'type_text', 'text',
    'period_number', 'start_quarter_seconds_remaining', 'team_id',
    'home_team_id', 'away_team_id', 'home_team_abbrev', 'away_team_abbrev',
    'athlete_id_1', 'athlete_id_2', 'athlete_id_3',
    'scoring_play', 'score_value', 'shooting_play',
    'coordinate_x_raw', 'coordinate_y_raw',
]

# Regularization search grid (log-spaced, searched largest->smallest with warm starts)
LAM_GRID_BIN = [250000.0, 50000.0, 12000.0, 3500.0, 1000.0, 300.0, 100.0, 30.0]
LAM_GRID_OVR = [100000.0, 25000.0, 6000.0, 1800.0, 500.0, 150.0, 45.0]
SOFTMAX_SCALE_GRID = [2.2, 1.4, 1.0, 0.65]


def _i(x):
    return None if x != x or x is None else int(x)


def _tf(x):
    return x in (True, 'true', 'True', 1)


def _is_tov(typ):
    return ('Turnover' in typ) or (typ == 'Traveling')


def _shot_bucket(x, y, three):
    """Map shot coordinates + three-point flag into one of the 5 shot categories."""
    if y > DD.HOOP_Y / 2.0:
        y = DD.HOOP_Y - y
    dx = x - 25.0
    d = math.hypot(dx, y)
    if three:
        return 'c3' if y <= 8.5 else 'ab3'
    if d <= RIM_FT:
        return 'rim'
    if d <= SMID_FT:
        return 'smid'
    return 'lmid'


def _infer_period_starters(per_events, teams_meta):
    """Replicate v4_f2_lineups period-start lineup inference per team for every period.

    Returns {period: {tid: [5 starter athlete_ids]}}.
    """
    starts = {}
    prev_end = {tid: [] for tid in teams_meta}
    for p in sorted(per_events):
        starts[p] = {}
        for tid, tm in teams_meta.items():
            evs = per_events[p].get(tid, [])
            if not evs:
                starts[p][tid] = list(prev_end[tid])
                continue
            state, S = {}, []
            for kind, a, i_, o_, ok in evs:
                if kind == 'S':
                    if o_ is not None:
                        s0 = state.get(o_)
                        if s0 is None:
                            S.append(o_)
                            state[o_] = 'off'
                        elif s0 == 'on':
                            state[o_] = 'off'
                    if i_ is not None:
                        state[i_] = 'on'
                elif ok and a is not None:
                    s0 = state.get(a)
                    if s0 is None:
                        S.append(a)
                        state[a] = 'on'
                    elif s0 == 'off':
                        state[a] = 'on'
            if len(S) < 5:
                if p == 1:
                    cand = sorted(x for x in tm['starters'] if x not in state and x not in S)
                else:
                    cand = [x for x in prev_end[tid] if x not in state and x not in S]
                S += cand[:5 - len(S)]
            if len(S) > 5:
                keep = [x for x in S if x in tm['starters']] if p == 1 else []
                S = (keep + [x for x in S if x not in keep])[:5]
            starts[p][tid] = list(S)
            # Track end-of-period lineup for carry into next period
            on = set(S)
            seen = {x: 0 for x in S}
            step = 0
            for kind, a, i_, o_, ok in evs:
                step += 1
                if kind == 'S':
                    if o_ is not None:
                        on.discard(o_)
                    if i_ is not None and i_ not in on:
                        on.add(i_)
                        seen[i_] = step
                        while len(on) > 5:
                            ev = min((x for x in on if x != i_), key=lambda x: (seen.get(x, 0), x))
                            on.discard(ev)
                elif ok and a is not None:
                    if a not in on:
                        on.add(a)
                        seen[a] = step
                        while len(on) > 5:
                            ev = min((x for x in on if x != a), key=lambda x: (seen.get(x, 0), x))
                            on.discard(ev)
                    else:
                        seen[a] = step
            prev_end[tid] = sorted(on)
    return starts


# Stint counter slots (16 integers per (off_5, def_5, is_home) stint):
#   0..6: play-ending outcomes [rim, smid, lmid, c3, ab3, ft_trip, tov]
#   7..11: conditional makes [rim_fgm, smid_fgm, lmid_fgm, c3_fgm, ab3_fgm]
#   12: orb (live)
#   13: drb (live)
#   14: ftm (non-tech)
#   15: fta (non-tech)
#   16: and1_ft (count of 1-of-1 FTs)
#   17: pts (all scoring points by offense during stint)
N_SLOTS = 18
S_RIM, S_SMID, S_LMID, S_C3, S_AB3, S_FTTRIP, S_TOV = range(7)
S_RIM_M, S_SMID_M, S_LMID_M, S_C3_M, S_AB3_M = range(7, 12)
S_ORB, S_DRB, S_FTM, S_FTA, S_AND1, S_PTS = range(12, 18)

SHOT_SLOTS = {
    'rim': (S_RIM, S_RIM_M),
    'smid': (S_SMID, S_SMID_M),
    'lmid': (S_LMID, S_LMID_M),
    'c3': (S_C3, S_C3_M),
    'ab3': (S_AB3, S_AB3_M),
}


def parse_game_stints(rows, roster, home_tid, away_tid):
    """Parse one game's ordered PBP rows into aggregated 10-man stint outcome counts.

    Returns (stints_dict, diag) where:
      stints_dict: {(off_5_tuple, def_5_tuple, is_home): [18 ints]}
      diag: parser diagnostic counters
    """
    diag = defaultdict(int)
    teams_meta = {}
    for aid, (tid, abbr, name, st, bm, dnp, _) in roster.items():
        if tid not in (home_tid, away_tid):
            continue
        teams_meta.setdefault(tid, {'abbr': abbr, 'names': {}, 'ids': set(), 'starters': set()})
        teams_meta[tid]['ids'].add(aid)
        teams_meta[tid]['names'][name] = aid
        if st:
            teams_meta[tid]['starters'].add(aid)
    if home_tid not in teams_meta or away_tid not in teams_meta:
        diag['missing_team_meta'] += 1
        return {}, dict(diag)

    # Pass 1: collect per-period team events for starter inference (exact F2 rules)
    per_events = defaultdict(lambda: defaultdict(list))
    parsed_rows = []
    for r in rows:
        typ, text, per_n, tid, a1, a2, a3, scoring, sval, shoot, x, y = r
        if per_n is None:
            continue
        if typ == 'Substitution':
            i_, o_ = a1, a2
            if tid in teams_meta:
                tm = teams_meta[tid]
                if (i_ is None or o_ is None) and text:
                    m = re.match(r'^(.*) enters the game for (.*)$', text)
                    if m:
                        ni, no = m.group(1).strip(), m.group(2).strip()
                        i_ = i_ if i_ is not None else tm['names'].get(ni)
                        o_ = o_ if o_ is not None else tm['names'].get(no)
                if i_ not in tm['ids']:
                    i_ = None
                if o_ not in tm['ids']:
                    o_ = None
                if i_ is not None or o_ is not None:
                    per_events[per_n][tid].append(('S', None, i_, o_, False))
            parsed_rows.append(('S', per_n, tid, i_, o_, None))
            continue

        ev_ok = not any(k in typ for k in F2.SKIP_EVIDENCE)
        for a in (a1, a2, a3):
            if a is not None and a in roster and roster[a][0] in teams_meta:
                per_events[per_n][roster[a][0]].append(('A', a, None, None, ev_ok))
        parsed_rows.append(('E', per_n, tid, (a1, a2, a3, ev_ok), None, (typ, text, scoring, sval, shoot, x, y)))

    starts = _infer_period_starters(per_events, teams_meta)

    # Pass 2: replay full game chronologically tracking BOTH teams' 5-man lineups
    stints = {}
    on = {}
    seen = {}
    cur_p = None
    step = 0
    # Rebound eligibility tracker: True only immediately after a missed FG or missed final FT
    # (remains True across subs/timeouts/dead-ball breaks until a rebound or next live event).
    reb_live = False
    reb_off_tid = None
    reb_off_key = None
    reb_def_key = None

    def get_slot(off_tid):
        def_tid = away_tid if off_tid == home_tid else home_tid
        lo, ld = on.get(off_tid), on.get(def_tid)
        if not lo or not ld or len(lo) != 5 or len(ld) != 5:
            diag['skipped_non5'] += 1
            return None
        key = (tuple(sorted(lo)), tuple(sorted(ld)), 1 if off_tid == home_tid else 0)
        v = stints.get(key)
        if v is None:
            v = [0] * N_SLOTS
            stints[key] = v
        return v

    for rec in parsed_rows:
        kind, per_n, tid = rec[0], rec[1], rec[2]
        step += 1
        if per_n != cur_p:
            cur_p = per_n
            reb_live = False
            on = {t: set(starts.get(per_n, {}).get(t, [])) for t in (home_tid, away_tid)}
            seen = {t: {a: step for a in on[t]} for t in (home_tid, away_tid)}

        if kind == 'S':
            i_, o_ = rec[3], rec[4]
            if tid in on:
                if o_ is not None:
                    on[tid].discard(o_)
                if i_ is not None and i_ not in on[tid]:
                    on[tid].add(i_)
                    seen[tid][i_] = step
                    while len(on[tid]) > 5:
                        ev = min((x for x in on[tid] if x != i_), key=lambda x: (seen[tid].get(x, 0), x))
                        on[tid].discard(ev)
                        diag['evicted'] += 1
            continue

        (a1, a2, a3, ev_ok) = rec[3]
        (typ, text, scoring, sval, shoot, x, y) = rec[5]

        # Repair missed sub-in if a player acts while marked off
        if ev_ok:
            for a in (a1, a2, a3):
                if a is not None and a in roster:
                    at = roster[a][0]
                    if at in on:
                        if a not in on[at]:
                            on[at].add(a)
                            seen[at][a] = step
                            diag['act_not_on'] += 1
                            while len(on[at]) > 5:
                                ev = min((q for q in on[at] if q != a), key=lambda q: (seen[at].get(q, 0), q))
                                on[at].discard(ev)
                                diag['evicted'] += 1
                        else:
                            seen[at][a] = step

        # --- Event classification ---
        # 1. Rebounds (only live rebounds after missed FG or missed final FT)
        if typ == 'Offensive Rebound' or typ == 'Defensive Rebound':
            if reb_live and reb_off_tid is not None:
                # Use the lineup currently on the floor for the rebound contest
                slot = get_slot(reb_off_tid)
                if slot is not None:
                    if typ == 'Offensive Rebound':
                        slot[S_ORB] += 1
                    else:
                        slot[S_DRB] += 1
                    diag['live_reb'] += 1
            else:
                diag['dead_reb_ignored'] += 1
            reb_live = False
            continue

        if typ in NON_LIVE_BREAK_TYPES:
            continue

        # Any other non-rebound, non-break event closes an open rebound window
        reb_live = False

        # Determine acting team
        ev_tid = tid if tid in (home_tid, away_tid) else (roster[a1][0] if a1 in roster and roster[a1][0] in (home_tid, away_tid) else None)
        if ev_tid is None:
            continue

        # 2. Free throws
        if typ.startswith('Free Throw'):
            if 'Technical' in typ:
                diag['tech_ft_ignored'] += 1
                continue
            slot = get_slot(ev_tid)
            if slot is not None:
                slot[S_FTA] += 1
                if scoring:
                    slot[S_FTM] += 1
                    slot[S_PTS] += 1
                if typ in FT_TRIP_STARTS:
                    slot[S_FTTRIP] += 1
                    diag['ft_trips'] += 1
                elif typ == 'Free Throw - 1 of 1':
                    slot[S_AND1] += 1
            # Missed final FT creates a live rebound opportunity
            if (not scoring) and (typ in FINAL_FT_TYPES):
                reb_live = True
                reb_off_tid = ev_tid
            continue

        # 3. Field goal attempts (exclude heaves; match v4_f4_shot_state rules)
        is_fga = (
            shoot
            and a1 is not None
            and 'Heave' not in typ
            and ('makes' in text or 'misses' in text or 'blocks' in text)
        )
        if is_fga:
            shooter_tid = roster[a1][0] if a1 in roster and roster[a1][0] in (home_tid, away_tid) else ev_tid
            ok_xy = (x == x) and (y == y) and (x > SENTINEL) and (y > SENTINEL)
            three = F4._is_three(text, scoring, sval, x, y, ok_xy)
            if ok_xy:
                bkt = _shot_bucket(x, y, three)
                slot = get_slot(shooter_tid)
                if slot is not None:
                    fga_i, fgm_i = SHOT_SLOTS[bkt]
                    slot[fga_i] += 1
                    if scoring:
                        slot[fgm_i] += 1
                        slot[S_PTS] += 3 if three else 2
                    diag['fga'] += 1
            else:
                diag['fga_no_xy'] += 1
            if not scoring:
                reb_live = True
                reb_off_tid = shooter_tid
            continue

        # 4. Turnovers (including Traveling)
        if _is_tov(typ):
            tov_tid = roster[a1][0] if (a1 in roster and roster[a1][0] in (home_tid, away_tid)) else ev_tid
            slot = get_slot(tov_tid)
            if slot is not None:
                slot[S_TOV] += 1
                diag['tov'] += 1
            continue

    return stints, dict(diag)


def parse_season(season, force=False):
    """Parse one hoopR season -> cached list of (game_id, game_date, season, off5, def5, is_home, counts)."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, f'stints_{season}.pkl')
    pbp_path = os.path.join(RAW, f'pbp_{season}.csv')
    if os.path.exists(cache_path) and not force:
        if not os.path.exists(pbp_path) or os.path.getmtime(cache_path) >= os.path.getmtime(pbp_path):
            return pickle.load(open(cache_path, 'rb'))

    if not os.path.exists(pbp_path):
        raise FileNotFoundError(f'Missing {pbp_path}; run fetch_hoopr.py --pbp {season}')

    roster_by_game = F2.load_box_roster(season)
    df = pd.read_csv(pbp_path, usecols=PBP_COLS, low_memory=False)
    df = df[(df.season_type == 2) & df.game_id.notna()].copy()
    df = df.sort_values(['game_id', 'game_play_number'], kind='mergesort')

    # Collect player metadata (latest team & display name per athlete)
    pmeta = {}
    for gid, rmap in roster_by_game.items():
        for aid, (tid, abbr, name, st, bm, dnp, _) in rmap.items():
            pmeta[aid] = (name, abbr, '')

    records = []
    tot_diag = defaultdict(int)
    dates = set()
    n_games = 0

    # Extract arrays once for speed
    gids = df.game_id.astype(np.int64).tolist()
    gdates = df.game_date.astype(str).tolist()
    typs = df.type_text.fillna('').astype(str).tolist()
    txts = df.text.fillna('').astype(str).tolist()
    pers = df.period_number.tolist()
    tids = df.team_id.tolist()
    htids = df.home_team_id.tolist()
    atids = df.away_team_id.tolist()
    a1s = df.athlete_id_1.tolist()
    a2s = df.athlete_id_2.tolist()
    a3s = df.athlete_id_3.tolist()
    scorings = df.scoring_play.tolist()
    svals = df.score_value.tolist()
    shoots = df.shooting_play.tolist()
    xs = df.coordinate_x_raw.tolist()
    ys = df.coordinate_y_raw.tolist()

    n = len(gids)
    i = 0
    while i < n:
        gid = gids[i]
        gdate = gdates[i]
        htid = _i(htids[i])
        atid = _i(atids[i])
        j = i
        buf = []
        while j < n and gids[j] == gid:
            buf.append((
                typs[j], txts[j], _i(pers[j]), _i(tids[j]),
                _i(a1s[j]), _i(a2s[j]), _i(a3s[j]),
                _tf(scorings[j]), _i(svals[j]) or 0, _tf(shoots[j]),
                float(xs[j]) if xs[j] == xs[j] else float('nan'),
                float(ys[j]) if ys[j] == ys[j] else float('nan'),
            ))
            j += 1
        i = j

        roster = roster_by_game.get(gid)
        if not roster or htid is None or atid is None:
            tot_diag['missing_roster'] += 1
            continue
        stints, dg = parse_game_stints(buf, roster, htid, atid)
        for k, v in dg.items():
            tot_diag[k] += v
        if stints:
            n_games += 1
            dates.add(gdate)
            for (off5, def5, is_home), vec in stints.items():
                if sum(vec[:7]) > 0 or vec[S_ORB] + vec[S_DRB] > 0:
                    records.append((gid, gdate, season, off5, def5, is_home, tuple(vec)))

    # Update player latest team by game date
    latest_day = {}
    pbox = pd.read_csv(
        os.path.join(RAW, f'player_box_{season}.csv'),
        usecols=['game_date', 'athlete_id', 'athlete_display_name', 'team_abbreviation', 'athlete_position_abbreviation'],
        low_memory=False,
    )
    pbox = pbox[pbox.athlete_id.notna()].sort_values('game_date')
    for r in pbox.itertuples(index=False):
        aid = int(r.athlete_id)
        pmeta[aid] = (
            str(r.athlete_display_name),
            str(r.team_abbreviation),
            str(r.athlete_position_abbreviation) if r.athlete_position_abbreviation == r.athlete_position_abbreviation else '',
        )

    out = {
        'season': season,
        'games': n_games,
        'date_min': min(dates) if dates else '',
        'date_max': max(dates) if dates else '',
        'records': records,
        'pmeta': pmeta,
        'diag': dict(tot_diag),
    }
    pickle.dump(out, open(cache_path, 'wb'), protocol=pickle.HIGHEST_PROTOCOL)
    return out


# ============================================================================
# Sparse design matrices + Convex L2-regularized Logistic & Softmax Solvers
# ============================================================================

def build_matrices(records, player_to_idx, season_weights=None):
    """Build sparse X_off, X_def, is_home, weights, game_ids, and count array C (M x 18)."""
    m = len(records)
    n_p = len(player_to_idx)
    off_rows, off_cols = [], []
    def_rows, def_cols = [], []
    is_home = np.zeros(m, dtype=np.float64)
    w = np.ones(m, dtype=np.float64)
    gids = np.zeros(m, dtype=np.int64)
    C = np.zeros((m, N_SLOTS), dtype=np.float64)

    for r_i, (gid, gdate, season, off5, def5, ih, vec) in enumerate(records):
        gids[r_i] = gid
        is_home[r_i] = ih
        if season_weights is not None:
            w[r_i] = season_weights.get(season, 1.0)
        C[r_i, :] = vec
        for p in off5:
            idx = player_to_idx.get(p)
            if idx is not None:
                off_rows.append(r_i)
                off_cols.append(idx)
        for p in def5:
            idx = player_to_idx.get(p)
            if idx is not None:
                def_rows.append(r_i)
                def_cols.append(idx)

    X_off = sparse.csr_matrix((np.ones(len(off_rows)), (off_rows, off_cols)), shape=(m, n_p))
    X_def = sparse.csr_matrix((np.ones(len(def_rows)), (def_rows, def_cols)), shape=(m, n_p))
    return X_off, X_def, is_home, w, gids, C


def _sigmoid(z):
    z = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-z))


def _softmax(Z):
    Zm = Z - Z.max(axis=1, keepdims=True)
    E = np.exp(Zm)
    return E / E.sum(axis=1, keepdims=True)


def fit_binary_logistic(X_off, X_def, is_home, y_pos, n_tot, w, lam_off, lam_def, x0=None, tol=1e-11, gtol=1e-7, maxiter=300, prefiltered=False):
    """Fit weighted L2-regularized Bernoulli logistic regression with separate off/def penalties."""
    if prefiltered:
        Xo, Xd, ih, y, n = X_off, X_def, is_home, y_pos, n_tot
    else:
        mask = n_tot > 0
        Xo = X_off[mask]
        Xd = X_def[mask]
        ih = is_home[mask]
        y = y_pos[mask] * w[mask]
        n = n_tot[mask] * w[mask]
    n_p = Xo.shape[1]

    p0 = float(np.clip(y.sum() / max(n.sum(), 1e-9), 1e-5, 1.0 - 1e-5))
    mu0 = math.log(p0 / (1.0 - p0))
    if x0 is None:
        theta0 = np.zeros(2 * n_p + 2, dtype=np.float64)
        theta0[0] = mu0
    else:
        theta0 = x0.copy()

    def fun_grad(theta):
        mu = theta[0]
        h = theta[1]
        bo = theta[2:2 + n_p]
        bd = theta[2 + n_p:]
        eta = mu + h * ih + Xo.dot(bo) + Xd.dot(bd)
        eta_c = np.clip(eta, -30.0, 30.0)
        softplus = np.logaddexp(0.0, eta_c)
        nll = float(np.sum(n * softplus - y * eta_c))
        reg = 0.5 * (lam_off * float(np.dot(bo, bo)) + lam_def * float(np.dot(bd, bd)))
        p = 1.0 / (1.0 + np.exp(-eta_c))
        diff = n * p - y
        g = np.empty_like(theta)
        g[0] = float(diff.sum())
        g[1] = float(np.dot(diff, ih))
        g[2:2 + n_p] = Xo.T.dot(diff) + lam_off * bo
        g[2 + n_p:] = Xd.T.dot(diff) + lam_def * bd
        return nll + reg, g

    res = minimize(fun_grad, theta0, jac=True, method='L-BFGS-B', options={'maxiter': maxiter, 'ftol': tol, 'gtol': gtol})
    theta = res.x
    return {
        'mu': float(theta[0]),
        'h': float(theta[1]),
        'b_off': theta[2:2 + n_p].copy(),
        'b_def': theta[2 + n_p:].copy(),
        'theta': theta,
        'lam_off': float(lam_off),
        'lam_def': float(lam_def),
        'base': p0,
        'n_eff': float(n.sum()),
    }


def eval_binary_logloss(model, X_off, X_def, is_home, y_pos, n_tot, w=None, prefiltered=False):
    """Weighted average Bernoulli log-loss on held-out stints (unweighted by default)."""
    if prefiltered:
        Xo, Xd, ih, y, n = X_off, X_def, is_home, y_pos, n_tot
    else:
        mask = n_tot > 0
        if not np.any(mask):
            return float('nan'), float('nan')
        Xo = X_off[mask]
        Xd = X_def[mask]
        ih = is_home[mask]
        ww = np.ones(int(mask.sum())) if w is None else w[mask]
        y = y_pos[mask] * ww
        n = n_tot[mask] * ww
    eta = model['mu'] + model['h'] * ih + Xo.dot(model['b_off']) + Xd.dot(model['b_def'])
    eta_c = np.clip(eta, -30.0, 30.0)
    nll = float(np.sum(n * np.logaddexp(0.0, eta_c) - y * eta_c))
    eta0 = model['mu'] + model['h'] * ih
    nll0 = float(np.sum(n * np.logaddexp(0.0, eta0) - y * eta0))
    tot = float(n.sum())
    return nll / tot, nll0 / tot


def fit_softmax(X_off, X_def, is_home, C_plays, w, lam_off_vec, lam_def_vec, x0=None, tol=1e-11, gtol=1e-6, maxiter=400, prefiltered=False):
    """Fit weighted L2-regularized 7-category multinomial softmax model."""
    if prefiltered:
        Xo, Xd, ih, Cw, Nw = X_off, X_def, is_home, C_plays, w
    else:
        N = C_plays.sum(axis=1)
        mask = N > 0
        Xo = X_off[mask]
        Xd = X_def[mask]
        ih = is_home[mask]
        ww = w[mask]
        Cw = C_plays[mask] * ww[:, None]
        Nw = N[mask] * ww
    n_p = Xo.shape[1]
    K = Cw.shape[1]
    lo = np.asarray(lam_off_vec, dtype=np.float64)
    ld = np.asarray(lam_def_vec, dtype=np.float64)

    base = Cw.sum(axis=0) / max(Nw.sum(), 1e-9)
    base = np.clip(base, 1e-6, 1.0)
    base /= base.sum()
    mu0 = np.log(base)
    mu0 -= mu0.mean()

    if x0 is None:
        theta0 = np.zeros((2 * n_p + 2) * K, dtype=np.float64)
        theta0[:K] = mu0
    else:
        theta0 = x0.copy()

    def fun_grad(theta):
        T = theta.reshape(2 * n_p + 2, K)
        mu = T[0]
        h = T[1]
        bo = T[2:2 + n_p]
        bd = T[2 + n_p:]
        Z = mu[None, :] + ih[:, None] * h[None, :] + Xo.dot(bo) + Xd.dot(bd)
        Zm = Z - Z.max(axis=1, keepdims=True)
        E = np.exp(Zm)
        sumE = E.sum(axis=1, keepdims=True)
        P = E / sumE
        logP = Zm - np.log(sumE)
        nll = -float(np.sum(Cw * logP))
        reg = (
            0.5 * float(np.sum((bo * bo) * lo[None, :]) + np.sum((bd * bd) * ld[None, :]))
            + 0.5 * 1e-4 * float(mu.sum() ** 2 + h.sum() ** 2)
        )
        R = Nw[:, None] * P - Cw
        G = np.empty_like(T)
        G[0] = R.sum(axis=0) + 1e-4 * mu.sum()
        G[1] = R.T.dot(ih) + 1e-4 * h.sum()
        G[2:2 + n_p] = Xo.T.dot(R) + bo * lo[None, :]
        G[2 + n_p:] = Xd.T.dot(R) + bd * ld[None, :]
        return nll + reg, G.ravel()

    res = minimize(fun_grad, theta0, jac=True, method='L-BFGS-B', options={'maxiter': maxiter, 'ftol': tol, 'gtol': gtol})
    T = res.x.reshape(2 * n_p + 2, K)
    return {
        'mu': T[0].copy(),
        'h': T[1].copy(),
        'b_off': T[2:2 + n_p].copy(),
        'b_def': T[2 + n_p:].copy(),
        'theta': res.x.copy(),
        'lam_off': lo.tolist(),
        'lam_def': ld.tolist(),
        'base': base,
        'n_eff': float(Nw.sum()),
    }


def eval_softmax_logloss(model, X_off, X_def, is_home, C_plays, w=None, prefiltered=False):
    if prefiltered:
        Xo, Xd, ih, Cw, Nw = X_off, X_def, is_home, C_plays, w
    else:
        N = C_plays.sum(axis=1)
        mask = N > 0
        if not np.any(mask):
            return float('nan'), float('nan')
        Xo = X_off[mask]
        Xd = X_def[mask]
        ih = is_home[mask]
        ww = np.ones(int(mask.sum())) if w is None else w[mask]
        Cw = C_plays[mask] * ww[:, None]
        Nw = N[mask] * ww
    Z = model['mu'][None, :] + ih[:, None] * model['h'][None, :] + Xo.dot(model['b_off']) + Xd.dot(model['b_def'])
    Zm = Z - Z.max(axis=1, keepdims=True)
    logP = Zm - np.log(np.exp(Zm).sum(axis=1, keepdims=True))
    nll = -float(np.sum(Cw * logP))

    Z0 = model['mu'][None, :] + ih[:, None] * model['h'][None, :]
    Z0m = Z0 - Z0.max(axis=1, keepdims=True)
    logP0 = Z0m - np.log(np.exp(Z0m).sum(axis=1, keepdims=True))
    nll0 = -float(np.sum(Cw * logP0))
    tot = float(Nw.sum())
    return nll / tot, nll0 / tot


def _make_game_folds(gids, k=3):
    """Deterministic game-grouped K-fold assignment so no game splits across train/val."""
    uniq = sorted(set(int(g) for g in gids))
    g2f = {g: i % k for i, g in enumerate(uniq)}
    return np.array([g2f[int(g)] for g in gids], dtype=np.int32)


def tune_binary_cv(X_off, X_def, is_home, y_pos, n_tot, w, gids, k_folds=3, grid=LAM_GRID_BIN, label=''):
    """Warm-started, memoized coordinate-descent CV over (lam_off, lam_def) on game-grouped K folds."""
    mask = n_tot > 0
    Xo = X_off[mask]
    Xd = X_def[mask]
    ih = is_home[mask]
    y = y_pos[mask] * w[mask]
    n = n_tot[mask] * w[mask]
    folds = _make_game_folds(gids[mask], k=k_folds)

    # Pre-slice each fold once
    fold_slices = []
    for f in range(k_folds):
        tr = folds != f
        va = folds == f
        fold_slices.append((
            Xo[tr], Xd[tr], ih[tr], y[tr], n[tr],
            Xo[va], Xd[va], ih[va], y[va], n[va], float(n[va].sum()),
        ))

    memo = {}
    warm = [None] * k_folds

    def cv_loss(lo, ld):
        key = (float(lo), float(ld))
        if key in memo:
            return memo[key]
        tot_ll = 0.0
        tot_w = 0.0
        for f, (xot, xdt, iht, yt, nt, xov, xdv, ihv, yv, nv, wv) in enumerate(fold_slices):
            m = fit_binary_logistic(xot, xdt, iht, yt, nt, None, lo, ld, x0=warm[f], tol=1e-8, gtol=1e-5, maxiter=120, prefiltered=True)
            warm[f] = m['theta']
            ll, _ = eval_binary_logloss(m, xov, xdv, ihv, yv, nv, prefiltered=True)
            tot_ll += ll * wv
            tot_w += wv
        val = tot_ll / max(tot_w, 1e-9)
        memo[key] = val
        return val

    # Constant-intercept baseline (infinite ridge, fast)
    base_ll = cv_loss(1e10, 1e10)
    # Pass 1: equal-lambda sweep (descending for clean warm starts)
    best_eq = min(grid, key=lambda l: cv_loss(l, l))
    lo, ld = best_eq, best_eq
    # Pass 2: one coordinate sweep of lam_def then lam_off
    ld = min(grid, key=lambda l: cv_loss(lo, l))
    lo = min(grid, key=lambda l: cv_loss(l, ld))
    best_ll = cv_loss(lo, ld)
    if label:
        print(f"  cv {label:12s}: lam_off={lo:>8.0f}  lam_def={ld:>8.0f}  gain={(base_ll - best_ll)*1e4:+6.2f} bps", file=sys.stderr, flush=True)
    return lo, ld, best_ll, base_ll


def tune_softmax_cv(X_off, X_def, is_home, C_plays, w, gids, k_folds=3):
    """Tune per-category (lam_off[k], lam_def[k]) via one-vs-rest CV, then global scale on joint softmax."""
    N = C_plays.sum(axis=1)
    lam_off = []
    lam_def = []
    ovr_diag = {}
    for k, name in enumerate(PLAY_CATS):
        lo, ld, ll, bll = tune_binary_cv(X_off, X_def, is_home, C_plays[:, k], N, w, gids, k_folds=k_folds, grid=LAM_GRID_OVR, label=f'ovr:{name}')
        lam_off.append(lo)
        lam_def.append(ld)
        ovr_diag[name] = {'lam_off': lo, 'lam_def': ld, 'cv_ll': ll, 'base_ll': bll, 'gain_bps': round((bll - ll) * 1e4, 2)}

    # Pre-slice joint softmax folds once
    mask = N > 0
    Xo = X_off[mask]
    Xd = X_def[mask]
    ih = is_home[mask]
    Cw = C_plays[mask] * w[mask, None]
    Nw = N[mask] * w[mask]
    folds = _make_game_folds(gids[mask], k=k_folds)
    fold_slices = []
    for f in range(k_folds):
        tr = folds != f
        va = folds == f
        fold_slices.append((
            Xo[tr], Xd[tr], ih[tr], Cw[tr], Nw[tr],
            Xo[va], Xd[va], ih[va], Cw[va], Nw[va], float(Nw[va].sum()),
        ))

    lo_arr = np.array(lam_off, dtype=np.float64)
    ld_arr = np.array(lam_def, dtype=np.float64)
    warm = [None] * k_folds
    memo = {}

    def joint_cv(scale):
        if scale in memo:
            return memo[scale]
        tot_ll = tot_w = 0.0
        for f, (xot, xdt, iht, cwt, nwt, xov, xdv, ihv, cwv, nwv, wv) in enumerate(fold_slices):
            m = fit_softmax(xot, xdt, iht, cwt, nwt, lo_arr * scale, ld_arr * scale, x0=warm[f], tol=1e-8, gtol=1e-4, maxiter=150, prefiltered=True)
            warm[f] = m['theta']
            ll, _ = eval_softmax_logloss(m, xov, xdv, ihv, cwv, nwv, prefiltered=True)
            tot_ll += ll * wv
            tot_w += wv
        val = tot_ll / max(tot_w, 1e-9)
        memo[scale] = val
        return val

    base_ll = joint_cv(1e8)
    best_scale = min(SOFTMAX_SCALE_GRID, key=joint_cv)
    best_ll = joint_cv(best_scale)
    print(f"  cv {'softmax':12s}: scale={best_scale:<4.2f}  gain={(base_ll - best_ll)*1e4:+6.2f} bps", file=sys.stderr, flush=True)
    return (lo_arr * best_scale).tolist(), (ld_arr * best_scale).tolist(), best_ll, base_ll, ovr_diag


# ============================================================================
# Structural Points-per-100 Synthesis + Delta Extraction
# ============================================================================

def _pts_per_100(f_vec, fg_rim, fg_smid, fg_lmid, fg_3pt, orb_rate, league_consts):
    """Exact structural expected points per 100 possessions from the 12-factor state."""
    f_rim, f_smid, f_lmid, f_c3, f_ab3, f_ft, f_tov = f_vec
    f_3 = f_c3 + f_ab3
    pts_per_play = (
        2.0 * (f_rim * fg_rim + f_smid * fg_smid + f_lmid * fg_lmid)
        + 3.0 * f_3 * fg_3pt
        + f_ft * league_consts['pts_per_ft_trip']
        + (f_rim * fg_rim + f_smid * fg_smid + f_lmid * fg_lmid + f_3 * fg_3pt) * league_consts['and1_pts_per_fgm']
    )
    p_miss_live = (
        f_rim * (1.0 - fg_rim)
        + f_smid * (1.0 - fg_smid)
        + f_lmid * (1.0 - fg_lmid)
        + f_3 * (1.0 - fg_3pt)
        + f_ft * league_consts['final_ft_miss_per_trip']
    )
    plays_per_poss = 1.0 / max(1.0 - p_miss_live * orb_rate, 0.25)
    return 100.0 * pts_per_play * plays_per_poss


def extract_player_effects(sm_model, bin_models, C_all, w_all, players, pmeta, off_plays, def_plays):
    """Convert fitted log-odds parameters into intuitive percentage-point deltas & pts/100 impacts."""
    # League baseline constants (weighted)
    Cw = C_all * w_all[:, None]
    tot_fgm = float(Cw[:, S_RIM_M:S_AB3_M + 1].sum())
    tot_fta = float(Cw[:, S_FTA].sum())
    tot_ftm = float(Cw[:, S_FTM].sum())
    tot_ft_trips = float(Cw[:, S_FTTRIP].sum())
    tot_and1 = float(Cw[:, S_AND1].sum())
    ft_pct = tot_ftm / max(tot_fta, 1.0)
    # Non-and1 FT attempts per FT trip (mix of 2-shot and 3-shot trips)
    non_and1_fta = max(tot_fta - tot_and1, 1.0)
    fta_per_trip = non_and1_fta / max(tot_ft_trips, 1.0)
    league_consts = {
        'ft_pct': ft_pct,
        'fta_per_trip': fta_per_trip,
        'pts_per_ft_trip': fta_per_trip * ft_pct,
        'and1_pts_per_fgm': (tot_and1 / max(tot_fgm, 1.0)) * ft_pct,
        'final_ft_miss_per_trip': 1.0 - ft_pct,
    }

    # Base probabilities at intercept (league average)
    p_base_sm = _softmax(sm_model['mu'][None, :])[0]
    p_base_bin = {k: float(_sigmoid(bin_models[k]['mu'])) for k in BIN_FACTORS}
    base_ortg = _pts_per_100(
        p_base_sm,
        p_base_bin['rim_fg'], p_base_bin['smid_fg'], p_base_bin['lmid_fg'],
        p_base_bin['fg3'], p_base_bin['orb'], league_consts,
    )

    rows = []
    for idx, aid in enumerate(players):
        name, team, pos = pmeta.get(aid, (str(aid), '', ''))
        # Softmax deltas (exact probability shifts around league base; sum to 0)
        p_off_sm = _softmax((sm_model['mu'] + sm_model['b_off'][idx])[None, :])[0]
        p_def_sm = _softmax((sm_model['mu'] + sm_model['b_def'][idx])[None, :])[0]
        d_off_sm = p_off_sm - p_base_sm
        d_def_sm = p_def_sm - p_base_sm

        # Binary deltas
        p_off_bin = {k: float(_sigmoid(bin_models[k]['mu'] + bin_models[k]['b_off'][idx])) for k in BIN_FACTORS}
        p_def_bin = {k: float(_sigmoid(bin_models[k]['mu'] + bin_models[k]['b_def'][idx])) for k in BIN_FACTORS}
        d_off_bin = {k: p_off_bin[k] - p_base_bin[k] for k in BIN_FACTORS}
        d_def_bin = {k: p_def_bin[k] - p_base_bin[k] for k in BIN_FACTORS}

        # Structural Offense & Defense pts/100 (positive = good for both!)
        off_ortg = _pts_per_100(
            p_off_sm, p_off_bin['rim_fg'], p_off_bin['smid_fg'], p_off_bin['lmid_fg'],
            p_off_bin['fg3'], p_off_bin['orb'], league_consts,
        )
        def_drtg = _pts_per_100(
            p_def_sm, p_def_bin['rim_fg'], p_def_bin['smid_fg'], p_def_bin['lmid_fg'],
            p_def_bin['fg3'], p_def_bin['orb'], league_consts,
        )
        off_pts = off_ortg - base_ortg
        def_pts = -(def_drtg - base_ortg)  # lower opp ORtg = positive defensive value

        # Marginal pts/100 attribution (moving one group at a time from base)
        def_rim_contest_pts = -(_pts_per_100(p_base_sm, p_def_bin['rim_fg'], p_base_bin['smid_fg'], p_base_bin['lmid_fg'], p_base_bin['fg3'], p_base_bin['orb'], league_consts) - base_ortg)
        def_shot_mix_pts = -(_pts_per_100(p_def_sm, p_base_bin['rim_fg'], p_base_bin['smid_fg'], p_base_bin['lmid_fg'], p_base_bin['fg3'], p_base_bin['orb'], league_consts) - base_ortg)
        def_glass_pts = -(_pts_per_100(p_base_sm, p_base_bin['rim_fg'], p_base_bin['smid_fg'], p_base_bin['lmid_fg'], p_base_bin['fg3'], p_def_bin['orb'], league_consts) - base_ortg)
        off_glass_pts = _pts_per_100(p_base_sm, p_base_bin['rim_fg'], p_base_bin['smid_fg'], p_base_bin['lmid_fg'], p_base_bin['fg3'], p_off_bin['orb'], league_consts) - base_ortg
        off_shoot_pts = _pts_per_100(p_base_sm, p_off_bin['rim_fg'], p_off_bin['smid_fg'], p_off_bin['lmid_fg'], p_off_bin['fg3'], p_base_bin['orb'], league_consts) - base_ortg
        off_mix_pts = _pts_per_100(p_off_sm, p_base_bin['rim_fg'], p_base_bin['smid_fg'], p_base_bin['lmid_fg'], p_base_bin['fg3'], p_base_bin['orb'], league_consts) - base_ortg

        rows.append({
            'id': int(aid),
            'name': name,
            'team': team,
            'pos': pos,
            'off_plays': int(off_plays.get(aid, 0)),
            'def_plays': int(def_plays.get(aid, 0)),
            'impact': {
                'off': round(off_pts, 2),
                'def': round(def_pts, 2),
                'net': round(off_pts + def_pts, 2),
                'd_rim_contest': round(def_rim_contest_pts, 2),
                'd_shot_mix_tov': round(def_shot_mix_pts, 2),
                'd_glass': round(def_glass_pts, 2),
                'o_shoot': round(off_shoot_pts, 2),
                'o_shot_mix_tov': round(off_mix_pts, 2),
                'o_glass': round(off_glass_pts, 2),
            },
            # All deltas in percentage points (e.g. -4.50 means -4.50%)
            'def': {
                'rim_fg': round(d_def_bin['rim_fg'] * 100.0, 2),
                'orb': round(d_def_bin['orb'] * 100.0, 2),
                'rim_freq': round(d_def_sm[S_RIM] * 100.0, 2),
                'smid_freq': round(d_def_sm[S_SMID] * 100.0, 2),
                'lmid_freq': round(d_def_sm[S_LMID] * 100.0, 2),
                'c3_freq': round(d_def_sm[S_C3] * 100.0, 2),
                'ab3_freq': round(d_def_sm[S_AB3] * 100.0, 2),
                'ft_trip_freq': round(d_def_sm[S_FTTRIP] * 100.0, 2),
                'tov': round(d_def_sm[S_TOV] * 100.0, 2),
                'smid_fg': round(d_def_bin['smid_fg'] * 100.0, 2),
                'lmid_fg': round(d_def_bin['lmid_fg'] * 100.0, 2),
                'fg3': round(d_def_bin['fg3'] * 100.0, 2),
                'ft_fg': 0.0,  # locked to 0 by construction (exogenous luck)
            },
            'off': {
                'rim_fg': round(d_off_bin['rim_fg'] * 100.0, 2),
                'orb': round(d_off_bin['orb'] * 100.0, 2),
                'rim_freq': round(d_off_sm[S_RIM] * 100.0, 2),
                'smid_freq': round(d_off_sm[S_SMID] * 100.0, 2),
                'lmid_freq': round(d_off_sm[S_LMID] * 100.0, 2),
                'c3_freq': round(d_off_sm[S_C3] * 100.0, 2),
                'ab3_freq': round(d_off_sm[S_AB3] * 100.0, 2),
                'ft_trip_freq': round(d_off_sm[S_FTTRIP] * 100.0, 2),
                'tov': round(d_off_sm[S_TOV] * 100.0, 2),
                'smid_fg': round(d_off_bin['smid_fg'] * 100.0, 2),
                'lmid_fg': round(d_off_bin['lmid_fg'] * 100.0, 2),
                'fg3': round(d_off_bin['fg3'] * 100.0, 2),
            },
        })

    league_base = {
        'ortg': round(base_ortg, 2),
        'rim_fg': round(p_base_bin['rim_fg'] * 100.0, 2),
        'orb': round(p_base_bin['orb'] * 100.0, 2),
        'rim_freq': round(float(p_base_sm[S_RIM]) * 100.0, 2),
        'smid_freq': round(float(p_base_sm[S_SMID]) * 100.0, 2),
        'lmid_freq': round(float(p_base_sm[S_LMID]) * 100.0, 2),
        'c3_freq': round(float(p_base_sm[S_C3]) * 100.0, 2),
        'ab3_freq': round(float(p_base_sm[S_AB3]) * 100.0, 2),
        'ft_trip_freq': round(float(p_base_sm[S_FTTRIP]) * 100.0, 2),
        'tov': round(float(p_base_sm[S_TOV]) * 100.0, 2),
        'smid_fg': round(p_base_bin['smid_fg'] * 100.0, 2),
        'lmid_fg': round(p_base_bin['lmid_fg'] * 100.0, 2),
        'fg3': round(p_base_bin['fg3'] * 100.0, 2),
        'ft_fg': round(ft_pct * 100.0, 2),
    }
    return rows, league_base, league_consts


def summarize_distribution(rows, side, min_plays=1500):
    """Compute League Base / Player SD / 5th->95th / Min-Max over qualified players."""
    qual = [r for r in rows if r[f'{side}_plays'] >= min_plays]
    if len(qual) < 20:
        qual = [r for r in rows if r[f'{side}_plays'] >= 300]
    keys = ['rim_fg', 'orb', 'rim_freq', 'ab3_freq', 'tov', 'smid_fg', 'lmid_fg', 'c3_freq', 'ft_trip_freq', 'fg3']
    if side == 'def':
        keys.append('ft_fg')
    summary = {}
    for k in keys:
        vals = np.array([r[side][k] for r in qual], dtype=np.float64)
        summary[k] = {
            'n_players': len(qual),
            'sd': round(float(np.std(vals, ddof=1)), 2),
            'p05': round(float(np.percentile(vals, 5)), 2),
            'p95': round(float(np.percentile(vals, 95)), 2),
            'min': round(float(vals.min()), 2),
            'max': round(float(vals.max()), 2),
        }
    return summary


def fit_all(records, pmeta, season_weights=None, k_folds=5, fixed_lams=None):
    """Full fit pipeline: build design matrices, CV-tune per-factor lambdas, fit final models."""
    off_plays = defaultdict(int)
    def_plays = defaultdict(int)
    for _, _, _, off5, def5, _, vec in records:
        pl = sum(vec[:7])
        for p in off5:
            off_plays[p] += pl
        for p in def5:
            def_plays[p] += pl
    players = sorted(set(off_plays) | set(def_plays))
    p2i = {p: i for i, p in enumerate(players)}

    X_off, X_def, is_home, w, gids, C = build_matrices(records, p2i, season_weights=season_weights)
    C_plays = C[:, :7]

    # Binary outcome arrays: (y_pos, n_tot)
    bin_arrays = {
        'rim_fg': (C[:, S_RIM_M], C[:, S_RIM]),
        'smid_fg': (C[:, S_SMID_M], C[:, S_SMID]),
        'lmid_fg': (C[:, S_LMID_M], C[:, S_LMID]),
        'fg3': (C[:, S_C3_M] + C[:, S_AB3_M], C[:, S_C3] + C[:, S_AB3]),
        'orb': (C[:, S_ORB], C[:, S_ORB] + C[:, S_DRB]),
    }

    cv_info = {}
    if fixed_lams is None:
        sm_lo, sm_ld, sm_cv_ll, sm_base_ll, ovr_diag = tune_softmax_cv(X_off, X_def, is_home, C_plays, w, gids, k_folds=k_folds)
        cv_info['softmax'] = {
            'lam_off': sm_lo,
            'lam_def': sm_ld,
            'cv_ll': round(sm_cv_ll, 6),
            'base_ll': round(sm_base_ll, 6),
            'gain_bps': round((sm_base_ll - sm_cv_ll) * 1e4, 2),
            'ovr': ovr_diag,
        }
        bin_lams = {}
        for k in BIN_FACTORS:
            y_pos, n_tot = bin_arrays[k]
            lo, ld, ll, bll = tune_binary_cv(X_off, X_def, is_home, y_pos, n_tot, w, gids, k_folds=k_folds, label=k)
            bin_lams[k] = (lo, ld)
            cv_info[k] = {
                'lam_off': lo,
                'lam_def': ld,
                'cv_ll': round(ll, 6),
                'base_ll': round(bll, 6),
                'gain_bps': round((bll - ll) * 1e4, 2),
            }
    else:
        sm_lo, sm_ld = fixed_lams['softmax']
        bin_lams = fixed_lams['bin']

    sm_model = fit_softmax(X_off, X_def, is_home, C_plays, w, sm_lo, sm_ld)
    bin_models = {}
    for k in BIN_FACTORS:
        y_pos, n_tot = bin_arrays[k]
        lo, ld = bin_lams[k]
        bin_models[k] = fit_binary_logistic(X_off, X_def, is_home, y_pos, n_tot, w, lo, ld)

    rows, league_base, league_consts = extract_player_effects(
        sm_model, bin_models, C, w, players, pmeta, off_plays, def_plays
    )
    return {
        'players': players,
        'p2i': p2i,
        'sm_model': sm_model,
        'bin_models': bin_models,
        'rows': rows,
        'league_base': league_base,
        'league_consts': league_consts,
        'cv': cv_info,
    }


def evaluate_holdout(fit_res, test_records):
    """Score fitted model on unseen held-out season stints (zero leakage)."""
    p2i = fit_res['p2i']
    X_off, X_def, is_home, w, gids, C = build_matrices(test_records, p2i)
    out = {}
    sm_ll, sm_bll = eval_softmax_logloss(fit_res['sm_model'], X_off, X_def, is_home, C[:, :7])
    out['softmax'] = {
        'test_ll': round(sm_ll, 6),
        'base_ll': round(sm_bll, 6),
        'gain_bps': round((sm_bll - sm_ll) * 1e4, 2),
        'n_plays': int(C[:, :7].sum()),
    }
    bin_arrays = {
        'rim_fg': (C[:, S_RIM_M], C[:, S_RIM]),
        'smid_fg': (C[:, S_SMID_M], C[:, S_SMID]),
        'lmid_fg': (C[:, S_LMID_M], C[:, S_LMID]),
        'fg3': (C[:, S_C3_M] + C[:, S_AB3_M], C[:, S_C3] + C[:, S_AB3]),
        'orb': (C[:, S_ORB], C[:, S_ORB] + C[:, S_DRB]),
    }
    for k in BIN_FACTORS:
        y_pos, n_tot = bin_arrays[k]
        ll, bll = eval_binary_logloss(fit_res['bin_models'][k], X_off, X_def, is_home, y_pos, n_tot)
        out[k] = {
            'test_ll': round(ll, 6),
            'base_ll': round(bll, 6),
            'gain_bps': round((bll - ll) * 1e4, 2),
            'n_events': int(n_tot.sum()),
        }
    return out


# Game-grouped 3-fold CV optimal lambdas from 2023-24..2026-27 (4,206 games, 224,481 stints, decay=0.75)
DEFAULT_CV_LAMS = {
    'softmax': (
        [150.0, 45.0, 45.0, 150.0, 45.0, 150.0, 150.0],    # off: rim, smid, lmid, c3, ab3, ft_trip, tov
        [150.0, 150.0, 150.0, 150.0, 150.0, 150.0, 150.0],  # def: rim, smid, lmid, c3, ab3, ft_trip, tov
    ),
    'bin': {
        'rim_fg': (300.0, 300.0),
        'smid_fg': (300.0, 1000.0),
        'lmid_fg': (300.0, 300.0),
        'fg3': (1000.0, 3500.0),
        'orb': (30.0, 300.0),
    },
}


def main():
    ap = argparse.ArgumentParser(description='Build factorized 10-man NBA player impact ratings from hoopR PBP.')
    ap.add_argument('--seasons', type=int, nargs='+', default=[2024, 2025, 2026, 2027])
    ap.add_argument('--test', type=int, nargs='*', default=[], help='Held-out test seasons (evaluated out of sample)')
    ap.add_argument('--decay', type=float, default=0.75, help='Per-season recency weight decay (1.0 = equal weights)')
    ap.add_argument('--folds', type=int, default=3, help='Game-grouped CV folds for lambda tuning')
    ap.add_argument('--no-cv', action='store_true', help='Use CV-tuned DEFAULT_CV_LAMS instead of re-running CV grid search')
    ap.add_argument('--min-plays', type=int, default=1500, help='Qualification threshold for distribution summary')
    ap.add_argument('--force-parse', action='store_true')
    ap.add_argument('--out', help='Write JSON output (e.g. nba/data/granular_impact.json)')
    args = ap.parse_args()

    all_seasons = sorted(set(args.seasons) | set(args.test))
    parsed = {}
    pmeta = {}
    for s in all_seasons:
        print(f'Parsing season {s}...', file=sys.stderr, flush=True)
        d = parse_season(s, force=args.force_parse)
        parsed[s] = d
        pmeta.update(d['pmeta'])
        print(
            f"  season {s}: {d['games']} games ({d['date_min']}..{d['date_max']}), "
            f"{len(d['records']):,} stints, fga={d['diag'].get('fga',0):,}, "
            f"ft_trips={d['diag'].get('ft_trips',0):,}, tov={d['diag'].get('tov',0):,}, "
            f"live_reb={d['diag'].get('live_reb',0):,}, skipped_non5={d['diag'].get('skipped_non5',0):,}",
            file=sys.stderr, flush=True,
        )

    fit_records = []
    max_fit_s = max(args.seasons)
    season_weights = {s: args.decay ** (max_fit_s - s) for s in args.seasons}
    for s in sorted(args.seasons):
        fit_records.extend(parsed[s]['records'])

    print(
        f'\nFitting on seasons {sorted(args.seasons)} (weights={season_weights}), '
        f'{len(fit_records):,} stints...',
        file=sys.stderr, flush=True,
    )
    fixed = DEFAULT_CV_LAMS if args.no_cv else None
    res = fit_all(fit_records, pmeta, season_weights=season_weights, k_folds=args.folds, fixed_lams=fixed)

    # Print CV results (if tuned)
    if res['cv']:
        print(f'\n=== Cross-Validation Tuning ({args.folds}-fold game-grouped) ===')
        sm_cv = res['cv']['softmax']
        print(f"softmax (7-cat) : gain={sm_cv['gain_bps']:+.2f} bps  (cv={sm_cv['cv_ll']:.5f} vs base={sm_cv['base_ll']:.5f})")
        for k in PLAY_CATS:
            ov = sm_cv['ovr'][k]
            print(f"  ovr {k:8s}  : lam_off={ov['lam_off']:>7.0f}  lam_def={ov['lam_def']:>7.0f}  gain={ov['gain_bps']:+.2f} bps")
        for k in BIN_FACTORS:
            bc = res['cv'][k]
            print(f"bin {k:10s}  : lam_off={bc['lam_off']:>7.0f}  lam_def={bc['lam_def']:>7.0f}  gain={bc['gain_bps']:+.2f} bps")
    else:
        res['cv'] = {
            'source': 'pre-tuned 3-fold game-grouped CV (2024-2027, decay=0.75)',
            'softmax': {'lam_off': DEFAULT_CV_LAMS['softmax'][0], 'lam_def': DEFAULT_CV_LAMS['softmax'][1]},
            **{k: {'lam_off': v[0], 'lam_def': v[1]} for k, v in DEFAULT_CV_LAMS['bin'].items()},
        }

    # Print defense summary table (matching @yim0e's format)
    def_sum = summarize_distribution(res['rows'], 'def', min_plays=args.min_plays)
    off_sum = summarize_distribution(res['rows'], 'off', min_plays=args.min_plays)
    lb = res['league_base']
    print(f"\n=== Defense Distribution (qualified n={def_sum['rim_fg']['n_players']}, min_plays={args.min_plays}) ===")
    print(f"{'Factor':16s} {'Base':>7s} {'SD':>6s} {'5th -> 95th':>18s} {'Min / Max':>18s}")
    for k in ['rim_fg', 'orb', 'rim_freq', 'ab3_freq', 'tov', 'smid_fg', 'lmid_fg', 'c3_freq', 'ft_trip_freq', 'fg3', 'ft_fg']:
        s = def_sum[k]
        print(
            f"{k:16s} {lb[k]:6.2f}% {s['sd']:5.2f}% "
            f"{s['p05']:+6.2f}% to {s['p95']:+6.2f}% "
            f"{s['min']:+6.2f}% / {s['max']:+6.2f}%"
        )

    # Top leaders sanity check
    qual = [r for r in res['rows'] if r['def_plays'] >= args.min_plays]
    print('\n=== Face Validity: Top 8 Rim Contest (Opp Rim FG%, lower = better) ===')
    for r in sorted(qual, key=lambda x: x['def']['rim_fg'])[:8]:
        print(f"  {r['name']:24s} ({r['team']:3s})  RimFG {r['def']['rim_fg']:+5.2f}%  RimFreq {r['def']['rim_freq']:+5.2f}%  AB3 {r['def']['ab3_freq']:+5.2f}%  ORB {r['def']['orb']:+5.2f}%  Def {r['impact']['def']:+5.2f}")

    print('\n=== Face Validity: Top 8 Rim Deterrence (Opp Rim Freq%, lower = better) ===')
    for r in sorted(qual, key=lambda x: x['def']['rim_freq'])[:8]:
        print(f"  {r['name']:24s} ({r['team']:3s})  RimFreq {r['def']['rim_freq']:+5.2f}%  RimFG {r['def']['rim_fg']:+5.2f}%  AB3 {r['def']['ab3_freq']:+5.2f}%  Def {r['impact']['def']:+5.2f}")

    print('\n=== Face Validity: Top 8 Defensive Glass (Opp ORB% Allowed, lower = better) ===')
    for r in sorted(qual, key=lambda x: x['def']['orb'])[:8]:
        print(f"  {r['name']:24s} ({r['team']:3s})  OppORB {r['def']['orb']:+5.2f}%  OffORB {r['off']['orb']:+5.2f}%  Def {r['impact']['def']:+5.2f}")

    print('\n=== Face Validity: Top 8 Forced Turnovers (Opp TOV%, higher = better) ===')
    for r in sorted(qual, key=lambda x: -x['def']['tov'])[:8]:
        print(f"  {r['name']:24s} ({r['team']:3s})  OppTOV {r['def']['tov']:+5.2f}%  Def {r['impact']['def']:+5.2f}")

    print('\n=== Face Validity: Top 8 Offensive Glass (Off ORB%, higher = better) ===')
    for r in sorted(qual, key=lambda x: -x['off']['orb'])[:8]:
        print(f"  {r['name']:24s} ({r['team']:3s})  OffORB {r['off']['orb']:+5.2f}%  OppORB {r['def']['orb']:+5.2f}%  Off {r['impact']['off']:+5.2f}  Net {r['impact']['net']:+5.2f}")

    print('\n=== Face Validity: Top 10 Net Structural Impact (pts/100) ===')
    for r in sorted(qual, key=lambda x: -x['impact']['net'])[:10]:
        print(f"  {r['name']:24s} ({r['team']:3s})  Net {r['impact']['net']:+5.2f}  (Off {r['impact']['off']:+5.2f}, Def {r['impact']['def']:+5.2f})  oGlass {r['impact']['o_glass']:+4.2f} dGlass {r['impact']['d_glass']:+4.2f}")

    # Holdout evaluation if --test given
    holdout = None
    if args.test:
        test_records = []
        for s in sorted(args.test):
            test_records.extend(parsed[s]['records'])
        holdout = evaluate_holdout(res, test_records)
        print(f'\n=== Held-Out Out-of-Sample Evaluation (test seasons {sorted(args.test)}) ===')
        for k, v in holdout.items():
            cnt = v.get('n_plays', v.get('n_events', 0))
            print(f"  {k:10s}: test_ll={v['test_ll']:.6f}  base_ll={v['base_ll']:.6f}  gain={v['gain_bps']:+.2f} bps  (n={cnt:,})")

    if args.out:
        os.makedirs(os.path.dirname(args.out) or '.', exist_ok=True)
        latest_season = max(args.seasons)
        through = parsed[latest_season]['date_max']
        # Active 30-team 5-man league baseline (unsupervised, zero-leakage) so opponent matchup deltas center around 0.0
        env_mean = None
        pp_path = os.path.join(HERE, '..', 'data', 'player_projections.json')
        if os.path.exists(pp_path):
            try:
                import granular_props as GP
                pp_doc = json.load(open(pp_path))
                by_id = {str(r['id']): r for r in res['rows']}
                envs = []
                for td in (pp_doc.get('teams') or {}).values():
                    mins = {int(pl['id']): float(pl.get('min0') or pl.get('last_mpg') or 0.0) for pl in td.get('players') or []}
                    e = GP.opp_env(by_id, mins)
                    if e:
                        envs.append(e)
                if len(envs) >= 20:
                    env_mean = {
                        'def': {k: round(sum(e['def'][k] for e in envs) / len(envs), 4) for k in GP.DEF_KEYS},
                        'off': {k: round(sum(e['off'][k] for e in envs) / len(envs), 4) for k in GP.OFF_KEYS},
                    }
            except Exception as exc:
                print(f'  warn: could not compute env_mean ({exc})', file=sys.stderr)
        payload = {
            'generated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'source': 'ESPN play-by-play via hoopR (free)',
            'seasons': sorted(args.seasons),
            'decay': args.decay,
            'through': through,
            'games': {str(s): parsed[s]['games'] for s in sorted(args.seasons)},
            'geometry': {'rim_ft': RIM_FT, 'smid_ft': SMID_FT, 'corner3_y_ft': 8.5},
            'league_base': lb,
            'env_mean': env_mean,
            'cv': res['cv'],
            'summary': {'def': def_sum, 'off': off_sum},
            'holdout': holdout,
            'players': sorted(res['rows'], key=lambda r: -r['impact']['net']),
        }
        with open(args.out, 'w') as fh:
            json.dump(payload, fh, separators=(',', ':'))
        print(f"\nWrote {args.out} ({os.path.getsize(args.out) // 1024:,} KB, {len(res['rows'])} players)", file=sys.stderr)


if __name__ == '__main__':
    main()

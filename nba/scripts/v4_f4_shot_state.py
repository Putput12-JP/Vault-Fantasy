#!/usr/bin/env python3
"""
Prop model V4, feature family F4 (play-by-play shot and game-state proxies).
docs/prop-model-v4-prereg.md fixes the definition; docs/prop-model-v4-f4.md documents it.

Every feature column is STATE BEFORE the game: decayed history of earlier games only. A game's own play-by-play and box stats never enter
its row. The state of a game is applied only once a later game's tip is at least GLOBAL_LAG (3 hours) after that game's tip, which is the same
rule v4_f2_lineups.py uses, so games in the same tip slot, and games still in progress, never see each other.

What is built (per player-game, keyed (game_id, team_id, player_id))
  (a) cleaned shot location and zone mix: share of the player's attempts at the rim, in the paint outside it, mid-range, corner three and
      above-break three. Coordinates equal to the feed sentinel (-214748340, anything below -1000) are dropped. Zone geometry is imported from
      build_diet_defense.zone (the incumbent's own definition).
  (b) assisted share of made shots, pull-up / driving / cutting / putback shares of attempts (shot-creation proxies from the type text),
      and the player's assist-location mix as a passer (athlete_id_2 on assisted makes).
  (c) transition and second-chance share of attempts. The feed has no fast-break or second-chance text tag (see the doc), so both are derived
      from event order, the same way build_diet_defense.py does it (5 s after a live-ball change; shot after an offensive rebound).
  (d) garbage-time exposure: share of the player's minutes in the 4th quarter with the score margin at least GT_MARGIN (20) when his stint began,
      reconstructed with v4_f2_lineups.parse_game. Tested only as an input to expected minutes (gt_dmin, gt_dgm).
  (e) opponent side, point in time: the opponent's decayed attempts allowed per 48 by zone, three, assist location, transition and second chance,
      against the league, plus shot pace. This is the point-in-time version of the live diet_defense.json snapshot.

  nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py parse [SEASON ...]
  nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py build [SEASON ...]       writes nba/raw/v4/f4/f4_<season>.csv
  nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py validate [SEASON ...]    pbp attempts vs box, coordinates, geometry
  nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py test                     unit checks, leak tests, same-tip test, coverage
  nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py eval --rows WALK.json --fit 2024 --test 2025                         sanity, fit window
  nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py eval --rows WALK.json --fit 2025 --test 2026 --confirm-look N         THE LOOK (logged)
Seasons are the hoopR year (2025 = 2024-25).
"""
import argparse, datetime as dt, json, math, os, pickle, sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nba_common as C
import build_minutes_model as MM
import build_diet_defense as DD          # zone(), kind(), assist_loc(), HOOP_Y, TRANS_SECS: the incumbent's own definitions (imported, not copied)
import v4_f2_lineups as F2               # parse_game, load_box_roster, PCOLS, walk helpers, ridge and clustered t (imported, not copied)

RAW = os.path.join(HERE, '..', 'raw', 'hoopr')
OUTDIR = os.path.join(HERE, '..', 'raw', 'v4', 'f4')
FIRST_SEASON, EMIT_FROM = 2022, 2023
STATS = F2.STATS
GLOBAL_LAG = F2.GLOBAL_LAG

# ---- fixed constants, documented in docs/prop-model-v4-f4.md. None was tuned on the 2024-25 fit season or on 2025-26. ----
LAM_P = 0.98          # per game the player plays (half life 34 games; the same as F2)
LAM_T = 0.97          # per game the team plays, for the opponent-allowed state (half life 23 games)
K_FGA = 100.0         # pseudo-attempts: a player's shares are shrunk toward the league share (half of the incumbent's 200-attempt thin flag)
K_AST = 25.0          # pseudo-assists / made shots (about half of the incumbent's 40-assist thin flag)
K_TG = 8.0            # pseudo-games: a team's allowed rates are shrunk toward the league rate
K_GAMES = 6.0         # pseudo-games for the garbage-game minutes split (the same as F2)
K_BIN = 20.0          # pseudo-games for the spread-bin garbage frequency (the same as F2)
MIN_M = 60.0          # decayed minutes before a player has any feature (the same as F2)
GT_MARGIN = 20        # garbage time: 4th quarter, margin at least 20 when the stint began
GT_FLAG_MIN = 1.0     # a game "had garbage time" if a team had at least this many team-minutes at margin >= GT_MARGIN in the 4th
IDX_CLIP = 0.30       # an opponent index is clipped to +-30% (the incumbent clips its multiplier to 0.7 to 1.3)
SENTINEL = -1000.0    # any coordinate below this is the feed's "no coordinate" value (-214748340)

# player-game vector (parse) and its extension (state)
P_G, P_M, P_Q4, P_GM, P_FGA, P_FGM, P_AFGM, P_3PA, P_VAL = range(9)
P_Z, P_K, P_TR, P_SC, P_AST, P_AL = 9, 14, 18, 19, 20, 21
NP = 26
S_SG, S_NG, S_SN, S_NN, S_PG, S_NP = 26, 27, 28, 29, 30, 31
NPS = 32
# team defense vector (what the team's defense ALLOWED, per 48): FGA, 3PA, valid-coordinate attempts, zones(5), transition, second chance,
# assist loc (5), FGM, assisted FGM, kinds(4). Team state: [W, D(21), O] with O = own FGA per 48.
D_FGA, D_3PA, D_VAL, D_Z, D_TR, D_SC, D_AL, D_FGM, D_AFGM, D_K = 0, 1, 2, 3, 8, 9, 10, 15, 16, 17
TD = 21
ZN = ['ra', 'paint', 'mid', 'c3', 'ab3']
ZI = {z: i for i, z in enumerate(ZN)}
AN = ['rim', 'smid', 'lmid', 'c3', 'arc3']
AI = {z: i for i, z in enumerate(AN)}
KN = ['pullup', 'driving', 'cut', 'putback']
KI = {z: i for i, z in enumerate(KN)}

PCOLS = list(F2.PCOLS) + ['coordinate_x_raw', 'coordinate_y_raw', 'end_game_seconds_remaining']


def _tf(x):
    return x in (True, 'true', 'True')


# ============================================================================ parsing
def _is_three(text, made, sval, x, y, ok_xy):
    """Three-point attempt. points_attempted exists only from 2025 on, so one text-and-geometry rule is used for every season: the text says
    'three point' or the make was worth 3; a miss whose text names neither a three nor a two is a three if it is beyond the corner line
    (|x-25| >= 22 ft and inside 8.5 ft of the baseline end) or at least 23.8 ft from the hoop (twos end at 23.4 ft; see docs)."""
    if 'three point' in text:
        return True
    if made:
        return sval == 3
    if 'two point' in text or not ok_xy:
        return False
    ym = y if y <= DD.HOOP_Y / 2 else DD.HOOP_Y - y
    dx = abs(x - 25.0)
    return (dx >= 22.0 and ym <= 8.5) or math.hypot(dx, ym) >= 23.8


def _blank_pv():
    return np.zeros(NP)


def _packet(roster, rows_f2, rows_shot, maxp, diag):
    """One game -> packet. rows_f2: play-by-play tuples as v4_f2_lineups.parse_season builds them. rows_shot: (typ, text, a1, a2, tid, per, scoring, sval,
    shoot, x, y, now) in the same order. Returns {'tids', 'abbr', 'w', 'teams': {tid: {'pl': {aid: vec}, 'D': vec, 'O': float}}, 'gtf', 'gt_min'}."""
    tids = sorted({v[0] for v in roster.values()})
    abbr = {v[0]: v[1] for v in roster.values()}
    tot = 48 + 5 * max(0, maxp - 4)
    w = 48.0 / tot
    # ---- garbage time minutes, through the F2 lineup reconstruction (period 4 scores only; everything else margin 0) ----
    mod = []
    last3 = max((n for n, r in enumerate(rows_f2) if r[5] == 3), default=-1)
    nan = float('nan')
    for n, r in enumerate(rows_f2):
        if r[5] == 4 or n == last3:
            mod.append(r)
        else:
            mod.append(r[:10] + (nan, nan, r[12]))
    old = (F2.CLOSE_MARGIN, F2.BLOW_MARGIN)
    F2.CLOSE_MARGIN, F2.BLOW_MARGIN = GT_MARGIN - 1, GT_MARGIN
    try:
        res = F2.parse_game(mod, roster)
    finally:
        F2.CLOSE_MARGIN, F2.BLOW_MARGIN = old
    teams = {t: {'pl': {}, 'D': np.zeros(TD), 'O': 0.0} for t in tids}
    gtm = {}
    for tid, t in res.items():
        s = 0.0
        for a, q in t['players'].items():
            if q['m'] > 0:
                v = _blank_pv()
                v[P_G], v[P_M], v[P_Q4], v[P_GM] = 1.0, q['m'], q['pm'][3], q['mc'][2]
                teams[tid]['pl'][a] = v
                s += q['mc'][2]
        gtm[tid] = s / 5.0
    # ---- shots, possessions ----
    poss = start = pk = None
    for (typ, text, a1, a2, tm, per, scoring, sval, shoot, x, y, now) in rows_shot:
        othr = None
        if tm in tids:
            othr = tids[1] if tm == tids[0] else tids[0]
        is_fga = (shoot and a1 is not None and not typ.startswith('Free Throw') and 'Heave' not in typ
                  and ('makes' in text or 'misses' in text or 'blocks' in text))
        tr = sc = False
        if is_fga and now is not None:
            tr = pk == 'live' and poss == tm and start - now <= DD.TRANS_SECS
            sc = pk == 'second' and poss == tm
        if is_fga:
            if now is not None:
                if scoring:
                    poss, start, pk = othr, now, 'inbound'
                else:
                    pk = 'shot'
        elif now is not None and tm is not None:
            if typ == 'Defensive Rebound':
                poss, start, pk = tm, now, 'live'
            elif typ == 'Offensive Rebound':
                poss, start, pk = tm, now, 'second'
            elif 'steals' in text:
                poss, start, pk = othr, now, 'live'
            elif 'Turnover' in typ:
                poss, start, pk = othr, now, 'inbound'
        if not is_fga:
            continue
        if a1 not in roster:
            diag['shooter_not_in_roster'] += 1
            continue
        stid = roster[a1][0]
        otid = tids[1] if stid == tids[0] else tids[0]
        made = bool(scoring)
        ok_xy = x == x and y == y and x > SENTINEL and y > SENTINEL
        three = _is_three(text, made, sval, x, y, ok_xy)
        diag['att'] += 1
        if three:
            diag['att3'] += 1
        zi = -1
        if ok_xy:
            z, d = DD.zone(x, y, three)
            zi = ZI[z]
            diag['dist3' if three else 'dist2'].append(d)
        else:
            diag['no_xy'] += 1
        kt = DD.kind(typ)
        ki = KI.get(kt, -1) if kt else -1
        astr = a2 if (made and a2 is not None and ' assists)' in text and a2 in roster and roster[a2][0] == stid) else None
        al = -1
        if astr is not None and ok_xy:
            al = AI[DD.assist_loc(z, d)]
        pv = teams[stid]['pl'].get(a1)
        D = teams[otid]['D']
        if pv is not None:
            pv[P_FGA] += 1
            pv[P_FGM] += made
            pv[P_AFGM] += astr is not None
            pv[P_3PA] += three
            if zi >= 0:
                pv[P_VAL] += 1
                pv[P_Z + zi] += 1
            if ki >= 0:
                pv[P_K + ki] += 1
            pv[P_TR] += tr
            pv[P_SC] += sc
        else:
            diag['shooter_not_dressed_parse'] += 1
        if astr is not None:
            pa = teams[stid]['pl'].get(astr)
            if pa is not None and al >= 0:
                pa[P_AST] += 1
                pa[P_AL + al] += 1
        D[D_FGA] += w
        D[D_3PA] += w * three
        if zi >= 0:
            D[D_VAL] += w
            D[D_Z + zi] += w
        D[D_TR] += w * tr
        D[D_SC] += w * sc
        if al >= 0:
            D[D_AL + al] += w
        D[D_FGM] += w * made
        D[D_AFGM] += w * (astr is not None)
        if ki >= 0:
            D[D_K + ki] += w
        teams[stid]['O'] += w
    gt = max(gtm.values()) if gtm else 0.0
    return {'tids': tids, 'abbr': abbr, 'w': w, 'teams': teams, 'gtf': 1.0 if gt >= GT_FLAG_MIN else 0.0, 'gt_min': gt}


def parse_season(season, force=False):
    """-> {'games': {game_id: packet}, 'diag': {...}} cached in nba/raw/v4/f4/parsed_<season>.pkl"""
    path = os.path.join(OUTDIR, f'parsed_{season}.pkl')
    if not os.path.exists(os.path.join(RAW, f'pbp_{season}.csv')):
        return {'games': {}, 'diag': {}}
    if os.path.exists(path) and not force:
        return pickle.load(open(path, 'rb'))
    os.makedirs(OUTDIR, exist_ok=True)
    roster = F2.load_box_roster(season)
    d = pd.read_csv(os.path.join(RAW, f'pbp_{season}.csv'), usecols=sorted(set(PCOLS)), low_memory=False)
    d = d[d.game_id.notna()]
    col = {c: d[c].tolist() for c in PCOLS}
    games, cur, bf, bs, maxp = {}, None, [], [], 0
    diag = defaultdict(int)
    diag['dist3'], diag['dist2'] = [], []
    nrows = len(d)

    def flush(gid):
        if gid in roster and bf:
            games[gid] = _packet(roster[gid], bf, bs, maxp, diag)

    for n in range(nrows):
        gid = int(col['game_id'][n])
        if gid != cur:
            if cur is not None:
                flush(cur)
            cur, bf, bs, maxp = gid, [], [], 0
        typ = col['type_text'][n]
        typ = typ if isinstance(typ, str) else ''
        txt = col['text'][n]
        txt = txt if isinstance(txt, str) else ''
        a1, a2, a3, tid, per = (F2._i(col[k][n]) for k in ('athlete_id_1', 'athlete_id_2', 'athlete_id_3', 'team_id', 'period_number'))
        sv = col['score_value'][n]
        sval = sv if sv == sv else 0
        scoring = _tf(col['scoring_play'][n])
        shoot = _tf(col['shooting_play'][n])
        bf.append((typ, a1, a2, a3, tid, per, col['start_quarter_seconds_remaining'][n], scoring, sval, shoot, col['home_score'][n], col['away_score'][n], txt))
        if per is not None:
            maxp = max(maxp, per)
        now = col['end_game_seconds_remaining'][n]
        bs.append((typ, txt, a1, a2, tid, per, scoring, int(sval), shoot, col['coordinate_x_raw'][n], col['coordinate_y_raw'][n], now if now == now else None))
    if cur is not None:
        flush(cur)
    dd = dict(diag)
    for k in ('dist3', 'dist2'):
        a = np.array(dd[k]) if dd.get(k) else np.array([np.nan])
        dd[k] = {'n': int(len(dd[k])), 'p1': float(np.nanpercentile(a, 1)), 'p50': float(np.nanpercentile(a, 50)), 'p99': float(np.nanpercentile(a, 99)),
                 'min': float(np.nanmin(a)), 'max': float(np.nanmax(a))}
    out = {'games': games, 'diag': dd}
    pickle.dump(out, open(path, 'wb'), protocol=4)
    return out


# ============================================================================ state
class Team:
    __slots__ = ('v', 'n')

    def __init__(self):
        self.v = np.zeros(TD + 2)        # [W, D(21), O]
        self.n = 0


class State:
    def __init__(self):
        self.pl = {}
        self.tm = {}
        self.bins = defaultdict(lambda: [0.0, 0.0])
        self.tot = [0.0, 0.0]
        self._lg = None

    def p_gt(self, spread):
        if spread is None or self.tot[1] < 200:
            return None
        b = self.bins[min(20, int(round(abs(spread))))]
        base = self.tot[0] / self.tot[1]
        return (b[0] + K_BIN * base) / (b[1] + K_BIN)

    def league(self):
        """League per-48 allowed vector and own-FGA rate, from the team states as they are NOW (a function of applied games only)."""
        if self._lg is None:
            W = 0.0
            S = np.zeros(TD + 1)
            for a in sorted(self.tm):
                v = self.tm[a].v
                W += v[0]
                S += v[1:]
            self._lg = None if W <= 0 else (S / W)
        return self._lg

    def update_game(self, pk, flag, pg_seen):
        self._lg = None
        for tid in pk['tids']:
            t = pk['teams'][tid]
            ab = pk['abbr'][tid]
            T = self.tm.get(ab)
            if T is None:
                T = self.tm[ab] = Team()
            T.v *= LAM_T
            T.v[0] += 1.0
            T.v[1:1 + TD] += t['D']
            T.v[1 + TD] += t['O']
            for aid in sorted(t['pl']):
                pv = t['pl'][aid]
                s = self.pl.get(aid)
                if s is None:
                    s = self.pl[aid] = np.zeros(NPS)
                s *= LAM_P
                s[:NP] += pv
                m = pv[P_M]
                if flag:
                    s[S_SG] += m
                    s[S_NG] += 1.0
                else:
                    s[S_SN] += m
                    s[S_NN] += 1.0
                if pg_seen is not None:
                    s[S_PG] += pg_seen
                    s[S_NP] += 1.0

    def features(self, aid, own, opp, pgt, spread):
        z = {'n_prior': 0.0, 'm_hist': 0.0, 'fga_hist': 0.0, 'xy_share': float('nan')}
        for k in ('sh_ra', 'sh_paint', 'sh_mid', 'sh_c3', 'sh_ab3', 'three_share', 'c3_of_3', 'assisted_share', 'pullup_share', 'driving_share',
                  'cut_share', 'putback_share', 'trans_share', 'second_share', 'ast_rim_share', 'gt_share', 'q4_share', 'pg_avg'):
            z[k] = float('nan')
        z.update(pg_tonight=float('nan') if pgt is None else pgt, gt_dmin=0.0, gt_dgm=0.0, opp_g=0.0, opp_fga_idx=0.0, opp_3pa_idx=0.0, opp_trans_idx=0.0,
                 opp_second_idx=0.0, pace_idx=0.0, zone_idx=0.0, three_idx=0.0, ast_idx=0.0)
        for k in ZN:
            z['opp_z_' + k] = 0.0
        for k in AN:
            z['opp_al_' + k] = 0.0
        LG = self.league()
        # ---------------- opponent side (e) ----------------
        T = self.tm.get(opp)
        O = self.tm.get(own)
        idx = None
        if LG is not None and T is not None:
            W = T.v[0]
            r = (T.v[1:1 + TD] + K_TG * LG[:TD]) / (W + K_TG)
            lg = LG[:TD]
            with np.errstate(divide='ignore', invalid='ignore'):
                idx = np.where(lg > 0, r / lg - 1.0, 0.0)
            idx = np.clip(idx, -IDX_CLIP, IDX_CLIP)
            z['opp_g'] = float(W)
            z['opp_fga_idx'], z['opp_3pa_idx'] = float(idx[D_FGA]), float(idx[D_3PA])
            z['opp_trans_idx'], z['opp_second_idx'] = float(idx[D_TR]), float(idx[D_SC])
            for i, k in enumerate(ZN):
                z['opp_z_' + k] = float(idx[D_Z + i])
            for i, k in enumerate(AN):
                z['opp_al_' + k] = float(idx[D_AL + i])
            if O is not None and LG[TD] > 0:
                own_rate = (O.v[1 + TD] + K_TG * LG[TD]) / (O.v[0] + K_TG)
                z['pace_idx'] = float(np.clip(0.5 * ((own_rate / LG[TD] - 1.0) + idx[D_FGA]), -IDX_CLIP, IDX_CLIP))
            else:
                z['pace_idx'] = 0.5 * z['opp_fga_idx']
        # ---------------- player side (a, b, c, d) ----------------
        p = self.pl.get(aid)
        if p is None:
            return z
        z['n_prior'] = float(p[P_G])
        z['m_hist'] = float(p[P_M] / p[P_G]) if p[P_G] > 0 else 0.0
        z['fga_hist'] = float(p[P_FGA])
        if p[P_M] < MIN_M or LG is None:
            return z
        fga, val = p[P_FGA], p[P_VAL]
        z['xy_share'] = float(val / fga) if fga > 0 else float('nan')
        lgz = LG[D_Z:D_Z + 5] / LG[D_VAL]
        sz = (p[P_Z:P_Z + 5] + K_FGA * lgz) / (val + K_FGA)
        for i, k in enumerate(ZN):
            z['sh_' + k] = float(sz[i])
        z['three_share'] = float((p[P_3PA] + K_FGA * LG[D_3PA] / LG[D_FGA]) / (fga + K_FGA))
        c3, ab3 = p[P_Z + ZI['c3']], p[P_Z + ZI['ab3']]
        lg_c3 = LG[D_Z + ZI['c3']] / (LG[D_Z + ZI['c3']] + LG[D_Z + ZI['ab3']])
        c3of3 = (c3 + K_FGA * lg_c3 * 0.3) / (c3 + ab3 + K_FGA * 0.3)        # 30 pseudo-threes: threes are about 30% of attempts
        z['c3_of_3'] = float(c3of3)
        z['assisted_share'] = float((p[P_AFGM] + K_AST * LG[D_AFGM] / LG[D_FGM]) / (p[P_FGM] + K_AST))
        for i, k in enumerate(KN):
            z[k + '_share'] = float((p[P_K + i] + K_FGA * LG[D_K + i] / LG[D_FGA]) / (fga + K_FGA))
        z['trans_share'] = float((p[P_TR] + K_FGA * LG[D_TR] / LG[D_FGA]) / (fga + K_FGA))
        z['second_share'] = float((p[P_SC] + K_FGA * LG[D_SC] / LG[D_FGA]) / (fga + K_FGA))
        lga = LG[D_AL:D_AL + 5] / LG[D_AL:D_AL + 5].sum()
        sa = (p[P_AL:P_AL + 5] + K_AST * lga) / (p[P_AL:P_AL + 5].sum() + K_AST)
        z['ast_rim_share'] = float(sa[AI['rim']])
        z['gt_share'] = float(p[P_GM] / p[P_M])
        z['q4_share'] = float(p[P_Q4] / p[P_M])
        # (d) garbage time as a minutes input
        if pgt is not None and p[S_NP] > 0:
            pg_avg = p[S_PG] / p[S_NP]
            z['pg_avg'] = float(pg_avg)
            if p[S_NG] + p[S_NN] > 0:
                mall = (p[S_SG] + p[S_SN]) / (p[S_NG] + p[S_NN])
                mg = (p[S_SG] + K_GAMES * mall) / (p[S_NG] + K_GAMES)
                mn = (p[S_SN] + K_GAMES * mall) / (p[S_NN] + K_GAMES)
                z['gt_dmin'] = float((pgt - pg_avg) * (mg - mn))
                gm_if = p[P_GM] / (p[S_NG] + K_GAMES)
                z['gt_dgm'] = float((pgt - pg_avg) * gm_if)
        # (e) player-specific opponent indices
        if idx is not None:
            z['zone_idx'] = float(np.clip(sum(sz[i] * idx[D_Z + i] for i in range(5)), -IDX_CLIP, IDX_CLIP))
            z['three_idx'] = float(np.clip(c3of3 * idx[D_Z + ZI['c3']] + (1 - c3of3) * idx[D_Z + ZI['ab3']], -IDX_CLIP, IDX_CLIP))
            z['ast_idx'] = float(np.clip(sum(sa[i] * idx[D_AL + i] for i in range(5)), -IDX_CLIP, IDX_CLIP))
        return z


# ============================================================================ the walk
def load_inputs(seasons):
    box = C.player_games(seasons)
    parsed = {}
    diag = {}
    for s in seasons:
        r = parse_season(s)
        parsed.update(r['games'])
        diag[s] = r['diag']
    games = C.games(seasons)
    lines = C.closing_lines()
    return {'box': box, 'parsed': parsed, 'games': games, 'lines': lines, 'margins': MM.expected_margins(box), 'diag': diag}


def _apply_pending(st, pending, now_tip):
    """Apply every queued game whose tip is at least GLOBAL_LAG before now_tip, in (tip, game_id) order (the F2 rule)."""
    ready = [x for x in pending if x[0] + GLOBAL_LAG <= now_tip]
    if not ready:
        return
    pending[:] = [x for x in pending if x[0] + GLOBAL_LAG > now_tip]
    for tip, g, pk, spread, pg_seen in sorted(ready, key=lambda x: (x[0], x[1]['game_id'])):
        flag = pk['gtf'] > 0
        st.update_game(pk, flag, pg_seen)
        if spread is not None:
            b = st.bins[min(20, int(round(abs(spread))))]
            b[1] += 1.0
            b[0] += 1.0 if flag else 0.0
            st.tot[1] += 1.0
            st.tot[0] += 1.0 if flag else 0.0


_TID = {}


def _tid_from_box(I, team):
    if not _TID:
        for g, v in I['parsed'].items():
            for tid in v['tids']:
                _TID[v['abbr'][tid]] = tid
    return _TID.get(team)


def walk(I, emit_seasons, upto=None):
    """Game by game in the incumbent's order. Row for game g from state before g; then the state learns g (queued, GLOBAL_LAG rule)."""
    box, parsed, lines = I['box'], I['parsed'], I['lines']
    st = State()
    rows, pending = [], []
    for g in I['games']:
        if upto is not None and (g['tip'], g['game_id']) > upto:
            break
        _apply_pending(st, pending, g['tip'])
        brs = box.get(g['game_id'], [])
        if not brs:
            continue
        pk = parsed.get(g['game_id'])
        ln = lines.get(g['game_id']) or {}
        spread = ln.get('spread_close') if ln.get('spread_close') is not None else I['margins'].get(g['game_id'])
        pgt = st.p_gt(spread)
        if g['season'] in emit_seasons and g['season'] >= EMIT_FROM:
            for team, opp in ((g['home'], g['away']), (g['away'], g['home'])):
                tid = None
                if pk:
                    tid = next((t for t in pk['tids'] if pk['abbr'][t] == team), None)
                if tid is None:
                    tid = _tid_from_box(I, team)
                for r in brs:
                    if r['team'] != team or not r['played']:
                        continue
                    z = st.features(r['athlete_id'], team, opp, pgt, spread)
                    z.update(game_id=g['game_id'], team_id=tid, player_id=r['athlete_id'], season=g['season'], team=team, opp=opp,
                             tip=g['tip'].strftime('%Y-%m-%dT%H:%MZ'), spread_abs=abs(spread) if spread is not None else float('nan'))
                    rows.append(z)
        if pk:
            pending.append((g['tip'], g, pk, spread, pgt))
    return rows


def build(season, _inputs=None):
    """DataFrame keyed (game_id, team_id, player_id): one row per player-game in the box that played, features from state before it."""
    I = _inputs or load_inputs(list(range(FIRST_SEASON, season + 1)))
    df = pd.DataFrame(walk(I, {season}))
    return df.sort_values(['game_id', 'team_id', 'player_id']).reset_index(drop=True)


def build_many(seasons):
    I = load_inputs(list(range(FIRST_SEASON, max(seasons) + 1)))
    df = pd.DataFrame(walk(I, set(seasons)))
    return {s: df[df.season == s].sort_values(['game_id', 'team_id', 'player_id']).reset_index(drop=True) for s in seasons}, I


# ============================================================================ validation (parse level, no model numbers)
def validate(seasons):
    out = {}
    for s in seasons:
        R = parse_season(s)
        box = C.player_games([s])
        n = ok_fga = ok_fgm = ok_3pa = 0
        tot_p = tot_b = 0.0
        gm = []
        for gid, pk in R['games'].items():
            rows = {r['athlete_id']: r for r in box.get(gid, []) if r['played']}
            for tid in pk['tids']:
                for aid, v in pk['teams'][tid]['pl'].items():
                    b = rows.get(aid)
                    if b is None:
                        continue
                    n += 1
                    ok_fga += v[P_FGA] == b['field_goals_attempted']
                    ok_fgm += v[P_FGM] == b['field_goals_made']
                    ok_3pa += v[P_3PA] == b['three_point_field_goals_attempted']
                    tot_p += v[P_FGA]
                    tot_b += b['field_goals_attempted']
            gm.append(pk['gt_min'])
        d = R['diag']
        out[s] = {'games': len(R['games']), 'player_games': n, 'fga_exact': ok_fga / n, 'fgm_exact': ok_fgm / n, '3pa_exact': ok_3pa / n,
                  'fga_total_pbp_over_box': tot_p / tot_b, 'attempts': d.get('att'), 'no_xy_share': d.get('no_xy', 0) / d.get('att', 1),
                  'three_share_of_att': d.get('att3', 0) / d.get('att', 1), 'dist2': d.get('dist2'), 'dist3': d.get('dist3'),
                  'games_with_garbage_flag': float(np.mean(np.array(gm) >= GT_FLAG_MIN)), 'mean_gt_team_minutes': float(np.mean(gm)),
                  'shooter_not_in_roster': d.get('shooter_not_in_roster', 0), 'shooter_not_dressed_parse': d.get('shooter_not_dressed_parse', 0)}
    return out


def validate_flag_agreement(season):
    """Where the feed carries points_attempted (2025 on), does the text-and-geometry three rule agree with it (heave rows excluded, as in the build)?
    Also: how many rows carry the coordinate sentinel, overall and on shot rows."""
    d = pd.read_csv(os.path.join(RAW, f'pbp_{season}.csv'), usecols=['shooting_play', 'type_text', 'text', 'points_attempted', 'scoring_play', 'score_value',
                                                                         'athlete_id_1', 'coordinate_x_raw', 'coordinate_y_raw'], low_memory=False)
    sent_all = float(((d.coordinate_x_raw < SENTINEL) | (d.coordinate_y_raw < SENTINEL)).mean())
    d = d[(d.shooting_play == True) & d.points_attempted.isin([2, 3]) & ~d.type_text.fillna('').str.contains('Heave')]
    xy = (d.coordinate_x_raw > SENTINEL) & (d.coordinate_y_raw > SENTINEL)
    t3 = [_is_three(t if isinstance(t, str) else '', bool(sc), int(sv) if sv == sv else 0, x, y, bool(k))
          for t, sc, sv, x, y, k in zip(d.text, d.scoring_play, d.score_value, d.coordinate_x_raw, d.coordinate_y_raw, xy)]
    agree = float((np.array(t3) == (d.points_attempted.to_numpy() == 3)).mean())
    return {'rows': int(len(d)), 'three_rule_equals_points_attempted': agree, 'sentinel_share_of_all_rows': sent_all, 'sentinel_share_of_shot_rows': float((~xy).mean()),
            'y_raw_min': float(d.coordinate_y_raw[xy].min()), 'y_raw_p99': float(d.coordinate_y_raw[xy].quantile(0.99)), 'y_raw_max': float(d.coordinate_y_raw[xy].max())}


# ============================================================================ tests
def unit_checks():
    # zone geometry, as the incumbent defines it
    assert DD.zone(25.0, 1.0, False)[0] == 'ra' and DD.zone(25.0, 8.0, False)[0] == 'paint' and DD.zone(5.0, 20.0, False)[0] == 'mid'
    assert DD.zone(2.0, 3.0, True)[0] == 'c3' and DD.zone(25.0, 24.0, True)[0] == 'ab3'
    assert DD.zone(25.0, 60.0, False)[0] == DD.zone(25.0, 83.5 - 60.0, False)[0]            # far-end mirror
    # a hand-made game: 2 teams, one period; check shots, assists, second chance, transition, sentinel
    roster = {}
    for a in (11, 12, 13, 14, 15):
        roster[a] = (1, 'AAA', f'A{a}', True, None, False, (0, 0, 0, 0))
    for a in (21, 22, 23, 24, 25):
        roster[a] = (2, 'BBB', f'B{a}', True, None, False, (0, 0, 0, 0))
    NAN = float('nan')
    fb, sb = [], []

    def ev(typ, text, a1, a2, tid, now, scoring=False, sval=0, shoot=False, x=NAN, y=NAN, per=1):
        fb.append((typ, a1, a2, None, tid, per, float(now), scoring, sval, shoot, 0.0, 0.0, text))
        sb.append((typ, text, a1, a2, tid, per, scoring, sval, shoot, x, y, 2880.0 - (720 - now) if per == 1 else 0.0))

    ev('Jump Shot', 'A11 makes 25-foot three point jumper (A12 assists)', 11, 12, 1, 700, True, 3, True, 3.0, 5.0)          # corner three, assisted
    ev('Layup Shot', 'B21 misses layup', 21, None, 2, 690, False, 0, True, 25.0, 1.0)                                        # rim, B ball
    ev('Offensive Rebound', 'B22 offensive rebound', 22, None, 2, 688)
    ev('Layup Shot Putback', 'B22 makes layup', 22, None, 2, 686, True, 2, True, 25.0, 0.0)                                  # second chance, rim
    ev('Defensive Rebound', 'A13 defensive rebound', 13, None, 1, 660)
    ev('Pullup Jump Shot', 'A13 misses 18-foot pullup jump shot', 13, None, 1, 657, False, 0, True, -214748340.0, -214748365.0)  # sentinel coordinate, transition
    ev('Free Throw - 1 of 1', 'A14 makes free throw 1 of 1', 14, None, 1, 100, True, 1, True, 25.0, 13.75)
    ev('End Period', '', None, None, None, 0)
    pk = _packet(roster, fb, sb, 4, _D())
    A, B = pk['teams'][1], pk['teams'][2]
    w = pk['w']
    assert abs(w - 1.0) < 1e-9
    # attempts: A made 1 three (corner, assisted), 1 pullup miss with no coordinate; B 2 attempts (one second chance), free throw not an attempt
    assert A['D'][D_FGA] == 2 and A['D'][D_3PA] == 0 and B['D'][D_3PA] == 1
    assert A['O'] == 2 and B['O'] == 2, (A['O'], B['O'])
    assert B['D'][D_Z + ZI['c3']] == 1 and B['D'][D_AFGM] == 1 and B['D'][D_AL + AI['c3']] == 1, B['D']       # B allowed the corner three
    assert B['D'][D_FGA] == 2 and B['D'][D_VAL] == 1, B['D']                                                  # B allowed A two attempts, one has no coordinate
    assert A['D'][D_SC] == 1 and A['D'][D_Z + ZI['ra']] == 2, A['D']                                          # A allowed a second chance rim make and the first rim miss
    assert A['D'][D_TR] == 0 and B['D'][D_TR] == 1, (A['D'][D_TR], B['D'][D_TR])                              # A pullup 3 s after the rebound: transition
    print('unit checks: parse OK')
    # lazy vs direct decay, shrinkage endpoints
    st = State()
    st.update_game(pk, False, None)
    assert st.tm['AAA'].v[0] == 1.0 and st.tm['BBB'].v[0] == 1.0
    st.update_game(pk, True, 0.1)
    assert abs(st.tm['AAA'].v[0] - (LAM_T + 1.0)) < 1e-12
    z = st.features(999, 'AAA', 'BBB', None, None)             # unknown player: zeros / NaN, but opponent side present
    assert z['n_prior'] == 0 and math.isnan(z['sh_ra'])
    # a team that allows exactly the league rate has index zero
    st2 = State()
    st2.update_game(pk, False, None)
    st2.tm['AAA'].v = st2.tm['BBB'].v.copy()
    st2._lg = None
    z = st2.features(999, 'AAA', 'BBB', None, None)
    assert z['opp_fga_idx'] == 0.0 and z['pace_idx'] == 0.0, z
    # an opponent allowing three times the other two has a positive index, never above IDX_CLIP
    st3 = State()
    st3.update_game(pk, False, None)
    st3.tm['CCC'] = Team()
    st3.tm['CCC'].v = st3.tm['AAA'].v.copy()
    st3.tm['BBB'].v[1:1 + TD] *= 3.0
    st3._lg = None
    z = st3.features(999, 'AAA', 'BBB', None, None)
    assert 0 < z['opp_fga_idx'] <= IDX_CLIP, z['opp_fga_idx']
    print('unit checks: state OK')


def _D():
    d = defaultdict(int)
    d['dist3'], d['dist2'] = [], []
    return d


def _frame_equal(a, b, cols):
    return F2._frame_equal(a, b, cols)


def _feature_cols(df):
    skip = {'game_id', 'team_id', 'player_id', 'season', 'team', 'opp', 'tip'}
    return [c for c in df.columns if c not in skip]


def _scramble(I, from_key):
    """Inputs in which every game at or after from_key=(tip, game_id) has its play-by-play packet and box STATS replaced by noise. Who dressed
    (played flags) is kept: it only decides which rows are emitted."""
    rng = np.random.default_rng(7)
    late = {g['game_id'] for g in I['games'] if (g['tip'], g['game_id']) >= from_key}
    box, parsed = {}, {}
    for gid, rows in I['box'].items():
        if gid in late:
            new = []
            for r in rows:
                r2 = dict(r)
                for c in C.STAT_COLS:
                    if c != 'minutes':
                        r2[c] = float(rng.integers(0, 40))
                if r2['played']:
                    r2['minutes'] = float(rng.integers(1, 48))
                new.append(r2)
            box[gid] = new
        else:
            box[gid] = rows
    for gid, v in I['parsed'].items():
        if gid in late:
            teams = {}
            for tid, t in v['teams'].items():
                teams[tid] = {'pl': {a: rng.uniform(0, 30, NP) for a in t['pl']}, 'D': rng.uniform(0, 30, TD), 'O': float(rng.uniform(60, 100))}
            parsed[gid] = {**v, 'teams': teams, 'gtf': float(rng.integers(0, 2)), 'gt_min': float(rng.uniform(0, 10))}
        else:
            parsed[gid] = v
    return {**I, 'box': box, 'parsed': parsed}


def leak_test(seasons=(2024, 2025, 2026), fracs=(0.35, 0.8)):
    """For several cut games c: (1) rows of every game up to c are IDENTICAL when all later games are removed from the inputs;
    (2) identical when c's own play-by-play and box stats, and everything after, are replaced by noise. Asserts."""
    top = max(seasons)
    I = load_inputs(list(range(FIRST_SEASON, top + 1)))
    out = []
    for s in seasons:
        base = pd.DataFrame(walk(I, {s}))
        gids = [g for g in I['games'] if g['season'] == s and g['game_id'] in set(base.game_id)]
        for fr in fracs:
            c = gids[int(len(gids) * fr)]
            cut = (c['tip'], c['game_id'])
            early_ids = {g['game_id'] for g in I['games'] if (g['tip'], g['game_id']) <= cut}
            I1 = {**I, 'games': [g for g in I['games'] if g['game_id'] in early_ids],
                  'box': {k: v for k, v in I['box'].items() if k in early_ids}, 'parsed': {k: v for k, v in I['parsed'].items() if k in early_ids}}
            I1['margins'] = MM.expected_margins(I1['box'])
            tr = pd.DataFrame(walk(I1, {s}))
            ref = base[base.game_id.isin(early_ids)].reset_index(drop=True)
            cols = _feature_cols(ref)
            ok1 = _frame_equal(ref, tr.reset_index(drop=True), cols + ['game_id', 'player_id', 'team_id'])
            I2 = _scramble(I, cut)
            I2['margins'] = MM.expected_margins(I2['box'])
            sc = pd.DataFrame(walk(I2, {s}))
            sc = sc[sc.game_id.isin(early_ids)].reset_index(drop=True)
            ok2 = _frame_equal(ref, sc, cols + ['game_id', 'player_id', 'team_id'])
            line = f"season {s} cut game {c['game_id']} ({c['tip'].strftime('%Y-%m-%d')}, {len(ref):,} earlier rows): truncation identical={ok1}  own-game+later scrambled identical={ok2}"
            print(line, flush=True)
            out.append(line)
            assert ok1 and ok2, 'LEAK: ' + line
    print('leak test: OK')
    return out


def same_tip_test(gid=401810334, season=2026):
    """Make every OTHER game in gid's tip slot and every game that tipped within GLOBAL_LAG before it a garbage-time game with absurd shot tallies, and
    require gid's rows to be identical (max abs diff exactly 0) to the unmodified walk. The change must still reach LATER games (non-vacuous)."""
    I = load_inputs(list(range(FIRST_SEASON, season + 1)))
    tg = next(g for g in I['games'] if g['game_id'] == gid)
    sib = [g for g in I['games'] if g['game_id'] != gid and tg['tip'] - GLOBAL_LAG < g['tip'] <= tg['tip'] and g['game_id'] in I['parsed']]
    assert any(g['tip'] == tg['tip'] and g['game_id'] < gid for g in sib), 'no earlier-sorted same-tip sibling to test'
    base = pd.DataFrame(walk(I, {season}))
    parsed2 = dict(I['parsed'])
    for g in sib:
        v = I['parsed'][g['game_id']]
        teams = {tid: {'pl': {a: x * 3.0 + 1.0 for a, x in t['pl'].items()}, 'D': t['D'] * 3.0 + 1.0, 'O': t['O'] * 3.0 + 1.0} for tid, t in v['teams'].items()}
        parsed2[g['game_id']] = {**v, 'teams': teams, 'gtf': 1.0 - v['gtf']}
    mod = pd.DataFrame(walk({**I, 'parsed': parsed2}, {season}))
    a = base[base.game_id == gid].sort_values(['team_id', 'player_id']).reset_index(drop=True)
    b = mod[mod.game_id == gid].sort_values(['team_id', 'player_id']).reset_index(drop=True)
    cols = _feature_cols(a)
    mx = 0.0
    for c in cols:
        x, y = a[c].to_numpy(dtype=float), b[c].to_numpy(dtype=float)
        assert np.array_equal(np.isnan(x), np.isnan(y)), c
        m = ~np.isnan(x)
        if m.any():
            mx = max(mx, float(np.abs(x[m] - y[m]).max()))
    tipz = tg['tip'].strftime('%Y-%m-%dT%H:%MZ')
    later = base[base.tip > tipz].reset_index(drop=True)
    later2 = mod[mod.tip > tipz].reset_index(drop=True)
    reach = {c: float(np.nanmax(np.abs(later[c].to_numpy(dtype=float) - later2[c].to_numpy(dtype=float)))) for c in ('pg_tonight', 'opp_fga_idx', 'sh_ra', 'gt_dmin')}
    line = (f"same-tip test game {gid}: {len(a)} rows, {len(sib)} siblings altered, max abs diff over {len(cols)} columns = {mx}; "
            f"max later-game shift: " + ', '.join(f'{k} {v:.3g}' for k, v in reach.items()))
    print(line, flush=True)
    assert mx == 0.0 and len(a) == len(b) and reach['pg_tonight'] > 0 and reach['opp_fga_idx'] > 0, 'LEAK: ' + line
    return line


def coverage(seasons=(2023, 2024, 2025, 2026)):
    built, I = build_many(list(seasons))
    out = {}
    for s in seasons:
        df = built[s]
        gs = [g for g in I['games'] if g['season'] == s and g['game_id'] in I['box']]
        n_pbp = sum(1 for g in gs if g['game_id'] in I['parsed'])
        nb = sum(1 for g in gs for r in I['box'][g['game_id']] if r['played'])
        out[s] = {'games_with_box': len(gs), 'games_with_pbp': n_pbp, 'rows': len(df), 'player_games_in_box': nb,
                  'share_with_history_ge60min': float((df.sh_ra.notna()).mean()), 'share_xy_ge_0.99_among_history': float((df.xy_share.dropna() >= 0.99).mean()),
                  'mean_xy_share_among_history': float(df.xy_share.mean()), 'share_opp_idx_present': float((df.opp_g > 0).mean()),
                  'share_gt_dmin_nonzero': float((df.gt_dmin != 0).mean()), 'share_pg_tonight_present': float(df.pg_tonight.notna().mean()),
                  'share_ge100_fga_decayed': float((df.fga_hist >= 100).mean())}
    return out, built


# ============================================================================ eval (the prereg bars)
EVAL_NAMES = ['vol', 'pace', 'spec', 'trans', 'second', 'gt_dmin', 'gt_dgm']


def eval_terms(d, s):
    """Regressors in stat units. Opponent terms scale the incumbent projection (the same form as the live matchup term: base x index). The
    two garbage terms are minutes shifts times the player's per-minute projection."""
    b = d[f'{s}_refit'].to_numpy()
    pm = np.maximum(d['pm'].to_numpy(), 1.0)
    rate = b / pm
    f = lambda c: d[c].fillna(0.0).to_numpy()
    spec = {'pts': f('zone_idx'), '3pm': f('three_idx'), 'ast': f('ast_idx'), 'reb': np.zeros(len(d))}[s]
    return np.column_stack([b * f('opp_fga_idx'), b * f('pace_idx'), b * spec, b * f('trans_share') * f('opp_trans_idx'),
                            b * f('second_share') * f('opp_second_idx'), rate * f('gt_dmin'), rate * f('gt_dgm')])


def eval_mode(rows_path, fit, test, base='refit', lam_scale=0.002, out_path=None, confirm_look=None):
    """Add-on over the incumbent walk rows: per stat, residual of the incumbent projection on the F4 terms, ridge, no free scale or constant,
    standardised on the fit season only. Same rows in both arms. RMSE parts of the prereg bars; log loss needs the shared price evaluator."""
    if test == 2026 and not confirm_look:
        sys.exit('REFUSED: scoring 2025-26 is a logged look (prop-model-v4-prereg.md, experiment-log.md). Log the look, then pass --confirm-look N with the running count.')
    W = F2.load_walk(rows_path)
    built, _ = build_many(sorted({fit, test}))
    F = pd.concat([built[s] for s in sorted({fit, test})], ignore_index=True).drop(columns=['season'])
    D = W.merge(F, on=['game_id', 'player_id'], how='inner')
    nW = int(W.season.isin([fit, test]).sum())
    print(f'walk rows in fit+test seasons {nW:,}  joined to F4 {len(D):,}  dropped {nW - len(D):,} (dropped from BOTH arms)')
    fitD, tstD = D[D.season == fit].copy(), D[D.season == test].copy()
    tip = pd.to_datetime(tstD.tip, utc=True)
    half = (tip > tip.quantile(0.5)).astype(int).values
    res, newproj, betas = {}, {}, {}
    for s in STATS:
        Xf, Xt = eval_terms(fitD, s), eval_terms(tstD, s)
        sd = Xf.std(axis=0)
        sd[sd == 0] = 1.0
        Xf, Xt = Xf / sd, Xt / sd
        b0f, b0t = fitD[f'{s}_{base}'].to_numpy(), tstD[f'{s}_{base}'].to_numpy()
        yf, yt = fitD[f'{s}_actual'].to_numpy(), tstD[f'{s}_actual'].to_numpy()
        beta = F2._ridge(Xf, yf - b0f, len(Xf) * lam_scale)
        b1t = np.maximum(0.0, b0t + Xt @ beta)
        newproj[s], betas[s] = b1t, dict(zip(EVAL_NAMES, beta.tolist()))
        e0, e1 = b0t - yt, b1t - yt
        d = e0 ** 2 - e1 ** 2
        r = {'n': len(yt), 'rmse0': math.sqrt((e0 ** 2).mean()), 'rmse1': math.sqrt((e1 ** 2).mean()), 'mae0': np.abs(e0).mean(), 'mae1': np.abs(e1).mean(),
             'bias0': e0.mean(), 'bias1': e1.mean(), 'beta_per_sd': betas[s]}
        r['drmse_pct'] = 100 * (r['rmse1'] / r['rmse0'] - 1)
        r['t'] = F2.clustered_t(d, tstD.game_id.values)
        for h in (0, 1):
            m = half == h
            rm0, rm1 = math.sqrt((e0[m] ** 2).mean()), math.sqrt((e1[m] ** 2).mean())
            r[f'h{h}_drmse_pct'] = 100 * (rm1 / rm0 - 1)
            r[f'h{h}_t'] = F2.clustered_t(d[m], tstD.game_id.values[m])
        res[s] = r
    print(f'\nF4 add-on: fit {fit} ({len(fitD):,} rows), test {test} ({len(tstD):,} rows), base = {base}, ridge lambda = n*{lam_scale}')
    print(f"{'stat':5s} {'RMSE0':>7s} {'RMSE1':>7s} {'d%':>7s} {'t':>6s} | half1 d% t | half2 d% t | {'MAE0':>6s} {'MAE1':>6s} {'bias0':>7s} {'bias1':>7s}")
    for s in STATS:
        r = res[s]
        print(f"{s:5s} {r['rmse0']:7.4f} {r['rmse1']:7.4f} {r['drmse_pct']:+7.3f} {r['t']:6.2f} | {r['h0_drmse_pct']:+6.3f} {r['h0_t']:5.2f} | "
              f"{r['h1_drmse_pct']:+6.3f} {r['h1_t']:5.2f} | {r['mae0']:6.4f} {r['mae1']:6.4f} {r['bias0']:+7.4f} {r['bias1']:+7.4f}")
    verdict = {}
    for s in STATS:
        r = res[s]
        good = all(r[f'h{h}_drmse_pct'] <= -0.5 and r[f'h{h}_t'] >= 2.5 for h in (0, 1))
        worst_other = max(max(res[o]['h0_drmse_pct'], res[o]['h1_drmse_pct']) for o in STATS if o != s)
        verdict[s] = {'rmse_bar': bool(good), 'others_ok': bool(worst_other <= 0.3), 'worst_other_pct': worst_other}
    rmse_pass = any(v['rmse_bar'] and v['others_ok'] for v in verdict.values())
    print('\nprereg bar, RMSE parts:', 'PASS (RMSE parts only)' if rmse_pass else 'FAIL', verdict)
    print('blended log loss vs close (third bar condition): NOT COMPUTED HERE (needs v4_eval_price.py); projections are written for it.')
    print('add-on weights per fit-season sd of each term:', {s: {k: round(v, 4) for k, v in betas[s].items()} for s in STATS})
    out = out_path or os.path.join(OUTDIR, f'f4_cand_fit{fit}_test{test}.json')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({'fit': fit, 'test': test, 'base': base, 'confirm_look': confirm_look, 'stats': {s: res[s] for s in STATS}, 'verdict_rmse_parts': verdict,
               'rmse_pass': bool(rmse_pass), 'log_loss': 'not computed',
               'projections': {'game_id': tstD.game_id.tolist(), 'player_id': tstD.player_id.tolist(), **{s: np.round(newproj[s], 4).tolist() for s in STATS}}},
              open(out, 'w'), default=float)
    print('wrote', os.path.relpath(out))
    return res


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    for name in ('parse', 'build', 'validate'):
        x = sp.add_parser(name)
        x.add_argument('seasons', nargs='*', type=int)
    sp.add_parser('test')
    sp.add_parser('same-tip')
    e = sp.add_parser('eval')
    e.add_argument('--rows', required=True)
    e.add_argument('--fit', type=int, required=True)
    e.add_argument('--test', type=int, required=True)
    e.add_argument('--base', default='refit', choices=['frozen', 'refit'])
    e.add_argument('--confirm-look', type=int, default=None)
    e.add_argument('--out')
    a = ap.parse_args()
    os.makedirs(OUTDIR, exist_ok=True)
    if a.cmd == 'parse':
        for s in a.seasons or [2022, 2023, 2024, 2025, 2026]:
            pr = parse_season(s, force=True)
            print(s, len(pr['games']), 'games parsed', flush=True)
    elif a.cmd == 'build':
        seasons = a.seasons or [2023, 2024, 2025, 2026]
        built, _ = build_many(seasons)
        for s, df in built.items():
            df.to_csv(os.path.join(OUTDIR, f'f4_{s}.csv'), index=False)
            print(s, len(df), 'rows', flush=True)
    elif a.cmd == 'validate':
        seasons = a.seasons or [2022, 2023, 2024, 2025, 2026]
        v = validate(seasons)
        for s in seasons:
            print(json.dumps({'season': s, **v[s]}, indent=1, default=float))
        for s in (2025, 2026):
            print(json.dumps({'season': s, 'flag_agreement': validate_flag_agreement(s)}, default=float))
    elif a.cmd == 'test':
        unit_checks()
        leak_test()
        same_tip_test()
        c, _ = coverage()
        print(json.dumps(c, indent=1, default=float))
    elif a.cmd == 'same-tip':
        same_tip_test()
    else:
        eval_mode(a.rows, a.fit, a.test, a.base, out_path=a.out, confirm_look=a.confirm_look)


if __name__ == '__main__':
    main()

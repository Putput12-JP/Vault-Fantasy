#!/usr/bin/env python3
"""
Prop model V4, feature family F2 (lineups and on/off from ESPN play-by-play).
docs/prop-model-v4-prereg.md fixes the definition; docs/prop-model-v4-f2.md documents it.

Every feature column is STATE BEFORE the game. It reads only (a) the play-by-play and box rows of games that tipped earlier than the
game being described and (b) the out set for tonight, which is the incumbent walk's own as-of rule (build_prop_model_v2.walk):
before 2025 the rotation players who did not dress (actual DNPs), from 2025 on the injury report 30 minutes before tip. A game's own
play-by-play never enters its row. (Before 2025 the out set does use the game's own "who dressed" fact, exactly as the incumbent does.)

Pipeline
  parse_season(season)   play-by-play -> per game, per team: lineups on court, minutes by player, minutes by period and by score
                         margin, per-player stat events (points, rebounds, assists, 3PM, usage) split by which teammates were on the
                         floor. Cached in nba/raw/v4/f2/parsed_<season>.pkl.
  build(season)          the feature table, keyed (game_id, team_id, player_id), deterministic. Warm-starts from every earlier season.
  validate()             reconstructed minutes vs the box score, starter inference, stat totals.
  test                   unit checks, leak tests, coverage.
  eval                   the prereg bars as a ridge add-on over the incumbent walk rows (refuses 2025-26 without --confirm-look).

  nba/.venv/bin/python nba/scripts/v4_f2_lineups.py parse [SEASON ...]
  nba/.venv/bin/python nba/scripts/v4_f2_lineups.py build [SEASON ...]       writes nba/raw/v4/f2/f2_<season>.csv
  nba/.venv/bin/python nba/scripts/v4_f2_lineups.py validate [SEASON ...]
  nba/.venv/bin/python nba/scripts/v4_f2_lineups.py test
  nba/.venv/bin/python nba/scripts/v4_f2_lineups.py calibrate-k              pseudo-count check on the 2022-23 warm-up season only
  nba/.venv/bin/python nba/scripts/v4_f2_lineups.py eval --rows WALK.json --fit 2024 --test 2025                         sanity, fit window
  nba/.venv/bin/python nba/scripts/v4_f2_lineups.py eval --rows WALK.json --fit 2025 --test 2026 --confirm-look N         THE LOOK (logged)
Seasons are the hoopR year (2025 = 2024-25, 2027 = the live 2026-27).
"""
import argparse, bisect, csv, datetime as dt, json, math, os, pickle, re, sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nba_common as C
import build_minutes_model as MM

RAW = os.path.join(HERE, '..', 'raw', 'hoopr')
OUTDIR = os.path.join(HERE, '..', 'raw', 'v4', 'f2')
FIRST_SEASON, EMIT_FROM = 2022, 2023           # the incumbent walk emits rows from 2023 on; 2022 is warm-up state only
STATS = ['pts', 'reb', 'ast', '3pm']
# stat vector of a pbp event: pts, reb, ast, 3pm, fga, fta, tov ; pair vector: pts, reb, ast, 3pm, usage possessions
NS = 5

# ---- fixed constants, documented in docs/prop-model-v4-f2.md. None was tuned on the 2024-25 fit season or on 2025-26. ----
LAM_S = 0.98          # per game the player plays: slow memory (half life 34 games)
LAM_F = 0.85          # fast memory for "recent overlap" (half life 4.3 games)
K_ONOFF = 1000.0      # pseudo-minutes of the player's own mean rate mixed into every on / off rate (see calibrate-k, 2022-23 only)
K_GAMES = 6.0         # pseudo-games for the blowout-vs-close minutes split
K_BIN = 20.0          # pseudo-games for the spread-bin blowout frequency
MIN_M = 60.0          # decayed minutes before a player has any feature
CAP_SHIFT = 0.5       # total on/off or usage shift is clipped to +-50% of the player's own per-minute rate
BLOW_MARGIN = 15      # a "blowout game" ends with |margin| >= 15; a "blowout segment" has |margin| >= 15
CLOSE_MARGIN = 10     # a "close segment" has |margin| <= 10
SKIP_EVIDENCE = ('Technical', 'Timeout', 'End Period', 'Delay', 'Ejection', 'Violation')
PCOLS = ['game_id', 'game_play_number', 'type_text', 'text', 'period_number', 'start_quarter_seconds_remaining', 'team_id',
         'athlete_id_1', 'athlete_id_2', 'athlete_id_3', 'scoring_play', 'score_value', 'shooting_play', 'home_score', 'away_score']
# coordinate columns (sentinel -214748340) are deliberately never read: F2 uses no shot location (that is F4)


def _plen(p):
    return 720 if p <= 4 else 300


def _cls(m):
    return 0 if m <= CLOSE_MARGIN else (1 if m < BLOW_MARGIN else 2)


def _i(x):
    return None if x != x or x is None else int(x)


# ============================================================================ parsing
def load_box_roster(season):
    """game_id -> {athlete_id: (team_id, abbr, name, starter, box minutes or None, did_not_play)}"""
    d = pd.read_csv(os.path.join(RAW, f'player_box_{season}.csv'),
                    usecols=['game_id', 'athlete_id', 'team_id', 'team_abbreviation', 'athlete_display_name', 'starter', 'minutes',
                             'did_not_play', 'points', 'rebounds', 'assists', 'three_point_field_goals_made'], low_memory=False)
    d = d[d.athlete_id.notna() & d.game_id.notna()].drop_duplicates(['game_id', 'athlete_id'])
    out = defaultdict(dict)
    for r in d.itertuples(index=False):
        out[int(r.game_id)][int(r.athlete_id)] = (int(r.team_id), r.team_abbreviation, r.athlete_display_name, r.starter is True or r.starter == 'true' or r.starter == True,
                                                  None if r.minutes != r.minutes else float(r.minutes), r.did_not_play is True or r.did_not_play == 'true',
                                                  (r.points, r.rebounds, r.assists, r.three_point_field_goals_made))
    return out


def parse_game(rows, roster):
    """rows: one game's play-by-play tuples in play order. roster: {aid: (tid, abbr, name, starter, bmin, dnp, box_stats)}.
    Returns {team_id: {abbr, players, pairs, diag}} (see module doc)."""
    teams = {}
    for aid, (tid, abbr, name, st, bm, dnp, _) in roster.items():
        teams.setdefault(tid, {'abbr': abbr, 'names': {}, 'ids': set(), 'starters': set()})
        teams[tid]['ids'].add(aid)
        teams[tid]['names'][name] = aid
        if st:
            teams[tid]['starters'].add(aid)
    # one pass: score margin before each row, per-period per-team event lists
    per = defaultdict(lambda: defaultdict(list))        # period -> tid -> events
    ph = pa = 0
    last_t = {}
    diag = {tid: defaultdict(int) for tid in teams}
    for (typ, a1, a2, a3, tid, per_n, qsr, scoring, sval, shoot, hs, as_, text) in rows:
        mgn = abs(ph - pa)
        if hs == hs and as_ == as_:
            ph, pa = int(hs), int(as_)
        if per_n is None:
            continue
        t = qsr if qsr == qsr else last_t.get(per_n, _plen(per_n))
        t = min(t, last_t.get(per_n, _plen(per_n)))      # time never runs backwards inside a period
        last_t[per_n] = t
        if typ == 'Substitution':
            if tid is None or tid not in teams:
                continue
            i_, o_ = a1, a2
            tm = teams[tid]
            if (i_ is None or o_ is None) and text:
                m = re.match(r'^(.*) enters the game for (.*)$', text)
                if m:
                    ni, no = m.group(1).strip(), m.group(2).strip()
                    i_ = i_ if i_ is not None else tm['names'].get(ni)
                    o_ = o_ if o_ is not None else tm['names'].get(no)
                    diag[tid]['sub_text_fix'] += 1
            if i_ not in tm['ids']:
                i_ = None
            if o_ not in tm['ids']:
                o_ = None
            if i_ is None and o_ is None:
                diag[tid]['sub_unusable'] += 1
                continue
            if i_ is None or o_ is None:
                diag[tid]['sub_half'] += 1
            per[per_n][tid].append(('S', t, None, i_, o_, mgn, None, False))
            continue
        ev_ok = not any(k in typ for k in SKIP_EVIDENCE)
        vec = {}
        if a1 is not None and a1 in roster:
            v = [0] * 7
            if scoring and sval:
                v[0] = int(sval)
                if int(sval) == 3:
                    v[3] = 1
            if typ.endswith('Rebound'):
                v[1] = 1
            if typ.startswith('Free Throw'):
                v[5] = 1
            elif shoot:
                v[4] = 1
            if 'Turnover' in typ:
                v[6] = 1
            vec[a1] = v
        if scoring and a2 is not None and a2 in roster and not typ.startswith('Free Throw') and a1 in roster and roster[a2][0] == roster[a1][0]:
            vec.setdefault(a2, [0] * 7)[2] = 1
        for a in (a1, a2, a3):
            if a is not None and a in roster:
                per[per_n][roster[a][0]].append(('A', t, a, None, None, mgn, vec.pop(a, None), ev_ok))
    res = {}
    for tid, tm in teams.items():
        res[tid] = {'abbr': tm['abbr'], 'players': {}, 'pairs': {}, 'diag': diag[tid], 'starters_box': tm['starters']}
    for tid in teams:
        _parse_team(res[tid], teams[tid], per, tid)
    for tid in res:
        res[tid]['diag'] = dict(res[tid]['diag'])
    return res


def _new_pair():
    """minutes together + pts, reb, ast, 3pm, usage while together"""
    return [0.0] * 6


def _parse_team(out, tm, per, tid):
    P, PAIR, D = out['players'], out['pairs'], out['diag']
    prev_end = []
    for p in sorted(per):
        evs = per[p].get(tid, [])
        L = _plen(p)
        if not evs:
            continue
        state, S = {}, []
        for e in evs:
            if e[0] == 'S':
                _, t, _, i_, o_, _, _, _ = e
                if o_ is not None:
                    s0 = state.get(o_)
                    if s0 is None:
                        S.append(o_)
                        state[o_] = 'off'
                    elif s0 == 'on':
                        state[o_] = 'off'
                if i_ is not None:
                    state[i_] = 'on'
            else:
                _, t, a, _, _, _, _, ok = e
                if ok:
                    s0 = state.get(a)
                    if s0 is None:
                        S.append(a)
                        state[a] = 'on'
                    elif s0 == 'off':
                        state[a] = 'on'
        if p == 1:
            out['start_pure'] = list(S)
        if len(S) < 5:
            cand = [a for a in prev_end if a not in state and a not in S]
            if p == 1:
                cand = sorted(a for a in tm['starters'] if a not in state and a not in S)
            if cand:
                D['fill_periods'] += 1
            S += cand[:5 - len(S)]
        if len(S) > 5:
            D['over5_periods'] += 1
            keep = [a for a in S if a in tm['starters']] if p == 1 else []
            S = (keep + [a for a in S if a not in keep])[:5]
        if len(S) < 5:
            D['short_periods'] += 1
        D['periods'] += 1
        on = set(S)
        seen = {a: float(L) for a in S}
        cur = {'t': float(L), 'cls': _cls(evs[0][5])}

        def flush(t):
            dtm = (cur['t'] - t) / 60.0
            if dtm > 0 and on:
                lst = sorted(on)
                for a in lst:
                    q = P.setdefault(a, {'m': 0.0, 'pm': [0.0] * 5, 'mc': [0.0] * 3, 'T': [0] * 7})
                    q['m'] += dtm
                    q['pm'][min(p, 5) - 1] += dtm
                    q['mc'][cur['cls']] += dtm
                    for b in lst:
                        if b != a:
                            PAIR.setdefault((a, b), _new_pair())[0] += dtm
            cur['t'] = t

        def add(a, t):
            on.add(a)
            seen[a] = t
            while len(on) > 5:
                ev = max((x for x in on if x != a), key=lambda x: (seen.get(x, float(L)), x))
                on.discard(ev)
                D['evicted'] += 1

        for e in evs:
            kind, t = e[0], min(e[1], cur['t'])
            if kind == 'S':
                _, _, _, i_, o_, mg, _, _ = e
                flush(t)
                cur['cls'] = _cls(mg)
                if o_ is not None:
                    if o_ in on:
                        on.discard(o_)
                    else:
                        D['out_not_on'] += 1
                if i_ is not None:
                    if i_ in on:
                        D['in_already_on'] += 1
                    else:
                        add(i_, t)
            else:
                _, _, a, _, _, mg, vec, ok = e
                if ok:
                    if a not in on:
                        flush(t)
                        add(a, t)
                        D['act_not_on'] += 1
                    seen[a] = t
                if vec is not None and a in on:
                    q = P.setdefault(a, {'m': 0.0, 'pm': [0.0] * 5, 'mc': [0.0] * 3, 'T': [0] * 7})
                    for k in range(7):
                        q['T'][k] += vec[k]
                    pv = (vec[0], vec[1], vec[2], vec[3], vec[4] + 0.44 * vec[5] + vec[6])
                    if any(pv):
                        for b in on:
                            if b != a:
                                w = PAIR.setdefault((a, b), _new_pair())
                                for k in range(5):
                                    w[1 + k] += pv[k]
        flush(0.0)
        prev_end = sorted(on)
        if p == 1:
            out['start_inferred'] = list(S)
    return out


def parse_season(season, force=False):
    """-> {game_id: {team_id: {abbr, players, pairs, diag, ...}}} plus box roster, cached on disk."""
    path = os.path.join(OUTDIR, f'parsed_{season}.pkl')
    if not os.path.exists(os.path.join(RAW, f'pbp_{season}.csv')):
        return {}          # e.g. the live 2026-27 season: no play-by-play file yet (see docs, known gaps)
    if os.path.exists(path) and not force:
        return pickle.load(open(path, 'rb'))
    os.makedirs(OUTDIR, exist_ok=True)
    roster = load_box_roster(season)
    d = pd.read_csv(os.path.join(RAW, f'pbp_{season}.csv'), usecols=PCOLS, low_memory=False)
    d = d[d.game_id.notna()]
    cols = [d[c].tolist() for c in PCOLS]
    out, cur, buf = {}, None, []
    idx = {c: k for k, c in enumerate(PCOLS)}

    def flush_game(gid, buf):
        if gid in roster and buf:
            out[gid] = {'teams': parse_game(buf, roster[gid]), 'roster': roster[gid]}

    for n in range(len(d)):
        gid = int(cols[idx['game_id']][n])
        if gid != cur:
            if cur is not None:
                flush_game(cur, buf)
            cur, buf = gid, []
        typ = cols[idx['type_text']][n]
        typ = typ if isinstance(typ, str) else ''
        txt = cols[idx['text']][n]
        buf.append((typ, _i(cols[idx['athlete_id_1']][n]), _i(cols[idx['athlete_id_2']][n]), _i(cols[idx['athlete_id_3']][n]),
                    _i(cols[idx['team_id']][n]), _i(cols[idx['period_number']][n]), cols[idx['start_quarter_seconds_remaining']][n],
                    cols[idx['scoring_play']][n] in (True, 'true', 'True'), cols[idx['score_value']][n] if cols[idx['score_value']][n] == cols[idx['score_value']][n] else 0,
                    cols[idx['shooting_play']][n] in (True, 'true', 'True'), cols[idx['home_score']][n], cols[idx['away_score']][n],
                    txt if isinstance(txt, str) else ''))
    if cur is not None:
        flush_game(cur, buf)
    pickle.dump(out, open(path, 'wb'), protocol=4)
    return out


# ============================================================================ state and features
class PlayerState:
    __slots__ = ('G', 'Gf', 'n', 'N', 'M', 'Mf', 'T', 'pairs', 'PM', 'MC', 'st', 'Sb', 'Nb', 'Sn', 'Nn', 'Pb', 'Np')

    def __init__(self):
        self.G = self.Gf = 1.0
        self.n = 0                                    # games seen
        self.N = self.M = self.Mf = 0.0               # decayed games, minutes, fast minutes (all scaled by G / Gf)
        self.T = [0.0] * NS                           # decayed pts, reb, ast, 3pm, usage
        self.pairs = {}                               # teammate -> [Mon, Moff, Con x5, Coff x5, MonFast, ExposureFast]
        self.PM = [0.0] * 5
        self.MC = [0.0] * 3
        self.st = 0.0
        self.Sb = self.Nb = self.Sn = self.Nn = self.Pb = self.Np = 0.0


class State:
    def __init__(self, K=K_ONOFF):
        self.K = K
        self.pl = {}
        self.bins = defaultdict(lambda: [0.0, 0.0])
        self.tot = [0.0, 0.0]

    def p_blow(self, spread):
        if spread is None or self.tot[1] < 200:
            return None
        b = self.bins[min(20, int(round(abs(spread))))]
        base = self.tot[0] / self.tot[1]
        return (b[0] + K_BIN * base) / (b[1] + K_BIN)

    def features(self, i, others_out, pool, spread):
        """-> dict of columns for player i from state BEFORE the game. others_out: set of tonight's out teammates."""
        z = {'n_prior': 0, 'm_hist': 0.0, 'n_out_hist': 0, 'p_blow': None}
        for s in STATS:
            z['onoff_' + s] = z['usage_' + s] = z['overlap_' + s] = 0.0
            z['rate_' + s] = float('nan')
        z.update(shape_dmin=0.0, own_usage_pm=float('nan'), starter_share=float('nan'), q1_share=float('nan'), q2_share=float('nan'),
                 q3_share=float('nan'), q4_share=float('nan'), ot_share=float('nan'), close_share=float('nan'), blow_share=float('nan'),
                 costar_overlap=float('nan'), costar_overlap_recent=float('nan'), n_costars=0)
        p = self.pl.get(i)
        pb = self.p_blow(spread)
        z['p_blow'] = pb
        if p is None:
            return z
        z['n_prior'] = p.n
        Mt = p.M / p.G
        z['m_hist'] = Mt
        if Mt < MIN_M or p.M <= 0:
            return z
        r = [p.T[k] / p.M for k in range(NS)]
        for k, s in enumerate(STATS):
            z['rate_' + s] = r[k]
        z['own_usage_pm'] = r[4]
        K = self.K * p.G
        # (a) on/off rate shift and (b) usage redistribution for tonight's out teammates
        sh = [0.0] * 4
        su = 0.0
        nout = 0
        for j in others_out:
            w = p.pairs.get(j)
            if w is None or j == i:
                continue
            Moff = w[1]
            nout += 1
            for k in range(4):
                sh[k] += (w[7 + k] + K * r[k]) / (Moff + K) - r[k]          # Coff index: 2+5+k  -> see _update
            su += (w[11] + K * r[4]) / (Moff + K) - r[4]
        z['n_out_hist'] = nout
        for k, s in enumerate(STATS):
            cap = CAP_SHIFT * r[k]
            z['onoff_' + s] = max(-cap, min(cap, sh[k]))
            per_use = p.T[k] / p.T[4] if p.T[4] > 0 else 0.0
            z['usage_' + s] = max(-cap, min(cap, su * per_use))
        # (c) minute shape
        tot = sum(p.PM)
        if tot > 0:
            for q in range(4):
                z[f'q{q + 1}_share'] = p.PM[q] / tot
            z['ot_share'] = p.PM[4] / tot
        tc = sum(p.MC)
        if tc > 0:
            z['close_share'], z['blow_share'] = p.MC[0] / tc, p.MC[2] / tc
        z['starter_share'] = p.st / p.N if p.N > 0 else float('nan')
        if pb is not None and p.Np > 0 and p.Nb + p.Nn > 0:
            mall = (p.Sb + p.Sn) / (p.Nb + p.Nn)
            mb = (p.Sb + K_GAMES * p.G * mall) / (p.Nb + K_GAMES * p.G)
            mn = (p.Sn + K_GAMES * p.G * mall) / (p.Nn + K_GAMES * p.G)
            z['shape_dmin'] = (pb - p.Pb / p.Np) * (mb - mn)
        # (d) typical co-star overlap: two highest-usage available teammates, recent vs long-run share of minutes shared
        cands = []
        for j in pool:
            if j == i or j in others_out:
                continue
            w, q = p.pairs.get(j), self.pl.get(j)
            if w is None or q is None or q.N <= 0:
                continue
            cands.append((-q.T[4] / q.N, j))
        cands.sort()
        ov_all = ov_rec = 0.0
        ns = 0
        ov = [0.0] * 4
        for _, j in cands[:2]:
            w = p.pairs[j]
            o_all = w[0] / (w[0] + w[1])            # share of the minutes since this pair was first tracked
            o_rec = w[12] / w[13] if w[13] > 0 else o_all
            ov_all += o_all
            ov_rec += o_rec
            ns += 1
            Mon, Moff = w[0], w[1]
            for k in range(4):
                r_on = (w[2 + k] + K * r[k]) / (Mon + K)
                r_off = (w[7 + k] + K * r[k]) / (Moff + K)
                ov[k] += (o_rec - o_all) * (r_on - r_off)
        z['n_costars'] = ns
        if ns:
            z['costar_overlap'], z['costar_overlap_recent'] = ov_all, ov_rec
        for k, s in enumerate(STATS):
            z['overlap_' + s] = ov[k]
        return z

    def update_game(self, game_team, pool, started, margin_blow, p_b, played_box):
        """game_team: parsed {players, pairs}; pool: teammates available (dressed or recent rotation). started: {aid: bool}."""
        P, PR = game_team['players'], game_team['pairs']
        dressed = [a for a, q in P.items() if q['m'] > 0.0]
        for i in dressed:
            q = P[i]
            Mi = q['m']
            p = self.pl.get(i)
            if p is None:
                p = self.pl[i] = PlayerState()
            p.G /= LAM_S
            p.Gf /= LAM_F
            G, Gf = p.G, p.Gf
            if G > 1e100:       # renormalise so the lazy discount never overflows
                for a in ('N', 'M', 'st', 'Sb', 'Nb', 'Sn', 'Nn', 'Pb', 'Np'):
                    setattr(p, a, getattr(p, a) / G)
                p.T = [x / G for x in p.T]
                p.PM = [x / G for x in p.PM]
                p.MC = [x / G for x in p.MC]
                for w in p.pairs.values():
                    for k in range(12):
                        w[k] /= G
                    # fast column rescaled with Gf below
                p.G = G = 1.0
            if p.Gf > 1e100:
                p.Mf /= p.Gf
                for w in p.pairs.values():
                    w[12] /= p.Gf
                    w[13] /= p.Gf
                p.Gf = Gf = 1.0
            p.n += 1
            p.N += G
            p.M += Mi * G
            p.Mf += Mi * Gf
            Ti = q['T']
            use = Ti[4] + 0.44 * Ti[5] + Ti[6]
            tv = (Ti[0], Ti[1], Ti[2], Ti[3], use)
            for k in range(NS):
                p.T[k] += tv[k] * G
            for k in range(5):
                p.PM[k] += q['pm'][k] * G
            for k in range(3):
                p.MC[k] += q['mc'][k] * G
            p.st += (1.0 if started.get(i) else 0.0) * G
            if margin_blow is not None:
                if margin_blow:
                    p.Sb += Mi * G
                    p.Nb += G
                else:
                    p.Sn += Mi * G
                    p.Nn += G
            if p_b is not None:
                p.Pb += p_b * G
                p.Np += G
            for j in set(pool) | set(dressed):
                if j == i:
                    continue
                w = p.pairs.get(j)
                if w is None:
                    w = p.pairs[j] = [0.0] * 14
                pr = PR.get((i, j))
                mon = pr[0] if pr else 0.0
                con = pr[1:6] if pr else (0.0,) * 5
                w[0] += mon * G
                w[1] += (Mi - mon) * G
                for k in range(5):
                    w[2 + k] += con[k] * G
                    w[7 + k] += (tv[k] - con[k]) * G
                w[12] += mon * Gf
                w[13] += Mi * Gf
        return dressed


# NOTE on pair layout: w = [Mon, Moff, Con(5) at 2..6, Coff(5) at 7..11, MonFast at 12, fast exposure (minutes tracked) at 13]. features() reads Coff for stat k at 7 + k.


# ============================================================================ the walk
def load_inputs(seasons):
    box = C.player_games(seasons)
    parsed = {}
    for s in seasons:
        for gid, v in parse_season(s).items():
            parsed[gid] = v
    games = C.games(seasons)
    lines = C.closing_lines()
    inj = C.InjuryAsOf([s for s in seasons if s >= 2025], C.player_index(box))
    alpha = json.load(open(MM.OUT_JSON))['alpha']
    return {'box': box, 'parsed': parsed, 'games': games, 'lines': lines, 'inj': inj, 'alpha': alpha, 'margins': MM.expected_margins(box)}


GLOBAL_LAG = dt.timedelta(hours=3)    # conservative completion lag: a game's result is usable only this long after its tip (NBA games run ~2.5h;
                                      # overtime games a little longer, and the lag is a floor on use, not a claim about when it ended)


def _apply_pending(st, pending, now_tip):
    """Apply the state updates of every queued game whose tip is at least GLOBAL_LAG before now_tip, in (tip, game_id) order.
    Per-player and per-pair state is also updated here: a team never plays twice within the lag, so this changes no per-team value,
    and it keeps one rule for everything."""
    ready = [x for x in pending if x[0] + GLOBAL_LAG <= now_tip]
    if not ready:
        return
    pending[:] = [x for x in pending if x[0] + GLOBAL_LAG > now_tip]
    for tip, g, pg, pools, spread, pb in sorted(ready, key=lambda x: (x[0], x[1]['game_id'])):
        fm = abs(g['hs'] - g['as']) if (g['hs'] or g['as']) else None
        mb = None if fm is None else (fm >= BLOW_MARGIN)
        for tid, t in pg['teams'].items():
            team = t['abbr']
            if team not in pools:
                continue
            started = {a: v[3] for a, v in pg['roster'].items() if v[0] == tid}
            st.update_game(t, pools[team], started, mb, pb, None)
        if fm is not None and spread is not None:
            b = st.bins[min(20, int(round(abs(spread))))]
            b[1] += 1.0
            b[0] += 1.0 if mb else 0.0
            st.tot[1] += 1.0
            st.tot[0] += 1.0 if mb else 0.0


def walk(I, emit_seasons, K=K_ONOFF, upto=None):
    """Game by game in the incumbent's order. Row for game g from state before g; then the state learns g.
    upto: (tip, game_id) inclusive cut: later games are not read at all."""
    box, parsed, lines, inj = I['box'], I['parsed'], I['lines'], I['inj']
    ms = MM.State(I['alpha'])
    st = State(K)
    rows = []
    pending = []
    for g in I['games']:
        if upto is not None and (g['tip'], g['game_id']) > upto:
            break
        _apply_pending(st, pending, g['tip'])
        brs = box.get(g['game_id'], [])
        if not brs:
            continue
        pg = parsed.get(g['game_id'])
        ln = lines.get(g['game_id']) or {}
        # tonight's expected |margin|: the closing spread where we hold it (2025 on), else the incumbent's own pre-game model margin
        # (the same series its minutes model uses before 2025; the market lines table starts in 2024-25)
        spread = ln.get('spread_close') if ln.get('spread_close') is not None else I['margins'].get(g['game_id'])
        day = g['tip_et'].strftime('%Y-%m-%d')
        clk = (g['tip_et'] - dt.timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M')
        played = {r['athlete_id'] for r in brs if r['played']}
        lim = g['tip'] - dt.timedelta(days=30)
        pools, outs = {}, {}
        for team in (g['home'], g['away']):
            rot = ms.rotation(team, g['tip'])
            if g['season'] < 2025:
                out = {a for a in rot if a not in played}            # the incumbent's rule, verbatim (actual DNPs)
            else:
                out = {a for a, s in inj.status(day, team, clk).items() if s in ('Out', 'Doubtful')}
            pool = {a for a, pp in ms.pl.items() if pp['team'] == team and pp['last'] >= lim}      # the incumbent's candidate pool rule
            pools[team], outs[team] = pool, out
            if g['season'] in emit_seasons and g['season'] >= EMIT_FROM:
                tid_of = None
                if pg:
                    for tid, t in pg['teams'].items():
                        if t['abbr'] == team:
                            tid_of = tid
                if tid_of is None:
                    tid_of = _tid_from_box(I, g['game_id'], team)
                for r in brs:
                    if r['team'] != team or not r['played']:
                        continue
                    z = st.features(r['athlete_id'], out, pool, spread)
                    z.update(game_id=g['game_id'], team_id=tid_of, player_id=r['athlete_id'], season=g['season'], team=team,
                             tip=g['tip'].strftime('%Y-%m-%dT%H:%MZ'), n_out=len(out), spread_abs=abs(spread) if spread is not None else float('nan'))
                    rows.append(z)
        # the GLOBAL state (bins, tot) learns game g only later: queued with the p_blow this game's own row saw, applied once a later game's tip
        # is at least GLOBAL_LAG after g's tip (see _apply_pending). Same-tip siblings and games still in progress therefore never leak.
        if pg:
            pending.append((g['tip'], g, pg, pools, spread, st.p_blow(spread)))
        ms.update(g, brs)
    return rows


_TID = {}


def _tid_from_box(I, gid, team):
    """team_id fallback when a game has no parsed play-by-play: the id this abbreviation carries in any parsed game that season."""
    if not _TID:
        for g, v in I['parsed'].items():
            for tid, t in v['teams'].items():
                _TID[t['abbr']] = tid
    return _TID.get(team)


_CACHE = {}


def build(season, K=K_ONOFF, _inputs=None):
    """DataFrame keyed (game_id, team_id, player_id): one row per player-game in the box that played, features from state before it."""
    key = (K, tuple(sorted(_inputs['parsed'])[:1]) if _inputs else None)
    seasons = list(range(FIRST_SEASON, season + 1))
    I = _inputs or load_inputs(seasons)
    rows = walk(I, {season}, K)
    df = pd.DataFrame(rows)
    return df.sort_values(['game_id', 'team_id', 'player_id']).reset_index(drop=True)


def build_many(seasons, K=K_ONOFF):
    I = load_inputs(list(range(FIRST_SEASON, max(seasons) + 1)))
    rows = walk(I, set(seasons), K)
    df = pd.DataFrame(rows)
    return {s: df[df.season == s].sort_values(['game_id', 'team_id', 'player_id']).reset_index(drop=True) for s in seasons}, I


FEATS = ['onoff', 'usage', 'overlap']             # per stat; plus the shared shape feature (minutes) below
EVAL_NAMES = ['onoff', 'usage', 'overlap', 'shape']


# ============================================================================ validation
def validate(seasons):
    out = {}
    for s in seasons:
        pr = parse_season(s)
        err, ok1, ok05, n = [], 0, 0, 0
        tm_err, tm_n = [], 0
        st_ok, st_n, st_pure_ok, st_pure_n = 0, 0, 0, 0
        stat_ok = defaultdict(lambda: [0, 0])
        diag = defaultdict(int)
        big = 0
        for gid, v in pr.items():
            for tid, t in v['teams'].items():
                for k, x in t['diag'].items():
                    diag[k] += x
                diag['team_games'] += 1
                tot_rec = 0.0
                tot_box = 0.0
                for aid, (tid2, abbr, name, stf, bm, dnp, bs) in v['roster'].items():
                    if tid2 != tid or bm is None or dnp or bm <= 0:
                        continue
                    rec = t['players'].get(aid, {}).get('m', 0.0)
                    e = rec - bm
                    err.append(e)
                    n += 1
                    ok1 += abs(e) <= 1.0
                    ok05 += abs(e) <= 0.5
                    big += abs(e) > 3.0
                    tot_rec += rec
                    tot_box += bm
                    q = t['players'].get(aid)
                    if q:
                        T = q['T']
                        for name_, k, bv in (('pts', 0, bs[0]), ('reb', 1, bs[1]), ('ast', 2, bs[2]), ('3pm', 3, bs[3])):
                            if bv == bv:
                                stat_ok[name_][1] += 1
                                stat_ok[name_][0] += (T[k] == bv)
                tm_err.append(tot_rec - tot_box)
                if 'start_inferred' in t:
                    st_n += 1
                    st_ok += set(t['start_inferred']) == t['starters_box']
                    st_pure_n += 1
                    st_pure_ok += set(t['start_pure']) == t['starters_box']
        e = np.array(err)
        out[s] = {'games_parsed': len(pr), 'player_games': n, 'mae_min': float(np.abs(e).mean()), 'bias_min': float(e.mean()), 'rmse_min': float(np.sqrt((e ** 2).mean())),
                  'within_1': ok1 / n, 'within_05': ok05 / n, 'over_3min_share': big / n,
                  'team_total_mae': float(np.abs(tm_err).mean()), 'team_total_bias': float(np.mean(tm_err)),
                  'q1_start_inferred_equals_box_starters': st_ok / st_n, 'q1_pure_evidence_equals_box_starters': st_pure_ok / st_pure_n,
                  'stat_exact_match': {k: v[0] / v[1] for k, v in stat_ok.items()}, 'diag_per_team_game': {k: v / diag['team_games'] for k, v in diag.items() if k != 'team_games'},
                  'diag_total': dict(diag)}
        # games within 1 minute: share of team-games where EVERY dressed player is within 1 minute
    return out


def validate_game_level(seasons):
    """Share of team-games in which every dressed player (box minutes > 0) is within 1 minute of the reconstruction."""
    res = {}
    for s in seasons:
        pr = parse_season(s)
        good = tot = 0
        for gid, v in pr.items():
            for tid, t in v['teams'].items():
                tot += 1
                bad = False
                for aid, (tid2, abbr, name, stf, bm, dnp, bs) in v['roster'].items():
                    if tid2 != tid or bm is None or dnp or bm <= 0:
                        continue
                    if abs(t['players'].get(aid, {}).get('m', 0.0) - bm) > 1.0:
                        bad = True
                        break
                good += (not bad)
        res[s] = good / tot
    return res


# ============================================================================ tests
def _syn_rows():
    """A tiny hand-made game, home team 1 players 11-15 (+16 bench), away team 2 players 21-25. One period of 12 min (we replay q1 only)."""
    roster = {}
    for a in (11, 12, 13, 14, 15, 16):
        roster[a] = (1, 'AAA', f'A{a}', a <= 15, None, False, (0, 0, 0, 0))
    for a in (21, 22, 23, 24, 25):
        roster[a] = (2, 'BBB', f'B{a}', True, None, False, (0, 0, 0, 0))
    R = []
    def ev(typ, a1=None, a2=None, a3=None, tid=None, qsr=720, scoring=False, sval=0, shoot=False, text=''):
        R.append((typ, a1, a2, a3, tid, 1, float(qsr), scoring, sval, shoot, 0.0, 0.0, text))
    ev('Jump Shot', 11, 12, None, 1, 700, True, 3, True)                 # 11 makes a 3, assisted by 12
    ev('Jump Shot', 21, None, None, 2, 690, False, 0, True)              # 21 misses
    ev('Defensive Rebound', 13, None, None, 1, 688)
    ev('Substitution', 16, 11, None, 1, 360, text='A16 enters the game for A11')   # 11 out at 6:00, 16 in
    ev('Substitution', None, None, None, 1, 300, text='A11 enters the game for A12')  # ids missing: text fallback, 12 out, 11 in
    ev('Technical Foul', 16, None, None, 1, 200)
    ev('Free Throw - 1 of 1', 15, None, None, 1, 100, True, 1, False)
    ev('End Period', None, None, None, None, 0)
    return R, roster


def unit_checks():
    R, roster = _syn_rows()
    res = parse_game(R, roster)
    t1 = res[1]
    P = t1['players']
    # 11: on 12:00 -> 6:00 (6 min), back at 5:00 -> 0 (5 min) = 11 min
    assert abs(P[11]['m'] - 11.0) < 1e-9, P[11]['m']
    assert abs(P[16]['m'] - 6.0) < 1e-9, P[16]['m']                                                         # on 6:00 -> 0
    assert abs(P[12]['m'] - 7.0) < 1e-9, P[12]['m']                                                         # 12:00 -> 5:00
    assert abs(P[13]['m'] - 12.0) < 1e-9 and abs(P[14]['m'] - 12.0) < 1e-9 and abs(P[15]['m'] - 12.0) < 1e-9
    assert abs(sum(q['m'] for q in P.values()) - 60.0) < 1e-9, sum(q['m'] for q in P.values())             # 5 players x 12 min
    assert abs(P[11]['T'][0] - 3) < 1e-9 and P[11]['T'][3] == 1 and P[12]['T'][2] == 1 and P[13]['T'][1] == 1 and P[15]['T'][0] == 1
    # points of 11 while 12, 13, 14, 15 on the floor: all four
    assert t1['pairs'][(11, 12)][1] == 3 and t1['pairs'][(11, 12)][4] == 1
    # time 11 and 12 shared the floor: 12:00 -> 6:00 = 6 min; 16 and 11 never shared
    assert abs(t1['pairs'][(11, 12)][0] - 6.0) < 1e-9 and abs(t1['pairs'][(11, 16)][0] - 5.0) < 1e-9   # 16 and 11 overlap 5:00 -> 0
    assert t1['diag'].get('sub_text_fix', 0) == 1, t1['diag']
    # lazy discount equals direct discount
    p = PlayerState()
    direct = 0.0
    raw = 0.0
    for x in (10.0, 20.0, 5.0):
        direct = direct * LAM_S + x
        p.G /= LAM_S
        raw += x * p.G
    assert abs(raw / p.G - direct) < 1e-9
    # shrinkage: no off minutes -> zero shift; huge off minutes -> the raw rate
    st = State(K=1000.0)
    st.pl[1] = pl = PlayerState()
    pl.G = 1.0; pl.N = 50.0; pl.M = 1500.0; pl.T = [750.0, 300.0, 150.0, 60.0, 900.0]
    pl.pairs[2] = [1000.0, 0.0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, 0.0]
    z = st.features(1, {2}, {2}, None)
    assert z['onoff_pts'] == 0.0 and z['n_out_hist'] == 1
    pl.pairs[2] = [1000.0, 500.0, 0, 0, 0, 0, 0, 500 * 0.7, 0, 0, 0, 0, 0.0, 0.0]            # off: 0.7 pts/min vs own 0.5
    z = st.features(1, {2}, {2}, None)
    want = (500 * 0.7 + 1000 * 0.5) / (500 + 1000) - 0.5
    assert abs(z['onoff_pts'] - want) < 1e-12 and z['onoff_pts'] > 0, (z['onoff_pts'], want)
    pl.pairs[2][7] = 500 * 10.0                                                          # absurd: clipped at +50% of own rate
    assert abs(st.features(1, {2}, {2}, None)['onoff_pts'] - 0.25) < 1e-12
    # clock handling
    assert _plen(1) == 720 and _plen(5) == 300 and _cls(10) == 0 and _cls(12) == 1 and _cls(15) == 2
    print('unit checks: OK')


def _frame_equal(a, b, cols):
    if len(a) != len(b):
        return False
    return all(np.array_equal(a[c].to_numpy(), b[c].to_numpy(), equal_nan=True) if a[c].dtype.kind == 'f' else (a[c].to_numpy() == b[c].to_numpy()).all() for c in cols)


def _feature_cols(df):
    skip = {'game_id', 'team_id', 'player_id', 'season', 'team', 'tip'}
    return [c for c in df.columns if c not in skip]


def _scramble(I, from_key):
    """Deep-ish copy of the inputs in which every game at or after from_key=(tip, game_id) has its play-by-play and box STATS replaced by
    noise. Who dressed (played flags) is kept, because the incumbent out-set rule before 2025 uses it by design."""
    rng = np.random.default_rng(7)
    box, parsed = {}, {}
    games = I['games']
    late = {g['game_id'] for g in games if (g['tip'], g['game_id']) >= from_key}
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
                P = {a: {'m': float(rng.uniform(0, 48)), 'pm': list(rng.uniform(0, 12, 5)), 'mc': list(rng.uniform(0, 20, 3)), 'T': list(rng.integers(0, 30, 7))} for a in t['players']}
                PR = {k: list(rng.uniform(0, 30, 6)) for k in t['pairs']}
                teams[tid] = {**t, 'players': P, 'pairs': PR}
            parsed[gid] = {'teams': teams, 'roster': v['roster']}
        else:
            parsed[gid] = v
    games2 = [g for g in games]
    for g in games2:
        if g['game_id'] in late:
            pass
    return {**I, 'box': box, 'parsed': parsed}


def leak_test(seasons=(2024, 2025, 2026), fracs=(0.35, 0.8)):
    """For several cut games c: (1) rows of every game up to c are IDENTICAL when all later games are removed from the inputs;
    (2) they are identical when c's own play-by-play and box stats, and everything after, are replaced by noise (the game's own pbp never
    enters its row). Asserts. Exercises both out-set regimes (actual DNPs before 2025, report from 2025)."""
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
            # (1) truncation: later games not read at all (and removed from the dicts, so nothing can reach them)
            I1 = {**I, 'games': [g for g in I['games'] if g['game_id'] in early_ids],
                  'box': {k: v for k, v in I['box'].items() if k in early_ids}, 'parsed': {k: v for k, v in I['parsed'].items() if k in early_ids}}
            I1['margins'] = MM.expected_margins(I1['box'])           # the incumbent's pre-game margin series, recomputed from the truncated box
            tr = pd.DataFrame(walk(I1, {s}))
            ref = base[base.game_id.isin(early_ids)].reset_index(drop=True)
            cols = _feature_cols(ref)
            ok1 = _frame_equal(ref, tr.reset_index(drop=True), cols + ['game_id', 'player_id', 'team_id'])
            # (2) scramble from c on, c included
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
    """Reviewer repro. Games sharing a tip are processed in game_id order, so an earlier-sorted sibling's FINAL margin used to move the
    global blowout state before the later sibling emitted its row. Make every other game in gid's tip slot AND every game that tipped
    within GLOBAL_LAG before it a 150-60 final, and require gid's rows to be identical (diff exactly 0) to the unmodified walk."""
    I = load_inputs(list(range(FIRST_SEASON, season + 1)))
    tg = next(g for g in I['games'] if g['game_id'] == gid)
    sib = [g for g in I['games'] if g['game_id'] != gid and tg['tip'] - GLOBAL_LAG < g['tip'] <= tg['tip'] and g['game_id'] in I['parsed']]
    assert any(g['tip'] == tg['tip'] and g['game_id'] < gid for g in sib), 'no earlier-sorted same-tip sibling to test'
    base = pd.DataFrame(walk(I, {season}))
    I2 = {**I, 'games': [dict(g, hs=150, **{'as': 60}) if g in sib else g for g in I['games']]}
    mod = pd.DataFrame(walk(I2, {season}))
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
    # sanity: the modification does reach LATER games (the test would be vacuous otherwise)
    later = base[base.tip > tg['tip'].strftime('%Y-%m-%dT%H:%MZ')].reset_index(drop=True)
    later2 = mod[mod.tip > tg['tip'].strftime('%Y-%m-%dT%H:%MZ')].reset_index(drop=True)
    reach = float(np.nanmax(np.abs(later['p_blow'].to_numpy(dtype=float) - later2['p_blow'].to_numpy(dtype=float))))
    line = f"same-tip test game {gid}: {len(a)} rows, {len(sib)} siblings set to 150-60, max abs diff over {len(cols)} columns = {mx}; max later-game p_blow shift = {reach:.3g}"
    print(line, flush=True)
    assert mx == 0.0 and len(a) == len(b) and reach > 0, 'LEAK: ' + line
    return line


def coverage(seasons=(2023, 2024, 2025, 2026, 2027)):
    built, I = build_many(list(seasons))
    out = {}
    for s in seasons:
        df = built[s]
        box_n = sum(1 for g, rows in I['box'].items() for r in rows if r['played'] and any(gg['game_id'] == g and gg['season'] == s for gg in I['games'][:0]))
        pr = set(g for g in I['parsed'])
        gs = [g for g in I['games'] if g['season'] == s and g['game_id'] in I['box']]
        n_games = len(gs)
        n_pbp = sum(1 for g in gs if g['game_id'] in pr)
        nb = sum(1 for g in gs for r in I['box'][g['game_id']] if r['played'])
        out[s] = {'games_with_box': n_games, 'games_with_pbp': n_pbp, 'pbp_share': n_pbp / n_games if n_games else None, 'rows': len(df),
                  'player_games_in_box': nb, 'row_share_of_box': len(df) / nb if nb else None,
                  'share_with_history_ge60min': float((df.m_hist >= MIN_M).mean()), 'share_any_out_teammate_with_history': float((df.n_out_hist > 0).mean()),
                  'share_onoff_nonzero': float((df.onoff_pts != 0).mean()), 'share_overlap_nonzero': float((df.overlap_pts != 0).mean()),
                  'share_shape_nonzero': float((df.shape_dmin != 0).mean()), 'share_costar_pair': float((df.n_costars > 0).mean()),
                  'share_nan_rate': float(df.rate_pts.isna().mean())}
    return out, built


# ============================================================================ calibration of the pseudo-count (2022-23 only)
def calibrate_k(grid=(100, 250, 500, 1000, 2000, 4000)):
    """Which pseudo-minute count K makes the on/off shift best predict the player's per-minute rate when named teammates are out?
    Scored ONLY on 2022-23 (the first emitting season, before the 2024-25 fit window and 2025-26 test), at the player's ACTUAL
    minutes so only the rate effect is measured (as build_usage_cascade does). Per stat: residual = actual - minutes x own rate, regressor
    = minutes x shift; reports the explained sum of squares of the best scalar gain and that gain (1.0 = shrinkage exactly right)."""
    I = load_inputs([2022, 2023])
    y = {}
    for gid, rows in I['box'].items():
        for r in rows:
            if r['played']:
                y[(gid, r['athlete_id'])] = r
    res = {}
    for K in grid:
        df = pd.DataFrame(walk(I, {2023}, K))
        df = df[(df.n_out_hist > 0) & (df.m_hist >= MIN_M)]
        mins = np.array([y[(g, a)]['minutes'] for g, a in zip(df.game_id, df.player_id)])
        row = {}
        for s, col in (('pts', 'points'), ('reb', 'rebounds'), ('ast', 'assists'), ('3pm', 'three_point_field_goals_made')):
            act = np.array([y[(g, a)][col] for g, a in zip(df.game_id, df.player_id)])
            e = act - mins * df['rate_' + s].to_numpy()
            for kind in ('onoff', 'usage'):
                x = mins * df[f'{kind}_{s}'].to_numpy()
                gain = (x * e).sum() / (x * x).sum()
                row[f'{kind}_{s}'] = (float((x * e).sum() ** 2 / (x * x).sum()), float(gain))
        res[K] = {'n': len(df), **row}
        print(K, len(df), {k: (round(v[0], 1), round(v[1], 2)) for k, v in row.items()}, flush=True)
    return res


# ============================================================================ eval (the prereg bars)
def _ridge(X, y, lam):
    return np.linalg.solve(X.T @ X + np.eye(X.shape[1]) * lam, X.T @ y)


def clustered_t(d, groups):
    s = pd.Series(d).groupby(np.asarray(groups)).agg(['sum', 'count'])
    n = s['count'].sum()
    dbar = s['sum'].sum() / n
    u = s['sum'] - dbar * s['count']
    se = math.sqrt((u ** 2).sum()) / n
    return dbar / se if se > 0 else 0.0


BASE_IDX = {'actual': 0, 'frozen': 1, 'refit': 2}


def load_walk(path):
    rows = json.load(open(path))
    recs = []
    for gid, aid, season, pm, st in rows:
        recs.append({'game_id': gid, 'player_id': aid, 'season': season, 'pm': pm, **{f'{s}_{k}': st[s][i] for s in STATS for k, i in BASE_IDX.items()}})
    return pd.DataFrame(recs)


def eval_mode(rows_path, fit, test, base='refit', lam_scale=0.002, out_path=None, confirm_look=None):
    """Add-on over the incumbent walk rows (nba/scripts/dump_walk_rows.py): per stat, residual of the incumbent projection on the four F2 terms
    in stat units (minutes x shift; for shape, the minutes shift x the player's own rate), ridge, no free scale or constant, standardised on
    the fit season only. Same rows in both arms. Bars: prereg 'Bars' (RMSE parts here; log loss needs the shared price pipeline)."""
    if test == 2026 and not confirm_look:
        sys.exit('REFUSED: scoring 2025-26 is a logged look (prop-model-v4-prereg.md, experiment-log.md). Log the look, then pass --confirm-look N with the running count.')
    W = load_walk(rows_path)
    built, _ = build_many(sorted({fit, test}))
    F = pd.concat([built[s] for s in sorted({fit, test})], ignore_index=True).drop(columns=['season'])
    D = W.merge(F, on=['game_id', 'player_id'], how='inner')
    nW = int(W.season.isin([fit, test]).sum())
    print(f'walk rows in fit+test seasons {nW:,}  joined to F2 {len(D):,}  dropped {nW - len(D):,} (dropped from BOTH arms)')
    fitD, tstD = D[D.season == fit].copy(), D[D.season == test].copy()
    tip = pd.to_datetime(tstD.tip, utc=True)
    half = (tip > tip.quantile(0.5)).astype(int).values
    res, newproj, betas = {}, {}, {}
    for s in STATS:
        def X(d):
            rate = d['rate_' + s].fillna(0.0).to_numpy()
            pm = d['pm'].to_numpy()
            return np.column_stack([pm * d['onoff_' + s].to_numpy(), pm * d['usage_' + s].to_numpy(), pm * d['overlap_' + s].to_numpy(),
                                    d['shape_dmin'].to_numpy() * rate])
        Xf, Xt = X(fitD), X(tstD)
        sd = Xf.std(axis=0)
        sd[sd == 0] = 1.0
        Xf, Xt = Xf / sd, Xt / sd
        b0f, b0t = fitD[f'{s}_{base}'].to_numpy(), tstD[f'{s}_{base}'].to_numpy()
        yf, yt = fitD[f'{s}_actual'].to_numpy(), tstD[f'{s}_actual'].to_numpy()
        beta = _ridge(Xf, yf - b0f, len(Xf) * lam_scale)
        b1t = np.maximum(0.0, b0t + Xt @ beta)
        newproj[s], betas[s] = b1t, dict(zip(EVAL_NAMES, beta.tolist()))
        e0, e1 = b0t - yt, b1t - yt
        d = e0 ** 2 - e1 ** 2
        r = {'n': len(yt), 'rmse0': math.sqrt((e0 ** 2).mean()), 'rmse1': math.sqrt((e1 ** 2).mean()), 'mae0': np.abs(e0).mean(), 'mae1': np.abs(e1).mean(),
             'bias0': e0.mean(), 'bias1': e1.mean(), 'beta_per_sd': betas[s]}
        r['drmse_pct'] = 100 * (r['rmse1'] / r['rmse0'] - 1)
        r['t'] = clustered_t(d, tstD.game_id.values)
        for h in (0, 1):
            m = half == h
            rm0, rm1 = math.sqrt((e0[m] ** 2).mean()), math.sqrt((e1[m] ** 2).mean())
            r[f'h{h}_drmse_pct'] = 100 * (rm1 / rm0 - 1)
            r[f'h{h}_t'] = clustered_t(d[m], tstD.game_id.values[m])
        res[s] = r
    print(f'\nF2 add-on: fit {fit} ({len(fitD):,} rows), test {test} ({len(tstD):,} rows), base = {base}, ridge lambda = n*{lam_scale}')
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
    print('blended log loss vs close (third bar condition): NOT COMPUTED HERE (needs the shared ESPN close / Kalshi blend pipeline); projections are written for it.')
    print('add-on weights per fit-season sd of each term:', {s: {k: round(v, 4) for k, v in betas[s].items()} for s in STATS})
    out = out_path or os.path.join(OUTDIR, f'eval_fit{fit}_test{test}.json')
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
    sp.add_parser('calibrate-k')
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
        for s in a.seasons or [2022, 2023, 2024, 2025, 2026, 2027]:
            pr = parse_season(s, force=True)
            print(s, len(pr), 'games parsed', flush=True)
    elif a.cmd == 'build':
        seasons = a.seasons or [2023, 2024, 2025, 2026, 2027]
        built, _ = build_many(seasons)
        for s, df in built.items():
            df.to_csv(os.path.join(OUTDIR, f'f2_{s}.csv'), index=False)
            print(s, len(df), 'rows', flush=True)
    elif a.cmd == 'validate':
        seasons = a.seasons or [2023, 2024, 2025, 2026]
        v = validate(seasons)
        g = validate_game_level(seasons)
        for s in seasons:
            print(json.dumps({'season': s, **v[s], 'team_games_all_players_within_1min': g[s]}, indent=1, default=float))
    elif a.cmd == 'test':
        unit_checks()
        leak_test()
        same_tip_test()
        c, _ = coverage()
        print(json.dumps(c, indent=1, default=float))
    elif a.cmd == 'same-tip':
        same_tip_test()
    elif a.cmd == 'calibrate-k':
        calibrate_k()
    else:
        eval_mode(a.rows, a.fit, a.test, a.base, out_path=a.out, confirm_look=a.confirm_look)


if __name__ == '__main__':
    main()

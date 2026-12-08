#!/usr/bin/env python3
"""
Prop model V4, feature family F3 (injury-status history). docs/prop-model-v4-prereg.md fixes the definition; docs/prop-model-v4-f3.md
documents it.

Every column is STATE BEFORE the game. Two kinds of input, both stored files, no new pulls:
  (a) tonight's report: the injury-report status of every listed player from the LATEST snapshot at or before tip minus 30 minutes
      (nba_common.InjuryAsOf, the incumbent's own cutoff, build_prop_model_v2.walk). Reports exist from 2024-25 on only.
  (b) history: what happened in EARLIER games (the status each player carried at that game's own cutoff, and whether he played).
      A game's outcome joins the state only GLOBAL_LAG (3 h) after its tip, so a game never sees its own result or that of a game
      sharing its tip slot or still in progress (same rule as v4_f2_lineups.GLOBAL_LAG).
The target game's own box row never enters its row. Its own report (at the cutoff) does: that is the incumbent's information.

  build(season)            -> DataFrame keyed (game_id, team_id, player_id), one row per box row of the season, deterministic.
                              seasons before 2025 have no stored reports: empty frame (2023-24 is loaded only to warm the rotation state).
  python3 nba/scripts/v4_f3_injury_history.py build [SEASON ...]   write nba/raw/v4/f3/f3_<season>.csv
  python3 nba/scripts/v4_f3_injury_history.py test                 unit checks, leak tests, same-tip test, coverage
  python3 nba/scripts/v4_f3_injury_history.py calibrate-k          shrinkage pseudo-count check, FIT season 2024-25 only
  python3 nba/scripts/v4_f3_injury_history.py eval --rows WALK.json --fit 2025 --test 2025 --split     sanity, fit window only (60/40 time split of 2024-25)
  python3 nba/scripts/v4_f3_injury_history.py eval --rows WALK.json --fit 2025 --test 2026 --confirm-look N     THE LOOK (logged; not run here)
Seasons are the hoopR year (2025 = 2024-25, 2027 = the live 2026-27). Use nba/.venv/bin/python (pandas, numpy).
"""
import argparse, bisect, collections, copy, datetime as dt, json, math, os, sys
from collections import defaultdict, deque

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nba_common as C

RAW = os.path.join(HERE, '..', 'raw', 'hoopr')
OUTDIR = os.path.join(HERE, '..', 'raw', 'v4', 'f3')
FIRST_LOAD = 2024            # 2023-24: no reports, loaded only so the rotation (minutes) state is warm on opening night 2024-25
FIRST_REPORT = 2025          # the first season with stored reports
INDEX_FROM = 2022            # name -> athlete id index uses the same seasons as the incumbent (build_prop_model_v2.SEASONS)
STATS = ['pts', 'reb', 'ast', '3pm']

# ---- fixed constants, documented in docs/prop-model-v4-f3.md. None was set on 2025-26. ----
SOFT = ('Questionable', 'Probable', 'Doubtful')          # the statuses F3 learns a play rate for
RESTRICT = ('Out', 'Questionable', 'Probable', 'Doubtful')   # "listed" for the consecutive-listed count ('Available' is on the report but cleared)
PRIOR = {'Questionable': 0.39, 'Probable': 0.77, 'Doubtful': 0.07}   # league play rates when listed, raw over the FIT season 2024-25 only (coverage output); a start value until the league has data
PRIOR_N = 100.0      # pseudo-games behind PRIOR in the running league rate (a priori)
K_PLAYER = 5.0       # pseudo-games of the league rate mixed into every player's own rate at a status (see calibrate-k, fit season only)
MIN_ABS = 3          # an absence is 3 or more consecutive team games listed Out
RET_CAP = 10         # games played since return are counted to 10, then the return window is over
ROT_G, ROT_MIN, ROT_WIN, ROT_DAYS = 3, 15.0, 10, 30   # rotation player: 3+ games in memory, mean of last 10 played games >= 15 min, played in last 30 days
DAYS_CAP = 60
GLOBAL_LAG = dt.timedelta(hours=3)    # same completion lag as v4_f2_lineups.GLOBAL_LAG

ROW_COLS = ['st_q', 'st_p', 'st_d', 'st_avail', 'st_out', 'p_hist', 'n_hist', 'q_dev', 'q_pool', 'days_chg', 'lst_run', 'prev_out', 'prev_q',
            'ret_q', 'is_return', 'gsr', 'team_soft', 'team_soft_min', 'team_hard', 'opp_soft', 'opp_soft_min']


# ============================================================================ inputs
def load_inputs(upto):
    """Everything F3 reads, as plain structures. games: completed NBA games (nba_common.games), box: {gid: [rows]}, snap/day_times: the reports."""
    upto = max(upto, 2026)       # always the incumbent's file set (seasons 2022-2026 for the name index; both stored report files, which together
                                 # hold 2024-25 regular season plus 2025-26 and the May-June 2025 playoff days: reports_2026.jsonl has May 2025)
    seasons = list(range(INDEX_FROM, upto + 1))
    games = C.games(range(FIRST_LOAD, upto + 1))
    box, idx_rows, abbr2tid = defaultdict(list), [], {}
    for s in seasons:
        d = pd.read_csv(os.path.join(RAW, f'player_box_{s}.csv'),
                        usecols=['game_id', 'athlete_id', 'athlete_display_name', 'team_id', 'team_abbreviation', 'minutes', 'did_not_play'], low_memory=False)
        d = d[d.athlete_id.notna() & d.game_id.notna()]
        d = d.drop_duplicates(['game_id', 'athlete_id'])
        mins = pd.to_numeric(d.minutes, errors='coerce').fillna(0.0).values
        dnp = d.did_not_play.astype(str).str.lower().values
        for gid, aid, nm, tid, ab, m, dn in zip(d.game_id.values, d.athlete_id.values, d.athlete_display_name.values, d.team_id.values,
                                                d.team_abbreviation.values, mins, dnp):
            row = {'aid': int(aid), 'tid': int(tid), 'abbr': ab, 'name': nm, 'min': float(m), 'played': bool(dn != 'true' and m > 0)}
            idx_rows.append(row)
            if s >= FIRST_LOAD:
                box[int(gid)].append(row)
            abbr2tid[ab] = int(tid)
    pidx = {}
    for r in idx_rows:                                  # same construction as nba_common.player_index (later rows overwrite)
        pidx[(r['abbr'], C.name_key(r['name']))] = r['aid']
    inj = C.InjuryAsOf(list(range(FIRST_REPORT, upto + 1)), pidx)
    snap = {k: {t: dict(v) for t, v in reps.items()} for k, reps in inj.snap.items()}
    return _pack(games, box, snap, abbr2tid, inj.unmatched)


def _pack(games, box, snap, abbr2tid, unmatched=0):
    day_times = defaultdict(set)
    for (day, _), reps in snap.items():
        day_times[day].update(reps.keys())
    return {'games': games, 'box': dict(box), 'snap': snap, 'day_times': {d: sorted(v) for d, v in day_times.items()},
            'abbr2tid': abbr2tid, 'unmatched': unmatched}


# ============================================================================ state
class _P:
    __slots__ = ('team', 'last_status', 'run_start', 'lr', 'out_run', 'ret_games', 'hist', 'mins', 'last_played')

    def __init__(self):
        self.team, self.last_status, self.run_start = None, 'none', None
        self.lr, self.out_run, self.ret_games = 0, 0, None
        self.hist = {s: [0, 0] for s in SOFT}          # status -> [games he played, games listed at that status]
        self.mins, self.last_played = deque(maxlen=ROT_WIN), None


class _State:
    def __init__(self):
        self.p = {}                                     # aid -> _P
        self.roster = defaultdict(set)                  # team abbr -> aids whose current team it is
        self.lg = {s: [0, 0] for s in SOFT}             # league: status -> [played, listed]

    def pl(self, aid):
        if aid not in self.p:
            self.p[aid] = _P()
        return self.p[aid]

    def L(self, s):
        a, n = self.lg[s]
        return (a + PRIOR_N * PRIOR[s]) / (n + PRIOR_N)

    def p_hist(self, P, s, k=None):
        k = K_PLAYER if k is None else k
        h = P.hist[s] if P is not None else [0, 0]
        return (h[0] + k * self.L(s)) / (h[1] + k)

    def q_pool(self, P):
        if P is None:
            return 0.0
        num = sum(P.hist[s][0] - P.hist[s][1] * self.L(s) for s in SOFT)
        return num / (sum(P.hist[s][1] for s in SOFT) + K_PLAYER)


def _is_rot(P, tip):
    return (P is not None and len(P.mins) >= ROT_G and sum(P.mins) / len(P.mins) >= ROT_MIN and P.last_played is not None
            and (tip - P.last_played).total_seconds() <= ROT_DAYS * 86400)


def _contrib(S, P, status, tip):
    """(expected unavailable 0..1, minutes-weighted, hard-out flag) of a rotation player at a status."""
    if not _is_rot(P, tip):
        return 0.0, 0.0, 0.0
    if status == 'Out':
        u = 1.0
    elif status in SOFT:
        u = 1.0 - S.p_hist(P, status)
    else:
        return 0.0, 0.0, 0.0
    return u, u * (sum(P.mins) / len(P.mins)), 1.0 if status == 'Out' else 0.0


def _apply(S, pay, qpd_log):
    """The state learns one finished game (called only GLOBAL_LAG after its tip)."""
    for t in pay['teams']:
        ab, date = t['abbr'], pay['date']
        listed, rows = t['listed'], t['rows']        # rows: {aid: (played, minutes)}
        if t['has_rep']:
            for aid, s, h0, h1, L in t['qpd']:
                qpd_log.append((pay['season'], s, pay['gid'], pay['tip'], aid in rows and rows[aid][0], h0, h1, L))
        members = set(S.roster[ab]) | set(rows) | set(listed)
        for aid in members:
            P = S.pl(aid)
            if P.team != ab:
                if P.team is not None:
                    S.roster[P.team].discard(aid)
                P.team = ab
                S.roster[ab].add(aid)
            played = aid in rows and rows[aid][0]
            if played:
                P.mins.append(rows[aid][1])
                P.last_played = pay['tip']
            if not t['has_rep']:
                continue                              # no report at the cutoff: the status of this game is unknown, runs carry over
            s = listed.get(aid, 'none')
            if s != P.last_status or P.run_start is None:
                P.run_start = date
            if s in SOFT:
                P.hist[s][1] += 1
                P.hist[s][0] += int(played)
                S.lg[s][1] += 1
                S.lg[s][0] += int(played)
            P.lr = P.lr + 1 if s in RESTRICT else 0
            if s == 'Out':
                P.out_run += 1
                P.ret_games = None
            else:
                if P.out_run >= MIN_ABS:
                    P.ret_games = 0                   # this game is the return game; played games are counted below
                P.out_run = 0
                if P.ret_games is not None:
                    P.ret_games += int(played)
                    if P.ret_games >= RET_CAP:
                        P.ret_games = None
            P.last_status = s


def _tip_utc(g):
    return g['tip']


def _walk(I, season, K=None, qpd_log=None):
    """Replay the games in (tip, game id) order. Returns the rows for `season` as a list of dicts."""
    global K_PLAYER
    k_old = K_PLAYER
    if K is not None:
        K_PLAYER = K
    try:
        return _walk_inner(I, season, qpd_log if qpd_log is not None else [])
    finally:
        K_PLAYER = k_old


def _walk_inner(I, season, qpd_log):
    S, pending, out = _State(), [], []
    snap, dtimes, box = I['snap'], I['day_times'], I['box']
    for g in I['games']:
        rows_g = box.get(g['game_id'])
        if not rows_g:
            continue
        tip = g['tip']
        ready = sorted([x for x in pending if x[0] + GLOBAL_LAG <= tip], key=lambda x: (x[0], x[1]))
        if ready:
            pending[:] = [x for x in pending if x[0] + GLOBAL_LAG > tip]
            for _, _, pay in ready:
                _apply(S, pay, qpd_log)
        day = g['tip_et'].strftime('%Y-%m-%d')
        clk = (g['tip_et'] - dt.timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M')
        has_rep = g['season'] >= FIRST_REPORT and any(t <= clk for t in dtimes.get(day, ()))
        teams = {}
        for ab in (g['home'], g['away']):
            reps = snap.get((day, ab))
            listed = {}
            if has_rep and reps:
                ok = [t for t in reps if t <= clk]
                listed = reps[max(ok)] if ok else {}
            trows = {r['aid']: (r['played'], r['min']) for r in rows_g if r['abbr'] == ab}
            # team load from the state BEFORE this game and tonight's report
            tot, contrib = [0.0, 0.0, 0.0, 0.0], {}
            soft_n = 0.0
            for aid in S.roster[ab]:
                P = S.p.get(aid)
                u, um, hard = _contrib(S, P, listed.get(aid, 'none'), tip)
                if u:
                    contrib[aid] = (u, um, hard)
                    if hard:
                        tot[2] += 1
                    else:
                        tot[0] += u
                        tot[1] += um
            teams[ab] = {'listed': listed, 'rows': trows, 'tot': tot, 'contrib': contrib}
        for ab, opp in ((g['home'], g['away']), (g['away'], g['home'])):
            T, O = teams[ab], teams[opp]
            if g['season'] == season:
                for r in rows_g:
                    if r['abbr'] != ab:
                        continue
                    aid = r['aid']
                    P = S.p.get(aid)
                    cs = T['listed'].get(aid, 'none') if has_rep else None
                    d = {'game_id': g['game_id'], 'team_id': r['tid'], 'player_id': aid, 'tip': tip.strftime('%Y-%m-%dT%H:%MZ'), 'season': season,
                         'played': r['played'], 'rep_missing': 0 if has_rep else 1}
                    if not has_rep:
                        d.update({c: np.nan for c in ROW_COLS})
                        for c in ('st_q', 'st_p', 'st_d', 'st_avail', 'st_out'):
                            d[c] = 0
                    else:
                        d.update({'st_q': int(cs == 'Questionable'), 'st_p': int(cs == 'Probable'), 'st_d': int(cs == 'Doubtful'),
                                  'st_avail': int(cs == 'Available'), 'st_out': int(cs == 'Out')})
                        h = P.hist[cs] if (P is not None and cs in SOFT) else None
                        if cs in SOFT:
                            ph = S.p_hist(P, cs)
                            d['p_hist'], d['n_hist'], d['q_dev'] = ph, (h[1] if h else 0), ph - S.L(cs)
                        else:
                            d['p_hist'], d['n_hist'], d['q_dev'] = np.nan, 0, 0.0
                        d['q_pool'] = S.q_pool(P)
                        last = P.last_status if P is not None else 'none'
                        same = P is not None and P.run_start is not None and last == cs
                        d['days_chg'] = 0 if (P is not None and P.run_start is not None and last != cs) else (
                            min(DAYS_CAP, (g['tip_et'].date() - P.run_start).days) if same else DAYS_CAP)
                        d['lst_run'] = ((P.lr if P is not None else 0) + 1) if cs in RESTRICT else 0
                        d['prev_out'] = int(last == 'Out')
                        d['prev_q'] = int(last in ('Questionable', 'Doubtful'))
                        d['ret_q'] = int(last == 'Out' and cs in ('Questionable', 'Probable'))
                        ret_today = P is not None and P.out_run >= MIN_ABS and cs != 'Out'
                        d['is_return'] = int(ret_today)
                        d['gsr'] = 0 if ret_today else (P.ret_games if (P is not None and P.ret_games is not None) else RET_CAP)
                        own = T['contrib'].get(aid, (0.0, 0.0, 0.0))
                        d['team_soft'] = T['tot'][0] - (own[0] if not own[2] else 0.0)
                        d['team_soft_min'] = T['tot'][1] - (own[1] if not own[2] else 0.0)
                        d['team_hard'] = T['tot'][2] - own[2]
                        d['opp_soft'], d['opp_soft_min'] = O['tot'][0], O['tot'][1]
                    out.append(d)
        # queue this game's outcome; the payload carries tonight's cutoff statuses and the pre-game state values the play-rate check needs
        pay = {'gid': g['game_id'], 'tip': tip, 'date': g['tip_et'].date(), 'season': g['season'], 'teams': []}
        for ab in (g['home'], g['away']):
            T = teams[ab]
            qpd = []
            if has_rep:
                for aid, s in T['listed'].items():
                    if s in SOFT:
                        P = S.p.get(aid)
                        h = P.hist[s] if P else [0, 0]
                        qpd.append((aid, s, h[0], h[1], S.L(s)))
            pay['teams'].append({'abbr': ab, 'listed': T['listed'], 'rows': T['rows'], 'has_rep': has_rep, 'qpd': qpd})
        pending.append((tip, g['game_id'], pay))
    return out


COLS = ['game_id', 'team_id', 'player_id', 'tip', 'season', 'played', 'rep_missing'] + ROW_COLS
_CACHE = {}


def build(season, _inputs=None):
    """One row per box row of `season`, keyed (game_id, team_id, player_id). Deterministic. Seasons before 2025 have no stored reports: empty."""
    if season < FIRST_REPORT:
        return pd.DataFrame(columns=COLS)
    I = _inputs or _CACHE.setdefault(max(season, 2026), load_inputs(season))
    df = pd.DataFrame(_walk(I, season), columns=COLS)
    return df.sort_values(['tip', 'game_id', 'team_id', 'player_id'], kind='stable').reset_index(drop=True)


# ============================================================================ tests
def _eq(a, b, what, cols=None):
    k = ['game_id', 'team_id', 'player_id']
    a = a.sort_values(k).reset_index(drop=True)
    b = b.sort_values(k).reset_index(drop=True)
    if cols:
        a, b = a[k + cols], b[k + cols]
    assert len(a) == len(b), f'{what}: row count {len(a)} vs {len(b)}'
    pd.testing.assert_frame_equal(a, b, check_dtype=False, obj=what)


def _mk_game(gid, season, tip, home, away):
    tip = tip.replace(tzinfo=dt.timezone.utc)
    return {'game_id': gid, 'season': season, 'tip': tip, 'tip_et': C.et(tip), 'home': home, 'away': away}


def _synthetic():
    """Team AAA vs BBB, one game a day at 00:00 UTC (7 pm ET the evening before). Player 1 on AAA: Out games 1-4, Questionable game 5 (plays),
    Questionable game 6 (does not play), Probable game 7, none after. Player 2: Questionable in 1-3 and always plays. Player 3 (rotation): Out in game 7."""
    games, box, snap = [], {}, {}
    base = dt.datetime(2024, 11, 1, 0, 0)
    seq = {1: {1: 'Out', 2: 'Out', 3: 'Out', 4: 'Out', 5: 'Questionable', 6: 'Questionable', 7: 'Probable'}}
    played1 = {5: True, 6: False, 7: True, 8: True}
    for i in range(1, 9):
        tip = base + dt.timedelta(days=i - 1)
        g = _mk_game(900 + i, 2025, tip, 'AAA', 'BBB')
        games.append(g)
        day = g['tip_et'].strftime('%Y-%m-%d')
        stat = {}
        if i in seq[1]:
            stat[1] = seq[1][i]
        if i <= 3 or i == 8:
            stat[2] = 'Questionable'
        if i == 7:
            stat[3] = 'Out'
        snap[(day, 'AAA')] = {day + 'T17:00': stat}
        rows = [{'aid': 1, 'tid': 1, 'abbr': 'AAA', 'name': 'a', 'min': 30.0, 'played': played1.get(i, False)},
                {'aid': 2, 'tid': 1, 'abbr': 'AAA', 'name': 'b', 'min': 28.0, 'played': True}]
        if i != 7:
            rows.append({'aid': 3, 'tid': 1, 'abbr': 'AAA', 'name': 'c', 'min': 30.0, 'played': True})
        rows.append({'aid': 9, 'tid': 2, 'abbr': 'BBB', 'name': 'z', 'min': 30.0, 'played': True})
        box[g['game_id']] = [r for r in rows if r['played'] or r['aid'] in (1, 9)]
        for r in box[g['game_id']]:
            pass
    return _pack(games, box, snap, {'AAA': 1, 'BBB': 2})


def unit_checks():
    I = _synthetic()
    # the synthetic "game 7 box" lacks player 3 on purpose; player 3 needs rotation minutes (3 games, mean >= 15) before game 7: ok (games 1 to 6)
    df = pd.DataFrame(_walk(I, 2025))
    r = df[df.player_id == 1].set_index('game_id')
    # game 5 (901+4=905): first non-Out status after a 4-game Out run, status Questionable
    g5 = r.loc[905]
    assert g5.st_q == 1 and g5.prev_out == 1 and g5.ret_q == 1 and g5.is_return == 1 and g5.gsr == 0 and g5.lst_run == 5, g5.to_dict()
    assert g5.days_chg == 0                                   # status changed Out -> Questionable today
    # game 6: second Questionable, he played in 5: 1 game since return; q history = 1 played of 1 listed
    g6 = r.loc[906]
    assert g6.st_q == 1 and g6.gsr == 1 and g6.ret_q == 0 and g6.days_chg == 1 and g6.lst_run == 6 and g6.n_hist == 1
    # hand-computed shrinkage at game 6. lag: game 5 is 1 day earlier so it IS applied. league Q after games 1-5: player 2 listed Q in 1,2,3 (3 plays),
    # player 1 listed Q in 5 (1 play) -> played 4 of 4. L = (4 + 100*0.55)/(4+100) = 59/104
    L = (4 + PRIOR_N * PRIOR['Questionable']) / (4 + PRIOR_N)
    exp = (1 + K_PLAYER * L) / (1 + K_PLAYER)
    assert abs(g6.p_hist - exp) < 1e-12, (g6.p_hist, exp)
    assert abs(g6.q_dev - (exp - L)) < 1e-12
    # game 7 Probable: his Q record is now 1 of 2 (he missed game 6); game 8 not listed: lst_run 0, days_chg 1 (Probable run started game 7)
    g7, g8 = r.loc[907], df[(df.player_id == 1) & (df.game_id == 908)].iloc[0]
    assert g7.st_p == 1 and g7.prev_q == 1 and g7.gsr == 1 and g7.lst_run == 7
    assert g8.st_q == 0 and g8.lst_run == 0 and g8.days_chg == 0 and g8.gsr == 2
    # team load: player 3 is Out in game 7 (rotation: 6 games, 30 min), player 2 was never soft after game 3
    p2 = df[(df.player_id == 2) & (df.game_id == 907)].iloc[0]
    assert p2.team_hard == 1 and p2.team_soft == 0, p2.to_dict()
    p3 = df[(df.player_id == 3) & (df.game_id == 905)].iloc[0]
    # at game 5 player 1 is Questionable: u = 1 - p_hist (no history, league rate) ; player 1's mins carry only played games (none before 5): not rotation
    assert p3.team_soft == 0
    # game 8: player 2 (rotation, mean 28 min, Q record 3 of 3) is Questionable. Player 3 sees his expected absence; player 2 never counts himself.
    L8 = (4 + PRIOR_N * PRIOR['Questionable']) / (5 + PRIOR_N)        # league Q after games 1-6: players 2 (3 of 3) and 1 (1 of 1, then 0 of 1) = 4 of 5
    u = 1 - (3 + K_PLAYER * L8) / (3 + K_PLAYER)
    q3 = df[(df.player_id == 3) & (df.game_id == 908)].iloc[0]
    q2 = df[(df.player_id == 2) & (df.game_id == 908)].iloc[0]
    assert abs(q3.team_soft - u) < 1e-12 and abs(q3.team_soft_min - u * 28.0) < 1e-12, (q3.team_soft, u)
    assert q2.team_soft == 0 and q2.st_q == 1 and q2.n_hist == 3
    print('unit checks: ok')


def _scramble(I, g, rng):
    """Copy of the inputs with every outcome and report that must NOT matter for game g's rows scrambled: all later games (box, reports,
    status) and g's own box (played flags and minutes), plus g's later-than-cutoff snapshots."""
    J = {'games': I['games'], 'box': {k: [dict(r) for r in v] for k, v in I['box'].items()}, 'snap': copy.deepcopy(I['snap']),
         'abbr2tid': I['abbr2tid'], 'unmatched': 0}
    key = (g['tip'], g['game_id'])
    lag_ok = lambda x: x['tip'] + GLOBAL_LAG <= g['tip']
    for x in I['games']:
        if (x['tip'], x['game_id']) < key and lag_ok(x):
            continue
        # game x is g itself, a later game, a same-tip sibling, or finished within the lag: outcome randomised
        for r in J['box'].get(x['game_id'], []):
            r['played'] = bool(rng.rand() < 0.5)
            r['min'] = float(rng.uniform(0, 40)) if r['played'] else 0.0
    day = g['tip_et'].strftime('%Y-%m-%d')
    clk = (g['tip_et'] - dt.timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M')
    stat = ['Out', 'Questionable', 'Probable', 'Doubtful', 'Available']
    for (d, ab), reps in J['snap'].items():
        for t in list(reps):
            late = d > day or (d == day and t > clk)            # snapshots after g's cutoff (g's own later snapshots and every later day)
            if late:
                reps[t] = {a: stat[int(rng.randint(len(stat)))] for a in reps[t]}
    return _pack(I['games'], J['box'], J['snap'], I['abbr2tid'])


def leak_test(seasons=(2025, 2026), cuts=6):
    """Rows for game g (and every row before it) must be identical when everything the rows may not see is scrambled: g's own played flags and
    minutes, every later game's outcome and report, same-tip siblings' outcomes, g's snapshots after its cutoff. Also truncation: delete every
    game after g and the rows through g must be identical."""
    rng = np.random.RandomState(3)
    I = load_inputs(max(seasons))
    n = 0
    for season in seasons:
        full = pd.DataFrame(_walk(I, season), columns=COLS)
        gs = [g for g in I['games'] if g['season'] == season and g['game_id'] in I['box']]
        pick = sorted(set(rng.choice(len(gs), size=cuts, replace=False).tolist() + [len(gs) // 2, len(gs) - 2]))
        for ci in pick:
            g = gs[ci]
            J = _scramble(I, g, rng)
            sc = pd.DataFrame(_walk(J, season), columns=COLS)
            upto = full[full.tip <= g['tip'].strftime('%Y-%m-%dT%H:%MZ')]
            ref = upto[~((upto.tip == g['tip'].strftime('%Y-%m-%dT%H:%MZ')) & (upto.game_id > g['game_id']))]
            fcols = [c for c in COLS if c not in ('played',)]
            # rows of g and every EARLIER game: features unchanged (their own 'played' labels are not features)
            cur = sc[sc.game_id.isin(ref.game_id)]
            rg = ref[ref.game_id == g['game_id']]
            cg = cur[cur.game_id == g['game_id']]
            _eq(rg, cg, f'scramble {season} game {g["game_id"]}', cols=[c for c in fcols if c not in ('tip', 'season', 'game_id', 'team_id', 'player_id')])
            # truncation: drop every game after g (by (tip, id)), rows through g identical (including earlier rows)
            keep = {x['game_id'] for x in I['games'] if (x['tip'], x['game_id']) <= (g['tip'], g['game_id'])}
            T = _pack([x for x in I['games'] if x['game_id'] in keep], {k: v for k, v in I['box'].items() if k in keep}, I['snap'], I['abbr2tid'])
            tr = pd.DataFrame(_walk(T, season), columns=COLS)
            tr = tr[tr.game_id.isin(keep)]
            full_k = full[full.game_id.isin(keep)]
            _eq(full_k, tr, f'truncate {season} at game {g["game_id"]}')
            # sensitivity: the scramble must reach later games, or the identity above proves nothing
            later = full[full.tip > g['tip'].strftime('%Y-%m-%dT%H:%MZ')]
            later_s = sc[sc.tip > g['tip'].strftime('%Y-%m-%dT%H:%MZ')]
            if len(later) and ci in (pick[len(pick) // 2],):
                dif = np.nanmax(np.abs(later[ROW_COLS].to_numpy(dtype=float) - later_s[ROW_COLS].to_numpy(dtype=float)))
                assert dif > 0, 'scramble did not reach later games (vacuous test)'
                print(f'  sensitivity: max later-game feature shift after scramble at game {g["game_id"]} = {dif:.3g}')
            n += 1
        print(f'leak test {season}: {len(pick)} cut points, scramble + truncation identical', flush=True)
    print(f'leak test: PASS ({n} cut points)')


def same_tip_test(season=2026):
    """Games sharing a tip slot (and games that tipped within GLOBAL_LAG before) must not see each other's outcome. Take a tip slot with 3 or more
    games; for one game in it, scramble the played flags and minutes of its siblings and of every game within the lag before it, and require its
    rows to be identical to the unmodified walk. The scramble must reach LATER games (otherwise the test is vacuous)."""
    I = load_inputs(season)
    gs = [g for g in I['games'] if g['season'] == season and g['game_id'] in I['box']]
    slots = defaultdict(list)
    for g in gs:
        slots[g['tip']].append(g)
    tip = max((t for t, v in slots.items() if len(v) >= 3), key=lambda t: len(slots[t]))
    sib = slots[tip]
    tg = sib[-1]                                            # the last-sorted sibling: all the others sort before it
    group = {x['game_id'] for x in gs if tg['tip'] - GLOBAL_LAG < x['tip'] <= tg['tip'] and x['game_id'] != tg['game_id']}
    assert len(group) >= 2
    rng = np.random.RandomState(1)
    J = {'games': I['games'], 'box': {k: [dict(r) for r in v] for k, v in I['box'].items()}, 'snap': I['snap'], 'day_times': I['day_times'],
         'abbr2tid': I['abbr2tid'], 'unmatched': 0}
    for gid in group:
        for r in J['box'][gid]:
            r['played'] = bool(rng.rand() < 0.5)
            r['min'] = float(rng.uniform(0, 40)) if r['played'] else 0.0
    base = pd.DataFrame(_walk(I, season), columns=COLS)
    mod = pd.DataFrame(_walk(J, season), columns=COLS)
    a = base[base.game_id == tg['game_id']]
    b = mod[mod.game_id == tg['game_id']]
    fc = [c for c in COLS if c not in ('tip', 'season', 'game_id', 'team_id', 'player_id', 'played')]
    _eq(a, b, f'same-tip game {tg["game_id"]}', cols=fc)
    later_a, later_b = base[base.tip > tg['tip'].strftime('%Y-%m-%dT%H:%MZ')], mod[mod.tip > tg['tip'].strftime('%Y-%m-%dT%H:%MZ')]
    reach = float(np.nanmax(np.abs(later_a[fc].to_numpy(dtype=float) - later_b[fc].to_numpy(dtype=float))))
    print(f'same-tip test game {tg["game_id"]}: tip slot of {len(sib)} games, {len(group)} siblings or in-lag games scrambled, rows identical '
          f'({len(a)} rows x {len(fc)} cols); max later-game feature shift {reach:.3g}')
    assert reach > 0, 'vacuous: scramble did not reach later games'


def coverage(seasons=(2025, 2026, 2027)):
    I = load_inputs(max(seasons))
    out = {}
    for s in seasons:
        df = pd.DataFrame(_walk(I, s), columns=COLS)
        if not len(df):
            out[s] = {'rows': 0}
            continue
        done = df[df.rep_missing == 0]
        qpd = []
        _walk(I, s, qpd_log=qpd)
        q = pd.DataFrame(qpd, columns=['season', 's', 'gid', 'tip', 'played', 'h0', 'h1', 'L'])
        q = q[q.season == s]
        out[s] = {'rows': len(df), 'rep_missing_share': round(float(df.rep_missing.mean()), 4), 'st_q_share': round(float(done.st_q.mean()), 4),
                  'st_p_share': round(float(done.st_p.mean()), 4), 'st_avail_share': round(float(done.st_avail.mean()), 4),
                  'q_rows_with_own_hist(n_hist>=1)': round(float((done[done.st_q == 1].n_hist >= 1).mean()), 4),
                  'median_n_hist_given_Q': float(done[done.st_q == 1].n_hist.median()),
                  'is_return_rows': int(done.is_return.sum()), 'team_soft_mean': round(float(done.team_soft.mean()), 3),
                  'team_hard_mean': round(float(done.team_hard.mean()), 3), 'raw_play_rate_listed': {k: [round(float(v.played.mean()), 3), len(v)] for k, v in q.groupby('s')}}
        out[s]['games_with_box'] = len({g['game_id'] for g in I['games'] if g['season'] == s and g['game_id'] in I['box']})
    out['unmatched_report_rows'] = I['unmatched']
    for k, v in out.items():
        print(k, v)
    return out


def calibrate_k(grid=(0.5, 1, 2, 3, 5, 8, 15, 40, 1e9)):
    """Which pseudo-count K makes the player's shrunk play rate best predict whether a listed Q / P / D player plays? Scored ONLY on the fit season
    2024-25 (never 2025-26): walk-forward, each listing is predicted from earlier games only. Log loss per K and the league-rate-only baseline (K = 1e9)."""
    I = load_inputs(2025)
    qpd = []
    _walk(I, 2025, qpd_log=qpd)
    q = pd.DataFrame(qpd, columns=['season', 's', 'gid', 'tip', 'played', 'h0', 'h1', 'L'])
    q = q[q.season == 2025]
    y = q.played.astype(float).values
    res = {}
    for K in grid:
        p = np.clip((q.h0.values + K * q.L.values) / (q.h1.values + K), 1e-4, 1 - 1e-4)
        ll = float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
        res[K] = ll
        print(f'K = {K:>8g}  log loss {ll:.5f}  (n = {len(q)}; league-rate-only is K = 1e9)')
    return res


# ============================================================================ eval (the prereg bars as a ridge add-on over the incumbent rows)
EVAL_FEATS = ['rep_missing', 'st_q', 'st_p', 'st_avail', 'q_dev', 'q_pool', 'days_chg', 'lst_run', 'prev_out', 'prev_q', 'ret_q', 'is_return', 'gsr',
              'team_soft', 'team_soft_min', 'team_hard', 'opp_soft', 'opp_soft_min']
BASE_IDX = {'actual': 0, 'frozen': 1, 'refit': 2}


def _ridge(X, y, lam):
    return np.linalg.solve(X.T @ X + np.eye(X.shape[1]) * lam, X.T @ y)


def clustered_t(d, groups):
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


def eval_mode(rows_path, fit, test, base='refit', lam_scale=0.002, out_path=None, confirm_look=None, split=False):
    if test == 2026 and not confirm_look:
        sys.exit('REFUSED: scoring 2025-26 is a logged look (prop-model-v4-prereg.md, experiment-log.md). Log the look, then pass --confirm-look N with the running count.')
    if split and (fit != 2025 or test != 2025):
        sys.exit('--split is the fit-window sanity run: --fit 2025 --test 2025 only')
    if fit < FIRST_REPORT:
        sys.exit('F3 has no injury reports before 2024-25 (season 2025): fit must be 2025 or later')
    W = load_walk(rows_path)
    F = pd.concat([build(s) for s in sorted({fit, test})], ignore_index=True).drop(columns=['played'])
    F = F.drop_duplicates(['game_id', 'player_id'])
    D = W.merge(F.drop(columns=['season']), on=['game_id', 'player_id'], how='inner')
    D = D.merge(W[['game_id', 'player_id', 'season']].drop_duplicates(), on=['game_id', 'player_id'], how='left', suffixes=('', '_w')) if 'season' not in D else D
    nW = int(W.season.isin([fit, test]).sum())
    print(f'walk rows in fit+test seasons {nW:,}  joined to F3 {len(D):,}  dropped {nW - len(D):,} (rows without a feature row are dropped from BOTH arms)')
    if split:   # fit window only: first 60 percent of 2024-25 by tip time fits, the last 40 percent scores
        D = D[D.season == fit].copy()
        cut = pd.to_datetime(D.tip, utc=True).quantile(0.6)
        tp = pd.to_datetime(D.tip, utc=True)
        fitD, tstD = D[tp <= cut].copy(), D[tp > cut].copy()
    else:
        fitD, tstD = D[D.season == fit].copy(), D[D.season == test].copy()
    if not len(fitD) or not len(tstD):
        sys.exit(f'no rows for fit {fit} or test {test}')
    mu_, sd_ = fitD[EVAL_FEATS].mean(), fitD[EVAL_FEATS].std().replace(0, 1.0).fillna(1.0)
    Z = lambda d: ((d[EVAL_FEATS] - mu_) / sd_).fillna(0.0).values
    Zf, Zt = Z(fitD), Z(tstD)
    tip = pd.to_datetime(tstD.tip, utc=True)
    half = (tip > tip.quantile(0.5)).astype(int).values
    res, newproj = {}, {}
    for s in STATS:
        b0f, b0t = fitD[f'{s}_{base}'].values, tstD[f'{s}_{base}'].values
        yf, yt = fitD[f'{s}_actual'].values, tstD[f'{s}_actual'].values
        Xf, Xt = Zf * b0f[:, None], Zt * b0t[:, None]
        beta = _ridge(Xf, yf - b0f, lam=len(Xf) * lam_scale)
        b1t = np.maximum(0.0, b0t + Xt @ beta)
        newproj[s] = b1t
        e0, e1 = b0t - yt, b1t - yt
        d = e0 ** 2 - e1 ** 2
        r = {'n': len(yt), 'rmse0': math.sqrt((e0 ** 2).mean()), 'rmse1': math.sqrt((e1 ** 2).mean()), 'mae0': np.abs(e0).mean(), 'mae1': np.abs(e1).mean(),
             'bias0': e0.mean(), 'bias1': e1.mean(), 'top': sorted(zip(EVAL_FEATS, beta), key=lambda x: -abs(x[1]))[:4]}
        r['drmse_pct'] = 100 * (r['rmse1'] / r['rmse0'] - 1)
        r['t'] = clustered_t(d, tstD.game_id.values)
        for h in (0, 1):
            m = half == h
            rm0, rm1 = math.sqrt((e0[m] ** 2).mean()), math.sqrt((e1[m] ** 2).mean())
            r[f'h{h}_drmse_pct'] = 100 * (rm1 / rm0 - 1)
            r[f'h{h}_t'] = clustered_t(d[m], tstD.game_id.values[m])
        res[s] = r
    kind = 'SPLIT of the fit season (sanity only, never a verdict)' if split else f'test {test}'
    print(f'\nF3 add-on: fit {fit} ({len(fitD):,} rows), {kind} ({len(tstD):,} rows), base = {base}, ridge lambda = n*{lam_scale}')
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
        verdict[s] = {'rmse_bar': good, 'others_ok': worst_other <= 0.3, 'worst_other_pct': worst_other}
    rmse_pass = any(v['rmse_bar'] and v['others_ok'] for v in verdict.values())
    print('\nprereg bar, RMSE parts:', 'PASS (RMSE parts only)' if rmse_pass else 'FAIL', {s: v for s, v in verdict.items()})
    print('blended log loss vs close (third bar condition): NOT COMPUTED HERE; v4_eval_price.py scores it from the candidate JSON.')
    print('top add-on terms:', {s: [(k, round(v, 4)) for k, v in res[s]['top']] for s in STATS})
    out = out_path or os.path.join(OUTDIR, f'f3_cand_fit{fit}_test{test}{"_split" if split else ""}.json')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    dump = {'fit': fit, 'test': test, 'base': base, 'confirm_look': confirm_look, 'split': split,
            'stats': {s: {k: v for k, v in res[s].items() if k != 'top'} for s in STATS}, 'verdict_rmse_parts': verdict, 'rmse_pass': rmse_pass,
            'log_loss': 'not computed', 'projections': {'game_id': tstD.game_id.tolist(), 'player_id': tstD.player_id.tolist(),
                                                        **{s: np.round(newproj[s], 4).tolist() for s in STATS}}}
    json.dump(dump, open(out, 'w'), default=float)
    print('wrote', os.path.relpath(out))
    return res


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    b = sp.add_parser('build'); b.add_argument('seasons', nargs='*', type=int)
    sp.add_parser('test'); sp.add_parser('calibrate-k')
    e = sp.add_parser('eval')
    e.add_argument('--rows', required=True); e.add_argument('--fit', type=int, required=True); e.add_argument('--test', type=int, required=True)
    e.add_argument('--base', default='refit', choices=list(BASE_IDX)[1:]); e.add_argument('--confirm-look', type=int, default=None)
    e.add_argument('--out'); e.add_argument('--split', action='store_true')
    a = ap.parse_args()
    if a.cmd == 'build':
        os.makedirs(OUTDIR, exist_ok=True)
        for s in a.seasons or [2025, 2026]:
            df = build(s)
            df.to_csv(os.path.join(OUTDIR, f'f3_{s}.csv'), index=False)
            print(s, len(df), 'rows', flush=True)
    elif a.cmd == 'test':
        unit_checks(); leak_test(); same_tip_test(); coverage()
    elif a.cmd == 'calibrate-k':
        calibrate_k()
    else:
        eval_mode(a.rows, a.fit, a.test, a.base, out_path=a.out, confirm_look=a.confirm_look, split=a.split)


if __name__ == '__main__':
    main()

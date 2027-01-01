#!/usr/bin/env python3
"""
Empirical calibration & out-of-sample validation of Granular Impact prop slopes.

Fit window:  2024-25 player-games (using strictly 2023-24 granular impact prior)
Holdout:     2025-26 player-games (using strictly 2023-25 granular impact prior)

For each regular-season game:
  - Baseline expected stat mu0 = actual_min * player_prior_ewma_rate (strictly earlier games) * the live model's own opponent term
    (opponent vs position group, build_prop_model_v2.Context.opp_factor, at the stacker's weight). The live projection already carries that
    term, so a slope fit without it counts part of the same matchup twice (fixed 2027-01-01). Steals, blocks and turnovers have no such
    term live, so their baseline is the rate alone.
  - Opponent active-lineup environment uses ONLY opponent players who dressed weighted by
    their prior EWMA minutes (pregame rotation weights, zero in-game minutes leakage).
  - Fits slope beta_s on 2024-25 residuals: (y - mu0) ~ (mu0 * idx_s), then evaluates
    out-of-sample on 2025-26 (paired MSE reduction, game-clustered t-stat, and random-opponent control).

Writes nba/data/granular_terms.json.

Usage:
  nba/.venv/bin/python nba/scripts/build_granular_terms.py
"""
import datetime as dt
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_granular_impact as GI
import granular_props as GP
from build_minutes_model import group as pos_group
from build_prop_model_v2 import A_DEF, DEF_N0

RAW = os.path.join(HERE, '..', 'raw', 'hoopr')
OUT = os.path.join(HERE, '..', 'data', 'granular_terms.json')

STATS = ('pts', 'reb', 'ast', '3pm', 'stl', 'blk', 'tov')
BOX_COL = {
    'pts': 'points',
    'reb': 'rebounds',
    'ast': 'assists',
    '3pm': 'three_point_field_goals_made',
    'stl': 'steals',
    'blk': 'blocks',
    'tov': 'turnovers',
}
EWMA_DECAY = 0.97
MIN_PRIOR_MIN = 150.0
MIN_GAME_MIN = 10.0
_V2 = os.path.join(HERE, '..', 'data', 'prop_model_v2.json')


def opp_weights():
    """{stat: the live stacker's weight on the opponent-vs-position term}; a stat with no stacker has none."""
    return {s: float(v['beta'][0]) for s, v in json.load(open(_V2))['stacker'].items()}


class OppFactor:
    """Opponent vs position group, actual / expected, the same update and shrink as build_prop_model_v2.Context (opp_factor)."""
    def __init__(self):
        self.d = {}

    def get(self, team, pos, s):
        x = self.d.get((team, pos, s))
        if not x or not x[1]:
            return 1.0
        return 1.0 + (x[0] / x[1] - 1.0) * x[2] / (x[2] + DEF_N0)

    def update(self, team, pos, s, a, e):
        if e <= 0.5:
            return
        x = self.d.get((team, pos, s))
        self.d[(team, pos, s)] = [a, e, 1] if x is None else [x[0] + A_DEF * (a - x[0]), x[1] + A_DEF * (e - x[1]), x[2] + 1]


def fit_prior_gi(seasons):
    """Fit granular impact strictly on `seasons` using pre-tuned CV lambdas (fast, ~10s)."""
    recs, pmeta = [], {}
    max_s = max(seasons)
    weights = {s: 0.75 ** (max_s - s) for s in seasons}
    for s in sorted(seasons):
        d = GI.parse_season(s)
        recs.extend(d['records'])
        pmeta.update(d['pmeta'])
    res = GI.fit_all(recs, pmeta, season_weights=weights, fixed_lams=GI.DEFAULT_CV_LAMS)
    by_id = {str(r['id']): r for r in res['rows']}
    return by_id, res['league_base']


def build_prior_shot_diet(seasons):
    """Build strictly prior-season player shot-zone & assist-location mix from cached PBP stints/diet."""
    # Use hoopR PBP directly for prior seasons via build_diet_defense.read/aggregate
    import build_diet_defense as DD
    pl = defaultdict(lambda: {'fga': 0, 'ast': 0, 'zone': defaultdict(int), 'ast_share': defaultdict(int)})
    for s in seasons:
        path = os.path.join(RAW, f'pbp_{s}.csv')
        shots, maxp, _ = DD.read(path)
        for (_, _, pid, _, _, _, z, _, al, aid, _, _, _, _) in shots:
            p = pl[str(pid)]
            p['fga'] += 1
            p['zone'][z] += 1
            if al and aid:
                q = pl[str(aid)]
                q['ast'] += 1
                q['ast_share'][al] += 1
    out = {}
    for pid, p in pl.items():
        n = p['fga']
        a = p['ast']
        out[pid] = {
            'fga': n,
            'ast': a,
            'zone': {k: p['zone'][k] / n for k in ('ra', 'paint', 'mid', 'c3', 'ab3')} if n > 0 else {},
            'ast_share': {k: p['ast_share'][k] / a for k in ('rim', 'smid', 'lmid', 'c3', 'arc3')} if a > 0 else {},
        }
    return out


def collect_season_rows(season, prior_seasons, prior_gi, lb, prior_diet):
    """Walk `season` regular-season games chronologically, emitting (gid, stat, y, mu0, idx, idx_ctrl)."""
    # Warm-start player per-minute EWMA rates & minutes from prior_seasons
    ew_min = defaultdict(float)        # decayed minutes sum (for rate denominator)
    ew_stat = {s: defaultdict(float) for s in STATS}
    ew_mpg_num = defaultdict(float)
    ew_mpg_den = defaultdict(float)
    opp_w, opp_f = opp_weights(), OppFactor()

    def feed_opp(day_df):
        acc = defaultdict(lambda: [0.0, 0.0])
        for r in day_df.itertuples(index=False):
            pid = int(r.athlete_id)
            if ew_min[pid] < 1.0:
                continue
            for s in opp_w:
                c = acc[(int(r.game_id), int(r.opponent_team_id), pos_group(r.athlete_position_abbreviation), s)]
                c[0] += float(getattr(r, BOX_COL[s]))
                c[1] += ew_stat[s][pid] / ew_min[pid] * float(r.minutes)
        for (_, tid, pos, s), (a, e) in acc.items():
            opp_f.update(tid, pos, s, a, e)

    def load_box(yr):
        cols = ['season_type', 'game_id', 'game_date', 'team_id', 'opponent_team_id',
                'athlete_id', 'athlete_position_abbreviation', 'minutes', 'did_not_play'] + list(BOX_COL.values())
        df = pd.read_csv(os.path.join(RAW, f'player_box_{yr}.csv'), usecols=cols, low_memory=False)
        df = df[(df.season_type == 2) & df.athlete_id.notna() & df.minutes.notna() & (df.minutes > 0)].copy()
        return df.sort_values(['game_date', 'game_id'])

    for ps in sorted(prior_seasons):
        for _, dfp in load_box(ps).groupby('game_date', sort=True):
            feed_opp(dfp)
            for r in dfp.itertuples(index=False):
                pid = int(r.athlete_id)
                m = float(r.minutes)
                ew_min[pid] = EWMA_DECAY * ew_min[pid] + m
                ew_mpg_num[pid] = 0.92 * ew_mpg_num[pid] + m
                ew_mpg_den[pid] = 0.92 * ew_mpg_den[pid] + 1.0
                for s in STATS:
                    v = float(getattr(r, BOX_COL[s]))
                    ew_stat[s][pid] = EWMA_DECAY * ew_stat[s][pid] + v

    df = load_box(season)
    rows_by_stat = {s: [] for s in STATS}
    rng = np.random.default_rng(2026 + season)

    # Group by date so games on the same day never see each other
    for gdate, day_df in df.groupby('game_date', sort=True):
        # Pre-compute each team's active dressed lineup weighted by prior EWMA mpg (pregame!)
        team_env_by_game = {}
        all_envs = []
        for (gid, tid), gdf in day_df.groupby(['game_id', 'team_id'], sort=False):
            opp_m = {}
            for pid in gdf.athlete_id.astype(int):
                if ew_mpg_den[pid] > 0:
                    opp_m[pid] = ew_mpg_num[pid] / ew_mpg_den[pid]
                else:
                    opp_m[pid] = 12.0
            env = GP.opp_env(prior_gi, opp_m)
            team_env_by_game[(int(gid), int(tid))] = env
            if env is not None:
                all_envs.append((int(tid), env))

        # Score every player-game on this date using strictly prior state
        for r in day_df.itertuples(index=False):
            gid = int(r.game_id)
            pid = int(r.athlete_id)
            opp_tid = int(r.opponent_team_id)
            m = float(r.minutes)
            if m < MIN_GAME_MIN or ew_min[pid] < MIN_PRIOR_MIN:
                continue
            env = team_env_by_game.get((gid, opp_tid))
            if env is None:
                continue
            # Random other team's active lineup on the same night as placebo control
            other_envs = [e for t, e in all_envs if t != opp_tid]
            ctrl_env = other_envs[int(rng.integers(len(other_envs)))] if other_envs else None
            dp = prior_diet.get(str(pid))
            for s in STATS:
                rate = ew_stat[s][pid] / ew_min[pid]
                mu0 = m * rate
                if s in opp_w:
                    mu0 *= 1.0 + opp_w[s] * (opp_f.get(opp_tid, pos_group(r.athlete_position_abbreviation), s) - 1.0)
                if mu0 <= 0.05:
                    continue
                idx = GP.granular_idx(s, env, diet_p=dp, lb=lb)
                idx_c = GP.granular_idx(s, ctrl_env, diet_p=dp, lb=lb) if ctrl_env else None
                if idx is None:
                    continue
                y = float(getattr(r, BOX_COL[s]))
                rows_by_stat[s].append((gid, y, mu0, idx, idx_c if idx_c is not None else 0.0))

        # Update EWMA state AFTER all games on `gdate` finish
        feed_opp(day_df)
        for r in day_df.itertuples(index=False):
            pid = int(r.athlete_id)
            m = float(r.minutes)
            ew_min[pid] = EWMA_DECAY * ew_min[pid] + m
            ew_mpg_num[pid] = 0.92 * ew_mpg_num[pid] + m
            ew_mpg_den[pid] = 0.92 * ew_mpg_den[pid] + 1.0
            for s in STATS:
                v = float(getattr(r, BOX_COL[s]))
                ew_stat[s][pid] = EWMA_DECAY * ew_stat[s][pid] + v

    return rows_by_stat


def fit_slope(rows, clip=(0.85, 1.15)):
    """Fit slope beta on residual (y - mu0) = beta * (mu0 * idx), with game-clustered SE."""
    gids = np.array([r[0] for r in rows], dtype=np.int64)
    y = np.array([r[1] for r in rows], dtype=np.float64)
    mu0 = np.array([r[2] for r in rows], dtype=np.float64)
    idx = np.array([r[3] for r in rows], dtype=np.float64)
    x = mu0 * idx
    res = y - mu0
    denom = float(np.dot(x, x))
    beta = float(np.dot(x, res) / denom) if denom > 1e-9 else 0.0
    # Clustered SE by game_id
    e = res - beta * x
    cl = defaultdict(float)
    for g, xi, ei in zip(gids, x, e):
        cl[int(g)] += xi * ei
    G = len(cl)
    var_b = (G / max(G - 1, 1)) * sum(v * v for v in cl.values()) / max(denom * denom, 1e-12)
    se = math.sqrt(var_b) if var_b > 0 else 1e9
    t_stat = beta / se if se > 0 else 0.0
    return beta, se, t_stat, float(np.std(idx, ddof=1))


def eval_oos(rows, beta, clip=(0.85, 1.15), use_ctrl=False):
    """Out-of-sample RMSE and game-clustered paired t-stat on squared error reduction."""
    gids = np.array([r[0] for r in rows], dtype=np.int64)
    y = np.array([r[1] for r in rows], dtype=np.float64)
    mu0 = np.array([r[2] for r in rows], dtype=np.float64)
    idx = np.array([r[4 if use_ctrl else 3] for r in rows], dtype=np.float64)
    mult = np.clip(1.0 + beta * idx, clip[0], clip[1])
    mu1 = mu0 * mult
    se0 = (y - mu0) ** 2
    se1 = (y - mu1) ** 2
    diff = se0 - se1  # positive = improved squared error
    cl = defaultdict(float)
    for g, d in zip(gids, diff):
        cl[int(g)] += float(d)
    vals = np.array(list(cl.values()), dtype=np.float64)
    G = len(vals)
    mean_d = float(vals.mean())
    sd_d = float(vals.std(ddof=1)) if G > 1 else 1e9
    t_stat = mean_d / (sd_d / math.sqrt(G)) if sd_d > 0 else 0.0
    rmse0 = float(math.sqrt(se0.mean()))
    rmse1 = float(math.sqrt(se1.mean()))
    pct = (1.0 - rmse1 / rmse0) * 100.0 if rmse0 > 0 else 0.0
    return {'n': len(rows), 'games': G, 'rmse0': round(rmse0, 4), 'rmse1': round(rmse1, 4),
            'rmse_gain_pct': round(pct, 3), 't': round(t_stat, 2), 'idx_sd': round(float(np.std(idx, ddof=1)), 4)}


def main():
    print('1. Fitting 2023-24 zero-leakage granular impact prior...', file=sys.stderr, flush=True)
    gi_24, lb_24 = fit_prior_gi([2024])
    diet_24 = build_prior_shot_diet([2024])
    print('2. Collecting 2024-25 fit-window player-games...', file=sys.stderr, flush=True)
    rows_25 = collect_season_rows(2025, [2024], gi_24, lb_24, diet_24)

    print('3. Fitting 2023-25 zero-leakage granular impact prior...', file=sys.stderr, flush=True)
    gi_2425, lb_2425 = fit_prior_gi([2024, 2025])
    diet_2425 = build_prior_shot_diet([2024, 2025])
    print('4. Collecting 2025-26 OOS holdout player-games...', file=sys.stderr, flush=True)
    rows_26 = collect_season_rows(2026, [2024, 2025], gi_2425, lb_2425, diet_2425)

    clip = [0.85, 1.15]
    stats_out = {}
    print('\n=== Granular Impact Prop Slope Calibration (Fit 2024-25 -> OOS Holdout 2025-26) ===')
    print(f"{'Stat':5s} {'FitBeta':>8s} {'Fit_t':>7s} {'ShipBeta':>9s} {'IdxSD':>7s} | {'OOS_RMSE%':>9s} {'OOS_t':>7s} | {'Ctrl_t':>7s} {'Keep':>5s}")
    for s in STATS:
        b_raw, se, t_fit, sd_fit = fit_slope(rows_25[s], clip=clip)
        sd_oos = float(np.std([r[3] for r in rows_26[s]], ddof=1))
        # A 2-season prior has less ridge shrinkage (larger feature SD) than a 1-season prior.
        # Rescale slope by unsupervised feature-SD ratio (sd_fit / sd_oos) + 0.75 conservative attenuation
        # (depends ONLY on X variance, zero target leakage) so multi-season priors do not overshoot OOS.
        sd_scale = (sd_fit / sd_oos) if sd_oos > 1e-6 else 1.0
        shrink = max(0.0, 1.0 - 1.0 / max(t_fit * t_fit, 1e-6)) if t_fit > 1.0 else 0.0
        b_ship = max(0.0, min(0.85, b_raw * shrink * sd_scale * 0.75))
        oos = eval_oos(rows_26[s], b_ship if b_ship > 0 else max(0.0, b_raw * sd_scale), clip=clip, use_ctrl=False)
        ctrl = eval_oos(rows_26[s], b_ship if b_ship > 0 else max(0.0, b_raw * sd_scale), clip=clip, use_ctrl=True)
        # Keep in live projections only if positive fit & positive OOS gain beating placebo control
        keep = (b_ship > 0.02) and (oos['t'] >= 1.5) and (oos['t'] > ctrl['t'] + 1.0)
        final_beta = round(b_ship, 4) if keep else 0.0
        print(
            f"{s:5s} {b_raw:+8.4f} {t_fit:+7.2f} {final_beta:+9.4f} {oos['idx_sd']:7.4f} | "
            f"{oos['rmse_gain_pct']:+8.3f}% {oos['t']:+7.2f} | {ctrl['t']:+7.2f} {'YES' if keep else 'NO':>5s}"
        )
        stats_out[s] = {
            'beta': final_beta,
            'fit_beta': round(b_raw, 4),
            'fit_t': round(t_fit, 2),
            'sd_fit': round(sd_fit, 4),
            'idx_sd': oos['idx_sd'],
            'keep': keep,
            'oos_2026': oos,
            'ctrl_2026': ctrl,
        }

    payload = {
        'generated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'enabled': any(v['keep'] for v in stats_out.values()),
        'clip': clip,
        'fit_season': 2025,
        'test_season': 2026,
        'method': 'Zero-leakage prior granular impact x active opponent rotation EWMA minutes; slope fit on 2024-25 residuals, validated OOS on 2025-26 against random-opponent placebo control.',
        'kill_switch': 'Set enabled to false to turn off granular impact projection adjustments immediately.',
        'stats': stats_out,
        'sig_cuts': GP.SIG_CUTS,                 # the frozen cuts Python reads: the page reads these, so a refit can never split the two
        'grade_cuts': GP.GRADE_CUTS,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w') as fh:
        json.dump(payload, fh, indent=2)
    print(f'\nWrote {OUT} (enabled={payload["enabled"]}, kept={[k for k, v in stats_out.items() if v["keep"]]})')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
Minutes GP2 phase 4c-live: does the market's T-30 line tell us something about minutes that GP does not? Rule: docs/minutes-gp2-market-gap.md
(committed before the outcome mode of this file ran).  Nothing here changes pricing.

  python3 nba/scripts/test_minutes_market_gap.py --min-root DIR --espn-root DIR --coverage     no outcomes read
  python3 nba/scripts/test_minutes_market_gap.py --min-root DIR --espn-root DIR --since 2026-10-29 --until 2026-11-29 [--fit-days-through 2026-11-12] [--b 0.xx]

DIR/snapshots/<day>/ holds minutes.jsonl + meta.jsonl (min-root, and results/ for box scores) and espn.jsonl + meta.jsonl (espn-root), copied from the nba-data branch.
Quantities: GP = last non-null GP minutes (row slot 10) at or before tip - 30 min; L_s = median over books of the last 'Total <stat>' line (ord 0) at or before tip - 30 min;
rate_s = season-to-date stat per minute before the game; implied = mean over pts, reb, ast of L_s / rate_s; gap = implied - GP; y = actual - GP.
"""
import argparse, json, math, os, statistics as st, sys
from collections import defaultdict
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ledger as L

TYPE = {'Total Points': 'pts', 'Total Rebounds': 'reb', 'Total Assists': 'ast'}
MIN_LINE = {'pts': 4.5, 'reb': 2.5, 'ast': 1.5}
LEAD = 1800
CT = dt.timezone(dt.timedelta(hours=-6))


def day_of(tip):
    return dt.datetime.fromtimestamp(tip, CT).date().isoformat()


def last_before(series, cutoff, nonnull=True):
    best = None
    for t, v in sorted(series):
        if t <= cutoff and (v is not None or not nonnull):
            best = v
    return best


def load(min_root, espn_root, since, until):
    prev = (dt.date.fromisoformat(since) - dt.timedelta(days=2)).isoformat()
    M = L.load_src(min_root, 'minutes', prev)
    E = L.load_src(espn_root, 'espn', prev)
    lines = defaultdict(lambda: defaultdict(list))       # (game, athlete, stat) -> {key: series}
    for k, x in E.items():
        m = x['meta']
        if not m or m.get('type') not in TYPE or m.get('ord') != 0:
            continue
        lines[(str(m['game']), int(m['athlete_id']), TYPE[m['type']])][k] = x['series']
    rows = []
    for k, x in M.items():
        m = x['meta']
        if not m or not (since <= day_of(m['tip']) <= until):
            continue
        cut = m['tip'] - LEAD
        v = None
        for t, val in sorted(x['series']):
            if t <= cut and val is not None and len(val) > 10 and val[10] is not None:
                v = val
        if v is None:
            continue
        r = {'game': str(m['game']), 'pid': int(m['pid']), 'tip': m['tip'], 'day': day_of(m['tip']), 'team': m['team'], 'gp': v[10], 'p_plays': v[11] if len(v) > 11 else None, 'L': {}}
        r['gp2'] = None
        for t, val in sorted(x['series']):
            if t <= cut and val is not None and len(val) > 12 and val[12] is not None:
                r['gp2'] = val[12]                                       # GP2 shadow (lineup-aware), logged from the first daily run after 2026-11-30
        for s in TYPE.values():
            ls = [last_before(ser, cut) for ser in lines.get((r['game'], r['pid'], s), {}).values()]
            ls = [z[0] for z in ls if z and z[0] is not None]
            if ls and st.median(ls) >= MIN_LINE[s]:
                r['L'][s] = st.median(ls)
        rows.append(r)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--min-root', required=True); ap.add_argument('--espn-root', required=True)
    ap.add_argument('--since', default='2026-10-29'); ap.add_argument('--until', default='2026-11-29')
    ap.add_argument('--coverage', action='store_true'); ap.add_argument('--fit-days-through', default='2026-11-12'); ap.add_argument('--b', type=float, default=None)
    a = ap.parse_args()
    rows = load(a.min_root, a.espn_root, a.since, a.until)
    cov = {'rows_with_gp_at_t30': len(rows), 'with_pts_line': sum('pts' in r['L'] for r in rows), 'with_2plus_stats': sum(len(r['L']) >= 2 for r in rows),
           'with_3_stats': sum(len(r['L']) == 3 for r in rows)}
    byday = defaultdict(lambda: [0, 0])
    for r in rows:
        byday[r['day']][0] += 1
        byday[r['day']][1] += len(r['L']) >= 2
    cov['by_day_rows_and_2plus'] = {d: v for d, v in sorted(byday.items())}
    gpb = defaultdict(lambda: [0, 0])
    for r in rows:
        b = '0-8' if r['gp'] < 8 else '8-15' if r['gp'] < 15 else '15-22' if r['gp'] < 22 else '22-28' if r['gp'] < 28 else '28+'
        gpb[b][0] += 1
        gpb[b][1] += len(r['L']) >= 2
    cov['by_gp_band_rows_and_2plus'] = dict(gpb)
    if a.coverage:
        print(json.dumps(cov, indent=1))
        return
    outcome_mode(a, rows, cov)


def rates_before(min_root, rows):
    """season-to-date stat-per-minute per (athlete, stat) strictly before each game's tip, from box scores in DIR/results (games seen in the minutes meta)."""
    games = {}
    M = L.load_src(min_root, 'minutes', '2026-10-01')
    for k, x in M.items():
        if x['meta']:
            games[str(x['meta']['game'])] = x['meta']['tip']
    order = sorted(games, key=lambda g: games[g])
    cum = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0])        # athlete -> pts, reb, ast, minutes, games
    snap = {}                                                   # game -> {athlete: tuple} before the game
    need = {(r['game']) for r in rows}
    for g in order:
        if g in need:
            snap[g] = {a: tuple(v) for a, v in cum.items()}
        bx = L.box(min_root, g)
        for a, s in (bx or {}).items():
            if s and s.get('minutes', 0) > 0:
                c = cum[a]
                c[0] += s.get('points', 0); c[1] += s.get('rebounds', 0); c[2] += s.get('assists', 0); c[3] += s['minutes']; c[4] += 1
    return snap


def outcome_mode(a, rows, cov):
    import numpy as np
    snap = rates_before(a.min_root, rows)
    box_cache = {}
    out = []
    for r in rows:
        c = snap.get(r['game'], {}).get(r['pid'])
        if not c or c[4] < 3 or c[3] < 60 or len(r['L']) < 2:
            continue
        imp = []
        for i, s in enumerate(('pts', 'reb', 'ast')):
            if s in r['L'] and c[i] > 0:
                imp.append(r['L'][s] / (c[i] / c[3]))
        if len(imp) < 2:
            continue
        bx = box_cache.setdefault(r['game'], L.box(a.min_root, r['game']))
        s = (bx or {}).get(r['pid'])
        if not s or s.get('minutes', 0) <= 0:
            continue                                                  # players who played only, as the minutes record scores
        r['gap'] = max(-15.0, min(15.0, st.mean(imp) - r['gp']))
        r['y'] = s['minutes'] - r['gp']
        out.append(r)
    res = {'coverage': cov, 'rows_scored': len(out), 'games': len({r['game'] for r in out})}
    def ct(rows_, f):
        g = defaultdict(list)
        for r in rows_:
            g[r['game']].append(f(r))
        m = [st.mean(v) for v in g.values()]
        return st.mean(m), (st.mean(m) / (st.stdev(m) / math.sqrt(len(m))) if len(m) > 2 and st.stdev(m) > 0 else 0.0), len(m)
    # T1 slope over the whole window, game-clustered t on the per-game slope contribution
    def slope(rs):
        sx = sum(r['gap'] ** 2 for r in rs)
        return sum(r['gap'] * r['y'] for r in rs) / sx if sx else 0.0
    b_all = slope(out)
    g = defaultdict(list)
    for r in out:
        g[r['game']].append(r)
    contrib = [sum(r['gap'] * (r['y'] - b_all * r['gap']) for r in rs) for rs in g.values()]
    sx = sum(r['gap'] ** 2 for r in out)
    se = math.sqrt(sum(c * c for c in contrib)) / sx if sx else float('nan')
    res['slope'] = {'b': round(b_all, 4), 'se_cluster': round(se, 4), 't': round(b_all / se, 2) if se == se and se > 0 else None}
    res['gap_sd'] = round(st.pstdev([r['gap'] for r in out]), 2)
    res['corr_gap_y'] = round(float(np.corrcoef([r['gap'] for r in out], [r['y'] for r in out])[0, 1]), 3)
    # T2 out of time
    if a.b is None:
        fit = [r for r in out if r['day'] <= a.fit_days_through]
        test = [r for r in out if r['day'] > a.fit_days_through]
        b = slope(fit)
        res['fit_rows'] = len(fit)
    else:
        test, b = out, a.b
    res['b_used'] = round(b, 4)
    res['test_rows'], res['test_games'] = len(test), len({r['game'] for r in test})
    d, t, n = ct(test, lambda r: abs(r['y']) - abs(r['y'] - b * r['gap']))
    res['mae'] = {'gp': round(st.mean(abs(r['y']) for r in test), 4), 'gp_plus_b_gap': round(st.mean(abs(r['y'] - b * r['gap']) for r in test), 4), 'gain': round(d, 4), 't': round(t, 2)}
    res['bias'] = {'gp': round(st.mean(-r['y'] for r in test), 3), 'gp_plus_b_gap': round(st.mean(-(r['y'] - b * r['gap']) for r in test), 3)}
    if a.b is not None:                                                       # confirm read: b frozen, rows >= 1,500, MAE gain >= 0.03 with t >= 3, bias not worse or within 0.3
        res['confirm_rule'] = {'rows_ge_1500': len(out) >= 1500, 'gain_ge_0.03_t_ge_3': res['mae']['gain'] >= 0.03 and res['mae']['t'] >= 3,
                               'bias_not_worse': abs(res['bias']['gp_plus_b_gap']) <= abs(res['bias']['gp']) or abs(res['bias']['gp_plus_b_gap']) <= 0.3}
        res['confirm_rule']['REGISTER'] = all(res['confirm_rule'].values())
    g2 = [r for r in out if r.get('gp2') is not None]                         # context only: the same gap against GP2 (does the lineup absorb it?)
    if len(g2) >= 300:
        for r in g2:
            r['gap2'] = max(-15.0, min(15.0, r['gap'] + r['gp'] - r['gp2']))
            r['y2'] = r['y'] + r['gp'] - r['gp2']
        sx2 = sum(r['gap2'] ** 2 for r in g2)
        b2 = sum(r['gap2'] * r['y2'] for r in g2) / sx2
        d2, t2, _ = ct(g2, lambda r: abs(r['y2']) - abs(r['y2'] - (a.b if a.b is not None else b2) * r['gap2']))
        res['context_vs_gp2'] = {'rows': len(g2), 'slope': round(b2, 4), 'mae_gp2': round(st.mean(abs(r['y2']) for r in g2), 4), 'mae_gp': round(st.mean(abs(r['y']) for r in g2), 4),
                                 'gain_of_gap_on_gp2': round(d2, 4), 't': round(t2, 2)}
    res['rule'] = {'1_slope_positive_t3': bool(b_all > 0 and res['slope']['t'] and res['slope']['t'] >= 3), '2_out_of_time_gain': res['mae']['gain'] >= 0.03 and res['mae']['t'] >= 3,
                   '3_bias_not_worse': abs(res['bias']['gp_plus_b_gap']) <= abs(res['bias']['gp']) or abs(res['bias']['gp_plus_b_gap']) <= 0.3}
    res['rule']['REGISTER'] = all(res['rule'].values())
    json.dump(res, open(os.path.join(HERE, '..', 'data', 'minutes_market_gap_confirm.json' if a.b is not None else 'minutes_market_gap.json'), 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()

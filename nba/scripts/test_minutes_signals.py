#!/usr/bin/env python3
"""
Minutes GP2 phase 4: return ramp (4a), game total (4b), market opening line (4c). Rule: docs/minutes-gp2-phase4.md (committed before this file ran).
Nothing here changes pricing.

  python3 nba/scripts/test_minutes_signals.py     needs lightgbm, numpy; reads /tmp/rotation_pool.json (built by test_rotation_minutes.py)

Base = bake-off G features (first 21 of the walk's vector). Candidate = base + extras. One-season fit, scored on the other season, both directions.
"""
import csv, json, math, os, statistics as st, sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nba_common as C
import build_minutes_spread as SP
import test_rotation_minutes as TR
import test_minutes_bakeoff as B
import test_minutes_gp2 as T
import minutes_gbm as MG

NB = len(MG.COLS)
NAN = float('nan')
STATS = ['pts', 'reb', 'ast', '3pm']
OUT_JSON = os.path.join(HERE, '..', 'data', 'minutes_signals.json')
OUT_MD = os.path.join(HERE, '..', 'docs', 'minutes-gp2-phase4-results.md')
TESTS = {'4a_return_ramp': ['games_back', 'absence_len'], '4b_game_total': ['total'], '4c_market_open': ['rho_open']}


def add_ramp(pool):
    box = C.player_games(B.SEASONS)
    by = defaultdict(list)
    for r in pool:
        by[(r['gid'], r['team'])].append(r)
    li, streak, ablen, tgc = {}, {}, {}, defaultdict(int)
    for g in C.games(B.SEASONS):
        recs = box.get(g['game_id'], [])
        if not recs:
            continue
        for team in (g['home'], g['away']):
            k = tgc[(g['season'], team)] + 1
            for r in by.get((g['game_id'], team), []):
                key = (g['season'], r['aid'], team)
                if key not in li:
                    r['games_back'], r['absence_len'] = -1.0, 0.0
                    continue
                miss = k - 1 - li[key]
                if miss >= 3:
                    r['games_back'], r['absence_len'] = 0.0, float(min(20, miss))
                else:
                    s = streak.get(key, -1)
                    r['games_back'], r['absence_len'] = (float(s) if 0 <= s <= 10 else -1.0), (float(ablen.get(key, 0)) if 0 <= s <= 10 else 0.0)
        for r in recs:
            if not r['played']:
                continue
            key = (g['season'], r['athlete_id'], r['team'])
            k = tgc[(g['season'], r['team'])] + 1
            if key in li:
                miss = k - 1 - li[key]
                if miss >= 3:
                    streak[key], ablen[key] = 0, min(20, miss)
                elif streak.get(key, -1) >= 0:
                    streak[key] += 1
                    if streak[key] > 10:
                        streak[key], ablen[key] = -1, 0
            li[key] = k
        for team in {r['team'] for r in recs}:
            tgc[(g['season'], team)] += 1


def add_total(pool):
    tot = {}
    for r in csv.DictReader(open(os.path.join(C.RAW, 'tables', 'game_lines.csv'))):
        try:
            tot[int(r['game_id'])] = float(r['total_close'])
        except ValueError:
            pass
    for r in pool:
        r['total'] = tot.get(r['gid'], NAN)


def add_rho(pool, recs):
    mu = {(x['gid'], x['aid']): x['mu'] for x in recs}
    lines = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(C.RAW, 'tables', 'props_espn.csv'))):
        if r['kind'] != 'main' or r['market'] not in STATS or not r['line_open']:
            continue
        lines[(int(r['game_id']), int(r['athlete_id']), r['market'])].append(float(r['line_open']))
    for r in pool:
        m = mu.get((r['gid'], r['aid']))
        v = []
        if m:
            for s in STATS:
                ls = lines.get((r['gid'], r['aid'], s))
                if ls and m[s] >= 1.0 and st.median(ls) > 0:
                    v.append(math.log(st.median(ls) / m[s]))
        r['rho_open'] = st.mean(v) if v else NAN


def ct(rows, f):
    g = defaultdict(list)
    for r in rows:
        g[r['gid']].append(f(r))
    m = [st.mean(v) for v in g.values()]
    return st.mean(m), (st.mean(m) / (st.stdev(m) / math.sqrt(len(m))) if len(m) > 2 and st.stdev(m) > 0 else 0.0), len(m)


def evaluate(pool, recs, name, extras, train_seasons, test_season, need_extra=True):
    import lightgbm as lgb
    ok = lambda r: r['gx'] is not None and r['gn'] >= 5 and r['played'] and r['min'] > 0
    tr = [r for r in pool if r['season'] in train_seasons and ok(r)]
    te = [r for r in pool if r['season'] == test_season and ok(r)]
    if need_extra:
        te = [r for r in te if all(r[e] == r[e] for e in extras)]
    f0 = lambda r: r['gx'][:NB]
    f1 = lambda r: r['gx'][:NB] + [r[e] for e in extras]
    y = [r['min'] for r in tr]
    p0 = lgb.LGBMRegressor(**SP.MEAN_KW).fit([f0(r) for r in tr], y).predict([f0(r) for r in te])
    p1 = lgb.LGBMRegressor(**SP.MEAN_KW).fit([f1(r) for r in tr], y).predict([f1(r) for r in te])
    for r, a, b in zip(te, p0, p1):
        r['b0'], r['b1'] = max(0.0, min(48.0, float(a))), max(0.0, min(48.0, float(b)))
    res = {'train': list(train_seasons), 'test': test_season, 'train_rows': len(tr), 'test_rows': len(te), 'games': len({r['gid'] for r in te})}
    res['mae'] = {'base': round(st.mean(abs(r['b0'] - r['min']) for r in te), 4), 'cand': round(st.mean(abs(r['b1'] - r['min']) for r in te), 4)}
    d, t, _ = ct(te, lambda r: abs(r['b0'] - r['min']) - abs(r['b1'] - r['min']))
    res['gain'], res['t'] = round(d, 4), round(t, 2)
    res['bias'] = {'base': round(st.mean(r['b0'] - r['min'] for r in te), 3), 'cand': round(st.mean(r['b1'] - r['min'] for r in te), 3)}
    b8 = {}
    for nm, f in (('size_le_12', lambda z: z <= 12), ('size_13_14', lambda z: 13 <= z <= 14), ('size_ge_15', lambda z: z >= 15)):
        sel = [r for r in te if r['rank'] <= 8 and f(r['size'])]
        if sel:
            b8[nm] = {'n': len(sel), 'base': round(st.mean(r['b0'] - r['min'] for r in sel), 3), 'cand': round(st.mean(r['b1'] - r['min'] for r in sel), 3)}
    res['top8_bias'] = b8
    rmap = {(r['gid'], r['aid']): r for r in te}
    pr = {s: ([], []) for s in STATS}
    for x in recs:
        r = rmap.get((x['gid'], x['aid']))
        if r and r['pm'] > 0:
            for s in STATS:
                pr[s][0].append(abs(x['mu'][s] * r['b0'] / r['pm'] - x['y'][s]))
                pr[s][1].append(abs(x['mu'][s] * r['b1'] / r['pm'] - x['y'][s]))
    res['props_mae'] = {s: {'n': len(v[0]), 'base': round(st.mean(v[0]), 4), 'cand': round(st.mean(v[1]), 4)} for s, v in pr.items()}
    cuts = {'first_game_back (gap>=3)': lambda r: r['gap'] >= 3, '2plus_rotation_out': lambda r: r['nout'] >= 2, 'back_to_back': lambda r: r['b2b'] == 1.0, 'blowout_fm15': lambda r: r['fm'] >= 15}
    res['cuts'] = {}
    for cn, f in cuts.items():
        sel = [r for r in te if f(r)]
        if len(sel) > 30:
            d, t, _ = ct(sel, lambda r: abs(r['b0'] - r['min']) - abs(r['b1'] - r['min']))
            res['cuts'][cn] = {'n': len(sel), 'base': round(st.mean(abs(r['b0'] - r['min']) for r in sel), 3), 'cand': round(st.mean(abs(r['b1'] - r['min']) for r in sel), 3), 't': round(t, 2)}
    res['rule'] = {'1_gain': res['gain'] >= 0.03 and res['t'] >= 3,
                   '2_top8': all(v['n'] < 500 or abs(v['cand']) <= abs(v['base']) or abs(v['cand']) <= 0.5 for v in b8.values()),
                   '3_props': all(v['cand'] <= v['base'] for v in res['props_mae'].values()),
                   '4_cuts': all(not (v['t'] <= -2.5) for v in res['cuts'].values())}
    return res


def main():
    P = json.load(open(B.CACHE))
    recs = P['recs']
    pool = TR.add_history(P['pool'])
    T.walk_features(pool)
    add_ramp(pool)
    add_total(pool)
    add_rho(pool, recs)
    cov = {s: round(float(np.mean([r['rho_open'] == r['rho_open'] for r in pool if r['season'] == s and r['played']])), 3) for s in (2025, 2026)}
    out = {'rho_coverage_played_rows': cov, 'total_coverage_played_rows': {s: round(float(np.mean([r['total'] == r['total'] for r in pool if r['season'] == s and r['played']])), 3) for s in (2025, 2026)}}
    for name, extras in TESTS.items():
        out[name] = {'fit_2025_score_2026': evaluate(pool, recs, name, extras, (2025,), 2026), 'fit_2026_score_2025': evaluate(pool, recs, name, extras, (2026,), 2025)}
        out[name]['REGISTER'] = all(all(v['rule'].values()) for v in out[name].values() if isinstance(v, dict))
    out['context_4a_3season'] = {'fit_2023_2025_score_2026': evaluate(pool, recs, '4a', TESTS['4a_return_ramp'], (2023, 2024, 2025), 2026, need_extra=False),
                                 'fit_2023_2024_score_2025': evaluate(pool, recs, '4a', TESTS['4a_return_ramp'], (2023, 2024), 2025, need_extra=False)}
    json.dump(out, open(OUT_JSON, 'w'), indent=1, default=float)
    write_md(out)
    print(json.dumps({k: (v if not isinstance(v, dict) else {kk: (vv['rule'] if isinstance(vv, dict) and 'rule' in vv else vv) for kk, vv in v.items()}) for k, v in out.items()}, indent=1, default=float))


def write_md(out):
    L = ['# Minutes GP2 phase 4: extra signals, results (rule: [minutes-gp2-phase4.md](minutes-gp2-phase4.md))', '',
         '`data/minutes_signals.json` holds every number. One-season fit, scored on the other season, base = bake-off G features, candidate = base + the extra.', '',
         f"Extra coverage on played rows: market opening line {out['rho_coverage_played_rows']}, game total {out['total_coverage_played_rows']}.", '']
    for name in TESTS:
        L += [f'## {name} (extras: {", ".join(TESTS[name])})', '', '| Direction | rows | games | MAE base | MAE cand | gain | t | bias base / cand |', '|---|---|---|---|---|---|---|---|']
        for dn, d in out[name].items():
            if isinstance(d, dict):
                L.append(f"| {dn} | {d['test_rows']:,} | {d['games']} | {d['mae']['base']} | {d['mae']['cand']} | {d['gain']:+} | {d['t']} | {d['bias']['base']:+} / {d['bias']['cand']:+} |")
        for dn, d in out[name].items():
            if isinstance(d, dict):
                L += ['', f"{dn}: props MAE " + ', '.join(f"{s} {v['base']} to {v['cand']}" for s, v in d['props_mae'].items()),
                      f"cuts (base to cand, t): " + '; '.join(f"{c} {v['base']} to {v['cand']} ({v['t']:+})" for c, v in d['cuts'].items()),
                      'rule: ' + ', '.join(f"{a} {'PASS' if b else 'FAIL'}" for a, b in d['rule'].items())]
        L += ['', f"**{name}: {'REGISTER AS SHADOW' if out[name]['REGISTER'] else 'DO NOT REGISTER'}**", '']
    L += ['## Context: 4a on the 3-season fit (not a gate)', '']
    for dn, d in out['context_4a_3season'].items():
        L.append(f"- {dn}: {d['test_rows']:,} rows, MAE {d['mae']['base']} to {d['mae']['cand']} (gain {d['gain']:+}, t {d['t']})")
    open(OUT_MD, 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()

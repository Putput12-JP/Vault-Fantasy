#!/usr/bin/env python3
"""
Minutes GP2 phase 2: P(plays) with injury status. Rule: docs/minutes-gp2-phase2.md (committed before this file ran). Nothing here changes pricing.

  python3 nba/scripts/test_minutes_pplays.py     needs numpy, scikit-learn; reads /tmp/rotation_pool.json (built by test_rotation_minutes.py)

C3 = the frozen rotation model's P(plays). P2 = logistic(logit C3, status dummies, status x starter), fit on 2024-25 (season id 2025), scored on 2025-26 (2026).
"""
import json, math, os, statistics as st, sys
from collections import defaultdict
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nba_common as C
import rotation_minutes as RM
import test_rotation_minutes as TR
import test_minutes_bakeoff as BO

OUT_JSON = os.path.join(HERE, '..', 'data', 'minutes_pplays.json')
OUT_MD = os.path.join(HERE, '..', 'docs', 'minutes-gp2-phase2-results.md')
STATUSES = ['Questionable', 'Probable', 'Doubtful', 'Available']
FIT, TEST = 2025, 2026


def attach_status(pool):
    box = C.player_games(BO.SEASONS)
    inj = C.InjuryAsOf([FIT, TEST], C.player_index(box))
    games = {g['game_id']: g for g in C.games(BO.SEASONS)}
    miss = 0
    for r in pool:
        if r['season'] not in (FIT, TEST):
            continue
        g = games.get(r['gid'])
        if not g:
            r['status'] = None
            continue
        cut = (g['tip_et'] - dt.timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M')
        r['status'] = inj.status(g['tip_et'].strftime('%Y-%m-%d'), r['team'], cut).get(r['aid'], 'none')
    return inj.unmatched


def logit(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def feats(r):
    s = r['status']
    start = 1.0 if r['st'] >= 0.5 else 0.0
    return [logit(r['p'])] + [1.0 if s == k else 0.0 for k in STATUSES] + [start * (1.0 if s == k else 0.0) for k in STATUSES] + [start]


def brier(p, y):
    return (p - y) ** 2


def ll(p, y):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def main():
    from sklearn.linear_model import LogisticRegression
    pool = json.load(open(BO.CACHE))
    pool = TR.add_history(pool['pool'])
    unmatched = attach_status(pool)
    model = json.load(open(os.path.join(HERE, '..', 'data', 'rotation_minutes_model.json')))
    rows = [r for r in pool if r['season'] in (FIT, TEST) and r.get('status') is not None and 'rank' in r]
    groups = defaultdict(list)
    for r in rows:
        groups[(r['gid'], r['team'])].append(r)
    for rs in groups.values():
        for r, s in zip(rs, RM.score_pool(model, rs)):
            r['p'] = s['p_plays']
    tr = [r for r in rows if r['season'] == FIT]
    te = [r for r in rows if r['season'] == TEST]
    lr = LogisticRegression(C=1.0, max_iter=2000).fit([feats(r) for r in tr], [1 if r['played'] else 0 for r in tr])
    for r, p in zip(te, lr.predict_proba([feats(r) for r in te])[:, 1]):
        r['p2'] = float(p)
    y = lambda r: 1.0 if r['played'] else 0.0
    res = {'fit_rows': len(tr), 'test_rows': len(te), 'unmatched_names': unmatched, 'coef': dict(zip(['logit_c3'] + [f'st_{k}' for k in STATUSES] + [f'start_x_{k}' for k in STATUSES] + ['starter'], [round(float(c), 3) for c in lr.coef_[0]]))}

    # descriptive: play rate by status x starter, both seasons
    desc = {}
    for s in ['none'] + STATUSES:
        for lab, f in (('starter', lambda r: r['st'] >= .5), ('other', lambda r: r['st'] < .5)):
            sel = [r for r in rows if r['status'] == s and f(r)]
            desc[f'{s}|{lab}'] = {'n': len(sel), 'played': round(st.mean(y(r) for r in sel), 4) if sel else None, 'mean_c3': round(st.mean(r['p'] for r in sel), 4) if sel else None}
    res['descriptive'] = desc

    B = {k: st.mean(brier(r[k], y(r)) for r in te) for k in ('p', 'p2')}
    L = {k: st.mean(ll(r[k], y(r)) for r in te) for k in ('p', 'p2')}
    d, t, n = BO.cluster_t(te, lambda r: brier(r['p'], y(r)) - brier(r['p2'], y(r)))
    res['brier'] = {'c3': round(B['p'], 5), 'p2': round(B['p2'], 5), 'gain': round(d, 5), 't': round(t, 2), 'games': n}
    res['logloss'] = {'c3': round(L['p'], 5), 'p2': round(L['p2'], 5)}

    by = {}
    for s in ['none'] + STATUSES:
        sel = [r for r in te if r['status'] == s]
        if sel:
            by[s] = {'n': len(sel), 'played': round(st.mean(y(r) for r in sel), 4), 'c3': round(st.mean(r['p'] for r in sel), 4), 'p2': round(st.mean(r['p2'] for r in sel), 4),
                     'brier_c3': round(st.mean(brier(r['p'], y(r)) for r in sel), 5), 'brier_p2': round(st.mean(brier(r['p2'], y(r)) for r in sel), 5)}
    res['by_status'] = by

    def deciles(k):
        s = sorted(te, key=lambda r: r[k])
        out, step = [], len(s) // 10
        for i in range(10):
            ch = s[i * step:(i + 1) * step if i < 9 else len(s)]
            out.append({'n': len(ch), 'pred': round(st.mean(r[k] for r in ch), 4), 'actual': round(st.mean(y(r) for r in ch), 4)})
        return out
    res['reliability'] = {'c3': deciles('p'), 'p2': deciles('p2')}
    worst = lambda k: max(abs(x['pred'] - x['actual']) for x in res['reliability']['c3' if k == 'p' else k])

    # expected-minutes MAE: v2 conditional minutes, pool rescaled to T under each P
    g2 = defaultdict(list)
    for r in te:
        g2[(r['gid'], r['team'])].append(r)
    for rs in g2.values():
        for k, name in (('p', 'e_c3'), ('p2', 'e_p2')):
            cm = RM.rescale([(r[k], r['pm']) for r in rs], model['T'])
            for r, v in zip(rs, cm):
                r[name] = r[k] * v
    act = lambda r: r['min'] if r['played'] else 0.0
    em = {k: st.mean(abs(r[k] - act(r)) for r in te) for k in ('e_c3', 'e_p2')}
    d2, t2, n2 = BO.cluster_t(te, lambda r: abs(r['e_c3'] - act(r)) - abs(r['e_p2'] - act(r)))
    res['expected_mae'] = {'c3': round(em['e_c3'], 4), 'p2': round(em['e_p2'], 4), 'gain': round(d2, 4), 't': round(t2, 2)}

    rule = {'1_brier': res['brier']['gain'] > 0 and res['brier']['t'] >= 3,
            '2_logloss': L['p2'] < L['p'],
            '3_calibration': all(abs(v['p2'] - v['played']) <= 0.04 for v in by.values() if v['n'] >= 200) and worst('p2') <= worst('p'),
            '4_expected_minutes': d2 > 0 and t2 >= 2.5,
            '5_no_status_worse': all(v['brier_p2'] - v['brier_c3'] <= 0.005 for v in by.values() if v['n'] >= 200)}
    rule['REGISTER'] = all(rule.values())
    res['worst_decile_gap'] = {'c3': round(worst('p'), 4), 'p2': round(worst('p2'), 4)}
    res['rule'] = rule
    json.dump(res, open(OUT_JSON, 'w'), indent=1)
    write_md(res)
    print(json.dumps(res, indent=1))


def write_md(res):
    L = ['# Minutes GP2 phase 2: P(plays) with injury status, results, 2025-26 (rule: [minutes-gp2-phase2.md](minutes-gp2-phase2.md))', '',
         f"Fit rows {res['fit_rows']:,} (2024-25), test rows {res['test_rows']:,} (2025-26). `data/minutes_pplays.json` holds every number.", '',
         '## Play rate by status and role (both seasons; context only)', '', '| Status | Role | n | Played | Mean C3 P |', '|---|---|---|---|---|']
    for k, v in res['descriptive'].items():
        s, r = k.split('|')
        L.append(f"| {s} | {r} | {v['n']} | {v['played']} | {v['mean_c3']} |")
    b = res['brier']
    L += ['', '## Test scores', '', f"Brier: C3 {b['c3']}, P2 {b['p2']}, gain {b['gain']:+} (t {b['t']}, {b['games']} games). Log loss: C3 {res['logloss']['c3']}, P2 {res['logloss']['p2']}.",
          f"Expected-minutes MAE (DNP = 0, v2 minutes, rescaled to T): C3 {res['expected_mae']['c3']}, P2 {res['expected_mae']['p2']}, gain {res['expected_mae']['gain']:+} (t {res['expected_mae']['t']}).",
          f"Worst reliability-decile gap: C3 {res['worst_decile_gap']['c3']}, P2 {res['worst_decile_gap']['p2']}.", '',
          '## By status (test)', '', '| Status | n | Played | C3 mean | P2 mean | Brier C3 | Brier P2 |', '|---|---|---|---|---|---|---|']
    for s, v in res['by_status'].items():
        L.append(f"| {s} | {v['n']} | {v['played']} | {v['c3']} | {v['p2']} | {v['brier_c3']} | {v['brier_p2']} |")
    L += ['', '## Reliability by decile (test)', '', '| Decile | C3 pred | C3 actual | P2 pred | P2 actual | n |', '|---|---|---|---|---|---|']
    for i, (a, c) in enumerate(zip(res['reliability']['c3'], res['reliability']['p2']), 1):
        L.append(f"| {i} | {a['pred']} | {a['actual']} | {c['pred']} | {c['actual']} | {a['n']} |")
    L += ['', f"Coefficients: {res['coef']}", '', '## Rule', '', ', '.join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in res['rule'].items() if k != 'REGISTER') + f" -> **{'REGISTER AS SHADOW' if res['rule']['REGISTER'] else 'DO NOT REGISTER'}**"]
    open(OUT_MD, 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()

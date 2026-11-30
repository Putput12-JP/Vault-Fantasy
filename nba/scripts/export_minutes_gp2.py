#!/usr/bin/env python3
"""
Export the GP2 shadow model (docs/minutes-gp2.md; minutes_gbm features + confirmed-lineup features) as plain JSON and prove a pure-Python scorer
reproduces LightGBM, missing values included.

  python3 nba/scripts/export_minutes_gp2.py     needs lightgbm; reads /tmp/rotation_pool.json (built by test_rotation_minutes.py)

Fit on seasons 2023-2026 with serve-time Out (a rotation player not in the pool), the registered G-style training. The forward test is the live 2026-27 season,
so including 2025-26 here is clean. Writes data/minutes_gp2_model.json.
"""
import json, math, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_minutes_gp2 as T
import test_rotation_minutes as TR
import build_minutes_spread as SP
import minutes_gp2 as GP2


def flatten(node, f, t, l, r, dl, v):
    i = len(f)
    for a in (f, t, l, r, dl, v):
        a.append(0)
    f[i], l[i], r[i], dl[i] = -1, -1, -1, 0
    if 'split_feature' in node:
        assert node['decision_type'] == '<=', node['decision_type']
        f[i], t[i], dl[i] = node['split_feature'], node['threshold'], 1 if node.get('default_left') else 0
        l[i] = flatten(node['left_child'], f, t, l, r, dl, v)
        r[i] = flatten(node['right_child'], f, t, l, r, dl, v)
    else:
        v[i] = node['leaf_value']
    return i


def main():
    import lightgbm as lgb
    pool = json.load(open(T.CACHE))
    pool = TR.add_history(pool['pool'])
    T.walk_features(pool)
    rows = [r for r in pool if r['season'] in (2023, 2024, 2025, 2026) and r['gx'] is not None and r['gn'] >= 5 and r['played'] and r['min'] > 0]
    X, y = [r['gx'] for r in rows], [r['min'] for r in rows]
    gb = lgb.LGBMRegressor(**SP.MEAN_KW).fit(X, y)
    trees = []
    for ti in gb.booster_.dump_model()['tree_info']:
        f, th, l, r, dl, v = [], [], [], [], [], []
        flatten(ti['tree_structure'], f, th, l, r, dl, v)
        trees.append(dict(f=f, t=th, l=l, r=r, dl=dl, v=[round(x, 12) for x in v]))
    model = dict(features=GP2.COLS, trees=trees, trained=dict(seasons=[2023, 2026], rows=len(rows), params=SP.MEAN_KW))
    random.seed(1)
    sample = random.sample(range(len(X)), 3000)
    ref = gb.predict([X[i] for i in sample])
    worst = max(abs(GP2.predict(X[i], model) - p) for i, p in zip(sample, ref))
    nan_rows = [list(X[i][:-2]) + [float('nan')] * 2 for i in sample[:500]]          # the pre-lineup pass
    worst_nan = max(abs(GP2.predict(x, model) - p) for x, p in zip(nan_rows, gb.predict(nan_rows)))
    print(f'{len(trees)} trees; max |pure-python - LightGBM| = {worst:.2e} (lineup known), {worst_nan:.2e} (lineup missing)')
    assert worst < 1e-8 and worst_nan < 1e-8, 'parity failed'
    out = os.path.join(HERE, '..', 'data', 'minutes_gp2_model.json')
    json.dump(model, open(out, 'w'), separators=(',', ':'))
    print('wrote', out, f'{os.path.getsize(out) / 1024:.0f} KB')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
GP minutes for every walk candidate of the prop model, out of sample for each season (docs/minutes-gp2-phase5.md).

  python3 nba/scripts/build_gp_pm_override.py OUT.json     needs lightgbm; reads /tmp/rotation_pool.json (test_rotation_minutes.py)

2025-26 rows are scored by a GBM fit on 2023-2025, 2024-25 rows by one fit on 2023-2024 (the bake-off's GP: GBM conditional minutes with the frozen C3 P(plays),
pool rescaled to 239.67 expected). Output {game id: {athlete id: conditional minutes}}, read by build_prop_model_v2.py through PROP_V2_PM_OVERRIDE.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_rotation_minutes as TR
import test_minutes_bakeoff as B


def main(out):
    P = json.load(open(B.CACHE))
    pool = TR.add_history(P['pool'])
    B.gbm_features(pool)
    model = json.load(open(os.path.join(HERE, '..', 'data', 'rotation_minutes_model.json')))
    res = {}
    for train, test in (((2023, 2024, 2025), 2026), ((2023, 2024), 2025)):
        B.TRAIN, B.TEST = train, test
        B.fit_predict(pool)
        te = [r for r in pool if r['season'] == test]
        B.score(te, model)
        for r in te:
            if 'GP' in r:
                res.setdefault(str(r['gid']), {})[str(r['aid'])] = round(r['GP'], 4)
        print(test, len(te), 'rows', flush=True)
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    print('wrote', out, sum(len(v) for v in res.values()), 'player-games')


if __name__ == '__main__':
    main(sys.argv[1])

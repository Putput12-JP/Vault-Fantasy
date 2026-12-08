#!/usr/bin/env python3
"""
Capped prop minutes for every walk candidate of the prop model (docs/prop-minutes-fix.md): E = min(GP, raw GBM + CAP), out of sample for each season,
the same GP and GBM as build_gp_pm_override.py (2025-26 scored by a GBM fit on 2023-2025, 2024-25 by one fit on 2023-2024).

  nba/.venv/bin/python nba/scripts/build_cap_pm_override.py OUT.json [CAP]     needs lightgbm; builds /tmp/rotation_pool.json first if it is missing
Output {game id: {athlete id: minutes}}, read by build_prop_model_v2.py through PROP_V2_PM_OVERRIDE. Also OUT.gp.json with the uncapped GP, same shape.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_rotation_minutes as TR
import test_minutes_bakeoff as B


def main(out, cap):
    if not os.path.exists(B.CACHE):
        TR.walk_data()                                   # writes the cache
    P = json.load(open(B.CACHE))
    pool = TR.add_history(P['pool'])
    B.gbm_features(pool)
    model = json.load(open(os.path.join(HERE, '..', 'data', 'rotation_minutes_model.json')))
    res, gp, gb = {}, {}, {}
    for train, test in (((2023, 2024, 2025), 2026), ((2023, 2024), 2025)):
        B.TRAIN, B.TEST = train, test
        B.fit_predict(pool)
        te = [r for r in pool if r['season'] == test]
        B.score(te, model)
        for r in te:
            if 'GP' in r:
                res.setdefault(str(r['gid']), {})[str(r['aid'])] = round(min(r['GP'], r['G'] + cap), 4)
                gp.setdefault(str(r['gid']), {})[str(r['aid'])] = round(r['GP'], 4)
                gb.setdefault(str(r['gid']), {})[str(r['aid'])] = round(r['G'], 4)
        print(test, len(te), 'rows', flush=True)
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    json.dump(gp, open(out.replace('.json', '.gp.json'), 'w'), separators=(',', ':'))
    json.dump(gb, open(out.replace('.json', '.gbm.json'), 'w'), separators=(',', ':'))
    print('wrote', out, sum(len(v) for v in res.values()), 'player-games')


if __name__ == '__main__':
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 3.0)

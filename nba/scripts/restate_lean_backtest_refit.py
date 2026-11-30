#!/usr/bin/env python3
"""
Restates the 2025-26 lean backtest (data/lean_backtest.json) on the refit prop model (docs/minutes-gp2-adopt-refit.md): the walk uses GP minutes
(PROP_V2_PM_OVERRIDE) and the stacker is refit on the 2024-25 GP walk, so each row's projection is the refit model's own, with no GP/v2 scaling.
Same lines, same lean rule, same bootstrap as build_lean_backtest.py. The file as it was before this restatement is kept under `before_refit`.

  PROP_V2_PM_OVERRIDE=DIR/gp_pm.json nba/.venv/bin/python nba/scripts/restate_lean_backtest_refit.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lean_backtest as LB
import lean_search_nba as LS
import restate_lean_backtest_gp as RG

DATA = LB.DATA


def main():
    assert os.environ.get('PROP_V2_PM_OVERRIDE'), 'set PROP_V2_PM_OVERRIDE to the GP minutes file (build_gp_pm_override.py)'
    import build_prop_model_v2 as V2, build_prop_model_v3 as A, build_prop_model_v3_full as F
    I = F.inputs()
    recs = F.walk_v2(I)
    stk = V2.fit_stacker([r for r in recs if r['season'] == V2.FIT])
    live = json.load(open(os.path.join(DATA, 'prop_model_v2.json')))['stacker']
    same_stacker = all(abs(a - b) < 1e-4 for s in live for a, b in zip(live[s]['beta'], stk[s]['beta']))
    espn, _ = A.load_markets(A.by_rec(recs))
    rows = []
    for m in A.MARKETS if hasattr(A, 'MARKETS') else LS.STATS:
        for x in espn.get((str(V2.TEST), m, 'close'), []):
            r, L = x['r'], x['L']
            proj = V2.mu2(r, stk)[m]
            if abs(proj - L) < 1e-9:
                continue
            xp, mp = r['x']['pts'], max(r['mu']['pts'], 1e-6)
            rows.append({'m': m, 'gid': int(x['gid']), 'proj': proj, 'L': L, 'pk': x['pk'], 'y': int(x['over']), 'pm': r['pm'], 'sdm': r['sdm'],
                         'st': r.get('st'), 'spread': r.get('spread'), 'home': 0.5 + xp[5] / mp, 'b2b': xp[6] / mp, 'mv': int(bool(r.get('mv'))), 'na': int(bool(r.get('na')))})
    rows.sort(key=lambda r: r['gid'])
    cur = json.load(open(os.path.join(DATA, 'lean_backtest.json')))
    cur = cur.get('before_refit') or cur                        # a rerun compares with the file as it was before this restatement
    after = RG.summarize(rows)
    after['before_refit'] = cur
    after['restated_refit'] = {'rows': len(rows), 'stacker_matches_live_file': same_stacker,
                               'method': 'walk with GP minutes and the stacker refit on 2024-25 (no GP/v2 scaling); see nba/docs/minutes-gp2-adopt-refit.md'}
    json.dump(rows, open(os.path.join(DATA, 'lean_rows_nba_gp.json'), 'w'), separators=(',', ':'))
    json.dump(after, open(os.path.join(DATA, 'lean_backtest.json'), 'w'), indent=1)
    print('stacker equals the live file:', same_stacker, '| rows', len(rows))
    for k in ['overall'] + [f'by_stat:{s}' for s in after['by_stat']] + ['by_side:over_leans', 'by_side:under_leans', 'by_agreement:agrees_with_market', 'by_agreement:disagrees_with_market']:
        sec, _, key = k.partition(':')
        a = after[sec] if not key else after[sec][key]
        b = cur[sec] if not key else cur[sec][key]
        print(f"{k:34s} n={b['n']:5d}->{a['n']:5d} lean {b['lean']} -> {a['lean']} {a['lean_ci']} | lean-under {b['lean_minus_under']} -> {a['lean_minus_under']} | over% {b['pct_over_leans']} -> {a['pct_over_leans']}")


if __name__ == '__main__':
    main()

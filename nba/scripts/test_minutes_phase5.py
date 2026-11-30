#!/usr/bin/env python3
"""
Minutes GP2 phase 5: applies the rule in docs/minutes-gp2-phase5.md to three runs of build_prop_model_v2.py (B published, S0 GP minutes with the live frozen
fit, S1 GP minutes refit). Nothing here changes pricing or any live file.

  mkdir -p DIR/B DIR/S0 DIR/S1
  python3 nba/scripts/build_gp_pm_override.py DIR/gp_pm.json
  PROP_V2_OUT=DIR/B python3 nba/scripts/build_prop_model_v2.py
  PROP_V2_OUT=DIR/S0 PROP_V2_PM_OVERRIDE=DIR/gp_pm.json PROP_V2_FROZEN=nba/data/prop_model_v2.json python3 nba/scripts/build_prop_model_v2.py
  PROP_V2_OUT=DIR/S1 PROP_V2_PM_OVERRIDE=DIR/gp_pm.json python3 nba/scripts/build_prop_model_v2.py
  python3 nba/scripts/test_minutes_phase5.py DIR
"""
import json, os, statistics as st, sys
HERE = os.path.dirname(os.path.abspath(__file__))
M = ['pts', 'reb', 'ast', '3pm', 'pra', 'pr', 'pa', 'ra']


def main(d):
    R = {k: json.load(open(os.path.join(d, k, 'prop_model_v2.json'))) for k in ('B', 'S0', 'S1')}
    out = {'about': 'point-estimate comparison on the 2025-26 test season; fit 2024-25'}
    mae = {k: {m: R[k]['mae']['v2'][m] for m in M} for k in R}
    out['mae'] = {k: {'mean': round(st.mean(v.values()), 4), **v} for k, v in mae.items()}

    def ll(k, src):
        b = R[k][src]
        return {m: (b[m]['v2']['logloss_model'], b[m]['v2']['logloss_market'], b[m]['v2']['n']) for m in M if m in b and 'v2' in b[m]}
    for src in ('espn', 'kalshi'):
        out[src] = {k: {m: {'ll': v[0], 'market': v[1], 'n': v[2]} for m, v in ll(k, src).items()} for k in R}
        for k in R:
            out[src][k]['mean_ll'] = round(st.mean(v[0] for v in ll(k, src).values()), 5)
    rule = {}
    g = st.mean(mae['S0'].values()) - st.mean(mae['S1'].values())
    rule['1_mae'] = g >= 0.005 and all(mae['S1'][m] - mae['S0'][m] <= 0.005 for m in M)
    for i, src in ((2, 'espn'), (3, 'kalshi')):
        a, b = ll('S0', src), ll('S1', src)
        gain = st.mean(a[m][0] for m in a) - st.mean(b[m][0] for m in b)
        rule[f'{i}_{src}_logloss'] = gain >= 0.0005 and all(b[m][0] - a[m][0] <= 0.001 for m in b)
        out[f'{src}_gain_mean_ll'] = round(gain, 5)
    cal = True
    for src in ('espn', 'kalshi'):
        a, b = ll('S0', src), ll('S1', src)
        for m in b:
            if b[m][2] >= 500 and (b[m][0] - b[m][1]) > (a[m][0] - a[m][1]):
                cal = False
    rule['4_calibration_vs_market'] = cal
    rule['ADOPT_RECOMMENDED'] = all(rule.values())
    out['mae_gain_mean_S0_minus_S1'] = round(g, 4)
    out['mismatch_cost_mean_mae_S0_minus_B'] = round(st.mean(mae['S0'].values()) - st.mean(mae['B'].values()), 4)
    out['rule'] = rule
    json.dump(out, open(os.path.join(HERE, '..', 'data', 'minutes_phase5.json'), 'w'), indent=1)
    L = ['# Minutes GP2 phase 5: refit on GP minutes, results (rule: [minutes-gp2-phase5.md](minutes-gp2-phase5.md))', '',
         '`data/minutes_phase5.json` holds every number. Fit 2024-25, test 2025-26, point-estimate comparison. B = published (v2 minutes), S0 = GP minutes with the live frozen stacker, variance and calibration, S1 = GP minutes, everything refit.', '',
         '## Projection MAE (test season)', '', '| | mean | ' + ' | '.join(M) + ' |', '|---|---|' + '---|' * len(M)]
    for k in ('B', 'S0', 'S1'):
        L.append(f"| {k} | {out['mae'][k]['mean']} | " + ' | '.join(str(out['mae'][k][m]) for m in M) + ' |')
    for src, title in (('espn', 'ESPN pre-tip close lines, model log loss'), ('kalshi', 'Kalshi ladders, model log loss')):
        L += ['', f'## {title}', '', '| | mean | ' + ' | '.join(m for m in M if m in out[src]['S0']) + ' |', '|---|---|' + '---|' * len([m for m in M if m in out[src]['S0']])]
        for k in ('B', 'S0', 'S1'):
            L.append(f"| {k} | {out[src][k]['mean_ll']} | " + ' | '.join(str(out[src][k][m]['ll']) for m in M if m in out[src]['S0']) + ' |')
        L.append('| rows | | ' + ' | '.join(str(out[src]['S0'][m]['n']) for m in M if m in out[src]['S0']) + ' |')
        L.append('| market | | ' + ' | '.join(str(out[src]['S0'][m]['market']) for m in M if m in out[src]['S0']) + ' |')
    L += ['', f"Mean MAE gain S0 minus S1: {out['mae_gain_mean_S0_minus_S1']}; mismatch cost (S0 minus B) {out['mismatch_cost_mean_mae_S0_minus_B']} (negative = GP minutes already help even with the old fit). "
          f"Mean log loss gain S0 minus S1: ESPN {out['espn_gain_mean_ll']}, Kalshi {out['kalshi_gain_mean_ll']}.", '', '## Rule', '',
          ', '.join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in rule.items() if k != 'ADOPT_RECOMMENDED'),
          '', f"**{'ADOPT RECOMMENDED (forward check first)' if rule['ADOPT_RECOMMENDED'] else 'DO NOT ADOPT'}**"]
    open(os.path.join(HERE, '..', 'docs', 'minutes-gp2-phase5-results.md'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main(sys.argv[1])

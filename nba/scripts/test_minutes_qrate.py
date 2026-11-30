#!/usr/bin/env python3
"""
Minutes GP2 phase 2b: a plain Questionable play rate, walk-forward both ways. Rule: docs/minutes-gp2-qrate.md (committed before this file ran).
Nothing here changes pricing.

  python3 nba/scripts/test_minutes_qrate.py     reads /tmp/rotation_pool.json (built by test_rotation_minutes.py)
"""
import json, math, os, statistics as st, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rotation_minutes as RM
import test_rotation_minutes as TR
import test_minutes_bakeoff as BO
import test_minutes_pplays as PP

OUT_JSON = os.path.join(HERE, '..', 'data', 'minutes_qrate.json')
OUT_MD = os.path.join(HERE, '..', 'docs', 'minutes-gp2-qrate-results.md')
SEASONS = (2025, 2026)
PRIOR = 20
y = lambda r: 1.0 if r['played'] else 0.0
role = lambda r: 'starter' if r['st'] >= 0.5 else 'other'


def rates(rows, status):
    q = [r for r in rows if r['status'] == status]
    allr = st.mean(y(r) for r in q) if q else None
    out = {'all': allr, 'n': len(q)}
    for ro in ('starter', 'other'):
        sel = [r for r in q if role(r) == ro]
        out[ro] = {'n': len(sel), 'raw': round(st.mean(y(r) for r in sel), 4) if sel else None,
                   'shrunk': round((sum(y(r) for r in sel) + PRIOR * allr) / (len(sel) + PRIOR), 4) if sel and allr is not None else allr}
    return out


def brier(p, t):
    return (p - t) ** 2


def run_direction(rows, fit_s, test_s, model):
    fit = [r for r in rows if r['season'] == fit_s]
    te = [r for r in rows if r['season'] == test_s]
    rq = rates(fit, 'Questionable')
    for r in te:
        r['q'] = rq[role(r)]['shrunk'] if r['status'] == 'Questionable' else r['p']
    g = defaultdict(list)
    for r in te:
        g[(r['gid'], r['team'])].append(r)
    for rs in g.values():
        for k, nm in (('p', 'e_c3'), ('q', 'e_q')):
            for r, v in zip(rs, RM.rescale([(r[k], r['pm']) for r in rs], model['T'])):
                r[nm] = r[k] * v
    act = lambda r: r['min'] if r['played'] else 0.0
    qs = [r for r in te if r['status'] == 'Questionable']
    d1, t1, n1 = BO.cluster_t(qs, lambda r: brier(r['p'], y(r)) - brier(r['q'], y(r)))
    d3, t3, _ = BO.cluster_t(te, lambda r: brier(r['p'], y(r)) - brier(r['q'], y(r)))
    d4, t4, _ = BO.cluster_t(te, lambda r: abs(r['e_c3'] - act(r)) - abs(r['e_q'] - act(r)))
    res = {'fit': fit_s, 'test': test_s, 'q_rates_fit': rq, 'q_rows_test': len(qs), 'q_games': n1,
           'q_played': round(st.mean(y(r) for r in qs), 4), 'q_mean_c3': round(st.mean(r['p'] for r in qs), 4), 'q_mean_q': round(st.mean(r['q'] for r in qs), 4),
           'q_brier_c3': round(st.mean(brier(r['p'], y(r)) for r in qs), 5), 'q_brier_q': round(st.mean(brier(r['q'], y(r)) for r in qs), 5), 'q_brier_gain': round(d1, 5), 'q_brier_t': round(t1, 2),
           'all_brier_c3': round(st.mean(brier(r['p'], y(r)) for r in te), 5), 'all_brier_q': round(st.mean(brier(r['q'], y(r)) for r in te), 5), 'all_brier_gain': round(d3, 6), 'all_brier_t': round(t3, 2),
           'exp_mae_c3': round(st.mean(abs(r['e_c3'] - act(r)) for r in te), 4), 'exp_mae_q': round(st.mean(abs(r['e_q'] - act(r)) for r in te), 4), 'exp_gain': round(d4, 4), 'exp_t': round(t4, 2)}
    ctx = {}
    for s in ('Probable', 'Available'):
        sel = [r for r in te if r['status'] == s]
        ctx[s] = {'n': len(sel), 'played': round(st.mean(y(r) for r in sel), 4) if sel else None, 'mean_c3': round(st.mean(r['p'] for r in sel), 4) if sel else None}
    res['context'] = ctx
    return res


def main():
    pool = json.load(open(BO.CACHE))
    pool = TR.add_history(pool['pool'])
    PP.attach_status(pool)
    model = json.load(open(os.path.join(HERE, '..', 'data', 'rotation_minutes_model.json')))
    rows = [r for r in pool if r['season'] in SEASONS and r.get('status') is not None and 'rank' in r]
    groups = defaultdict(list)
    for r in rows:
        groups[(r['gid'], r['team'])].append(r)
    for rs in groups.values():
        for r, s in zip(rs, RM.score_pool(model, rs)):
            r['p'] = s['p_plays']
    fw = run_direction(rows, 2025, 2026, model)
    bw = run_direction(rows, 2026, 2025, model)
    res = {'forward': fw, 'backward': bw}
    rate_gap = {ro: round(abs(fw['q_rates_fit'][ro]['raw'] - bw['q_rates_fit'][ro]['raw']), 4) for ro in ('starter', 'other')}
    res['rate_gap_between_seasons'] = rate_gap
    rule = {}
    for nm, d in (('forward', fw), ('backward', bw)):
        rule[nm] = {'1_q_brier': d['q_brier_gain'] > 0 and d['q_brier_t'] >= 2.5,
                    '2_q_calibration': d['q_rows_test'] >= 150 and abs(d['q_mean_q'] - d['q_played']) <= 0.08,
                    '3_all_brier': d['all_brier_q'] <= d['all_brier_c3'],
                    '4_expected': not (d['exp_gain'] < 0 and d['exp_t'] <= -2.5)}
    rule['5_rate_stable'] = all(v <= 0.15 for v in rate_gap.values())
    rule['REGISTER'] = all(all(v.values()) for k, v in rule.items() if isinstance(v, dict)) and rule['5_rate_stable']
    res['rule'] = rule
    json.dump(res, open(OUT_JSON, 'w'), indent=1)
    write_md(res)
    print(json.dumps(res, indent=1))


def write_md(res):
    L = ['# Minutes GP2 phase 2b: Questionable play rate, walk-forward both ways (rule: [minutes-gp2-qrate.md](minutes-gp2-qrate.md))', '',
         '`data/minutes_qrate.json` holds every number. Q = the other season\'s Questionable play rate by role (shrunk, 20 pseudo-rows); C3 everywhere else.', '',
         '## Questionable rows', '', '| Direction | Q rows | Played | C3 mean | Q mean | Brier C3 | Brier Q | gain | t |', '|---|---|---|---|---|---|---|---|---|']
    for nm in ('forward', 'backward'):
        d = res[nm]
        L.append(f"| fit {d['fit']} to {d['test']} | {d['q_rows_test']} | {d['q_played']} | {d['q_mean_c3']} | {d['q_mean_q']} | {d['q_brier_c3']} | {d['q_brier_q']} | {d['q_brier_gain']:+} | {d['q_brier_t']} |")
    L += ['', '## All pool rows', '', '| Direction | Brier C3 | Brier Q | gain (t) | Expected-minutes MAE C3 | Q | gain (t) |', '|---|---|---|---|---|---|---|']
    for nm in ('forward', 'backward'):
        d = res[nm]
        L.append(f"| fit {d['fit']} to {d['test']} | {d['all_brier_c3']} | {d['all_brier_q']} | {d['all_brier_gain']:+} ({d['all_brier_t']}) | {d['exp_mae_c3']} | {d['exp_mae_q']} | {d['exp_gain']:+} ({d['exp_t']}) |")
    L += ['', '## Questionable play rates used (raw, n)', '']
    for nm in ('forward', 'backward'):
        d = res[nm]
        L.append(f"- fit {d['fit']}: starter {d['q_rates_fit']['starter']['raw']} ({d['q_rates_fit']['starter']['n']}), other {d['q_rates_fit']['other']['raw']} ({d['q_rates_fit']['other']['n']}), all {round(d['q_rates_fit']['all'], 4)}")
    L += ['', f"Gap between seasons by role: {res['rate_gap_between_seasons']}", '', '## Context, other statuses (test rows)', '']
    for nm in ('forward', 'backward'):
        L.append(f"- fit {res[nm]['fit']} to {res[nm]['test']}: {res[nm]['context']}")
    L += ['', '## Rule', '']
    for nm in ('forward', 'backward'):
        L.append(f"- {nm}: " + ', '.join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in res['rule'][nm].items()))
    L += [f"- 5_rate_stable {'PASS' if res['rule']['5_rate_stable'] else 'FAIL'}", '', f"**{'REGISTER AS SHADOW' if res['rule']['REGISTER'] else 'DO NOT REGISTER'}**"]
    open(OUT_MD, 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()

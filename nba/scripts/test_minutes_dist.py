#!/usr/bin/env python3
"""
Minutes GP2 phase 3: early-exit mixture. Rule: docs/minutes-gp2-phase3.md (committed before this file ran). Nothing here changes pricing.

  python3 nba/scripts/test_minutes_dist.py     needs lightgbm, numpy, scipy, scikit-learn; reads /tmp/rotation_pool.json (built by test_rotation_minutes.py)

B point baseline | Q quantile GBM (left-tail v1) | M early-exit mixture. Two holdouts, both required: train 2023-2025 -> 2025-26, train 2023-2024 -> 2024-25.
"""
import json, math, os, statistics as st, sys
from collections import defaultdict
import numpy as np
from scipy.stats import nbinom

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_minutes_spread as SP
import test_rotation_minutes as TR
import test_minutes_bakeoff as B

LV = [round(0.05 * i, 2) for i in range(1, 20)]
STATS = B.STATS
PHI = [round(0.02 * i + 0.01, 2) for i in range(30)]
OUT_JSON = os.path.join(HERE, '..', 'data', 'minutes_dist.json')
OUT_MD = os.path.join(HERE, '..', 'docs', 'minutes-gp2-phase3-results.md')
CANDS = ['B', 'Q', 'M']


def ct(rows, f):
    g = defaultdict(list)
    for r in rows:
        g[r['gid']].append(f(r))
    m = [st.mean(v) for v in g.values()]
    return st.mean(m), (st.mean(m) / (st.stdev(m) / math.sqrt(len(m))) if len(m) > 2 and st.stdev(m) > 0 else 0.0), len(m)


def wquant(V, W, a):
    o = np.argsort(V, axis=1)
    Vs, Ws = np.take_along_axis(V, o, 1), np.take_along_axis(W, o, 1)
    c = np.cumsum(Ws, 1)
    idx = (c >= a - 1e-9).argmax(1)
    return Vs[np.arange(len(V)), idx]


def crps(V, W, y):
    t1 = (W * np.abs(V - y[:, None])).sum(1)
    t2 = 0.5 * np.einsum('ni,nj,nij->n', W, W, np.abs(V[:, :, None] - V[:, None, :]))
    return t1 - t2


def nb_cdf(mu, phi, k):
    r = 1.0 / phi
    return nbinom.cdf(k, r, r / (r + np.maximum(mu, 1e-6)))


def nb_pmf(mu, phi, yv):
    r = 1.0 / phi
    return nbinom.pmf(yv, r, r / (r + np.maximum(mu, 1e-6)))


def run(pool, recs, model, train_seasons, test_season):
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression
    B.TRAIN, B.TEST = train_seasons, test_season
    B.fit_predict(pool)
    te = [r for r in pool if r['season'] == test_season]
    B.score(te, model)
    tr = [r for r in pool if r['season'] in train_seasons and r['played'] and r['min'] > 0 and r['gx'] is not None and r['gn'] >= 5]
    X, y = [r['gx'] for r in tr], np.array([r['min'] for r in tr])
    gb = lgb.LGBMRegressor(**SP.MEAN_KW).fit(X, y)
    gtr = np.clip(gb.predict(X), 0.5, 48)
    ex = y < 0.4 * gtr
    kw = dict(SP.MEAN_KW)
    kw['n_estimators'] = 150
    okt = [r for r in te if r['gx'] is not None]
    Xo = [r['gx'] for r in okt]
    qall = np.column_stack([lgb.LGBMRegressor(objective='quantile', alpha=a, **kw).fit(X, y).predict(Xo) for a in LV])
    Xs, ys = [x for x, e in zip(X, ex) if not e], y[~ex]
    qstay = np.column_stack([lgb.LGBMRegressor(objective='quantile', alpha=a, **kw).fit(Xs, ys).predict(Xo) for a in LV])
    clf = lgb.LGBMClassifier(**kw).fit(X, ex.astype(int))
    praw = np.clip(clf.predict_proba(Xo)[:, 1], 1e-4, 1 - 1e-4)
    curve = np.quantile(y[ex] / gtr[ex], LV)                                    # exit size as a share of the mean-GBM prediction
    for r, qa, qs, p in zip(okt, qall, qstay, praw):
        r['_qa'], r['_qs'], r['_p'] = np.sort(qa), np.sort(qs), float(p)
    pl = [r for r in te if r['played'] and r['min'] > 0 and 'GP' in r]
    fit = [r for r in pl if r['gid'] % 2 == 0]
    hold = [r for r in pl if r['gid'] % 2 == 1]
    qe = np.quantile([r['min'] - r['GP'] for r in fit], LV)
    ff = [r for r in fit if '_p' in r]
    lg = lambda p: math.log(p / (1 - p))
    pl_ = LogisticRegression(C=1e6, max_iter=1000).fit([[lg(r['_p'])] for r in ff], [1 if r['min'] < 0.4 * r['GP'] else 0 for r in ff])
    for r in pl:
        r['VB'], r['WB'] = np.clip(r['GP'] + qe, 0, 48), np.full(19, 1 / 19)
        if '_qa' in r:
            sc = r['GP'] / r['G'] if r['G'] > 0 else 1.0
            r['VQ'], r['WQ'] = np.clip(r['_qa'] * sc, 0, 48), np.full(19, 1 / 19)
            pe = float(pl_.predict_proba([[lg(r['_p'])]])[0, 1])
            r['pe'] = pe
            r['VM'] = np.concatenate([np.clip(r['_qs'] * sc, 0, 48), np.clip(curve * r['GP'], 0, 48)])
            r['WM'] = np.concatenate([np.full(19, (1 - pe) / 19), np.full(19, pe / 19)])
        else:
            r['VQ'], r['WQ'], r['VM'], r['WM'], r['pe'] = r['VB'], r['WB'], r['VB'], r['WB'], 0.0
    res = {'train': list(train_seasons), 'test': test_season, 'fit_rows': len(fit), 'holdout_rows': len(hold), 'holdout_games': len({r['gid'] for r in hold}),
           'train_rows': len(tr), 'train_exit_rate': round(float(ex.mean()), 4), 'platt': [round(float(pl_.coef_[0][0]), 3), round(float(pl_.intercept_[0]), 3)]}
    yh = np.array([r['min'] for r in hold])
    stk = lambda c: (np.array([r['V' + c] for r in hold]), np.array([r['W' + c] for r in hold]))
    S = {c: stk(c) for c in CANDS}
    # 1 calibration, 3 early exit, 5 mean
    res['coverage'] = {c: {str(a): round(float((yh < wquant(*S[c], a)).mean()), 4) for a in (0.1, 0.25, 0.5, 0.75, 0.9)} for c in CANDS}
    gp = np.array([r['GP'] for r in hold])
    res['early'] = {'actual': round(float((yh < 0.4 * gp).mean()), 4), **{c: round(float((S[c][1] * (S[c][0] < 0.4 * gp[:, None])).sum(1).mean()), 4) for c in CANDS}}
    res['mean_err'] = {c: round(float((S[c][1] * S[c][0]).sum(1).mean() - yh.mean()), 4) for c in CANDS}
    # 2 CRPS
    for r, cb, cq, cm in zip(hold, crps(*S['B'], yh), crps(*S['Q'], yh), crps(*S['M'], yh)):
        r['cB'], r['cQ'], r['cM'] = float(cb), float(cq), float(cm)
    res['crps'] = {c: round(st.mean(r['c' + c] for r in hold), 4) for c in CANDS}
    d, t, n = ct(hold, lambda r: r['cB'] - r['cM'])
    res['crps_M_vs_B'] = {'gain': round(d, 4), 't': round(t, 2), 'games': n}
    d, t, _ = ct(hold, lambda r: r['cQ'] - r['cM'])
    res['crps_M_vs_Q'] = {'gain': round(d, 4), 't': round(t, 2)}
    d, t, _ = ct(hold, lambda r: r['cB'] - r['cQ'])
    res['crps_Q_vs_B'] = {'gain': round(d, 4), 't': round(t, 2)}
    # 4 props
    rec = {(x['gid'], x['aid']): x for x in recs}

    def arr(rows):
        o = {}
        for s in STATS:
            sel = [(r, rec[(r['gid'], r['aid'])]) for r in rows if (r['gid'], r['aid']) in rec and r['pm'] > 0]
            o[s] = ([a for a, _ in sel], np.array([b['mu'][s] / a['pm'] for a, b in sel]), np.array([b['y'][s] for a, b in sel]))
        return o
    fa, ha = arr(fit), arr(hold)
    ll, per_row, phis, under = {}, defaultdict(lambda: defaultdict(float)), {}, {c: [] for c in CANDS}
    for s in STATS:
        for c in CANDS:
            rows, rate, yy = fa[s]
            V = np.array([r['V' + c] for r in rows]); W = np.array([r['W' + c] for r in rows])
            best = max(PHI, key=lambda p: np.log(np.maximum((W * nb_pmf(rate[:, None] * V, p, yy[:, None])).sum(1), 1e-12)).sum())
            phis[f'{s}_{c}'] = best
            rows, rate, yy = ha[s]
            V = np.array([r['V' + c] for r in rows]); W = np.array([r['W' + c] for r in rows])
            base = np.floor(rate * np.array([r['GP'] for r in rows]))
            losses = []
            for off in (-1, 0, 1):
                L = base + off + 0.5
                ok = L > 0
                po = np.clip(1 - (W * nb_cdf(rate[:, None] * V, best, np.floor(L)[:, None])).sum(1), 1e-4, 1 - 1e-4)
                o = (yy > L).astype(float)
                l = -(o * np.log(po) + (1 - o) * np.log(1 - po))
                for r, v, z in zip(rows, l, ok):
                    if z:
                        per_row[(r['gid'], r['aid'])][c] += 0.0
                losses.append(l[ok])
                under[c].append(-np.log(1 - po)[ok & (o == 0)])
                for i in np.where(ok)[0]:
                    per_row[(rows[i]['gid'], rows[i]['aid'], s, off)] = per_row.get((rows[i]['gid'], rows[i]['aid'], s, off), {})
                    per_row[(rows[i]['gid'], rows[i]['aid'], s, off)][c] = float(l[i])
            ll[(s, c)] = float(np.concatenate(losses).mean())
    res['phi'] = phis
    res['logloss'] = {s: {c: round(ll[(s, c)], 5) for c in CANDS} for s in STATS}
    res['logloss_all'] = {c: round(st.mean(ll[(s, c)] for s in STATS), 5) for c in CANDS}
    keyrow = {(r['gid'], r['aid']): r for r in hold}
    byrow = defaultdict(lambda: defaultdict(list))
    for k, d_ in per_row.items():
        if len(k) == 4 and all(c in d_ for c in CANDS):
            for c in CANDS:
                byrow[(k[0], k[1])][c].append(d_[c])
    rr = [{'gid': g, 'r': keyrow[(g, a)], **{c: st.mean(v[c]) for c in CANDS}} for (g, a), v in byrow.items()]
    d, t, n = ct(rr, lambda z: z['B'] - z['M'])
    res['props_M_vs_B'] = {'gain': round(d, 5), 't': round(t, 2), 'games': n}
    d, t, _ = ct(rr, lambda z: z['Q'] - z['M'])
    res['props_M_vs_Q'] = {'gain': round(d, 5), 't': round(t, 2)}
    d, t, _ = ct(rr, lambda z: z['B'] - z['Q'])
    res['props_Q_vs_B'] = {'gain': round(d, 5), 't': round(t, 2)}
    ctx = {}
    for name, f in (('early_exit_rows', lambda z: z['r']['min'] < 0.4 * z['r']['GP']), ('top5', lambda z: z['r']['rank'] <= 5), ('rank_6_plus', lambda z: z['r']['rank'] > 5)):
        sub = [z for z in rr if f(z)]
        ctx[name] = {'rows': len(sub), 'B_minus_M': round(st.mean(z['B'] - z['M'] for z in sub), 5) if sub else None, 'B_minus_Q': round(st.mean(z['B'] - z['Q'] for z in sub), 5) if sub else None}
    ctx['under_side_lines_logloss'] = {c: round(float(np.concatenate(under[c]).mean()), 5) for c in CANDS}
    res['context'] = ctx
    cov = res['coverage']['M']
    res['rule'] = {'1_calibration': all(abs(cov[str(a)] - a) <= 0.02 for a in (0.1, 0.25, 0.5, 0.75, 0.9)),
                   '2_crps': res['crps_M_vs_B']['gain'] > 0 and res['crps_M_vs_B']['t'] >= 3 and res['crps_M_vs_Q']['gain'] > 0 and res['crps_M_vs_Q']['t'] >= 2.5,
                   '3_early_exit': abs(res['early']['M'] - res['early']['actual']) <= 0.015,
                   '4_props': res['props_M_vs_B']['gain'] > 0 and res['props_M_vs_B']['t'] >= 3 and all(res['logloss'][s]['M'] <= res['logloss'][s]['B'] for s in STATS),
                   '5_mean': abs(res['mean_err']['M']) <= 0.5}
    return res


def main():
    P = json.load(open(B.CACHE))
    recs = P['recs']
    pool = TR.add_history(P['pool'])
    B.gbm_features(pool)
    model = json.load(open(os.path.join(HERE, '..', 'data', 'rotation_minutes_model.json')))
    out = {'holdout_2025_26': run(pool, recs, model, (2023, 2024, 2025), 2026), 'holdout_2024_25': run(pool, recs, model, (2023, 2024), 2025)}
    out['REGISTER'] = all(all(v['rule'].values()) for v in out.values() if isinstance(v, dict))
    json.dump(out, open(OUT_JSON, 'w'), indent=1, default=float)
    write_md(out)
    print(json.dumps(out, indent=1, default=float))


def write_md(out):
    L = ['# Minutes GP2 phase 3: early-exit mixture, results (rule: [minutes-gp2-phase3.md](minutes-gp2-phase3.md))', '',
         '`data/minutes_dist.json` holds every number. B point baseline, Q quantile GBM (left-tail v1), M early-exit mixture. Scores on the odd-game holdout half of each season.', '']
    for k, d in out.items():
        if not isinstance(d, dict):
            continue
        L += [f"## {k}: train {d['train']}, score season id {d['test']} ({d['holdout_rows']:,} rows, {d['holdout_games']} games; train exit rate {d['train_exit_rate']*100:.1f}%)", '',
              '| | B | Q | M |', '|---|---|---|---|', f"| CRPS | {d['crps']['B']} | {d['crps']['Q']} | {d['crps']['M']} |",
              f"| Share under 0.4 x GP (actual {d['early']['actual']}) | {d['early']['B']} | {d['early']['Q']} | {d['early']['M']} |",
              f"| Mean error (min) | {d['mean_err']['B']} | {d['mean_err']['Q']} | {d['mean_err']['M']} |",
              '| Share of actual below q10 / q25 / q50 / q75 / q90 | ' + ' | '.join(' / '.join(f"{d['coverage'][c][a]*100:.1f}" for a in ('0.1', '0.25', '0.5', '0.75', '0.9')) for c in CANDS) + ' |',
              f"| Props log loss, all lines | {d['logloss_all']['B']} | {d['logloss_all']['Q']} | {d['logloss_all']['M']} |", '']
        for s in STATS:
            L.append(f"- {s}: " + ', '.join(f"{c} {d['logloss'][s][c]}" for c in CANDS))
        L += ['', f"CRPS gain M vs B {d['crps_M_vs_B']['gain']:+} (t {d['crps_M_vs_B']['t']}), M vs Q {d['crps_M_vs_Q']['gain']:+} (t {d['crps_M_vs_Q']['t']}), Q vs B {d['crps_Q_vs_B']['gain']:+} (t {d['crps_Q_vs_B']['t']}).",
              f"Props log loss gain M vs B {d['props_M_vs_B']['gain']:+} (t {d['props_M_vs_B']['t']}), M vs Q {d['props_M_vs_Q']['gain']:+} (t {d['props_M_vs_Q']['t']}), Q vs B {d['props_Q_vs_B']['gain']:+} (t {d['props_Q_vs_B']['t']}).",
              f"Context: {d['context']}", f"Platt (slope, intercept): {d['platt']}", '',
              'Rule: ' + ', '.join(f"{a} {'PASS' if b else 'FAIL'}" for a, b in d['rule'].items()), '']
    L.append(f"**{'REGISTER M AS SHADOW' if out['REGISTER'] else 'DO NOT REGISTER'}**")
    open(OUT_MD, 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()

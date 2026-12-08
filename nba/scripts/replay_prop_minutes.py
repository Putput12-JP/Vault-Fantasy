#!/usr/bin/env python3
"""Replay of docs/prop-minutes-fix.md on the stored prop record: every lean row of leans/<day>.json (nba-data branch) re-priced on the capped minutes,
then the Signals and Grades builders run on both versions and compared.

  per row: E = min(row minutes (GP, as priced), raw GBM minutes + CAP) from the Minutes ledger's last value before tip (raw GBM = the scenario number
           when no Questionable teammate is weighed; the historical state is not kept, so the weighting cannot be replayed)
           mu_new = mu x (E / minutes)^k, k = 1.0 pts / 0.99 reb / 0.98 ast / 0.96 3pm / 1.0 combos (measured on the live board: elasticity of mu_for to minutes)
           p_new  = p + raw(mu_new, var_new) - raw(mu, var), the same distribution the model uses, so the stored calibration offset is kept
           side   = O when p_new > 0.5. A flipped side has no stored price (never inferred): its units are left out; hit rate is scored on the new side.
  python3 nba/scripts/replay_prop_minutes.py <nba-data checkout root with snapshots/*/minutes.jsonl + meta.jsonl> [out.json]"""
import json, math, os, subprocess, sys, copy
sys.path.insert(0, os.path.dirname(__file__))
import build_prop_signals as S, build_prop_grades as G, ledger as L, pricing as PX

CAP = 2.0
K = {'pts': 1.0, 'reb': .99, 'ast': .98, '3pm': .96}
root = sys.argv[1]
out_path = sys.argv[2] if len(sys.argv) > 2 else '/tmp/replay_prop_minutes.json'
cache = '/tmp/leans_cache.json'
if not os.path.exists(cache):
    days = S.load_days(); json.dump(days, open(cache, 'w'))
days = json.load(open(cache))
pr = PX.Pricer(example=False)
VAR = pr.PR['variance']

series = L.load_src(root, 'minutes', '2020-01-01')
raw = {}                       # 'game|pid' -> (GP minutes, raw GBM minutes) last value before tip
for k, x in series.items():
    m = x['meta']
    pre = [v for t, v in sorted(x['series']) if m and t < m['tip'] and v is not None]
    if pre and len(pre[-1]) > 10 and pre[-1][4] is not None:
        raw[k] = (pre[-1][10], pre[-1][4])


def rawp(stat, mu, v, line):
    v = max(.25, v)
    return PX.nb_sf(math.floor(line), mu, v) if stat in PX.COUNT else 1 - PX.Phi((line - mu) / math.sqrt(v))


def vol(stat, mu):
    c = VAR.get(stat)
    return c[0] + c[1] * mu + c[2] * mu * mu if c else None


stats = {'rows': 0, 'matched': 0, 'changed': 0, 'flipped': 0}
new_days = copy.deepcopy(days)
for day, d in new_days.items():
    ix = {c: i for i, c in enumerate(d['cols'])}
    for r in d['rows']:
        stats['rows'] += 1
        key = f"{r[ix['game']]}|{r[ix['pid']]}"
        m0, mu0, sd0, p0, line, st = r[ix['min']], r[ix['mu']], r[ix['sd']], r[ix['p']], r[ix['line']], r[ix['stat']]
        if key not in raw or m0 is None or not m0 or mu0 is None or sd0 is None or p0 is None:
            continue
        stats['matched'] += 1
        e = min(m0, raw[key][1] + CAP)
        if e >= m0 - 1e-9:
            continue
        stats['changed'] += 1
        k = K.get(st, 1.0)
        mu1 = mu0 * (e / m0) ** k
        v0 = sd0 * sd0
        v1 = v0 + (vol(st, mu1) - vol(st, mu0) if vol(st, mu0) is not None else v0 * (mu1 / mu0 - 1))
        p1 = min(.99, max(.01, p0 + rawp(st, mu1, v1, line) - rawp(st, mu0, v0, line)))
        side1 = 'O' if p1 > .5 else 'U'
        r[ix['min']], r[ix['mu']], r[ix['sd']], r[ix['p']] = round(e, 1), round(mu1, 3), round(math.sqrt(max(.25, v1)), 3), round(p1, 4)
        if side1 != r[ix['side']]:
            stats['flipped'] += 1
            r[ix['side']] = side1; r[ix['price']] = None; r[ix['book']] = None; r[ix['units']] = None
print(stats)

S.load_days = lambda: days
old_s, old_g = S.build(), None
old_g = G.build()
S.load_days = lambda: new_days
new_s, new_g = S.build(), G.build()
json.dump({'stats': stats, 'old_s': old_s, 'new_s': new_s, 'old_g': old_g[0] if isinstance(old_g, tuple) else old_g, 'new_g': new_g[0] if isinstance(new_g, tuple) else new_g},
          open(out_path, 'w'), separators=(',', ':'))
print('written', out_path)

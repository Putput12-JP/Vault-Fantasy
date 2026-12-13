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

CAP = float(os.environ.get('CAP', '3.0'))
K = {'pts': 1.0, 'reb': .99, 'ast': .98, '3pm': .96}
STRETCH = '--stretch' in sys.argv                  # add pricing.py STRETCH_B: mu x (1 + b x cut / minutes); combos use the stat-weighted mean b (2024-25 starter means 14.3 / 5.2 / 3.3 for pts / reb / ast)
B = {'pts': 0.78, 'reb': -0.28, 'ast': 0.73, '3pm': 0.39}       # fitted at cap 3.0 on 2024-25 starters (docs/prop-minutes-fix.md)
W = {'pts': 14.32, 'reb': 5.16, 'ast': 3.32}
COMBO_B = {c: sum(B[x] * W[x] for x in parts) / sum(W[x] for x in parts) for c, parts in (('pra', ('pts', 'reb', 'ast')), ('pr', ('pts', 'reb')), ('pa', ('pts', 'ast')), ('ra', ('reb', 'ast')))}
args = [a for a in sys.argv[1:] if not a.startswith('--')]
root = args[0]
out_path = args[1] if len(args) > 1 else '/tmp/replay_prop_minutes.json'
cache = '/tmp/leans_cache.json'
os.environ['VAULT_NO_RESTATE'] = '1'                 # the replay starts from the raw stored rows
if not os.path.exists(cache):
    days = S.load_days(restate=True); json.dump(days, open(cache, 'w'))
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
        if STRETCH:
            mu1 *= 1 + (B.get(st) if st in B else COMBO_B.get(st, 0.0)) * (m0 - e) / e
        v0 = sd0 * sd0
        v1 = v0 + (vol(st, mu1) - vol(st, mu0) if vol(st, mu0) is not None else v0 * (mu1 / mu0 - 1))
        p1 = min(.99, max(.01, p0 + rawp(st, mu1, v1, line) - rawp(st, mu0, v0, line)))
        side1 = 'O' if p1 > .5 else 'U'
        r[ix['min']], r[ix['mu']], r[ix['sd']], r[ix['p']] = round(e, 1), round(mu1, 3), round(math.sqrt(max(.25, v1)), 3), round(p1, 4)
        if side1 != r[ix['side']]:
            stats['flipped'] += 1
            r[ix['side']] = side1; r[ix['price']] = None; r[ix['book']] = None; r[ix['units']] = None
print(stats)
if '--export' in sys.argv:                           # the restated rows, read back by restate_prop_minutes.apply()
    import restate_prop_minutes as RP
    adj = {}
    for day, d in days.items():
        ix = {c: i for i, c in enumerate(d['cols'])}
        for r0, r1 in zip(d['rows'], new_days[day]['rows']):
            if r0[ix['min']] != r1[ix['min']]:
                adj.setdefault(day, {})[RP.key(ix, r0)] = [r1[ix['min']], r1[ix['mu']], r1[ix['sd']], r1[ix['p']], r1[ix['side']]]
    json.dump({'through': max(days), 'cap': CAP, 'stretch': STRETCH, 'n': sum(len(v) for v in adj.values()), 'days': adj},
              open(RP.FILE, 'w'), separators=(',', ':'))
    print('restated rows written', RP.FILE)

S.load_days = lambda: days
old_s, old_g = S.build(), None
old_g = G.build()
S.load_days = lambda: new_days
new_s, new_g = S.build(), G.build()
json.dump({'stats': stats, 'old_s': old_s, 'new_s': new_s, 'old_g': old_g[0] if isinstance(old_g, tuple) else old_g, 'new_g': new_g[0] if isinstance(new_g, tuple) else new_g},
          open(out_path, 'w'), separators=(',', ':'))
print('written', out_path)

# calibration of the model's P(over) on the rows the cap changed, by how many minutes it cut (clock c, resolved, no pushes)
buckets = [(0, 1.5), (1.5, 3), (3, 5), (5, 99)]
agg = {b: [0, 0.0, 0.0, 0.0, 0.0] for b in buckets}
for day, d in days.items():
    ix = {c: i for i, c in enumerate(d['cols'])}
    for r0, r1 in zip(d['rows'], new_days[day]['rows']):
        if r0[ix['clock']] != 'c' or r0[ix['y']] is None or r0[ix['y']] == r0[ix['line']] or r0[ix['p']] is None or r0[ix['min']] == r1[ix['min']]:
            continue
        cut = r0[ix['min']] - r1[ix['min']]
        win = 1.0 if r0[ix['y']] > r0[ix['line']] else 0.0
        for b in buckets:
            if b[0] <= cut < b[1]:
                a = agg[b]; a[0] += 1; a[1] += (r0[ix['p']] - win) ** 2; a[2] += (r1[ix['p']] - win) ** 2; a[3] += r0[ix['p']]; a[4] += r1[ix['p']]; a.append(win) if False else None
                agg[b].append(win)
print('CALIBRATION on rows the cap changed (Brier old / new, mean P(over) old / new, actual over rate)')
for b, a in agg.items():
    n = a[0]
    if n:
        print(f"  cut {b[0]}-{b[1]} min: n={n} Brier {a[1] / n:.4f} / {a[2] / n:.4f}  P(over) {a[3] / n:.3f} / {a[4] / n:.3f}  actual {sum(a[5:]) / n:.3f}")

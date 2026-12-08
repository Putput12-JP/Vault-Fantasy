#!/usr/bin/env python3
"""Minutes backtest for docs/prop-minutes-fix.md: A v2 (slot 0), B raw GBM (slot 4), C GP as priced (slot 10), on the Minutes record's logged rows.
  python3 nba/scripts/backtest_prop_minutes.py <root of an nba-data checkout with snapshots/*/minutes.jsonl, meta.jsonl and results/>"""
import json, os, random, sys
sys.path.insert(0, os.path.dirname(__file__))
import ledger as L

root = sys.argv[1]
L_ = L.load_src(root, 'minutes', '2020-01-01')
rows = []
for k, x in L_.items():
    m = x['meta']
    before = [v for t, v in sorted(x['series']) if m and t < m['tip']]
    pre = [v for v in before if v is not None]
    if not m or not pre or not os.path.exists(os.path.join(root, 'results', f"{m['game']}.json")):
        continue
    bx = {int(a): v for a, v in json.load(open(os.path.join(root, 'results', f"{m['game']}.json"))).items()}
    st = bx.get(int(m['pid']))
    if not st or not st.get('minutes'):
        continue                                   # played only
    v = pre[-1]
    g = lambda i: v[i] if len(v) > i and v[i] is not None else None
    rows.append({'day': L.tip_day(m['tip']), 'tg': f"{m['game']}|{m['team']}", 'act': st['minutes'], 'avg': v[1], 'A': v[0], 'B': g(4), 'C': g(10),
                 'five': g(3), 'q': g(13)})
rows = [r for r in rows if r['B'] is not None and r['C'] is not None]
for r in rows:
    r['E'] = min(r['C'], r['B'] + float(os.environ.get('CAP', '3.0')))             # the frozen cap (pricing.py PROP_MIN_CAP); B stands in for the scenario number (identical without a Questionable teammate)
print('rows with A, B, C:', len(rows), 'days', len({r['day'] for r in rows}))
qteam = {r['tg'] for r in rows if r['q'] is not None}

def stat(rs, key):
    e = [r[key] - r['act'] for r in rs]
    return (sum(abs(x) for x in e) / len(e), sum(e) / len(e), sum(abs(x) >= 8 for x in e) / len(e)) if e else (None,) * 3

def boot(rs, a, b, n=2000):
    by = {}
    for r in rs:
        by.setdefault(r['tg'], []).append(abs(r[a] - r['act']) - abs(r[b] - r['act']))
    keys = list(by)
    random.seed(1)
    ds = []
    for _ in range(n):
        picks = [by[random.choice(keys)] for _ in keys]
        ds.append(sum(map(sum, picks)) / sum(map(len, picks)))
    ds.sort()
    return sum(map(sum, by.values())) / sum(map(len, by.values())), ds[int(.025 * n)], ds[int(.975 * n)]


days = sorted({r['day'] for r in rows}); half = days[len(days) // 2]
groups = {'all': rows, 'avg>=28 (primary)': [r for r in rows if r['avg'] >= 28], 'avg>=28 first half': [r for r in rows if r['avg'] >= 28 and r['day'] < half],
          'avg>=28 second half': [r for r in rows if r['avg'] >= 28 and r['day'] >= half], 'confirmed starters': [r for r in rows if r['five']],
          'team has Questionable': [r for r in rows if r['tg'] in qteam], 'team has Questionable, avg>=28': [r for r in rows if r['tg'] in qteam and r['avg'] >= 28],
          'each model projects >=28 (own)': None}
for name, rs in groups.items():
    if rs is None:
        print(f"\n{name}:")
        for key in 'ABC':
            sel = [r for r in rows if r[key] >= 28]; mae, bias, m8 = stat(sel, key)
            print(f"  {key}: n={len(sel)} MAE {mae:.2f} bias {bias:+.2f} miss8 {m8:.1%}")
        continue
    print(f"\n{name}: n={len(rs)}")
    for key in 'ABC':
        mae, bias, m8 = stat(rs, key)
        print(f"  {key}: MAE {mae:.3f} bias {bias:+.2f} miss8 {m8:.1%}")
    if rs:
        d, lo, hi = boot(rs, 'B', 'C'); print(f"  B - C MAE diff {d:+.3f}  95% [{lo:+.3f}, {hi:+.3f}]")

print("\nEXPLORATORY (not pre-registered): avg>=28, split by how far the pool stretch lifted C above the raw GBM (C - B)")
pri = [r for r in rows if r['avg'] >= 28]
for lab, f in (('C-B < 1', lambda d: d < 1), ('1 <= C-B < 3', lambda d: 1 <= d < 3), ('C-B >= 3', lambda d: d >= 3)):
    rs = [r for r in pri if f(r['C'] - r['B'])]
    if not rs:
        continue
    print(f"  {lab}: n={len(rs)} (mean C-B {sum(r['C'] - r['B'] for r in rs) / len(rs):+.2f}, actual minus avg {sum(r['act'] - r['avg'] for r in rs) / len(rs):+.2f})")
    for key in 'BC':
        mae, bias, m8 = stat(rs, key); print(f"    {key}: MAE {mae:.3f} bias {bias:+.2f} miss8 {m8:.1%}")
    d, lo, hi = boot(rs, 'B', 'C'); print(f"    B - C MAE diff {d:+.3f}  95% [{lo:+.3f}, {hi:+.3f}]")

print("\nE = C capped at B + CAP (cap frozen before this run, but the data is the same data that suggested it: in-sample), avg>=28")
for lab, rs in (('all 28+', pri), ('first half', [r for r in pri if r['day'] < half]), ('second half', [r for r in pri if r['day'] >= half]), ('C-B >= 3', [r for r in pri if r['C'] - r['B'] >= 3])):
    print(f"  {lab}: n={len(rs)}")
    for key in 'BCE':
        mae, bias, m8 = stat(rs, key); print(f"    {key}: MAE {mae:.3f} bias {bias:+.2f} miss8 {m8:.1%}")
    d, lo, hi = boot(rs, 'E', 'C'); print(f"    E - C MAE diff {d:+.3f}  95% [{lo:+.3f}, {hi:+.3f}]")

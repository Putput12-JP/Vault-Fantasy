#!/usr/bin/env python3
"""Forward read of docs/prop-minutes-fix.md: rule registered 2026-12-07, before any forward row exists. Reads only rows from FROM (the merge date of PR 653) on.

  python3 nba/scripts/read_prop_minutes_forward.py FROM ROOT      FROM = YYYY-MM-DD (first tip day on the new model); ROOT = a checkout of the nba-data
                                                                  branch with snapshots/*/minutes.jsonl, meta.jsonl and results/ (git archive, as the backtest)
Minutes (ledger rows with both slot 10 = the pool's GP number and slot 14 = the priced prop minutes; players who played; recent average 28+):
  M1 (needs 1,000 such rows): MAE of slot 14 <= MAE of slot 10 and |bias| of slot 14 <= |bias| of slot 10.
  M2 (needs 150 rows where slot 10 - slot 14 >= 3): the share missed by 8+ minutes is not higher for slot 14.
Prop probability (leans, last look, resolved, no pushes; cut = slot 10 - the row's minutes):
  P1 (needs 300 rows with cut >= 3): mean P(over) is within 2 standard errors of the actual over rate (the replay found .45 against .52 to .57; that gap is what this checks).
  P2 (same rows): Brier of the model is not worse than the Brier of the no-vig market price by more than 0.005.
Signals and grades (reported, not a pass/fail: too little power): A+, A, A- and the strong tier, edge against the market's own chance, rows from FROM on.
Nothing is retuned before every item that has enough rows is read; an item without enough rows says so. A FAIL names the change to make (raise PROP_MIN_CAP, or set PROP_MIN_MODE = 'gp')."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import ledger as L
import build_prop_signals as S
import build_prop_grades as G

NEED = {'M1': 1000, 'M2': 150, 'P1': 300}


def verdicts(m_rows, p_rows):
    """m_rows: [(actual, slot10, slot14, avg)], p_rows: [(p_model, p_mkt, over 1/0)] for cut >= 3. -> {item: (verdict, text)}"""
    out = {}
    st = [r for r in m_rows if r[3] >= 28]
    if len(st) < NEED['M1']:
        out['M1'] = ('WAIT', f'{len(st)} of {NEED["M1"]} starter rows')
    else:
        e10, e14 = [r[1] - r[0] for r in st], [r[2] - r[0] for r in st]
        mae10, mae14 = sum(map(abs, e10)) / len(st), sum(map(abs, e14)) / len(st)
        b10, b14 = sum(e10) / len(st), sum(e14) / len(st)
        ok = mae14 <= mae10 and abs(b14) <= abs(b10)
        out['M1'] = ('PASS' if ok else 'FAIL', f'n={len(st)} MAE {mae14:.3f} vs {mae10:.3f}, bias {b14:+.2f} vs {b10:+.2f}')
    cut = [r for r in st if r[1] - r[2] >= 3]
    if len(cut) < NEED['M2']:
        out['M2'] = ('WAIT', f'{len(cut)} of {NEED["M2"]} rows with a 3+ minute cut')
    else:
        m10, m14 = sum(abs(r[1] - r[0]) >= 8 for r in cut) / len(cut), sum(abs(r[2] - r[0]) >= 8 for r in cut) / len(cut)
        out['M2'] = ('PASS' if m14 <= m10 else 'FAIL', f'n={len(cut)} missed by 8+: {m14:.1%} vs {m10:.1%}')
    if len(p_rows) < NEED['P1']:
        out['P1'] = out['P2'] = ('WAIT', f'{len(p_rows)} of {NEED["P1"]} props cut 3+ minutes')
    else:
        n = len(p_rows); mp = sum(r[0] for r in p_rows) / n; ao = sum(r[2] for r in p_rows) / n
        se = math.sqrt(max(ao * (1 - ao), 1e-9) / n)
        out['P1'] = ('PASS' if abs(mp - ao) <= 2 * se else 'FAIL', f'n={n} mean P(over) {mp:.3f} vs actual {ao:.3f} (2 se = {2 * se:.3f})')
        bm = sum((r[0] - r[2]) ** 2 for r in p_rows) / n; bk = sum((r[1] - r[2]) ** 2 for r in p_rows) / n
        out['P2'] = ('PASS' if bm <= bk + 0.005 else 'FAIL', f'Brier model {bm:.4f} vs market {bk:.4f}')
    return out


def main(frm, root):
    series = L.load_src(root, 'minutes', frm)
    m_rows = []
    for k, x in series.items():
        m = x['meta']
        pre = [v for t, v in sorted(x['series']) if m and t < m['tip'] and v is not None]
        path = os.path.join(root, 'results', f"{m['game']}.json") if m else ''
        if not pre or not os.path.exists(path) or L.tip_day(m['tip']) < frm:
            continue
        v = pre[-1]
        if len(v) < 15 or v[10] is None or v[14] is None:
            continue
        st = {int(a): b for a, b in json.load(open(path)).items()}.get(int(m['pid']))
        if st and st.get('minutes'):
            m_rows.append((st['minutes'], v[10], v[14], v[1]))
    days = {d: v for d, v in S.load_days(restate=True).items() if d >= frm}
    p_rows = []
    pool = {}
    for k, x in series.items():
        m = x['meta']
        pre = [v for t, v in sorted(x['series']) if m and t < m['tip'] and v is not None]
        if pre and len(pre[-1]) > 10 and pre[-1][10] is not None:
            pool[f"{m['game']}|{m['pid']}"] = pre[-1][10]
    for d in days.values():
        ix = {c: i for i, c in enumerate(d['cols'])}
        for r in d['rows']:
            if r[ix['clock']] != 'c' or r[ix['y']] is None or r[ix['y']] == r[ix['line']] or r[ix['p']] is None or r[ix['p_mkt']] is None or not r[ix['min']]:
                continue
            p10 = pool.get(f"{r[ix['game']]}|{r[ix['pid']]}")
            if p10 is not None and p10 - r[ix['min']] >= 3:
                p_rows.append((r[ix['p']], r[ix['p_mkt']], 1.0 if r[ix['y']] > r[ix['line']] else 0.0))
    res = verdicts(m_rows, p_rows)
    print(f'Forward read from {frm}: {len(m_rows)} minutes rows, {len(p_rows)} props cut 3+ minutes')
    for k in ('M1', 'M2', 'P1', 'P2'):
        print(f'  {k}: {res[k][0]}  {res[k][1]}')
    S.load_days = lambda: days
    gr = G.build()
    gr = gr[0] if isinstance(gr, tuple) else gr
    print('  grades (rows from FROM, graded side vs market-expected):')
    for g in ('A+', 'A', 'A-'):
        r = gr['grade'].get(g)
        if r and r[0]:
            print(f'    {g}: n={r[0]} win {r[1] / r[0]:.1%} edge {(r[1] - r[2]) / r[0] * 100:+.1f} (se {r[3] * 100:.1f})')
    return res


def selftest():
    import random
    random.seed(3)
    m = [(random.gauss(30, 4), 34.0, 31.0, 30.0) for _ in range(1200)]
    p = [(0.46, 0.5, 1.0 if random.random() < 0.46 else 0.0) for _ in range(400)]
    r = verdicts(m, p)
    assert r['M1'][0] == 'PASS' and r['M2'][0] == 'PASS' and r['P1'][0] == 'PASS', r
    p2 = [(0.40, 0.5, 1.0 if random.random() < 0.55 else 0.0) for _ in range(400)]
    assert verdicts(m, p2)['P1'][0] == 'FAIL'
    assert verdicts(m[:10], p[:10])['M1'][0] == 'WAIT'
    print('selftest ok')


if __name__ == '__main__':
    selftest() if sys.argv[1:] == ['--selftest'] else main(sys.argv[1], sys.argv[2])

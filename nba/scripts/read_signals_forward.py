#!/usr/bin/env python3
"""
Forward read of the Signals agree totals and the Prop Grades on the refit model. Rule: docs/signals-grades-forward-read.md (committed before this file read any window row).
Nothing here changes pricing, a record, a cut or a tier.

  python3 nba/scripts/read_signals_forward.py --count [--since 2026-12-01 --until YYYY-MM-DD]     group sizes only: no win, loss, edge or unit is printed
  python3 nba/scripts/read_signals_forward.py --read  [--since 2026-12-01 --until YYYY-MM-DD]     the ONE read: on or after 2026-12-22 and 3,000+ graded props

Needs `git fetch origin nba-data` (the leans day files) and the repo's current data/gamelogs.json and data/player_projections.json.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_prop_signals as S
import build_prop_grades as G
import build_signals_backtest as B

DATA = os.path.join(HERE, '..', 'data')
MIN_DATE, MIN_PROPS = '2026-12-22', 3000
GROUPS = {'A+ and A together': ('grade', ['A+', 'A']), '4+ agree, none against': ('agree', ['4|0', '5|0']),
          'A+': ('grade', ['A+']), 'A': ('grade', ['A']), 'A-': ('grade', ['A-']), 'A+/A/A- together': ('grade', ['A+', 'A', 'A-']),
          '5/5 agree, none against (5|0)': ('agree', ['5|0']), '4 agree, 1 against (4|1)': ('agree', ['4|1']), 'Strong tier': ('tier', ['strong']), 'B+/B': ('grade', ['B+', 'B'])}
PRIMARY = ('A+ and A together', '4+ agree, none against')


def build(days):
    base = S.load_days
    S.load_days = lambda: days
    try:
        rs = S.build()
        rg, _ = G.build()
    finally:
        S.load_days = base
    return rs, rg


def tables(rs, rg):
    return {'agree': rs['agree'], 'tier': rs['tier'], 'grade': rg['grade']}


def main():
    a = sys.argv
    since = a[a.index('--since') + 1] if '--since' in a else '2026-12-01'
    until = a[a.index('--until') + 1] if '--until' in a else '9999-12-31'
    days = S.load_days(restate=True)
    win = {d: v for d, v in days.items() if since <= d <= until}
    if not win:
        print(f'no leans day files in {since}..{until}')
        return
    rs, rg = build(win)
    t = tables(rs, rg)
    graded = sum(r[0] for r in rg['grade'].values())
    if '--count' in a:
        print(json.dumps({'since': since, 'until': until, 'first': rs['first'], 'last': rs['through'], 'graded_props': graded,
                          'group_n': {lab: sum((t[tb].get(k) or [0])[0] for k in keys) for lab, (tb, keys) in GROUPS.items()},
                          'ready': graded >= MIN_PROPS and (until if until != '9999-12-31' else rs['through']) >= MIN_DATE}, indent=1))
        return
    last = rs['through']
    assert '--read' in a, 'use --count or --read'
    assert graded >= MIN_PROPS and last >= MIN_DATE, f'not ready: {graded} graded props through {last}; the registered read needs {MIN_PROPS} and {MIN_DATE}'
    pre = {d: v for d, v in days.items() if d <= '2026-11-29'}
    prs, prg = build(pre)
    pt = tables(prs, prg)
    half = rs['half']
    out = {'since': since, 'last': last, 'graded_props': graded, 'half': half, 'window': {}, 'before_window': {}, 'verdict': {}}
    for lab, (tb, keys) in GROUPS.items():
        out['window'][lab] = B.comb([t[tb].get(k) for k in keys])
        out['before_window'][lab] = B.comb([pt[tb].get(k) for k in keys])
        if lab in PRIMARY:
            out['verdict'][lab] = B.verdict(out['window'][lab])
    # halves of the window, for the same groups, from the per-day records
    for hk, sel in (('first_half', lambda d: d < half), ('second_half', lambda d: d >= half)):
        hs = {d: v for d, v in win.items() if sel(d)}
        if hs:
            hrs, hrg = build(hs)
            ht = tables(hrs, hrg)
            out.setdefault('halves', {})[hk] = {lab: B.comb([ht[tb].get(k) for k in keys]) for lab, (tb, keys) in GROUPS.items()}
    json.dump(out, open(os.path.join(DATA, 'signals_forward_read.json'), 'w'), indent=1, default=float)
    L = [f'# Signals and grades forward read, {since} to {last} ({graded:,} graded props)', '', '| Group | Window | Before the window (10-22 to 11-29) | Verdict |', '|---|---|---|---|']
    for lab in GROUPS:
        L.append(f"| {lab} | {B.fmt(out['window'][lab])} | {B.fmt(out['before_window'][lab])} | {out['verdict'].get(lab, '')} |")
    open(os.path.join(HERE, '..', 'docs', 'signals-grades-forward-read-results.md'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()

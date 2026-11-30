#!/usr/bin/env python3
"""Checks the overnight-drop fix (docs/minutes-silent-drops.md): Day.seed_from_previous writes a null for a row that left the pool overnight, and
ledger.silent_drops finds the same case in day folders written before SEED_FROM.   python3 nba/scripts/check_silent_drops.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snapshot as SN
import ledger as L

ok = True


def check(name, cond):
    global ok
    ok &= bool(cond)
    print(('PASS ' if cond else 'FAIL ') + name)


with tempfile.TemporaryDirectory() as root:
    d1 = SN.Day(root, '2026-11-01')
    d1.record('minutes', 1000, {'g|A': [1], 'g|B': [2], 'g|C': [3]}, {k: {'tip': 9999, 'game': 'g', 'player': k} for k in ('g|A', 'g|B', 'g|C')})
    d2 = SN.Day(root, '2026-11-02')
    check('seeds yesterday final state on a new day', d2.seed_from_previous('minutes') == 3)
    d2.record('minutes', 2000, {'g|A': [1], 'g|C': [4]}, {})
    rows = [json.loads(x) for x in open(os.path.join(root, 'snapshots', '2026-11-02', 'minutes.jsonl'))]
    check('the row that left overnight gets a null', {'t': 2000, 'k': 'g|B', 'v': None} in rows)
    check('an unchanged row is not re-logged', all(r['k'] != 'g|A' for r in rows))
    check('a changed row is logged', {'t': 2000, 'k': 'g|C', 'v': [4]} in rows)
    d3 = SN.Day(root, '2026-11-02')
    check('no second seed on the same day', d3.seed_from_previous('minutes') == 0)
    check('the first ever day seeds nothing', SN.Day(root, '2026-10-01').seed_from_previous('minutes') == 0)

# reader side, folders written the old way: day 2's first poll is a full dump without B and no null was written
with tempfile.TemporaryDirectory() as root:
    for day, recs in (('2026-11-01', [(1000, 'g|A', [1]), (1000, 'g|B', [2])]), ('2026-11-02', [(2000, 'g|A', [1])])):
        os.makedirs(os.path.join(root, 'snapshots', day))
        open(os.path.join(root, 'snapshots', day, 'minutes.jsonl'), 'w').write(''.join(json.dumps({'t': t, 'k': k, 'v': v}) + '\n' for t, k, v in recs))
    Lk = {'g|A': {'meta': {'tip': 5000}, 'series': [(1000, [1]), (2000, [1])]}, 'g|B': {'meta': {'tip': 5000}, 'series': [(1000, [2])]}}
    check('silent_drops finds only the row missing from the next first poll', L.silent_drops(root, 'minutes', Lk, '2026-11-01') == {'g|B'})
    Lk['g|B']['meta']['tip'] = 1500
    check('a row whose game tipped before the next day is not flagged', L.silent_drops(root, 'minutes', Lk, '2026-11-01') == set())
print('ALL PASS' if ok else 'FAILED')
sys.exit(0 if ok else 1)

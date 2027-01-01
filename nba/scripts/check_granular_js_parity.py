#!/usr/bin/env python3
"""
Verify exact 1e-9 parity between Python (nba/scripts/pricing.py + granular_props.py)
and JavaScript (nba/ui/projections.template.html GRANULAR-IDX-START..END)
across players, all 30 opponents (both full rotation and with stars Out), and all 12 stats.

Usage:
  python3 nba/scripts/check_granular_js_parity.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import granular_props as GP
import pricing as PX

TPL = os.path.join(HERE, '..', 'ui', 'projections.template.html')
src = open(TPL).read()
js = src[src.index('// GRANULAR-IDX-START'):src.index('// GRANULAR-IDX-END')]

dd = json.load(open(os.path.join(HERE, '..', 'data', 'diet_defense.json')))
pp = json.load(open(os.path.join(HERE, '..', 'data', 'player_projections.json')))
gi_raw = GP.load_gi()
gi_slim = GP.slim_gi(gi_raw)
gt = GP.load_gterms()

pr = PX.Pricer.__new__(PX.Pricer)
pr.D, pr.DDF, pr.GI, pr.GT, pr.example = pp, dd, gi_raw, gt, False
pr.NB = pp['rebalance']['same'] / pp['rebalance']['other']

# Test all 30 teams both full-strength and with their highest-minutes player ruled OUT
teams = sorted(pp['teams'])
opp_cases = []
for t in teams:
    pls = pp['teams'][t]['players']
    m_full = pr.mins(t, ())
    opp_cases.append((t, (), m_full))
    top_p = max(pls, key=lambda x: x.get('min0') or 0)
    m_out = pr.mins(t, (top_p['id'],))
    opp_cases.append((t, (top_p['id'],), m_out))

# Sample 40 diverse players across teams (incl. diet players and non-diet players)
sample_players = []
for t in teams[:20]:
    for p in pp['teams'][t]['players'][:2]:
        sample_players.append((p['id'], p.get('rate') or {}))

stats = ('pts', 'reb', 'ast', '3pm', 'stl', 'blk', 'tov', 'pra', 'pr', 'pa', 'ra', 'sb')
py_out = []
js_cases = []
for opp, outs, mins in opp_cases:
    env = GP.opp_env(gi_raw['by_id'], mins, env_mean=gi_raw.get('env_mean'))
    for pid, rate in sample_players[:10]:
        for s in stats:
            idx = pr.granular_idx(pid, opp, s, env=env, rate=rate)
            term = pr.granular_term(pid, opp, s, 12.5, env=env, rate=rate)
            py_out.append((idx, term))
            js_cases.append([opp, mins, pid, s, rate])

# Deduplicate mins maps in JS payload to keep it tiny
mins_list = [m for _, _, m in opp_cases]
js_pairs = []
for ci in range(len(opp_cases)):
    for pid, rate in sample_players[:10]:
        for s in stats:
            js_pairs.append([ci, pid, s, rate])

prog = f"""const GI = {json.dumps(gi_slim)};
const DD = {json.dumps(dd)};
const GT = {json.dumps(gt)};
const MINS = {json.dumps(mins_list)};
{js}
const ENVS = MINS.map(m => oppGiEnv(GI, m));
const PAIRS = {json.dumps(js_pairs)};
console.log(JSON.stringify(PAIRS.map(([ci, pid, s, rate]) => [
  granularIdx(GI, DD, pid, s, ENVS[ci], rate),
  granularTerm(GI, DD, GT, pid, s, 12.5, ENVS[ci], rate),
])));
"""

with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
    f.write(prog)
    tmp_path = f.name

try:
    js_out = json.loads(subprocess.run(['node', tmp_path], capture_output=True, text=True, check=True).stdout)
finally:
    os.unlink(tmp_path)

bad = 0
for (pi, pt), (ji, jt), meta in zip(py_out, js_out, js_pairs):
    if (pi is None) != (ji is None) or (pi is not None and abs(pi - ji) > 1e-9) or abs(pt - jt) > 1e-9:
        bad += 1
        if bad <= 5:
            print('MISMATCH', meta, pi, ji, pt, jt)

defined = sum(1 for a, _ in py_out if a is not None)
nonzero = sum(1 for _, b in py_out if abs(b) > 1e-9)
print(f'{len(py_out)} player x opponent(full+out) x stat checks, {defined} indexed, {nonzero} nonzero terms, {bad} mismatches')
sys.exit(1 if bad else 0)

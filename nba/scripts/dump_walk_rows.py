#!/usr/bin/env python3
"""Per player-game projections of the prop model walk under one minutes override (PROP_V2_PM_OVERRIDE), with the live stacker (frozen) and one refit on 2024-25.
  PROP_V2_PM_OVERRIDE=cap_pm.json nba/.venv/bin/python nba/scripts/dump_walk_rows.py OUT.json
Output rows [gid, aid, season, minutes, {stat: [actual, projection frozen, projection refit]}] for the four main stats, both seasons (2024-25 is the fit season)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_prop_model_v2 as V2, build_prop_model_v3_full as F
HERE = os.path.dirname(os.path.abspath(__file__))
I = F.inputs()
recs = F.walk_v2(I)
live = json.load(open(os.path.join(HERE, '..', 'data', 'prop_model_v2.json')))['stacker']
refit = V2.fit_stacker([r for r in recs if r['season'] == V2.FIT])
out = []
for r in recs:
    row = {}
    for m in ('pts', 'reb', 'ast', '3pm'):
        row[m] = [r['y'][m], V2.mu2(r, live)[m], V2.mu2(r, refit)[m]]
    out.append([int(r['gid']), r['aid'], r['season'], r['pm'], row])
json.dump(out, open(sys.argv[1], 'w'), separators=(',', ':'))
print('rows', len(out))

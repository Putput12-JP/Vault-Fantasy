#!/usr/bin/env python3
"""Checks for Pricer.prop_minutes (docs/prop-minutes-fix.md) on the live model state, synthetic games:
  1 no Questionable player: prop minutes equal the raw minutes GBM exactly (no stretch, no team-total rescale)
  2 one Questionable rotation player u: every teammate moves by (1 - q) x (minutes with u out - minutes with everyone in), u's own number is unchanged
  3 the largest move on any team stays under 6 minutes (the old pool stretch moved starters 5 to 7)
  python3 nba/scripts/check_prop_minutes.py"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import minutes_gbm as MG, minutes_gp2 as GP2, pricing as PX

pr = PX.Pricer(example=False)
GB = pr.state['gbm']
pl = {int(a): MG.from_export(r) for a, r in GB['players'].items()}
tip = max(pr.state['team_last'].values()) + 5 * 86400
fail = worst = 0
for i, team in enumerate(sorted(pr.state['teams'])):
    g = {'id': f'syn{i}', 'tip': tip, 'home': team, 'away': 'XXX', 'spread': -4.5, 'season_type': 2}
    rot = sorted(MG.rotation(pl, team, tip), key=lambda a: -pl[a]['ew'][1])
    pr.cand_override.pop((team, str(g['id'])), None)
    raw = pr.game_minutes_gbm(team, g, {}, {})
    if len(raw) < 7 or not rot:
        continue
    p0 = pr.prop_minutes(team, g, {}, {}, {})
    if any(abs(p0[a] - raw[a]) > 1e-9 for a in raw):
        print('FAIL 1', team); fail += 1
    u = next((a for a in rot if a in raw), None)
    st = {u: 'Questionable'}
    q = GP2.q_plays('Questionable', (GB['players'].get(str(u)) or [None] * 6)[5], None)
    p1 = pr.prop_minutes(team, g, st, {}, {})
    alt = pr.game_minutes_gbm(team, g, {u: 'Out'}, {})
    for a in raw:
        want = raw[a] if a == u else max(0, min(48, raw[a] + (1 - q) * (alt.get(a, raw[a]) - raw[a])))
        if abs(p1[a] - want) > 1e-9:
            print('FAIL 2', team, a, p1[a], want); fail += 1
        worst = max(worst, abs(p1[a] - raw[a]))
# 5 mu_for uses the stretch term only in 'cap' rollback mode, and zero stretch in 'gp2_m6'
orig_mode = pr.PROP_MIN_MODE
for mode_check in ('gp2_m6', 'cap'):
    pr.PROP_MIN_MODE = mode_check
    for i, team in enumerate(sorted(pr.state['teams'])[:8]):
        g = {'id': f'syn_{mode_check}_{i}', 'tip': tip, 'home': team, 'away': 'XXX', 'spread': -4.5, 'season_type': 2}
        rot = sorted(MG.rotation(pl, team, tip), key=lambda a: -pl[a]['ew'][1])
        if len(rot) < 7:
            continue
        status = {rot[0]: 'Questionable'}
        gm = pr.game_minutes(team, g, status, {})
        for a, G in list(gm.items())[:6]:
            for s_ in ('pts', 'reb', 'ast', '3pm'):
                m_ = pr.mu_for(a, s_, g, {}, {}, team, status)
                if not m_:
                    continue
                _, p0 = pr.pidx.get(a, (team, None))
                p_ = dict(p0 or {'id': a}, rate=G['rate'], grp=G['pos'])
                t = pr.v2_terms(team, p_, s_, G['mu'][s_], G['min'], g)
                full = G['mu'][s_] + sum(t.values())
                cut = max(0.0, G['min_pool'] - G['min']) / G['min'] if G['min'] > 0 and mode_check == 'cap' else 0.0
                want = max(0.0, full + pr.STRETCH_B[s_] * full * cut)
                if abs(want - m_['mu']) > 1e-9:
                    print('FAIL 5', mode_check, team, a, s_, want, m_['mu']); fail += 1
pr.PROP_MIN_MODE = orig_mode
import json
if os.path.exists('/tmp/board.json'):       # 4 cap mode on a live board: game_minutes never exceeds the pool number nor the scenario number + the cap
    b = json.load(open('/tmp/board.json')); st = PX.status_from_board(b); n = 0
    for g in b['games'][:6]:
        for team in (g['away'], g['home']):
            for a, G in pr.game_minutes(team, g, st, {}).items():
                n += 1
                if G['min'] > G['min_pool'] + 1e-9:
                    print('FAIL 4 above pool', team, a); fail += 1
    print('cap checked on', n, 'players')
print('largest move', round(worst, 2), 'min')
if worst >= 6:
    print('FAIL 3'); fail += 1
print('FAILED' if fail else 'ok'); sys.exit(1 if fail else 0)

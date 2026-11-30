#!/usr/bin/env python3
"""
Minutes GP2, phases 0 and 1. Rule: docs/minutes-gp2.md (committed before this file ran). Nothing here changes pricing.

  python3 nba/scripts/test_minutes_gp2.py     needs lightgbm; reads /tmp/rotation_pool.json (built by test_rotation_minutes.py)

G  bake-off LightGBM (Out = rotation player not in the pool), fit 2023-2025
GO same model trained with oracle absences (how the shipped data/minutes_gbm.json was built), scored with serve-time Out
GS G plus start_tonight / starters_known from the confirmed lineup (missing before 2024-25)
GB G plus an out-of-fold bias correction (band x |margin|), fit on training seasons only
Each also in GP form (conditional x C3 P(plays), pool rescaled to T).
"""
import csv, json, math, os, statistics as st, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nba_common as C
import build_minutes_model as MM
import build_minutes_spread as SP
import minutes_gbm as MG
import rotation_minutes as RM
import test_rotation_minutes as TR
import test_minutes_bakeoff as BO
from build_starters import feed_key

CACHE = BO.CACHE
SEASONS, TRAIN, TEST = BO.SEASONS, BO.TRAIN, BO.TEST
OUT_JSON = os.path.join(HERE, '..', 'data', 'minutes_gp2.json')
OUT_MD = os.path.join(HERE, '..', 'docs', 'minutes-gp2-results.md')
LINEUPS = os.path.join(C.RAW, 'tables', 'lineups.csv')
STATS = ['pts', 'reb', 'ast', '3pm']
CANDS = ['G', 'GO', 'GS', 'GB']
XCOLS = MG.COLS + ['start_tonight', 'starters_known']


def lineup_index(box):
    """{(YYYYMMDD, team): set(athlete_id of the five starters)}; the key exists only when the feed has the team-game."""
    idx = C.player_index(box)
    out = defaultdict(set)
    for r in csv.DictReader(open(LINEUPS)):
        if r['slot']:
            a = idx.get((r['team'], feed_key(r['player'])))
            out[(r['day'], r['team'])]
            if a:
                out[(r['day'], r['team'])].add(a)
    return {k: v for k, v in out.items() if len(v) == 5}


def walk_features(pool):
    """Sets, for every pool row, gx (serve-time Out), gxo (oracle Out) and the two lineup features, from state before the game."""
    box = C.player_games(SEASONS)
    lu = lineup_index(box)
    by = defaultdict(list)
    for r in pool:
        by[(r['gid'], r['team'])].append(r)
    pl, tips = {}, defaultdict(list)
    for g in C.games(SEASONS):
        recs = box.get(g['game_id'], [])
        if not recs:
            continue
        tip = g['tip'].timestamp()
        day = g['tip_et'].strftime('%Y%m%d')
        played = {r['athlete_id'] for r in recs if r['played']}
        for team, home in ((g['home'], 1), (g['away'], 0)):
            rows = by.get((g['game_id'], team))
            if not rows:
                continue
            ids = {r['aid'] for r in rows}
            rot = MG.rotation(pl, team, tip)
            out_s = {a for a in rot if a not in ids}
            out_o = {a for a in rot if a not in played}
            ctx = MG.team_context(tips[team], tip)
            five = lu.get((day, team))
            for r in rows:
                p = pl.get(r['aid'])
                if not p:
                    r['gx'] = r['gxo'] = None
                    r['gn'] = 0
                    continue
                s, k = (1.0 if (five and r['aid'] in five) else 0.0), (1.0 if five else float('nan'))
                if not five:
                    s = float('nan')
                r['gx'] = MG.features(p, r['aid'], rot, out_s, tip, ctx, home, r['e'], p['pos']) + [s, k]
                r['gxo'] = MG.features(p, r['aid'], rot, out_o, tip, ctx, home, r['e'], p['pos']) + [s, k]
                r['gn'] = p['n']
                r['start'] = None if not five else (r['aid'] in five)
        for r in recs:
            if not r['played']:
                continue
            p = pl.get(r['athlete_id'])
            if p is None:
                pl[r['athlete_id']] = MG.new_player(r['minutes'], r['starter'], r['team'], tip, MM.group(r['pos']))
            else:
                MG.update_player(p, r['minutes'], r['starter'], r['team'], tip, MM.group(r['pos']))
        for t in (g['home'], g['away']):
            tips[t].append(tip)
            del tips[t][:-12]


def fit_all(pool):
    import lightgbm as lgb
    import numpy as np
    base = XCOLS[:len(MG.COLS)]
    ok = lambda r: r['gx'] is not None and r['gn'] >= 5 and r['played'] and r['min'] > 0
    tr = [r for r in pool if r['season'] in TRAIN and ok(r)]
    te = [r for r in pool if r['season'] == TEST]
    tes = [r for r in te if r['gx'] is not None]
    mk = lambda: lgb.LGBMRegressor(**SP.MEAN_KW)
    y = [r['min'] for r in tr]
    nb = len(base)
    g = mk().fit([r['gx'][:nb] for r in tr], y)
    go = mk().fit([r['gxo'][:nb] for r in tr], y)
    gs = mk().fit([r['gx'] for r in tr], y)
    pg = g.predict([r['gx'][:nb] for r in tes])
    pgo = go.predict([r['gx'][:nb] for r in tes])           # serve-time Out features, oracle-trained model
    pgs = gs.predict([r['gx'] for r in tes])
    # out-of-fold bias correction: G fit on 2023-24, residuals on 2025, mean residual by (predicted band, |margin| >= 8)
    a = [r for r in tr if r['season'] < max(TRAIN)]
    b = [r for r in tr if r['season'] == max(TRAIN)]
    gg = mk().fit([r['gx'][:nb] for r in a], [r['min'] for r in a])
    res = defaultdict(list)
    band = lambda v, e: (min(5, int(v // 8)), abs(e or 0) >= 8)
    for r, v in zip(b, gg.predict([r['gx'][:nb] for r in b])):
        res[band(v, r['e'])].append(r['min'] - v)
    corr = {k: st.mean(v) for k, v in res.items() if len(v) >= 200}
    for r, v1, v2, v3 in zip(tes, pg, pgo, pgs):
        cl = lambda v: max(0.0, min(48.0, float(v)))
        r['G'], r['GO'], r['GS'] = cl(v1), cl(v2), cl(v3)
        r['GB'] = cl(v1 + corr.get(band(v1, r['e']), 0.0))
    for r in te:
        for k in CANDS:
            r.setdefault(k, r['pm'])
    return len(tr), len(tes), len(te), {f'{k[0]}_{int(k[1])}': round(float(v), 3) for k, v in corr.items()}


def gp_form(te, model):
    groups = defaultdict(list)
    for r in te:
        groups[(r['gid'], r['team'])].append(r)
    for rs in groups.values():
        res = RM.score_pool(model, rs)
        for r, s in zip(rs, res):
            r['p'] = s['p_plays']
        for k in CANDS:
            for r, v in zip(rs, RM.rescale(list(zip([r['p'] for r in rs], [r[k] for r in rs])), model['T'])):
                r['P' + k] = v
    return groups


def main():
    pool = json.load(open(CACHE))
    recs = pool['recs']
    pool = TR.add_history(pool['pool'])
    walk_features(pool)
    ntr, nok, nte, corr = fit_all(pool)
    model = json.load(open(os.path.join(HERE, '..', 'data', 'rotation_minutes_model.json')))
    te = [r for r in pool if r['season'] == TEST]
    groups = gp_form(te, model)
    pl = [r for r in te if r['played'] and r['min'] > 0 and r['gx'] is not None]
    res = {'fit_rows': ntr, 'test_scored': nok, 'test_rows': nte, 'test_played': len(pl), 'bias_correction': corr,
           'lineup_coverage': round(sum(1 for r in pl if r.get('start') is not None) / len(pl), 4)}

    m = {}
    for k in CANDS:
        e = [r[k] - r['min'] for r in pl]
        m[k] = {'mae': round(st.mean(abs(x) for x in e), 4), 'bias': round(st.mean(e), 3), 'miss8': round(sum(abs(x) >= 8 for x in e) / len(e), 4)}
        if k != 'G':
            d, t, n = BO.cluster_t(pl, lambda r: abs(r['G'] - r['min']) - abs(r[k] - r['min']))
            m[k].update(gain_vs_G=round(d, 4), t=round(t, 2), games=n)
    res['played'] = m

    b = {}
    for name, f in (('size_le_12', lambda z: z <= 12), ('size_13_14', lambda z: 13 <= z <= 14), ('size_ge_15', lambda z: z >= 15)):
        sel = [r for r in pl if r['rank'] <= 8 and f(r['size'])]
        b[name] = {'n': len(sel), **{k: round(st.mean(r[k] - r['min'] for r in sel), 3) for k in CANDS}}
    res['top8_bias'] = b

    rmap = {(r['gid'], r['aid']): r for r in pl}
    pr = {s: {k: [] for k in ['A'] + CANDS} for s in STATS}
    for x in recs:
        r = rmap.get((x['gid'], x['aid']))
        if not r or r['pm'] <= 0:
            continue
        r['A'] = r['pm']
        for s in STATS:
            for k in ['A'] + CANDS:
                pr[s][k].append(abs(x['mu'][s] * r[k] / r['pm'] - x['y'][s]))
    res['props_mae'] = {s: {'n': len(pr[s]['G']), **{k: round(st.mean(pr[s][k]), 4) for k in ['A'] + CANDS}} for s in STATS}

    act = lambda r: r['min'] if r['played'] else 0.0
    res['expected_mae_gp_form'] = {k: round(st.mean(abs(r['p'] * r['P' + k] - act(r)) for r in te), 4) for k in CANDS}
    res['gp_form_played_mae'] = {k: round(st.mean(abs(r['P' + k] - r['min']) for r in pl), 4) for k in CANDS}

    cuts = {'first_game_back (gap>=3)': lambda r: r['gap'] >= 3, 'starter_flip': lambda r: r.get('start') is not None and (r['st'] >= 0.5) != bool(r['start']),
            '2plus_rotation_out': lambda r: r['nout'] >= 2, 'back_to_back': lambda r: r['b2b'] == 1.0, 'blowout_fm15': lambda r: r['fm'] >= 15}
    res['cuts'] = {}
    for cn, f in cuts.items():
        sel = [r for r in pl if f(r)]
        res['cuts'][cn] = {'n': len(sel)}
        for k in CANDS:
            d, t, _ = BO.cluster_t(sel, lambda r: abs(r['G'] - r['min']) - abs(r[k] - r['min'])) if k != 'G' and len(sel) > 30 else (0.0, 0.0, 0)
            res['cuts'][cn][k] = {'mae': round(st.mean(abs(r[k] - r['min']) for r in sel), 3), 't_vs_G': round(t, 2)}

    rule = {}
    for k in ('GS', 'GB'):
        x = m[k]
        r1 = x['gain_vs_G'] >= 0.05 and x['t'] >= 3
        r2 = all(v['n'] < 500 or abs(v[k]) <= abs(v['G']) or abs(v[k]) <= 0.5 for v in b.values())   # amended 2026-11-30: bake-off tolerance (docs/minutes-gp2.md)
        r3 = all(res['props_mae'][s][k] <= res['props_mae'][s]['G'] for s in STATS)
        r4 = all(not (c[k]['t_vs_G'] <= -2.5) for c in res['cuts'].values())
        r5 = res['expected_mae_gp_form'][k] <= res['expected_mae_gp_form']['G']
        rule[k] = {'1_played_gain': r1, '2_top8_bias': r2, '3_props': r3, '4_cuts': r4, '5_expected': r5, 'REGISTER': bool(r1 and r2 and r3 and r4 and r5)}
    res['rule'] = rule
    json.dump(res, open(OUT_JSON, 'w'), indent=1)
    write_md(res)
    print(json.dumps(res, indent=1))


def write_md(res):
    m = res['played']
    L = ['# Minutes GP2 phases 0 and 1: results, 2025-26 (rule: [minutes-gp2.md](minutes-gp2.md))', '',
         f"Fit rows {res['fit_rows']:,} (2023-2025); {res['test_played']:,} player-games who played in the test pool; confirmed lineup present for {res['lineup_coverage'] * 100:.1f}% of them. `data/minutes_gp2.json` holds every number.", '',
         '## 1. Players who played, conditional minutes', '', '| Model | MAE | Bias | Misses 8+ | MAE gain vs G | t |', '|---|---|---|---|---|---|']
    for k in CANDS:
        x = m[k]
        L.append(f"| {k} | {x['mae']} | {x['bias']:+} | {x['miss8'] * 100:.1f}% | " + (f"{x['gain_vs_G']:+} | {x['t']} |" if 'gain_vs_G' in x else '| |'))
    L += ['', 'GO is the shipped-style (oracle-trained) model scored with serve-time Out: the gap to G is the cost of the train/serve skew.', '',
          '## 2. Top 8 bias by pool size', '', '| Pool | n | ' + ' | '.join(CANDS) + ' |', '|---|---|' + '---|' * len(CANDS)]
    for n, x in res['top8_bias'].items():
        L.append(f"| {n} | {x['n']} | " + ' | '.join(f"{x[k]:+}" for k in CANDS) + ' |')
    L += ['', '## 3. Props proxy (MAE)', '', '| Stat | n | v2 | ' + ' | '.join(CANDS) + ' |', '|---|---|---|' + '---|' * len(CANDS)]
    for s, x in res['props_mae'].items():
        L.append(f"| {s} | {x['n']} | {x['A']} | " + ' | '.join(str(x[k]) for k in CANDS) + ' |')
    L += ['', '## 4. Cuts (MAE; t is paired against G, positive = better)', '', '| Cut | n | ' + ' | '.join(CANDS) + ' |', '|---|---|' + '---|' * len(CANDS)]
    for c, x in res['cuts'].items():
        L.append(f"| {c} | {x['n']} | " + ' | '.join(f"{x[k]['mae']} ({x[k]['t_vs_G']:+})" if k != 'G' else str(x[k]['mae']) for k in CANDS) + ' |')
    L += ['', '## 5. GP form (conditional x C3 P(plays), rescaled to T)', '', '| | ' + ' | '.join(CANDS) + ' |', '|---|' + '---|' * len(CANDS),
          '| Expected-minutes MAE (DNP = 0) | ' + ' | '.join(str(res['expected_mae_gp_form'][k]) for k in CANDS) + ' |',
          '| Played-only MAE | ' + ' | '.join(str(res['gp_form_played_mae'][k]) for k in CANDS) + ' |', '',
          f"Bias correction table (band_bigmargin: mean residual): {res['bias_correction']}", '', '## Rule', '']
    for k, v in res['rule'].items():
        L.append(f"- {k}: " + ', '.join(f"{a} {'PASS' if b else 'FAIL'}" for a, b in v.items() if a != 'REGISTER') + f" -> **{'REGISTER AS SHADOW' if v['REGISTER'] else 'DO NOT REGISTER'}**")
    open(OUT_MD, 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()

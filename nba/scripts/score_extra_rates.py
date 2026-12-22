#!/usr/bin/env python3
"""
Frozen or refreshed? Scores the extra markets' per-minute rates (steals, blocks, turnovers, shots, free throws, rebounds split,
fouls) on this season's games, two ways, before anything is wired:

  frozen     prop_model_extra.json as built before opening night (what the page used all season)
  refreshed  the same recurrence (build_prop_model_extra.final_rates) carried through every game BEFORE the one being scored

Same minutes, same variance fits, same rows for both, so only the rate differs. Minutes are, in turn:
  proj    the pregame minutes the recorder logged for that player and game (nba-data xstats/, last row before tip)
  actual  the minutes he played, which isolates the rate and reaches back to opening night

RULE, fixed before the first run. Score = log score of the actual count under the page's own distribution (nb_sf with the stored
variance), which needs no line; error = absolute error. The night is the unit, t = mean / standard error of the nightly sums over
projected-minutes rows. GO when the log score summed over the 11 base markets is no worse (t > -1.65), and no single market
is worse on its own at t <= -2.5 (12 looks). Rookies with no frozen rate have nothing to compare, so they are scored against the plain
position average instead and reported apart; they do not enter the rule.

  python3 nba/scripts/score_extra_rates.py <nba-data folder> [--seasons=2024,2025,2026,2027]
Writes nba/data/extra_rates_test.json and prints the tables.
"""
import datetime as dt, glob, json, math, os, statistics, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_common as C
import build_minutes_model as MM
import build_prop_model_extra as X
P = X.P
OUT = os.path.join(C.HERE, '..', 'data', 'extra_rates_test.json')


def log_score(mkt, mu, y, V):
    """log P(Y = y) under the page's distribution, floored so one freak line cannot decide the test."""
    v0, v1, v2 = V[mkt]
    var, y = max(0.25, v0 + v1 * mu + v2 * mu * mu), int(y)
    p = P.nb_sf(y - 1, mu, var) - P.nb_sf(y, mu, var) if y > 0 else 1 - P.nb_sf(0, mu, var)
    return math.log(max(1e-4, p))


def night_t(by_night):
    v = list(by_night.values())
    return statistics.mean(v) / (statistics.stdev(v) / math.sqrt(len(v))) if len(v) > 2 and statistics.stdev(v) > 0 else 0.0


def compare(rows, minutes, base, V):
    """base: 'frozen' or 'prior'. Paired difference refreshed minus base, per market and pooled."""
    out, pooled, pooled_ae = {}, defaultdict(float), defaultdict(float)
    for m in P.MARKETS:
        parts = P.COMBO.get(m, [m])
        n, ls, ae = 0, defaultdict(float), defaultdict(float)
        tot = defaultdict(float)
        for r in rows:
            mn = r[minutes]
            if mn is None or not mn > 0 or r[base] is None:
                continue
            y = sum(r['y'][s] for s in parts)
            a, b = mn * sum(r[base][s] for s in parts), mn * sum(r['new'][s] for s in parts)
            la, lb = log_score(m, a, y, V), log_score(m, b, y, V)
            n += 1
            ls[r['night']] += lb - la
            ae[r['night']] += abs(a - y) - abs(b - y)
            for k, v in (('ls0', la), ('ls1', lb), ('ae0', abs(a - y)), ('ae1', abs(b - y)), ('b0', a - y), ('b1', b - y)):
                tot[k] += v
        if not n:
            continue
        f = lambda k: round(tot[k] / n, 4)
        out[m] = {'n': n, 'mae_old': f('ae0'), 'mae_new': f('ae1'), 'mae_t': round(night_t(ae), 2), 'bias_old': f('b0'), 'bias_new': f('b1'),
                  'log_old': f('ls0'), 'log_new': f('ls1'), 'log_t': round(night_t(ls), 2)}
        if m in P.BASE:
            for k, v in ls.items():
                pooled[k] += v
            for k, v in ae.items():
                pooled_ae[k] += v
    return {'markets': out, 'nights': len(pooled), 'pooled_log_t': round(night_t(pooled), 2),
            'nights_better': sum(v > 0 for v in pooled.values())}


def main(argv):
    root = next(a for a in argv if not a.startswith('--'))
    seasons = next(([int(s) for s in a.split('=')[1].split(',')] for a in argv if a.startswith('--seasons=')), [2024, 2025, 2026, 2027])
    st = json.load(open(X.OUT_JSON))
    V, frozen = st['variance'], st['rates']
    mins = {}
    for f in glob.glob(os.path.join(root, 'xstats', '*.json')):
        d = json.load(open(f))
        for r in d['rows']:
            mins[(d['day'], r[0])] = r[4]
    box, cur, rows = C.player_games(seasons), seasons[-1], []

    def before(g, rt, prior):
        if g['season'] != cur:
            return
        night = g['tip_et'].strftime('%Y-%m-%d')
        for r in box.get(g['game_id'], []):
            p = rt.get(r['athlete_id'])
            if not r['played'] or p is None:
                continue
            pp = prior[MM.group(r['pos'])]
            old = frozen.get(str(r['athlete_id']))
            rows.append({'night': night, 'aid': r['athlete_id'], 'name': r['name'], 'gn': p['n'], 'proj': mins.get((night, r['athlete_id'])), 'actual': r['minutes'],
                         'frozen': old, 'prior': None if old else {s: v[0] / max(1.0, v[1]) for s, v in pp.items()},
                         'new': dict(p['rate']), 'y': {s: P.sv(r, c) for s, c in P.BASE.items()}})
    X.final_rates(box, seasons, before)
    res = {'generated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'frozen_built': st['generated'], 'seasons': seasons,
           'games_from': min(r['night'] for r in rows), 'through': max(r['night'] for r in rows), 'rows': len(rows),
           'proj': compare(rows, 'proj', 'frozen', V), 'actual': compare(rows, 'actual', 'frozen', V),
           'rookies_proj': compare(rows, 'proj', 'prior', V), 'rookies_actual': compare(rows, 'actual', 'prior', V)}
    t = res['proj']
    res['verdict'] = 'GO' if t['pooled_log_t'] > -1.65 and all(m['log_t'] > -2.5 for m in t['markets'].values()) else 'NO-GO'
    json.dump(res, open(OUT, 'w'), indent=1)
    for k in ('proj', 'actual', 'rookies_proj', 'rookies_actual'):
        d = res[k]
        print(f"\n{k}: {d['nights']} nights, refreshed better on {d['nights_better']}, pooled log-score t {d['pooled_log_t']}")
        print('mkt        n   MAE old    new     t   bias old    new   log old     new     t')
        for m, x in d['markets'].items():
            print(f"{m:5s}{x['n']:7,}  {x['mae_old']:8.4f}{x['mae_new']:8.4f}{x['mae_t']:6.2f}  {x['bias_old']:8.3f}{x['bias_new']:8.3f}  {x['log_old']:8.4f}{x['log_new']:8.4f}{x['log_t']:6.2f}")
    print('\nverdict', res['verdict'], res['games_from'], 'to', res['through'], f"{len(rows):,} player-games")


if __name__ == '__main__':
    main(sys.argv[1:])

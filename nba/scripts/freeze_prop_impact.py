#!/usr/bin/env python3
"""
Freeze the granular impact index of every settled prop, as it stood at that night's lock: data/prop_impact_pit.json.

Why: the impact ratings are refit every morning on every game played so far. Reading them for a past night grades that night with ratings that
have already seen it. From 2027-01-01 the recorder logs the index with each prop (lean_record.py, field `gi`); this script supplies the nights
before that, once, from what was known then:

  ratings   build_granular_impact.fit_all on play-by-play dated before the night, with the production penalties and season weights
  rotation  player_projections.json and diet_defense.json from the last commit before the night's first lock (git history)
  outs      injury report (Out, Doubtful) and NBA.com lineups (Inactive) at each game's lock (snapshots on the nba-data branch)

A night already in the file is never recomputed (--force to rebuild all of them, for a change to the index itself).

  python3 nba/scripts/fetch_hoopr.py --only-pbp 2024 2025 2026 2027
  VAULT_NBA_DATA=<nba-data checkout> nba/.venv/bin/python nba/scripts/freeze_prop_impact.py [--workers 4] [--force]

Writes {"about", "days": {day: {pid: {stat: index}}}}. Needs the full git history, so it runs by hand, not in the daily job.
"""
import argparse, datetime as dt, json, os, subprocess, sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault('VECLIB_MAXIMUM_THREADS', '2')
os.environ.setdefault('OMP_NUM_THREADS', '2')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_prop_signals as S
import granular_props as GP
import nba_common as NC

OUT = os.path.join(S.DATA, 'prop_impact_pit.json')
SEASONS, DECAY = (2024, 2025, 2026, 2027), 0.75
PROJ, DIET = 'nba/data/player_projections.json', 'nba/data/diet_defense.json'
_REC, _META = [], {}


def revisions(path):
    """[(commit time, sha)] of one file on origin/main, oldest first."""
    rows = [l.split() for l in S.git('log', 'origin/main', '--since=2026-10-10', '--format=%H %cI', '--', path).splitlines() if l]
    return sorted((dt.datetime.fromisoformat(t.replace('Z', '+00:00')).timestamp(), h) for h, t in rows)


def as_of(revs, path, cut):
    ok = [h for t, h in revs if t <= cut]
    return json.loads(S.git('show', f'{ok[-1]}:{path}')) if ok else None


def _load():
    import build_granular_impact as GI
    for s in SEASONS:
        d = GI.parse_season(s)
        _REC.extend(d['records'])
        _META.update(d['pmeta'])


def ratings(day_s):
    """(day, {pid: row}, league base) fit on games dated strictly before day_s."""
    import build_granular_impact as GI
    rec = [r for r in _REC if r[1] < day_s]
    top = max(r[2] for r in rec)
    f = GI.fit_all(rec, _META, season_weights={s: DECAY ** (top - s) for s in SEASONS}, fixed_lams=GI.DEFAULT_CV_LAMS)
    return day_s, {str(r['id']): {'def': r['def'], 'off': r['off']} for r in f['rows']}, f['league_base']


def lock_outs(day_s, d, rosters):
    """{(gid, team): [pids out at the game's lock]}."""
    prev = (dt.date.fromisoformat(day_s) - dt.timedelta(days=1)).isoformat()
    inj, lu = defaultdict(list), defaultdict(list)
    for folder in (prev, day_s):
        for ln in S.snap_read(folder, 'injuries.jsonl').splitlines():
            e = json.loads(ln)
            date, team, name = e['k'].split('|')
            m, dd, y = date.split('/')
            if f'{y}-{int(m):02d}-{int(dd):02d}' == day_s:
                name = ' '.join(reversed(name.split(',', 1))) if ',' in name else name
                inj[(NC.TEAM_BY_NAME.get(team.replace(' ', '')), NC.name_key(name))].append((e['t'], e.get('v')))
        for ln in S.snap_read(folder, 'lineups.jsonl').splitlines():
            e = json.loads(ln)
            date, team, name = e['k'].split('|')
            if date == day_s:
                lu[(team, NC.name_key(name))].append((e['t'], e.get('v')))
    last = lambda ser, cut: next((v for t, v in sorted(ser, key=lambda z: z[0], reverse=True) if t <= cut), None)
    out = {}
    for gid, g in d['games'].items():
        if ' @ ' not in g[0]:
            continue
        cut = d['game_locks'].get(str(gid), g[1] - S.LOCK_MIN * 60)
        for team in g[0].split(' @ '):
            ids = {NC.name_key(p['name']): int(p['id']) for p in (rosters.get(team) or {}).get('players') or []}
            o = set()
            for (t, k), ser in inj.items():
                v = last(ser, cut) if t == team and k in ids else None
                if v and v[0] in GP.OUT_STATUS:
                    o.add(ids[k])
            for (t, k), ser in lu.items():
                v = last(ser, cut) if t == team and k in ids else None
                if v and v[2] == 'Inactive':
                    o.add(ids[k])
            out[(str(gid), team)] = sorted(o)
    return out


def night(day_s, d, by_id, lb, proj, diet):
    teams = proj['teams']
    players = {t: [(int(p['id']), p.get('min0') or 0.0, p.get('grp')) for p in T['players']] for t, T in teams.items()}
    rate = {int(p['id']): p.get('rate') for T in teams.values() for p in T['players']}
    nb = proj['rebalance']['same'] / proj['rebalance']['other']
    full = [e for e in (GP.opp_env(by_id, {p: m for p, m, _ in ro}) for ro in players.values()) if e]
    mean = {k: {f: sum(e[k][f] for e in full) / len(full) for f in full[0][k]} for k in ('def', 'off')}
    outs, env, res = lock_outs(day_s, d, teams), {}, defaultdict(dict)
    ix = {c: i for i, c in enumerate(d['cols'])}
    for r in d['rows']:
        gid, pid, stat, team = str(r[ix['game']]), r[ix['pid']], r[ix['stat']], r[ix['team']]
        a, h = (d['games'].get(gid, [''])[0].split(' @ ') + [None])[:2]
        opp = h if team == a else a if team == h else None
        if opp not in players or stat in res[str(pid)]:
            continue
        if (gid, opp) not in env:
            env[(gid, opp)] = GP.opp_env(by_id, GP.rotation_minutes(players[opp], outs.get((gid, opp), ()), nb), env_mean=mean)
        v = GP.granular_idx(stat, env[(gid, opp)], diet_p=diet.get(str(pid)), rate=rate.get(pid), lb=lb)
        if v is not None:
            res[str(pid)][stat] = round(v, 4)
    return {k: v for k, v in res.items() if v}


def main():
    ap = argparse.ArgumentParser(description='Freeze the lock-time impact index of settled nights.')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    doc = json.load(open(OUT)) if os.path.exists(OUT) and not args.force else {'days': {}}
    days = S.load_days()
    todo = [d for d in sorted(days) if d not in doc['days']]
    print(len(todo), 'nights to freeze', file=sys.stderr)
    pr, dr = revisions(PROJ), revisions(DIET)
    with ProcessPoolExecutor(max(1, args.workers), initializer=_load) as ex:
        for day_s, by_id, lb in ex.map(ratings, todo):
            cut = min(g[1] for g in days[day_s]['games'].values()) - S.LOCK_MIN * 60
            proj, diet = as_of(pr, PROJ, cut), as_of(dr, DIET, cut) or {}
            if proj:
                doc['days'][day_s] = night(day_s, days[day_s], by_id, lb, proj, diet.get('players') or {})
    doc = {'about': 'Impact index of each settled prop at its lock, from ratings fit on earlier games only (freeze_prop_impact.py). Never recomputed.',
           'days': dict(sorted(doc['days'].items()))}
    json.dump(doc, open(OUT + '.tmp', 'w'), separators=(',', ':'))
    os.replace(OUT + '.tmp', OUT)
    print('wrote', OUT, len(doc['days']), 'nights', os.path.getsize(OUT) // 1024, 'KB')


if __name__ == '__main__':
    main()

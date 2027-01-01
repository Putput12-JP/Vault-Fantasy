#!/usr/bin/env python3
"""
Data Health page data: is every feed alive, and what does the model stand on.

  recorder   the live snapshot recorder (snapshot.py on GitHub Actions): status.json and the last
             3 days of polls.jsonl, read straight from the origin/nba-data branch (no checkout needed)
  inputs     the fitted models and roster files in nba/data/, with when each was built and how
             often it should be rebuilt
  archive    the backfilled history in nba/raw/ (local only; gitignored)

The page embeds this as a snapshot. When the page is served from GitHub Pages it also fetches
status.json and polls live from the branch, so it is current without a rebuild.

  python3 nba/scripts/build_data_health.py
Writes nba/data/data_health.json and re-renders nba/projections.html.
"""
import datetime as dt, glob, json, os, subprocess, sys

sys.path.insert(0, os.path.dirname(__file__))
import render_app

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA = os.path.join(HERE, '..', 'data')
RAW = os.path.join(HERE, '..', 'raw')
BRANCH = 'origin/nba-data'
POLL_DAYS = 3

# what each file is, and after how many days it counts as stale
INPUTS = [
    ('depth_charts.json', 'Rosters and depth charts', 'fetch_depth_charts.py', 2),
    ('player_projections.json', 'Minutes Lab projections', 'build_player_projections.py', 2),
    ('gamelogs.json', 'Game logs (hit rates)', 'build_gamelogs.py', 2),
    ('model_state.json', 'Prop model v2 state (defense, pace, shooting)', 'build_model_state.py', 2),
    ('team_allowance.json', 'Team allowance for the matchup term (points, rebounds)', 'build_team_allowance.py', 2),
    ('granular_terms.json', 'Granular impact prop projection slopes and cuts', 'build_granular_terms.py', 45),
    ('prop_model_v2.json', 'Prop model v2 fit and backtest', 'build_prop_model_v2.py', 45),
    ('minutes_model.json', 'Minutes model', 'build_minutes_model.py', 21),
    ('usage_cascade.json', 'Usage cascade', 'build_usage_cascade.py', 21),
    ('prop_model.json', 'Prop model v1 (baseline)', 'build_prop_model.py', 45),
    ('game_model.json', 'Game model ratings', 'build_game_model.py', 7),
]


def git(*args):
    return subprocess.run(['git', '-C', ROOT, *args], capture_output=True, text=True).stdout


def recorder():
    subprocess.run(['git', '-C', ROOT, 'fetch', '-q', '--depth=1', '--filter=blob:none', 'origin', '+refs/heads/nba-data:refs/remotes/origin/nba-data'], check=False)
    try:
        status = json.loads(git('show', f'{BRANCH}:status.json') or 'null')
    except json.JSONDecodeError:
        status = None
    days = sorted(l.rsplit('/', 1)[-1] for l in git('ls-tree', '--name-only', f'{BRANCH}:snapshots').split() if l[:2] == '20')
    # the last POLL_DAYS days that HAVE polls: snapshots/ also holds folders for days that have not happened yet (a game's closing prices are written
    # under its tip day, up to 3 days ahead) and those have no polls.jsonl; reading "the last 3 folders" read only those once 3 of them existed
    polls, got = [], 0
    for d in reversed(days):
        text = git('show', f'{BRANCH}:snapshots/{d}/polls.jsonl')
        if not text.strip():
            continue
        polls = [json.loads(l) for l in text.splitlines() if l.strip()] + polls
        got += 1
        if got == POLL_DAYS:
            break
    last = git('log', '-1', '--format=%ct', BRANCH).strip()
    return {'status': status, 'polls': polls, 'days': days, 'last_commit': int(last) if last else None}


def inputs():
    out = []
    for f, what, script, stale in INPUTS:
        path = os.path.join(DATA, f)
        if not os.path.exists(path):
            out.append({'file': f, 'what': what, 'script': script, 'stale_days': stale, 'generated': None})
            continue
        d = json.load(open(path))
        out.append({'file': f, 'what': what, 'script': script, 'stale_days': stale, 'generated': d.get('generated'),
                    'kb': os.path.getsize(path) // 1000})
    out.append(diet_input())
    out.append(granular_input())
    return out


def last_box_date():
    """Newest regular-season game_date in the box score files (the daily job fetches them), or None. Used to tell a stalled feed from an offseason."""
    best = None
    for p in glob.glob(os.path.join(RAW, 'hoopr', 'player_box_*.csv')):
        with open(p) as f:
            hdr = f.readline().rstrip('\n').split(',')
            i, t = hdr.index('game_date'), hdr.index('season_type')
            best = max([best or ''] + [r[i] for r in (l.split(',') for l in f) if len(r) > i and r[t] == '2'])      # regular season only, as the diet file is
    return best or None


def diet_input():
    """The shot diet file is rebuilt every morning, so its build time says nothing. Its 'through' date does: if box scores
    show games newer than that, the play-by-play fetch has stalled. With no newer games (offseason) it counts as current."""
    path = os.path.join(DATA, 'diet_defense.json')
    if not os.path.exists(path):
        return {'file': 'diet_defense.json', 'what': 'Shot diet and zone defense (play-by-play)', 'script': 'build_diet_defense.py', 'stale_days': 3, 'generated': None}
    d = json.load(open(path))
    through, box = d.get('through'), last_box_date()
    lag = (dt.date.fromisoformat(box[:10]) - dt.date.fromisoformat(through[:10])).days if box and through else 0
    gen = f'{through}T12:00Z' if lag > 2 else d.get('generated')            # lagging box scores: age it from the data's own date
    return {'file': 'diet_defense.json', 'what': f"Shot diet and zone defense, through {through} ({d.get('season')})", 'script': 'fetch_hoopr.py --only-pbp, build_diet_defense.py',
            'stale_days': 3, 'generated': gen, 'kb': os.path.getsize(path) // 1000}


def granular_input():
    """10-man player granular impact (build_granular_impact.py): track its 'through' date against box scores like diet_defense.json."""
    path = os.path.join(DATA, 'granular_impact.json')
    if not os.path.exists(path):
        return {'file': 'granular_impact.json', 'what': 'Granular 10-man player impact (play-by-play)', 'script': 'build_granular_impact.py', 'stale_days': 3, 'generated': None}
    d = json.load(open(path))
    through, box = d.get('through'), last_box_date()
    lag = (dt.date.fromisoformat(box[:10]) - dt.date.fromisoformat(through[:10])).days if box and through else 0
    gen = f'{through}T12:00Z' if lag > 2 else d.get('generated')
    sz = d.get('seasons') or []
    span = f'{sz[0]}-{sz[-1]}' if len(sz) >= 2 else (str(sz[0]) if sz else '')
    return {'file': 'granular_impact.json', 'what': f'Granular 10-man player impact, through {through} ({span})',
            'script': 'fetch_hoopr.py --only-pbp, build_granular_impact.py --no-cv',
            'stale_days': 3, 'generated': gen, 'kb': os.path.getsize(path) // 1000}


def lines(pattern):
    return sum(sum(1 for _ in open(p)) for p in glob.glob(os.path.join(RAW, pattern)))


def last_of(pattern, field):
    best = ''
    for p in glob.glob(os.path.join(RAW, pattern)):
        for l in open(p):
            if field in l:
                v = l.split(f'"{field}":"', 1)[-1].split('"', 1)[0] if l.startswith('{') else ''
                best = max(best, v)
    return best or None


def archive():
    """Backfilled history. Local only, so these numbers are as of the last build on this Mac."""
    if not all(os.path.isdir(os.path.join(RAW, d)) for d in ('espn_odds', 'kalshi', 'injuries')):
        return None                                   # no local archive here (the daily job): main() keeps the last numbers
    box_last = None
    p = os.path.join(RAW, 'hoopr', 'player_box_2026.csv')
    if os.path.exists(p):
        with open(p) as f:
            hdr = f.readline().rstrip('\n').split(',')
            i = hdr.index('game_date')
            box_last = max(l.split(',')[i] for l in f if l.count(',') >= i)
    return [
        {'what': 'Box scores (hoopR)', 'seasons': '2021-22 to 2025-26', 'rows': lines('hoopr/player_box_*.csv'), 'unit': 'player games', 'through': box_last},
        {'what': 'Sportsbook lines and props (ESPN)', 'seasons': '2024-25 to 2025-26', 'rows': lines('espn_odds/games_*.jsonl'), 'unit': 'games', 'through': None},
        {'what': 'Kalshi pre-tip prices', 'seasons': '2024-25 to 2025-26', 'rows': lines('kalshi/prices_*.jsonl'), 'unit': 'markets', 'through': None},
        {'what': 'Official injury reports', 'seasons': '2024-25 to 2025-26', 'rows': lines('injuries/reports_*.jsonl'), 'unit': 'player statuses', 'through': last_of('injuries/reports_*.jsonl', 'report_et')},
    ]


TRACK_KEEP = 400      # bets baked into the page snapshot; the live page reads the full file from nba-data


def track_snapshot():
    """Shadow ledger (ledger.py writes track.json on nba-data) -> data/track.json for the page: the whole cube (every
    market, every day) and the latest TRACK_KEEP bets. Keeps the previous file when the branch has none yet."""
    try:
        t = json.loads(git('show', f'{BRANCH}:track.json') or 'null')
    except json.JSONDecodeError:
        t = None
    if not t:
        return
    bets = sorted(t.get('bets', []), key=lambda b: b['tip'])
    t['bets_total'], t['bets'] = t.get('n', len(bets)), bets[-TRACK_KEEP:]
    json.dump(t, open(os.path.join(DATA, 'track.json'), 'w'), separators=(',', ':'))
    print(f"track: {t['bets_total']} shadow bets, {len(t.get('cube', []))} cube rows, {len(t['bets'])} bets in the page snapshot")


def main():
    arc = archive()
    prev = os.path.join(DATA, 'data_health.json')
    if arc is None and os.path.exists(prev):
        arc = json.load(open(prev)).get('archive')
    out = {'built': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
           'repo': 'Putput12-JP/Vault-Fantasy', 'branch': 'nba-data',
           'recorder': recorder(), 'inputs': inputs(), 'archive': arc}
    json.dump(out, open(os.path.join(DATA, 'data_health.json'), 'w'), separators=(',', ':'))
    track_snapshot()
    try:                                                   # the Game Picks page and the Track Record's game section (build_game_picks.py)
        import build_game_picks
        build_game_picks.snapshot()
    except Exception as e:
        print('game picks snapshot failed (the page keeps the last one):', e)
    try:                                                   # prop signals: every check's record this season (build_prop_signals.py)
        import build_prop_signals
        build_prop_signals.write()
    except Exception as e:
        print('prop signals not rebuilt (the page keeps the last one):', e)
    try:                                                   # prop grades: A+ to D from matchup, projection and situation, with each grade's record (build_prop_grades.py)
        import build_prop_grades
        build_prop_grades.write()
    except Exception as e:
        print('prop grades not rebuilt (the page keeps the last one):', e)
    try:                                                   # prop detail chart filters: each team's score and pre-game spread per game (build_game_ctx.py)
        import build_game_ctx
        build_game_ctx.write()
    except Exception as e:
        print('game context not rebuilt (the page keeps the last one):', e)
    try:                                                   # What Works: this season's record with player-night standard errors (build_live_season.py)
        import build_live_season
        build_live_season.snapshot()
    except Exception as e:
        print('live season snapshot failed (the page keeps the last one):', e)
    r = out['recorder']
    print(f"recorder: {len(r['days'])} days, {len(r['polls'])} polls in the last {POLL_DAYS} days, "
          f"status {'present' if r['status'] else 'missing'}")
    for a in out['archive'] or []:
        print(f"  archive {a['what']}: {a['rows']:,} {a['unit']} through {a['through']}")
    render_app.render()


if __name__ == '__main__':
    main()

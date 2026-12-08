#!/usr/bin/env python3
"""
Signals (agree totals) and prop grades on 2025-26 ESPN closing lines, with the refit prop model on GP minutes. Rule: docs/signals-grades-backtest-2025-26.md
(committed before this file produced a result). Nothing here changes pricing or any record.

  new  PROP_V2_PM_OVERRIDE=DIR/gp_pm.json python3 nba/scripts/build_signals_backtest.py run new
  old  python3 nba/scripts/build_signals_backtest.py run old --model-file OLD_prop_model_v2.json     (v2 minutes, the pre-adoption stacker, variance and calibration)
  python3 nba/scripts/build_signals_backtest.py validate         (live Logs vs the box-built logs on 2026-27 leans rows; reads origin/nba-data)
  python3 nba/scripts/build_signals_backtest.py report           (combines data/signals_backtest_{new,old}.json with the live record)

The live builders' own functions are imported unchanged (build_prop_signals.signals / level / tier_of / Rec / units, build_prop_grades.points / grade_of).
"""
import csv, datetime as dt, json, math, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nba_common as C
import build_minutes_model as MM
import build_prop_signals as S
import build_prop_grades as G

DATA = os.path.join(HERE, '..', 'data')
EPOCH = dt.date(1970, 1, 1)
STATCOL = ['minutes', 'points', 'rebounds', 'assists', 'three_point_field_goals_made', 'steals', 'blocks', 'turnovers', 'field_goals_made', 'field_goals_attempted',
           'free_throws_made', 'free_throws_attempted', 'three_point_field_goals_attempted', 'offensive_rebounds', 'defensive_rebounds', 'fouls']


class HistLogs(S.Logs):
    """The live Logs' inputs (gamelogs.json rows, group, allowed-per-game ranks) rebuilt from box scores, so S.signals() runs unchanged."""
    def __init__(self, seasons, cur):
        self.cur = cur
        box = C.player_games(seasons)
        regular = set()                                   # the live gamelogs keep regular-season games only (season_type 2): preseason, play-in and playoffs are out
        for sn in seasons:
            for r in csv.DictReader(open(os.path.join(C.RAW, 'hoopr', f'schedule_{sn}.csv'))):
                if r['season_type'] == '2':
                    regular.add(int(r['id']))
        games = [g for g in C.games(seasons) if g['game_id'] in regular]
        self.teams = sorted({g['home'] for g in games} | {g['away'] for g in games})
        ti = {t: i for i, t in enumerate(self.teams)}
        rows, last_pos = defaultdict(list), {}
        self.played, self.team_pids, self.game_day, self.game_teams = defaultdict(set), defaultdict(set), {}, {}
        for g in games:                                   # chronological: C.games sorts by tip
            day = (g['tip_et'].date() - EPOCH).days
            self.game_day[g['game_id']] = day
            self.game_teams[g['game_id']] = (g['away'], g['home'])
            for r in box.get(g['game_id'], []):
                if not r['played']:
                    continue
                opp = g['away'] if r['team'] == g['home'] else g['home']
                rows[r['athlete_id']].append([day, g['season'], ti[opp], 1 if r['team'] == g['home'] else 0, 0] + [r[c] for c in STATCOL] + [1 if r['starter'] else 0])
                last_pos[r['athlete_id']] = MM.group(r['pos'])
                self.played[r['athlete_id']].add(day)
                if g['season'] == cur:
                    self.team_pids[r['team']].add(r['athlete_id'])
        self.p = {pid: sorted(v, key=lambda z: -z[0])[:100] for pid, v in rows.items()}
        self.grp = last_pos
        self._rank = {}
        self.allow = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
        for pid, rs in self.p.items():
            g = self.grp.get(pid)
            for r in rs:
                if r[1] != self.cur:
                    continue
                t = self.teams[r[2]]
                for s in S.RANK_STATS:
                    self.allow[t][r[0]][f'{g}|{s}'] += S.gval(r, s)
                self.allow[t][r[0]]['_'] = 1


def teammates_out_live_style(logs, pid, team, day):
    """The live grade rule: roster teammates averaging 20+ minutes (this season, last 10 before the day, 5+ games) who have no game that day."""
    mo = []
    for m in logs.team_pids.get(team, ()):
        if m == pid or day in logs.played.get(m, ()):
            continue
        pm = [x for x in logs.p.get(m, []) if x[0] < day and x[1] == logs.cur]
        if len(pm) < 5 or not pm[0:1]:
            continue
        mpg = sum(x[S.GI['min']] for x in pm[:10]) / len(pm[:10])
        if mpg >= G.MATE_MPG:
            mo.append(mpg)
    return mo


def teammates_out_report(logs, inj, pid, team, day, gdate, cutoff):
    mo = []
    st = inj.status(gdate, team, cutoff)
    for m, s in st.items():
        if m == pid or s not in ('Out', 'Doubtful'):
            continue
        pm = [x for x in logs.p.get(m, []) if x[0] < day and x[1] == logs.cur]
        if len(pm) < 5:
            continue
        mpg = sum(x[S.GI['min']] for x in pm[:10]) / len(pm[:10])
        if mpg >= G.MATE_MPG:
            mo.append(mpg)
    return mo


def run(variant, model_file):
    import build_prop_model_v2 as V2, build_prop_model_v3 as A, build_prop_model_v3_full as F
    from build_prop_model import apply_cal
    if variant in ('new', 'cap'):
        assert os.environ.get('PROP_V2_PM_OVERRIDE'), 'variant new needs PROP_V2_PM_OVERRIDE (GP minutes)'
    I = F.inputs()
    recs = F.walk_v2(I)
    mf = json.load(open(model_file or os.path.join(DATA, 'prop_model_v2.json')))
    stk, V, cal = mf['stacker'], mf['variance']['v2'], mf['calibration']['v2']
    espn, _ = A.load_markets(A.by_rec(recs))
    logs = HistLogs([V2.TEST - 1, V2.TEST], V2.TEST)       # the live gamelogs hold the current and the previous season only
    inj = I['inj']
    if variant == 'cap':        # capped prop minutes (PROP_V2_PM_OVERRIDE = build_cap_pm_override.py output) plus the stretch term; PROP_V2_GP_FILE = its .gp.json (docs/prop-minutes-fix.md)
        GPF = json.load(open(os.environ['PROP_V2_GP_FILE']))
        SB = {'pts': 0.78, 'reb': -0.28, 'ast': 0.73, '3pm': 0.39}
        W = {'pts': 14.32, 'reb': 5.16, 'ast': 3.32}
        for c, parts in (('pra', ('pts', 'reb', 'ast')), ('pr', ('pts', 'reb')), ('pa', ('pts', 'ast')), ('ra', ('reb', 'ast'))):
            SB[c] = sum(SB[x] * W[x] for x in parts) / sum(W[x] for x in parts)
    games = {g['game_id']: g for g in C.games(V2.SEASONS)}
    rows = []
    for mkt in V2.MARKETS:
        for x in espn.get((str(V2.TEST), mkt, 'close'), []):
            r, L = x['r'], x['L']
            mu = V2.mu2(r, stk)[mkt]
            if variant == 'cap':
                gp = (GPF.get(str(r['gid'])) or {}).get(str(r['aid']))
                if gp and r['pm'] and gp > r['pm']:
                    mu *= 1 + SB.get(mkt, 0.0) * (gp - r['pm']) / r['pm']
            ex = (V2.minrate(r, mkt) * r['sdm']) ** 2
            p = apply_cal(cal[mkt], V2.p_over(mkt, mu, L, V, ex))
            g = games.get(r['gid'])
            if not g:
                continue
            y = r['y'][mkt] if mkt in V2.BASE else sum(r['y'][q] for q in V2.COMBO[mkt])
            rows.append({'gid': r['gid'], 'pid': r['aid'], 'team': r['team'], 'stat': mkt, 'line': L, 'p': p, 'p_mkt': x['pk'], 'min': r['pm'], 'y': y,
                         'over_px': x['over_px'], 'under_px': x['under_px'], '_day': (g['tip_et'].date() - EPOCH).days,
                         'gdate': g['tip_et'].strftime('%Y-%m-%d'), 'cutoff': (g['tip_et'] - dt.timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M'),
                         'opp': g['away'] if r['team'] == g['home'] else g['home']})
    rows.sort(key=lambda z: (z['_day'], z['gid']))
    days = sorted({r['gdate'] for r in rows})
    half = days[len(days) // 2]
    T = lambda: defaultdict(S.Rec)
    tab = {k: T() for k in ('agree', 'tier', 'grade', 'grade_rep', 'grade_agree', 'all')}
    halves = {'h1': T(), 'h2': T()}
    phases = {'rs': T(), 'po': T()}        # regular season vs play-in and playoffs (most 2025-26 closing lines are playoff lines): context, added before any outcome was read
    stype = {int(r['id']): r['season_type'] for r in csv.DictReader(open(os.path.join(C.RAW, 'hoopr', f'schedule_{V2.TEST}.csv')))}
    n = 0
    for row in rows:
        pid, s_, line, day = row['pid'], row['stat'], row['line'], row['_day']
        if row['y'] == line:
            continue
        prev = logs.before(pid, day)
        over = row['y'] > line
        sg = S.signals(row, None, logs, row['opp'], None)
        ms = sg['model']
        mwin = over if ms == 'O' else not over
        pm_ = row['p_mkt']
        mexp = pm_ if ms == 'O' else 1 - pm_
        mprice = row['over_px'] if ms == 'O' else row['under_px']
        mu_ = S.units(mprice, mwin)
        night = (row['gid'], pid)
        k_for = sum(sg[c] == ms for c in S.COUNTED)
        k_against = sum(sg[c] is not None and sg[c] != ms for c in S.COUNTED)
        key = f'{k_for}|{k_against}'
        tab['agree'][key].add(mwin, mexp, night, mu_)
        tab['tier'][S.tier_of(S.level(row['p']), k_for, k_against)].add(mwin, mexp, night, mu_)
        hk = 'h1' if row['gdate'] < half else 'h2'
        ph = 'rs' if stype.get(row['gid']) == '2' else 'po'
        phases[ph]['agree|' + key].add(mwin, mexp, night, mu_)
        phases[ph]['tier|' + S.tier_of(S.level(row['p']), k_for, k_against)].add(mwin, mexp, night, mu_)
        halves[hk]['agree|' + key].add(mwin, mexp, night, mu_)
        halves[hk]['tier|' + S.tier_of(S.level(row['p']), k_for, k_against)].add(mwin, mexp, night, mu_)
        n += 1
        if len(prev) < 8:
            continue
        rank = logs.rank(row['opp'], logs.grp.get(pid), s_, day) if logs.grp.get(pid) and s_ in S.RANK_STATS else None
        l5 = prev[:5]
        md = (row['min'] - sum(z[S.GI['min']] for z in l5) / 5) if len(l5) == 5 else None
        for name, mates in (('grade', teammates_out_live_style(logs, pid, row['team'], day)),
                            ('grade_rep', teammates_out_report(logs, inj, pid, row['team'], day, row['gdate'], row['cutoff']))):
            *_, total = G.points(rank, row['p'], md, mates)
            if total == 0:
                gr, over_side = 'D', row['p'] > 0.5
            else:
                gr, over_side = G.grade_of(total), total > 0
            win = over if over_side else not over
            exp = pm_ if over_side else 1 - pm_
            same = over_side == (row['p'] > 0.5)
            u = S.units(row['over_px'] if over_side else row['under_px'], win) if same else None
            tab[name][gr].add(win, exp, night, u)
            halves[hk][f'{name}|{gr}'].add(win, exp, night, u)
            phases[ph][f'{name}|{gr}'].add(win, exp, night, u)
            if name == 'grade':
                tab['all']['all'].add(win, exp, night, u)
                if same:
                    tab['grade_agree'][f'{gr}|{k_for}'].add(win, exp, night, u)
    out = {'variant': variant, 'n_lines': len(rows), 'n_scored': n, 'half': half, 'first': days[0], 'last': days[-1],
           **{k: {a: b.out() for a, b in sorted(v.items())} for k, v in tab.items()}, 'halves': {k: {a: b.out() for a, b in sorted(v.items())} for k, v in halves.items()},
           'phases': {k: {a: b.out() for a, b in sorted(v.items())} for k, v in phases.items()}}
    json.dump(out, open(os.path.join(DATA, f'signals_backtest_{variant}.json'), 'w'), indent=1)
    print(json.dumps({k: out[k] for k in ('variant', 'n_lines', 'n_scored', 'half')}), flush=True)


def validate():
    import subprocess
    ROOT = os.path.join(HERE, '..', '..')
    live = S.Logs()
    hist = HistLogs([2026, 2027], 2027)       # the live gamelogs hold the current and the previous season only
    names = subprocess.run(['git', '-C', ROOT, 'ls-tree', '--name-only', 'origin/nba-data:leans'], capture_output=True, text=True).stdout.split()
    names = [n for n in names if n.endswith('.json')][-14:]
    tot = dis = 0
    by = defaultdict(lambda: [0, 0])
    ex = []
    for nm in names:
        d = json.loads(subprocess.run(['git', '-C', ROOT, 'show', f'origin/nba-data:leans/{nm}'], capture_output=True, text=True).stdout)
        ix = {c: i for i, c in enumerate(d['cols'])}
        day = (dt.date.fromisoformat(nm[:-5]) - EPOCH).days
        games = d.get('games', {})
        for r in d['rows']:
            if r[ix['clock']] != 'c' or r[ix['p']] is None or r[ix['p_mkt']] is None:
                continue
            row = {c: r[i] for c, i in ix.items()}
            row['_day'] = day
            mt = games.get(row['game'], [''])[0]
            a, h = (mt.split(' @ ') + [None])[:2] if ' @ ' in mt else (None, None)
            opp = h if row['team'] == a else a if row['team'] == h else None
            s1 = S.signals(dict(row), None, live, opp, None)
            s2 = S.signals(dict(row), None, hist, opp, None)
            for k in ('matchup', 'minutes', 'opp', 'form'):
                by[k][0] += 1
                by[k][1] += s1[k] != s2[k]
                if s1[k] != s2[k] and len(ex) < 8:
                    ex.append((nm, row['player'], row['stat'], k, s1[k], s2[k]))
    print(json.dumps({k: {'rows': v[0], 'differ': v[1], 'agree_pct': round(100 * (1 - v[1] / v[0]), 3)} for k, v in by.items()}, indent=1))
    print(ex)
    json.dump({k: {'rows': v[0], 'differ': v[1]} for k, v in by.items()}, open(os.path.join(DATA, 'signals_backtest_validation.json'), 'w'), indent=1)


def comb(recs):
    """Combine rec lists [n, wins, expected wins, se, priced n, units]; the se assumes independent clusters across the combined groups."""
    recs = [r for r in recs if r and r[0]]
    n = sum(r[0] for r in recs)
    if not n:
        return None
    w, e, pn, u = sum(r[1] for r in recs), sum(r[2] for r in recs), sum(r[4] for r in recs), sum(r[5] for r in recs)
    v = sum((r[0] * r[3]) ** 2 for r in recs if r[3] is not None)
    se = math.sqrt(v) / n if v else None
    return {'n': n, 'win': w / n, 'exp': e / n, 'edge': (w - e) / n, 'z': ((w - e) / n) / se if se else None, 'units': u, 'priced': pn}


def fmt(c):
    if not c:
        return 'n=0'
    z = f"{c['z']:.1f}" if c['z'] is not None else 'n/a'
    return f"n {c['n']}, won {c['win'] * 100:.1f}%, market-expected {c['exp'] * 100:.1f}%, edge {c['edge'] * 100:+.1f} pts, z {z}, {c['units']:+.1f} u on {c['priced']} priced"


def verdict(c):
    if not c or c['n'] < 100 or c['z'] is None:
        return 'reported only (fewer than 100 props)'
    return 'SUPPORTS' if c['edge'] > 0 and c['z'] >= 2 else 'CONTRADICTS' if c['edge'] < 0 and c['z'] <= -2 else 'INCONCLUSIVE'


def report():
    new, old = (json.load(open(os.path.join(DATA, f'signals_backtest_{v}.json'))) for v in ('new', 'old'))
    live_s, live_g = json.load(open(os.path.join(DATA, 'prop_signals.json'))), json.load(open(os.path.join(DATA, 'prop_grades.json')))
    groups = {'5/5 agree, none against (5|0)': ('agree', ['5|0']), '4 agree, none against (4|0)': ('agree', ['4|0']), '4 agree, 1 against (4|1)': ('agree', ['4|1']),
              '4+ agree, none against': ('agree', ['4|0', '5|0']), 'Strong tier': ('tier', ['strong']),
              'A+': ('grade', ['A+']), 'A': ('grade', ['A']), 'A-': ('grade', ['A-']), 'A+/A/A- together': ('grade', ['A+', 'A', 'A-']),
              'B+/B': ('grade', ['B+', 'B']), 'All graded': ('all', ['all'])}
    live = {'agree': live_s['agree'], 'tier': live_s['tier'], 'grade': live_g['grade'], 'all': {'all': [sum(v[0] for v in live_g['grade'].values()), sum(v[1] for v in live_g['grade'].values()),
            sum(v[2] for v in live_g['grade'].values()), None, sum(v[4] for v in live_g['grade'].values()), sum(v[5] for v in live_g['grade'].values())]}}
    out = {'new': {}, 'old': {}, 'live': {}, 'verdict': {}, 'phases': {}, 'halves': {}, 'grade_rep': {}}
    for lab, (tb, keys) in groups.items():
        for nm, src in (('new', new), ('old', old), ('live', live)):
            out[nm][lab] = comb([src[tb].get(k) for k in keys])
        for ph in ('rs', 'po'):
            out['phases'].setdefault(lab, {})[ph] = comb([new['phases'][ph].get(f'{tb}|{k}') for k in keys]) if tb != 'all' else None
        for h in ('h1', 'h2'):
            out['halves'].setdefault(lab, {})[h] = comb([new['halves'][h].get(f'{tb}|{k}') for k in keys]) if tb != 'all' else None
        if tb == 'grade':
            out['grade_rep'][lab] = comb([new['grade_rep'].get(k) for k in keys])
    for lab in ('A+/A/A- together', '4+ agree, none against'):
        out['verdict'][lab] = verdict(out['new'][lab])
    json.dump(out, open(os.path.join(DATA, 'signals_backtest_report.json'), 'w'), indent=1, default=float)
    L = ['# Signals and prop grades on 2025-26 closing lines, new minutes and refit model: results (rule: [signals-grades-backtest-2025-26.md](signals-grades-backtest-2025-26.md))', '',
         f"`data/signals_backtest_{{new,old}}.json`, `data/signals_backtest_report.json`, validation `data/signals_backtest_validation.json`. {new['n_lines']:,} ESPN closing lines, {new['first']} to {new['last']}, split at {new['half']}. "
         'Edge = win rate minus the market\'s own expected rate for the side. z is clustered by player-night (groups are combined assuming independence).', '',
         '## Primary (new: GP minutes, refit model)', '', '| Group | Result | Verdict |', '|---|---|---|']
    for lab in groups:
        L.append(f"| {lab} | {fmt(out['new'][lab])} | {out['verdict'].get(lab, '')} |")
    L += ['', '## Same groups, old model (v2 minutes, pre-adoption fit), and the live record to 2026-11-29', '', '| Group | Old model (2025-26 closing lines) | Live record (Oct 22 to Nov 29) |', '|---|---|---|']
    for lab in groups:
        L.append(f"| {lab} | {fmt(out['old'][lab])} | {fmt(out['live'][lab])} |")
    L += ['', '## Context: regular season vs play-in and playoffs (new model)', '', '| Group | Regular season | Play-in and playoffs |', '|---|---|---|']
    for lab in groups:
        if lab != 'All graded':
            L.append(f"| {lab} | {fmt(out['phases'][lab]['rs'])} | {fmt(out['phases'][lab]['po'])} |")
    L += ['', '## Context: first and second half (new model)', '', '| Group | First half | Second half |', '|---|---|---|']
    for lab in groups:
        if lab != 'All graded':
            L.append(f"| {lab} | {fmt(out['halves'][lab]['h1'])} | {fmt(out['halves'][lab]['h2'])} |")
    L += ['', '## Context: grades with the report-based teammate-out part (new model)', '', '| Group | Result |', '|---|---|']
    for lab, c in out['grade_rep'].items():
        L.append(f"| {lab} | {fmt(c)} |")
    open(os.path.join(HERE, '..', 'docs', 'signals-grades-backtest-2025-26-results.md'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'run':
        mf = sys.argv[sys.argv.index('--model-file') + 1] if '--model-file' in sys.argv else None
        run(sys.argv[2], mf)
    elif cmd == 'validate':
        validate()
    elif cmd == 'report':
        report()

#!/usr/bin/env python3
"""
Prop grades (Symmetric Grade v2, docs/minutes-m6-signals-grades-v2.md): one A+ to D grade per NBA prop from five symmetric parts
(matchup, projection, minutes, form, context), and this season's record for every grade, rebuilt from the lean recorder
(leans/<day>.json on the nba-data branch: every prop at its last look before tip).

Points are signed: positive favours the Over, negative the Under. The grade is the size of the total, on the side it favours.

  matchup     opponent's rank allowing this stat to his position group this season (same ranks as the Signals matchup check):
              26th-30th +2, 21st-25th +1, 6th-10th -1, 1st-5th -2. Not ranked (under 5 games, or a stat that is not ranked) = 0.
  projection  Vault's side by Props Sim level (same cuts as Signals): level 1 or 2 = 1 point, level 3 = 2, level 4 = 3.
  minutes     projected minutes (M6) vs his last 5 games: +5 or more +2, +2 or more +1, -2 or less -1, -5 or less -2.
  form        hit rate over tonight's line in his last 10 games: 70%+ -> +1, 30% or less -> -1 (needs 10 games).
  context     confirmed starter flip (+1 newly starting with prior starter rate < 35%, -1 newly benched with prior starter rate > 65%,
              needs 5+ prior games) + mid-favorite under (-1 when his team is favoured by 4.5 to 8.5 points, pre-tip spread).

  |total| 7+ A+   6 A   5 A-   4 B+   3 B   2 C   0 or 1 D

Each grade is scored against what the no-vig market already expected for the side it points to, so a grade "works" only if that side won
more often than the market's own chance said it would.

Writes data/prop_grades.json:
  {"t", "first", "through", "n", "half", "cuts", "grade": {G: rec}, "side": {"G|o": rec, "G|u": rec}, "h1": {G: rec}, "h2": {G: rec},
   "agree": {"G|k": rec}   grade by how many of the 4 Signals checks agree with the model (when the graded side is the model's side),
   "stat": {"G|stat": rec} grade by stat, "a3": {stat: rec} A+ and A with exactly 3 agreeing, by stat,
   "grade_days": {day: {G: rec}},
   "cube_agree": {G: {stat: {"o"|"u": {"<Sim level 1-4>": {"<k>|<against>": rec}}}}}, "cube_tier": {G: {stat: {"o"|"u": {"<level>": {"rb"|"fw": {tier: rec}}}}}}, "sig_fwd"
                           the Signals agree and tier tables cut by grade (graded side = model's side only), for the Track Record grade filter,
   (every settled play goes to data/prop_grade_plays.json, a separate file the Track Record fetches when a record cell is tapped:
   {"t", "half", "plays": [[day, pid, stat, line, "o"|"u", 1 win | 0 loss, units | null, grade, signals agreeing | null]]}, newest first.
   The last field is only set when the graded side is also the model's side, the same rule the agree table uses.)}
  rec = [n, wins, market-expected wins, clustered standard error of (win - expected) per prop, priced n, units]
  units are only counted when the graded side is also the model's side (the stored price is the model's side). Pushes and voids are left out.

  python3 nba/scripts/build_prop_grades.py           # also run by build_data_health.py
"""
import datetime as dt, json, os, sys, time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_prop_signals as S

OUT = os.path.join(S.DATA, 'prop_grades.json')
PLAYS = os.path.join(S.DATA, 'prop_grade_plays.json')
GRADES = ('A+', 'A', 'A-', 'B+', 'B', 'C', 'D')
LEVEL_PTS = {1: 1, 2: 1, 3: 2, 4: 3}
MATE_MPG, MATE_BIG = 20.0, 28.0             # kept for legacy points_v1 (prop_rules.py)
FORM_HI, FORM_LO = 0.7, 0.3
FAV_LO, FAV_HI = -8.5, -4.5
FLIP_ST_LO, FLIP_ST_HI = 0.35, 0.65
START_I = 21                                # gamelogs.json column 21: 1 if started, 0 if bench
SIG_FWD = '2026-12-10'                      # the Signals forward-test freeze: must match SIG_FWD in ui/props_board.js (the page ignores the grade filter if they differ)


def grade_of(total):
    a = abs(total)
    return 'A+' if a >= 7 else 'A' if a == 6 else 'A-' if a == 5 else 'B+' if a == 4 else 'B' if a == 3 else 'C' if a == 2 else 'D'


def points_v1(rank, p, mins_delta, mates_out):
    """Legacy Grade v1 (matchup, projection, minutes, teammate_out, total): kept for frozen Sharp Money V2 rules (prop_rules.py)."""
    m = 0 if rank is None else 2 if rank >= 26 else 1 if rank >= 21 else -2 if rank <= 5 else -1 if rank <= 10 else 0
    pr = LEVEL_PTS[S.level(p)] * (1 if p > 0.5 else -1)
    mi = 0 if mins_delta is None else 2 if mins_delta >= 5 else 1 if mins_delta >= 2 else -2 if mins_delta <= -5 else -1 if mins_delta <= -2 else 0
    mo = 2 if len(mates_out) >= 2 or any(x >= MATE_BIG for x in mates_out) else 1 if mates_out else 0
    return m, pr, mi, mo, m + pr + mi + mo


def starter_flip(starter, prev):
    """+1 when confirmed starting tonight with prior starter rate < 0.35; -1 when confirmed bench with prior starter rate > 0.65; else 0."""
    if starter is None:
        return 0
    vals = [x[START_I] for x in prev[:20] if len(x) > START_I and x[START_I] is not None]
    if len(vals) < 5:
        return 0
    sr = sum(vals) / len(vals)
    if starter == 1 and sr < FLIP_ST_LO:
        return 1
    if starter == 0 and sr > FLIP_ST_HI:
        return -1
    return 0


def points(rank, p, mins_delta, form_hr, start_flip=0, team_spread=None):
    """(matchup, projection, minutes, form, context, total): signed, positive = Over (Symmetric Grade v2)."""
    m = 0 if rank is None else 2 if rank >= 26 else 1 if rank >= 21 else -2 if rank <= 5 else -1 if rank <= 10 else 0
    pr = LEVEL_PTS[S.level(p)] * (1 if p > 0.5 else -1)
    mi = 0 if mins_delta is None else 2 if mins_delta >= 5 else 1 if mins_delta >= 2 else -2 if mins_delta <= -5 else -1 if mins_delta <= -2 else 0
    fm = 0 if form_hr is None else 1 if form_hr >= FORM_HI else -1 if form_hr <= FORM_LO else 0
    fv = -1 if team_spread is not None and FAV_LO <= team_spread <= FAV_HI else 0
    cx = int(start_flip) + fv
    return m, pr, mi, fm, cx, m + pr + mi + fm + cx


def load_spreads():
    """game_id -> home spread (negative = home favoured) from data/game_picks.json (closing clock 'c' preferred, else 'f')."""
    path = os.path.join(S.DATA, 'game_picks.json')
    if not os.path.exists(path):
        return {}
    gp = json.load(open(path))
    cols = gp.get('cols') or []
    if 'game' not in cols or 'spread' not in cols:
        return {}
    ig, ic, is_ = cols.index('game'), cols.index('clock'), cols.index('spread')
    out = {}
    for d in (gp.get('days') or {}).values():
        for r in d.get('rows') or []:
            if r[is_] is None:
                continue
            gid = str(r[ig])
            if r[ic] == 'c' or gid not in out:
                out[gid] = float(r[is_])
    return out


def build():
    days = S.load_days()
    logs = S.Logs()
    spreads = load_spreads()
    T = lambda: defaultdict(S.Rec)
    allr, side, h1, h2, by_day = T(), defaultdict(S.Rec), T(), T(), defaultdict(T)
    agree, bystat, a3 = defaultdict(S.Rec), defaultdict(S.Rec), defaultdict(S.Rec)
    # the Signals tables cut by grade (Track Record filter): only props whose graded side is also the model's side, so the Signals records
    # (model side wins) stay meaningful. grade -> stat -> o|u -> agree bucket, and grade -> stat -> o|u -> day -> Signals tier
    cube_agree = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(S.Rec)))))
    cube_tier = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(S.Rec))))))   # ... -> level -> 'rb' | 'fw' -> tier
    nights = sorted(days)
    half = nights[len(nights) // 2] if nights else None
    n_rows = 0
    plays = []
    for day_s in nights:
        d = days[day_s]
        ix = {c: i for i, c in enumerate(d['cols'])}
        day = (dt.date.fromisoformat(day_s) - S.EPOCH).days
        games = d.get('games', {})
        for r in d['rows']:
            if r[ix['clock']] != 'c' or r[ix['y']] is None or r[ix['p']] is None or r[ix['p_mkt']] is None:
                continue
            row = {c: r[i] for c, i in ix.items()}
            if row['y'] == row['line']:
                continue
            pid, s_, team = row['pid'], row['stat'], row['team']
            prev = logs.before(pid, day)
            if len(prev) < 8:
                continue
            mt = games.get(row['game'], [''])[0]
            a, h = (mt.split(' @ ') + [None])[:2] if ' @ ' in mt else (None, None)
            opp = h if team == a else a if team == h else None
            g = logs.grp.get(pid)
            rank = logs.rank(opp, g, s_, day) if g and s_ in S.RANK_STATS and opp else None
            l5 = prev[:5]
            md = (row['min'] - sum(x[S.GI['min']] for x in l5) / 5) if row.get('min') is not None and len(l5) == 5 else None
            l10 = [S.gval(x, s_) for x in prev[:10]] if s_ in S.GI or s_ in S.COMBO else []
            form_hr = (sum(v > row['line'] for v in l10) / 10) if len(l10) == 10 and all(v is not None for v in l10) else None
            sf = starter_flip(row.get('starter'), prev)
            home_sp = spreads.get(str(row['game']))
            team_sp = (home_sp if team == h else -home_sp) if home_sp is not None and h is not None else None
            *_, total = points(rank, row['p'], md, form_hr, sf, team_sp)
            if total == 0:
                gr, over_side = 'D', row['p'] > 0.5
            else:
                gr, over_side = grade_of(total), total > 0
            over = row['y'] > row['line']
            win = over if over_side else not over
            pm_ = row['p_mkt']
            exp = pm_ if over_side else 1 - pm_
            night = (row['game'], pid)
            same = over_side == (row['p'] > 0.5)
            u = S.units(row.get('price'), win, row.get('book')) if same else None
            row['_day'] = day
            sg = S.signals(row, None, logs, opp, None)
            ms = sg['model']
            kf = sum(sg[c] == ms for c in S.COUNTED)
            if same:
                agree[f'{gr}|{kf}'].add(win, exp, night, u)
                ka = sum(sg[c] is not None and sg[c] != ms for c in S.COUNTED)
                sd_ = 'o' if over_side else 'u'
                lv_ = str(S.level(row['p']))
                cube_agree[gr][s_][sd_][lv_][f'{kf}|{ka}'].add(win, exp, night, u)
                cube_tier[gr][s_][sd_][lv_]['fw' if day_s >= SIG_FWD else 'rb'][S.tier_of(S.level(row['p']), kf, ka)].add(win, exp, night, u)
            bystat[f'{gr}|{s_}'].add(win, exp, night, u)
            if gr in ('A+', 'A') and kf == 3:
                a3[s_].add(win, exp, night, u)
            for rec in (allr[gr], side[f'{gr}|{"o" if over_side else "u"}'], (h1 if day_s < half else h2)[gr], by_day[day_s][gr]):
                rec.add(win, exp, night, u)
            plays.append([day_s, pid, s_, row['line'], 'o' if over_side else 'u', int(win), None if u is None else round(u, 2), gr, kf if same else None])
            n_rows += 1
    out = lambda dd: {k: v.out() for k, v in sorted(dd.items())}
    return {'t': int(time.time()), 'first': nights[0] if nights else None, 'through': nights[-1] if nights else None, 'n': n_rows, 'half': half,
            'cuts': {'matchup': [5, 10, 21, 26], 'level': LEVEL_PTS, 'minutes': [2, 5], 'form': [FORM_LO, FORM_HI], 'fav': [FAV_LO, FAV_HI], 'flip': [FLIP_ST_LO, FLIP_ST_HI], 'grades': list(GRADES)},
            'grade': out(allr), 'side': out(side), 'agree': out(agree), 'stat': out(bystat), 'a3': out(a3), 'h1': out(h1), 'h2': out(h2),
            'grade_days': {dd: out(a) for dd, a in sorted(by_day.items())},
            'cube_agree': {g_: {st: {sd: {lv: out(x) for lv, x in sorted(b.items())} for sd, b in sorted(a.items())} for st, a in sorted(c.items())} for g_, c in sorted(cube_agree.items())},
            'cube_tier': {g_: {st: {sd: {lv: {w: out(t) for w, t in sorted(x.items())} for lv, x in sorted(b.items())} for sd, b in sorted(a.items())} for st, a in sorted(c.items())} for g_, c in sorted(cube_tier.items())}, 'sig_fwd': SIG_FWD}, \
        {'t': int(time.time()), 'half': half, 'plays': sorted(plays, key=lambda z: (z[0], z[1]), reverse=True)}


def write():
    rep, plays = build()
    import restate_prop_minutes
    rep['restated'] = restate_prop_minutes.meta()
    for path, obj in ((OUT, rep), (PLAYS, plays)):
        tmp = path + '.tmp'
        json.dump(obj, open(tmp, 'w'), separators=(',', ':'))
        os.replace(tmp, path)
    return rep


if __name__ == '__main__':
    r = write()
    print('props', r['n'], r['first'], '->', r['through'])
    for g in GRADES:
        rc = r['grade'].get(g)
        if rc and rc[0]:
            print(f'{g:2s} n={rc[0]:5d} hit={rc[1] / rc[0] * 100:4.1f} mkt={rc[2] / rc[0] * 100:4.1f} roi={rc[5] / rc[4] * 100 if rc[4] else float("nan"):+5.1f}% on {rc[4]}')

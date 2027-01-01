#!/usr/bin/env python3
"""
Prop signals: a fixed set of yes/no checks for one NBA player prop, each pointing Over, Under or nowhere, and this season's record
for every check, rebuilt from the lean recorder (leans/<day>.json on the nba-data branch: every prop at its last look before tip).

The checks are defined here once and never tuned on the results. Each is scored against what the no-vig market already expected for
the side it points to, so a check "works" only if its side won more often than the market's own chance said it would.

  model     Vault's side (model chance of the over, 'p').                          Level 1-4 by |p - .5| (Props Sim cuts).
  market    no-vig market side ('p_mkt'), when it leans 2+ points.
  matchup   opponent's rank allowing this stat to his position group this season, as of that morning (5+ games each):
            21st-30th (gives up the most) -> Over, 1st-10th -> Under.
  minutes   projected minutes ('min') vs his last 5 games: +2 or more -> Over, -2 or more -> Under.
  opp       opportunity: shot attempts last 5 games vs the 15 before (FGA for points and points combos, 3PA for threes):
            +10% -> Over, -10% -> Under. CONTEXT ONLY: shown with its record, never counted in the agree total (the 2026-27
            audit found shot-volume Overs lost against the market; docs/minutes-m6-signals-grades-v2.md).
  form      hit rate at that night's line over his last 10 games: 70%+ -> Over, 30% or less -> Under.
  move      DraftKings line from first look to last look: up -> Over, down -> Under. CONTEXT ONLY: shown with its record,
            never counted in the agree total (market moves are context, the same rule as sharp money).

  impact    opponent's active rotation, play-by-play ratings weighted by projected minutes, for this player and stat (granular_props.py):
            index at or above the stat's cut -> Over, at or below minus the cut -> Under. A past night reads the value stored for that night.

Agree total = how many of the 5 counted checks (market, matchup, minutes, form, impact) point the same way as the model.

Writes data/prop_signals.json:
  {"t", "through", "first", "n", "defs": {...cuts}, "sig": {name: {"all": rec, "o": rec, "u": rec, "h1": rec, "h2": rec}},
   "level": {"1".."4": rec}, "agree": {"<k>|<against>": rec}, "days": {day: {"agree": {...}}},
   "stat_agree": {stat: {"o"|"u": {"<Sim level 1-4>": {"<k>|<against>": rec}}}}, "stat_tier": {stat: {"o"|"u": {"<level>": {"rb"|"fw": {tier: rec}}}}}}   (the same tables split by market, the model's side and the Sim level; fw = on or after SIG_FWD)
  rec = [n, wins, market-expected wins, clustered standard error of (win - expected) per prop]
Pushes and voids are left out. h1 / h2 split the season's nights in half by date (is it stable?).

  python3 nba/scripts/build_prop_signals.py           # also run by build_data_health.py
"""
import datetime as dt, json, math, os, subprocess, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import granular_props as GP  # noqa: E402
import pricing as PX         # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
DATA = os.path.join(HERE, '..', 'data')
OUT = os.path.join(DATA, 'prop_signals.json')
BRANCH = 'origin/nba-data'
EPOCH = dt.date(1970, 1, 1)

# frozen cuts (never fitted on results)
LEVEL_CUTS = (0.0345, 0.0683, 0.1223)
MKT_MIN = 0.02
RANK_SOFT, RANK_TOUGH, RANK_MIN_GAMES = 21, 10, 5
MIN_DELTA = 2.0
OPP_DELTA = 0.10
FORM_HI, FORM_LO = 0.7, 0.3
COUNTED = ('market', 'matchup', 'minutes', 'form', 'impact')
CONTEXT = ('opp', 'move')

GI = {'min': 5, 'pts': 6, 'reb': 7, 'ast': 8, '3pm': 9, 'stl': 10, 'blk': 11, 'tov': 12, 'fgm': 13, 'fga': 14, 'ftm': 15,
      'fta': 16, 'tpa': 17, 'oreb': 18, 'dreb': 19, 'pf': 20}
COMBO = {'pra': ['pts', 'reb', 'ast'], 'pr': ['pts', 'reb'], 'pa': ['pts', 'ast'], 'ra': ['reb', 'ast'], 'sb': ['stl', 'blk']}
OPP_STAT = {'pts': 'fga', 'pra': 'fga', 'pr': 'fga', 'pa': 'fga', 'fgm': 'fga', '3pm': 'tpa'}
SIG_FWD = '2027-01-01'                                  # forward test freeze (5 counted checks incl. granular impact on M6): nights before are rebuilt (rb), on/after are forward (fw)
RANK_STATS = ('pts', 'reb', 'ast', '3pm', 'stl', 'blk', 'tov', 'pra', 'pr', 'pa', 'ra', 'sb')


def gval(g, s):
    return sum(g[GI[k]] for k in COMBO[s]) if s in COMBO else g[GI[s]] if s in GI else None


def level(p):
    d = abs(p - 0.5)
    return 1 + sum(d >= c for c in LEVEL_CUTS)


class Logs:
    """Point-in-time views of gamelogs.json: only games before the prop's day."""
    def __init__(self):
        gl = json.load(open(os.path.join(DATA, 'gamelogs.json')))
        self.teams, self.cur = gl['teams'], gl['current_season']
        self.p = {int(k): [r for r in v if not r[4]] for k, v in gl['players'].items()}      # newest first, no playoffs
        pp = json.load(open(os.path.join(DATA, 'player_projections.json')))
        self.grp = {pl['id']: pl.get('grp') or pl.get('pos') for t in pp['teams'].values() for pl in t['players']}
        self.rates = {pl['id']: (pl.get('rate') or {}) for t in pp['teams'].values() for pl in t['players']}
        self.team_roster = {
            t: [(int(pl['id']), float(pl.get('min0') or 0.0), pl.get('grp'))        # min0 only, as pricing.py and the page: 0 = not in the rotation
                for pl in td['players']]
            for t, td in (pp.get('teams') or {}).items()
        }
        self.nb = (pp.get('rebalance') or {}).get('same', 2.0) / max((pp.get('rebalance') or {}).get('other', 1.0), 1e-6)
        self.gi = GP.load_gi()
        self.gterms = GP.load_gterms()
        try:
            self.diet = (json.load(open(os.path.join(DATA, 'diet_defense.json'))) or {}).get('players') or {}
        except (OSError, ValueError):
            self.diet = {}
        self._rank = {}
        self._env_cache = {}
        try:
            self.pit = json.load(open(os.path.join(DATA, 'prop_impact_pit.json'))).get('days') or {}
        except (OSError, ValueError):
            self.pit = {}
        # season games per (opponent team, day): who played against whom, for allowed-per-game ranks
        self.allow = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))   # (team) -> day -> key -> total
        for pid, rows in self.p.items():
            g = self.grp.get(pid)
            for r in rows:
                if not g or r[1] != self.cur:
                    continue
                t = self.teams[r[2]]
                for s in RANK_STATS:
                    self.allow[t][r[0]][f'{g}|{s}'] += gval(r, s)
                self.allow[t][r[0]]['_'] = 1

    def before(self, pid, day):
        return [r for r in self.p.get(pid, []) if r[0] < day]

    def rank(self, team, grp, stat, day):
        """1 = allows the fewest of `stat` to `grp` per game this season before `day`; None with too few games."""
        key = (day, grp, stat)
        if key not in self._rank:
            per = {}
            for t, days in self.allow.items():
                ds = [d for d in days if d < day]
                if len(ds) >= RANK_MIN_GAMES:
                    per[t] = sum(days[d].get(f'{grp}|{stat}', 0.0) for d in ds) / len(ds)
            self._rank[key] = {t: i + 1 for i, (t, _) in enumerate(sorted(per.items(), key=lambda z: z[1]))} if len(per) >= 20 else {}
        return self._rank[key].get(team)

    def opp_env(self, opp, opp_outs=()):
        """Tonight's 5-man minutes-weighted opponent environment. opp_outs: Out / Doubtful / Inactive player ids on opp. Live use only: a past
        night is never recomputed from today's ratings and rosters, it reads the value stored for that night (impact_idx)."""
        if not self.gi or not opp or opp not in self.team_roster:
            return None
        key = (opp, frozenset(int(x) for x in opp_outs or ()))
        if key not in self._env_cache:
            m = GP.rotation_minutes(self.team_roster[opp], key[1], self.nb)
            self._env_cache[key] = GP.opp_env(self.gi['by_id'], m, env_mean=self.gi.get('env_mean'))
        return self._env_cache[key]

    def granular_idx(self, pid, opp, stat, opp_outs=()):
        """Tonight's player x active-opponent granular matchup index (positive = favors Over), or None."""
        env = self.opp_env(opp, opp_outs)
        if not env:
            return None
        return GP.granular_idx(stat, env, diet_p=self.diet.get(str(pid)), rate=self.rates.get(pid), lb=self.gi.get('lb'))

    def impact_idx(self, row, opp, day, opp_outs=None):
        """The impact index the Signals check and the Grade point read, or None (also when granular_terms.json is switched off).
          live (opp_outs given)   computed now, from tonight's ratings, minutes and injuries
          a past night            the value the recorder logged at that look (row['gi']), else the one stored for the night in
                                  data/prop_impact_pit.json (freeze_prop_impact.py). Neither: None, never a value built with later games."""
        if not (self.gterms or {}).get('enabled'):
            return None
        if opp_outs is not None:
            return self.granular_idx(row['pid'], opp, row['stat'], opp_outs) if opp else None
        if row.get('gi') is not None:
            return row['gi']
        day_s = (EPOCH + dt.timedelta(days=day)).isoformat()
        return ((self.pit.get(day_s) or {}).get(str(row['pid'])) or {}).get(row['stat'])


def signals(row, C, logs, opp_team, first_line, opp_outs=None):
    """{name: 'O' | 'U' | None} for one lean row (dict by column)."""
    pid, s, line, day = row['pid'], row['stat'], row['line'], row['_day']
    prev = logs.before(pid, day)
    out = {'model': 'O' if row['p'] > 0.5 else 'U'}
    pm = row.get('p_mkt')
    out['market'] = None if pm is None or abs(pm - 0.5) < MKT_MIN else 'O' if pm > 0.5 else 'U'
    g = logs.grp.get(pid)
    rk = logs.rank(opp_team, g, s, day) if g and s in RANK_STATS and opp_team else None
    out['matchup'] = None if rk is None else 'O' if rk >= RANK_SOFT else 'U' if rk <= RANK_TOUGH else None
    l5 = prev[:5]
    if row.get('min') is not None and len(l5) == 5:
        d = row['min'] - sum(r[GI['min']] for r in l5) / 5
        out['minutes'] = 'O' if d >= MIN_DELTA else 'U' if d <= -MIN_DELTA else None
    else:
        out['minutes'] = None
    os_ = OPP_STAT.get(s)
    if os_ and len(prev) >= 20:
        a, b = sum(r[GI[os_]] for r in prev[:5]) / 5, sum(r[GI[os_]] for r in prev[5:20]) / 15
        out['opp'] = None if b <= 0 else 'O' if a >= b * (1 + OPP_DELTA) else 'U' if a <= b * (1 - OPP_DELTA) else None
    else:
        out['opp'] = None
    l10 = [gval(r, s) for r in prev[:10]] if s in GI or s in COMBO else []
    if len(l10) == 10 and all(v is not None for v in l10):
        hr = sum(v > line for v in l10) / 10
        out['form'] = 'O' if hr >= FORM_HI else 'U' if hr <= FORM_LO else None
    else:
        out['form'] = None
    g_idx = logs.impact_idx(row, opp_team, day, opp_outs) if hasattr(logs, 'impact_idx') else None
    out['impact'] = GP.granular_signal(s, g_idx)
    out['move'] = None if first_line is None or first_line == line else 'O' if line > first_line else 'U'
    return out


def git(*a):
    return subprocess.run(['git', '-C', ROOT, *a], capture_output=True, text=True).stdout


LOCK_MIN = 15           # earliest prop lock: 15 minutes before tip when both starting fives are confirmed (matches Sharp Money gst - 900)
LOCK_FALLBACK_MIN = 10  # hard lock floor when either team's starting five is still unconfirmed at T-15; decided 2026-12-16
CLOCK = 'k'             # the clock every Track Record prop record reads: 'k' = the lock. 'c' (last look before tip, restated) is the rebuilt view only


def snap_read(day, name):
    """One file of a snapshot day folder on the nba-data branch (local checkout when VAULT_NBA_DATA is set), '' when missing."""
    local = os.environ.get('VAULT_NBA_DATA')
    if local and os.path.isdir(os.path.join(local, 'snapshots')):
        try:
            return open(os.path.join(local, 'snapshots', day, name)).read()
        except OSError:
            return ''
    return git('show', f'{BRANCH}:snapshots/{day}/{name}')


def game_locks(day_s, d, series=None):
    """{str(gid): (lock_t, poll_cap_t)} for one settled day under the Hybrid T-15 -> T-10 rule (mirrors board_lock.py):
      - If both teams' starting fives are confirmed on the board at or before tip - LOCK_MIN (starter v[8] is not None in leans.jsonl,
        or 5 active Confirmed starters in lineups.jsonl), lock at tip - LOCK_MIN.
      - Otherwise wait for the first poll in (tip - LOCK_MIN, tip - LOCK_FALLBACK_MIN] where both teams' fives are confirmed, with a hard
        fallback at tip - LOCK_FALLBACK_MIN.
      - When neither leans.jsonl nor lineups.jsonl carries both teams (synthetic single-team unit tests), default to tip - LOCK_MIN."""
    ix = {c: i for i, c in enumerate(d['cols'])}
    games = d.get('games') or {}
    if series is None:
        prev_s = (dt.date.fromisoformat(day_s) - dt.timedelta(days=1)).isoformat()
        series = {}
        for folder in (prev_s, day_s):
            for ln in snap_read(folder, 'leans.jsonl').splitlines():
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if 'k' in e and 't' in e:
                    series.setdefault(e['k'], []).append((e['t'], e.get('v')))
        for k in series:
            series[k].sort(key=lambda z: (z[0], z[1] is not None))
    keys_by_gt = defaultdict(set)
    for r in d['rows']:
        if r[ix['clock']] == 'c':
            keys_by_gt[(str(r[ix['game']]), r[ix['team']])].add(f"{r[ix['game']]}|{r[ix['pid']]}|{r[ix['stat']]}")
    lu_by_team = None
    out = {}
    for gid_raw, g in games.items():
        gid = str(gid_raw)
        mt = g[0] if g else ''
        tip = g[1] if g and len(g) > 1 else None
        if tip is None:
            continue
        early, floor = tip - LOCK_MIN * 60, tip - LOCK_FALLBACK_MIN * 60
        away, home = (mt.split(' @ ') + [None])[:2] if ' @ ' in mt else (None, None)
        have_leans = bool(away and home and keys_by_gt.get((gid, away)) and keys_by_gt.get((gid, home)))
        if have_leans:
            def conf_at(tm, cut):
                for k in keys_by_gt[(gid, tm)]:
                    pre = [v for t, v in series.get(k, ()) if t <= cut]
                    if pre and pre[-1] is not None and pre[-1][8] is not None:
                        return True
                return False

            if conf_at(away, early) and conf_at(home, early):
                out[gid] = (early, early)
            else:
                ts = sorted({t for tm in (away, home) for k in keys_by_gt[(gid, tm)] for t, _ in series.get(k, ()) if early < t <= floor})
                hit = next((t for t in ts if conf_at(away, t) and conf_at(home, t)), None)
                out[gid] = (hit, min(floor, hit + 75)) if hit is not None else (floor, floor)
            continue
        if away and home:
            if lu_by_team is None:
                prev_s = (dt.date.fromisoformat(day_s) - dt.timedelta(days=1)).isoformat()
                lu_by_team = defaultdict(list)
                for folder in (prev_s, day_s):
                    for ln in snap_read(folder, 'lineups.jsonl').splitlines():
                        try:
                            e = json.loads(ln)
                        except ValueError:
                            continue
                        parts = (e.get('k') or '').split('|', 2)
                        if len(parts) == 3 and 't' in e:
                            lu_by_team[parts[1]].append((e['t'], parts[2], e.get('v')))
                for tm_k in lu_by_team:
                    lu_by_team[tm_k].sort(key=lambda z: z[0])
            if lu_by_team.get(away) or lu_by_team.get(home):
                def lu_conf_at(tm, cut):
                    cur = {}
                    for t, pl, v in lu_by_team.get(tm, ()):
                        if t > cut:
                            break
                        if v is None:
                            cur.pop(pl, None)
                        else:
                            cur[pl] = v
                    return sum(1 for v in cur.values() if v and v[0] and v[1] == 'Confirmed' and v[2] != 'Inactive') >= 5

                if lu_conf_at(away, early) and lu_conf_at(home, early):
                    out[gid] = (early, early)
                else:
                    ts = sorted({t for tm in (away, home) for t, _, _ in lu_by_team.get(tm, ()) if early < t <= floor})
                    hit = next((t for t in ts if lu_conf_at(away, t) and lu_conf_at(home, t)), None)
                    out[gid] = (hit, min(floor, hit + 75)) if hit is not None else (floor, floor)
                continue
        out[gid] = (early, early)
    return out


def add_lock(days):
    """Add clock 'k' rows: each prop as the board showed it at the game's lock (Hybrid T-15 -> T-10: LOCK_MIN minutes before tip when both starting
    fives are confirmed, else the first poll once both confirm up to a hard LOCK_FALLBACK_MIN floor; from snapshots/<day>/leans.jsonl and the day
    before, never restated). A prop first seen after the lock gets no 'k' row, so it is not in any record; nor does one pulled from the board
    before the lock (its last change at or before the lock is a removal, v null): the board_lock.py frozen board does not show it either (decided
    2026-12-15). Non-sportsbook quotes (EXCLUDED_PRICE_BOOKS) and quotes whose feed had not answered a poll for pricing.STALE_SRC_S at the lock
    (snapshots/<day>/polls.jsonl) are dropped, so the prop is unpriced. Graded like lean_record.record()."""
    for day_s, d in days.items():
        ix = {c: i for i, c in enumerate(d['cols'])}
        if any(r[ix['clock']] == CLOCK for r in d['rows']):
            continue
        prev_s = (dt.date.fromisoformat(day_s) - dt.timedelta(days=1)).isoformat()
        series = {}
        for folder in (prev_s, day_s):
            for ln in snap_read(folder, 'leans.jsonl').splitlines():
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if 'k' in e and 't' in e:
                    series.setdefault(e['k'], []).append((e['t'], e.get('v')))     # v None = the prop left the board (kept: see below)
        for k in series:
            series[k].sort(key=lambda z: (z[0], z[1] is not None))
        answered = defaultdict(list)          # feed -> times it answered a poll (polls.jsonl), for the quote-age check below
        for folder in (prev_s, day_s):
            for ln in snap_read(folder, 'polls.jsonl').splitlines():
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if e.get('ok') and e.get('src') and e.get('t'):
                    answered[e['src']].append(e['t'])
        locks = game_locks(day_s, d, series)
        d['game_locks'] = {gid: lk for gid, (lk, _) in locks.items()}
        d['game_poll_caps'] = {gid: cp for gid, (_, cp) in locks.items()}
        firsts = {(r[ix['game']], r[ix['pid']], r[ix['stat']]): r for r in d['rows'] if r[ix['clock']] == 'f'}
        add, ok_at, gi_at = [], {}, {}
        for r in d['rows']:
            if r[ix['clock']] != 'c':
                continue
            gid = str(r[ix['game']])
            if gid not in locks:
                continue
            lock, poll_cap = locks[gid]
            pre = [v for t, v in series.get(f"{r[ix['game']]}|{r[ix['pid']]}|{r[ix['stat']]}", ()) if t <= lock]
            if not pre or pre[-1] is None:     # not on the board at the lock (never shown, or pulled before it): no bettor could take it then
                if pre:
                    d.setdefault('pulled', []).append([r[ix['game']], r[ix['pid']], r[ix['stat']]])
                continue
            line, mu, sd, p, side, pb, pm, mn, starter, price, book = pre[-1][:11]
            if len(pre[-1]) > 13 and pre[-1][13] is not None:
                gi_at[(gid, r[ix['pid']], r[ix['stat']])] = pre[-1][13]        # the impact index the recorder logged at the lock (from 2027-01-01)
            held = pre[-1][12] if len(pre[-1]) > 12 else r[ix['held']]     # the hold at the lock (logged per poll from 2026-12-15), else first-seen meta
            if poll_cap not in ok_at:          # each feed's last answer at or before this lock poll, in board['src_ok'] form
                ok_at[poll_cap] = {s_: {'ok': max(t for t in ts if t <= poll_cap)} for s_, ts in answered.items() if any(t <= poll_cap for t in ts)}
            if book in EXCLUDED_PRICE_BOOKS or (price is not None and PX.src_stale(book, ok_at[poll_cap], poll_cap)):
                price, book = None, None       # exchange ladder quote (Polymarket) or feed silent > STALE_SRC_S at the lock: not a sportsbook price
            y = r[ix['y']]
            res = 'V' if y is None else 'P' if y == line else 'W' if (y > line) == (side == 'O') else 'L'
            u = None if res in ('V', 'P') else units(price, res == 'W', book)
            k = list(r)
            f = firsts.get((r[ix['game']], r[ix['pid']], r[ix['stat']]))
            for c, v in (('clock', CLOCK), ('line', line), ('mu', mu), ('sd', sd), ('p', p), ('side', side), ('p_blend', pb), ('p_mkt', pm), ('min', mn),
                         ('starter', starter), ('price', price), ('book', book), ('held', held), ('res', res), ('units', 0.0 if res == 'P' else u),
                         ('flip', int(f is not None and f[ix['side']] != side))):
                k[ix[c]] = v
            add.append(k)
        d['rows'].extend(add)
        if gi_at:                                  # one more column, every clock of the prop reads the lock's value
            d['cols'] = list(d['cols']) + ['gi']
            d['rows'] = [list(r) + [gi_at.get((str(r[ix['game']]), r[ix['pid']], r[ix['stat']]))] for r in d['rows']]
    return days


def load_days(restate=False):
    """Every settled lean day. restate=False (the record): rows as the board showed them, plus the lock clock. restate=True: the rebuilt view,
    the season re-priced on the active prop minutes model (only 'f' / 'c' rows are restated; 'k' rows stay as shown)."""
    out = {}
    local = os.environ.get('VAULT_NBA_DATA')
    if local and os.path.isdir(os.path.join(local, 'leans')):
        for name in sorted(os.listdir(os.path.join(local, 'leans'))):
            if name.endswith('.json'):
                try:
                    out[name[:-5]] = json.load(open(os.path.join(local, 'leans', name)))
                except ValueError:
                    pass
    else:
        for name in sorted(git('ls-tree', '--name-only', f'{BRANCH}:leans').split()):
            if name.endswith('.json'):
                try:
                    out[name[:-5]] = json.loads(git('show', f'{BRANCH}:leans/{name}'))
                except ValueError:
                    pass
    if restate:
        import restate_prop_minutes
        out = restate_prop_minutes.apply(out)       # the season restated on the active prop minutes model
    return add_lock(out)


class Rec:
    """n, wins, market-expected wins; standard error of the mean (win - expected) clustered by player-night."""
    def __init__(self):
        self.n = self.w = 0; self.e = 0.0; self.cl = defaultdict(lambda: [0.0, 0]); self.pn = 0; self.u = 0.0

    def add(self, win, exp, night, units=None):
        self.n += 1; self.w += int(win); self.e += exp
        c = self.cl[night]; c[0] += int(win) - exp; c[1] += 1
        if units is not None:
            self.pn += 1; self.u += units

    def out(self):
        if not self.n:
            return [0, 0, 0.0, None, 0, 0.0]
        m, G = (self.w - self.e) / self.n, len(self.cl)
        se = math.sqrt(G / (G - 1) * sum((D - m * k) ** 2 for D, k in self.cl.values())) / self.n if G > 1 else None
        return [self.n, self.w, round(self.e, 2), round(se, 4) if se is not None else None, self.pn, round(self.u, 2)]


EXCLUDED_PRICE_BOOKS = {'Polymarket'}


def units(price, win, book=None):
    """1-unit result at an American sportsbook price string, or None when no sportsbook price is stored (Polymarket ladder asks are excluded)."""
    if book in EXCLUDED_PRICE_BOOKS:
        return None
    try:
        a = float(str(price).replace('+', ''))
    except (TypeError, ValueError):
        return None
    if not a or abs(a) < 100:
        return None
    return (a / 100 if a > 0 else 100 / -a) if win else -1.0


def tier_of(lv, k_for, k_against):
    """Fixed verdict tiers, defined before any results were read (not fitted):
       strong  model level 3-4, 3+ counted checks agree, none against
       lean    2+ agree and more agree than disagree
       split   anything else with at least one check on each side, or nothing beyond the model
       against more checks disagree than agree"""
    if k_against > k_for:
        return 'against'
    if lv >= 3 and k_for >= 3 and k_against == 0:
        return 'strong'
    if k_for >= 2 and k_for > k_against:
        return 'lean'
    return 'split'


def build():
    days = load_days()
    logs = Logs()
    T = lambda: defaultdict(Rec)
    sig, lev, agree, by_day = defaultdict(T), defaultdict(Rec), defaultdict(Rec), defaultdict(lambda: defaultdict(Rec))
    tier, tier_day = defaultdict(Rec), defaultdict(lambda: defaultdict(Rec))
    st_agree = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(Rec))))      # by market, model side and Sim level: stat -> o|u -> level -> agree bucket
    st_tier = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(Rec)))))   # stat -> o|u -> level -> rb|fw -> tier
    nights = sorted(days)
    half = nights[len(nights) // 2] if nights else None
    n_rows = 0
    for day_s in nights:
        d = days[day_s]
        C = d['cols']; ix = {c: i for i, c in enumerate(C)}
        day = (dt.date.fromisoformat(day_s) - EPOCH).days
        first = {}
        for r in d['rows']:
            if r[ix['clock']] == 'f':
                first[(r[ix['game']], r[ix['pid']], r[ix['stat']])] = r[ix['line']]
        games = d.get('games', {})
        for r in d['rows']:
            if r[ix['clock']] != CLOCK or r[ix['y']] is None or r[ix['p']] is None or r[ix['p_mkt']] is None or r[ix['held']]:
                continue
            row = {c: r[i] for c, i in ix.items()}; row['_day'] = day
            y, line = row['y'], row['line']
            if y == line:
                continue                                                   # push
            over = y > line
            mt = games.get(row['game'], [''])[0]
            a, h = (mt.split(' @ ') + [None])[:2] if ' @ ' in mt else (None, None)
            opp = h if row['team'] == a else a if row['team'] == h else None
            sg = signals(row, C, logs, opp, first.get((row['game'], row['pid'], row['stat'])))
            night = (row['game'], row['pid'])
            pm = row['p_mkt']
            half_k = 'h1' if day_s < half else 'h2'
            for name, side in sg.items():
                if side is None:
                    continue
                win = over if side == 'O' else not over
                exp = pm if side == 'O' else 1 - pm
                for k in ('all', side.lower(), half_k):
                    sig[name][k].add(win, exp, night)
            ms = sg['model']
            mwin = over if ms == 'O' else not over
            mexp = pm if ms == 'O' else 1 - pm
            mu_ = units(row.get('price'), mwin, row.get('book'))         # the stored best sportsbook price on the model's side at that look
            lev[str(level(row['p']))].add(mwin, mexp, night, mu_)
            k_for = sum(sg[c] == ms for c in COUNTED); k_against = sum(sg[c] is not None and sg[c] != ms for c in COUNTED)
            agree[f'{k_for}|{k_against}'].add(mwin, mexp, night, mu_)
            tier[tier_of(level(row['p']), k_for, k_against)].add(mwin, mexp, night, mu_)
            tier_day[day_s][tier_of(level(row['p']), k_for, k_against)].add(mwin, mexp, night, mu_)
            by_day[day_s][f'{k_for}|{k_against}'].add(mwin, mexp, night, mu_)
            lv_ = str(level(row['p']))
            st_agree[row['stat']][ms.lower()][lv_][f'{k_for}|{k_against}'].add(mwin, mexp, night, mu_)
            st_tier[row['stat']][ms.lower()][lv_]['fw' if day_s >= SIG_FWD else 'rb'][tier_of(level(row['p']), k_for, k_against)].add(mwin, mexp, night, mu_)
            n_rows += 1
    return {'t': int(time.time()), 'first': nights[0] if nights else None, 'through': nights[-1] if nights else None, 'n': n_rows,
            'lock_min': LOCK_MIN, 'lock_fallback_min': LOCK_FALLBACK_MIN,
            'half': half, 'counted': list(COUNTED), 'context': list(CONTEXT),
            'defs': {'level': LEVEL_CUTS, 'mkt': MKT_MIN, 'rank': [RANK_TOUGH, RANK_SOFT, RANK_MIN_GAMES], 'min': MIN_DELTA,
                     'opp': OPP_DELTA, 'form': [FORM_LO, FORM_HI]},
            'sig': {n: {k: v.out() for k, v in d.items()} for n, d in sig.items()},
            'level': {k: v.out() for k, v in sorted(lev.items())},
            'agree': {k: v.out() for k, v in sorted(agree.items())},
            'tier': {k: v.out() for k, v in sorted(tier.items())},
            'tier_days': {dd: {k: v.out() for k, v in a.items()} for dd, a in sorted(tier_day.items())},
            'stat_agree': {st: {sd: {lv: {k: v.out() for k, v in sorted(a.items())} for lv, a in sorted(l.items())} for sd, l in sorted(b.items())} for st, b in sorted(st_agree.items())},
            'stat_tier': {st: {sd: {lv: {w: {k: v.out() for k, v in t.items()} for w, t in sorted(a.items())} for lv, a in sorted(l.items())} for sd, l in sorted(b.items())} for st, b in sorted(st_tier.items())},
            'days': {dd: {k: v.out() for k, v in a.items()} for dd, a in sorted(by_day.items())}}


def write():
    rep = build()
    import restate_prop_minutes
    rep['restated'] = restate_prop_minutes.meta()
    tmp = OUT + '.tmp'
    json.dump(rep, open(tmp, 'w'), separators=(',', ':'))
    os.replace(tmp, OUT)
    return rep


if __name__ == '__main__':
    r = write()
    print('props', r['n'], r['first'], '->', r['through'])

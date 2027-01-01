#!/usr/bin/env python3
"""
Prop grades (Symmetric Grade v3, nba/docs/granular-impact.md): one A+ to D grade per NBA prop from six symmetric parts
(matchup, projection, minutes, form, context, impact), and this season's record for every grade, rebuilt from the lean recorder
(leans/<day>.json on the nba-data branch: every prop at its last look before tip).

Points are signed: positive favours the Over, negative the Under. The grade is the size of the total, on the side it favours.

  matchup     opponent's rank allowing this stat to his position group this season (same ranks as the Signals matchup check):
              26th-30th +2, 21st-25th +1, 6th-10th -1, 1st-5th -2. Not ranked (under 5 games, or a stat that is not ranked) = 0.
  projection  Vault's side by Props Sim level (same cuts as Signals): level 1 or 2 = 1 point, level 3 = 2, level 4 = 3.
  minutes     projected minutes (M6) vs his last 5 games: +5 or more +2, +2 or more +1, -2 or less -1, -5 or less -2.
  form        hit rate over tonight's line in his last 10 games: 70%+ -> +1, 30% or less -> -1 (needs 10 games).
  context     confirmed starter flip (+1 newly starting with prior starter rate < 35%, -1 newly benched with prior starter rate > 65%,
              needs 5+ prior games) + mid-favorite under (-1 when his team is favoured by 4.5 to 8.5 points, the spread at the lock).

  |total| 7+ A+   6 A   5 A-   4 B+   3 B   2 C   0 or 1 D

Each grade is scored against what the no-vig market already expected for the side it points to, so a grade "works" only if that side won
more often than the market's own chance said it would.

Writes data/prop_grades.json:
  {"t", "first", "through", "n", "half", "cuts", "grade": {G: rec}, "side": {"G|o": rec, "G|u": rec}, "h1": {G: rec}, "h2": {G: rec},
   "agree": {"G|k": rec}   grade by how many of the 5 Signals checks agree with the model (when the graded side is the model's side),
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
import granular_props as GP
import pricing as PX

OUT = os.path.join(S.DATA, 'prop_grades.json')
PLAYS = os.path.join(S.DATA, 'prop_grade_plays.json')
PRESET_PLAYS = os.path.join(S.DATA, 'preset_plays.json')   # every prop that met a preset at first look or at tip, counted or not (Track Record list)
PIT_RANKS_PATH = os.path.join(S.DATA, 'team_ranks_pit.json')
GRADES = ('A+', 'A', 'A-', 'B+', 'B', 'C', 'D')
LEVEL_PTS = {1: 1, 2: 1, 3: 2, 4: 3}
MATE_MPG, MATE_BIG = 20.0, 28.0             # kept for legacy points_v1 (prop_rules.py)
FORM_HI, FORM_LO = 0.7, 0.3
FAV_LO, FAV_HI = -8.5, -4.5
FLIP_ST_LO, FLIP_ST_HI = 0.35, 0.65
START_I = 21                                # gamelogs.json column 21: 1 if started, 0 if bench
SIG_FWD = '2027-01-01'                      # the Signals & Grade v3 forward-test freeze (incl. granular impact): must match SIG_FWD in ui/props_board.js
# #propboard quick-filter presets. Every preset clears a 65%+ season win rate AND beats the no-vig market with positive ROI across both halves
# and all three thirds of the season under the Hybrid T-15 -> T-10 lock.
# Forward tests: pra_3ag_even froze 12/13, 3pm_un_a_soft froze 12/14, line_val_bp froze 12/16, and the four presets added 12/16 evening
# (two of them, pts_am_lean_even and reb_un_am_strong, are still here) froze 12/17. Everything dated 2027-01-02 starts its forward record at 0-0 that day.
MPRESET_FWD = '2026-12-13'
PRESET_FWD_BY = {
    'ctx_un_am_l1': '2027-01-02',               # replaced ctx_am_l1 (Unders only)
    'pts_am_lean_even': '2026-12-17',
    'reb_un_am_strong': '2026-12-17',
    'ra_a_pace': '2027-01-02',                  # replaced ra_un_am_pace (A or better, both sides)
    'ra_bp_ast_l3': '2027-01-02',               # trial preset, replaced ra_un_bp_ast
    '_mkt65': '2027-01-02',                     # the union changed membership 2027-01-02 (see docs/nba-7preset-prereg.md addendum)
    'ra_un_am_strong': '2027-01-02',
    'pts_am_soft_even': '2027-01-02',
    'pra_un_am_lean': '2027-01-02',
    'all_ap_un_val': '2027-01-02',
}
PRESET_BLEND = {'a': 0.0, 'wm': 0.75, 'wp': 0.25}  # zero-fit closing sportsbook blend (must match render_app.py pricing_base)
# Mirror of MPRESETS in ui/props_board.js:
# (id, stat, side, grade pts min, signal tier, agree min, Props Sim level gate (-1 = L1 only, >0 = min level), edge min, edge cap (under), odds range (American, inclusive), soft matchup, line moved with side, L10 pace top-N aligned)
# Edge and odds are read at the stored sportsbook price, every night, as the board shows them. A side with no stored sportsbook price (or a
# non-sportsbook Polymarket quote) has no edge and no odds, so it never meets an edge or odds gate.
FAV, EVEN, WIDE, VAL_ODDS = (-250.0, -115.0), (-125.0, 125.0), (-150.0, 150.0), (-160.0, 115.0)
PRESET_DEFS = (
    # same order as MPRESETS in ui/props_board.js (market groups); ids dated 2027-01-02 in PRESET_FWD_BY are in-sample only before that day
    ('all_ap_un_val',     None,  'u',  7, None,     0,  0, None, None, VAL_ODDS, 0, 0, 0),
    ('ctx_un_am_l1',      None,  'u',  5, 'lean',   0, -1, None, None, VAL_ODDS, 0, 0, 0),
    ('pts_am_soft_even',  'pts', None, 5, None,     0,  0, None, None, EVEN,     1, 0, 0),
    ('pts_am_lean_even',  'pts', None, 5, 'lean',   0,  0, None, None, EVEN,     0, 0, 0),
    ('reb_un_am_strong',  'reb', 'u',  5, 'strong', 0,  0, None, None, VAL_ODDS, 0, 0, 0),
    ('pra_un_am_lean',    'pra', 'u',  5, 'lean',   0,  0, None, None, VAL_ODDS, 0, 0, 0),
    ('pra_3ag_even',      'pra', None, 0, None,     3,  0, None, None, EVEN,     0, 0, 0),
    ('ra_un_am_strong',   'ra',  'u',  5, 'strong', 0,  0, None, None, VAL_ODDS, 0, 0, 0),
    ('ra_a_pace',         'ra',  None, 6, None,     0,  0, None, None, VAL_ODDS, 0, 0, 10),
)
# Retired 2027-01-02 (records rebuilt on v3 before retiring, docs/nba-7preset-prereg.md addenda): 3pm_un_a_soft, line_val_bp, ctx_am_l1, ra_un_am_pace, and the trial ra_un_bp_ast.
# New presets on trial (docs/nba-new-presets-prereg.md): mirror of NPRESETS in ui/props_board.js. Kept OUT of PRESET_DEFS on purpose: that tuple is
# the nba-7preset rule (Plays and the bots) and the combined '_mkt65' record, and these trial presets feed neither. Each has its own record, forward
# from NEW_PRESET_FWD unless PRESET_FWD_BY dates it.
#   mkt        lowest no-vig market chance on this side (p_mkt)
#   mkt_max    highest one. Stands in for the -233 price limit on market-only presets (the record stores a price for the model's side only)
#   s0         lowest share of his games this season that finished on this side of tonight's line (5+ games; a tie is not a hit)
#   start_max  highest share of his last 10 games he started (10+ games)
#   mpg_max    highest minutes a game this season (5+ games)
#   grade      minimum Symmetric Grade v2 points on this side (4 = B+)
#   side       'u' or 'o'; None is either side
#   lvl        minimum Props Sim level, on the model's side
#   agree      minimum signals agreeing with the model on this side (of 5)
#   ast_all    opponent season assists-allowed rank aligned in the top N for the side (1..N for Under, 31-N..30 for Over; PIT)
#   odds       inclusive American odds range at the stored sportsbook price
NEW_PRESET_FWD = '2026-12-23'
NEW_PRESET_DEFS = (
    {'id': 'reb_un_bench', 'stat': 'reb', 'side': 'u', 'soft': 1, 'mkt': 0.55, 'mkt_max': 0.68, 's0': 0.60, 'start_max': 0.50},
    {'id': 'ra_bp_ast_l3', 'stat': 'ra',  'side': None, 'grade': 4, 'lvl': 3, 'ast_all': 6, 'odds': EVEN},
    {'id': 'pr_un_3ag',    'stat': 'pr',  'side': 'u', 'agree': 3, 'odds': VAL_ODDS},
)
SEASON_MIN_GAMES = 5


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


def points(rank, p, mins_delta, form_hr, start_flip=0, team_spread=None, gi_pts=0):
    """(matchup, projection, minutes, form, context, impact, total): signed, positive = Over (Symmetric Grade v3)."""
    m = 0 if rank is None else 2 if rank >= 26 else 1 if rank >= 21 else -2 if rank <= 5 else -1 if rank <= 10 else 0
    pr = LEVEL_PTS[S.level(p)] * (1 if p > 0.5 else -1)
    mi = 0 if mins_delta is None else 2 if mins_delta >= 5 else 1 if mins_delta >= 2 else -2 if mins_delta <= -5 else -1 if mins_delta <= -2 else 0
    fm = 0 if form_hr is None else 1 if form_hr >= FORM_HI else -1 if form_hr <= FORM_LO else 0
    fv = -1 if team_spread is not None and FAV_LO <= team_spread <= FAV_HI else 0
    cx = int(start_flip) + fv
    gi = int(gi_pts)
    return m, pr, mi, fm, cx, gi, m + pr + mi + fm + cx + gi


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


def load_lock_spreads(days):
    """game_id -> home spread at the game's lock (Hybrid T-15 -> T-10), the line the board showed then: ESPN's DraftKings game line
    ('<gid>|<book>|game' in snapshots/<day>/espn.jsonl, the board's prop_board.game_lines source), its last change at or before the lock."""
    out = {}
    for day_s, d in days.items():
        prev = (dt.date.fromisoformat(day_s) - dt.timedelta(days=1)).isoformat()
        ev = defaultdict(list)
        for folder in (prev, day_s):
            for ln in S.snap_read(folder, 'espn.jsonl').splitlines():
                if '|game"' not in ln:
                    continue
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if e.get('k', '').endswith('|game'):
                    ev[e['k'].split('|')[0]].append((e['t'], e.get('v')))
        caps = d.get('game_poll_caps')
        if caps is None:
            caps = {gid: cp for gid, (_, cp) in S.game_locks(day_s, d).items()}
        for gid, g in (d.get('games') or {}).items():
            tip = g[1] if len(g) > 1 else None
            cut = caps.get(str(gid), (tip - S.LOCK_MIN * 60) if tip else None)
            pre = sorted((x for x in ev.get(str(gid), []) if cut and x[0] <= cut), key=lambda z: z[0])
            v = pre[-1][1] if pre else None
            sp = None
            try:
                if v and v[0] not in (None, '') and v[5] not in (None, ''):
                    sp = float(v[0])
            except (TypeError, ValueError, IndexError):
                sp = None
            if sp is not None:
                out[str(gid)] = sp
    return out


PDEF = {d[0]: d for d in PRESET_DEFS}
pre_id = lambda d: d['id'] if isinstance(d, dict) else d[0]
NEW_IDS = tuple(d['id'] for d in NEW_PRESET_DEFS)
ALL_PRESET_DEFS = PRESET_DEFS + NEW_PRESET_DEFS          # everything the Track Record tracks; the nba-7preset rule reads PRESET_DEFS only


def preset_fwd(k):
    """The forward-test start of one preset id (or '_mkt65', the combined row)."""
    return PRESET_FWD_BY.get(k, NEW_PRESET_FWD if k in NEW_IDS else MPRESET_FWD)


GRADE_NAME = {2: 'C', 3: 'B', 4: 'B+', 5: 'A-', 6: 'A', 7: 'A+'}


def load_pit_ranks():
    """Date-keyed pre-game team rankings from data/team_ranks_pit.json (build_team_ranks.py), or None when absent."""
    if not os.path.exists(PIT_RANKS_PATH):
        return None
    try:
        return json.load(open(PIT_RANKS_PATH))
    except Exception:
        return None


def pit_opp_ranks(pit_doc, day_s, opp):
    """Pre-game team ranks for `opp` on `day_s` ({'all': {m: rk}, 'L10': {m: rk}, ...}), or {} when unranked (<5 games or <20 teams)."""
    if not pit_doc or not opp or not day_s:
        return {}
    days_map = pit_doc.get('days') or {}
    through = pit_doc.get('through') or ''
    snap = days_map.get(day_s) or (pit_doc.get('latest') if (through and day_s > through) else None)
    if not snap:
        return {}
    mks = pit_doc.get('metrics') or ['pace', 'defrtg', 'ast', 'paint', 'tpa', 'fta']
    out = {}
    for wk, teams in snap.items():
        arr = (teams or {}).get(opp)
        if arr and len(arr) == len(mks):
            out[wk] = dict(zip(mks, arr))
    return out


def prior_use(prev, s_, line, season):
    """What the new presets read from a player's earlier games (newest first, none from tonight):
    {'o': share of this season's games over the line, 'u': share under it, 'mpg': minutes a game this season, 'st10': share of the last 10 started}.
    Season numbers need SEASON_MIN_GAMES games and st10 needs 10; anything short is None."""
    cur = [x for x in prev if x[1] == season]
    out = {'o': None, 'u': None, 'mpg': None, 'st10': None}
    if len(cur) >= SEASON_MIN_GAMES:
        out['mpg'] = sum(x[S.GI['min']] for x in cur) / len(cur)
        if line is not None and (s_ in S.GI or s_ in S.COMBO):
            vals = [S.gval(x, s_) for x in cur]
            out['o'], out['u'] = sum(v > line for v in vals) / len(cur), sum(v < line for v in vals) / len(cur)
    st = [x[START_I] for x in prev[:10] if len(x) > START_I and x[START_I] is not None]
    if len(st) == 10:
        out['st10'] = sum(st) / 10
    return out


def with_use(ev, row, day, logs):
    """Add prior_use to a grade_eval result. Only the record needs it: grade_eval also runs in the live recorder (prop_rules.py), which plays none of the new presets."""
    if ev is not None:
        ev['use'] = prior_use(logs.before(row['pid'], day), row['stat'], row['line'], logs.cur)
    return ev


def grade_eval(row, day, games, logs, spreads, min_prev=8, opp_outs=None):
    """The grade and Signals of one lean row (no outcome used). None when the player has fewer than min_prev prior games."""
    pid, s_, team = row['pid'], row['stat'], row['team']
    prev = logs.before(pid, day)
    if len(prev) < min_prev:
        return None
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
    g_idx = logs.impact_idx(row, opp, day, opp_outs) if hasattr(logs, 'impact_idx') else None
    gi_pts = GP.granular_grade_pts(s_, g_idx)
    *_, total = points(rank, row['p'], md, form_hr, sf, team_sp, gi_pts=gi_pts)
    if total == 0:
        gr, over_side = 'D', row['p'] > 0.5
    else:
        gr, over_side = grade_of(total), total > 0
    row['_day'] = day
    sg = S.signals(row, None, logs, opp, None, opp_outs=opp_outs)
    ms = sg['model']
    kf = sum(sg[c] == ms for c in S.COUNTED)
    ka = sum(sg[c] is not None and sg[c] != ms for c in S.COUNTED)
    lv_i = S.level(row['p'])
    return {'gr': gr, 'over_side': over_side, 'total': total, 'ms': ms, 'kf': kf, 'ka': ka, 'lv': lv_i, 'tier': S.tier_of(lv_i, kf, ka),
            'rank': rank, 'opp': opp, 'gi': gi_pts, 'g_idx': g_idx}


def side_metrics(row, ev, day_s=None, first_line=None, pit_doc=None):
    """Per side ('o', 'u'): what the presets test, from one lean row (no outcome used). Edge and odds come from a stored sportsbook price only
    (the model's side, excluding S.EXCLUDED_PRICE_BOOKS); a side with no stored sportsbook price gets None for both, so it cannot meet an edge
    or odds gate. first_line (from clock 'f', or row['first_line']) computes `moved`: +1 toward this side, -1 against it, 0 flat/unknown."""
    pm_ = row['p_mkt']
    fair_o = PX.blend(PRESET_BLEND, pm_, row['p'])
    gr_abs = abs(ev['total'])
    use = ev.get('use') or {}                   # the player's earlier games (prior_use), read by NEW_PRESET_DEFS only
    rk = ev.get('rank')                         # opponent rank for this stat: soft matchup is 21+ for an Over, 10 or better for an Under (the board's filter)
    opp_rks = pit_opp_ranks(pit_doc, day_s, ev.get('opp')) if pit_doc else {}
    pace_l10 = opp_rks.get('L10', {}).get('pace') if opp_rks else ev.get('pace_l10')
    ast_all = opp_rks.get('all', {}).get('ast') if opp_rks else ev.get('ast_all')
    if first_line is None:
        first_line = row.get('first_line')
    line = row.get('line')
    out = {}
    for sd_s in ('o', 'u'):
        is_o = sd_s == 'o'
        fair_s = fair_o if is_o else 1.0 - fair_o
        sig_on = ev['ms'] == ('O' if is_o else 'U')
        priced = False
        am_s = edge_s = None
        if sig_on and row.get('price') is not None and row.get('book') not in S.EXCLUDED_PRICE_BOOKS:
            ap = PX.am_p(row['price'])
            if ap is not None:
                priced = True
                am_s = float(str(row['price']).replace('+', ''))
                edge_s = fair_s - ap
        mv = 0 if (first_line is None or line is None or line == first_line) else ((1 if line < first_line else -1) if is_o else (1 if line > first_line else -1))
        out[sd_s] = {'side': sd_s, 'stat': row['stat'], 'sig_on': sig_on, 'gr_pts': gr_abs if (ev['over_side'] == is_o) else 0,
                     'gr': ev['gr'] if ev['over_side'] == is_o else None,
                     'tier': ev['tier'], 'kf': ev['kf'], 'lv': ev['lv'], 'edge': edge_s, 'am': am_s, 'priced': priced,
                     'soft': rk is not None and (rk >= S.RANK_SOFT if is_o else rk <= S.RANK_TOUGH),
                     'moved': mv, 'pace_l10': pace_l10, 'ast_all': ast_all,
                     'mkt': None if pm_ is None else (pm_ if is_o else 1.0 - pm_), 's0': use.get(sd_s), 'mpg': use.get('mpg'), 'st10': use.get('st10')}
    return out


def new_preset_fail(d, sm):
    """preset_fail for one NEW_PRESET_DEFS entry. A number the build does not have (too few games, no market, unranked opp) fails."""
    if sm['stat'] != d['stat']:
        return 'other stat'
    if d['side'] and sm['side'] != d['side']:
        return 'other side'
    if d.get('grade') and sm['gr_pts'] < d['grade']:
        return 'grade fell below ' + GRADE_NAME.get(d['grade'], str(d['grade']))
    if d.get('agree') and (not sm['sig_on'] or sm['kf'] < d['agree']):
        return f"fewer than {d['agree']} signals agree"
    if d.get('lvl') and (not sm['sig_on'] or sm['lv'] < d['lvl']):
        return f"Props Sim fell below L{d['lvl']}"
    if d.get('soft') and not sm['soft']:
        return 'matchup not soft'
    if d.get('ast_all'):
        ark = sm.get('ast_all')
        if ark is None or not (ark >= (31 - d['ast_all']) if sm['side'] == 'o' else ark <= d['ast_all']):
            return f"opp assists allowed outside top {d['ast_all']}"
    lo = lambda k: sm.get(k) is None or sm[k] < d[k] - 1e-9
    if 'mkt' in d and lo('mkt'):
        return f"market chance below {d['mkt'] * 100:g}%"
    if 'mkt_max' in d and (sm.get('mkt') is None or sm['mkt'] > d['mkt_max'] + 1e-9):
        return f"market chance over {d['mkt_max'] * 100:g}% (price too steep)"
    if 's0' in d and lo('s0'):
        return f"season hit rate below {d['s0'] * 100:g}%"
    if 'start_max' in d and (sm.get('st10') is None or sm['st10'] > d['start_max'] + 1e-9):
        return f"started more than {d['start_max'] * 10:g} of his last 10"
    if 'mpg_max' in d and (sm.get('mpg') is None or sm['mpg'] > d['mpg_max'] + 1e-9):
        return f"over {d['mpg_max']:g} minutes a game"
    if d.get('odds'):
        if sm['edge'] is None:
            return 'no stored price, so no edge or odds'
        if not (d['odds'][0] <= sm['am'] <= d['odds'][1]):
            return f"price outside {d['odds'][0]:+.0f} to {d['odds'][1]:+.0f}"
    return None


def preset_fail(pdef, sm):
    """None when the side passes the preset, else the first gate it misses, in plain words (the Track Record shows it)."""
    if isinstance(pdef, dict):
        return new_preset_fail(pdef, sm)
    pid_k, p_stat, p_side, p_gr, p_sig, p_ag, p_lv, p_ed, p_emax, p_odds, p_soft, p_moved, p_pace = (*pdef, 0, 0)[:13]
    if p_stat and sm['stat'] != p_stat:
        return 'other stat'
    if p_side and sm['side'] != p_side:
        return 'other side'
    if p_gr and sm['gr_pts'] < p_gr:
        return 'grade fell below ' + GRADE_NAME.get(p_gr, str(p_gr))
    if p_sig == 'strong' and (not sm['sig_on'] or sm['tier'] != 'strong'):
        return 'signals no longer strong'
    if p_sig == 'lean' and (not sm['sig_on'] or sm['tier'] not in ('strong', 'lean')):
        return 'signals below Lean'
    if p_ag and (not sm['sig_on'] or sm['kf'] < p_ag):
        return f'fewer than {p_ag} signals agree'
    if p_lv == -1 and (not sm['sig_on'] or sm['lv'] != 1):
        return 'Props Sim above L1'
    if p_lv > 0 and (not sm['sig_on'] or sm['lv'] < p_lv):
        return f'Props Sim fell below L{p_lv}'
    if p_soft and not sm['soft']:
        return 'matchup not soft'
    if p_pace:
        prk = sm.get('pace_l10')
        if prk is None or not (prk >= (31 - p_pace) if sm['side'] == 'o' else prk <= p_pace):
            return f'L10 pace outside top {p_pace}'
    if p_moved == 1 and sm.get('moved', 0) != 1:
        return 'line did not move toward this side'
    if (p_ed is not None or p_emax is not None or p_odds) and sm['edge'] is None:
        return 'no stored price, so no edge or odds'
    if p_ed is not None and not (sm['edge'] > 0 and sm['edge'] >= p_ed - 1e-9):
        return 'edge fell below ' + (f'{p_ed * 100:g}%' if p_ed else '0%')
    if p_emax is not None and not sm['edge'] < p_emax - 1e-9:
        return f'edge {p_emax * 100:g}% or more (over the cap)'
    if p_odds and not (p_odds[0] <= sm['am'] <= p_odds[1]):
        return f'price outside {p_odds[0]:+.0f} to {p_odds[1]:+.0f}'
    return None


def preset_matches(row, ev, day_s, first_line=None, pit_doc=None, defs=PRESET_DEFS):
    """Which #propboard quick-filter presets one lean row meets, per side (no outcome used):
    [{'side': 'o'|'u', 'ids': [preset ids], 'edge', 'am', 'priced'}], one entry per side (ids may be empty).
    The default is the 7-preset suite, which is what the nba-7preset rule (prop_rules.py) plays; the record passes ALL_PRESET_DEFS."""
    out = []
    for sm in side_metrics(row, ev, day_s, first_line, pit_doc).values():
        out.append({**sm, 'ids': [pre_id(d) for d in defs if preset_fail(d, sm) is None]})
    return out


def build(days=None, logs=None, spreads=None, clock=None, pit_doc=None):
    """clock: which look is graded, S.CLOCK (the lock, as the board showed it) for the record, 'c' (last look before tip) for the rebuilt view."""
    clock = clock or S.CLOCK
    days = S.load_days() if days is None else days
    logs = S.Logs() if logs is None else logs
    spreads = (load_lock_spreads(days) if clock == S.CLOCK else load_spreads()) if spreads is None else spreads
    pit_doc = load_pit_ranks() if pit_doc is None else pit_doc
    T = lambda: defaultdict(S.Rec)
    allr, side, h1, h2, by_day = T(), defaultdict(S.Rec), T(), T(), defaultdict(T)
    agree, bystat, a3 = defaultdict(S.Rec), defaultdict(S.Rec), defaultdict(S.Rec)
    pr_all, pr_rb, pr_fw, pr_h1, pr_h2, pr_last = T(), T(), T(), T(), T(), T()
    # the Signals tables cut by grade (Track Record filter): only props whose graded side is also the model's side, so the Signals records
    # (model side wins) stay meaningful. grade -> stat -> o|u -> agree bucket, and grade -> stat -> o|u -> day -> Signals tier
    cube_agree = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(S.Rec)))))
    cube_tier = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(S.Rec))))))   # ... -> level -> 'rb' | 'fw' -> tier
    nights = sorted(days)
    half = nights[len(nights) // 2] if nights else None
    last_night = nights[-1] if nights else None   # latest settled night: the Yesterday column on the presets card
    n_rows = 0
    plays = []
    for day_s in nights:
        d = days[day_s]
        ix = {c: i for i, c in enumerate(d['cols'])}
        day = (dt.date.fromisoformat(day_s) - S.EPOCH).days
        games = d.get('games', {})
        first_lines = {(r[ix['game']], r[ix['pid']], r[ix['stat']]): r[ix['line']] for r in d['rows'] if r[ix['clock']] == 'f'}
        for r in d['rows']:
            if r[ix['clock']] != clock or r[ix['y']] is None or r[ix['p']] is None or r[ix['p_mkt']] is None or r[ix['held']]:
                continue
            row = {c: r[i] for c, i in ix.items()}
            if row['y'] == row['line']:
                continue
            pid, s_ = row['pid'], row['stat']
            ev = with_use(grade_eval(row, day, games, logs, spreads), row, day, logs)
            if ev is None:
                continue
            gr, over_side, total, ms, kf, ka, lv_i, tier_s = (ev[k] for k in ('gr', 'over_side', 'total', 'ms', 'kf', 'ka', 'lv', 'tier'))
            over = row['y'] > row['line']
            win = over if over_side else not over
            pm_ = row['p_mkt']
            exp = pm_ if over_side else 1 - pm_
            night = (row['game'], pid)
            same = over_side == (row['p'] > 0.5)
            u = S.units(row.get('price'), win, row.get('book')) if same else None
            if same:
                agree[f'{gr}|{kf}'].add(win, exp, night, u)
                sd_ = 'o' if over_side else 'u'
                lv_ = str(lv_i)
                cube_agree[gr][s_][sd_][lv_][f'{kf}|{ka}'].add(win, exp, night, u)
                cube_tier[gr][s_][sd_][lv_]['fw' if day_s >= SIG_FWD else 'rb'][tier_s].add(win, exp, night, u)
            bystat[f'{gr}|{s_}'].add(win, exp, night, u)
            if gr in ('A+', 'A') and kf == 3:
                a3[s_].add(win, exp, night, u)
            for rec in (allr[gr], side[f'{gr}|{"o" if over_side else "u"}'], (h1 if day_s < half else h2)[gr], by_day[day_s][gr]):
                rec.add(win, exp, night, u)
            fl = first_lines.get((row['game'], pid, s_))
            for m in preset_matches(row, ev, day_s, fl, pit_doc, ALL_PRESET_DEFS):
                sd_s, ids = m['side'], m['ids']
                win_s = over if sd_s == 'o' else not over
                mkt_s = pm_ if sd_s == 'o' else 1.0 - pm_
                px_u = S.units(row['price'], win_s, row.get('book')) if m['priced'] else None
                for pid_k in ids + (['_mkt65'] if any(i in PDEF for i in ids) else []):      # '_mkt65' is the 7-preset suite; a new preset never adds to it
                    for bucket in (pr_all[pid_k], (pr_fw if day_s >= preset_fwd(pid_k) else pr_rb)[pid_k], (pr_h1 if day_s < half else pr_h2)[pid_k], *((pr_last[pid_k],) if day_s == last_night else ())):
                        bucket.add(win_s, mkt_s, night, px_u)
            plays.append([day_s, pid, s_, row['line'], 'o' if over_side else 'u', int(win), None if u is None else round(u, 2), gr, kf if same else None])
            n_rows += 1
    out = lambda dd: {k: v.out() for k, v in sorted(dd.items())}
    pkeys = [d[0] for d in PRESET_DEFS] + ['_mkt65'] + list(NEW_IDS)
    presets_out = {k: {'all': pr_all[k].out(), 'rb': pr_rb[k].out(), 'fw': pr_fw[k].out(), 'h1': pr_h1[k].out(), 'h2': pr_h2[k].out(), 'last': pr_last[k].out()} for k in pkeys}
    return {'t': int(time.time()), 'first': nights[0] if nights else None, 'through': nights[-1] if nights else None, 'n': n_rows, 'half': half,
            'cuts': {'matchup': [5, 10, 21, 26], 'level': LEVEL_PTS, 'minutes': [2, 5], 'form': [FORM_LO, FORM_HI], 'fav': [FAV_LO, FAV_HI], 'flip': [FLIP_ST_LO, FLIP_ST_HI], 'grades': list(GRADES)},
            'grade': out(allr), 'side': out(side), 'agree': out(agree), 'stat': out(bystat), 'a3': out(a3), 'h1': out(h1), 'h2': out(h2),
            'grade_days': {dd: out(a) for dd, a in sorted(by_day.items())},
            'cube_agree': {g_: {st: {sd: {lv: out(x) for lv, x in sorted(b.items())} for sd, b in sorted(a.items())} for st, a in sorted(c.items())} for g_, c in sorted(cube_agree.items())},
            'cube_tier': {g_: {st: {sd: {lv: {w: out(t) for w, t in sorted(x.items())} for lv, x in sorted(b.items())} for sd, b in sorted(a.items())} for st, a in sorted(c.items())} for g_, c in sorted(cube_tier.items())}, 'sig_fwd': SIG_FWD,
            'presets': presets_out, 'mpreset_fwd': MPRESET_FWD, 'preset_fwd_by': {k: preset_fwd(k) for k in pkeys}}, \
        {'t': int(time.time()), 'half': half, 'plays': sorted(plays, key=lambda z: (z[0], z[1]), reverse=True)}


def preset_plays(days, logs, spreads, pit_doc=None):
    """Every prop that met a #propboard preset at the first look or at the lock, and whether the record counted it.
    One row per (night, prop, side, preset): counted = 1 when it is in that preset's record; otherwise `why` says what kept it out."""
    pit_doc = load_pit_ranks() if pit_doc is None else pit_doc
    rows = []
    for day_s in sorted(days):
        d = days[day_s]
        ix = {c: i for i, c in enumerate(d['cols'])}
        games = d.get('games', {})
        day = (dt.date.fromisoformat(day_s) - S.EPOCH).days
        by = defaultdict(dict)
        for r in d['rows']:
            row = {c: r[i] for c, i in ix.items()}
            by[(row['game'], row['pid'], row['stat'])][row['clock']] = row
        pulled = {tuple(k) for k in d.get('pulled', [])}      # on the board earlier, gone at the lock (build_prop_signals.add_lock)

        def look(row, fl):
            if row is None or row['p'] is None or row['p_mkt'] is None:
                return None, {}
            ev = with_use(grade_eval(dict(row), day, games, logs, spreads, 0), row, day, logs)
            return ev, side_metrics(row, ev, day_s, fl, pit_doc)

        for (gid, pid, s_), cl in sorted(by.items(), key=lambda z: (str(z[0][0]), z[0][1], z[0][2])):
            f, c = cl.get('f'), cl.get(S.CLOCK)
            fl = f['line'] if f else None
            ev_f, sm_f = look(f, fl)
            ev_c, sm_c = look(c, fl)
            for sd in ('o', 'u'):
                for pdef in ALL_PRESET_DEFS:
                    at_f = sd in sm_f and preset_fail(pdef, sm_f[sd]) is None
                    at_c = sd in sm_c and preset_fail(pdef, sm_c[sd]) is None
                    if not (at_f or at_c):
                        continue
                    base = c or f
                    y, line = base['y'], base['line']
                    res = None if y is None else 'P' if y == line else 'W' if (y > line) == (sd == 'o') else 'L'
                    why, units = None, None
                    if c is None:
                        why = 'pulled from the board before the lock' if (gid, pid, s_) in pulled else 'first posted after the lock'
                    elif not sm_c:
                        why = 'no market price at the lock'
                    elif not at_c:
                        why = preset_fail(pdef, sm_c[sd])
                        if ev_f and ev_c and ev_f['over_side'] != ev_c['over_side'] and why.startswith('grade'):
                            why = 'grade flipped to the other side'
                    elif len(logs.before(pid, day)) < 8:
                        why = 'fewer than 8 games of history'
                    elif c.get('held'):
                        why = 'held (injury or role check)'
                    elif y is None:
                        why = 'no result (did not play)'
                    elif y == line:
                        why = 'push'
                    elif sm_c[sd]['priced']:
                        u_ = S.units(c['price'], res == 'W', c.get('book'))
                        units = None if u_ is None else round(u_, 2)
                    g = lambda sm: sm[sd]['gr'] if sm else None          # None: the grade points to the other side
                    e = lambda sm: round(sm[sd]['edge'] * 100, 1) if sm and sm[sd]['edge'] is not None else None
                    rows.append([day_s, pre_id(pdef), str(gid), pid, base['player'], base['team'], s_, line, sd, int(why is None), why,
                                 g(sm_f), e(sm_f), g(sm_c), e(sm_c), round(sm_c[sd]['am']) if sm_c and sm_c[sd]['am'] is not None else None, res, units,
                                 f['line'] if f else None, c['line'] if c else None])
    return {'lock_min': S.LOCK_MIN, 'lock_fallback_min': S.LOCK_FALLBACK_MIN,
            'cols': ['day', 'preset', 'game', 'pid', 'player', 'team', 'stat', 'line', 'side', 'counted', 'why',
                     'grade_first', 'edge_first', 'grade_lock', 'edge_lock', 'odds_lock', 'res', 'units', 'line_first', 'line_lock'],
            'games': {dd: {str(k): v[0] for k, v in (days[dd].get('games') or {}).items()} for dd in sorted(days)},
            'rows': rows[::-1]}


def write():
    days, logs, close = S.load_days(), S.Logs(), load_spreads()
    spreads = load_lock_spreads(days)                                        # the spread the board showed at the lock (the record grades the lock)
    rep, plays = build(days, logs, spreads)                                   # the record: the lock, as the board showed it
    rb, _ = build(S.load_days(restate=True), logs, close, 'c')                # rebuilt view: last look before tip, re-priced on today's minutes model
    rep['rebuilt'] = {k: rb[k] for k in ('first', 'through', 'n', 'half', 'grade', 'h1', 'h2', 'presets')}
    rep['lock_min'] = S.LOCK_MIN
    rep['lock_fallback_min'] = S.LOCK_FALLBACK_MIN
    import restate_prop_minutes
    rep['restated'] = restate_prop_minutes.meta()
    for path, obj in ((OUT, rep), (PLAYS, plays), (PRESET_PLAYS, preset_plays(days, logs, spreads))):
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

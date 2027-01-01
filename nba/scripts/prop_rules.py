#!/usr/bin/env python3
"""
Sharp Money V2 Plays rules for NBA props (Jacob's request, 2026-11-25). The NBA prop board's own track record picked two groups that the V2
gates (rule C: fairs within 1 point, Kalshi quoting, 3%+ over the exchange) mostly pass over. This file says, for every prop on tonight's
board, which of those groups it is in, so sharp-money/v2/gates.js (applyRules) can make it a Play at the US book price the board shows.

  nba-sig5   all five counted Signals checks (market no-vig, matchup, minutes, shot volume, form last 10) point the same way as the Vault model
             (build_prop_signals.py, bucket 5|0). Record when the rule was set (prop_signals.json, nights through Nov 24 2026): 20-3 on 23,
             +28.3% ROI; 12-1 (+40.8%) on the nights after the Nov 8 freeze, so only that part is out of sample.
  nba-aplus  an A+ grade (build_prop_grades.py, |points| 7+) on Pts + Reb + Ast, Reb + Ast or Pts + Ast, on the side the grade favours.
             Record when the rule was set (prop_grades.json 'stat', through Nov 24 2026): PRA 21-11 on 32 (+20.3%), RA 16-5 on 21 (+42.3%),
             PA 21-9 on 30 (+21.4%). The stat split was chosen on those same rows: in-sample.
  nba-reb-a  [Retired forward-only 2026-12-19 in gates.js (GATES.NBA_RULEC_RETIRED_SINCE); this file still writes its v1 fields 0..6 because the board contract is frozen and the stored rows keep their record.]
             Rebounds graded A+, A or A- on the Vault model's side (grade side = model side). Record when the rule was set (lean files, the same
             rebuild, Oct 22 - Nov 24 2026): 199-133 on 332, +38.78u, +12.4% ROI on 313 priced (A+ +9.1%, A +14.0%, A- +12.6%). In-sample:
             rebounds were picked because they were positive at every A grade.

  nba-ast-a  Assists graded A- on the over, grade side = model side = over, with 3 or 4 of the 5 signals agreeing (any number against), at the main
             line. Registered 2026-12-03 (docs/nba-ast-a-prereg.md). Record when the rule was set (prop_grade_plays.json, Oct 22 - Dec 2 2026):
             42-11 on 53, +17.6u, +33.2% ROI; 32-8 on 40, +32.7% (the nights from the Nov 8 signals freeze). The slice was picked on these rows: in-sample.

Restated on the capped prop minutes (docs/prop-minutes-fix.md, nights Oct 22 - Dec 6 2026, old to new): nba-sig5 26-7 n 33 (unchanged); nba-aplus 82-50 n 132
(+12.2%) to 64-36 n 100 (+14.0%); nba-reb-a 247-191 n 438 (+5.6%) to 221-169 n 390 (+5.5%); nba-ast-a 42-11 n 53 (+33.2%) to 41-11 n 52 (+31.5%). The
records above are kept as they were written; the rules themselves are unchanged.

Nothing is fitted here: every cut comes from build_prop_signals.py and build_prop_grades.py, which were frozen before the records above were read.
The inputs are the lean recorder's rows for this poll (lean_record.log: line, model chance, no-vig market chance, projected minutes) and the
game logs before tonight (build_prop_signals.Logs, the same point-in-time view the records were rebuilt with).

TEAMMATE OUT (grade part 4) reads the board's injury and lineup tags (Out, Doubtful, Inactive) and each teammate's minutes from
player_projections.json (min0, else last season's), the same as the Props page's live grade column. The rebuilt record counted a teammate as
out when he had no game that night, which knows late scratches, so the live grade can be a notch lower than the rebuild's on a late scratch.

  nba-m6-edge M6 Symmetric Grade v2 (B+, A-, A, A+) on the M6 model's side with 75/25 closing calibrated edge >= 2% at -100 or shorter (price >= 50%),
              max 1 prop per player and capped at 5/night in gates.js (10/night, max 2 per game from Dec 19 2026). Registered 2026-12-10 (docs/nba-m6-edge-prereg.md).

  nba-7preset Forward-only (registered 2026-12-18, docs/nba-7preset-prereg.md): the prop side meets at least one of the 7 #propboard presets (build_prop_grades.PRESET_DEFS, mirrored by
              MPRESETS in ui/props_board.js), judged by build_prop_grades.preset_fail on build_prop_grades.side_metrics, so it matches the board exactly: stored sportsbook price
              for the edge and odds gates, the opponent's L10 pace rank from team_ranks.json, the first lean line of the day (or the last night) for line_val_bp. Held leans are skipped, as
              in the preset record. Which presets matched is written per side (index 10); the nightly cap and the per-player cap live in preset7_config.py / gates.js.

Writes board['rules'] = {'v': 1, 't': poll time, 'rows': {'<game>|<pid>|<stat>': [line, model side, agree, against, grade_v1, grade_v1_side, model_edge, grade_v2, grade_v2_side, p_cal]}}
  Indices 0..6 keep the frozen v1 contract (nba-reb-a). Indices 7..9 carry Symmetric Grade v2 and the 75/25 calibrated probability on the model's side (nba-m6-edge).
  Index 10 (nba-7preset, only on rows that match a preset, else absent): {'o'|'u': {'ids': [preset ids], 'pts': grade points on that side, 'agree': signals agreeing with the side (0 when it is not the model side), 'edge': blended edge at the stored price or None}}; a side priced worse than -233 is dropped (PRESET7_MAX_PRICE_P).
  Only rows in at least one active/legacy rule pre-filter are written, to keep the board small.
"""
import datetime as dt, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_prop_signals as S      # noqa: E402
import build_prop_grades as GR      # noqa: E402
import preset7_config as P7         # noqa: E402,F401  (PRESET7_NIGHTLY_CAP / PRESET7_MAX_PER_PLAYER: the one Python copy)

RULES_V = 1
APLUS_STATS = ('pra', 'ra', 'pa')
REB_GRADES = ('A+', 'A', 'A-')
M6_GRADES = ('A+', 'A', 'A-', 'B+')
M6_PCAL_FLOOR = 0.515       # mathematical floor for p_cal - price.p >= 0.02 with price.p >= 0.50 (with rounding cushion)
AST_AGREE = (3, 4)          # nba-ast-a: 3 or 4 of the 5 counted signals agree with the model (frozen 2026-12-03; retired in gates.js 2026-12-10)
ET = dt.timezone(dt.timedelta(hours=-5))      # the lean files name a night by its ET date; only the date matters, so a fixed offset is enough a few hours either side
OUT_RE = re.compile(r'out|doubt|inactive', re.I)

_LOGS = {'mt': None, 'logs': None}


def _cal_prob(p_mkt, p_mdl, wm=0.75, wp=0.25):
    """Zero-fit convex closing log-odds blend (75% market + 25% M6 model), matching render_app.py pricing_base()."""
    lg = lambda x: math.log(min(max(x, 1e-4), 1.0 - 1e-4) / (1.0 - min(max(x, 1e-4), 1.0 - 1e-4)))
    return 1.0 / (1.0 + math.exp(-(wm * lg(p_mkt) + wp * lg(p_mdl))))


def logs():
    """build_prop_signals.Logs, rebuilt only when gamelogs.json or player_projections.json changes (it reads the whole season)."""
    mt = tuple(os.path.getmtime(os.path.join(S.DATA, f)) for f in ('gamelogs.json', 'player_projections.json'))
    if _LOGS['mt'] != mt:
        _LOGS['logs'], _LOGS['mt'] = S.Logs(), mt
    return _LOGS['logs']


def night(tip):
    return (dt.datetime.fromtimestamp(tip, ET).date() - S.EPOCH).days


def roster_mins(proj):
    """team -> [(pid, minutes a game)] from player_projections.json, as the Props page reads it (min0, else last season's mpg)."""
    out = {}
    for t, v in (proj.get('teams') or {}).items():
        out[t] = [(int(pl['id']), pl.get('min0') or pl.get('last_mpg') or 0) for pl in v.get('players') or []]
    return out


def live_pit_doc():
    """data/team_ranks.json (the file the board reads its ranks from) in the shape build_prop_grades.pit_opp_ranks expects, so tonight's L10 pace rank is the live one."""
    try:
        d = json.load(open(os.path.join(S.DATA, 'team_ranks.json')))
    except Exception:
        return None
    # the file lists its metrics as {'k': 'pace', 'l': 'Pace', 'h': ...} (the board's labels); older copies and tests list bare keys. Read either.
    # Reading the dicts as keys raised TypeError on every poll from Dec 19 2026 1:52 PM Central, so no poll carried rules and no M6 Edge or 7 Presets play locked.
    mk = [m.get('k') if isinstance(m, dict) else m for m in (d.get('metrics') or ['pace', 'defrtg', 'ast', 'paint', 'tpa', 'fta'])]
    mk = [k for k in mk if isinstance(k, str) and k]
    if not mk:
        return None
    latest = {}
    for t, v in (d.get('teams') or {}).items():
        for w in ('all', 'L5', 'L10', 'L15'):
            m = v.get(w)
            if m and all(k in m and m[k] for k in mk):
                latest.setdefault(w, {})[t] = [m[k][0] for k in mk]
    return {'metrics': mk, 'through': '0000-00-00', 'days': {}, 'latest': latest} if latest else None


def preset_sides(k, v, m, L, spreads, first_line, pit_doc, opp_outs=None):
    """{'o'|'u': {'ids', 'pts', 'edge'}} for the sides of one lean that meet a preset, using the board's own preset code (build_prop_grades). {} when none or the lean is held."""
    if m.get('held') or v[3] is None or v[6] is None:
        return {}
    day = night(m['tip'])
    row = {'game': m['game'], 'pid': int(m['pid']), 'stat': m['stat'], 'team': m.get('team'), 'line': v[0], 'p': v[3], 'p_mkt': v[6], 'min': v[7],
           'starter': v[8] if len(v) > 8 else None, 'price': v[9] if len(v) > 9 else None, 'book': v[10] if len(v) > 10 else None}
    ev = GR.grade_eval(row, day, {m['game']: [m.get('matchup') or '']}, L, spreads, opp_outs=opp_outs)
    if ev is None:
        return {}
    day_s = (S.EPOCH + dt.timedelta(days=day)).isoformat()
    out = {}
    for sm in GR.preset_matches(row, ev, day_s, first_line, pit_doc):
        if sm['ids']:
            if sm['priced'] and not P7.price_ok(GR.PX.am_p(sm['am'])):      # price cap: worse than -233 does not play (gates.js re-checks the logged price)
                continue
            out[sm['side']] = {'ids': sm['ids'], 'pts': sm['gr_pts'], 'agree': sm['kf'] if sm['sig_on'] else 0, 'edge': None if sm['edge'] is None else round(sm['edge'], 4)}
    return out


def evaluate(lrows, lmeta, status, roster, L, spreads=None, first_lines=None, pit_doc=None):
    """{lean key: [line, model side, agree, against, grade_v1, grade_v1_side, model edge, grade_v2, grade_v2_side, p_cal]} for leans in a rule group.
    lrows / lmeta: lean_record.log output. status: pid -> injury / lineup tag. roster: roster_mins(). L: Logs. spreads: {game_id: home_spread}."""
    out = {}
    spreads = spreads or {}
    first_lines = first_lines or {}
    for k, v in lrows.items():
        m = lmeta.get(k) or {}
        if not m or m.get('stat') is None:
            continue
        line, p, p_mkt, mins = v[0], v[3], v[6], v[7]
        if p is None or p_mkt is None:                      # the records only count rows with a model chance and a no-vig market chance
            continue
        mt, team, pid, s_ = m.get('matchup') or '', m.get('team'), int(m['pid']), m['stat']
        a, h = (mt.split(' @ ') + [None])[:2] if ' @ ' in mt else (None, None)
        opp = h if team == a else a if team == h else None
        opp_outs = [q for q, _ in roster.get(opp, []) if OUT_RE.search(status.get(q) or '')] if opp else []
        day = night(m['tip'])
        row = {'pid': pid, 'stat': s_, 'line': line, 'p': p, 'p_mkt': p_mkt, 'min': mins, '_day': day}
        sg = S.signals(row, None, L, opp, None, opp_outs=opp_outs)
        ms = sg['model']
        sig5 = ('market', 'matchup', 'minutes', 'opp', 'form')     # frozen Sharp Money V2 nba-sig5 / nba-ast-a contract
        kf = sum(sg[c] == ms for c in sig5)
        ka = sum(sg[c] is not None and sg[c] != ms for c in sig5)
        prev = L.before(pid, day)
        p_cal_o = _cal_prob(p_mkt, p)
        p_cal = round(p_cal_o if ms == 'O' else 1.0 - p_cal_o, 4)
        if len(prev) < 8:                                   # build_prop_grades.py grades a player only with 8+ earlier games
            gr, gs, gr2, gs2 = None, None, None, None
        else:
            g = L.grp.get(pid)
            rank = L.rank(opp, g, s_, day) if g and s_ in S.RANK_STATS and opp else None
            l5 = prev[:5]
            md = (mins - sum(x[S.GI['min']] for x in l5) / 5) if mins is not None and len(l5) == 5 else None
            mo = [mp for q, mp in roster.get(team, []) if q != pid and mp >= GR.MATE_MPG and OUT_RE.search(status.get(q) or '')]
            *_, total = GR.points_v1(rank, p, md, mo)
            gr, gs = (GR.grade_of(total), 'O' if total > 0 else 'U') if total else ('D', ms)
            # Symmetric Grade v3 (incl. granular 10-man impact) for nba-m6-edge
            l10 = [S.gval(x, s_) for x in prev[:10]] if s_ in S.GI or s_ in S.COMBO else []
            form_hr = (sum(val > line for val in l10) / 10) if len(l10) == 10 and all(val is not None for val in l10) else None
            starter = v[8] if len(v) > 8 else None
            sf = GR.starter_flip(starter, prev)
            home_sp = spreads.get(str(m.get('game')))
            team_sp = (home_sp if team == h else -home_sp) if home_sp is not None and h is not None else None
            g_idx = L.granular_idx(pid, opp, s_, day=day, opp_outs=opp_outs) if hasattr(L, 'granular_idx') and opp else None
            gi_pts = GR.GP.granular_grade_pts(s_, g_idx)
            *_, total2 = GR.points(rank, p, md, form_hr, sf, team_sp, gi_pts=gi_pts)
            gr2, gs2 = (GR.grade_of(total2), 'O' if total2 > 0 else 'U') if total2 else ('D', ms)
        in_v1 = (kf == 5 or (gr == 'A+' and s_ in APLUS_STATS) or (s_ == 'reb' and gr in REB_GRADES and gs == ms)
                 or (s_ == 'ast' and gr == 'A-' and gs == 'O' and ms == 'O' and kf in AST_AGREE))
        in_m6 = (gr2 in M6_GRADES and gs2 == ms and p_cal >= M6_PCAL_FLOOR)
        p7 = preset_sides(k, v, m, L, spreads, first_lines.get(k), pit_doc, opp_outs=opp_outs)
        if in_v1 or in_m6 or p7:
            edge = round((p - p_mkt) if ms == 'O' else (p_mkt - p), 4)   # model edge: the model's chance of its side minus the no-vig market's
            out[k] = [line, ms, kf, ka, gr, gs, edge, gr2, gs2, p_cal] + ([p7] if p7 else [])
    return out


def attach(board, lrows, lmeta, now, first_lines=None):
    """Add board['rules'] for this poll. Never raises into the recorder: a failure leaves the board without rules (no rule plays this poll)."""
    import pricing as PX
    proj = json.load(open(os.path.join(S.DATA, 'player_projections.json')))
    spreads = {str(g['id']): float(g['spread']) for g in (board.get('games') or []) if g.get('spread') is not None}
    board['rules'] = {'v': RULES_V, 't': now, 'rows': evaluate(lrows, lmeta, PX.status_from_board(board), roster_mins(proj), logs(), spreads=spreads,
                                                                            first_lines=first_lines, pit_doc=live_pit_doc())}
    return board['rules']

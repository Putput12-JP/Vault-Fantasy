#!/usr/bin/env python3
"""
Props simulation record: the live, like-for-like score of the minutes model against playing it out 10,000 and 50 games at a time.

Backtest (build_sim_challenger.py, docs/sim-challenger.md) scored these on last season's prices. This is the same comparison on this
season's props, recorded before tip and settled from the box score, for the Track Record page. Nothing here is a bet and nothing here changes
a price.

  log(board, now)   -> (rows, meta) for Day.record('psim', ...), called by snapshot.py after each poll, for games within WINDOW_H of tip.
                       One row per priced prop on pts / reb / ast / 3pm:  key  gid|pid|stat
                       [line, mu, p_exact, p_10k, p_50, p_price, price_src]
                         line     the main line: the sportsbook line most books agree on, else a pick'em app's (Underdog / Sleeper / PrizePicks)
                         mu       the minutes model's mean for the player in that game (pricing.Pricer.mu_for, with the injury report applied)
                         p_exact  P(over line), the Player Props page's model probability (closed form, calibrated)
                         p_10k    the same distribution played 10,000 times, share over the line, through the same calibration
                         p_50     played 50 times (a fixed draw per prop), smoothed (k+.5)/(N+1), through the same calibration
                         p_price  the over chance in the price at that line (vig removed), or null for a flat line with no price
  record(...)       -> per tip day, per game, per stat: log loss and Brier sums for each variant, against the box score.

Biggest gap record: the Props Simulation page headlines one prop per game, the priced prop where the model's chance differs most from the price.
gap_pick() makes that choice from the recorded rows the way the page does, and record_all() settles it, so the page's headline gets a record.
It is where-to-look, not a bet: it is scored on hit rate against the chance in the price (vig removed), never on profit, because no stake or
payout is recorded. A prop with no price (a flat pick'em line) is never the biggest gap; the page calls that one Strongest lean and it is not tracked.

Held props (the roster guard, or a returning player) are recorded too, with meta 'held' = the reason (added 2026-10-20, before any regular-season
pick was settled). The page headlines the Biggest gap among a game's shown players whether or not the guard holds the team, so the record has to see the
same props or the headline pick goes unrecorded (that happened on opening night: every team in the first three games was held and 0 rows were saved).
The guard still decides what counts as a model comparison: held props are left out of the log-loss and Brier sums (`score`) and are only used to choose and
settle the Biggest gap pick, which carries 'held' so the page can mark it. A held pick is where-to-look, never a bet.

Vault chance (added 2026-11-05, VERSION 2): the price's over chance moved VAULT_W of the way toward the model's, on the log-odds scale. The Nov 5
audit (4,561 regular-season props, Oct 21 to Nov 4) found the price beat the model alone (log loss 0.683 vs 0.693) and that the model's 60%+ calls landed
well short. Weight fitted on Oct 21 to 29 and checked on Oct 30 to Nov 4: the fit half's best weight was 0 (price alone), the check half's 0.2 to 0.4.
0.15 costs +0.0002 log loss on the fit half and saves 0.0007 on the check half, so it is a small, forward-tested nudge, not a claimed edge. A prop with no
price has no Vault chance (None): there is nothing to anchor to. It is scored live as column 12 of the per-stat sums, on the priced props.

Gap tiers (VERSION 2): per stat, the priced props split by the gap between the model's chance of its side and the price's chance of that side
(GAP_TIERS: behind the price, under 3, 3 to 7, 7 to 12, 12+ points), each [n, model side won, wins the price expected, sum p(1-p)], so the page can show
"calls like this" with the price's expectation beside it. Held props are left out, as in `score`.

Scoring: a prop is void when the player did not play or the stat lands exactly on the line. Sums are kept per game so the page can cluster the
standard error by game, as the backtest did. A row is scored from the last pre-tip record, so a prop that moved is judged on its final price.
"""
import math, os, sys, zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

WINDOW_H = 3                          # a prop is recorded from this many hours before tip: lineups and injuries have mostly settled
STATS = ['pts', 'reb', 'ast', '3pm']
STAT_BOX = {'pts': 'points', 'reb': 'rebounds', 'ast': 'assists', '3pm': 'threePointFieldGoalsMade'}
COUNT = {'reb', 'ast', '3pm'}
N_BIG, N_SMALL = 10000, 50
SHOWN = 5                             # the page lists each team's five highest-minute players, and picks the biggest gap among them
NCOL = 13                             # per game per stat: n, ll x3, brier x3, then the priced subset: n, market ll, ll x3, Vault chance ll
VERSION = 3                           # 2 (2026-11-05): Vault chance column + gap tiers + Vault chance on Biggest gap picks. 3 (2026-11-05): confidence levels and challengers
                                      # (conf_ladder.py, per game 'c'). ledger.py rescans every stored day on a change
VAULT_W = 0.15                        # see the module doc: the model's share of the Vault chance, on the log-odds scale
GAP_TIERS = (0, .03, .07, .12)        # tier 0 = model behind the price (gap < 0), then under 3, 3 to 7, 7 to 12, 12+ points


def _lg(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def vault(p_model, p_price):
    """The Vault chance of the same side both are quoted for: the price moved VAULT_W of the way toward the model, in log odds. None without a price."""
    if p_price is None or p_model is None:
        return None
    return 1 / (1 + math.exp(-((1 - VAULT_W) * _lg(p_price) + VAULT_W * _lg(p_model))))


def gap_tier(gap):
    return sum(gap >= c for c in GAP_TIERS)


NOT_A_LINE = {'Polymarket'}           # Polymarket lists a ladder of thresholds (every 5 points, every 2 rebounds), not one line; its rungs are never the main line
LINE_FIRST = 'Pinnacle'               # when sportsbooks disagree on the line, the sharpest book's line wins the tie


def modal_line(rows):
    """The line most rows agree on. A tie goes to the line Pinnacle posts, then to a line that carries a two-sided price, then to the lower line.
    (Before 2026-10-26 a tie went to the lowest line alone, which let a Polymarket rung win whenever one sportsbook posted a prop: 4.5 points for a
    player the books had at 10.5, 1.5 rebounds for one at 6.5.)"""
    cnt, first, priced = {}, set(), set()
    for r in rows:
        cnt[r['line']] = cnt.get(r['line'], 0) + 1
        if r['n'] == LINE_FIRST:
            first.add(r['line'])
        if r['p'] is not None:
            priced.add(r['line'])
    return sorted(cnt, key=lambda k: (-cnt[k], k not in first, k not in priced, k))[0]


def _book_rows(rows, skip=()):
    import pricing as PX
    out = []
    for r in rows or []:
        if r[0] in skip:
            continue
        po, pu = PX.am_p(r[2]), PX.am_p(r[3])
        if r[1] is not None and po is not None and pu is not None:
            out.append({'n': r[0], 'line': r[1], 'p': po / (po + pu)})
    return out


def main_line(e, board=None):
    """(line, p_over from the price or None, source) for one board prop: sportsbooks first, then the pick'em apps.
    Polymarket's threshold ladder is not a sportsbook line and is left out (NOT_A_LINE).
    Sportsbooks are e['books'] (DraftKings, Pinnacle) AND e['shop'] (FanDuel, BetMGM, BetRivers, bet365, Caesars, Fanatics): all of them vote on the
    line, except shop rows whose feed is stale on `board` (pricing.src_stale, matching priceRow on the page). The price is the books' no-vig chance
    at that line as before; only when none of e['books'] posts the line does it come from e['shop'], so the consensus is unchanged."""
    import pricing as PX
    ok, now = (board or {}).get('src_ok'), (board or {}).get('t')
    bk = _book_rows(e.get('books'), NOT_A_LINE)
    sh = _book_rows([r for r in (e.get('shop') or []) if not PX.src_stale(r[0], ok, now)])
    if bk or sh:
        line = modal_line(bk + sh)
        at = [x for x in bk if x['line'] == line] or [x for x in sh if x['line'] == line]
        return line, sum(x['p'] for x in at) / len(at), 'books'
    pk = []
    for r in e.get('pk', []):
        if r[1] is None:
            continue
        po, pu = (PX.am_p(r[2]) if r[2] is not None else None), (PX.am_p(r[3]) if r[3] is not None else None)
        pk.append({'n': r[0], 'line': r[1], 'p': po / (po + pu) if po is not None and pu is not None else None})
    if pk:
        line = modal_line(pk); at = [x for x in pk if x['line'] == line]
        pr = next((x['p'] for x in at if x['p'] is not None), None)
        return line, pr, 'pickem'
    return None


def draws_over(rng, stat, mu, var, line, n):
    """Share of n simulated games over the line: gamma-Poisson for counts (Poisson when var <= mu), Normal for points (rounded, as games are)."""
    if stat in COUNT:
        if var <= mu * 1.0001:
            lam = np.full(n, mu)
        else:
            lam = rng.gamma(mu * mu / (var - mu), (var - mu) / mu, size=n)
        x = rng.poisson(lam)
    else:
        x = np.round(rng.normal(mu, math.sqrt(var), size=n))
    return float((x > line).mean())


def log(board, now, mu_of=None):
    """Rows and meta for every priced prop whose game tips within WINDOW_H. mu_of(key), when given, may return a mean to use in place of the model's
    (repair_main_line.py rebuilds a row at the right line with the mean the recorder had)."""
    rows, meta = {}, {}
    if not board or not board.get('games') or not board.get('props'):
        return rows, meta
    import pricing as PX
    pr = PX.Pricer(example=bool(board.get('example')))
    games = {str(g['id']): g for g in board['games']}
    outs, status, cache = PX.outs_from_board(board), PX.status_from_board(board), {}
    for e in board['props']:
        s = e['s']
        g = games.get(str(e['g']))
        if s not in STATS or not g or not (now < g['tip'] <= now + WINDOW_H * 3600):
            continue
        try:
            ml = main_line(e)
            if not ml:
                continue
            line, p_price, src = ml
            P = (board.get('players') or {}).get(str(e['p'])) or (board.get('players') or {}).get(e['p'])
            team = P[1] if P else None
            m = pr.mu_for(int(e['p']), s, g, cache, outs, team, status)
            if not m or not (m['min'] > 0):
                continue
            hold = pr.roster_hold(m['team'], g, status, cache, m.get('src')) or pr.returning_hold(int(e['p']), m['team'], g)
            mu, ex = m['mu'], m['extra']
            kk = f"{e['g']}|{e['p']}|{s}"
            if mu_of and mu_of(kk) is not None:
                mu = mu_of(kk)
            v0, v1, v2, v3 = pr.PR['variance'][s]
            var = max(.25, v0 + v1 * mu + v2 * mu * mu + (v3 * ex if v3 else 0))
            seed = zlib.crc32(f"{e['g']}|{e['p']}|{s}".encode())            # fixed per prop, so an unchanged input records an unchanged row
            big = draws_over(np.random.default_rng(seed), s, mu, var, line, N_BIG)
            k50 = round(draws_over(np.random.default_rng(seed + 1), s, mu, var, line, N_SMALL) * N_SMALL)
            k = f"{e['g']}|{e['p']}|{s}"
            rows[k] = [line, round(mu, 3), round(pr.cal(s, pr.p_over_raw(s, mu, line, ex)), 4), round(pr.cal(s, min(max(big, 1e-4), 1 - 1e-4)), 4),
                       round(pr.cal(s, (k50 + .5) / (N_SMALL + 1)), 4), None if p_price is None else round(p_price, 4), src]
            meta[k] = {'game': str(e['g']), 'tip': g['tip'], 'matchup': f"{g['away']} @ {g['home']}", 'pid': int(e['p']), 'player': P[0] if P else str(e['p']),
                       'team': m['team'], 'stat': s, 'kind': 'psim', 'min': round(m['min'], 1)}
            if hold:                                                          # recorded, tagged: the page headlines held props too (see the module doc)
                meta[k]['held'] = hold['why']
        except Exception as ex_:                                              # one prop's failure never stops the recorder
            PX.row_error(f"psim {e.get('g')}|{e.get('p')}|{s}", ex_)
    return rows, meta


def _ll(p, over):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return -math.log(p if over else 1 - p)


def score(rows, bx):
    """Per stat NCOL sums for one game. rows: {pid_stat: (row, meta)}. bx: {pid: {stat: value}} from ledger.box. Void props are skipped."""
    per = {s: [0.0] * NCOL for s in STATS}
    for (pid, s), (row, m) in rows.items():
        st = bx.get(int(pid))
        if not st:
            continue
        line, mu, pe, p10, p50, pm, src = row
        y = st.get(STAT_BOX[s], 0)
        if y == line:
            continue
        over = y > line
        a = per[s]
        a[0] += 1
        for i, p in enumerate((pe, p10, p50)):
            a[1 + i] += _ll(p, over)
            a[4 + i] += (p - (1 if over else 0)) ** 2
        if pm is not None:
            a[7] += 1
            a[8] += _ll(pm, over)
            for i, p in enumerate((pe, p10, p50)):
                a[9 + i] += _ll(p, over)
            a[12] += _ll(vault(pe, pm), over)
    return per


def tiers(rows, bx):
    """Per stat, per gap tier (GAP_TIERS): [n, model side won, wins the price expected, sum p(1-p)] over the priced props. Void props are skipped."""
    per = {s: [[0, 0, 0.0, 0.0] for _ in range(len(GAP_TIERS) + 1)] for s in STATS}
    for (pid, s), (row, m) in rows.items():
        line, mu, pe, p10, p50, pm, src = row
        st = bx.get(int(pid))
        if pm is None or not st:
            continue
        y = st.get(STAT_BOX[s], 0)
        if y == line:
            continue
        over = pe >= .5
        p_side, q = (pe, pm) if over else (1 - pe, 1 - pm)
        t = per[s][gap_tier(p_side - q)]
        t[0] += 1
        t[1] += (y > line) == over
        t[2] += q
        t[3] += q * (1 - q)
    return per


def gap_pick(rows):
    """The page's Biggest gap for one game, from its recorded rows. rows: {(pid, stat): (row, meta)}.
    Eligible: priced props of each team's SHOWN highest-minute players among the players recorded (meta 'min', as first recorded). The model's side is the side it
    gives more than 50%; the gap is the model's chance for that side minus the price's chance for it. Returns the pick, or None."""
    by_team = {}
    for (pid, s), (row, m) in rows.items():
        if m.get('min') is not None:
            by_team.setdefault(m['team'], {})[m['pid']] = m['min']
    shown = {(t, pid) for t, mins in by_team.items() for pid, _ in sorted(mins.items(), key=lambda kv: (-kv[1], kv[0]))[:SHOWN]}
    best = None
    for (pid, s), (row, m) in rows.items():
        line, mu, pe, p10, p50, pm, src = row
        if pm is None or (m['team'], m['pid']) not in shown:
            continue
        over = pe >= .5
        p_side, p_mkt = (pe, pm) if over else (1 - pe, 1 - pm)
        key = (p_side - p_mkt, -STATS.index(s), -m['pid'])
        if best is None or key > best[0]:
            best = (key, {'pid': m['pid'], 'player': m['player'], 'team': m['team'], 'stat': s, 'side': 'over' if over else 'under', 'line': line,
                          'mu': mu, 'p': round(p_side, 4), 'pm': round(p_mkt, 4), 'v': round(vault(p_side, p_mkt), 4), **({'held': m['held']} if m.get('held') else {})})
    return best[1] if best else None


def settle_gap(pick, bx):
    """Result of one pick against the box score: W, L, P (landed on the line) or D (did not play, props void). Returns (result, actual)."""
    st = bx.get(int(pick['pid']))
    if not st:
        return 'D', None
    y = st.get(STAT_BOX[pick['stat']], 0)
    if y == pick['line']:
        return 'P', y
    return ('W' if (y > pick['line']) == (pick['side'] == 'over') else 'L'), y


LOCK_MIN = 90                         # the Biggest gap pick of a game is fixed this many minutes before tip, from the rows recorded up to then
PICK_KEYS = ('pid', 'player', 'team', 'stat', 'side', 'line', 'mu', 'p', 'pm', 'v', 'held', 'lock', 'late')


def lock_t(tip):
    return tip - LOCK_MIN * 60


def _games(root, now, since, L, games):
    """game -> {'meta', 'last': rows as last recorded before tip, 'lock': rows as of the lock time, 'first': each prop's first row}, every row
    {(pid, stat): (row, meta)}. Props whose series has no value before tip are left out. No settle wait here: callers decide."""
    G = {}
    for k, x in L.load_src(root, 'psim', since).items():
        m = x['meta']
        if not m or (games and not games(str(m['game']))):
            continue
        ser = [(t, v) for t, v in sorted(x['series']) if v is not None and t < m['tip']]
        if not ser:
            continue
        e = G.setdefault(m['game'], {'meta': m, 'last': {}, 'lock': {}, 'first': {}})
        key = (m['pid'], m['stat'])
        e['last'][key] = (ser[-1][1], m)
        e['first'][key] = (ser[0][1], m)
        at = [v for t, v in ser if t <= lock_t(m['tip'])]
        if at:
            e['lock'][key] = (at[-1], m)
    return G


def locked_pick(e):
    """The game's Biggest gap, fixed at lock_t(tip): chosen from each prop's last row recorded by then. When no prop had a row by then (the recorder or the
    prices came late) it is chosen from each prop's first row instead and carries late=1, so the page can say it locked late. None when nothing qualifies."""
    tip = e['meta']['tip']
    pick = gap_pick(e['lock'] or e['first'])
    if not pick:
        return None
    return {**pick, 'lock': lock_t(tip), **({} if e['lock'] else {'late': 1})}


def record_all(root, now, prev, prev_gap, rescan_days, games, L, locks=None):
    """Per tip day: (psim_days, gap_days). psim_days is each final game's last pre-tip prop probabilities scored against the box score
    (see the module doc). gap_days is the Biggest gap pick of each final game, locked LOCK_MIN minutes before tip (locked_pick) and settled from the same
    box score. A pick already in prev_gap with a lock is never chosen again, only re-settled (a box score can be corrected). `locks`, when passed a dict,
    is filled with {game: pick} for every game in the window whose lock time has passed, settled or not, so the page can show the pick before the game.
    L is the ledger module, passed in because ledger imports this module. Days outside the rescan window are kept."""
    days, gap_days = dict(prev or {}), dict(prev_gap or {})
    since = L.tip_day(now - rescan_days * 86400)
    frozen = {g['game']: g for gs in (prev_gap or {}).values() for g in gs if g.get('lock')}
    per_day, gap_per_day = {}, {}
    try:                                                                  # confidence levels (conf_ladder.py): game logs are only needed by two challengers
        import conf_ladder as CL
        try:
            logs = CL.Logs()
        except Exception as ex_:
            logs = None
            print('conf ladder: no game logs, minutes and combined challengers skipped:', ex_, flush=True)
    except Exception:
        CL = None
    for gid, e in _games(root, now, since, L, games).items():
        m = e['meta']
        pick = {k: frozen[gid][k] for k in PICK_KEYS if k in frozen[gid]} if gid in frozen else locked_pick(e) if now >= lock_t(m['tip']) else None
        if pick and 'v' not in pick and pick.get('pm') is not None:       # a pick locked before VERSION 2: its Vault chance from its own stored p and pm
            pick['v'] = round(vault(pick['p'], pick['pm']), 4)
        if locks is not None and pick:
            locks[gid] = {'game': gid, 'matchup': m['matchup'], 'tip': m['tip'], **pick}
        if now < m['tip'] + L.SETTLE_AFTER_S:
            continue
        bx = L.box(root, gid)
        if bx is None:
            continue
        if pick:
            res, y = settle_gap(pick, bx)
            gap_per_day.setdefault(L.tip_day(m['tip']), []).append({'game': gid, 'matchup': m['matchup'], 'tip': m['tip'], **pick, 'y': y, 'r': res, **({'replay': 1} if m.get('replay') else {})})
        clean = {k: v for k, v in e['last'].items() if not v[1].get('held')}      # the minutes-model comparison keeps to props the roster guard trusts
        per = score(clean, bx)
        if not any(v[0] for v in per.values()):
            continue
        tt = tiers(clean, bx)
        cl = CL.score_game(clean, bx, logs, STAT_BOX) if CL else None
        entry = {'game': gid, 'matchup': m['matchup'], 'tip': m['tip'], 's': {s: [round(x, 4) for x in v] for s, v in per.items() if v[0]},
                 't': {s: [[a[0], a[1], round(a[2], 3), round(a[3], 3)] for a in v] for s, v in tt.items() if any(a[0] for a in v)}, **({'c': cl} if cl else {}), **({'replay': 1} if m.get('replay') else {})}   # replay: filled in after the fact (replay_polls.py)
        per_day.setdefault(L.tip_day(m['tip']), []).append(entry)
    for d, gs in per_day.items():
        days[d] = sorted(gs, key=lambda g: g['tip'])
    for d, gs in gap_per_day.items():
        gap_days[d] = sorted(gs, key=lambda g: g['tip'])
    return days, gap_days


HELD_KEEP_DAYS = 14        # prop rows are kept for this many tip days; older days keep only their sums (the file is read every poll)


def record_held(root, now, prev, rescan_days, games, L):
    """Per tip day: the props the roster guard (or another hold) kept out of the bets, settled from the box score, as a group of their own.

    Held props are priced and shown but never logged as shadow bets (ledger.log), and `score` leaves them out of the model comparison, so before this
    the box scores of a held game settled hundreds of priced props that no record showed (opening night 2026-10-20: all six teams held, 3 Biggest gap picks
    were the only settled props). This is the same last pre-tip psim row for each, the model's side (the side it gives 50% or more, as the Biggest gap pick
    does), the price's chance for that side (vig removed; null for a flat pick'em line), and the box score. It is not a bet record: no stake or payout is
    recorded, so it is judged on hit rate against what the price expected and against what the model expected, never on profit. It stays out of the
    season record, the GO / WATCH verdicts, and a signal's 50-bet promotion count (none of those read it).
    Row: [player, team, stat, line, 'o'|'u' the model's side, model chance for that side, price chance for that side or null, 'books'|'pickem',
          actual or null (did not play), 'W'|'L'|'P'|'D' (P: landed on the line, D: did not play, void), why held]
    Covers the four stats the props simulation prices (pts, reb, ast, 3pm) on each prop's main line; other markets are not recorded per game."""
    days = dict(prev or {})
    since = L.tip_day(now - rescan_days * 86400)
    G = {}
    for k, x in L.load_src(root, 'psim', since).items():
        m = x['meta']
        pre = [v for t, v in sorted(x['series']) if v is not None and m and t < m['tip']]
        if not m or not m.get('held') or not pre or now < m['tip'] + L.SETTLE_AFTER_S or (games and not games(str(m['game']))):
            continue
        e = G.setdefault(m['game'], {'meta': m, 'rows': []})
        e['rows'].append((pre[-1], m))
    per_day = {}
    for gid, e in G.items():
        bx = L.box(root, gid)
        if bx is None:
            continue
        m0 = e['meta']
        sc = (L.box_meta(root, gid).get('score')) or {}
        why = {}
        out, tot = [], {'n': 0, 'W': 0, 'L': 0, 'P': 0, 'D': 0, 'pn': 0, 'pw': 0, 'pe_price': 0.0, 'pe_model': 0.0, 'pv': 0.0, 'an': 0, 'aw': 0, 'ae_model': 0.0}
        for row, m in sorted(e['rows'], key=lambda r: (r[1]['team'], -(r[1].get('min') or 0), r[1]['player'], STATS.index(r[1]['stat']))):
            line, mu, pe, p10, p50, pm, src = row
            over = pe >= .5
            p_side = pe if over else 1 - pe
            pm_side = None if pm is None else (pm if over else 1 - pm)
            st = bx.get(int(m['pid']))
            y = st.get(STAT_BOX[m['stat']], 0) if st else None
            res = 'D' if y is None else 'P' if y == line else 'W' if (y > line) == over else 'L'
            out.append([m['player'], m['team'], m['stat'], line, 'o' if over else 'u', round(p_side, 3), None if pm_side is None else round(pm_side, 3), src, y, res, m['held']])
            tot['n'] += 1
            tot[res] += 1
            why[m['held']] = why.get(m['held'], 0) + 1
            if res in ('W', 'L'):
                tot['an'] += 1
                tot['aw'] += res == 'W'
                tot['ae_model'] += p_side
                if pm_side is not None:
                    tot['pn'] += 1
                    tot['pw'] += res == 'W'
                    tot['pe_price'] += pm_side
                    tot['pv'] += pm_side * (1 - pm_side)
                    tot['pe_model'] += p_side
        entry = {'game': gid, 'matchup': m0['matchup'], 'tip': m0['tip'], 'score': [sc[a] for a in (m0['matchup'].split(' @ ')) if a in sc], 'sum': {k: round(v, 3) if isinstance(v, float) else v for k, v in tot.items()}, 'why': why,
                 'rows': out}
        if m0.get('replay'):
            entry['replay'] = 1                          # replayed from stored prices after the fact (replay_polls.py), not logged live
        per_day.setdefault(L.tip_day(m0['tip']), []).append(entry)
    for d, gs in per_day.items():
        days[d] = sorted(gs, key=lambda g: g['tip'])
    keep = L.tip_day(now - HELD_KEEP_DAYS * 86400)
    for d in days:
        if d < keep:
            days[d] = [{k: v for k, v in g.items() if k != 'rows'} for g in days[d]]
    return days


def record(root, now, prev, rescan_days, games, L):
    """psim_days alone (kept for callers that do not want the Biggest gap record)."""
    return record_all(root, now, prev, None, rescan_days, games, L)[0]


if __name__ == '__main__':
    # smoke test on the example board: log one game as if it tipped in an hour, score it against made-up results
    import json, random
    d = json.load(open(os.path.join(HERE, '..', 'data', 'prop_board.json')))['example']
    g = d['games'][0]
    rows, meta = log(d, g['tip'] - 3600)
    print(len(rows), 'props recorded for', g['away'], '@', g['home'])
    for k in list(rows)[:5]:
        print(k, rows[k], meta[k]['player'])
    random.seed(1)
    bx = {}
    for k, (row, m) in ((k, (rows[k], meta[k])) for k in rows):
        bx.setdefault(m['pid'], {})[STAT_BOX[m['stat']]] = max(0, round(row[1] + random.gauss(0, row[1] ** .5)))
    per = score({(meta[k]['pid'], meta[k]['stat']): (rows[k], meta[k]) for k in rows}, bx)
    for s, v in per.items():
        if v[0]:
            print(s, 'n', int(v[0]), 'll exact/10k/50', [round(x / v[0], 3) for x in v[1:4]])

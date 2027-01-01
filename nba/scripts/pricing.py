#!/usr/bin/env python3
"""
The Player Props page's pricing, in Python, so the recorder can log what the page would show (the shadow ledger)
without a browser. It must match ui/projections.template.html number for number: same projection (Minutes Lab
minutes x rate + usage cascade, then prop model v2's adjustments), same distribution, calibration, market blend,
fees and gates. `python3 nba/scripts/pricing.py --check` prices the example board and prints rows to compare with
the page.

One addition the page shares (applyOuts in the template): players listed Out on the injury report or Inactive on
NBA.com's lineups get 0 minutes, and their minutes go to teammates by the Minutes Lab's rule (in proportion to
minutes, same-position players NB times more). The page does this for any team the viewer has not edited.
"""
import json, math, os, re, sys
import consensus as CE
import granular_props as GP
import minutes_gbm as MG
import minutes_gp2 as GP2
import rotation_minutes as RM

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', 'data')
sys.path.insert(0, HERE)

EDGE_MIN = 0.03
PK_BE = 0.5425               # pick'em break-even per pick on standard 5- and 6-pick flex entries (flat-payout lines)
COMBO = {'pra': ['pts', 'reb', 'ast'], 'pr': ['pts', 'reb'], 'pa': ['pts', 'ast'], 'ra': ['reb', 'ast']}
COUNT = {'reb', 'ast', '3pm'}


class Pricer:
    def __init__(self, D=None, PR=None, MS=None, example=False):
        import render_app
        self.D = D or json.load(open(os.path.join(DATA, 'player_projections.json')))
        self.PR = PR or render_app.pricing()
        ms = MS or json.load(open(os.path.join(DATA, 'model_state.json')))
        self.MS_all = ms
        self.DDF = self.MT = None                      # shot-diet matchup term (docs/matchup-live.md): diet_defense.json + matchup_terms.json
        try:
            self.DDF = json.load(open(os.path.join(DATA, 'diet_defense.json')))
            self.MT = json.load(open(os.path.join(DATA, 'matchup_terms.json')))
        except (OSError, ValueError):
            self.DDF = self.MT = None
        try:
            self.ROTM = json.load(open(os.path.join(DATA, 'rotation_minutes_model.json')))     # rotation-minutes shadow (docs/rotation-minutes-shadow.md), never priced
        except (OSError, ValueError):
            self.ROTM = None
        try:
            self.TA = json.load(open(os.path.join(DATA, 'team_allowance.json')))      # team-level indices for points and rebounds (build_team_allowance.py)
        except (OSError, ValueError):
            self.TA = None
        self.GI = GP.load_gi()                         # factorized 10-man player impact (build_granular_impact.py)
        self.GT = GP.load_gterms()                     # OOS-calibrated per-stat granular slopes (build_granular_terms.py)
        self.state = ms.get('example' if example else 'live') if ms else None
        if self.state and isinstance(self.state.get('players'), dict):
            # A null player record, or a null field in one, means "not known": the same as absent. Left in, one such player made every ledger poll
            # fail for 27 hours (Oct 19 to 20, 2026: ms was null), so no game got minutes, simulation or settlement rows.
            pl = self.state['players']
            for k in [k for k, v in pl.items() if not isinstance(v, dict)]:
                del pl[k]
            for v in pl.values():
                for f in [f for f, x in v.items() if x is None]:
                    del v[f]
        self.MM = (ms or {}).get('minutes') if self.state and any((v or {}).get('ms') for v in self.state['players'].values()) else None
        self.example = example
        self.cand_override = {}          # (team, game id) -> [player ids]: tests feed the backtest's own candidates
        self.NB = self.D['rebalance']['same'] / self.D['rebalance']['other']
        self.pidx = {p['id']: (t, p) for t, T in self.D['teams'].items() for p in T['players']}

    # ── Minutes Lab ──────────────────────────────────────────────────────────────────────────
    def mins(self, team, outs=()):
        """Default minutes, then each Out player set to 0 with his minutes rebalanced (setMin, balance on)."""
        T = self.D['teams'][team]
        m = {p['id']: p['min0'] for p in T['players']}
        for pid in outs:
            p = next((x for x in T['players'] if x['id'] == pid), None)
            if not p or m[pid] == 0:
                continue
            delta = m[pid]
            m[pid] = 0
            for _ in range(4):
                if abs(delta) <= .05:
                    break
                pool = [q for q in T['players'] if q['id'] != pid and m[q['id']] > 0 and (m[q['id']] < 48 if delta > 0 else True)]
                w = [m[q['id']] * (self.NB if q['grp'] == p['grp'] else 1) for q in pool]
                W = sum(w)
                if not W:
                    break
                moved = 0
                for q, wi in zip(pool, w):
                    nv = max(0, min(48, m[q['id']] + delta * wi / W))
                    moved += nv - m[q['id']]
                    m[q['id']] = nv
                delta -= moved
        return m

    def project(self, team, m):
        T = self.D['teams'][team]
        present = [p for p in T['players'] if m[p['id']] > 0]
        out = [p for p in T['players'] if p['min0'] >= 10 and m[p['id']] == 0]
        res = {}
        for p in T['players']:
            mu = {}
            for s in ('pts', 'reb', 'ast', '3pm', 'stl', 'blk'):
                v = m[p['id']] * p['rate'][s]
                c = self.D['cascade'].get(s)
                if c and c.get('use') and out and m[p['id']] > 0:
                    vs = sum(o['min0'] * o['rate'][s] for o in out if o['grp'] == p['grp'])
                    vo = sum(o['min0'] * o['rate'][s] for o in out if o['grp'] != p['grp'])
                    avg = sum(q['rate'][s] for q in present) / max(1, len(present))
                    rel = p['rate'][s] / avg if avg > 0 else 1
                    b = c['beta']
                    v += m[p['id']] / 48 * (b[0] * vs + b[1] * vo + b[2] * vs * rel + b[3] * vo * rel)
                mu[s] = max(0, v)
            res[p['id']] = mu
        return res

    # ── prop model v2 ────────────────────────────────────────────────────────────────────────
    def matchup_idx(self, pid, opp, s):
        """The player's shot-diet matchup index for a stat (docs/matchup-volume-test.md, point in time as the Matchups page builds it), or None.
        3pm: his 3-point mix (corner, above the break) against the opponent's 3-point allowance. ast: his assist-location mix against the opponent's
        assists allowed by location. Fractions (0.10 = ten percent softer than the league)."""
        dd, mt = self.DDF, self.MT
        if not dd or not mt or not mt.get('enabled') or s not in (mt.get('stats') or {}) or not opp or s not in ('3pm', 'ast'):
            return None
        P, tm = dd['players'].get(str(pid)), dd['teams'].get(opp)
        if not P or not tm:
            return None
        if s == '3pm':
            z = P['zone']
            s3 = z['c3'] + z['ab3']
            if P['fga'] < 50 or s3 < 0.05:
                return None
            return (z['c3'] * tm['zone']['c3'][2] + z['ab3'] * tm['zone']['ab3'][2]) / s3 / 100.0
        sh = P.get('ast_share')
        if not sh or P['ast'] < 30:
            return None
        return sum(sh[k] * tm['ast'][k][2] for k in ('rim', 'smid', 'lmid', 'c3', 'arc3')) / 100.0

    def matchup_x(self, pid, opp, s):
        """beta x index, the fraction added to 1 inside the clip, or None. 3pm and ast: a player's own mix (matchup_idx). pts and reb: the opponent's team-level
        allowance (data/team_allowance.json), one slope per index (points use two)."""
        mt = self.MT
        if not mt or not mt.get('enabled') or not opp:
            return None
        cfg = (mt.get('stats') or {}).get(s)
        if not cfg:
            return None
        if 'team_terms' in cfg:
            row = ((self.TA or {}).get('teams') or {}).get(opp)
            if not row or any(row.get(t['index']) is None for t in cfg['team_terms']):       # a file from before an index existed: no term, never a KeyError
                return None
            return sum(t['beta'] * row[t['index']] for t in cfg['team_terms'])
        idx = self.matchup_idx(pid, opp, s)
        return None if idx is None else cfg['beta'] * idx

    def matchup_term(self, pid, opp, s, mu):
        """Stat-unit term: mu x (clip(1 + x) - 1). The frozen slopes in data/matchup_terms.json; 0 when off or undefined."""
        if self.example or not self.MT:
            return 0.0
        x = self.matchup_x(pid, opp, s)
        if x is None:
            return 0.0
        lo, hi = self.MT.get('clip', [0.7, 1.3])
        return mu * (min(hi, max(lo, 1 + x)) - 1)

    def opp_gi_env(self, opp, outs=None, status=None, cache=None):
        """5-man minutes-weighted active opponent granular environment (docs/granular-impact.md).
        Excludes opponent players listed Out/Doubtful/Inactive and rebalances remaining rotation minutes via self.mins()."""
        if not opp or not self.GI or opp not in (self.D.get('teams') or {}):
            return None
        out_set = set(outs.get(opp, ())) if isinstance(outs, dict) else set(outs or ())
        if status:
            tm_ids = {p['id'] for p in self.D['teams'][opp]['players']}
            for pid, stt in status.items():
                if pid in tm_ids and stt in GP.OUT_STATUS:
                    out_set.add(pid)
        key = ('gi_env', opp, frozenset(out_set))
        if cache is not None and key in cache:
            return cache[key]
        m = self.mins(opp, sorted(out_set))                    # id order, as the page: the rebalance depends on it
        env = GP.opp_env(self.GI['by_id'], m, env_mean=self.GI.get('env_mean'))
        if cache is not None:
            cache[key] = env
        return env

    def granular_idx(self, pid, opp, s, env=None, rate=None):
        """Granular 10-man matchup index for (pid, opp, stat), positive = favors Over."""
        if not self.GI or not opp:
            return None
        e = env if env is not None else self.opp_gi_env(opp)
        if not e:
            return None
        dp = ((self.DDF or {}).get('players') or {}).get(str(pid))
        return GP.granular_idx(s, e, diet_p=dp, rate=rate, lb=self.GI.get('lb'))

    def granular_term(self, pid, opp, s, mu, env=None, rate=None):
        """Stat-unit granular impact adjustment: mu * (clip(1 + beta * idx) - 1); 0 when example/off/undefined."""
        if self.example or not self.GI or not self.GT or not self.GT.get('enabled') or not opp or not (mu > 0):
            return 0.0
        e = env if env is not None else self.opp_gi_env(opp)
        if not e:
            return 0.0
        dp = ((self.DDF or {}).get('players') or {}).get(str(pid))
        return GP.granular_term(s, mu, e, self.GT, diet_p=dp, rate=rate, lb=self.GI.get('lb'))

    def mu_extra(self, pid, stat, g, cache, outs, team, status, starters=None):
        """The extra-stat projection the xstat record logs (steals, turnovers): minutes tonight x the player's Minutes Lab rate for the stat, and the matchup term on it.
        Returns {'min', 'mu0', 'mt', 'gt'} or None. The page projects the extras through its own path; this is the number the forward read scores the term on."""
        if stat not in ('stl', 'tov', 'blk') or not team or not g:
            return None
        gm = self.game_minutes(team, g, status or {}, cache, starters=starters) if self.MM else {}
        G = gm.get(pid)
        pl = self.pidx.get(pid)
        rate = ((pl[1] or {}).get('rate') or {}).get(stat) if pl else None
        if not G or rate is None or not (G['min'] > 0):
            return None
        mu0 = G['min'] * rate
        opp = g['away'] if team == g['home'] else g['home'] if team == g['away'] else None
        env = self.opp_gi_env(opp, outs=outs, status=status, cache=cache)
        return {'min': G['min'], 'mu0': mu0, 'mt': self.matchup_term(pid, opp, stat, mu0),
                'gt': self.granular_term(pid, opp, stat, mu0, env=env)}

    def v2_terms(self, team, p, s, mu, mn, g, opp_env=None):
        zero = {'opp': 0, 'pace': 0, 'market': 0, 'shooting': 0, 'season': 0, 'home': 0, 'b2b': 0, 'bias': 0, 'matchup': 0, 'granular': 0}
        st = self.state
        if not self.PR.get('stacker') or not st or not g or not (mn > 0):
            return zero
        opp = g['away'] if team == g['home'] else g['home'] if team == g['away'] else None
        gt = self.granular_term(p['id'], opp, s, mu, env=opp_env, rate=p.get('rate'))
        if s not in self.PR['stacker']:                       # stats with no stacker (the extra markets): matchup + granular impact terms
            return dict(zero, matchup=self.matchup_term(p['id'], opp, s, mu), granular=gt)
        T, O, P = st['teams'].get(team), opp and st['teams'].get(opp), st['players'].get(str(p['id'])) or {}
        home = 1 if team == g['home'] else 0
        b2b = 1 if T and T.get('last') and g['tip'] - T['last'] < 30 * 3600 else 0
        pace = (T['pace'] + O['pace'] - st['lg_pace']) / T['pace'] if T and O and st.get('lg_pace') else 1
        mkt = 1
        if g.get('total') is not None and g.get('spread') is not None and T and T.get('pts'):
            mkt = (g['total'] / 2 + (-g['spread'] if home else g['spread']) / 2) / T['pts']
        oppF = O['def'][p['grp']][s] if O and O.get('def', {}).get(p['grp']) else 1
        rate = p['rate'][s]
        sr = P.get('sr')
        struct = mn * (sr[0] if s == 'pts' else sr[1]) - mu if sr and s in ('pts', '3pm') else 0
        z = P.get('szn')
        season = mn * ((z['S'][s] + 200 * rate) / (z['M'] + 200) - rate) if z and z.get('season') == st['season'] and z['M'] > 0 else 0
        f = [mu * (oppF - 1), mu * (pace - 1), mu * (mkt - 1), struct, season, mu * (home - .5), mu * b2b, mu, 1]
        c = [x * b for x, b in zip(f, self.PR['stacker'][s])]
        return {'opp': c[0], 'pace': c[1], 'market': c[2], 'shooting': c[3], 'season': c[4], 'home': c[5], 'b2b': c[6], 'bias': c[7] + c[8],
                'matchup': self.matchup_term(p['id'], opp, s, mu), 'granular': gt}

    # ── tonight's minutes: minutes model v2 on the backtest's own state (build_prop_model_v2.walk) ─────────
    def game_minutes(self, team, g, status, cache, starters=None):
        """{pid: {'min', 'rate', 'pos', 'mu'}} for the team's players who have minutes state with this team, exactly
        as the backtest projected them: EWMA minutes + minutes model v2 (vacated minutes, blowout from the spread,
        back-to-back), the candidates rescaled to team_min, then per-minute rate x minutes plus the usage cascade.
        status: pid -> injury / lineup status; Out and Doubtful are out (as in the backtest), Inactive too.
        starters: optional collection of confirmed starting player ids for this team (used by GP2/v3 inside gp2_m6)."""
        st_set = frozenset(int(x) for x in starters) if starters else None
        key = ('gm', team, str(g['id']), st_set)
        if key in cache:
            return cache[key]
        M, P, tip = self.MM, self.state['players'], g['tip']
        S = lambda a: P.get(str(a)) or {}
        out = {a: 1.0 for a, stt in status.items() if stt in ('Out', 'Doubtful', 'Inactive')}
        rot = {int(a): v['ms'] for a, v in P.items() if v.get('ms') and v['ms'][3] == team and v['ms'][0] >= M['rot_min']
               and v['ms'][4] >= tip - M['rot_days'] * 86400}
        roster = {x['id'] for x in self.D['teams'].get(team, {}).get('players', [])}
        roster |= {int(a) for a, v in P.items() if v.get('ms') and v['ms'][3] == team and v['ms'][4] >= tip - 30 * 86400}
        cand_given = self.cand_override.get((team, str(g['id'])))
        cand = [a for a in (cand_given if cand_given is not None else sorted(roster))
                if S(a).get('ms') and S(a)['ms'][3] == team and S(a).get('r') and a not in out]
        tl = (self.state.get('team_last') or {}).get(team)
        b2b = 1.0 if tl and tip - tl < 30 * 3600 else 0.0
        sp = g.get('blow_spread', g.get('spread'))       # tests pass the backtest's game-model margin here
        blow = max(0.0, abs(sp) - 6.0) if sp is not None else 0.0
        info = {a: (S(a)['ms'][0], S(a)['ms'][1], S(a)['ms'][2], S(a)['r']) for a in cand}      # pid -> (minutes, starter prob, position, rates)

        def project(ids):
            pm = {}
            for a in ids:
                m, stt, pos, _ = info[a]
                vs = sum(q[0] * out.get(b, 0) for b, q in rot.items() if b != a and q[2] == pos)
                vo = sum(q[0] * out.get(b, 0) for b, q in rot.items() if b != a and q[2] != pos)
                share, starter = m / 48.0, stt >= 0.5
                x = [vs, vo, vs * share, vo * share, blow if starter else 0.0, 0.0 if starter else blow, b2b, b2b * share, 1.0]
                pm[a] = max(0.0, min(48.0, m + sum(b * v for b, v in zip(M['beta'], x))))
            return pm

        def rescale(pm):
            tot = sum(pm.values())
            if tot > 0 and len(pm) >= 7:
                f = M['team_min'] / tot
                return {a: min(48.0, v * f) for a, v in pm.items()}, f
            return dict(pm), 1.0

        pm, f = rescale(project(list(info)))              # the backtest's path: only players with minutes history on this team
        cache[('stretch', team, str(g['id']))] = f
        labs = set()
        top = max(pm.values(), default=0.0)
        if cand_given is None and not self.example and (len(pm) < self.HOLD_MIN_PLAYERS or top >= self.HOLD_MAX_MIN or f >= self.HOLD_MAX_STRETCH):
            # The roster guard holds this team (roster_hold). Its minutes were spread over the few players the model knows, so the Lakers' four
            # known players sat at 2.56x (Luka and Reaves at 48) while eleven arrivals had no minutes. Players with no history on this team
            # (moved in, rookies) join with the Minutes Lab's estimate, flagged 'lab', and the whole rotation is rescaled together. Every prop
            # of a held team is already never a Bet, Lean or edge, so this changes what is shown, not what is tracked; teams the guard lets
            # through keep the backtest's path above, unchanged. The guard keeps its own reading (players known, top, stretch) below.
            cache[('forced', team, str(g['id']))] = {'n': len(pm), 'top': round(top, 1), 'stretch': round(f, 2)}
            start = {x.lower() for x in (self.D['teams'].get(team, {}).get('starters') or {}).values()}
            for x in self.D['teams'].get(team, {}).get('players', []):
                if x['id'] in info or x['id'] in out or not (x['min0'] > 0):
                    continue
                info[x['id']] = (x['min0'], 1.0 if x['name'].lower() in start else 0.0, x['grp'], (S(x['id']).get('r') or x['rate']))
                labs.add(x['id'])
            pm, _ = rescale(project(list(info)))
        cache[('labs', team, str(g['id']))] = {a: {'base': info[a][0], 'stt': info[a][1], 'pos': info[a][2]} for a in labs}
        v2min = dict(pm)                                  # v2's own minutes, kept for the Minutes record's v2 column
        gp = self.gp_minutes(team, g, status, cache, v2min)         # docs/minutes-bakeoff-results.md: priced from 2026-10-29, replaces v2's minutes for the players it covers
        for a, v in gp.items():
            if a in pm:
                pm[a] = v['min']
        for a, nm in self.blend_minutes(team, g, {a: v for a, v in pm.items() if a not in gp}).items():       # early-season blend (docs/early-minutes-blend-test.md): v2's correction, so only for players GP does not cover
            pm[a] = min(48.0, max(0.0, nm))
        pool = dict(pm)                                    # the pool's conditional minutes (GP / v2 / blend), kept for the Lab's chance-of-playing view
        if self.PROP_MIN_MODE == 'gp2_m6':
            for a, v in self.gp2_m6_minutes(team, g, status, cache, v2min, starters=st_set).items():
                if a in pm:
                    pm[a] = v
        elif self.PROP_MIN_MODE in ('scenario', 'cap'):
            for a, v in self.prop_minutes(team, g, status, cache, v2min).items():
                if a in pm:
                    pm[a] = v if self.PROP_MIN_MODE == 'scenario' else min(pm[a], v + self.PROP_MIN_CAP)      # the cap only ever lowers GP's number
        present = [info[a][3] for a in info]
        res = {}
        for a in info:
            pos, rates, mu = info[a][2], info[a][3], {}
            for st_ in ('pts', 'reb', 'ast', '3pm'):
                rate, c = rates[st_], M['cascade'].get(st_)
                if c and c['use']:
                    vs = sum(S(b)['pg'][st_] for b in out if S(b).get('pg') and b != a and b in rot and rot[b][2] == pos)
                    vo = sum(S(b)['pg'][st_] for b in out if S(b).get('pg') and b != a and b in rot and rot[b][2] != pos)
                    avg = sum(q[st_] for q in present) / len(present) if present else 0
                    rel = rate / avg if avg > 0 else 1.0
                    bb = c['beta']
                    mu[st_] = max(0.0, pm[a] * rate + pm[a] / 48.0 * (bb[0] * vs + bb[1] * vo + bb[2] * vs * rel + bb[3] * vo * rel))
                else:
                    mu[st_] = max(0.0, pm[a] * rate)
            res[a] = {'min': pm[a], 'min_pool': pool[a], 'min_v2': v2min[a], 'rate': rates, 'pos': pos, 'mu': mu, 'lab': a in labs, 'base': info[a][0], 'stt': info[a][1],
                      'p_plays': gp[a]['p_plays'] if a in gp else None, 'p_rot': gp[a]['p_rot'] if a in gp else None}
        cache[key] = res
        return res

    def gp_minutes(self, team, g, status, cache, v2):
        """{pid: {'min', 'p_plays', 'p_rot'}}: the bake-off's GP (docs/minutes-bakeoff-results.md). Conditional minutes from the GBM (v2's number for a
        player the GBM does not score), P(plays) from the rotation model, and the pool rescaled so its EXPECTED minutes (P x minutes) sum to the
        rotation model's T (239.67). Minutes are still 'if he plays', which is what a prop needs; the rescale only stops the pool from spreading
        minutes over players who do not dress. Empty (v2 stays) in the preseason, in the example, without either shadow's state, or with fewer
        than 7 players scored."""
        key = ('gp', team, str(g['id']))
        if key in cache:
            return cache[key]
        cache[key] = {}
        if self.example or not self.ROTM or (g or {}).get('season_type') == 1:
            return {}
        rt, gb = self.game_minutes_rot(team, g, status, cache), self.game_minutes_gbm(team, g, status, cache)
        if not rt or not gb or len(rt) < 7:
            return {}
        ids = sorted(rt)
        cm = RM.rescale([(rt[a]['p_plays'], gb[a] if a in gb else v2.get(a, rt[a]['min'])) for a in ids], self.ROTM['T'])
        cache[key] = {a: {'min': v, 'p_plays': rt[a]['p_plays'], 'p_rot': rt[a]['p_rot']} for a, v in zip(ids, cm)}
        return cache[key]

    # ── prop minutes: "if he plays", given who is out + confirmed starting five (docs/minutes-m6-signals-grades-v2.md) ──
    PROP_MIN_MODE = 'gp2_m6'            # 'gp2_m6' = 80% GP2_soft50 + 20% v3; 'cap' = GP capped at scenario + PROP_MIN_CAP; 'scenario' = scenario alone; 'gp' = pool-stretched GP (one-line rollbacks)
    STRETCH_B = {'pts': 0.78, 'reb': -0.28, 'ast': 0.73, '3pm': 0.39}   # fitted once on 2024-25 starters at cap 3.0 (docs/prop-minutes-fix.md); active only in 'cap' mode
    PROP_MIN_CAP = 3.0                  # minutes. Active only in 'cap' rollback mode
    PROP_MIN_MAX_U = 4                  # most Questionable teammates weighed per team (by minutes); the rest are counted as playing
    PROP_MIN_SOFT_ALPHA = 0.50          # dampened soft-normalization strength toward ROTM['T'] inside gp2_m6
    PROP_MIN_SOFT_LO = 0.92             # soft-normalization clamp floor
    PROP_MIN_SOFT_HI = 1.08             # soft-normalization clamp ceiling
    PROP_MIN_V3_W = 0.20                # blend weight on game_minutes_v3 inside gp2_m6 (80% GP2_soft50 + 20% v3)

    def prop_minutes(self, team, g, status, cache, v2):
        """{pid: minutes if he plays} for the players the raw minutes GBM scores, else {} (v2 stays).
        The GBM counts every non-Out teammate as playing. For each Questionable teammate u with P(plays) = q, the GBM is re-run with u Out, and
        a player's minutes move by (1 - q) x (his minutes with u out - his minutes with everyone in). First order: interactions between two
        Questionable teammates are ignored. A Questionable player's own number is conditional on him playing (his own row is not weighed).
        No rescale to a team total anywhere: the old GP number spread the minutes of low-P(plays) players over everyone at once
        (Podziemski 32.1 raw, 38.6 priced on 2026-12-07). v2's number is returned for no player here; the caller keeps it for players the GBM skips."""
        key = ('pmin', team, str(g['id']))
        if key in cache:
            return cache[key]
        cache[key] = {}
        if self.example or (g or {}).get('season_type') == 1:
            return {}
        base = self.game_minutes_gbm(team, g, status, cache)
        if len(base) < 7:
            return {}
        gbp = ((self.state or {}).get('gbm') or {}).get('players') or {}
        qs = []
        for a, stt in status.items():
            if stt == 'Questionable' and a in base:
                q = GP2.q_plays(stt, (gbp.get(str(a)) or [None] * 6)[5], None)
                if q is not None and q < 1:
                    qs.append((base[a], a, q))
        qs = [x for x in sorted(qs, reverse=True)[:self.PROP_MIN_MAX_U]]
        move = {a: 0.0 for a in base}
        for _, u, q in qs:
            alt = self.game_minutes_gbm(team, g, {**status, u: 'Out'}, {})
            for a, m0 in base.items():
                if a != u and a in alt:
                    move[a] += (1.0 - q) * (alt[a] - m0)
        cache[key] = {a: max(0.0, min(48.0, m + move[a])) for a, m in base.items()}
        return cache[key]

    def gp2_m6_minutes(self, team, g, status, cache, v2, starters=None):
        """{pid: minutes if he plays} from M6 (80% GP2_soft50 + 20% v3, docs/minutes-m6-signals-grades-v2.md):
        1. GP2 conditional minutes (GBM + confirmed starting five when posted; NaN default-left splits pre-lineup).
        2. First-order Questionable teammate weighting (top PROP_MIN_MAX_U by minutes, frozen GP2.q_plays).
        3. Dampened soft-normalization toward ROTM['T'] using C3 p_plays (alpha = 0.50, clamped [0.92, 1.08]).
        4. 80/20 blend with game_minutes_v3 (using the same confirmed starting five when posted).
        Returns {} in example mode, preseason, or when GP2 scores fewer than 7 players (pool/v2 stays)."""
        st_set = frozenset(int(x) for x in starters) if starters else None
        key = ('gp2_m6', team, str(g['id']), st_set)
        if key in cache:
            return cache[key]
        cache[key] = {}
        if self.example or (g or {}).get('season_type') == 1:
            return {}
        base = self.game_minutes_gp2(team, g, status, cache, starters=st_set)
        if len(base) < 7:
            return {}
        gbp = ((self.state or {}).get('gbm') or {}).get('players') or {}
        qs = []
        for a, stt in status.items():
            if stt == 'Questionable' and a in base:
                q = GP2.q_plays(stt, (gbp.get(str(a)) or [None] * 6)[5], None)
                if q is not None and q < 1:
                    qs.append((base[a], a, q))
        qs = sorted(qs, reverse=True)[:self.PROP_MIN_MAX_U]
        move = {a: 0.0 for a in base}
        for _, u, q in qs:
            alt = self.game_minutes_gp2(team, g, {**status, u: 'Out'}, {}, starters=st_set)
            for a, m0 in base.items():
                if a != u and a in alt:
                    move[a] += (1.0 - q) * (alt[a] - m0)
        scen = {a: max(0.0, min(48.0, m + move[a])) for a, m in base.items()}
        rt = self.game_minutes_rot(team, g, status, cache) if self.ROTM else {}
        soft_f = 1.0
        if rt and self.ROTM:
            exp_sum = sum((rt[a]['p_plays'] if a in rt else 0.85) * m for a, m in scen.items())
            if exp_sum > 0:
                soft_f = max(self.PROP_MIN_SOFT_LO, min(self.PROP_MIN_SOFT_HI, 1.0 + self.PROP_MIN_SOFT_ALPHA * (self.ROTM['T'] / exp_sum - 1.0)))
        gp2_soft = {a: max(0.0, min(48.0, m * soft_f)) for a, m in scen.items()}
        v3 = self.game_minutes_v3(team, g, status, cache, starters=st_set)
        w = self.PROP_MIN_V3_W
        out = {a: max(0.0, min(48.0, (1.0 - w) * m + w * v3[a])) if a in v3 else m for a, m in gp2_soft.items()}
        cache[key] = out
        return out

    # ── roster guard (docs/moved-players-results.md) ───────────────────────────────────────────────────────
    HOLD_MIN_PLAYERS, HOLD_MAX_MIN, HOLD_MAX_STRETCH = 8, 44.0, 1.10

    def roster_hold(self, team, g, status, cache, src=None, starters=None):
        """None, or why a prop is held: priced and shown, but never a Bet / Lean, an edge, a pick'em leg or a shadow bet.
        The page's rosterHold is the same rule. Measured in the backtest (2022-24 and 2025-26, see
        docs/moved-players-results.md): with 7 or fewer players projected, or anyone projected at 44+ minutes, the
        team's minutes run 2 to 4 too high.
          team    the minutes model projects fewer than HOLD_MIN_PLAYERS of the team's players, or someone at HOLD_MAX_MIN+, or the
                    rescale to team_min stretched everyone by HOLD_MAX_STRETCH or more (the model is missing a big share of the
                    rotation: new arrivals with no history here). Backtest 2025-26: starters (34+ projected) run 2.7
                    minutes high at stretch 1.10-1.12, 3.4 at 1.12-1.15, 4.9 at 1.15-1.25, 9.3 at 1.25+; 1.10 holds 19% of team-games.
          player  src 'lab': no minutes history with his current team (moved in, or a rookie), so his minutes come from
                  the Minutes Lab's estimate, which the backtest never scored. Clears after his first game for the team.
          preseason  every preseason game: the model was never tested there (starters rest, rotations are random).
                  The shadow ledger still logs these, into its separate preseason record."""
        if self.example or not self.MM or not team or not g:
            return None
        if g.get('season_type') == 1:      # preseason: never tested; on 2026-10-03 a starter projected 42 minutes played 17
            return {'why': 'preseason'}
        st_set = frozenset(int(x) for x in starters) if starters else None
        key = ('hold', team, str(g['id']), st_set)
        if key not in cache:
            gm = self.game_minutes(team, g, status, cache, starters=st_set)
            top = max((v['min'] for v in gm.values()), default=0.0)
            st = cache.get(('stretch', team, str(g['id'])), 1.0)
            forced = cache.get(('forced', team, str(g['id'])))     # game_minutes folded arrivals in: the guard reads the numbers from before that
            cache[key] = dict({'why': 'team'}, **forced) if forced else \
                {'why': 'team', 'n': len(gm), 'top': round(top, 1), 'stretch': round(st, 2)} \
                if len(gm) < self.HOLD_MIN_PLAYERS or top >= self.HOLD_MAX_MIN or st >= self.HOLD_MAX_STRETCH else None
        if cache[key]:
            return cache[key]
        return {'why': 'player'} if src == 'lab' else None

    RET_DAYS = 150

    def returning_hold(self, pid, team, g):
        """None, or {'why': 'returning', 'gap': days}: the player's last game was RET_DAYS or more before his team's last game (he has
        missed about a season), so the minutes model cannot know his role or restriction. His props are priced and shown, never a Bet /
        Lean, an edge, a pick'em leg or a shadow bet, until he plays a game (the next daily refresh). The page's returningHold is the same
        rule; it also lifts when the user sets his minutes, which the ledger never does."""
        if self.example or not self.state or not team or not g or g.get('season_type') == 1:
            return None
        p = (self.state.get('players') or {}).get(str(pid)) or {}
        ms, tl = p.get('ms'), (self.state.get('team_last') or {}).get(team)
        if not ms or not tl or ms[3] != team:
            return None
        gap = (tl - ms[4]) / 86400
        return {'why': 'returning', 'gap': round(gap)} if gap >= self.RET_DAYS else None

    # ── minutes model v3 (docs/minutes-v3-pricing.md), blended 20% inside gp2_m6 ─────────────
    def game_minutes_v3(self, team, g, status, cache, starters=None):
        """{pid: minutes} from minutes model v3 on its own state, as build_prop_model_v2.walk(base='v3') ran it:
        v2's terms plus role (minutes as a starter or off the bench vs overall, keyed on last game's role, or on
        tonight's confirmed five when `starters` is given, with the starters-known weights) and return from absence,
        rescaled to that test's team total."""
        M3 = (self.MS_all or {}).get('minutes_v3')
        tg = self.state.get('m3_games') if self.state else None
        if not M3 or tg is None:
            return {}
        st_set = frozenset(int(x) for x in starters) if starters else None
        key = ('gm3', team, str(g['id']), st_set)
        if key in cache:
            return cache[key]
        labs_key = ('labs', team, str(g['id']))
        if labs_key not in cache:
            self.game_minutes(team, g, status, cache, starters=st_set)
            if key in cache:
                return cache[key]
        P, tip = self.state['players'], g['tip']
        S = lambda a: P.get(str(a)) or {}
        out = {a: 1.0 for a, stt in status.items() if stt in ('Out', 'Doubtful', 'Inactive')}
        rot = {int(a): v['m3'] for a, v in P.items() if v.get('m3') and v['m3'][3] == team and v['m3'][0] >= M3['rot_min']
               and v['m3'][4] >= tip - M3['rot_days'] * 86400}
        roster = {x['id'] for x in self.D['teams'].get(team, {}).get('players', [])}
        roster |= {int(a) for a, v in P.items() if v.get('m3') and v['m3'][3] == team and v['m3'][4] >= tip - 30 * 86400}
        cand = self.cand_override.get((team, str(g['id'])))
        cand = [a for a in (cand if cand is not None else sorted(roster))
                if S(a).get('m3') and S(a)['m3'][3] == team and S(a).get('r') and a not in out]
        beta = M3['beta_starters'] if st_set else M3['beta']
        tl = (self.state.get('team_last') or {}).get(team)
        b2b = 1.0 if tl and tip - tl < 30 * 3600 else 0.0
        sp = g.get('blow_spread3', g.get('spread'))
        blow = max(0.0, abs(sp) - 6.0) if sp is not None else 0.0
        pm = {}
        for a in cand:
            m, stt, pos, tm, last, mst, mbn, st_last, idx, since = S(a)['m3']
            vs = sum(q[0] * out.get(b, 0) for b, q in rot.items() if b != a and q[2] == pos)
            vo = sum(q[0] * out.get(b, 0) for b, q in rot.items() if b != a and q[2] != pos)
            share, starter = m / 48.0, stt >= 0.5
            started = (a in st_set) if st_set else st_last
            ref = mst if started else mbn
            role = (ref - m) if ref is not None else 0.0
            missed = tg.get(team, 0) - (idx if idx is not None else tg.get(team, 0)) - 1 if tm == team else 0
            k = 0 if missed >= M3['return_missed'] else (since + 1 if since is not None else None)
            x = [vs, vo, vs * share, vo * share, blow if starter else 0.0, 0.0 if starter else blow, b2b, b2b * share,
                 role, m * (k == 0), m * (k in (1, 2)), m * (k in (3, 4, 5)), 1.0]
            pm[a] = max(0.0, min(48.0, m + sum(b * v for b, v in zip(beta, x))))
        for a, L in (cache.get(labs_key) or {}).items():      # a team game_minutes folded arrivals into: v3 does too, or it stretches the known few
            m, pos, share, starter = L['base'], L['pos'], L['base'] / 48.0, L['stt'] >= 0.5
            vs = sum(q[0] * out.get(b, 0) for b, q in rot.items() if q[2] == pos)
            vo = sum(q[0] * out.get(b, 0) for b, q in rot.items() if q[2] != pos)
            x = [vs, vo, vs * share, vo * share, blow if starter else 0.0, 0.0 if starter else blow, b2b, b2b * share, 0.0, 0.0, 0.0, 0.0, 1.0]
            pm[a] = max(0.0, min(48.0, m + sum(b * v for b, v in zip(beta, x))))
        tot = sum(pm.values())
        if tot > 0 and len(pm) >= 7:
            f = (M3['team_min_starters'] if st_set else M3['team_min']) / tot
            pm = {a: min(48.0, v * f) for a, v in pm.items()}
        cache[key] = pm
        return pm

    # ── shadow: rotation-aware minutes C3 (docs/rotation-minutes-shadow.md), logged next to v2, never priced ─────
    def game_minutes_rot(self, team, g, status, cache):
        """{pid: {'min', 'p_rot', 'p_plays', 'size', 'rank', 'tgn'}} from the frozen C3 model (data/rotation_minutes_model.json) on the same pool game_minutes uses:
        everyone with minutes state on the team in the last 30 days who is not Out. Empty without the model file, without state, or in the preseason."""
        import rotation_minutes as RM
        key = ('gmr', team, str(g['id']))
        if key in cache:
            return cache[key]
        cache[key] = {}
        if not self.ROTM or not self.MM or not self.state or (g or {}).get('season_type') == 1 or 'last_idx' not in self.state or 'last3' not in self.state:
            return {}                                   # a state built before the two fields existed would read every player as long absent: log nothing until the daily job rebuilds it
        M, P, tip = self.MM, self.state['players'], g['tip']
        S = lambda a: P.get(str(a)) or {}
        out = {a: 1.0 for a, stt in (status or {}).items() if stt in ('Out', 'Doubtful', 'Inactive')}
        rot = {int(a): v['ms'] for a, v in P.items() if v.get('ms') and v['ms'][3] == team and v['ms'][0] >= M['rot_min'] and v['ms'][4] >= tip - M['rot_days'] * 86400}
        roster = {x['id'] for x in self.D['teams'].get(team, {}).get('players', [])}
        roster |= {int(a) for a, v in P.items() if v.get('ms') and v['ms'][3] == team and v['ms'][4] >= tip - 30 * 86400}
        cand = [a for a in sorted(roster) if S(a).get('ms') and S(a)['ms'][3] == team and S(a).get('r') and a not in out]
        if not cand:
            return {}
        tl = (self.state.get('team_last') or {}).get(team)
        b2b = 1.0 if tl and tip - tl < 30 * 3600 else 0.0
        tgn = (self.state.get('team_gn') or {}).get(team, 0)               # this team's games so far this season
        L3, LI = self.state.get('last3') or {}, self.state.get('last_idx') or {}
        nout = sum(1 for a in rot if out.get(a))
        order = sorted(cand, key=lambda a: -S(a)['ms'][0])
        rank = {a: i + 1 for i, a in enumerate(order)}
        rows = []
        for a in cand:
            ms = S(a)['ms']
            h = L3.get(str(a))
            li = LI.get(str(a))
            rows.append({'m': ms[0], 'st': ms[1], 'n': ms[5], 'rank': rank[a], 'd3': (sum(h) / len(h) - ms[0]) if h else 0.0,
                         'gap': min(10, tgn - li[1]) if li and li[0] == team else (0 if tgn < 3 else 10), 'last_days': (tip - ms[4]) / 86400.0,
                         'vs': sum(q[0] * out.get(b, 0) for b, q in rot.items() if b != a and q[2] == ms[2]),
                         'vo': sum(q[0] * out.get(b, 0) for b, q in rot.items() if b != a and q[2] != ms[2]),
                         'nout': nout, 'b2b': b2b, 'home': 1.0 if team == g['home'] else 0.0, 'size': len(cand), 'e': g.get('spread')})
        res = RM.score_pool(self.ROTM, rows)
        cache[key] = {a: {'min': s_['min'], 'p_rot': s_['p_rot'], 'p_plays': s_['p_plays'], 'size': len(cand), 'rank': rank[a], 'tgn': tgn + 1} for a, s_ in zip(cand, res)}
        return cache[key]

    # ── early-season blend (docs/early-minutes-blend-test.md): priced from team game 4 to 10 ─────
    def blend_minutes(self, team, g, mins):
        """{pid: minutes} for team games 4 to 10 of the season: the model's minutes moved toward the player's average over his team's
        first three games, w x (that average - the model's), w fitted once on 2024-25 and frozen (data/early_minutes_blend.json, carried in the
        state's minutes block). Needs 2 of the 3 games with this team. Empty outside the window, in the preseason, or with no state.
        mins: {pid: the model's minutes}."""
        eb = (self.MM or {}).get('early_blend')
        first3, gn = (self.state or {}).get('first3'), (self.state or {}).get('team_gn')
        if not eb or not first3 or gn is None or (g or {}).get('season_type') == 1:
            return {}
        k = gn.get(team, 0) + 1                               # this game's number for the team
        if not (eb['lo'] <= k <= eb['hi']):
            return {}
        out = {}
        for pid, m in mins.items():
            v = first3.get(str(pid))
            if v and v[0] == team and len(v) - 1 >= eb['min_games']:
                out[pid] = m + eb['w'] * (sum(v[1:]) / (len(v) - 1) - m)
        return out

    def game_minutes_blend(self, team, g, gm):
        """The blend applied to the model's own minutes (min_v2), for the Minutes record's blend column."""
        return self.blend_minutes(team, g, {pid: G.get('min_v2', G['min']) for pid, G in gm.items()})

    # ── shadow: minutes GBM (docs/reverse-engineering-targets.md items 8-10), logged next to v2 and v3, never priced ───
    def game_minutes_gbm(self, team, g, status, cache):
        """{pid: minutes} from the gradient-boosted minutes model (scripts/minutes_gbm.py) on the state the daily job exports.
        Out = report status Out / Doubtful / Inactive, as v3 treats them. Margin is the market spread (home spread, negative =
        home favoured), where the backtest used the game model's margin. No team-total rescale: the backtest scored it raw."""
        GB = (self.state or {}).get('gbm')
        if not GB or not MG.load_model():
            return {}
        key = ('gmg', team, str(g['id']))
        if key in cache:
            return cache[key]
        if not hasattr(self, '_gbm_pl'):
            self._gbm_pl = {int(a): MG.from_export(r) for a, r in GB['players'].items()}
        pl, tip = self._gbm_pl, g['tip']
        out_ids = {a for a, stt in status.items() if stt in ('Out', 'Doubtful', 'Inactive')}
        rot = MG.rotation(pl, team, tip)
        out = {a for a in rot if a in out_ids}
        ctx = MG.team_context(GB['team_tips'].get(team, []), tip)
        sp = g.get('blow_spread3', g.get('spread'))
        margin = -sp if sp is not None else None
        roster = {x['id'] for x in self.D['teams'].get(team, {}).get('players', [])}
        roster |= {a for a, p in pl.items() if p['team'] == team and p['last'] >= tip - 30 * 86400}
        cand = self.cand_override.get((team, str(g['id'])))
        pm = {}
        for a in (cand if cand is not None else sorted(roster)):
            p = pl.get(a)
            if not p or a in out_ids or p['n'] < 5:          # a player who just changed team is kept, as the backtest kept him
                continue
            x = MG.features(p, a, rot, out, tip, ctx, 1 if team == g['home'] else 0, margin, p['pos'])
            pm[a] = max(0.0, min(48.0, MG.predict(x)))
        cache[key] = pm
        return pm

    def game_minutes_gp2(self, team, g, status, cache, starters=None):
        """{pid: minutes} from GP2 (scripts/minutes_gp2.py, docs/minutes-gp2.md): the minutes GBM plus the team's confirmed five when it is
        posted (about 30 minutes before tip). Same Out set and market-spread margin as game_minutes_gbm (the backtest used the game model's margin); candidates are the
        roster, and unlike game_minutes_gbm it does not honour cand_override (replay and parity tests)."""
        GB = (self.state or {}).get('gbm')
        if not GB or not GP2.load_model():
            return {}
        st_set = frozenset(int(x) for x in starters) if starters else None
        key = ('gmg2', team, str(g['id']), st_set)
        if key in cache:
            return cache[key]
        if not hasattr(self, '_gbm_pl'):
            self._gbm_pl = {int(a): MG.from_export(r) for a, r in GB['players'].items()}
        pl, tip = self._gbm_pl, g['tip']
        out_ids = {a for a, stt in status.items() if stt in ('Out', 'Doubtful', 'Inactive')}
        rot = MG.rotation(pl, team, tip)
        out = {a for a in rot if a in out_ids}
        ctx = MG.team_context(GB['team_tips'].get(team, []), tip)
        sp = g.get('blow_spread3', g.get('spread'))
        margin = -sp if sp is not None else None
        roster = {x['id'] for x in self.D['teams'].get(team, {}).get('players', [])}
        roster |= {a for a, p in pl.items() if p['team'] == team and p['last'] >= tip - 30 * 86400}
        pm = {}
        for a in sorted(roster):
            p = pl.get(a)
            if not p or a in out_ids or p['n'] < 5:
                continue
            x = MG.features(p, a, rot, out, tip, ctx, 1 if team == g['home'] else 0, margin, p['pos']) + GP2.lineup_features(a, st_set)
            pm[a] = max(0.0, min(48.0, GP2.predict(x)))
        cache[key] = pm
        return pm

    def mu_for(self, pid, stat, g, cache, outs, team=None, status=None, starters=None):
        if pid not in self.pidx and not (self.MM and g and team):
            return None
        rteam, p = self.pidx.get(pid, (team, None))
        team = team or rteam
        gm = self.game_minutes(team, g, status or {}, cache, starters=starters) if self.MM and g else {}
        if pid in gm:                                 # the backtest's path: per-game minutes, the model's own rates
            G = gm[pid]
            mn, x = G['min'], G['mu']
            p = dict(p or {'id': pid}, rate=G['rate'], grp=G['pos'])
            src = 'lab' if G.get('lab') else 'model'
        elif p is None:
            return None
        else:
            return self.mu_lab(pid, stat, g, cache, outs, team, p)
        opp = g['away'] if g and team == g['home'] else g['home'] if g and team == g['away'] else None
        opp_env = self.opp_gi_env(opp, outs=outs, status=status, cache=cache)
        mu = mt = gt = 0
        cut = max(0.0, G.get('min_pool', mn) - mn) / mn if mn > 0 and self.PROP_MIN_MODE == 'cap' else 0.0   # STRETCH_B applies only in 'cap' rollback mode
        for s in COMBO.get(stat, [stat]):
            t = self.v2_terms(team, p, s, x[s], mn, g, opp_env=opp_env)
            full = x[s] + sum(t.values())
            mu += max(0, full + self.STRETCH_B.get(s, 0.0) * full * cut)    # stretch term: active only in 'cap' mode (docs/prop-minutes-fix.md)
            mt += t.get('matchup', 0)                                       # the shot-matchup term inside mu, logged so a forward read can take it out
            gt += t.get('granular', 0)                                      # the granular 10-man impact term inside mu
        P = self.state['players'].get(str(pid)) if self.state else None
        sdm = P['sdm'] if P else 6
        rate = sum(p['rate'][s] for s in COMBO.get(stat, [stat]))
        return {'mu': mu, 'min': mn, 'team': team, 'extra': (rate * sdm) ** 2, 'src': src, 'mt': mt, 'gt': gt}

    def mu_lab(self, pid, stat, g, cache, outs, team, p):
        """Fallback for players with no minutes history on their current team (moved, rookies): Minutes Lab minutes
        and rates, as before."""
        if team not in cache:
            m = self.mins(team, outs.get(team, ()))
            cache[team] = (m, self.project(team, m))
        m, pr = cache[team]
        x, mn = pr[pid], m[pid]
        snap = self.example and self.state and self.state['players'].get(str(pid))
        if snap and snap.get('min') and snap.get('rate'):
            mn = snap['min']
            x = {s: mn * r for s, r in snap['rate'].items()}
            p = dict(p, rate=snap['rate'])
        opp = g['away'] if g and team == g['home'] else g['home'] if g and team == g['away'] else None
        opp_env = self.opp_gi_env(opp, outs=outs, cache=cache)
        mu = gt = 0
        for s in COMBO.get(stat, [stat]):
            t = self.v2_terms(team, p, s, x[s], mn, g, opp_env=opp_env)
            mu += max(0, x[s] + sum(t.values()))
            gt += t.get('granular', 0)
        P = self.state['players'].get(str(pid)) if self.state else None
        sdm = P['sdm'] if P else 6
        rate = sum(p['rate'][s] for s in COMBO.get(stat, [stat]))
        return {'mu': mu, 'min': mn, 'team': team, 'extra': (rate * sdm) ** 2, 'src': 'lab', 'gt': gt}

    # ── distribution, calibration, blend ─────────────────────────────────────────────────────
    def p_over_raw(self, stat, mu, line, extra=0):
        v0, v1, v2, v3 = self.PR['variance'][stat]
        v = max(.25, v0 + v1 * mu + v2 * mu * mu + (v3 * extra if v3 else 0))
        return nb_sf(math.floor(line), mu, v) if stat in COUNT else 1 - Phi((line - mu) / math.sqrt(v))

    def cal(self, stat, p):
        K = self.PR['calibration'].get(stat)
        if not K:
            return p
        if p <= K[0][0]:
            return K[0][1] * p / K[0][0] if K[0][0] > 0 else K[0][1]
        L = K[-1]
        if p >= L[0]:
            return L[1] + (1 - L[1]) * (p - L[0]) / max(1e-9, 1 - L[0])
        for i in range(1, len(K)):
            if p <= K[i][0]:
                return K[i - 1][1] + (K[i][1] - K[i - 1][1]) * (p - K[i - 1][0]) / max(1e-9, K[i][0] - K[i - 1][0])
        return p

    def gate(self, venue, stat, side):
        if venue != 'kalshi':
            return 'no-go'
        m = re.match(r'^(GO|WATCH|NO-GO)(?: \((YES|NO)\))?', self.PR['verdict'].get(stat) or 'NO-GO')
        if not m or m.group(1) == 'NO-GO' or (m.group(2) and m.group(2) != side):
            return 'no-go'
        return m.group(1).lower()

    # ── one prop, every venue (priceRow) ─────────────────────────────────────────────────────
    def price(self, e, g, cache, outs, team=None, status=None, starters=None):
        mm = self.mu_for(e['p'], e['s'], g, cache, outs, team, status, starters=starters)
        if not mm:
            return None
        s = e['s']
        kc, bc = self.PR['kalshi'].get(s) or self.PR['book'].get(s), self.PR['book'].get(s)
        model = lambda line: self.cal(s, self.p_over_raw(s, mm['mu'], line, mm['extra'])) if mm['min'] > 0 else None
        cands, bfair = [], []
        for row in e.get('books', []):
            bk, line, o, u = row[:4]
            t = row[6] if len(row) > 6 else None
            po, pu = am_p(o), am_p(u)
            if po is None or pu is None or line is None:
                continue
            mkt, pm = po / (po + pu), model(line)
            fair = blend(bc, mkt, pm) if pm is not None and bc else None
            bfair.append((line, fair))
            if fair is not None:
                cands.append({'venue': 'book', 'bk': bk, 'side': 'Over', 'line': line, 'price': o, 'edge': fair - po, 'fair': fair, 'mkt': mkt, 'g': self.gate('book', s, 'Over'), 't': t})
                cands.append({'venue': 'book', 'bk': bk, 'side': 'Under', 'line': line, 'price': u, 'edge': (1 - fair) - pu, 'fair': 1 - fair, 'mkt': 1 - mkt, 'g': self.gate('book', s, 'Under'), 't': t})
        for rung in e.get('kal', []):
            line, bid, ask = rung[:3]
            t = rung[6] if len(rung) > 6 else None
            mid = (bid + ask) / 2 if bid is not None and ask is not None else (ask if ask is not None else bid)
            pm = model(line)
            fair = blend(kc, min(.99, max(.01, mid)), pm) if pm is not None and mid is not None and kc else None
            if fair is None:
                continue
            if ask is not None and 0 < ask < 1:
                cands.append({'venue': 'kalshi', 'bk': 'Kalshi', 'side': 'YES', 'line': line, 'price': ask, 'edge': fair - ask - k_fee(ask), 'fair': fair, 'mkt': mid, 'g': self.gate('kalshi', s, 'YES'), 't': t})
            if bid is not None and 0 < bid < 1:
                cands.append({'venue': 'kalshi', 'bk': 'Kalshi', 'side': 'NO', 'line': line, 'price': 1 - bid, 'edge': (1 - fair) - (1 - bid) - k_fee(1 - bid), 'fair': 1 - fair, 'mkt': 1 - mid, 'g': self.gate('kalshi', s, 'NO'), 't': t})
        # pick'em apps (the page's Pick'em panel): fair = the first book's blend at the same line, else the model;
        # priced lines against their own price, flat ones against the flex break-even. Never gated.
        for row in e.get('pk', []):
            app, line, o, u = row[:4]
            t = row[5] if len(row) > 5 else None
            pm = model(line)
            same = next((f for l, f in bfair if l == line and f is not None), None)
            fair = same if same is not None else pm
            if fair is None:
                continue
            po, pu = am_p(o), am_p(u)
            cands.append({'venue': 'pickem', 'bk': app, 'side': 'Over', 'line': line, 'price': o, 'edge': fair - (po if po is not None else PK_BE), 'fair': fair, 'mkt': po, 'g': 'no-go', 't': t})
            cands.append({'venue': 'pickem', 'bk': app, 'side': 'Under', 'line': line, 'price': u, 'edge': (1 - fair) - (pu if pu is not None else PK_BE), 'fair': 1 - fair, 'mkt': pu, 'g': 'no-go', 't': t})
        self.add_consensus(e, s, cands, model, mm['extra'])
        return {'mu': mm['mu'], 'min': mm['min'], 'team': mm['team'], 'cands': cands, 'src': mm.get('src'), 'mt': mm.get('mt', 0)}

    # ── consensus (consensus.py): every other venue's price moved to this line ──────────────────
    def add_consensus(self, e, s, cands, model, extra):
        """Adds to each candidate: cons (the other venues' consensus P(this side)), gap (cons-based fair minus cost),
        gap_g (the gate from build_consensus.py). Kalshi rungs use the backtested blend of consensus and model; other
        venues use the consensus alone (untested there)."""
        V = self.PR['variance']
        quotes = []                                   # (venue, line, P(over), weight)
        for row in e.get('books', []):
            bk, line, o, u = row[:4]
            q = CE.book_quote(line, o, u)
            if q:
                quotes.append((bk, q[0], q[1], CE.WEIGHTS.get(bk, 1.5)))
        for rung in e.get('kal', []):
            line, bid, ask = rung[:3]
            if bid is not None and ask is not None and 0 < bid <= ask < 1:
                quotes.append(('Kalshi', line, (bid + ask) / 2, CE.WEIGHTS['Kalshi']))
        CP = self.PR.get('consensus') or {}
        memo = {}
        for c in cands:
            excl = (c['bk'], c['line']) if c['venue'] == 'kalshi' else (c['bk'], None)
            if excl not in memo:
                qs = [(L, p, w) for v, L, p, w in quotes if not (v == excl[0] and (excl[1] is None or L == excl[1]))]
                mu = CE.implied_mean(s, qs, V, extra) if qs else None
                memo[excl] = mu
            mu = memo[excl]
            if mu is None:
                c.update(cons=None, gap=None, gap_g='no-go')
                continue
            over = c['side'] in ('Over', 'YES')
            p_over = CE.p_over(s, mu, c['line'], V, extra)
            fair_over, g = p_over, 'no-go'
            if c['venue'] == 'kalshi' and CP.get('kalshi', {}).get(s):
                pm = model(c['line'])
                if pm is not None:
                    a, bc, bm = CP['kalshi'][s]
                    fair_over = 1 / (1 + math.exp(-max(-30, min(30, a + bc * CE.lg(p_over) + bm * CE.lg(pm)))))
                g = {'GO': 'go', 'WATCH': 'watch'}.get((CP.get('verdict', {}).get(s) or {}).get(c['side']), 'no-go')
            fair = fair_over if over else 1 - fair_over
            cost = c['price'] + k_fee(c['price']) if c['venue'] == 'kalshi' else PK_BE if c['venue'] == 'pickem' and c['price'] is None else am_p(c['price'])
            c.update(cons=round(p_over if over else 1 - p_over, 4), gap=fair - cost if cost is not None else None, gap_g=g)


def outs_from_board(board):
    """team -> [player ids] listed Out (injury report) or Inactive (NBA.com lineups). board['outs'] lists everyone ruled
    out tonight, props or not; older boards only carried the players with props."""
    if board.get('outs') is not None:
        out = {}
        for o in board['outs']:
            if len(o) < 3 or o[2] in ('Out', 'Inactive'):      # the Lab's rebalance: Out and inactive, not Doubtful
                out.setdefault(o[1], []).append(int(o[0]))
        return {t: sorted(v) for t, v in out.items()}
    out = {}
    for pid, P in (board.get('players') or {}).items():
        inj, lu = P[2] if len(P) > 2 else None, P[3] if len(P) > 3 else None
        if (inj and re.match(r'out', inj, re.I)) or lu == 'X':
            out.setdefault(P[1], []).append(int(pid))
    return {t: sorted(v) for t, v in out.items()}      # the page rebalances in id order too


def status_from_board(board):
    """pid -> 'Out' / 'Doubtful' / 'Questionable' / 'Inactive' / ... for tonight's players (the minutes model counts
    Out and Doubtful as out, as the backtest did, and inactive players too)."""
    st = {}
    for pid, P in (board.get('players') or {}).items():
        inj, lu = P[2] if len(P) > 2 else None, P[3] if len(P) > 3 else None
        if inj:
            st[int(pid)] = inj.split()[0].capitalize()
        if lu == 'X':
            st[int(pid)] = 'Inactive'
    for o in board.get('outs') or []:
        st[int(o[0])] = o[2] if len(o) > 2 else 'Out'
    return st


def erf(x):
    t = 1 / (1 + 0.3275911 * abs(x))
    y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * math.exp(-x * x)
    return y if x >= 0 else -y


def Phi(x):
    return 0.5 * (1 + erf(x / math.sqrt(2)))


def nb_sf(k, mu, v):
    if mu <= 0:
        return 0
    cdf = 0
    if v <= mu * 1.0001:
        p = math.exp(-mu)
        for i in range(k + 1):
            cdf += p
            p *= mu / (i + 1)
        return max(0, 1 - cdf)
    r, q = mu * mu / (v - mu), mu / v
    p = q ** r
    for i in range(k + 1):
        cdf += p
        p *= (i + r) / (i + 1) * (1 - q)
    return max(0, 1 - cdf)


def lg(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def blend(c, mkt, mdl):
    return 1 / (1 + math.exp(-(c['a'] + c['wm'] * lg(mkt) + c['wp'] * lg(mdl))))


def am_p(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(a) or a == 0:
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def k_fee(p):
    return math.ceil(0.07 * p * (1 - p) * 100 - 1e-9) / 100


NEWS_S = 3 * 3600       # an injury / lineup change this recent, newer than the price, makes an edge "news"
STALE_S = 15 * 60       # another venue changed its price this long after this one: "stale"


STALE_SRC_S = 30 * 60   # a source that has not answered a poll in this long: props quoted from it are held (same rule as the page's sourceHold)
SRC_OF = {'Pinnacle': 'pinnacle', 'DraftKings': 'espn', 'ESPN BET': 'espn', 'FanDuel': 'action', 'BetMGM': 'action', 'BetRivers': 'action', 'bet365': 'action',
          'Kalshi': 'kalshi', 'Polymarket': 'polymarket', 'PrizePicks': 'prizepicks', 'Underdog': 'underdog', 'Sleeper': 'sleeper'}


PROP_SRC_OF = {'Pinnacle': 'pinnacle', 'DraftKings': 'espn', 'ESPN BET': 'espn', 'FanDuel': 'actionprops', 'BetMGM': 'actionprops', 'BetRivers': 'actionprops',
               'bet365': 'actionprops', 'Caesars': 'actionprops', 'Fanatics': 'actionprops'}
# the feed a PLAYER PROP price comes from: e['books'] DraftKings is ESPN's feed, every e['shop'] book is Action Network's props feed ('actionprops',
# snapshot.src_actionprops), not its game-lines feed ('action' in SRC_OF). Caesars and Fanatics were missing from SRC_OF altogether.


def src_stale(book, ok, t):
    """True when the feed `book`'s prop price comes from had not answered a poll for STALE_SRC_S at time t (ok = board['src_ok'] or
    replay_polls.src_ok). Its quotes are then carried over from its last good poll, so the price may already be gone. Unknown status is not stale."""
    s = PROP_SRC_OF.get(book)
    last = (ok or {}).get(s, {}).get('ok') if s else None
    return bool(t) and last is not None and t - last > STALE_SRC_S


def source_hold(e, board):
    """None, or {'why': 'source', 'srcs': {source: minutes since it last answered}}: a prop whose price comes from a source that stopped
    answering is held (priced and shown, never an edge or a shadow bet), exactly like a roster hold. A last-change time cannot say this: the
    recorder writes a row only when a price changes, so an old quote can be current or abandoned. Unknown status is not a hold."""
    ok, now = (board or {}).get('src_ok'), (board or {}).get('t')
    if not ok or not now:
        return None
    names = [r[0] for r in e.get('books', [])] + (['Kalshi'] if e.get('kal') else []) + [r[0] for r in e.get('pk', [])]
    stale = {}
    for n in names:
        s = SRC_OF.get(n)
        last = (ok.get(s) or {}).get('ok') if s else None
        if last is not None and now - last > STALE_SRC_S:
            stale[s] = int((now - last) // 60)
    return {'why': 'source', 'srcs': stale} if stale else None


def edge_types(c, others_t, news_t, now):
    """Why a candidate is an edge, strongest first: news, stale, ladder (Kalshi consensus), gap (other venues'
    consensus), model. The page's edgeTypes() is the same rule."""
    E = EDGE_MIN
    gap = c.get('gap') is not None and c['gap'] >= E
    any_edge = gap or c['edge'] >= E
    out = []
    if any_edge and now and any(now - tn <= NEWS_S and (not c.get('t') or c['t'] < tn) for tn in news_t):
        out.append('news')
    if gap and c.get('t') and others_t and max(others_t) - c['t'] >= STALE_S:
        out.append('stale')
    if gap:
        out.append('ladder' if c['venue'] == 'kalshi' else 'gap')
    if c['edge'] >= E:
        out.append('model')
    return out


EXTRA = {'stl', 'blk', 'tov', 'sb', 'fgm', 'fga', 'ftm', 'fta', 'tpa', 'oreb', 'dreb', 'pf'}    # prop_model_extra.json: priced on the page only


ROW_ERRORS = []      # (where, message) for rows a poll had to skip; snapshot.shadow() reports them in the poll record and clears the list


def row_error(where, e):
    """Skip one bad row, not the poll. A single player with a null field once failed every ledger poll for 27 hours (Oct 19 to 20, 2026),
    so no minutes, simulation or settlement rows were written for any game in that time."""
    ROW_ERRORS.append((str(where), f'{type(e).__name__}: {str(e)[:100]}'))
    print(f'  skipped {where}: {type(e).__name__}: {str(e)[:100]}', flush=True)


def price_board(board, pricer=None):
    """Every candidate on a board -> list of dicts with player, stat, game, the priceRow fields and edge types.
    A prop that cannot be priced is skipped and reported (row_error); the rest of the board is still priced."""
    pricer = pricer or Pricer(example=bool(board.get('example')))
    games = {str(g['id']): g for g in board.get('games', [])}
    outs, cache, rows = outs_from_board(board), {}, []
    status = status_from_board(board)
    fives = board.get('starters') or {}
    news = {}
    for n in board.get('news') or []:
        if n[0]:
            news.setdefault(n[3], []).append(n[0])
    for e in board.get('props', []):
        if e['s'] in EXTRA:        # the extra markets: shown on the page, never logged as bets (always NO-GO)
            continue
        try:
            g = games.get(str(e['g']))
            P = (board.get('players') or {}).get(str(e['p'])) or (board.get('players') or {}).get(e['p'])
            team0 = P[1] if P else None
            r = pricer.price(e, g, cache, outs, team0, status, starters=fives.get(team0) if team0 else None)
            if r:
                times = [(row[0], row[6]) for row in e.get('books', []) if len(row) > 6 and row[6]] + \
                        [('Kalshi', rung[6]) for rung in e.get('kal', []) if len(rung) > 6 and rung[6]] + \
                        [(row[0], row[5]) for row in e.get('pk', []) if len(row) > 5 and row[5]]
                hold = pricer.roster_hold(r['team'], g, status, cache, r.get('src'), starters=fives.get(r['team'])) or source_hold(e, board) or pricer.returning_hold(e['p'], r['team'], g)
                part = []
                for c in r['cands']:
                    c['types'] = edge_types(c, [t for v, t in times if v != c['bk']], news.get(r['team'], []), board.get('t'))
                    part.append(dict(c, p=e['p'], s=e['s'], gid=str(e['g']), mu=r['mu'], mt=r.get('mt', 0), min=r['min'], team=r['team'], hold=hold))
                rows += part
        except Exception as ex:
            row_error(f"price {e.get('g')}|{e.get('p')}|{e.get('s')}", ex)
    return rows


if __name__ == '__main__':
    if '--check' in sys.argv:
        ex = json.load(open(os.path.join(DATA, 'prop_board.json')))['example']
        rows = price_board(ex)
        for r in rows[:12]:
            print(f"{r['p']} {r['s']:4s} {r['venue']:6s} {r['bk']:10s} {r['side']:5s} {r['line']:5} mu {r['mu']:.4f} fair {r['fair']:.4f} edge {r['edge']:+.4f} {r['g']}")
        print(len(rows), 'candidates')

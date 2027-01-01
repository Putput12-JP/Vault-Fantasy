#!/usr/bin/env python3
"""
Shared stdlib-only Granular Impact matchup math for NBA props:
  - Opponent active-lineup 5-man weighted defensive & offensive granular environment
  - Per-stat player x opponent granular matchup index (pts, reb, ast, 3pm, stl, blk, tov, combos)
  - Projection adjustment term (bounded by clip in data/granular_terms.json)
  - Signal direction ('O' | 'U' | None) and Grade points (+2/+1/0/-1/-2)

Mirrored identically in nba/ui/projections.template.html & nba/ui/props_board.js
(verified to 1e-9 by nba/scripts/check_granular_js_parity.py).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', 'data')

DEF_KEYS = ('rim_fg', 'orb', 'rim_freq', 'ab3_freq', 'c3_freq', 'tov', 'smid_fg', 'lmid_fg', 'ft_trip_freq')
OFF_KEYS = ('rim_fg', 'orb', 'rim_freq', 'ab3_freq', 'c3_freq', 'tov')
COMBO = {
    'pra': ('pts', 'reb', 'ast'),
    'pr': ('pts', 'reb'),
    'pa': ('pts', 'ast'),
    'ra': ('reb', 'ast'),
    'sb': ('stl', 'blk'),
}
DEFAULT_LB = {
    'rim_fg': 61.82, 'orb': 30.19, 'rim_freq': 26.70, 'ab3_freq': 24.39,
    'c3_freq': 8.26, 'tov': 13.70, 'smid_fg': 43.15, 'lmid_fg': 40.63, 'ft_trip_freq': 8.76,
}
# League-average fallback shot mix (rim, mid, c3, ab3) and assist-location mix (rim, smid, lmid, c3, arc3)
LG_SHOT_MIX = (0.34, 0.27, 0.10, 0.29)
LG_AST_MIX = (0.35, 0.15, 0.08, 0.16, 0.26)
MIN_OPP_MINS = 120.0
MIN_COVERAGE = 0.50

# Frozen symmetric Signal & Grade thresholds on the granular matchup index
# (~0.80 SD for +/-1 and ~1.60 SD for +/-2 from 2025-26 OOS index SDs in data/granular_terms.json).
# Positive index = softer / more favorable for Over; negative = tougher / favors Under.
SIG_CUTS = {
    'pts': 0.0329, 'reb': 0.0521, 'ast': 0.0306, '3pm': 0.0382,
    'stl': 0.0573, 'blk': 0.0757, 'tov': 0.0620,
    'pra': 0.0328, 'pr': 0.0361, 'pa': 0.0270, 'ra': 0.0351, 'sb': 0.0565,
}
GRADE_CUTS = {
    k: (v, round(v * 2.0, 4)) for k, v in SIG_CUTS.items()
}


OUT_STATUS = ('Out', 'Doubtful', 'Inactive')     # who leaves the opponent's rotation: one rule for the page, the recorder and the record


def rotation_minutes(players, outs, nb):
    """{pid: minutes} with each ruled-out player's minutes handed to his teammates (the Minutes Lab rule, same result as pricing.Pricer.mins).
    players: [(pid, min0, grp)]. A player with no projected minutes (min0 missing or 0) is not in the rotation and stays at 0."""
    m = {pid: float(mn or 0.0) for pid, mn, _ in players}
    grp = {pid: g for pid, _, g in players}
    for pid in sorted(outs):
        if not m.get(pid):
            continue
        delta = m[pid]
        m[pid] = 0.0
        for _ in range(4):
            if abs(delta) <= 0.05:
                break
            pool = [q for q in m if q != pid and m[q] > 0 and (m[q] < 48 if delta > 0 else True)]
            w = [m[q] * (nb if grp[q] == grp[pid] else 1.0) for q in pool]
            W = sum(w)
            if not W:
                break
            moved = 0.0
            for q, wi in zip(pool, w):
                nv = max(0.0, min(48.0, m[q] + delta * wi / W))
                moved += nv - m[q]
                m[q] = nv
            delta -= moved
    return m


def load_gi(path=None):
    """Load nba/data/granular_impact.json -> {'by_id': {str(pid): row}, 'lb': league_base, 'raw': doc} or None."""
    p = path or os.path.join(DATA, 'granular_impact.json')
    if not os.path.exists(p):
        return None
    try:
        doc = json.load(open(p))
    except (OSError, ValueError):
        return None
    pl = doc.get('players')
    if isinstance(pl, list):
        by_id = {str(r['id']): r for r in pl if r and 'id' in r}
    elif isinstance(pl, dict):
        by_id = {str(k): v for k, v in pl.items() if v}
    else:
        return None
    lb = dict(DEFAULT_LB)
    for k, v in (doc.get('league_base') or {}).items():
        if v is not None and v > 0:
            lb[k] = float(v)
    return {
        'by_id': by_id,
        'lb': lb,
        'env_mean': doc.get('env_mean'),
        'through': doc.get('through'),
        'seasons': doc.get('seasons'),
        'raw': doc,
    }


def load_gterms(path=None):
    """Load nba/data/granular_terms.json or None."""
    p = path or os.path.join(DATA, 'granular_terms.json')
    if not os.path.exists(p):
        return None
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return None


def slim_gi(gi_doc):
    """Compact page-inline representation of granular_impact.json (~120 KB vs 552 KB)."""
    if not gi_doc:
        return None
    raw = gi_doc['raw'] if 'raw' in gi_doc else gi_doc
    pl = raw.get('players')
    rows = pl if isinstance(pl, list) else list((pl or {}).values())
    out = {}
    for r in rows:
        pid = str(r['id'])
        d = r.get('def') or {}
        o = r.get('off') or {}
        imp = r.get('impact') or {}
        out[pid] = {
            'd': [d.get(k, 0.0) for k in DEF_KEYS],
            'o': [o.get(k, 0.0) for k in OFF_KEYS],
            'n': [imp.get('off', 0.0), imp.get('def', 0.0), imp.get('net', 0.0)],
            'pl': [r.get('off_plays', 0), r.get('def_plays', 0)],
        }
    em_raw = raw.get('env_mean')
    em = None
    if em_raw and em_raw.get('def') and em_raw.get('off'):
        em = {
            'd': [round(float(em_raw['def'].get(k, 0.0)), 4) for k in DEF_KEYS],
            'o': [round(float(em_raw['off'].get(k, 0.0)), 4) for k in OFF_KEYS],
        }
    return {
        'through': raw.get('through'),
        'seasons': raw.get('seasons'),
        'lb': {k: (raw.get('league_base') or {}).get(k, DEFAULT_LB[k]) for k in DEFAULT_LB},
        'em': em,
        'dk': list(DEF_KEYS),
        'ok': list(OFF_KEYS),
        'p': out,
    }


def _player_vecs(gi_by_id, pid):
    r = gi_by_id.get(str(pid))
    if not r:
        return None, None
    if 'def' in r:
        return r['def'], r['off']
    # Slim format fallback
    d = {k: r['d'][i] for i, k in enumerate(DEF_KEYS)}
    o = {k: r['o'][i] for i, k in enumerate(OFF_KEYS)}
    return d, o


def opp_env(gi_by_id, opp_mins, env_mean=None):
    """Compute 5-man minutes-weighted active opponent granular environment.

    opp_mins: {pid: projected_minutes} for the opponent team tonight (excluding Out/Doubtful/Inactive).
    env_mean: optional {'def': {k: float}, 'off': {k: float}} active 30-team league baseline to center deltas around 0.
    Returns {'def': {k: float}, 'off': {k: float}, 'cov': float, 'tot_min': float} or None.
    """
    if not gi_by_id or not opp_mins:
        return None
    tot = 0.0
    cov = 0.0
    d_sum = {k: 0.0 for k in DEF_KEYS}
    o_sum = {k: 0.0 for k in OFF_KEYS}
    for pid, m in opp_mins.items():
        if not (m and m > 0):
            continue
        mf = float(m)
        tot += mf
        dv, ov = _player_vecs(gi_by_id, pid)
        if dv is not None:
            cov += mf
            for k in DEF_KEYS:
                d_sum[k] += mf * dv.get(k, 0.0)
            for k in OFF_KEYS:
                o_sum[k] += mf * ov.get(k, 0.0)
    if tot < MIN_OPP_MINS or (cov / tot) < MIN_COVERAGE:
        return None
    scale = 5.0 / tot
    em_d = (env_mean or {}).get('def') or {}
    em_o = (env_mean or {}).get('off') or {}
    return {
        'def': {k: d_sum[k] * scale - float(em_d.get(k, 0.0)) for k in DEF_KEYS},
        'off': {k: o_sum[k] * scale - float(em_o.get(k, 0.0)) for k in OFF_KEYS},
        'cov': cov / tot,
        'tot_min': tot,
    }


def _single_idx(stat, env, diet_p=None, lb=None):
    """Granular matchup index for one atomic stat (pts, reb, ast, 3pm, stl, blk, tov). Positive = favors Over."""
    if not env:
        return None
    L = lb or DEFAULT_LB
    D = env['def']
    O = env['off']

    d_rim_fg = D['rim_fg'] / L['rim_fg']
    d_rim_fr = D['rim_freq'] / L['rim_freq']
    d_smid_fg = D['smid_fg'] / L['smid_fg']
    d_lmid_fg = D['lmid_fg'] / L['lmid_fg']
    d_c3_fr = D['c3_freq'] / L['c3_freq']
    d_ab3_fr = D['ab3_freq'] / L['ab3_freq']
    d_ft_fr = D['ft_trip_freq'] / L['ft_trip_freq']
    d_tov = D['tov'] / L['tov']
    d_orb = D['orb'] / L['orb']
    o_orb = O['orb'] / L['orb']
    o_tov = O['tov'] / L['tov']
    o_rim_fr = O['rim_freq'] / L['rim_freq']
    o_rim_fg = O['rim_fg'] / L['rim_fg']

    if stat == 'pts':
        w_rim, w_mid, w_c3, w_ab3 = LG_SHOT_MIX
        if diet_p and diet_p.get('zone'):
            fga = float(diet_p.get('fga') or 0.0)
            w = min(1.0, fga / 150.0)
            z = diet_p['zone']
            p_rim = float(z.get('ra', 0.0)) + 0.5 * float(z.get('paint', 0.0))
            p_mid = 0.5 * float(z.get('paint', 0.0)) + float(z.get('mid', 0.0))
            p_c3 = float(z.get('c3', 0.0))
            p_ab3 = float(z.get('ab3', 0.0))
            s_tot = p_rim + p_mid + p_c3 + p_ab3
            if s_tot > 0.05:
                p_rim, p_mid, p_c3, p_ab3 = p_rim / s_tot, p_mid / s_tot, p_c3 / s_tot, p_ab3 / s_tot
                w_rim = w * p_rim + (1.0 - w) * LG_SHOT_MIX[0]
                w_mid = w * p_mid + (1.0 - w) * LG_SHOT_MIX[1]
                w_c3 = w * p_c3 + (1.0 - w) * LG_SHOT_MIX[2]
                w_ab3 = w * p_ab3 + (1.0 - w) * LG_SHOT_MIX[3]
        return (
            w_rim * (d_rim_fg + d_rim_fr)
            + w_mid * (0.5 * (d_smid_fg + d_lmid_fg))
            + w_c3 * d_c3_fr
            + w_ab3 * d_ab3_fr
            + 0.10 * d_ft_fr
            - 0.15 * d_tov
        )

    if stat == '3pm':
        s_c3, s_ab3 = 0.25, 0.75
        if diet_p and diet_p.get('zone'):
            z = diet_p['zone']
            fga = float(diet_p.get('fga') or 0.0)
            p_c3 = float(z.get('c3', 0.0))
            p_ab3 = float(z.get('ab3', 0.0))
            s3 = p_c3 + p_ab3
            if fga > 0 and s3 > 0.05:
                n3 = fga * s3
                w = n3 / (n3 + 50.0)
                s_c3 = w * (p_c3 / s3) + (1.0 - w) * 0.25
                s_ab3 = 1.0 - s_c3
        return s_c3 * d_c3_fr + s_ab3 * d_ab3_fr

    if stat == 'reb':
        return 0.35 * d_orb - 0.65 * o_orb - 0.25 * o_rim_fg

    if stat == 'ast':
        a_rim, a_smid, a_lmid, a_c3, a_arc3 = LG_AST_MIX
        if diet_p and diet_p.get('ast_share'):
            n_ast = float(diet_p.get('ast') or 0.0)
            if n_ast > 0:
                w = n_ast / (n_ast + 40.0)
                sh = diet_p['ast_share']
                a_rim = w * float(sh.get('rim', 0.0)) + (1.0 - w) * LG_AST_MIX[0]
                a_smid = w * float(sh.get('smid', 0.0)) + (1.0 - w) * LG_AST_MIX[1]
                a_lmid = w * float(sh.get('lmid', 0.0)) + (1.0 - w) * LG_AST_MIX[2]
                a_c3 = w * float(sh.get('c3', 0.0)) + (1.0 - w) * LG_AST_MIX[3]
                a_arc3 = w * float(sh.get('arc3', 0.0)) + (1.0 - w) * LG_AST_MIX[4]
        return (
            a_rim * (d_rim_fg + d_rim_fr)
            + a_smid * d_smid_fg
            + a_lmid * d_lmid_fg
            + a_c3 * d_c3_fr
            + a_arc3 * d_ab3_fr
            - 0.20 * d_tov
        )

    if stat == 'tov':
        return d_tov

    if stat == 'stl':
        return o_tov

    if stat == 'blk':
        return o_rim_fr

    return None


def granular_idx(stat, env, diet_p=None, rate=None, lb=None):
    """Granular matchup index for atomic or combo stats (positive = favors Over)."""
    if not env:
        return None
    if stat in COMBO:
        parts = COMBO[stat]
        vals = []
        wts = []
        for c in parts:
            v = _single_idx(c, env, diet_p=diet_p, lb=lb)
            if v is None:
                return None
            vals.append(v)
            wts.append(float(rate.get(c, 0.0)) if rate else 1.0)
        tot = sum(wts)
        if tot <= 0:
            wts = [1.0] * len(parts)
            tot = float(len(parts))
        return sum(v * w for v, w in zip(vals, wts)) / tot
    return _single_idx(stat, env, diet_p=diet_p, lb=lb)


def granular_term(stat, mu, env, gterms, diet_p=None, rate=None, lb=None):
    """Stat-unit projection adjustment: mu * (clip(1 + beta * idx) - 1), or 0.0 if disabled/undefined."""
    if not gterms or not gterms.get('enabled') or not env or not (mu > 0):
        return 0.0
    cfg = (gterms.get('stats') or {}).get(stat)
    if not cfg:
        return 0.0
    beta = float(cfg.get('beta') or 0.0)
    if beta == 0.0:
        return 0.0
    idx = granular_idx(stat, env, diet_p=diet_p, rate=rate, lb=lb)
    if idx is None:
        return 0.0
    lo, hi = gterms.get('clip', [0.85, 1.15])
    return mu * (min(hi, max(lo, 1.0 + beta * idx)) - 1.0)


def granular_signal(stat, idx):
    """Signal check direction ('O' | 'U' | None) from granular matchup index."""
    if idx is None:
        return None
    cut = SIG_CUTS.get(stat)
    if cut is None:
        return None
    return 'O' if idx >= cut else 'U' if idx <= -cut else None


def granular_grade_pts(stat, idx):
    """Symmetric grade contribution (+1 / 0 / -1, positive = Over; matches form and context weight)."""
    sig = granular_signal(stat, idx)
    return 1 if sig == 'O' else -1 if sig == 'U' else 0

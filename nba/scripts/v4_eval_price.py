#!/usr/bin/env python3
"""
Prop model V4: the shared PRICE evaluation for every feature family (docs/prop-model-v4-prereg.md, usage in docs/prop-model-v4-eval-infra.md).

The F1/F2/... evals score projection error (RMSE, MAE, bias) and write the candidate's projections. This script takes the same incumbent walk rows and one
candidate projections JSON and prices both on IDENTICAL rows with the prior pipeline's own functions (build_prop_model_v2 / _v3 / _v3_full / build_prop_model):
fit stacker + spread + line calibration on the fit season (2024-25) for the incumbent only, frozen for the candidate; model-only and blended log loss and Brier
against the ESPN pre-tip close and the Kalshi ladder; calibration deciles; gated Kalshi ROI after fees with the pipeline's game-clustered z; and the number of
incumbent GO cells kept. Output is one JSON plus one markdown table in the prereg's bar format (pass/fail per bar).

  nba/.venv/bin/python nba/scripts/v4_eval_price.py eval --rows nba/raw/v4/walk_rows_incumbent.json --cand nba/raw/v4/f1/eval_fit2025_test2026.json --fit 2025 --test 2026 --confirm-look N
  nba/.venv/bin/python nba/scripts/v4_eval_price.py eval --rows ... --cand nba/raw/v4/f1/eval_fit2024_test2025.json --fit 2024 --test 2025     (plumbing run in the fit window)
  nba/.venv/bin/python nba/scripts/v4_eval_price.py selftest      incumbent-vs-incumbent (all deltas exactly 0) and a noisy candidate on 2024-25 (all deltas worse); never reads 2025-26

The candidate JSON is what v4_f1_schedule.py / v4_f2_lineups.py eval write: {fit, test, base, projections: {game_id, player_id, pts, reb, ast, 3pm}}.
Refuses to score 2025-26 (test 2026) without --confirm-look N, the same rule as the feature evals. Reads and writes nothing under nba/data; scratch in nba/raw/v4.
Use nba/.venv/bin/python (numpy, pandas; lightgbm only for build_cap_pm_override.py).
"""
import argparse, datetime as dt, json, math, os, sys
from collections import defaultdict
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
RAWV4 = os.path.join(HERE, '..', 'raw', 'v4')
DEFAULT_PM = os.path.join(RAWV4, 'cap_pm.json')
STATS = ['pts', 'reb', 'ast', '3pm']
SOURCES = ['kalshi', 'espn']
LL_BAR = 0.0005            # prereg: blended log loss change must stay under +0.0005
RMSE_BAR_PCT, RMSE_BAR_T, OTHER_RMSE_PCT = -0.5, 2.5, 0.3
GATE_LL, GATE_T = 0.0010, 2.5
MIN_BLEND = 200            # build_prop_model.blend() returns None below this many rows


def refuse_2026(test, confirm_look):
    if test == 2026 and not confirm_look:
        sys.exit('REFUSED: scoring 2025-26 is a logged look (prop-model-v4-prereg.md, experiment-log.md). Log the look, then pass --confirm-look N with the running count.')


def clustered_t(d, groups):
    """t of mean(d) with game-clustered standard error. The same formula as v4_f1_schedule.clustered_t / v4_f2_lineups.clustered_t."""
    d = np.asarray(d, dtype=float)
    g = np.asarray(groups)
    if len(d) == 0:
        return float('nan')
    sums, cnt = defaultdict(float), defaultdict(int)
    for x, k in zip(d, g):
        sums[k] += x
        cnt[k] += 1
    n = len(d)
    dbar = sum(sums.values()) / n
    ss = sum((s - dbar * cnt[k]) ** 2 for k, s in sums.items())
    se = math.sqrt(ss) / n
    return dbar / se if se > 0 else 0.0


# ── context: the incumbent, built once per process ───────────────────────────────────────────────────────────────────────────────────────────────
class Context:
    """Incumbent walk, stacker, spread and line calibration fit on V2.FIT (2024-25) only, exactly as build_prop_model_v2.main() does for one model."""

    def __init__(self, pm_override):
        if pm_override:
            os.environ['PROP_V2_PM_OVERRIDE'] = pm_override          # read at import time by build_prop_model_v2
        import nba_common as C
        import build_prop_model_v2 as V2, build_prop_model_v3 as A, build_prop_model_v3_full as F
        from build_prop_model import pav
        self.C, self.V2, self.A, self.F = C, V2, A, F
        self.pm_override = pm_override
        I = F.inputs()
        self.recs = F.walk_v2(I)
        fit = [r for r in self.recs if r['season'] == V2.FIT]
        self.stk = V2.fit_stacker(fit)
        self.mu = lambda r: V2.mu2(r, self.stk)
        self.var = V2.fit_var(fit, self.mu, True)
        self.by_all = A.by_rec(self.recs)
        espn, kal = A.load_markets(self.by_all)
        self.espn_all, self.kal_all = espn, kal
        self.cal = {}
        for m in STATS:       # V2.main: pav on the FIT season's ESPN open lines with the incumbent's own mean and spread
            pts = [(V2.p_over(m, self.mu(x['r'])[m], x['L'], self.var, (V2.minrate(x['r'], m) * x['r']['sdm']) ** 2), 1 if x['over'] else 0)
                   for x in espn.get((str(V2.FIT), m, 'open'), [])]
            self.cal[m] = pav(pts)
        games = {g['game_id']: g for g in C.games(V2.SEASONS)}
        self.tip = {gid: g['tip_et'].timestamp() for gid, g in games.items()}
        self.rec_by_key = {(r['gid'], r['aid']): r for r in self.recs}

    def check_rows(self, rows_path):
        """The incumbent rows file (dump_walk_rows.py output) must be the same walk: refit column equals this process's incumbent mean for every row."""
        rows = json.load(open(rows_path))
        worst, miss, n = 0.0, 0, 0
        for gid, aid, season, pm, st in rows:
            r = self.rec_by_key.get((int(gid), aid))
            if r is None:
                miss += 1
                continue
            m = self.mu(r)
            for s in STATS:
                worst = max(worst, abs(m[s] - st[s][2]))
            n += 1
        return {'rows': len(rows), 'matched': n, 'missing': miss, 'max_abs_refit_diff': worst}


def load_candidate(path):
    d = json.load(open(path))
    P = d['projections']
    cand = {(int(g), int(a)): {s: float(P[s][i]) for s in STATS} for i, (g, a) in enumerate(zip(P['game_id'], P['player_id']))}
    return d, cand


def identity_candidate(ctx, season, noise=0.0, seed=7):
    """Candidate built from the incumbent's own refit mean for one season (noise = relative sd; 0 = exactly the incumbent)."""
    rng = np.random.default_rng(seed)
    out = {}
    for r in ctx.recs:
        if r['season'] != season:
            continue
        m = ctx.mu(r)
        out[(r['gid'], r['aid'])] = {s: (max(0.0, m[s] * (1 + noise * float(rng.standard_normal()))) if noise else m[s]) for s in STATS}
    return out


# ── evaluation ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def evaluate(ctx, cand, fit, test, label, confirm_look=None, notes=None, synthetic_ladder=False):
    V2, A = ctx.V2, ctx.A
    from build_prop_model import blend, blend_prob
    refuse_2026(test, confirm_look)
    if test not in (2025, 2026):
        sys.exit('test must be 2025 (fit-window plumbing run) or 2026 (the look)')
    if test == 2026 and fit != 2025:
        sys.exit('the look is fit 2025 test 2026')
    keys = {k for k in cand if (r := ctx.rec_by_key.get(k)) is not None and r['season'] == test}
    dropped = len(cand) - len(keys)
    # restrict everything to identical rows; nothing outside the test season is ever scored (no 2025-26 outcome is touched in a fit-window run)
    rt = [ctx.rec_by_key[k] for k in sorted(keys)]
    inc_mu = {(r['gid'], r['aid']): ctx.mu(r) for r in rt}
    out = {'label': label, 'fit': fit, 'test': test, 'confirm_look': confirm_look, 'rows_test_candidate': len(keys), 'dropped_no_walk_row': dropped,
           'pricing_fit_season': V2.FIT, 'in_sample_note': ('pricing model (stacker, spread, calibration) was fit on the test season itself: plumbing run only, never a verdict'
                                                          if test == V2.FIT else None), 'notes': notes or [], 'stats': {}, 'sources': {}}

    # 1. projection accuracy (all candidate rows, the same set the feature evals score), halves by tip time
    tips = np.array([ctx.tip[r['gid']] for r in rt])
    cut = np.quantile(tips, 0.5)
    half = (tips > cut).astype(int)
    gids = np.array([r['gid'] for r in rt])
    shift = {}
    for s in STATS:
        yt = np.array([r['y'][s] for r in rt]); b0 = np.array([inc_mu[(r['gid'], r['aid'])][s] for r in rt]); b1 = np.array([cand[(r['gid'], r['aid'])][s] for r in rt])
        e0, e1 = b0 - yt, b1 - yt
        d = e0 ** 2 - e1 ** 2
        st = {'n': len(yt), 'rmse0': float(math.sqrt((e0 ** 2).mean())), 'rmse1': float(math.sqrt((e1 ** 2).mean())), 'mae0': float(np.abs(e0).mean()), 'mae1': float(np.abs(e1).mean()),
              'bias0': float(e0.mean()), 'bias1': float(e1.mean())}
        st['drmse_pct'] = 100 * (st['rmse1'] / st['rmse0'] - 1)
        st['t'] = clustered_t(d, gids)
        for h in (0, 1):
            m = half == h
            rm0, rm1 = math.sqrt((e0[m] ** 2).mean()), math.sqrt((e1[m] ** 2).mean())
            st[f'h{h}_drmse_pct'] = 100 * (rm1 / rm0 - 1) if rm0 else 0.0
            st[f'h{h}_t'] = clustered_t(d[m], gids[m])
        out['stats'][s] = st
        shift[s] = float(np.abs(b1 - b0).mean())
    out['mean_abs_shift_vs_incumbent'] = shift

    # 2. price rows on identical rows: ESPN pre-tip close (2025-26) or, in a fit-window run, the 2024-25 open line (a proxy; there is no 2024-25 close), Kalshi (2025-26 only)
    keep = lambda rows: [x for x in rows if (x['r']['gid'], x['r']['aid']) in keys]
    espn_src = 'close' if test == 2026 else 'open'
    espn = {('2026', m, 'close'): keep(ctx.espn_all.get((str(test), m, espn_src), [])) for m in STATS}
    kal = {m: keep(ctx.kal_all.get(m, [])) for m in STATS} if test == 2026 else {m: [] for m in STATS}
    out['espn_source'] = f'2025-26 pre-tip close' if test == 2026 else '2024-25 OPEN line (proxy for the close; not the same price)'
    out['kalshi_source'] = 'ladder pre-tip price, 2025-26' if test == 2026 else 'none (no 2024-25 Kalshi data exists)'
    if synthetic_ladder:    # selftest only, fit window only: the 2024-25 ESPN open lines relabelled as a Kalshi-shaped ladder so the Kalshi / ROI / GO-cell code path runs without touching 2025-26
        assert test == 2025
        kal = {m: [{'r': x['r'], 'L': x['L'], 'k': x['pk'], 'yes': x['over'], 'tip': int(ctx.tip[int(x['gid'])]), 'gid': x['gid']} for x in espn[('2026', m, 'close')]] for m in STATS}
        out['kalshi_source'] = 'SYNTHETIC: 2024-25 ESPN open lines relabelled as a ladder (selftest only, not a price result)'

    memo = {}

    def prob(arm):
        def f(r, m, L, c=None):
            k = (arm, r['gid'], r['aid'], m, L)
            v = memo.get(k)
            if v is None:
                mu = (inc_mu if arm == 'incumbent' else cand)[(r['gid'], r['aid'])][m]
                v = memo[k] = A.apply_cal(ctx.cal[m], V2.p_over(m, mu, L, ctx.var, (V2.minrate(r, m) * r['sdm']) ** 2))
            return v
        return f
    probs = {'incumbent': prob('incumbent'), 'candidate': prob('candidate')}

    # the prior pipeline's own evaluator (build_prop_model_v3.eval_markets): Kalshi log loss, blend t, deciles, first-half-fit / second-half-score blended log loss and gated ROI after fees
    res = {'kalshi': {}, 'espn': {}, 'blend_oos': {}, 'kalshi_bias': {}}
    old = A.MARKETS
    A.MARKETS = STATS
    try:
        A.eval_markets(res, ['incumbent', 'candidate'], probs, espn, kal)
    finally:
        A.MARKETS = old
    out['prior_pipeline'] = {'kalshi': res['kalshi'], 'espn': res['espn'], 'kalshi_bias': res['kalshi_bias'], 'blend_oos': res['blend_oos']}

    # extras on the same rows: Brier, deciles for both sources, 2-fold time cross-fit blended log loss per half (out of sample in both halves), paired game-clustered t
    def src_rows(src, m):
        if src == 'kalshi':
            return [{'gid': int(x['gid']), 'k': x['k'], 'y': bool(x['yes']), 'p0': probs['incumbent'](x['r'], m, x['L']), 'p1': probs['candidate'](x['r'], m, x['L'])} for x in kal[m]]
        return [{'gid': int(x['gid']), 'k': x['pk'], 'y': bool(x['over']), 'p0': probs['incumbent'](x['r'], m, x['L']), 'p1': probs['candidate'](x['r'], m, x['L'])}
                for x in espn[('2026', m, 'close')]]

    nll = lambda q, y: -math.log(max(1e-6, q if y else 1 - q))
    pooled = {src: {'d': [], 'g': [], 'd_h': {0: [], 1: []}, 'g_h': {0: [], 1: []}} for src in SOURCES}
    for src in SOURCES:
        out['sources'][src] = {}
        srows = {m: src_rows(src, m) for m in STATS}
        # halves for the price metrics are cut at the median tip of THIS source's own rows (ESPN lines cover only part of a season, so the candidate-row median would put them all in one half)
        stips = [ctx.tip[x['gid']] for m in STATS for x in srows[m]]
        scut = float(np.quantile(stips, 0.5)) if stips else None
        out['sources'][src + '_half_cut'] = dt.datetime.fromtimestamp(scut, dt.timezone.utc).strftime('%Y-%m-%d') if stips else None
        for m in STATS:
            rows = srows[m]
            for x in rows:
                x['h'] = int(ctx.tip[x['gid']] > scut)
            e = {'n': len(rows)}
            if not rows:
                out['sources'][src][m] = e
                continue
            e['market_logloss'] = float(np.mean([nll(x['k'], x['y']) for x in rows]))
            for arm, pk in (('incumbent', 'p0'), ('candidate', 'p1')):
                e[arm] = {'model_logloss': float(np.mean([nll(x[pk], x['y']) for x in rows])), 'model_brier': float(np.mean([(x[pk] - x['y']) ** 2 for x in rows])),
                          'deciles': A.decile_table([(x[pk], 1 if x['y'] else 0) for x in rows])}
            # cross-fit blended log loss: fit the blend (build_prop_model.blend, keep_intercept) on the other half, score this half
            loss = {'p0': [None] * len(rows), 'p1': [None] * len(rows)}
            ok = True
            for pk in ('p0', 'p1'):
                for h in (0, 1):
                    fr = [{'pm': x[pk], 'k': x['k'], 'y': x['y']} for x in rows if x['h'] != h]
                    coef = blend(fr, 'pm', 'k', 'y', keep_intercept=True)
                    if not coef:
                        ok = False
                        continue
                    for i, x in enumerate(rows):
                        if x['h'] == h:
                            loss[pk][i] = nll(blend_prob(coef, x['k'], x[pk]), x['y'])
            if ok:
                for h in (None, 0, 1):
                    idx = [i for i, x in enumerate(rows) if h is None or x['h'] == h]
                    d = [loss['p0'][i] - loss['p1'][i] for i in idx]          # > 0 means the candidate is better
                    key = 'all' if h is None else f'h{h}'
                    e.setdefault('blended', {})[key] = {'n': len(idx), 'll_inc': float(np.mean([loss['p0'][i] for i in idx])), 'll_cand': float(np.mean([loss['p1'][i] for i in idx])),
                                                       'change': -float(np.mean(d)), 'improvement': float(np.mean(d)), 't_improve': clustered_t(d, [rows[i]['gid'] for i in idx])}
                    if h is None:
                        pooled[src]['d'] += d; pooled[src]['g'] += [rows[i]['gid'] for i in idx]
                    else:
                        pooled[src]['d_h'][h] += d; pooled[src]['g_h'][h] += [rows[i]['gid'] for i in idx]
            else:
                e['blended'] = None
                e['blended_note'] = f'fewer than {MIN_BLEND} rows in a half-fold; blend not fit'
            out['sources'][src][m] = e
    pl = {}
    for src in SOURCES:
        p = pooled[src]
        pl[src] = {'n': len(p['d']), 'improvement': float(np.mean(p['d'])) if p['d'] else None, 't_improve': clustered_t(p['d'], p['g']) if p['d'] else None}
    allD = pooled['kalshi']['d'] + pooled['espn']['d']; allG = pooled['kalshi']['g'] + pooled['espn']['g']
    pl['all'] = {'n': len(allD), 'improvement': float(np.mean(allD)) if allD else None, 't_improve': clustered_t(allD, allG) if allD else None}
    out['pooled_blended_logloss'] = pl

    # 3. gated Kalshi ROI after fees (prior pipeline: first half of the ladder fits the blend, second half is bet, 3% edge, game-clustered z) and GO cells
    def go(kb, side):
        b, p = (kb or {}).get(f'blend/{side}') or {}, (kb or {}).get(f'price_only/{side}') or {}
        if b.get('roi') is None or b['roi'] <= 0:
            return False
        beats = p.get('roi') is None or b['roi'] > p['roi']
        return bool(b.get('games', 0) >= 50 and b.get('z', 0) >= 2 and beats)
    cells = {}
    for m in STATS:
        for side in ('YES', 'NO'):
            ci = {a: (res['kalshi_bias'].get(m) or {}).get(a) for a in ('incumbent', 'candidate')}
            if not ci['incumbent']:
                continue
            bi, bc = ci['incumbent'].get(f'blend/{side}') or {}, ci['candidate'].get(f'blend/{side}') or {}
            cells[f'{m}/{side}'] = {'inc_go': go(ci['incumbent'], side), 'cand_go': go(ci['candidate'], side), 'inc': bi, 'cand': bc,
                                    'roi_not_lower': (bc.get('roi') is not None and bi.get('roi') is not None and bc['roi'] >= bi['roi'])}
    verd = V2.verdicts({'kalshi_bias': res['kalshi_bias']}, ['incumbent', 'candidate']) if res['kalshi_bias'] else {}
    for m in STATS:       # cross-check: the pipeline's own per-stat verdict must agree with the cell function
        for a, ak in (('incumbent', 'inc_go'), ('candidate', 'cand_go')):
            v = (verd.get(a) or {}).get(m, 'NO-GO')
            assert v.startswith('GO') == any(c[ak] for k, c in cells.items() if k.startswith(m + '/')) or not cells, (a, m, v)
    inc_go = [k for k, c in cells.items() if c['inc_go']]
    kept = [k for k in inc_go if cells[k]['cand_go']]
    out['gated_roi'] = {'cells': cells, 'verdict_by_stat': verd, 'incumbent_go_cells': inc_go, 'kept': kept,
                        'all_go_kept': bool(inc_go) and len(kept) == len(inc_go) if inc_go else None,
                        'roi_not_lower_on_go_cells': all(cells[k]['roi_not_lower'] for k in inc_go) if inc_go else None}

    # 4. bars (prereg "Bars", one verdict per stat, then the family)
    bars = {}
    for s in STATS:
        st = out['stats'][s]
        rm_ok = all(st[f'h{h}_drmse_pct'] <= RMSE_BAR_PCT and st[f'h{h}_t'] >= RMSE_BAR_T for h in (0, 1))      # candidate better = d% negative; t is of (e0^2 - e1^2), positive when better
        ll = {}
        for src in SOURCES:
            b = (out['sources'][src].get(s) or {}).get('blended')
            ll[src] = None if not b else {h: b[h]['change'] for h in ('h0', 'h1')}
        have = [src for src in SOURCES if ll[src]]
        ll_ok = bool(have) and all(ll[src][h] < LL_BAR for src in have for h in ('h0', 'h1')) and (test != 2026 or len(have) == 2)
        worst_other = max(max(out['stats'][o]['h0_drmse_pct'], out['stats'][o]['h1_drmse_pct']) for o in STATS if o != s)
        bars[s] = {'rmse_bar': bool(rm_ok), 'blended_ll_bar': bool(ll_ok), 'll_change_by_source_half': ll, 'worst_other_rmse_pct': worst_other, 'others_ok': bool(worst_other <= OTHER_RMSE_PCT),
                   'stat_passes': bool(rm_ok and ll_ok and worst_other <= OTHER_RMSE_PCT)}
    out['bars'] = bars
    out['family_backtest_pass'] = any(b['stat_passes'] for b in bars.values())
    ship = {'1_go_cells_kept_and_roi_not_lower': (None if out['gated_roi']['all_go_kept'] is None else bool(out['gated_roi']['all_go_kept'] and out['gated_roi']['roi_not_lower_on_go_cells'])),
            '2_pooled_blended_ll_better_0.0010_t_2.5': bool(pl['all']['improvement'] is not None and pl['all']['improvement'] >= GATE_LL and pl['all']['t_improve'] >= GATE_T),
            '3_forward_shadow': 'not available (2026-27 forward only)', '4_restate_records': 'only if it ships'}
    out['ship_gate'] = ship
    out['ship_gate_note'] = ('no incumbent GO cell exists in this pipeline run, so gate 1 holds vacuously: report it as "no GO cell to keep", not as a pass' if not inc_go and test == 2026 else None)
    return out


# ── output ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def fmt_md(o):
    pf = lambda b: 'PASS' if b else 'FAIL'
    f4 = lambda x: 'n/a' if x is None else f'{x:+.4f}'
    L = [f"# V4 price evaluation: {o['label']}", '',
         f"Fit {o['fit']}, test {o['test']}{' (look ' + str(o['confirm_look']) + ')' if o['confirm_look'] else ''}. Identical rows: {o['rows_test_candidate']:,} candidate player-games "
         f"({o['dropped_no_walk_row']} candidate rows had no walk row). ESPN source: {o['espn_source']}. Kalshi source: {o['kalshi_source']}.", '']
    if o.get('in_sample_note'):
        L += [f"**Plumbing run: {o['in_sample_note']}.**", '']
    L += ['Change = candidate minus incumbent; for RMSE and log loss negative is better. Blended = logistic blend of price and model, 2-fold time cross-fit (each half scored with a blend fit on the other half). Price-metric halves are cut at each source\'s own median tip date (Kalshi ' + str(o['sources'].get('kalshi_half_cut')) + ', ESPN ' + str(o['sources'].get('espn_half_cut')) + '); RMSE halves are cut at the median tip of the candidate rows.', '',
          '## Bars (prereg), per stat', '',
          '| Stat | RMSE chg % h1 / h2 | RMSE t h1 / h2 | RMSE bar | Blended LL chg Kalshi h1 / h2 | Blended LL chg ESPN h1 / h2 | LL bar | worst other-stat RMSE % | others bar | stat |', '|---|---|---|---|---|---|---|---|---|---|']
    for s in STATS:
        st, b = o['stats'][s], o['bars'][s]
        ll = lambda src: 'n/a' if not b['ll_change_by_source_half'][src] else ' / '.join(f"{b['ll_change_by_source_half'][src][h]:+.5f}" for h in ('h0', 'h1'))
        L.append(f"| {s} | {st['h0_drmse_pct']:+.3f} / {st['h1_drmse_pct']:+.3f} | {st['h0_t']:.2f} / {st['h1_t']:.2f} | {pf(b['rmse_bar'])} | {ll('kalshi')} | {ll('espn')} | {pf(b['blended_ll_bar'])} | "
                 f"{b['worst_other_rmse_pct']:+.3f} | {pf(b['others_ok'])} | **{pf(b['stat_passes'])}** |")
    L += ['', f"**Family backtest verdict: {pf(o['family_backtest_pass'])}** (a stat must pass RMSE, blended log loss and the others bar on both halves).", '',
          '## Ship gate (informational for this look)', '', '| Gate | Result |', '|---|---|']
    g = o['gated_roi']
    L.append(f"| 1. every incumbent GO cell still GO, gated ROI not lower | {o['ship_gate']['1_go_cells_kept_and_roi_not_lower']} (incumbent GO cells {len(g['incumbent_go_cells'])}, kept {len(g['kept'])}) |")
    pl = o['pooled_blended_logloss']
    L.append(f"| 2. pooled blended LL better by 0.0010, clustered t 2.5 | {pf(o['ship_gate']['2_pooled_blended_ll_better_0.0010_t_2.5'])}: all {f4(pl['all']['improvement'])} (t {pl['all']['t_improve'] if pl['all']['t_improve'] is None else round(pl['all']['t_improve'], 2)}), "
             f"Kalshi {f4(pl['kalshi']['improvement'])}, ESPN {f4(pl['espn']['improvement'])} (improvement = incumbent minus candidate) |")
    L += ['| 3. forward shadow | not available (2026-27 forward only) |', '']
    if o.get('ship_gate_note'):
        L += [o['ship_gate_note'] + '.', '']
    L += ['## Projection accuracy (all candidate rows)', '', '| Stat | n | RMSE inc | RMSE cand | chg % | t | MAE inc | MAE cand | bias inc | bias cand | mean abs shift |', '|---|---|---|---|---|---|---|---|---|---|---|']
    for s in STATS:
        st = o['stats'][s]
        L.append(f"| {s} | {st['n']:,} | {st['rmse0']:.4f} | {st['rmse1']:.4f} | {st['drmse_pct']:+.3f} | {st['t']:.2f} | {st['mae0']:.4f} | {st['mae1']:.4f} | {st['bias0']:+.4f} | {st['bias1']:+.4f} | {o['mean_abs_shift_vs_incumbent'][s]:.4f} |")
    for src, title in (('kalshi', 'Kalshi ladder'), ('espn', 'ESPN ' + ('pre-tip close' if o['test'] == 2026 else '2024-25 open (proxy)'))):
        L += ['', f'## {title}: log loss and Brier', '', '| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |', '|---|---|---|---|---|---|---|---|---|---|---|']
        for s in STATS:
            e = o['sources'][src].get(s) or {}
            if not e.get('n'):
                L.append(f'| {s} | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |')
                continue
            b = (e.get('blended') or {}).get('all')
            L.append(f"| {s} | {e['n']:,} | {e['market_logloss']:.4f} | {e['incumbent']['model_logloss']:.4f} | {e['candidate']['model_logloss']:.4f} | {e['incumbent']['model_brier']:.4f} | {e['candidate']['model_brier']:.4f} | "
                     + (f"{b['ll_inc']:.5f} | {b['ll_cand']:.5f} | {b['change']:+.5f} | {b['t_improve']:.2f} |" if b else 'n/a | n/a | n/a | n/a |'))
    L += ['', '## Calibration deciles (hit rate minus mean model P(over), by model-P decile; n shown; deciles under 100 rows omitted)', '']
    for src in SOURCES:
        for s in STATS:
            e = o['sources'][src].get(s) or {}
            if not e.get('n'):
                continue
            for arm in ('incumbent', 'candidate'):
                L.append(f"- {src} {s} {arm}: " + ', '.join(f"{b:.1f}: {hit - mp:+.3f} (n {n})" for b, n, mp, hit in e[arm]['deciles']))
    L += ['', '## Gated Kalshi ROI after fees (3% edge, blend fit on the first half of the ladder, bet on the second; z by game)', '']
    if not g['cells']:
        L.append('No Kalshi rows in this run.')
    else:
        L += ['| Cell | inc ROI (n, z) | cand ROI (n, z) | inc GO | cand GO | ROI not lower |', '|---|---|---|---|---|---|']
        r_ = lambda b: 'none' if not b or b.get('roi') is None else f"{b['roi']:+.1%} ({b['n']:,}, z {b['z']})"
        for k, c in g['cells'].items():
            L.append(f"| {k} | {r_(c['inc'])} | {r_(c['cand'])} | {c['inc_go']} | {c['cand_go']} | {c['roi_not_lower']} |")
        L += ['', f"Incumbent GO cells: {g['incumbent_go_cells'] or 'none'}; kept by the candidate: {g['kept'] or 'none'}. Per-stat gate labels: {g['verdict_by_stat']}"]
    L += ['']
    return '\n'.join(L)


def write(o, out):
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    json.dump(o, open(out + '.json', 'w'), indent=1, default=float)
    open(out + '.md', 'w').write(fmt_md(o))
    print(fmt_md(o))
    print('wrote', os.path.relpath(out + '.json'), 'and', os.path.relpath(out + '.md'))


def cmd_eval(a):
    refuse_2026(a.test, a.confirm_look)
    d, cand = load_candidate(a.cand)
    if d.get('test') is not None and int(d['test']) != a.test:
        sys.exit(f"candidate JSON was written for test {d['test']}, not {a.test}")
    if d.get('base', 'refit') != 'refit':
        sys.exit("this evaluator prices the 'refit' base only (the feature evals' default); candidate JSON says base=" + str(d.get('base')))
    ctx = Context(a.pm_override)
    chk = ctx.check_rows(a.rows)
    print('incumbent rows check:', chk)
    if chk['max_abs_refit_diff'] > 1e-6 or chk['missing']:
        sys.exit('REFUSED: --rows is not the walk this process rebuilt (different PROP_V2_PM_OVERRIDE or a stale file). Regenerate with build_cap_pm_override.py + dump_walk_rows.py.')
    notes = [f"rows check {chk}", f"candidate file {os.path.relpath(a.cand)}"]
    out = evaluate(ctx, cand, a.fit, a.test, a.label or os.path.basename(a.cand), a.confirm_look, notes)
    big = {s: round(v, 3) for s, v in out['mean_abs_shift_vs_incumbent'].items() if v > 0.05 * out['stats'][s]['rmse0']}
    if big:
        print('WARNING: candidate differs from the incumbent by a large average amount', big, '(if it was built on a different walk-rows file the comparison is invalid)')
    write(out, a.out or os.path.join(RAWV4, f"price_eval_{os.path.splitext(os.path.basename(a.cand))[0]}"))


def cmd_selftest(a):
    ctx = Context(a.pm_override)
    chk = ctx.check_rows(a.rows)
    print('incumbent rows check:', chk)
    res = {}
    ident = evaluate(ctx, identity_candidate(ctx, 2025), 2024, 2025, 'selftest: incumbent vs incumbent (2024-25)', None, ['identity candidate from the refit column'], synthetic_ladder=True)
    write(ident, os.path.join(RAWV4, 'price_selftest_identity'))
    noisy = evaluate(ctx, identity_candidate(ctx, 2025, noise=a.noise), 2024, 2025, f'selftest: noisy candidate sd {a.noise} (2024-25)', None, [f'multiplicative gaussian noise sd {a.noise}, seed 7'], synthetic_ladder=True)
    write(noisy, os.path.join(RAWV4, 'price_selftest_noisy'))
    # assertions
    z = []
    for s in STATS:
        st = ident['stats'][s]
        z += [st['drmse_pct'], st['mae1'] - st['mae0'], st['bias1'] - st['bias0']] + [st[f'h{h}_drmse_pct'] for h in (0, 1)]
        for src in SOURCES:
            e = ident['sources'][src].get(s) or {}
            if e.get('n'):
                z += [e['candidate']['model_logloss'] - e['incumbent']['model_logloss'], e['candidate']['model_brier'] - e['incumbent']['model_brier']]
                z += [e['blended'][k]['change'] for k in ('all', 'h0', 'h1')]
    for k, c in ident['gated_roi']['cells'].items():       # the Kalshi-shaped path: ROI, z, n, games and GO flags identical between arms
        z += [0.0 if (c['inc'] == c['cand'] and c['inc_go'] == c['cand_go']) else 1.0]
    for m in STATS:
        pk = ident['prior_pipeline']['kalshi'].get(m)
        if pk:
            z += [pk['candidate']['logloss'] - pk['incumbent']['logloss'], pk['candidate']['blend_oos_logloss'] - pk['incumbent']['blend_oos_logloss']]
    zp = ident['pooled_blended_logloss']['all']['improvement']
    print('IDENTITY: max |delta| over', len(z), 'deltas =', max(abs(x) for x in z), '; pooled improvement', zp)
    assert all(x == 0 for x in z) and zp == 0, 'identity run produced a non-zero delta'
    worse = []
    for s in STATS:
        st = noisy['stats'][s]
        worse += [('rmse', s, st['drmse_pct'] > 0), ('rmse_h0', s, st['h0_drmse_pct'] > 0), ('rmse_h1', s, st['h1_drmse_pct'] > 0)]
        e = noisy['sources']['espn'].get(s) or {}
        if e.get('n'):
            worse += [('model_ll', s, e['candidate']['model_logloss'] > e['incumbent']['model_logloss']), ('brier', s, e['candidate']['model_brier'] > e['incumbent']['model_brier']),
                      ('blended_ll', s, e['blended']['all']['change'] > 0)]
    bad = [w for w in worse if not w[2]]
    print('NOISY: checks that went the wrong way:', bad or 'none', '; family pass', noisy['family_backtest_pass'], '; pooled improvement', noisy['pooled_blended_logloss']['all']['improvement'])
    assert not bad and not noisy['family_backtest_pass']
    print('SELFTEST PASS')


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    for name in ('eval', 'selftest'):
        p = sp.add_parser(name)
        p.add_argument('--rows', default=os.path.join(RAWV4, 'walk_rows_incumbent.json'))
        p.add_argument('--pm-override', default=DEFAULT_PM, help='cap minutes file the incumbent rows were built with (build_cap_pm_override.py output)')
        if name == 'eval':
            p.add_argument('--cand', required=True); p.add_argument('--fit', type=int, required=True); p.add_argument('--test', type=int, required=True)
            p.add_argument('--confirm-look', type=int, default=None); p.add_argument('--out', default=None); p.add_argument('--label', default=None)
        else:
            p.add_argument('--noise', type=float, default=0.25)
    a = ap.parse_args()
    (cmd_eval if a.cmd == 'eval' else cmd_selftest)(a)


if __name__ == '__main__':
    main()

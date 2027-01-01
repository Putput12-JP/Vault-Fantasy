#!/usr/bin/env python3
"""
Render the app page (nba/projections.html) from ui/projections.template.html with its data inlined,
since an artifact page cannot fetch local files. Called by build_player_projections.py and
build_data_health.py; run it alone to re-render after a template change.

  python3 nba/scripts/render_app.py          # the website page: the track-record snapshot (data/track.json) and the photos (img/) stay files beside it
  python3 nba/scripts/render_app.py --full   # self-contained copy for an artifact (nba/projections.full.html, not committed)
"""
import base64, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', 'data')


def load(name):
    path = os.path.join(DATA, name)
    return json.load(open(path)) if os.path.exists(path) else None


def lean_backfill():
    """Counts only (the page quotes none of its rows): games and graded, not-held leans of data/lean_backfill.json."""
    d = load('lean_backfill.json')
    return d and {'games': d['games'], 'rows': [r for r in d['rows'] if not r[17] and r[20] in ('W', 'L')]}


def backtest(v2):
    """Each GO / WATCH signal's 2025-26 out-of-sample Kalshi result, keyed stat|kalshi|side (Track Record compares)."""
    out = {}
    for m, v in v2['verdict']['v2'].items():
        if v.startswith(('GO', 'WATCH')) and '(' in v:
            side = v.split('(')[1].rstrip(')')
            b = v2.get('kalshi_bias', {}).get(m, {}).get('v2', {}).get(f'blend/{side}') or {}
            out[f'{m}|kalshi|{side}'] = {'gate': v.split()[0].lower(), 'roi': b.get('roi'), 'n': b.get('n'), 'z': b.get('z')}
    return out


def consensus_params():
    """The consensus engine's fitted Kalshi blend (a + b logit(consensus) + c logit(model), per stat, from the ladder test)
    and its verdicts by stat and side (build_consensus.py)."""
    cb = load('consensus_backtest.json')
    if not cb:
        return None
    lad = cb['tests'].get('kalshi_ladder', {})
    return {'kalshi': {m: d['blends']['consensus + model'] for m, d in lad.items() if d.get('blends')},
            'verdict': {m: v.get('consensus + model', {}) for m, v in cb['verdicts'].get('kalshi_ladder', {}).items()},
            'generated': cb['generated']}


def extra():
    """The extra markets (build_prop_model_extra.py): variance and a standing NO-GO, plus a plain
    scorecard against ESPN's 2025-26 closing lines. Merged into the pricing and model state so the page prices them like any stat."""
    return load('prop_model_extra.json')


def extra_rates():
    """The extra markets' per-minute rates through the last finished game (extra_rates.json, refresh_extra_rates.py, daily) over the ones
    stored when the model was built. Rates only: variance and verdicts always come from prop_model_extra.json. A player in neither has none."""
    return {**((extra() or {}).get('rates') or {}), **((load('extra_rates.json') or {}).get('rates') or {})}


def psig():
    """data/prop_signals.json (build_prop_signals.py) without the per-night agree buckets the page does not use; None when missing."""
    try:
        d = json.load(open(os.path.join(DATA, 'prop_signals.json')))
    except (OSError, ValueError):
        return None
    o = {k: d.get(k) for k in ('first', 'through', 'n', 'half', 'sig', 'level', 'tier', 'tier_days', 'agree', 'stat_agree', 'stat_tier', 'restated', 'lock_min', 'lock_fallback_min')}
    try:                                                   # prop grades (build_prop_grades.py): the record behind each A+ to D grade
        g = json.load(open(os.path.join(DATA, 'prop_grades.json')))
        o['grade'] = {k: g.get(k) for k in ('first', 'through', 'n', 'half', 'grade', 'side', 'agree', 'stat', 'a3', 'h1', 'h2', 'grade_days', 'cube_agree', 'cube_tier', 'sig_fwd', 'presets', 'mpreset_fwd', 'preset_fwd_by', 'restated', 'rebuilt', 'lock_min', 'lock_fallback_min')}
    except (OSError, ValueError):
        o['grade'] = None
    return o


def copula():
    """Same-game combos on the prop page: each tested prop pair's correlation and whether it was kept (build_copula_fit.py)."""
    c = load('copula_corr.json')
    return c and {'verdict': c['verdict'], 'games': (c.get('test') or {}).get('games'),
                  'fam': [[f['rel'], f['a'], f['b'], f['rho'], f['n'], f['keep'], f.get('lift50')] for f in c['families']]}


def with_extra(d):
    st = extra()
    if d and st:
        d['variance'] = {**d['variance'], **st['variance']}
        d['verdict'] = {**d.get('verdict', {}), **st['verdict']}
        d['extra'] = {'accuracy': st['accuracy'], 'espn_2026': st['espn_2026'], 'why': st['why']}
    return d


def projections():
    """player_projections.json for the page, with the extra markets' per-minute rates filled in where a player's rate dict lacks them
    (never overwriting: the existing stats' rates, fga included, are what the other models were fit on)."""
    d = load('player_projections.json')
    rates = extra_rates()
    if d and rates:
        for t in d['teams'].values():
            for p in t['players']:
                for k, v in (rates.get(str(p['id'])) or {}).items():
                    p['rate'].setdefault(k, v)
    return d


def model_state():
    m = load('model_state.json')
    st = extra()
    if m and st:                        # per-minute steal / block / turnover rates ride in each player's rate state
        # tonight's board gets the daily rates; the example is a game from last season, so it keeps the stored ones (no later games in them)
        for side, src in (('live', extra_rates()), ('example', st['rates'])):
            for pid, p in ((m.get(side) or {}).get('players') or {}).items():
                rates = src.get(str(pid))
                if rates and p.get('r'):
                    p['r'].update(rates)
                if rates and p.get('rate'):
                    p['rate'].update(rates)
    return m


def pricing():
    return with_extra(pricing_base())


def pricing_base():
    """What the page needs to price a prop the way the backtest did. Prop model v2 when it has been built
    (build_prop_model_v2.py): stacker weights, variance with the minutes term, calibration, and blend weights fit
    on all the priced history (Kalshi 2025-26, ESPN 2024-25 open + 2025-26 close). Else v1's held-out blend."""
    coef = lambda c: c and {'a': round(c['a'], 4), 'wm': round(c['w_market'], 4), 'wp': round(c['w_model'], 4), 't': c.get('t')}
    # Zero-fit convex closing blend for sportsbooks (docs/minutes-m6-signals-grades-v2.md): replaces opening-line-fitted
    # blend_live['book'] (whose wm + wp > 1.15 and negative intercept inverted sportsbook Edge OOS).
    book_close = {'a': 0.0, 'wm': 0.75, 'wp': 0.25, 't': None}
    v2 = load('prop_model_v2.json')
    if v2:
        return {'model': 'v2', 'features': v2['features'],
                'stacker': {s: v['beta'] for s, v in v2['stacker'].items()},
                'variance': v2['variance']['v2'],
                'calibration': {k: [[round(x, 4), round(y, 4)] for x, y in v] for k, v in v2['calibration']['v2'].items() if v},
                'kalshi': {s: coef(c) for s, c in v2['blend_live']['kalshi'].items() if c},
                'book': {s: dict(book_close) for s, c in v2['blend_live']['book'].items() if c},
                'verdict': v2['verdict']['v2'], 'backtest': backtest(v2), 'consensus': consensus_params(), 'generated': v2['generated']}
    pm = load('prop_model.json')
    if not pm:
        return None
    B = pm.get('blend_oos', {})
    return {'model': 'v1', 'variance': pm['variance'], 'calibration': {k: [[round(x, 4), round(y, 4)] for x, y in v] for k, v in pm['calibration'].items() if v},
            'kalshi': {s: coef(B[f'kalshi/{s}']['coef']) for s in ('pts', 'reb', 'ast', '3pm') if B.get(f'kalshi/{s}')},
            'book': {s: coef(B[f'espn25->26/{s}/close']['coef']) for s in ('pts', 'reb', 'ast', '3pm', 'pra', 'pr', 'pa', 'ra') if B.get(f'espn25->26/{s}/close')},
            'verdict': pm.get('verdict', {}), 'generated': pm.get('generated')}


def pickem():
    """The correlated pick'em test (build_pickem_corr.py): the families that passed, measured on the test season, plus
    the closest miss, for the Pick'em Pairs page."""
    d = load('pickem_corr.json')
    if not d:
        return None
    fam = lambda r: {'rel': r['key'][0], 'a': r['key'][1], 'b': r['key'][2], 'family': r['family'], 'c': r['test']['c'], 'z': r['test']['z'],
                     'n': r['test']['n'], 'games': r['test']['games'], 'z0': r['explore']['z'], 'zc': (r.get('close') or {}).get('z')}
    rows = d['families']
    return {'verdict': d['verdict'], 'rules': d['rules'], 'n_families': len(rows), 'pass': [fam(r) for r in rows if r['pass']],
            'near': [fam(r) for r in rows if r['candidate'] and not r['pass']]}


def control():
    """Control Room page: the frozen models, the pre-registered tests with their dates, and past verdicts. Run history is fetched live by the page."""
    fz = lambda name: (lambda d: d and {'fingerprint': d['fingerprint'][:12], 'games': d.get('games'), 'rows': d.get('rows') or d.get('legs')})(load(name))
    v = lambda name: (lambda d: d and d.get('verdict'))(load(name))
    return {'repo': 'Putput12-JP/Vault-Fantasy',
            'frozen': [{'name': 'Dependence model (step A2)', 'what': 'Latent correlations between props, fit on 2024-25 and 2025-26', 'doc': 'nba/docs/copula-fit-a2.md', **(fz('copula_frozen.json') or {})},
                       {'name': 'Game-script minutes model (step B3)', 'what': 'Minutes tied to the game score, overtime and a team shock', 'doc': 'nba/docs/game-script-minutes-b3.md', **(fz('game_script_frozen.json') or {})}],
            'milestones': [
                {'date': '2026-10-20', 'title': 'Opening night', 'what': "Regular season starts. The regular-season record begins; the dependence and minutes models are already frozen.", 'doc': 'nba/docs/game-simulation.md'},
                {'date': '2026-10-21', 'title': 'Opening-night check', 'what': "Review of pick'em mappings, the injury report, the Injury Wire, starting fives, roster holds and season-record routing.", 'doc': None},
                {'date': '2026-11-09', 'title': 'Dependence test (step A2)', 'what': 'Scores the frozen correlations on the first 150 regular-season games. GO needs z of 2.4 and the slope rule.', 'doc': 'nba/docs/copula-fit-a2.md'},
                {'date': '2026-11-16', 'title': 'Minutes test (step B3)', 'what': 'Scores the frozen minutes model on the first 200 regular-season games; all four rules must hold.', 'doc': 'nba/docs/game-script-minutes-b3.md'},
                {'date': '2026-11-20', 'title': 'Minutes v3 shadow review', 'what': "Compares the v3 minutes model's shadow record against v2.", 'doc': 'nba/docs/minutes-model-v3.md'}],
            'results': [{'name': 'Dependence fit, step A', 'verdict': v('copula_corr.json'), 'note': 'prices were biased; fixed in A2', 'doc': 'nba/docs/copula-fit-results.md'},
                        {'name': 'Minutes tied to the margin, step B', 'verdict': v('game_script_minutes.json'), 'note': 'missed overtime and the team shock', 'doc': 'nba/docs/game-script-minutes-results.md'},
                        {'name': 'Overtime and team shock, step B2', 'verdict': v('game_script_minutes_b2.json'), 'note': 'missed one check by 0.009; B3 fixes the bench floor', 'doc': 'nba/docs/game-script-minutes-b2-results.md'},
                        {'name': "Correlated pick'em pairs", 'verdict': (pickem() or {}).get('verdict'), 'note': 'two families passed', 'doc': 'nba/docs/pickem-correlation-results.md'}]}


def slim_photos():
    """photos.json for the website: each embedded headshot and logo is written once to nba/img/ and the page gets its path instead of
    a data URI, so the browser fetches only the photos on screen and caches them (the inline copy was 3.2 MB of every page load)."""
    d = load('photos.json')
    if not d:
        return d
    img = os.path.join(HERE, '..', 'img')
    for kind in ('heads', 'logos'):
        os.makedirs(os.path.join(img, kind), exist_ok=True)
        for k, uri in list(d.get(kind, {}).items()):
            head, _, b64 = uri.partition(',')
            if not head.startswith('data:image/png;base64'):
                continue
            path = os.path.join(img, kind, f'{k}.png')
            raw = base64.b64decode(b64)
            if not os.path.exists(path) or open(path, 'rb').read() != raw:
                open(path, 'wb').write(raw)
            d[kind][k] = f'img/{kind}/{k}.png'
    return d


def cladder():
    """The three frozen challenger rules (conf_ladder.py) for the page: cuts, the combined rule's weights, the minutes dispersion and the 201 frozen
    actual/projected minutes quantiles. The page applies them to tonight's open props; the record itself is scored in Python."""
    try:
        sys.path.insert(0, HERE)
        import conf_ladder as CL
        q = json.load(open(CL._Q))['ratio_q']
    except Exception:
        return None
    return {'cuts': CL.CUTS, 'w': list(CL.COMB_W), 'b': CL.COMB_B, 'c': CL.COMB_C, 'phi': CL.MIN_PHI, 'q': q}

def slim_granular():
    """Compact granular_impact.json for the page (~120 KB vs 552 KB); None when missing."""
    try:
        sys.path.insert(0, HERE)
        import granular_props as GP
        return GP.slim_gi(GP.load_gi())
    except Exception:
        return None


LAZY = {'logs': 'gamelogs.json', 'state': 'model_state_page.json', 'health': 'data_health.json'}   # key on window.__LZ -> file in nba/data


def render(full=False):
    tpl = open(os.path.join(HERE, '..', 'ui', 'projections.template.html')).read()
    hk = os.path.join(HERE, '..', 'ui', 'halaska', 'dist.js')
    # Halaska UI bundle (ui/halaska/dist.js, built by `node build.mjs` there); the page degrades to no kit if it is absent
    tpl = tpl.replace('<script>/*HALASKA*/</script>', '<script>' + (open(hk).read() if os.path.exists(hk) else 'window.HK = null;') + '</script>')
    gj = os.path.join(HERE, '..', 'ui', 'minutes_gbm.js')
    rj = os.path.join(HERE, '..', 'ui', 'rotation_minutes.js')
    tpl = tpl.replace('/*VAULT_APPEARANCE*/', open(os.path.join(HERE, '..', '..', 'src', 'vault-appearance.js')).read().replace('</script', '<\\/script'))
    tpl = tpl.replace('/*MINUTES_GBM_JS*/', open(gj).read().replace('</script', '<\\/script'))
    tpl = tpl.replace('/*ROTATION_MINUTES_JS*/', open(rj).read().replace('</script', '<\\/script'))
    tpl = tpl.replace('/*CRM_CSS*/', open(os.path.join(HERE, '..', 'ui', 'crm.css')).read())   # the shared page look
    tpl = tpl.replace('/*PROPS_BOARD_JS*/', open(os.path.join(HERE, '..', 'ui', 'props_board.js')).read().replace('</script', '<\\/script'))   # the Outlier-style Props Table
    if full:
        tpl = tpl.replace('/*APPOPEN*/', '<script>').replace('<!--PRELOAD-->', '').replace('<!--APPEND-->', '')
    else:
        # Game logs, model state and data health are files beside the page. The app script is held as text until they have all arrived
        # (8 s cap; a file that fails becomes null, which the page already treats as "no data"), then runs, so it sees them as if inlined.
        # The track snapshot keeps its own in-app fetch and 2.5 s first-draw wait.
        files = {k: f'data/{v}' for k, v in LAZY.items()}
        json.dump(model_state(), open(os.path.join(DATA, 'model_state_page.json'), 'w'), separators=(',', ':'))
        pre = '<link rel="preload" href="data/track.json" as="fetch" crossorigin="anonymous">' + ''.join(f'<link rel="preload" href="{u}" as="fetch" crossorigin="anonymous">' for u in files.values())
        tpl = (tpl.replace('/*APPOPEN*/', '<script id="vault-app-src" type="text/plain">')
                  .replace('<!--PRELOAD-->', pre)
                  .replace('<!--APPEND-->', '<script>(function(){var F=%s,L=window.__LZ={};Promise.all(Object.keys(F).map(function(k){return fetch(F[k],{signal:AbortSignal.timeout(8000)}).then(function(r){return r.ok?r.json():null}).catch(function(){return null}).then(function(d){L[k]=d})})).then(function(){var s=document.createElement("script");s.textContent=document.getElementById("vault-app-src").textContent;document.body.appendChild(s)})})()</script>' % json.dumps(files)))
    html = (tpl.replace('/*DATA*/null', json.dumps(projections(), separators=(',', ':')))
               .replace('/*HEALTH*/null', json.dumps(load('data_health.json'), separators=(',', ':')) if full else '__LZ.health')
               .replace('/*PRICING*/null', json.dumps(pricing(), separators=(',', ':')))
               .replace('/*BOARD*/null', json.dumps(load('prop_board.json'), separators=(',', ':')))
               .replace('/*LOGS*/null', json.dumps(load('gamelogs.json'), separators=(',', ':')) if full else '__LZ.logs')
               .replace('/*TRACK*/null', json.dumps(load('track.json'), separators=(',', ':')) if full else 'null')
               .replace('/*TRACKFILE*/null', 'null' if full else "'data/track.json'")
               .replace('/*GPICKS*/null', json.dumps(load('game_picks.json'), separators=(',', ':')))
               .replace('/*LIVESEASON*/null', json.dumps(load('live_season.json'), separators=(',', ':')))
               .replace('/*GBMMODEL*/null', json.dumps(load('minutes_gbm.json'), separators=(',', ':')))
               .replace('/*GP2MODEL*/null', json.dumps(load('minutes_gp2_model.json'), separators=(',', ':')))
               .replace('/*ROTMODEL*/null', json.dumps(load('rotation_minutes_model.json'), separators=(',', ':')))
               .replace('/*STATE*/null', json.dumps(model_state(), separators=(',', ':')) if full else '__LZ.state')
               .replace('/*BACKTESTS*/null', json.dumps(load('backtests.json'), separators=(',', ':')))
               .replace('/*PICKEM*/null', json.dumps(pickem(), separators=(',', ':')))
               .replace('/*CONTROL*/null', json.dumps(control(), separators=(',', ':')))
               .replace('/*LEANBT*/null', json.dumps(load('lean_backtest.json'), separators=(',', ':')))
               .replace('/*LEANBF*/null', json.dumps(lean_backfill(), separators=(',', ':')))
               .replace('/*SIMCH*/null', json.dumps(load('sim_challenger.json'), separators=(',', ':')))
               .replace('/*CLADDER*/null', json.dumps(cladder(), separators=(',', ':')))
               .replace('/*MATCHUPS*/null', json.dumps(load('matchups.json'), separators=(',', ':')))
               .replace('/*DIETDEF*/null', json.dumps(load('diet_defense.json'), separators=(',', ':')))
               .replace('/*MATCHUP*/null', json.dumps(load('matchup_terms.json'), separators=(',', ':')))
               .replace('/*GRANULAR*/null', json.dumps(slim_granular(), separators=(',', ':')))
               .replace('/*GTERMS*/null', json.dumps(load('granular_terms.json'), separators=(',', ':')))
               .replace('/*TEAMALLOW*/null', json.dumps(load('team_allowance.json'), separators=(',', ':')))
               .replace('/*TEAMRANKS*/null', json.dumps(load('team_ranks.json'), separators=(',', ':')))
               .replace('/*COPULA*/null', json.dumps(copula(), separators=(',', ':')))
               .replace('/*PSIG*/null', json.dumps(psig(), separators=(',', ':')))
               .replace('/*PHOTOS*/null', json.dumps(load('photos.json') if full else slim_photos(), separators=(',', ':'))))
    out = os.path.join(HERE, '..', 'projections.full.html' if full else 'projections.html')
    open(out, 'w').write(html)
    print(f'rendered {os.path.relpath(out)} ({os.path.getsize(out) // 1000} KB)')


if __name__ == '__main__':
    render(full='--full' in sys.argv)

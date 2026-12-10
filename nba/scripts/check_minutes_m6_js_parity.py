#!/usr/bin/env python3
"""Proof that the browser's M6 minutes engine (ui/minutes_gbm.js gp2Minutes + the gp2_m6 block inside
ui/projections.template.html gameMinutes and muFor) returns the exact same numbers as Python
pricing.py (Pricer.gp2_m6_minutes + Pricer.game_minutes + STRETCH_B gating in mu_for),
across all 30 teams in synthetic games both pre-lineup (starters=None) and post-lineup (confirmed five),
with Questionable and Out players.
  python3 nba/scripts/check_minutes_m6_js_parity.py        (needs node)"""
import json, os, random, re, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(__file__))
import minutes_gbm as MG
import minutes_gp2 as GP2
import pricing as PX

HERE = os.path.dirname(os.path.abspath(__file__))
T = open(os.path.join(HERE, '..', 'ui', 'projections.template.html')).read()
i = T.index('  const PROP_MIN_CAP = 3.0,')
j = T.index('  const ids = Object.keys(info).map(Number);')
block = T[i:j]
mode_js = re.search(r"const PROP_MIN_MODE = '([^']+)';", T).group(1)
cut_line = re.search(r"      const cut = (G\.min > 0[^;]*);", T).group(1)

pr = PX.Pricer(example=False)
assert pr.PROP_MIN_MODE == mode_js, f'mode mismatch: py={pr.PROP_MIN_MODE} js={mode_js}'
GB = pr.state['gbm']
pl = {int(a): MG.from_export(r) for a, r in GB['players'].items()}
teams = sorted(pr.state['teams'])
tip = max(pr.state['team_last'].values()) + 5 * 86400
random.seed(42)

cases = []
for i_, team in enumerate(teams):
    g = {'id': f'm6_{i_}', 'tip': tip, 'home': team, 'away': 'XXX', 'spread': [-5.5, 8.0, None, -11.5][i_ % 4], 'season_type': 2}
    rot = sorted(MG.rotation(pl, team, tip), key=lambda a: -pl[a]['ew'][1])
    if len(rot) < 7:
        continue
    status = {a: 'Questionable' for a in rot[:1 + i_ % 3]} | {rot[-1]: 'Out'}
    roster = [x['id'] for x in pr.D['teams'].get(team, {}).get('players', [])]
    # Test both pre-lineup (None) and post-lineup (5 starters with a bench swap)
    five_post = [rot[0], rot[1], rot[2], rot[3], rot[5]]
    for label, five in (('pre', None), ('post', five_post)):
        cache = {}
        gm = pr.game_minutes(team, g, status, cache, starters=five)
        rt = pr.game_minutes_rot(team, g, status, cache)
        v3 = pr.game_minutes_v3(team, g, status, cache, starters=five)
        gp2_py = pr.game_minutes_gp2(team, g, status, cache, starters=five)
        m6_py = pr.gp2_m6_minutes(team, g, status, cache, {}, starters=five)
        if not m6_py:
            continue
        cases.append({
            'label': f'{team}|{label}',
            'team': team,
            'g': g,
            'status': {str(k): v for k, v in status.items()},
            'roster': roster,
            'five': five,
            'rt': {str(k): {'p_plays': v['p_plays']} for k, v in rt.items()},
            'v3': {str(k): v for k, v in v3.items()},
            'pool': {str(k): v['min_pool'] for k, v in gm.items()},
            'expect_gp2': {str(k): v for k, v in gp2_py.items()},
            'expect_m6': {str(k): v for k, v in m6_py.items()},
            'expect_gm': {str(k): v['min'] for k, v in gm.items()},
        })

payload = {
    'gp2_model': GP2.load_model(),
    'gbm_model': MG.load_model(),
    'rot_model': pr.ROTM,
    'gb': GB,
    'cases': cases,
    'mode': pr.PROP_MIN_MODE,
}
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
    json.dump(payload, f)
    path = f.name

runner = f"""
const m = require({json.dumps(os.path.abspath(os.path.join(HERE, '..', 'ui', 'minutes_gbm.js')))});
const d = JSON.parse(require('fs').readFileSync({json.dumps(path)}, 'utf8'));
const PROP_MIN_MODE = {json.dumps(mode_js)};
let worstGp2 = 0, worstM6 = 0, nGp2 = 0, nM6 = 0, missing = 0;
for (const c of d.cases){{
  const gp2Js = m.gp2Minutes(d.gp2_model, d.gb, c.team, c.g, c.status, c.roster, c.five);
  for (const [a, v] of Object.entries(c.expect_gp2)){{
    if (!(a in gp2Js)){{ missing++; continue; }}
    worstGp2 = Math.max(worstGp2, Math.abs(gp2Js[a] - v));
    nGp2++;
  }}
  const run = new Function(
    'PS', 'GP2_MODEL', 'GBM_MODEL', 'ROT_MODEL', 'PROP_MIN_MODE',
    'state', 'g', 'team', 'rid', 'rt', 'cache', 'pm',
    'gp2Minutes', 'gbmMinutes', 'gameMinutesV3',
    {json.dumps(block)} + '; return pm;'
  );
  const pm = {{...c.pool}};
  const PS = {{mode: 'live', board: c.five ? {{starters: {{[c.team]: c.five}}}} : {{}}}};
  const out = run(
    PS, d.gp2_model, d.gbm_model, d.rot_model, PROP_MIN_MODE,
    {{gbm: d.gb}}, c.g, c.team, c.roster, c.rt, {{__status: c.status}}, pm,
    m.gp2Minutes, m.gbmMinutes, () => ({{pm: c.v3, starters: !!c.five}})
  );
  for (const [a, v] of Object.entries(c.expect_gm)){{
    if (!(a in out)){{ missing++; continue; }}
    worstM6 = Math.max(worstM6, Math.abs(out[a] - v));
    nM6++;
  }}
}}
const G = {{min: 28, min_pool: 35}};
const cutVal = {cut_line};
console.log(JSON.stringify({{nGp2, worstGp2, nM6, worstM6, missing, cutVal}}));
"""
r = subprocess.run(['node', '-e', runner], capture_output=True, text=True)
os.unlink(path)
if r.returncode:
    raise SystemExit(r.stderr)
res = json.loads(r.stdout)
print(f"{len(cases)} team-games (pre+post lineup): GP2 {res['nGp2']} rows max|diff|={res['worstGp2']:.2e}; M6 {res['nM6']} rows max|diff|={res['worstM6']:.2e}; missing={res['missing']}; stretch_cut_under_m6={res['cutVal']}")
if res['worstGp2'] > 1e-6 or res['worstM6'] > 1e-6 or res['missing'] or not res['nM6'] or res['cutVal'] != 0:
    raise SystemExit('M6 JS PARITY FAILED ' + r.stdout)
print('M6 JS PARITY OK')

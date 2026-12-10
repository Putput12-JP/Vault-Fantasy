#!/usr/bin/env python3
"""Proof the page's prop-minutes cap (the block in ui/projections.template.html that follows the early-season blend) and its stretch term (in muFor) give the same
numbers as pricing.py (Pricer.prop_minutes + PROP_MIN_CAP, STRETCH_B in mu_for), on the live model state, every team, synthetic games with Questionable and Out players.
The JS is cut out of the template by its markers and run in node against stubs for the page globals; nothing is re-typed.
  python3 nba/scripts/check_prop_minutes_js_parity.py        (needs node)"""
import json, os, random, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import minutes_gbm as MG
import pricing as PX

HERE = os.path.dirname(os.path.abspath(__file__))
T = open(os.path.join(HERE, '..', 'ui', 'projections.template.html')).read()
i, j = T.index('  const PROP_MIN_CAP = 3.0,'), T.index('  const ids = Object.keys(info).map(Number);')
block = T[i:j]
stretch_js = re.search(r"const STRETCH_B = (\{[^}]*\});", T).group(1)
cut_line = re.search(r"      const cut = (G\.min > 0[^;]*);", T).group(1)
loop_line = re.search(r"mu \+= (Math\.max\(0, full \+ \(STRETCH_B\[s\] \|\| 0\) \* full \* cut\));", T).group(1)

pr = PX.Pricer(example=False)
GB = pr.state['gbm']
pl = {int(a): MG.from_export(r) for a, r in GB['players'].items()}
teams = sorted(pr.state['teams'])
tip = max(pr.state['team_last'].values()) + 5 * 86400
random.seed(11)
cases = []
for i_, team in enumerate(teams):
    g = {'id': f'syn{i_}', 'tip': tip, 'home': team, 'away': 'XXX', 'spread': [-4.5, 7.5, None, -12.0][i_ % 4], 'season_type': 2}
    rot = sorted(MG.rotation(pl, team, tip), key=lambda a: -pl[a]['ew'][1])
    if len(rot) < 7:
        continue
    status = {a: 'Questionable' for a in rot[:2 + i_ % 3]} | {rot[-1]: 'Out'}
    pr.cand_override.pop((team, str(g['id'])), None)
    raw = pr.game_minutes_gbm(team, g, status, {})
    if len(raw) < 7:
        continue
    prop = pr.prop_minutes(team, g, status, {}, {})
    pool = {a: min(48.0, max(0.0, v + random.uniform(-1, 9))) for a, v in raw.items()}          # a pool number: sometimes under, often far over the scenario number
    expect = {a: min(pool[a], prop[a] + pr.PROP_MIN_CAP) for a in prop if a in pool}
    roster = [x['id'] for x in pr.D['teams'].get(team, {}).get('players', [])]
    cases.append({'team': team, 'g': g, 'status': {str(k): v for k, v in status.items()}, 'roster': roster, 'pool': {str(a): v for a, v in pool.items()},
                  'expect': {str(a): v for a, v in expect.items()}})
# stretch arithmetic: random minutes, pool, terms (under 'cap' rollback mode)
st = []
for _ in range(400):
    mn = random.uniform(8, 44); pool_ = mn + random.uniform(-3, 9); s = random.choice(['pts', 'reb', 'ast', '3pm']); mu0 = random.uniform(0.5, 28); terms = random.uniform(-3, 3)
    cut = max(0.0, pool_ - mn) / mn
    st.append({'min': mn, 'pool': pool_, 's': s, 'mu': mu0, 'terms': terms, 'expect': max(0.0, (mu0 + terms) + pr.STRETCH_B.get(s, 0.0) * (mu0 + terms) * cut)})
payload = {'model': MG.load_model(), 'gb': GB, 'cases': cases, 'st': st, 'py_B': pr.STRETCH_B, 'py_cap': pr.PROP_MIN_CAP}
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
    json.dump(payload, f)
    path = f.name
runner = f"""
const m = require({json.dumps(os.path.abspath(os.path.join(HERE, '..', 'ui', 'minutes_gbm.js')))}), d = JSON.parse(require('fs').readFileSync({json.dumps(path)}, 'utf8'));
const STRETCH_B = {stretch_js};
const PROP_MIN_MODE = 'cap';
const gbmMinutes = m.gbmMinutes;
let worst = 0, n = 0, missing = 0;
for (const c of d.cases){{
  const run = new Function('PS', 'GBM_MODEL', 'GP2_MODEL', 'ROT_MODEL', 'PROP_MIN_MODE', 'state', 'g', 'team', 'rid', 'rt', 'cache', 'pm', 'gbmMinutes', 'gp2Minutes', 'gameMinutesV3', {json.dumps(block)} + '; return {{pm, capSeen: PROP_MIN_CAP}};');
  const pm = {{...c.pool}};
  const r = run({{mode: 'live'}}, d.model, null, null, 'cap', {{gbm: d.gb}}, c.g, c.team, c.roster, {{}}, {{__status: c.status}}, pm, gbmMinutes, m.gp2Minutes, () => ({{}}));
  if (r.capSeen !== d.py_cap) {{ console.log(JSON.stringify({{capMismatch: [r.capSeen, d.py_cap]}})); process.exit(0); }}
  for (const [a, v] of Object.entries(c.expect)){{ if (!(a in r.pm)) {{ missing++; continue; }} worst = Math.max(worst, Math.abs(r.pm[a] - v)); n++; }}
}}
let sw = 0;
for (const x of d.st){{
  const G = {{min: x.min, min_pool: x.pool}}, s = x.s;
  const cut = {cut_line};
  const full = x.mu + x.terms;
  sw = Math.max(sw, Math.abs({loop_line} - x.expect));
}}
const bw = Object.keys(d.py_B).reduce((a, k) => Math.max(a, Math.abs(d.py_B[k] - STRETCH_B[k])), 0);
console.log(JSON.stringify({{n, worst, missing, sw, bw}}));
"""
r = subprocess.run(['node', '-e', runner], capture_output=True, text=True)
os.unlink(path)
if r.returncode:
    raise SystemExit(r.stderr)
res = json.loads(r.stdout)
print(f"{len(cases)} team-games, {res.get('n')} capped minutes compared, {res.get('missing')} missing; max |JS - Python| = {res.get('worst', 0):.2e} min; stretch formula max diff {res.get('sw', 0):.2e}; constants diff {res.get('bw', 0):.2e}")
if 'capMismatch' in res or res['worst'] > 1e-6 or res['missing'] or not res['n'] or res['sw'] > 1e-9 or res['bw'] > 1e-12:
    raise SystemExit('JS PARITY FAILED ' + r.stdout)
print('JS PARITY OK')

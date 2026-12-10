#!/usr/bin/env python3
"""
Chronological 2026-27 restatement of stored lean rows (leans/<day>.json) onto M6 minutes (80% GP2_soft50 + 20% v3,
docs/minutes-m6-signals-grades-v2.md) with zero STRETCH_B.

Writes nba/data/prop_minutes_restated.json in the exact schema read by restate_prop_minutes.apply() and the page's loadLeans():
  {"through": ..., "mode": "gp2_m6", "cap": null, "stretch": false, "n": ..., "days": {day: {key: [min, mu, sd, p, side]}}}

  python3 nba/scripts/restate_m6.py <nba-data checkout root>
"""
import datetime as dt, glob, json, math, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import minutes_gbm as MG
import minutes_gp2 as GP2
import nba_common as NC
import pricing as PX
import restate_prop_minutes as RP
import rotation_minutes as RM

DATA = os.path.join(HERE, '..', 'data')
EPOCH = dt.date(1970, 1, 1)
K = {'pts': 1.0, 'reb': 0.99, 'ast': 0.98, '3pm': 0.96}

TEAM_MAP = {
    'AtlantaHawks': 'ATL', 'BostonCeltics': 'BOS', 'BrooklynNets': 'BKN', 'CharlotteHornets': 'CHA',
    'ChicagoBulls': 'CHI', 'ClevelandCavaliers': 'CLE', 'DallasMavericks': 'DAL', 'DenverNuggets': 'DEN',
    'DetroitPistons': 'DET', 'GoldenStateWarriors': 'GS', 'HoustonRockets': 'HOU', 'IndianaPacers': 'IND',
    'LAClippers': 'LAC', 'LosAngelesClippers': 'LAC', 'LosAngelesLakers': 'LAL', 'MemphisGrizzlies': 'MEM',
    'MiamiHeat': 'MIA', 'MilwaukeeBucks': 'MIL', 'MinnesotaTimberwolves': 'MIN', 'NewOrleansPelicans': 'NO',
    'NewYorkKnicks': 'NY', 'OklahomaCityThunder': 'OKC', 'OrlandoMagic': 'ORL', 'Philadelphia76ers': 'PHI',
    'PhoenixSuns': 'PHX', 'PortlandTrailBlazers': 'POR', 'SacramentoKings': 'SAC', 'SanAntonioSpurs': 'SA',
    'TorontoRaptors': 'TOR', 'UtahJazz': 'UTAH', 'WashingtonWizards': 'WSH',
}


def rawp(stat, mu, v, line):
    v = max(0.25, v)
    return PX.nb_sf(math.floor(line), mu, v) if stat in PX.COUNT else 1.0 - PX.Phi((line - mu) / math.sqrt(v))


def main(root):
    gl = json.load(open(os.path.join(DATA, 'gamelogs.json')))
    pp = json.load(open(os.path.join(DATA, 'player_projections.json')))
    rotm = json.load(open(os.path.join(DATA, 'rotation_minutes_model.json')))
    gp_picks = json.load(open(os.path.join(DATA, 'game_picks.json')))
    pr = PX.Pricer(example=False)
    VAR = pr.PR['variance']
    gp2_model = GP2.load_model()

    # 1. Pre-tip game spreads from game_picks.json
    gp_ix = {c: i for i, c in enumerate(gp_picks['cols'])}
    game_spread = {}
    for dd in gp_picks['days'].values():
        for r in dd.get('rows', []):
            gid = str(r[gp_ix['game']])
            sp = r[gp_ix['spread']]
            if sp is not None and (gid not in game_spread or r[gp_ix['clock']] == 'c'):
                game_spread[gid] = float(sp)

    # 2. Player metadata & leans
    pid_grp, pid_team_cur, name_to_pid = {}, {}, {}
    for t, tv in pp['teams'].items():
        for pl_ in tv['players']:
            pid = int(pl_['id'])
            pid_grp[pid] = pl_.get('grp') or pl_.get('pos') or 'F'
            pid_team_cur[pid] = t
            name_to_pid[(t, NC.name_key(pl_['name']))] = pid
            name_to_pid[(None, NC.name_key(pl_['name']))] = pid

    leans_by_day, game_info, pid_team_game = {}, {}, {}
    for p in sorted(glob.glob(os.path.join(root, 'leans', '*.json'))):
        day = os.path.basename(p)[:-5]
        d = json.load(open(p))
        leans_by_day[day] = d
        ix = {c: i for i, c in enumerate(d['cols'])}
        for gid, info in d.get('games', {}).items():
            if ' @ ' in info[0]:
                a, h = info[0].split(' @ ')
                game_info[str(gid)] = (day, info[1], a, h)
        for r in d['rows']:
            pid = int(r[ix['pid']]); nm = r[ix['player']]; tm = r[ix['team']]; gid = str(r[ix['game']])
            pid_team_game[(gid, pid)] = tm
            name_to_pid.setdefault((tm, NC.name_key(nm)), pid)
            name_to_pid.setdefault((None, NC.name_key(nm)), pid)

    # 3. Results
    results = {}
    for p in glob.glob(os.path.join(root, 'results', '*.json')):
        bn = os.path.basename(p)
        if bn.endswith('.meta.json'):
            continue
        try:
            d = json.load(open(p))
            results[bn[:-5]] = {int(k): v for k, v in d.items() if k.isdigit() and isinstance(v, dict)}
        except Exception:
            pass

    # 4. Pre-tip minutes.jsonl (last & first before tip)
    last_min, first_min = {}, {}
    for p in sorted(glob.glob(os.path.join(root, 'snapshots', '*', 'minutes.jsonl'))):
        for line in open(p):
            try:
                obj = json.loads(line)
            except Exception:
                continue
            k, t, v = obj.get('k'), obj.get('t'), obj.get('v')
            if not k or v is None:
                continue
            gid = k.split('|')[0]
            gi = game_info.get(gid)
            if not gi or t >= gi[1]:
                continue
            prev = last_min.get(k)
            if prev is None or t >= prev[0]:
                last_min[k] = (t, v)
            fst = first_min.get(k)
            if fst is None or t < fst[0]:
                first_min[k] = (t, v)

    # 5. Pre-tip confirmed lineups & injuries
    day_team_tip = {}
    for gid, (day, tip, a, h) in game_info.items():
        day_team_tip[(day, a)] = tip
        day_team_tip[(day, h)] = tip

    lu_raw = defaultdict(dict)
    for p in sorted(glob.glob(os.path.join(root, 'snapshots', '*', 'lineups.jsonl'))):
        for line in open(p):
            try:
                obj = json.loads(line)
            except Exception:
                continue
            k, t, v = obj.get('k'), obj.get('t'), obj.get('v')
            if not k or v is None:
                continue
            parts = k.split('|')
            if len(parts) == 3:
                lu_raw[(parts[0], parts[1], parts[2])][t] = v

    starters_confirmed = defaultdict(set)
    inactives_lu = defaultdict(set)
    for (day, tm, nm), tmap in lu_raw.items():
        tip = day_team_tip.get((day, tm))
        if not tip:
            continue
        pre_ts = [t for t in tmap if t < tip]
        if not pre_ts:
            continue
        v = tmap[max(pre_ts)]
        pid = name_to_pid.get((tm, NC.name_key(nm))) or name_to_pid.get((None, NC.name_key(nm)))
        if not pid:
            continue
        slot, stt, act = (v + [None, None, None])[:3]
        if act and str(act).lower() == 'inactive':
            inactives_lu[(day, tm)].add(pid)
        if slot in ('PG', 'SG', 'SF', 'PF', 'C') and stt and str(stt).lower() == 'confirmed':
            starters_confirmed[(day, tm)].add(pid)
    starters_confirmed = {k: v for k, v in starters_confirmed.items() if len(v) == 5}

    inj_raw = defaultdict(dict)
    for p in sorted(glob.glob(os.path.join(root, 'snapshots', '*', 'injuries.jsonl'))):
        for line in open(p):
            try:
                obj = json.loads(line)
            except Exception:
                continue
            k, t, v = obj.get('k'), obj.get('t'), obj.get('v')
            if not k or v is None:
                continue
            parts = k.split('|')
            if len(parts) != 3:
                continue
            d_raw, tm_raw, nm_raw = parts
            try:
                m_, d_, y_ = d_raw.split('/')
                day = f'{y_}-{int(m_):02d}-{int(d_):02d}'
            except Exception:
                continue
            tm = TEAM_MAP.get(tm_raw)
            if not tm:
                continue
            nm = f"{nm_raw.split(',', 1)[1]} {nm_raw.split(',', 1)[0]}" if ',' in nm_raw else nm_raw
            pid = name_to_pid.get((tm, NC.name_key(nm))) or name_to_pid.get((None, NC.name_key(nm)))
            if not pid:
                continue
            inj_raw[(day, tm, pid)][t] = v[0] if isinstance(v, list) and v else v

    inj_status = defaultdict(dict)
    for (day, tm, pid), tmap in inj_raw.items():
        tip = day_team_tip.get((day, tm))
        if not tip:
            continue
        pre_ts = [t for t in tmap if t < tip]
        if not pre_ts:
            continue
        inj_status[(day, tm)][pid] = tmap[max(pre_ts)]

    # 6. Chronological walk from gamelogs (2025-26 seed + early 2026-27 + 2026-27 games)
    gl_map = {}
    pre_days = defaultdict(list)
    for pid_s, rlist in gl['players'].items():
        pid = int(pid_s); grp = pid_grp.get(pid, 'F'); tm = pid_team_cur.get(pid, 'UNK')
        for r in rlist:
            if r[4]:
                continue
            st_flag = bool(r[21]) if len(r) > 21 else (r[5] >= 28)
            gl_map[(pid, r[0])] = (float(r[5]), st_flag)
            if r[1] == 2026 and r[5] > 0:
                pre_days[r[0]].append((pid, float(r[5]), st_flag, tm, r[0] * 86400.0 + 23 * 3600.0, grp))

    pl = {}
    team_tips = defaultdict(list)
    for d_int in sorted(pre_days):
        for pid, mn, stf, tm, ts, grp in pre_days[d_int]:
            if pid not in pl:
                pl[pid] = MG.new_player(mn, stf, tm, ts, grp)
            else:
                MG.update_player(pl[pid], mn, stf, tm, ts, grp)

    games_27 = sorted([(tip, day, gid, a, h) for gid, (day, tip, a, h) in game_info.items() if gid in results])
    first_day_int = (dt.date.fromisoformat(games_27[0][1]) - EPOCH).days
    early_27 = defaultdict(list)
    for pid_s, rlist in gl['players'].items():
        pid = int(pid_s); grp = pid_grp.get(pid, 'F'); tm = pid_team_cur.get(pid, 'UNK')
        for r in rlist:
            if r[4] or r[1] != 2027 or r[5] <= 0:
                continue
            if r[0] < first_day_int:
                early_27[r[0]].append((pid, float(r[5]), bool(r[21]) if len(r) > 21 else r[5] >= 28, tm, r[0] * 86400.0 + 23 * 3600.0, grp))
    for d_int in sorted(early_27):
        for pid, mn, stf, tm, ts, grp in early_27[d_int]:
            if pid not in pl:
                pl[pid] = MG.new_player(mn, stf, tm, ts, grp)
            else:
                MG.update_player(pl[pid], mn, stf, tm, ts, grp)
            team_tips[tm].append(ts); del team_tips[tm][:-12]

    m6_close, m6_first = {}, {}
    for tip, day, gid, away, home in games_27:
        bx = results[gid]
        day_int = (dt.date.fromisoformat(day) - EPOCH).days
        sp = game_spread.get(gid)
        margin = -sp if sp is not None else None

        for tm, is_home in ((away, 0), (home, 1)):
            five = starters_confirmed.get((day, tm))
            inact = inactives_lu.get((day, tm), set())
            st_map = inj_status.get((day, tm), {})
            out_ids = {pid for pid, stt in st_map.items() if stt in ('Out', 'Doubtful')} | inact
            rot = MG.rotation(pl, tm, tip)
            logged_team_pids = {}
            for pid in set(bx.keys()) | set(rot.keys()) | {p for p, q in pl.items() if q['team'] == tm}:
                k = f'{gid}|{pid}'
                if k in last_min:
                    pt = pid_team_game.get((gid, pid)) or (pl[pid]['team'] if pid in pl else pid_team_cur.get(pid))
                    if pt == tm:
                        logged_team_pids[pid] = last_min[k][1]
            out_serve = (out_ids | {a for a in rot if a not in logged_team_pids}) if logged_team_pids else out_ids
            out_rot = {a for a in rot if a in out_serve}
            ctx = MG.team_context(team_tips[tm], tip)

            # Compute M6 both with confirmed starters (close) and pre-lineup (first)
            for out_map, use_five in ((m6_close, five), (m6_first, None)):
                gp2_raw, pplays = {}, {}
                for pid, lv in logged_team_pids.items():
                    p = pl.get(pid)
                    if not p or p['n'] < 5 or pid in out_serve:
                        continue
                    x = MG.features(p, pid, rot, out_rot, tip, ctx, is_home, margin, p['pos']) + GP2.lineup_features(pid, use_five)
                    gp2_raw[pid] = max(0.0, min(48.0, GP2.predict(x, gp2_model)))
                    pplays[pid] = lv[11] if len(lv) > 11 and lv[11] is not None else 0.85
                if len(gp2_raw) < 7:
                    continue
                # First-order Questionable teammate weighting
                qs = []
                for pid, stt in st_map.items():
                    if stt == 'Questionable' and pid in gp2_raw:
                        q = GP2.q_plays(stt, pl[pid]['st'] if pid in pl else None, None)
                        if q is not None and q < 1:
                            qs.append((gp2_raw[pid], pid, q))
                qs = sorted(qs, reverse=True)[:PX.Pricer.PROP_MIN_MAX_U]
                move = {a: 0.0 for a in gp2_raw}
                for _, u, q in qs:
                    out_alt = out_rot | ({u} if u in rot else set())
                    for a, m0 in gp2_raw.items():
                        if a == u:
                            continue
                        p = pl[a]
                        xa = MG.features(p, a, rot, out_alt, tip, ctx, is_home, margin, p['pos']) + GP2.lineup_features(a, use_five)
                        alt_m = max(0.0, min(48.0, GP2.predict(xa, gp2_model)))
                        move[a] += (1.0 - q) * (alt_m - m0)
                scen = {a: max(0.0, min(48.0, m + move[a])) for a, m in gp2_raw.items()}
                exp_sum = sum(pplays[a] * scen[a] for a in scen)
                soft_f = max(PX.Pricer.PROP_MIN_SOFT_LO, min(PX.Pricer.PROP_MIN_SOFT_HI, 1.0 + PX.Pricer.PROP_MIN_SOFT_ALPHA * (rotm['T'] / exp_sum - 1.0))) if exp_sum > 0 else 1.0
                for pid, m_sc in scen.items():
                    m_s50 = max(0.0, min(48.0, m_sc * soft_f))
                    lv = logged_team_pids[pid]
                    mv3 = lv[2] if len(lv) > 2 and lv[2] is not None else None
                    m6 = max(0.0, min(48.0, (1.0 - PX.Pricer.PROP_MIN_V3_W) * m_s50 + PX.Pricer.PROP_MIN_V3_W * mv3)) if mv3 is not None else m_s50
                    out_map[(gid, pid)] = m6

        # Chronological state update after tip
        for tm in (away, home):
            team_tips[tm].append(tip); del team_tips[tm][:-12]
        for pid, st in bx.items():
            mn = st.get('minutes')
            if mn is None or mn <= 0:
                continue
            tm = pid_team_game.get((gid, pid)) or (pl[pid]['team'] if pid in pl else pid_team_cur.get(pid))
            if tm not in (away, home):
                continue
            grp = pid_grp.get(pid, 'F')
            gl_row = gl_map.get((pid, day_int)) or gl_map.get((pid, day_int - 1)) or gl_map.get((pid, day_int + 1))
            stf = gl_row[1] if gl_row else (pid in starters_confirmed.get((day, tm), set()))
            if pid not in pl:
                pl[pid] = MG.new_player(float(mn), stf, tm, float(tip), grp)
            else:
                MG.update_player(pl[pid], float(mn), stf, tm, float(tip), grp)

    # 7. Export restated rows
    def vol(stat, mu):
        c = VAR.get(stat)
        return c[0] + c[1] * mu + c[2] * mu * mu if c else None

    adj = {}
    stats = {'rows': 0, 'changed': 0, 'flipped': 0}
    for day, d in sorted(leans_by_day.items()):
        ix = {c: i for i, c in enumerate(d['cols'])}
        for r in d['rows']:
            stats['rows'] += 1
            clk = r[ix['clock']]
            gid, pid = str(r[ix['game']]), int(r[ix['pid']])
            m0, mu0, sd0, p0, line, st = r[ix['min']], r[ix['mu']], r[ix['sd']], r[ix['p']], r[ix['line']], r[ix['stat']]
            if m0 is None or not m0 or mu0 is None or sd0 is None or p0 is None:
                continue
            e = (m6_close if clk == 'c' else m6_first).get((gid, pid))
            if e is None or e <= 0:
                continue
            e_r = round(e, 1)
            if e_r == m0:
                continue
            stats['changed'] += 1
            k = K.get(st, 1.0)
            mu1 = mu0 * (e / m0) ** k
            v0 = sd0 * sd0
            v1 = v0 + (vol(st, mu1) - vol(st, mu0) if vol(st, mu0) is not None else v0 * (mu1 / mu0 - 1.0))
            p1 = min(0.99, max(0.01, p0 + rawp(st, mu1, v1, line) - rawp(st, mu0, v0, line)))
            side1 = 'O' if p1 > 0.5 else 'U'
            if side1 != r[ix['side']]:
                stats['flipped'] += 1
            adj.setdefault(day, {})[RP.key(ix, r)] = [e_r, round(mu1, 3), round(math.sqrt(max(0.25, v1)), 3), round(p1, 4), side1]

    out_obj = {
        'through': max(leans_by_day),
        'mode': 'gp2_m6',
        'cap': None,
        'stretch': False,
        'n': sum(len(v) for v in adj.values()),
        'days': adj,
    }
    tmp = RP.FILE + '.tmp'
    json.dump(out_obj, open(tmp, 'w'), separators=(',', ':'))
    os.replace(tmp, RP.FILE)
    print(f"restated {out_obj['n']:,} rows (flipped {stats['flipped']:,} of {stats['rows']:,}) through {out_obj['through']} -> {RP.FILE} ({os.path.getsize(RP.FILE) // 1000} KB)")


if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'raw', 'nba-data-lite')
    main(root)

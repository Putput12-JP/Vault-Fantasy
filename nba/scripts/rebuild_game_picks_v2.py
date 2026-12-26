#!/usr/bin/env python3
"""
Rebuild 2026-27 regular-season game picks before G.LOCK_V2_FROM under the updated Option 1
game model (ROT_DAYS=180, ROSTER_K=0.5, sd_margin=13.15) and multi-book line shopping
(game_pick_record.best_line across US retail books).

Uses:
  - Walk-forward Option 1 model matching build_model_state.py (seasons 2025, 2026, 2027)
  - Real pre-tip multi-book quotes from data/book_tape/nba/*.jsonl at the 20m lock clock (`f`)
    and last pre-tip clock (`c`), with fallback to archived DraftKings prices when a book quote is absent
  - Exact live functions game_pick_record.best_line and game_pick_record.grade_row

Writes nba/data/game_picks_backfill.json (rows tagged `bf`), which build_game_picks.py merges
into nba/data/game_picks.json and render_app.py bakes into nba/projections.html.

  python3 nba/scripts/rebuild_game_picks_v2.py
"""
import datetime as dt
import glob
import json
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA = os.path.join(HERE, '..', 'data')
sys.path.insert(0, HERE)

import build_game_model as GM
import game_pick_record as G
import nba_common as C

ALIAS = {'GSW': 'GS', 'SAS': 'SA', 'NYK': 'NY', 'NOP': 'NO', 'WAS': 'WSH', 'UTA': 'UTAH', 'PHO': 'PHX', 'BRK': 'BKN'}


def norm_team(t):
    return ALIAS.get(t, t)


def book_profit(px, won):
    """Per 1 unit risked at American price string, matching ledger.profit('book', ...)."""
    a = float(px)
    c = 100.0 / (a + 100.0) if a > 0 else -a / (-a + 100.0)
    return (1.0 - c) / c if won else -1.0


def fmt_px(px):
    if px in (None, ''):
        return None
    v = int(round(float(px)))
    return f'+{v}' if v > 0 else str(v)


def valid_sp(q):
    if not q or len(q) < 3 or q[0] is None or q[1] is None or q[2] is None:
        return False
    return G.MAIN_SP_MIN <= float(q[1]) <= G.MAIN_SP_MAX and G.MAIN_SP_MIN <= float(q[2]) <= G.MAIN_SP_MAX


def valid_ml(q):
    return bool(q and len(q) >= 2 and q[0] is not None and q[1] is not None)


def snapshot_books(rows, cutoff_t):
    """Latest pre-cutoff quote per book -> board `books` list format: [book, spread, home_px, away_px, home_ml, away_ml]."""
    cur = {}
    for r in rows:
        if r['t'] > cutoff_t:
            break
        if r.get('bf') or r.get('px'):
            continue
        b = r['book']
        prev = cur.get(b, {})
        nxt = dict(prev)
        if valid_sp(r.get('sp')):
            nxt['sp'] = r['sp']
        if valid_ml(r.get('ml')):
            nxt['ml'] = r['ml']
        cur[b] = nxt
    out = []
    for b, q in cur.items():
        sp = q.get('sp')
        ml = q.get('ml')
        if not sp and not ml:
            continue
        out.append([
            b,
            float(sp[0]) if sp else None,
            fmt_px(sp[1]) if sp else None,
            fmt_px(sp[2]) if sp else None,
            fmt_px(ml[1]) if ml else None,   # home_ml
            fmt_px(ml[0]) if ml else None,   # away_ml
        ])
    return out


def snapshot_px_meta(rows, cutoff_t):
    """Latest pre-cutoff Novig taker asks and Pinnacle reference line from book_tape:
    [nov_sp, nov_h_ask, nov_a_ask, nov_h_ml_ask, nov_a_ml_ask, pin_sp, pin_h_px, pin_a_px, pin_h_ml, pin_a_ml]."""
    nsp = npx = pin_sp = pin_ml = None
    for r in rows:
        if r['t'] > cutoff_t:
            break
        if r.get('bf'):
            continue
        b = r.get('book')
        if b == 'Novig':
            q = r.get('nsp')
            if q and len(q) >= 3 and q[0] is not None and 0.2 < q[1] < 0.8 and 0.2 < q[2] < 0.8:
                nsp = (float(q[0]), round(float(q[2]), 4), round(1.0 - float(q[1]), 4))
            px = r.get('px')
            if px and len(px) >= 2 and 0.02 < px[0] < 0.98 and 0.02 < px[1] < 0.98:
                npx = (round(float(px[1]), 4), round(1.0 - float(px[0]), 4))
        elif b == 'Pinnacle':
            if valid_sp(r.get('sp')):
                sp = r['sp']
                pin_sp = (float(sp[0]), fmt_px(sp[1]), fmt_px(sp[2]))
            if valid_ml(r.get('ml')):
                ml = r['ml']
                pin_ml = (fmt_px(ml[1]), fmt_px(ml[0]))   # home_ml, away_ml
    if not (nsp or npx or pin_sp or pin_ml):
        return None
    return [
        nsp[0] if nsp else None, nsp[1] if nsp else None, nsp[2] if nsp else None,
        npx[0] if npx else None, npx[1] if npx else None,
        pin_sp[0] if pin_sp else None, pin_sp[1] if pin_sp else None, pin_sp[2] if pin_sp else None,
        pin_ml[0] if pin_ml else None, pin_ml[1] if pin_ml else None,
    ]


def load_tape_index(games_27):
    """Map hoopR game_id (str) -> sorted list of pre-tip book_tape rows."""
    lookup = {}
    for g in games_27:
        tip = int(g['tip'].timestamp())
        h_bin = tip // 3600
        for dh in (0, -1, 1):
            lookup[(g['away'], g['home'], h_bin + dh)] = str(g['game_id'])
    by_gid = defaultdict(list)
    for path in sorted(glob.glob(os.path.join(ROOT, 'data', 'book_tape', 'nba', '*.jsonl'))):
        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                gid = lookup.get((norm_team(r.get('away')), norm_team(r.get('home')), (r.get('start') or 0) // 3600))
                if gid:
                    by_gid[gid].append(r)
    for gid in by_gid:
        by_gid[gid].sort(key=lambda r: r['t'])
    return by_gid


def main():
    gm = json.load(open(GM.OUT_JSON))
    proj = json.load(open(os.path.join(DATA, 'player_projections.json')))
    cur = int(proj['season'][:4]) + 1
    seasons = [s for s in range(cur - 2, cur + 1) if os.path.exists(os.path.join(C.RAW, 'hoopr', f'player_box_{s}.csv'))]
    roster = {x['id']: t for t, T in proj['teams'].items() for x in T['players']}
    box = C.player_games(seasons)
    sd_margin = round(gm['tune_mae'][0] * math.sqrt(math.pi / 2), 2)
    close_spreads = GM.load_game_ctx_spreads(DATA)

    # Archive fallback for any game missing a tape spread
    arch_rows = {}
    for arch_name in ('game_picks_v2_archive.json', 'game_picks_v1_archive.json'):
        arch_path = os.path.join(DATA, arch_name)
        if os.path.exists(arch_path):
            arch = json.load(open(arch_path))
            ac = arch['cols']
            ai = {c: idx for idx, c in enumerate(ac)}
            for d in (arch.get('days') or {}).values():
                for r in d['rows']:
                    arch_rows.setdefault((str(r[ai['game']]), r[ai['clock']]), {c: r[ai[c]] for c in ac})

    all_games = C.games(seasons)
    games_27 = [g for g in all_games if g['season'] == cur and g['tip_et'].strftime('%Y-%m-%d') < G.LOCK_V2_FROM]
    tape_by_gid = load_tape_index(games_27)

    # Walk exact V3 market-anchored model matching build_model_state.game_state
    P = gm['params']
    m = GM.Model(P)
    first = GM.season_rosters(seasons, box)
    merged = dict(first.get(cur) or {})
    merged.update(roster)
    first[cur] = merged

    days = {}
    px_meta = {}
    n_games = 0
    for g in all_games:
        rows = box.get(g['game_id'], [])
        if not rows:
            continue
        m.new_season(g['season'], first.get(g['season']))
        day = g['tip_et'].strftime('%Y-%m-%d')
        if g['season'] == cur and day < G.LOCK_V2_FROM:
            gid = str(g['game_id'])
            tip = int(g['tip'].timestamp())
            played = {r['athlete_id'] for r in rows if r['played']}
            oh = {a: 1.0 for a in m.rotation(g['home'], g['tip']) if a not in played}
            oa = {a: 1.0 for a in m.rotation(g['away'], g['tip']) if a not in played}
            mh, ma = m.missing(g['home'], g['tip'], oh), m.missing(g['away'], g['tip'], oa)
            margin, total = m.predict(g, mh, ma)[:2]
            p_home = G.phi(margin / sd_margin)
            am = float(g['hs'] - g['as'])

            trows = tape_by_gid.get(gid, [])
            lock_books = snapshot_books(trows, tip - G.LOCK_FALLBACK_MIN * 60)
            close_books = snapshot_books(trows, tip)
            pm = snapshot_px_meta(trows, tip - G.LOCK_FALLBACK_MIN * 60)

            ln_f = G.best_line({'mk': {'books': lock_books}}, margin, p_home) if lock_books else None
            if not ln_f:
                # Fallback to archived stored line if tape missed the game
                ar = arch_rows.get((gid, 'f'))
                if ar and ar['spread'] is not None:
                    ln_f = {'book': ar['book'], 'spread': float(ar['spread']),
                            'home_px': ar['ats_px'] if ar['ats_side'] == 'H' else '-110',
                            'away_px': ar['ats_px'] if ar['ats_side'] == 'A' else '-110',
                            'home_ml': ar['ml_px'] if ar['ml_side'] == 'H' else None,
                            'away_ml': ar['ml_px'] if ar['ml_side'] == 'A' else None,
                            'ml_book': ar['ml_book']}
            if ln_f:
                # Close clock: track the SAME spread book's closing number (or best_line fallback) for honest CLV
                close_by = {r[0]: r for r in close_books}
                sp_c_row = close_by.get(ln_f['book'])
                ln_c = G.best_line({'mk': {'books': close_books}}, margin, p_home) if close_books else None
                if sp_c_row and sp_c_row[1] is not None:
                    ml_c_row = close_by.get(ln_f.get('ml_book'))
                    ln_c = {
                        'book': sp_c_row[0], 'spread': float(sp_c_row[1]),
                        'home_px': sp_c_row[2], 'away_px': sp_c_row[3],
                        'home_ml': ml_c_row[4] if (ml_c_row and ml_c_row[4] and ml_c_row[5]) else (ln_c['home_ml'] if ln_c else ln_f['home_ml']),
                        'away_ml': ml_c_row[5] if (ml_c_row and ml_c_row[4] and ml_c_row[5]) else (ln_c['away_ml'] if ln_c else ln_f['away_ml']),
                        'ml_book': ml_c_row[0] if (ml_c_row and ml_c_row[4] and ml_c_row[5]) else (ln_c['ml_book'] if ln_c else ln_f['ml_book']),
                    }
                elif not ln_c:
                    ln_c = ln_f

                vf = [round(margin, 2), round(total, 1), round(p_home, 4), ln_f['book'], ln_f['spread'],
                      ln_f['home_px'], ln_f['away_px'], ln_f['home_ml'], ln_f['away_ml']]
                vc = [round(margin, 2), round(total, 1), round(p_home, 4), ln_c['book'], ln_c['spread'],
                      ln_c['home_px'], ln_c['away_px'], ln_c['home_ml'], ln_c['away_ml']]

                d = days.setdefault(day, {'games': {}, 'rows': []})
                d['games'][gid] = [f"{g['away']} @ {g['home']}", tip, g['away'], g['home'], float(g['as']), float(g['hs'])]
                for clock, v, ln in (('f', vf, ln_f), ('c', vc, ln_c)):
                    r = G.grade_row(v, am, clock, vf, book_profit)
                    r[G.COLS.index('ml_book') - 1] = ln.get('ml_book')
                    d['rows'].append([gid] + r + ['bf'])
                if pm:
                    px_meta[gid] = pm
                n_games += 1
        m.update(g, rows, close_spread=close_spreads.get((day, g['home'])))

    for d in days.values():
        d['rows'].sort(key=lambda r: (r[0], r[1]))

    out = {
        'generated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
        'rule': 'v3_market_anchored_lineup_lock_best_book',
        'cutover': G.LOCK_V2_FROM,
        'sd_margin': sd_margin,
        'cols': G.COLS,
        'px_meta_cols': ['nov_sp', 'nov_h_ask', 'nov_a_ask', 'nov_h_ml_ask', 'nov_a_ml_ask',
                         'pin_sp', 'pin_h_px', 'pin_a_px', 'pin_h_ml', 'pin_a_ml'],
        'px_meta': px_meta,
        'days': dict(sorted(days.items())),
    }
    out_path = os.path.join(DATA, 'game_picks_backfill.json')
    with open(out_path, 'w') as f:
        json.dump(out, f, separators=(',', ':'))

    # Print exact summary matching UI hero & shadow grades
    I = {c: idx for idx, c in enumerate(G.COLS)}
    f_rows = [r for d in days.values() for r in d['rows'] if r[I['clock']] == 'f']
    c_rows = [r for d in days.values() for r in d['rows'] if r[I['clock']] == 'c']
    w = sum(1 for r in f_rows if r[I['ats_res']] == 'W')
    l = sum(1 for r in f_rows if r[I['ats_res']] == 'L')
    p = sum(1 for r in f_rows if r[I['ats_res']] == 'P')
    u = sum(r[I['ats_units']] for r in f_rows if r[I['ats_units']] is not None)
    nu = sum(1 for r in f_rows if r[I['ats_units']] is not None)
    mw = sum(1 for r in f_rows if r[I['ml_res']] == 'W')
    ml = sum(1 for r in f_rows if r[I['ml_res']] == 'L')
    mu = sum(r[I['ml_units']] for r in f_rows if r[I['ml_units']] is not None)
    mnu = sum(1 for r in f_rows if r[I['ml_units']] is not None)
    print(f"Rebuilt {n_games} games across {len(days)} days -> {out_path}")
    print(f"  Spread ALL: {w}-{l}-{p} ({w/(w+l)*100:.1f}%) | {u:+.2f}u on {nu} ({u/nu*100:+.2f}% ROI)")
    print(f"  Winner ALL: {mw}-{ml} ({mw/(mw+ml)*100:.1f}%) | {mu:+.2f}u on {mnu} ({mu/mnu*100:+.2f}% ROI)")
    for lbl, lo, hi in (('A (5+)', 5.0, 999), ('B (3-5)', 3.0, 5.0), ('C (<3)', 0.0, 3.0)):
        sub = [r for r in f_rows if r[I['ats_edge']] is not None and lo <= r[I['ats_edge']] < hi]
        gw = sum(1 for r in sub if r[I['ats_res']] == 'W')
        gl = sum(1 for r in sub if r[I['ats_res']] == 'L')
        gp_ = sum(1 for r in sub if r[I['ats_res']] == 'P')
        gu = sum(r[I['ats_units']] for r in sub if r[I['ats_units']] is not None)
        print(f"  Spread {lbl:8s}: {gw:3d}-{gl:3d}-{gp_} ({gw/(gw+gl)*100 if (gw+gl) else 0:5.1f}%) | {gu:+6.2f}u")
    for lbl, lo, hi in (('A (75%+)', 0.75, 1.01), ('B (60-75%)', 0.60, 0.75), ('C (<60%)', 0.50, 0.60)):
        sub = [r for r in f_rows if r[I['ml_side']] and lo <= (r[I['p_home']] if r[I['ml_side']] == 'H' else 1 - r[I['p_home']]) < hi]
        gw = sum(1 for r in sub if r[I['ml_res']] == 'W')
        gl = sum(1 for r in sub if r[I['ml_res']] == 'L')
        gu = sum(r[I['ml_units']] for r in sub if r[I['ml_units']] is not None)
        print(f"  Winner {lbl:10s}: {gw:3d}-{gl:3d}   ({gw/(gw+gl)*100 if (gw+gl) else 0:5.1f}%) | {gu:+6.2f}u")


if __name__ == '__main__':
    main()

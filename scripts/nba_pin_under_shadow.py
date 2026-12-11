#!/usr/bin/env python3
"""
NBA Pinnacle Total-Under Moves forward shadow test. Registration: docs/nba-pin-under-prereg.md.
Context/shadow only: never alters V2 gates, Top Reads, sizes, or agree totals.

  python3 scripts/nba_pin_under_shadow.py log    --data sharp-out/data.json   freeze first-sight US book price when Pin total drops >= 1.5 pts
  python3 scripts/nba_pin_under_shadow.py settle --data sharp-out/data.json   grade frozen rows from finals + Pinnacle closing total
  python3 scripts/nba_pin_under_shadow.py report                              write data/nba_pin_under_record.json

Every threshold is fixed by docs/nba-pin-under-prereg.md. Frozen rows are never edited or dropped if a line later reverses.
"""
import argparse
import glob
import json
import math
import os
import random
import subprocess
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
LOG = os.environ.get('NBA_PIN_UNDER_LOG') or os.path.join(ROOT, 'data', 'nba_pin_under_shadow.json')
REC = os.environ.get('NBA_PIN_UNDER_REC') or os.path.join(ROOT, 'data', 'nba_pin_under_record.json')
TAPE = os.environ.get('NBA_PIN_UNDER_TAPE') or os.path.join(ROOT, 'data', 'book_tape', 'nba')
RES = os.environ.get('NBA_PIN_UNDER_RES') or os.path.join(ROOT, 'data', 'exchange_edge_results.json')
URL = 'https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/sharp-data/data.json'

VERSION = 1
REGISTERED_FROM = 1797019200   # 2026-12-11 20:00 UTC

# ---- fixed by docs/nba-pin-under-prereg.md ----
MIN_MOVE_PTS = 1.5
MAX_HOURS_OUT = 48 * 3600
MAX_IMP_PROB = 115.0 / 215.0   # -115 American odds or better
US_BOOKS = {
    'DraftKings', 'FanDuel', 'BetMGM', 'BetRivers', 'bet365',
    'Caesars', 'ESPN BET', 'Fanatics', 'Hard Rock', 'Parx Casino',
}
SEED, BOOT = 20261211, 10000


def load_json(src):
    if src.startswith('http'):
        out = subprocess.run(['curl', '-s', '--compressed', '--max-time', '60', src], capture_output=True, check=True).stdout
        return json.loads(out)
    with open(src, 'r', encoding='utf-8') as f:
        return json.load(f)


def read_log(path=None):
    p = path or LOG
    try:
        with open(p, 'r', encoding='utf-8') as f:
            d = json.load(f)
            d.setdefault('version', VERSION)
            d.setdefault('rows', {})
            d.setdefault('missed_price', {})
            return d
    except Exception:
        return {'version': VERSION, 'rows': {}, 'missed_price': {}}


def write_json(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        if indent is None:
            json.dump(obj, f, separators=(',', ':'), sort_keys=True)
        else:
            json.dump(obj, f, indent=indent, sort_keys=True)
    os.replace(tmp, path)


def imp_prob(am):
    if am is None or am == 0:
        return None
    try:
        a = float(am)
    except (TypeError, ValueError):
        return None
    if a == 0:
        return None
    return (-a / (-a + 100.0)) if a < 0 else (100.0 / (a + 100.0))


def amer_payout(am):
    if am is None or am == 0:
        return None
    a = float(am)
    return (a / 100.0) if a > 0 else (100.0 / -a)


def ab(t):
    return t.get('abbr') if isinstance(t, dict) else t


def pin_open_total(g):
    """Earliest Pinnacle total in g['pinHist'] (index 4), else g['open']['tot']['line']."""
    for row in (g.get('pinHist') or []):
        if isinstance(row, list) and len(row) >= 5 and row[4] is not None:
            try:
                return float(row[4]), 'pinHist'
            except (TypeError, ValueError):
                pass
    o = (g.get('open') or {}).get('tot') or {}
    if o.get('line') is not None:
        try:
            return float(o['line']), 'open'
        except (TypeError, ValueError):
            pass
    return None, None


def best_us_total(g, side, pin_line):
    """Best qualifying bettable US sportsbook quote for `side` ('under' or 'over') at -115 or better.
    Under requires us_line >= pin_line (higher line is better); Over requires us_line <= pin_line (lower line is better).
    Returns dict {book, line, px, imp} or None."""
    soft = g.get('soft') or {}
    best = None
    for book, mkts in soft.items():
        if book not in US_BOOKS or not isinstance(mkts, dict):
            continue
        tot = mkts.get('tot')
        if not isinstance(tot, dict):
            continue
        ln, px = tot.get('line'), tot.get(side)
        if ln is None or px is None:
            continue
        try:
            ln = float(ln)
            px = int(round(float(px)))
        except (TypeError, ValueError):
            continue
        if side == 'under' and ln < pin_line - 1e-9:
            continue
        if side == 'over' and ln > pin_line + 1e-9:
            continue
        p = imp_prob(px)
        if p is None or p > MAX_IMP_PROB + 1e-9:
            continue
        # Rank: better line first, then lower implied prob (better payout), then deterministic book name
        rank = (ln if side == 'under' else -ln, -p, book)
        if best is None or rank > best[0]:
            best = (rank, {'book': book, 'line': ln, 'px': px, 'imp': round(p, 5)})
    return best[1] if best else None


def do_log(data, now=None, log_path=None):
    now = int(time.time()) if now is None else int(now)
    d = read_log(log_path)
    added = {'under': 0, 'over_control': 0}
    missed = 0
    for g in (data.get('games') or []):
        if g.get('sport') != 'nba':
            continue
        gk = g.get('key')
        start = g.get('start')
        if not gk or not start:
            continue
        ttk = start - now
        if ttk <= 0 or ttk > MAX_HOURS_OUT:
            continue
        if g.get('status') not in (None, 'scheduled', 'pre'):
            continue
        pt = (g.get('pin') or {}).get('tot') or {}
        if pt.get('line') is None:
            continue
        pin_line = float(pt['line'])
        open_line, open_src = pin_open_total(g)
        if open_line is None:
            continue
        delta = round(pin_line - open_line, 2)  # negative = moved down (toward under)
        if delta <= -MIN_MOVE_PTS + 1e-9:
            cell, side = 'under', 'under'
        elif delta >= MIN_MOVE_PTS - 1e-9:
            cell, side = 'over_control', 'over'
        else:
            continue
        row_id = f'{gk}|{cell}'
        if row_id in d['rows']:
            continue
        q = best_us_total(g, side, pin_line)
        if not q:
            if row_id not in d['missed_price']:
                d['missed_price'][row_id] = {
                    'gk': gk, 'cell': cell, 'first_seen': now, 'start': start,
                    'open_line': open_line, 'pin_line': pin_line, 'move': delta,
                }
                missed += 1
            continue
        d['rows'][row_id] = {
            'id': row_id,
            'gk': gk,
            'away': ab(g.get('away')),
            'home': ab(g.get('home')),
            'start': start,
            'first_seen': now,
            'hours_out': round(ttk / 3600.0, 2),
            'v': VERSION,
            'counts': now >= REGISTERED_FROM,
            'cell': cell,
            'side': side,
            'open_line': open_line,
            'open_src': open_src,
            'pin_line': pin_line,
            'pin_under_px': pt.get('under'),
            'pin_over_px': pt.get('over'),
            'move': delta,
            'us': q,
        }
        d['missed_price'].pop(row_id, None)
        added[cell] += 1
    write_json(log_path or LOG, d)
    print(f"nba_pin_under_shadow: logged {added['under']} under, {added['over_control']} over_control ({missed} missed price); total {len(d['rows'])}")
    return added


def load_pin_closes(gks, tape_dir=None):
    """Last Pinnacle total strictly at or before each game's tip from data/book_tape/nba/*.jsonl."""
    tdir = tape_dir or TAPE
    if not gks or not os.path.isdir(tdir):
        return {}
    need = set(gks.keys())
    best = {}  # gk -> (t, line)
    for f in sorted(glob.glob(os.path.join(tdir, '*.jsonl'))):
        if os.path.basename(f) == 'backfill.jsonl':
            continue
        with open(f, 'r', encoding='utf-8') as fh:
            for ln in fh:
                if '"Pinnacle"' not in ln:
                    continue
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                gk = r.get('gk')
                if gk not in need or r.get('book') != 'Pinnacle' or not r.get('tot'):
                    continue
                t = r.get('t')
                if t is None or t > gks[gk]:
                    continue
                if gk not in best or t >= best[gk][0]:
                    best[gk] = (t, float(r['tot'][0]))
    return {gk: v[1] for gk, v in best.items()}


def do_settle(data, log_path=None, tape_dir=None, res_path=None):
    d = read_log(log_path)
    fin = {}
    for g in (data.get('games') or []):
        if g.get('final') and g['final'].get('home') is not None and g['final'].get('away') is not None:
            fin[g['key']] = (int(g['final']['away']), int(g['final']['home']))
    rp = res_path or RES
    if os.path.exists(rp):
        try:
            with open(rp, 'r', encoding='utf-8') as fh:
                stored = json.load(fh)
            for gk, v in stored.items():
                if gk not in fin and v.get('home') is not None and v.get('away') is not None:
                    fin[gk] = (int(v['away']), int(v['home']))
        except (OSError, ValueError):
            pass

    open_gks = {r['gk']: r['start'] for r in d['rows'].values() if not r.get('result') and r['gk'] in fin}
    closes = load_pin_closes(open_gks, tape_dir=tape_dir)

    settled = 0
    for r in d['rows'].values():
        if r.get('result') or r['gk'] not in fin:
            continue
        a_pts, h_pts = fin[r['gk']]
        total_pts = a_pts + h_pts
        us_line = float(r['us']['line'])
        px = r['us']['px']
        diff = (us_line - total_pts) if r['side'] == 'under' else (total_pts - us_line)
        if diff == 0:
            res_code, units = 'P', 0.0
        elif diff > 0:
            res_code, units = 'W', round(amer_payout(px), 4)
        else:
            res_code, units = 'L', -1.0
        cl = closes.get(r['gk'])
        clv_pts = None
        if cl is not None:
            clv_pts = round((us_line - cl) if r['side'] == 'under' else (cl - us_line), 2)
        r['result'] = {
            'final': [a_pts, h_pts],
            'total': total_pts,
            'status': res_code,
            'units': units,
            'pin_close': cl,
            'clv_pts': clv_pts,
        }
        settled += 1
    write_json(log_path or LOG, d)
    print(f'nba_pin_under_shadow: settled {settled} games')
    return settled


def boot_ci(vals, rng):
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return None
    n = len(vals)
    ms = []
    for _ in range(BOOT):
        s = sum(vals[rng.randrange(n)] for _ in range(n))
        ms.append(s / n)
    ms.sort()
    return [round(ms[int(0.025 * BOOT)], 4), round(ms[int(0.975 * BOOT)], 4)]


def summarize(rows, rng):
    graded = [r for r in rows if r.get('result') and r['result'].get('status') in ('W', 'L', 'P')]
    decided = [r for r in graded if r['result']['status'] in ('W', 'L')]
    w = sum(1 for r in decided if r['result']['status'] == 'W')
    l = sum(1 for r in decided if r['result']['status'] == 'L')
    p = len(graded) - len(decided)
    units_list = [r['result']['units'] for r in decided]
    clv_list = [r['result']['clv_pts'] for r in graded if r['result'].get('clv_pts') is not None]

    n = len(decided)
    tot_u = round(sum(units_list), 3) if n else 0.0
    roi = round(tot_u / n, 4) if n else None

    # z-score vs implied break-even probabilities of the frozen US book prices
    z = None
    if n > 0:
        imps = [r['us']['imp'] for r in decided if r.get('us') and r['us'].get('imp') is not None]
        if len(imps) == n:
            exp_w = sum(imps)
            var_w = sum(pi * (1.0 - pi) for pi in imps)
            if var_w > 0:
                z = round((w - exp_w) / math.sqrt(var_w), 2)

    # Chronological H1 / H2 ROI split
    dec_sorted = sorted(decided, key=lambda r: (r['start'], r['first_seen']))
    h1_roi = h2_roi = None
    if n >= 4:
        mid = n // 2
        h1_roi = round(sum(r['result']['units'] for r in dec_sorted[:mid]) / mid, 4)
        h2_roi = round(sum(r['result']['units'] for r in dec_sorted[mid:]) / (n - mid), 4)

    return {
        'logged': len(rows),
        'graded': len(graded),
        'decided': n,
        'w': w,
        'l': l,
        'p': p,
        'win_rate': round(w / n, 4) if n else None,
        'units': tot_u,
        'roi': roi,
        'roi_ci95': boot_ci(units_list, rng) if n >= 2 else None,
        'z_vs_price': z,
        'h1_roi': h1_roi,
        'h2_roi': h2_roi,
        'clv_n': len(clv_list),
        'clv_mean_pts': round(sum(clv_list) / len(clv_list), 3) if clv_list else None,
        'beat_close': round(sum(1 for c in clv_list if c > 0) / len(clv_list), 4) if clv_list else None,
        'clv_ci95': boot_ci(clv_list, rng) if len(clv_list) >= 2 else None,
    }


def do_report(log_path=None, rec_path=None):
    d = read_log(log_path)
    rng = random.Random(SEED)
    counted = [r for r in d['rows'].values() if r.get('counts')]
    under = [r for r in counted if r.get('cell') == 'under']
    over = [r for r in counted if r.get('cell') == 'over_control']
    out = {
        'generated': int(time.time()),
        'prereg': 'docs/nba-pin-under-prereg.md',
        'note': 'shadow / context only, not a bet signal',
        'registered_from': REGISTERED_FROM,
        'min_move_pts': MIN_MOVE_PTS,
        'max_imp_prob': round(MAX_IMP_PROB, 5),
        'logged_counted': len(counted),
        'logged_not_counted': len(d['rows']) - len(counted),
        'missed_price': len(d.get('missed_price') or {}),
        'under': summarize(under, rng),
        'under_by_move': {
            '1.5_to_2.0': summarize([r for r in under if abs(r['move']) < 2.5 - 1e-9], rng),
            '2.5_plus': summarize([r for r in under if abs(r['move']) >= 2.5 - 1e-9], rng),
        },
        'over_control': summarize(over, rng),
    }
    write_json(rec_path or REC, out, indent=1)
    print(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=('log', 'settle', 'report'))
    ap.add_argument('--data', default=URL)
    a = ap.parse_args()
    if a.mode == 'report':
        do_report()
    else:
        data = load_json(a.data)
        (do_log if a.mode == 'log' else do_settle)(data)

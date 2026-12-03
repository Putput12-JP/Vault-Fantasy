#!/usr/bin/env python3
"""Polymarket shadow limit test: the forward logger registered in docs/pm-shadow-limit-prereg.md.

Shadow only. No order is placed, nothing here feeds a rule, tier, record, Top Reads, SM_GATE or an agree total. Stdlib only.
Deterministic and idempotent: the whole log is recomputed from stored data on every run. No live process, no network.

Run (from the repo root):
  node scripts/pm_shadow_limit_plays.mjs <ledger dir> /tmp/official.json      # official-set NBA props from v2_plays.json + v2_passed.json
  python3 scripts/pm_shadow_limit.py --plays-json /tmp/official.json --snapshots <nba-data snapshots dir> [--out data/pm_shadow_limit.json]
  (or --ledger <dir with v2_plays.json and v2_passed.json> in place of --plays-json: the script calls the node helper itself)
  python3 scripts/pm_shadow_limit.py ... --read      # only after the read gate (2027-02-01 Central AND 60 filled primary plays)

<snapshots dir> holds one folder per ET day, each with meta.jsonl and polymarket.jsonl (the nba-data branch layout).

Order of a shadow bet, per the prereg
  lock  = start - 15 min for plays first seen from T15_SINCE (1796131200), else the night's first tip (Central date) minus 60 min
  q     = floor_to_cent(p - 0.033 * p * (1 - p)), p = the logged price
  side  = Yes for an over, No for an under; Yes ask is the recorded ask, No ask is 1 - the recorded Yes bid
  fill  = first reading at or after the lock and at or before the tip whose side ask is <= q; strict variant: ask < q.
          The quote standing at the lock (last reading before it) counts as a reading at the lock, because the recorder keeps change-only snapshots.
  A fill is priced at q (the resting limit), cost q + fee(q), win pays 1 - q - fee(q), loss costs q + fee(q), flat 1 contract.

Window: only plays with firstSeen >= WINDOW_START are logged (no backfill). Earlier ones are counted in aggregate.before_window only.

Output (data/pm_shadow_limit.json), schema_version 1
  {schema_version, window_start, asof, groups: {...aggregate, counts only...}, rows: [...], read: absent unless --read}
  row: id, group (primary | rule_c_other | nba-ast-a | nba-reb-a... any other rule name), rule, stat, side, line, p, q, start, first_seen, lock,
       status ('logged' | 'pending' | 'skipped'), reason (null or a code below), market_id, first_quote_t, best_ask, fill_t, fill_ask, fill_strict_t
  reason codes: combo_stat, whole_number_line, no_market, no_quote, q_not_positive, before_tip (pending: tip is after the newest stored reading)
  Rows carry no result before the read. With --read and the gate satisfied, rows gain result ('won' | 'lost') and the read block holds W-L, ROI
  (fee 0.033 and 0.0695, and the strict variant), filled vs unfilled win rate and the mechanical verdict.
  asof = newest quote time in the stored data (epoch, so the file does not depend on when it is run).
"""
import argparse
import bisect
import collections
import datetime
import glob
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
import zoneinfo

# TODO(Jacob, at merge): set to the epoch of this PR's merge commit (UTC seconds), then write the same instant, in Central, into
# docs/pm-shadow-limit-prereg.md. Until then it is a far-future placeholder so a run logs no plays.
WINDOW_START = 4102444800  # 2100-01-01 UTC placeholder
T15_SINCE = 1796131200      # Dec 1, 2026 7:20 AM Central: from here every NBA play locks 15 min before its own tip
LOCK_NEW_MIN, LOCK_OLD_MIN = 15, 60
FEE_A, FEE_B = 0.033, 0.0695
READ_DATE = '2027-02-01'
READ_MIN_FILLED = 60
CT = zoneinfo.ZoneInfo('America/Chicago')
STAT_TYPE = {'pts': 'points', 'reb': 'rebounds', 'ast': 'assists', '3pm': 'threes'}
PRIMARY_RC_STATS = ('pts', 'ast', '3pm')
SUFFIX = {'jr', 'sr', 'ii', 'iii', 'iv', 'v'}
HERE = os.path.dirname(os.path.abspath(__file__))


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(w for w in re.sub(r"[^a-z\s]", ' ', s).split() if w not in SUFFIX)


def fee(p, coef):
    return coef * p * (1 - p)


def limit_price(p):
    """floor_to_cent(p - 0.033 p (1-p)). The epsilon keeps an exact cent from floating down a cent."""
    return math.floor((p - fee(p, FEE_A)) * 100 + 1e-9) / 100


def group_of(play):
    r = play.get('rule')
    if r == 'nba-reb-a':
        return 'primary'
    if r:
        return r
    return 'primary' if play['side'] == 'over' and play['mkt'] in PRIMARY_RC_STATS else 'rule_c_other'


def night(t):
    return datetime.datetime.fromtimestamp(t, CT).date().isoformat()


def lock_of(play, tips):
    if play['firstSeen'] >= T15_SINCE:
        return play['start'] - LOCK_NEW_MIN * 60
    return tips.get(night(play['start']), play['start']) - LOCK_OLD_MIN * 60


def side_prices(rec, side):
    """(ask, bid) of the side from a Yes reading [t, yes_bid, yes_ask, last]. None when the needed side is empty."""
    _, b, a = rec[0], rec[1], rec[2]
    if side == 'over':
        return a, b
    return (None if b is None else round(1 - b, 6)), (None if a is None else round(1 - a, 6))


def first_fill(readings, side, lock, start, q, strict):
    """readings: sorted [(t, yes_bid, yes_ask, last)], null readings already dropped. Returns (t, ask) or None."""
    ts = [r[0] for r in readings]
    i = bisect.bisect_right(ts, lock) - 1
    cand = []
    if i >= 0:
        cand.append((lock, readings[i]))          # the quote standing at the lock
    for r in readings[bisect.bisect_right(ts, lock):]:
        if r[0] > start:
            break
        cand.append((r[0], r))
    for t, r in cand:
        ask = side_prices(r, side)[0]
        if ask is not None and (ask < q - 1e-9 if strict else ask <= q + 1e-9):
            return t, ask
    return None


def best_ask(readings, side, lock, start):
    ts = [r[0] for r in readings]
    i = bisect.bisect_right(ts, lock) - 1
    pool = ([readings[i]] if i >= 0 else []) + [r for r in readings[bisect.bisect_right(ts, lock):] if r[0] <= start]
    asks = [side_prices(r, side)[0] for r in pool]
    asks = [a for a in asks if a is not None]
    return (min(asks) if asks else None), len(pool)


# ---------------------------------------------------------------- stored data
def load_meta(snap_dir):
    """Polymarket meta per market id, and the first tip per Central night from the moneyline markets."""
    meta, games = {}, {}
    for f in sorted(glob.glob(os.path.join(snap_dir, '*', 'meta.jsonl'))):
        with open(f) as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get('src') != 'polymarket':
                    continue
                meta[d['k']] = d
                if d.get('type') == 'moneyline' and d.get('start'):
                    games[d['event']] = d['start']
    tips = {}
    for s in games.values():
        tips[night(s)] = min(tips.get(night(s), 1 << 60), s)
    idx = collections.defaultdict(list)
    for k, m in meta.items():
        st = next((s for s, t in STAT_TYPE.items() if t == m.get('type')), None)
        if st and m.get('line') is not None:
            idx[(norm(m['q'].split(':')[0]), st, float(m['line']))].append(k)
    return meta, idx, tips


def load_quotes(snap_dir, keys):
    q = collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(snap_dir, '*', 'polymarket.jsonl'))):
        with open(f) as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d['k'] in keys and d.get('v'):          # v null = market dropped from the feed: not a reading
                    v = d['v']
                    q[d['k']].append((d['t'], v[0], v[1], v[2]))
    for k in q:
        q[k].sort(key=lambda r: r[0])
    return q


def asof_of(snap_dir):
    """Newest reading time in the stored polymarket files (last line of each file; no wall clock)."""
    best = 0
    for f in glob.glob(os.path.join(snap_dir, '*', 'polymarket.jsonl')):
        with open(f, 'rb') as fh:
            fh.seek(0, 2)
            n = fh.tell()
            fh.seek(max(0, n - 4096))
            tail = fh.read().decode('utf8', 'ignore').splitlines()
        for line in reversed(tail):
            try:
                best = max(best, json.loads(line)['t'])
                break
            except (ValueError, KeyError):
                continue
    return best


# ---------------------------------------------------------------- build
def build(plays, meta, idx, tips, quotes_loader, asof, window_start):
    rows, before = [], 0
    pending_match = []
    for p in sorted(plays, key=lambda x: x['id']):
        if p['firstSeen'] < window_start:
            before += 1
            continue
        r = dict(id=p['id'], group=group_of(p), rule=p.get('rule'), stat=p['mkt'], side=p['side'], line=p['line'], p=p['price'],
                 q=None, start=p['start'], first_seen=p['firstSeen'], lock=None, status='skipped', reason=None, market_id=None,
                 first_quote_t=None, best_ask=None, fill_t=None, fill_ask=None, fill_strict_t=None, _status=p.get('status'))
        r['lock'] = lock_of(p, tips)
        r['q'] = limit_price(p['price'])
        if p['mkt'] not in STAT_TYPE:
            r['reason'] = 'combo_stat'
        elif abs(p['line'] - round(p['line'])) < 1e-9:
            r['reason'] = 'whole_number_line'
        else:
            c = [k for k in idx.get((norm(p['name']), p['mkt'], float(p['line'])), []) if abs(meta[k]['start'] - p['start']) <= 7200]
            if not c:
                r['reason'] = 'no_market'
            else:
                r['market_id'] = min(c, key=lambda k: (abs(meta[k]['start'] - p['start']), k))
                if r['q'] <= 0:
                    r['reason'] = 'q_not_positive'
                else:
                    pending_match.append(r)
        rows.append(r)
    quotes = quotes_loader({r['market_id'] for r in pending_match})
    for r in pending_match:
        rd = quotes.get(r['market_id'], [])
        ba, npool = best_ask(rd, r['side'], r['lock'], r['start'])
        r['best_ask'] = ba
        r['first_quote_t'] = rd[0][0] if rd else None
        if r['start'] > asof:
            r['status'], r['reason'] = 'pending', 'before_tip'
            continue
        if ba is None:
            r['status'], r['reason'] = 'skipped', 'no_quote'
            continue
        r['status'] = 'logged'
        f = first_fill(rd, r['side'], r['lock'], r['start'], r['q'], False)
        fs = first_fill(rd, r['side'], r['lock'], r['start'], r['q'], True)
        if f:
            r['fill_t'], r['fill_ask'] = f
        if fs:
            r['fill_strict_t'] = fs[0]
    return rows, before


def aggregate(rows, before):
    g = collections.OrderedDict()
    for r in rows:
        a = g.setdefault(r['group'], collections.Counter())
        a['plays'] += 1
        if r['status'] == 'logged':
            a['logged'] += 1
            a['filled'] += r['fill_t'] is not None
            a['filled_strict'] += r['fill_strict_t'] is not None
        elif r['status'] == 'pending':
            a['pending'] += 1
        else:
            a['skipped_' + r['reason']] += 1
    out = {}
    for k, a in g.items():
        d = dict(a)
        d['fill_rate'] = round(a['filled'] / a['logged'], 4) if a['logged'] else None
        d['fill_rate_strict'] = round(a['filled_strict'] / a['logged'], 4) if a['logged'] else None
        out[k] = d
    return out, before


# ---------------------------------------------------------------- read
def gate(now, rows):
    """(ok, why). now = epoch seconds. Date is 2027-02-01 00:00 Central; count is filled primary plays (non-strict fill)."""
    t0 = datetime.datetime.fromisoformat(READ_DATE).replace(tzinfo=CT).timestamp()
    n = sum(1 for r in rows if r['group'] == 'primary' and r['status'] == 'logged' and r['fill_t'] is not None)
    why = []
    if now < t0:
        why.append('read date %s (Central) has not arrived' % READ_DATE)
    if n < READ_MIN_FILLED:
        why.append('%d filled primary plays, need %d' % (n, READ_MIN_FILLED))
    return (not why), why


def wilson(w, n, z=1.96):
    if not n:
        return None
    ph = w / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def roi(rows, coef, key):
    cost = prof = 0.0
    n = w = 0
    for r in rows:
        if r.get(key) is None or r.get('result') not in ('won', 'lost'):
            continue
        c = r['q'] + fee(r['q'], coef)
        n += 1
        cost += c
        if r['result'] == 'won':
            w += 1
            prof += 1 - c
        else:
            prof -= c
    return dict(n=n, W=w, L=n - w, roi=round(prof / cost, 4) if cost else None)


def read_block(rows):
    out = {}
    for grp in sorted({r['group'] for r in rows}, key=lambda x: (x != 'primary', x)):
        gr = [r for r in rows if r['group'] == grp and r['status'] == 'logged']
        filled = [r for r in gr if r['fill_t'] is not None and r.get('result') in ('won', 'lost')]
        unf = [r for r in gr if r['fill_t'] is None and r.get('result') in ('won', 'lost')]
        d = dict(logged=len(gr), filled=len(filled), fill_rate=round(len(filled) / len(gr), 4) if gr else None,
                 fee_033=roi(gr, FEE_A, 'fill_t'), fee_0695=roi(gr, FEE_B, 'fill_t'),
                 strict_fee_033=roi(gr, FEE_A, 'fill_strict_t'), strict_fee_0695=roi(gr, FEE_B, 'fill_strict_t'))
        wf = sum(r['result'] == 'won' for r in filled)
        wu = sum(r['result'] == 'won' for r in unf)
        d['win_rate_filled'] = dict(n=len(filled), W=wf, rate=round(wf / len(filled), 4) if filled else None, wilson95=wilson(wf, len(filled)))
        d['win_rate_unfilled'] = dict(n=len(unf), W=wu, rate=round(wu / len(unf), 4) if unf else None, wilson95=wilson(wu, len(unf)))
        if filled and unf:
            pf, pu = wf / len(filled), wu / len(unf)
            se = math.sqrt(pf * (1 - pf) / len(filled) + pu * (1 - pu) / len(unf))
            d['h2_diff_filled_minus_unfilled'] = dict(diff=round(pf - pu, 4), ci95=[round(pf - pu - 1.96 * se, 4), round(pf - pu + 1.96 * se, 4)])
        if filled:
            implied = sum(r['q'] + fee(r['q'], FEE_A) for r in filled) / len(filled)
            d['implied_rate_q_plus_fee'] = round(implied, 4)
            ci, ro = wilson(wf, len(filled)), d['fee_033']['roi']
            if d['fill_rate'] is not None and d['fill_rate'] < 0.20:
                v = 'does not fill (fill rate under 20%)'
            elif len(filled) < 30:
                v = 'report only (fewer than 30 filled plays)'
            elif ro is not None and ro > 0 and ci[0] > implied:
                v = 'SUPPORTS'
            elif ro is not None and ro < 0 and ci[1] < implied:
                v = 'CONTRADICTS'
            else:
                v = 'INCONCLUSIVE'
            d['verdict'] = v
        out[grp] = d
    return out


# ---------------------------------------------------------------- main
def run(plays, snap_dir, window_start, now=None, read=False, asof=None):
    meta, idx, tips = load_meta(snap_dir)
    asof = asof_of(snap_dir) if asof is None else asof
    rows, before = build(plays, meta, idx, tips, lambda keys: load_quotes(snap_dir, keys), asof, window_start)
    groups, before = aggregate(rows, before)
    doc = dict(schema_version=1, window_start=window_start, asof=asof, before_window=before, groups=groups)
    status = {r['id']: r.pop('_status') for r in rows}
    if read:
        ok, why = gate(now if now is not None else asof, rows)
        if not ok:
            return None, why
        for r in rows:
            r['result'] = status[r['id']] if status[r['id']] in ('won', 'lost') else None
        doc['read'] = read_block(rows)
    doc['rows'] = rows
    return doc, None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--plays-json', help='output of scripts/pm_shadow_limit_plays.mjs')
    ap.add_argument('--ledger', help='dir with v2_plays.json and v2_passed.json (runs the node helper)')
    ap.add_argument('--snapshots', required=True, help='dir of per-day folders with meta.jsonl and polymarket.jsonl')
    ap.add_argument('--out', default=os.path.join(HERE, '..', 'data', 'pm_shadow_limit.json'))
    ap.add_argument('--window-start', type=int, default=WINDOW_START, help='epoch override (dry runs only)')
    ap.add_argument('--read', action='store_true', help='compute results; refused before the prereg gate')
    ap.add_argument('--now', type=int, help='epoch for the date gate (default: newest stored reading)')
    a = ap.parse_args(argv)
    if a.ledger:
        tmp = os.path.join(os.path.dirname(os.path.abspath(a.out)), '.pm_shadow_plays.tmp.json')
        subprocess.run(['node', os.path.join(HERE, 'pm_shadow_limit_plays.mjs'), a.ledger, tmp], check=True)
        a.plays_json = tmp
    if not a.plays_json:
        ap.error('give --plays-json or --ledger')
    with open(a.plays_json) as fh:
        plays = json.load(fh)
    if a.ledger:
        os.remove(a.plays_json)
    doc, why = run(plays, a.snapshots, a.window_start, now=a.now, read=a.read)
    if doc is None:
        print('REFUSED: the read gate is not satisfied: ' + '; '.join(why) + '. Counts only until then.', file=sys.stderr)
        return 2
    with open(a.out, 'w') as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
        fh.write('\n')
    print('window_start', a.window_start, 'asof', doc['asof'], 'before_window', doc['before_window'])
    for k, v in doc['groups'].items():
        print(k, {x: y for x, y in v.items()})
    if 'read' in doc:
        print(json.dumps(doc['read'], indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())

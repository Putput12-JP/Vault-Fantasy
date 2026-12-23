#!/usr/bin/env python3
"""
Polymarket game markets (NFL, college football, NBA) from the Pendulum Flow orderbook archive.

Source: https://archive.pendulumflow.com, every Polymarket order book per UTC hour, free (credit "pendulumflow").
v3 (one Parquet per hour, CC BY 4.0) ends at 2026-10-30T18; later hours come from v3.1 (CC BY-NC 4.0), where an hour
is several files split by category and listed in its manifest, and an exact mirror row for a market's second token is
dropped (rebuilt here). Published about 5 hours behind, so this is for grading and testing, not live signals.
Market ids come from Polymarket's Gamma API (series per sport); the archive stores a market as its 32 raw bytes and an
outcome token as its 32-byte big-endian integer, so both filter with from_hex().

  closes   Each finished game's Polymarket price at kickoff for the moneyline, every spread and every total line on its
           ladder: the last quote before kickoff (mid of bid and ask when the spread is 10c or tighter, else the last
           trade), both outcome tokens averaged into one chance. -> data/pm_closes.json, kept for the season.
  tape     Every moneyline trade in a date window, for tests (scripts/test_pm_vs_books.py). Cached per hour.

Usage:
  python3 scripts/pm_archive.py closes --sports nfl,nba,cfb --days 4
  python3 scripts/pm_archive.py tape --sport nfl --since 2026-09-03 --until 2026-09-30 --cache .cache/pm_archive
Needs: pip install duckdb pytz
"""
import argparse, datetime as dt, gzip, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SERIES = {'nfl': 12185, 'cfb': 12756, 'nba': 10345, 'cbb': 10470}
V3_START = dt.datetime(2026, 8, 18, 6, tzinfo=dt.timezone.utc)
# v3 (one Parquet per hour) stopped at 2026-10-30T18. Later hours are v3.1 only: several files per hour, split by
# market category and listed by the hour's manifest. v3.1 starts at 2026-10-27T00, so the overlap stays on v3.
V3_LAST = dt.datetime(2026, 10, 30, 18, tzinfo=dt.timezone.utc).timestamp()
LAG_H = 6                      # the archive publishes about 5 hours behind; wait a little longer
URL = 'https://dl.pendulumflow.com/v3/{d}/{h:02d}/{d}T{h:02d}.parquet'
URL31 = 'https://dl.pendulumflow.com/v3.1/{d}/{h:02d}/{f}'
# Game markets file under sports. A market missing from the hour's category map lands in uncategorised or unknown.
CATS31 = ('sports', 'uncategorised', 'unknown')
MIRRORED = ('best_bid_ask', 'book', 'price_change')   # event types whose exact second-token twins v3.1 drops
CLOSES = os.path.join(ROOT, 'data', 'pm_closes.json')
CREDIT = ('Polymarket prices from the Pendulum Flow orderbook archive (archive.pendulumflow.com): v3 hours CC BY 4.0, '
          'v3.1 hours (from 2026-10-30T19 UTC) CC BY-NC 4.0')
TYPES = ('moneyline', 'spreads', 'totals')


def curl_json(url, tries=3):
    for i in range(tries):
        p = subprocess.run(['curl', '-s', '--compressed', '--max-time', '60', url], capture_output=True)
        try:
            return json.loads(p.stdout)
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def ts(s):
    s = s.replace(' ', 'T').replace('Z', '+00:00')
    return dt.datetime.fromisoformat(s + ':00' if s.endswith('+00') else s).timestamp()


def games(sport, since, until):
    """Game events (those with a moneyline) kicking off in [since, until): slug, title, kickoff and their moneyline,
    spread and total markets with outcomes, token ids (as 64-hex) and line."""
    out, seen = [], set()
    for closed in ('true', 'false'):
        off = 0
        while True:
            q = (f'https://gamma-api.polymarket.com/events?series_id={SERIES[sport]}&closed={closed}&limit=100&offset={off}'
                 f'&end_date_min={iso(since)}&end_date_max={iso(until + 86400)}')
            E = curl_json(q) or []
            for i in range(3):
                if isinstance(E, list):
                    break
                time.sleep(2 * (i + 1))
                E = curl_json(q) or []
            if not isinstance(E, list):
                raise RuntimeError(f'gamma events for {sport} (closed={closed}, offset={off}): expected a list, got '
                                   f'{type(E).__name__}: {str(E)[:200]}')
            for e in E:
                if not isinstance(e, dict):
                    print(f'warning: {sport} skipping non-object event {str(e)[:80]!r} ({type(e).__name__})')
                    continue
                ms = [m for m in e.get('markets') or [] if isinstance(m, dict) and m.get('sportsMarketType') in TYPES]
                if not any(m['sportsMarketType'] == 'moneyline' for m in ms) or e['id'] in seen:
                    continue
                k = e.get('startTime') or e.get('endDate')
                try:
                    ko = ts(k)
                except Exception:
                    continue
                if not (since <= ko < until):
                    continue
                seen.add(e['id'])
                mk = []
                for m in ms:
                    try:
                        toks = [hex(int(x))[2:].zfill(64) for x in json.loads(m['clobTokenIds'])]
                        outs = json.loads(m['outcomes'])
                    except Exception:
                        continue
                    mk.append({'cid': m['conditionId'].lower()[2:], 'type': m['sportsMarketType'], 'line': m.get('line'),
                               'outcomes': outs, 'tokens': toks, 'q': m.get('question')})
                out.append({'sport': sport, 'slug': e.get('slug'), 'title': e.get('title'), 'kickoff': int(ko), 'markets': mk})
            if len(E) < 100:
                break
            off += 100
    return sorted(out, key=lambda g: g['kickoff'])


def con():
    import duckdb
    c = duckdb.connect()
    c.execute('INSTALL httpfs; LOAD httpfs;')
    # One thread, then httpfs backoff. The archive allows 40 requests per 10s per IP (cut on 2026-10-12).
    c.execute('SET threads TO 1')
    c.execute('SET http_retries=6')
    c.execute('SET http_retry_wait_ms=2000')
    c.execute('SET http_retry_backoff=2')
    return c


_HOURS = {}


def hour_files(t):
    """(parquet urls, is_v31) for the hour starting at t, or None while the hour is not published.
    v3 is one file per hour; a v3.1 hour is whatever its manifest lists as the lean file(s) of CATS31."""
    t = int(t // 3600) * 3600
    if t in _HOURS:
        return _HOURS[t]
    d = dt.datetime.fromtimestamp(t, dt.timezone.utc)
    day = d.strftime('%Y-%m-%d')
    if t <= V3_LAST:
        r = ([URL.format(d=day, h=d.hour)], False)
    else:
        m = curl_json(URL31.format(d=day, h=d.hour, f=f'{day}T{d.hour:02d}.manifest.json'))
        if not isinstance(m, dict) or not isinstance(m.get('files'), list):
            return None                     # 404 (a JSON error body) or unreachable: not published, ask again later
        fs = [f['file'] for f in m['files'] if f.get('role') == 'lean' and f.get('category') in CATS31]
        if not fs:
            raise RuntimeError(f'v3.1 manifest for {day}T{d.hour:02d} lists no {"/".join(CATS31)} file')
        r = ([URL31.format(d=day, h=d.hour, f=f) for f in fs], True)
    _HOURS[t] = r
    return r


def hour_url(t):
    return hour_files(t)[0][0]


def in_list(cids):
    return ', '.join(f"from_hex('{c}')" for c in cids)


def query(c, t, event, cols, cids, before=None, mirror=False):
    """Rows of one event type for these markets in the hour starting at t (None if the hour is not published).
    mirror=True appends a last column: True when v3.1 dropped this row's exact twin on the market's other token
    (always False on v3, which stores both tokens)."""
    hf = hour_files(t)
    if hf is None:
        return None
    urls, v31 = hf
    if v31 and event in MIRRORED and not mirror:
        # Reading these without rebuilding the dropped twins would silently lose the second token's rows.
        raise ValueError(f'{event} in a v3.1 hour drops mirror twins: pass mirror=True and rebuild them (see close_of)')
    w = f"event_type = '{event}' AND market IN ({in_list(cids)})"
    if before is not None:
        w += f' AND epoch_ms(timestamp) < {int(before * 1000)}'
    if mirror:
        cols += ', mirror_dropped' if v31 else ', false'
    url = urls[0]
    src = ', '.join(f"'{u}'" for u in urls)
    sql = f"SELECT {cols} FROM read_parquet([{src}], union_by_name=true) WHERE {w}"
    for attempt in range(5):
        try:
            return c.execute(sql).fetchall()
        except Exception as e:
            msg = str(e)
            if '404' in msg or 'Not Found' in msg:
                return None
            if '429' in msg or '503' in msg:
                if attempt < 4:
                    time.sleep(15 * (attempt + 1))
                    continue
                break
            raise
    raise RuntimeError(f'rate limited on {url}')


# ── closes ─────────────────────────────────────────────────────────────────────────────────────
# Batching: a game's close needs two hours (kickoff hour, hour before) x two event types, each a scan of a whole hourly file. CBB has about
# 30 games kicking off in one evening hour, so reading per game repeated the same scan 30 times (about 35 s a game). `plan` registers the
# games still to do; the first game to need an hour reads it ONCE for every planned game in that hour, and each game then takes its own
# rows (its tokens, quotes before ITS kickoff). A game that was not planned, or an hour not batched, reads on its own as before.
PLAN, BATCH, CHUNK = {}, {}, 25


def plan(games):
    PLAN.clear(); BATCH.clear()
    for g in games:
        h = (g['kickoff'] // 3600) * 3600
        for t in (h, h - 3600):
            PLAN.setdefault(t, []).append(g)


def rows_for(c, t, event, cols, g, mirror=False):
    """Rows (asset, ms, ...) of one event type in the hour starting at t for game g, before g's kickoff; None if the hour is unpublished."""
    key = (t, event)
    if key not in BATCH and PLAN.get(t):
        rows, games = [], PLAN[t]
        for i in range(0, len(games), CHUNK):
            part = games[i:i + CHUNK]
            got = query(c, t, event, cols, [m['cid'] for x in part for m in x['markets']],
                        before=max(x['kickoff'] for x in part), mirror=mirror)
            if got is None:
                rows = None
                break
            rows += got
        BATCH[key] = rows
    if key not in BATCH:
        return query(c, t, event, cols, [m['cid'] for m in g['markets']], before=g['kickoff'], mirror=mirror)
    if BATCH[key] is None:
        return None
    toks = {tk for m in g['markets'] for tk in m['tokens']}
    return [r for r in BATCH[key] if r[0] in toks and r[1] < g['kickoff'] * 1000]

def close_of(g, c):
    """Last quote before kickoff for every outcome token of the game's markets (kickoff hour, then the hour before)."""
    other = {}
    for m in g['markets']:
        if len(m['tokens']) == 2:
            other[m['tokens'][0]], other[m['tokens'][1]] = m['tokens'][1], m['tokens'][0]
    ko, last = g['kickoff'], {}

    def put(a, tm, b, k):
        if a not in last or tm > last[a][0]:
            last[a] = (tm, b, k)
    for t in ((ko // 3600) * 3600, (ko // 3600) * 3600 - 3600):
        rows = rows_for(c, t, 'best_bid_ask', "lower(hex(asset_id)), epoch_ms(timestamp), best_bid, best_ask", g, mirror=True)
        if rows is None:
            return None
        for a, tm, b, k, twin in rows:
            b = float(b) if b is not None else None
            k = float(k) if k is not None else None
            put(a, tm, b, k)
            # v3.1 stores one row for an exact mirror pair: the other token's quote is bid 1 - ask, ask 1 - bid at the
            # same time (the archive's quickstart.py expand_twins). Rebuild it so that token's last quote is current.
            if twin and a in other:
                put(other[a], tm, round(1 - k, 4) if k is not None else None, round(1 - b, 4) if b is not None else None)
        trades = rows_for(c, t, 'last_trade_price', "lower(hex(asset_id)), epoch_ms(timestamp), price", g) or []
        for a, tm, p in trades:
            key = 'trade:' + a
            if key not in last or tm > last[key][0]:
                last[key] = (tm, float(p))
        if all(any(tk in last for tk in m['tokens']) for m in g['markets'] if m['type'] == 'moneyline'):
            break
    def mid(tok):
        q = last.get(tok)
        if q and q[1] is not None and q[2] is not None and 0 < q[1] <= q[2] and q[2] - q[1] <= 0.10:
            return (q[1] + q[2]) / 2, q[1], q[2]
        tr = last.get('trade:' + tok)
        return (tr[1], None, None) if tr else (None, None, None)
    res = {'ml': None, 'spreads': [], 'totals': []}
    for m in g['markets']:
        (m0, b0, a0), (m1, b1, a1) = mid(m['tokens'][0]), mid(m['tokens'][1])
        if m0 is None and m1 is None:
            continue
        p0 = (m0 + (1 - m1)) / 2 if m0 is not None and m1 is not None else m0 if m0 is not None else 1 - m1
        row = {'outcomes': m['outcomes'], 'p': round(p0, 4), 'bid': b0, 'ask': a0}
        if m['type'] == 'moneyline':
            res['ml'] = row
        elif m['type'] == 'spreads':
            res['spreads'].append(dict(row, line=m['line']))
        else:
            res['totals'].append(dict(row, line=m['line']))
    res['spreads'].sort(key=lambda r: (r['outcomes'][0], r['line'] or 0))
    res['totals'].sort(key=lambda r: r['line'] or 0)
    return res


def cmd_closes(a):
    now = time.time()
    data = json.load(open(CLOSES)) if os.path.exists(CLOSES) else {'games': {}}
    G = data.setdefault('games', {})
    c, n, t0 = con(), 0, time.time()
    for sport in a.sports.split(','):
        todo = [g for g in games(sport, max(V3_START.timestamp(), now - a.days * 86400), now - LAG_H * 3600)
                if a.force or f"{sport}|{g['slug']}" not in G]
        plan(todo)
        for g in todo:
            k = f"{sport}|{g['slug']}"
            if a.max_secs and time.time() - t0 > a.max_secs:      # stop cleanly; the next run takes the rest
                break
            try:
                r = close_of(g, c)
            except RuntimeError as e:
                print(f'  {k}: skip, {e}', flush=True)
                time.sleep(1)
                continue
            if r is None or r['ml'] is None:
                print(f"  {k}: {'hour not published yet' if r is None else 'no moneyline quote before kickoff'}", flush=True)
                time.sleep(1)
                continue
            G[k] = {'sport': sport, 'slug': g['slug'], 'title': g['title'], 'kickoff': g['kickoff'], **r}
            n += 1
            print(f"  {k}: ml {r['ml']['outcomes'][0]} {r['ml']['p']}, {len(r['spreads'])} spreads, {len(r['totals'])} totals", flush=True)
            time.sleep(1)
    data.update(generated=iso(now), credit=CREDIT)
    json.dump(data, open(CLOSES, 'w'), separators=(',', ':'), sort_keys=True)
    print(f'closes: {n} new, {len(G)} games in {os.path.relpath(CLOSES, ROOT)}')


# ── tape ───────────────────────────────────────────────────────────────────────────────────────
def cmd_tape(a):
    since = dt.datetime.fromisoformat(a.since).replace(tzinfo=dt.timezone.utc).timestamp()
    until = dt.datetime.fromisoformat(a.until).replace(tzinfo=dt.timezone.utc).timestamp()
    G = games(a.sport, since, until)
    ml = {m['cid']: (g['slug'], m) for g in G for m in g['markets'] if m['type'] == 'moneyline'}
    os.makedirs(a.cache, exist_ok=True)
    json.dump(G, open(os.path.join(a.cache, f'{a.sport}_games.json'), 'w'))
    first = max(V3_START.timestamp(), min(g['kickoff'] for g in G) - a.lookback * 86400)
    hours = list(range(int(first // 3600) * 3600, int(max(g['kickoff'] for g in G)) + 3600, 3600))
    print(f'{len(G)} games, {len(ml)} moneylines, {len(hours)} hours', flush=True)
    cids = sorted(ml)

    def one(t):
        p = os.path.join(a.cache, f'{a.sport}_{iso(t)[:13]}.json.gz')
        if os.path.exists(p):
            return 0
        c = con()
        rows = query(c, t, 'last_trade_price', "lower(hex(market)), lower(hex(asset_id)), epoch_ms(timestamp), price, size", cids)
        if rows is None:
            return -1
        with gzip.open(p, 'wt') as f:
            json.dump([[m, aid, tm, float(pr), float(sz)] for m, aid, tm, pr, sz in rows], f)
        return len(rows)
    done = 0
    with ThreadPoolExecutor(8) as ex:
        for i, r in enumerate(ex.map(one, hours)):
            done += max(r, 0)
            if i % 48 == 0:
                print(f'  {i}/{len(hours)} hours, {done} trades', flush=True)
    print(f'tape: {done} new trades cached in {a.cache}')


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest='cmd', required=True)
    c = s.add_parser('closes'); c.add_argument('--sports', default='nfl,cfb,nba'); c.add_argument('--days', type=float, default=4); c.add_argument('--force', action='store_true'); c.add_argument('--max-secs', type=float, default=0)
    t = s.add_parser('tape'); t.add_argument('--sport', default='nfl'); t.add_argument('--since', required=True); t.add_argument('--until', required=True)
    t.add_argument('--cache', default=os.path.join(ROOT, '.cache', 'pm_archive')); t.add_argument('--lookback', type=float, default=7)
    a = p.parse_args()
    {'closes': cmd_closes, 'tape': cmd_tape}[a.cmd](a)


if __name__ == '__main__':
    main()

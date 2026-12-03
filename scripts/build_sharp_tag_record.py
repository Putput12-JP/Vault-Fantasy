#!/usr/bin/env python3
"""
Sharp tag record: how often the "Sharp: <side>" tag on the Sharp Money Board wins, by sport and market.

The tag is not stored anywhere. The Board works it out live (readGame in sharp-money/index.html) from the game's Pinnacle move since
the open and the money-vs-tickets split. It shows "Sharp: <side>" when TWO signals agree on one side and none points the other way:

  line   Pinnacle's number moved toward the side since the open (spread 0.5 pt, total 1 pt, moneyline 3 pts of no-vig chance)
  money  the side has 10+ points more of the money than of the tickets, on 50% or fewer of the tickets

Sharp-account (wallet) money is context only and is NOT part of the tag. A book still behind Pinnacle is not part of the tag either.
This file mirrors the rule from scripts/fetch-sharp-money.mjs cardSignals() (same thresholds, same de-vig), so the record and the Board agree.

What is recorded: the tag AS SHOWN at the last refresh before kickoff, one row per game and market. While a game is upcoming its row is
rewritten every run (side, number, time); a row whose tag has gone is deleted (counted as dropped). At kickoff the row freezes, and it is
graded from the final score in state.json. The number graded is Pinnacle's number at that last read.

Prices are never invented. A row carries a price only when a US book on data/topreads_rules.json us_books has the tagged side at the SAME number
in the stored soft-book quotes of that read; otherwise it is unpriced and only its win-loss counts. Units are reported on priced rows only.

Before this ledger existed the tag was never written down. The Top Reads pick ledger (state.json picks) logged the first line/money signal
per game, side and market, so a rough rebuild is published beside the record as `legacy`. It is NOT the tag: it counts reads that later
conflicted, and it is never added to the forward record.

Usage:
  python3 scripts/build_sharp_tag_record.py --dir=sharp-out [--rules=data/topreads_rules.json] [--now=UNIX]
  python3 scripts/build_sharp_tag_record.py --selftest
Files in --dir: reads data.json and state.json (and the previous sharp_tag_ledger.json); writes sharp_tag_ledger.json and sharp_tag_record.json.
Stdlib only.
"""
import argparse, datetime as dt, json, math, os, sys, tempfile
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
CT = ZoneInfo('America/Chicago')
SPORTS = ('nfl', 'cfb', 'nba', 'cbb')
MARKETS = ('sp', 'tot', 'ml')
LEDGER_V = 1
SIDES = {'sp': ('away', 'home'), 'ml': ('away', 'home'), 'tot': ('over', 'under')}


# ── the tag rule (mirror of cardSignals in fetch-sharp-money.mjs) ────────────
def pdev(a, b):
    """No-vig chance of the first price, power method (the same bisection as the poller's pdev)."""
    f = lambda l: -l / (-l + 100) if l < 0 else 100 / (l + 100)
    o, i = f(a), f(b)
    s, r = .5, 3.0
    for _ in range(40):
        d = (s + r) / 2
        if o ** d + i ** d > 1:
            s = d
        else:
            r = d
    d = (s + r) / 2
    return o ** d / (o ** d + i ** d)


def signals(e, m):
    """{'line': side|None, 'money': side|None, 'hl': number, 'txt': {...}} for one market of one game."""
    out = {'line': None, 'money': None, 'txt': {}}
    n, o = e.get('pin') or {}, e.get('open') or {}
    hl = ((n.get(m) or {}).get('line'))
    if hl is None:
        hl = ((e.get('consensus') or {}).get(m) or {}).get('line')
    if n and o:
        if m == 'sp' and n.get('sp') and o.get('sp'):
            d = o['sp']['line'] - n['sp']['line']
            if abs(d) >= .5:
                out['line'] = 'home' if d > 0 else 'away'
                out['txt']['line'] = '%+g to %+g' % (o['sp']['line'], n['sp']['line'])
        if m == 'tot' and n.get('tot') and o.get('tot'):
            d = n['tot']['line'] - o['tot']['line']
            if abs(d) >= 1:
                out['line'] = 'over' if d > 0 else 'under'
                out['txt']['line'] = '%g to %g' % (o['tot']['line'], n['tot']['line'])
        if m == 'ml' and n.get('ml') and o.get('ml') and o['ml'].get('home') and o['ml'].get('away') and n['ml'].get('home') and n['ml'].get('away'):
            v, y = pdev(o['ml']['home'], o['ml']['away']), pdev(n['ml']['home'], n['ml']['away'])
            d = y - v
            if abs(d) >= .03:
                out['line'] = 'home' if d > 0 else 'away'
                out['txt']['line'] = 'home %d%% to %d%%' % (round(v * 100), round(y * 100))
    sp = (e.get('splits') or {}).get(m)
    if sp:
        for p in SIDES[m]:
            h = sp.get(p)
            if h and h.get('m') is not None and h.get('t') is not None and h['t'] <= 50 and h['m'] - h['t'] >= 10:
                out['money'] = p
                out['txt']['money'] = '%d%% of the money on %d%% of tickets' % (h['m'], h['t'])
    out['hl'] = hl
    return out


def tag(e, m):
    """The side the Board tags 'Sharp:' on this market, or None. Two signals on one side, nothing on the other."""
    s = signals(e, m)
    if s['line'] and s['money'] and s['line'] == s['money']:
        return s
    return None


def best_us_price(e, m, side, hl, us_books):
    """Best price for the side at the SAME number among the whitelisted US books in the stored soft quotes: (price, book) or (None, None)."""
    best = (None, None)
    for book, q in (e.get('soft') or {}).items():
        if book not in us_books or not q or not q.get(m):
            continue
        row = q[m]
        if m in ('sp', 'tot') and row.get('line') != hl:
            continue
        p = row.get(side)
        if p is None or abs(p) < 100:
            continue
        if best[0] is None or payout(p) > payout(best[0]):
            best = (p, book)
    return best


def payout(price):
    return price / 100 if price > 0 else 100 / -price


# ── ledger ───────────────────────────────────────────────────────────────────
def snap(ledger, games, now, us_books):
    """Rewrite the rows of upcoming games from this read. Frozen rows (kickoff passed) are never touched."""
    rows = ledger['rows']
    seen = 0
    for e in games:
        if e.get('sport') not in SPORTS or e.get('start') is None or e['start'] <= now:
            continue
        seen += 1
        for m in MARKETS:
            key = '%s|%s' % (e['key'], m)
            t = tag(e, m)
            old = rows.get(key)
            if old and old.get('frozen'):
                continue
            if not t:
                if old:
                    del rows[key]
                    ledger['meta']['dropped'] = ledger['meta'].get('dropped', 0) + 1
                continue
            side = t['line']
            price, book = best_us_price(e, m, side, t['hl'], us_books)
            row = {
                'game': e['key'], 'gameLbl': '%s @ %s' % ((e.get('away') or {}).get('abbr') or (e.get('away') or {}).get('short'), (e.get('home') or {}).get('abbr') or (e.get('home') or {}).get('short')),
                'sport': e['sport'], 'start': e['start'], 'm': m, 'side': side,
                'hline': t['hl'] if m == 'sp' else None, 'line': t['hl'] if m == 'tot' else None,
                'sig': t['txt'], 'price': price, 'book': book,
                'firstTs': old['firstTs'] if old else now, 'ts': now, 'flips': (old or {}).get('flips', 0) + (1 if old and old['side'] != side else 0),
                'result': None, 'units': None,
            }
            rows[key] = row
    ledger['meta']['last_seen_games'] = seen


def freeze_and_grade(ledger, state_games, now):
    rows = ledger['rows']
    for r in rows.values():
        if r['start'] <= now:
            r['frozen'] = True
        if r.get('result') is not None or not r.get('frozen'):
            continue
        fin = (state_games.get(r['game']) or {}).get('final')
        if not fin or fin.get('home') is None or fin.get('away') is None:
            continue
        home, away = fin['home'], fin['away']
        v = None
        if r['m'] == 'ml':
            v = 0 if home == away else (1 if (home > away) == (r['side'] == 'home') else -1)
        elif r['m'] == 'sp' and r['hline'] is not None:
            d = home + r['hline'] - away
            d = d if r['side'] == 'home' else -d
            v = 1 if d > 0 else -1 if d < 0 else 0
        elif r['m'] == 'tot' and r['line'] is not None:
            d = home + away - r['line']
            d = d if r['side'] == 'over' else -d
            v = 1 if d > 0 else -1 if d < 0 else 0
        if v is None:
            continue
        r['result'] = v
        r['final'] = {'home': home, 'away': away}
        r['units'] = None if r.get('price') is None else (0 if v == 0 else round(payout(r['price']), 3) if v > 0 else -1)


# ── record ───────────────────────────────────────────────────────────────────
def wilson(w, n, z=1.96):
    if not n:
        return None, None
    p = w / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    a = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round((c - a) / d, 3), round((c + a) / d, 3)


def tally(rows):
    w = sum(1 for r in rows if r.get('result') == 1)
    l = sum(1 for r in rows if r.get('result') == -1)
    p = sum(1 for r in rows if r.get('result') == 0)
    pend = sum(1 for r in rows if r.get('result') is None)
    priced = [r for r in rows if r.get('result') is not None and r.get('units') is not None]
    lo, hi = wilson(w, w + l)
    return {'n': w + l + p, 'w': w, 'l': l, 'p': p, 'pending': pend,
            'win': round(w / (w + l), 3) if w + l else None, 'wilson_lo': lo, 'wilson_hi': hi,
            'units': round(sum(r['units'] for r in priced), 2) if priced else None, 'unitsN': len(priced)}


def slices(rows):
    out = {}
    for s in ('all',) + SPORTS:
        rs = [r for r in rows if s == 'all' or r['sport'] == s]
        cell = {'all': tally(rs)}
        for m in MARKETS:
            cell[m] = tally([r for r in rs if r['m'] == m])
        out[s] = cell
    return out


def legacy_from_picks(picks):
    """Rough rebuild from the Top Reads pick ledger: reads with BOTH a line and a money signal. Includes reads that later conflicted. Not the tag."""
    rows = []
    for p in (picks or {}).values():
        if p.get('sport') in SPORTS and {'line', 'money'} <= set(p.get('kinds') or []):
            rows.append({'sport': p['sport'], 'm': p['m'], 'result': p.get('result'), 'units': None, 'conflict': bool(p.get('conflict'))})
    return {
        'note': 'Rebuilt from the Top Reads pick ledger (first line and money signal per game, side and market, since Sep 29). It counts reads that later conflicted, '
                'so it is not what the Board showed. CBB was never logged. Context for the forward record below, never added to it.',
        'rows': len(rows), 'conflicted': sum(1 for r in rows if r['conflict']),
        'by_sport': {s: {'all': tally([r for r in rows if r['sport'] == s]), **{m: tally([r for r in rows if r['sport'] == s and r['m'] == m]) for m in MARKETS}} for s in SPORTS if s != 'cbb'},
        'overall': tally(rows),
    }


def build_record(ledger, state, now):
    rows = list(ledger['rows'].values())
    graded = sorted([r for r in rows if r.get('result') is not None], key=lambda r: -r['start'])
    live = sorted([r for r in rows if not r.get('frozen')], key=lambda r: r['start'])
    first = min([r['firstTs'] for r in rows], default=None)
    return {
        'v': LEDGER_V,
        'generated': dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'generated_ct': dt.datetime.fromtimestamp(now, CT).strftime('%a %b %-d, %-I:%M %p CT'),
        'since': ledger['meta'].get('born'),
        'since_ct': dt.datetime.fromtimestamp(ledger['meta']['born'], CT).strftime('%a %b %-d, %-I:%M %p CT') if ledger['meta'].get('born') else None,
        'rule': 'Sharp: tag = Pinnacle moved toward a side since the open AND that side has 10+ points more of the money than of the tickets (on 50% or fewer of the tickets), with nothing pointing the other way. Recorded at the last refresh before kickoff. Wallet money and books behind Pinnacle are not part of it. Context only, not a bet signal.',
        'meter': 'Context only',
        'rows': len(rows), 'dropped': ledger['meta'].get('dropped', 0),
        'record': slices(rows),
        'today': [{k: r[k] for k in ('game', 'gameLbl', 'sport', 'start', 'm', 'side', 'hline', 'line', 'sig', 'price', 'book')} for r in live],
        'recent': [{k: r.get(k) for k in ('game', 'gameLbl', 'sport', 'start', 'm', 'side', 'hline', 'line', 'price', 'book', 'result', 'units', 'final')} for r in graded[:40]],
        'legacy': legacy_from_picks((state or {}).get('picks')),
    }


# ── io ───────────────────────────────────────────────────────────────────────
def load(path, default):
    if not os.path.isfile(path):
        return default
    with open(path) as f:
        return json.load(f)    # a file that exists but does not parse raises: the old one is never replaced by an empty ledger


def write(path, obj):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or '.', suffix='.tmp')
    with os.fdopen(fd, 'w') as f:
        json.dump(obj, f, separators=(',', ':'))
    os.replace(tmp, path)


def run(dir_, rules_path, now=None):
    data = load(os.path.join(dir_, 'data.json'), None)
    if not data:
        raise SystemExit('data.json missing: nothing to read')
    state = load(os.path.join(dir_, 'state.json'), {})
    now = now or data.get('ts') or int(dt.datetime.now(dt.timezone.utc).timestamp())
    us_books = set((load(rules_path, {}) or {}).get('us_books') or ['DraftKings', 'FanDuel', 'BetMGM', 'Caesars', 'Fanatics', 'BetRivers', 'bet365'])
    lp = os.path.join(dir_, 'sharp_tag_ledger.json')
    ledger = load(lp, {'v': LEDGER_V, 'meta': {'born': now}, 'rows': {}})
    ledger.setdefault('meta', {}).setdefault('born', now)
    snap(ledger, data.get('games') or [], now, us_books)
    freeze_and_grade(ledger, state.get('games') or {}, now)
    write(lp, ledger)
    rec = build_record(ledger, state, now)
    write(os.path.join(dir_, 'sharp_tag_record.json'), rec)
    return ledger, rec


# ── selftest ─────────────────────────────────────────────────────────────────
def selftest():
    def game(**k):
        g = {'key': 'nba:1', 'sport': 'nba', 'start': 2000, 'away': {'abbr': 'A'}, 'home': {'abbr': 'H'},
             'pin': {'sp': {'line': -5, 'home': -110, 'away': -110}, 'tot': {'line': 220, 'over': -110, 'under': -110}, 'ml': {'home': -200, 'away': 170}},
             'open': {'sp': {'line': -3.5, 'home': -110, 'away': -110}, 'tot': {'line': 220, 'over': -110, 'under': -110}, 'ml': {'home': -200, 'away': 170}},
             'splits': {'sp': {'home': {'t': 40, 'm': 55}, 'away': {'t': 60, 'm': 45}}},
             'soft': {'DraftKings': {'sp': {'line': -5, 'home': -105, 'away': -115}}, 'FanDuel': {'sp': {'line': -4.5, 'home': 100, 'away': -120}}, 'Underdog': {'sp': {'line': -5, 'home': 110, 'away': -130}}}}
        g.update(k)
        return g
    us = {'DraftKings', 'FanDuel'}
    g = game()
    t = tag(g, 'sp')
    assert t and t['line'] == 'home', 'line + money on home must tag'
    assert tag(g, 'tot') is None and tag(g, 'ml') is None, 'no move or no split, no tag'
    g2 = game(splits={'sp': {'home': {'t': 55, 'm': 65}, 'away': {'t': 45, 'm': 35}}})
    assert tag(g2, 'sp') is None, 'money on 55% of tickets is not a money signal'
    g3 = game(splits={'sp': {'home': {'t': 60, 'm': 50}, 'away': {'t': 40, 'm': 52}}})
    assert tag(g3, 'sp') is None, 'a 12 point money edge is needed'
    g4 = game(splits={'sp': {'home': {'t': 60, 'm': 45}, 'away': {'t': 40, 'm': 55}}})
    assert tag(g4, 'sp') is None, 'line says home, money says away: mixed, not a tag'
    # tolerance: the 0.5 point spread move and the 1 point total move edges
    assert signals(game(open={'sp': {'line': -4.5}}), 'sp')['line'] == 'home'
    assert signals(game(open={'sp': {'line': -5}}), 'sp')['line'] is None
    assert signals(game(open={'tot': {'line': 219.5}}), 'tot')['line'] is None
    assert signals(game(open={'tot': {'line': 219}}), 'tot')['line'] == 'over'
    # price: same number, whitelisted books only (Underdog is a pick'em app, FanDuel is at -4.5)
    assert best_us_price(g, 'sp', 'home', -5, us) == (-105, 'DraftKings')
    assert best_us_price(g, 'sp', 'home', -5, {'Underdog'}) == (110, 'Underdog')
    assert best_us_price(g, 'sp', 'home', -5, {'FanDuel'}) == (None, None), 'a different number is not the tagged price'
    # ledger life
    L = {'v': 1, 'meta': {'born': 100}, 'rows': {}}
    snap(L, [g], 1000, us)
    assert list(L['rows']) == ['nba:1|sp'] and L['rows']['nba:1|sp']['price'] == -105
    snap(L, [game(splits={'sp': {'home': {'t': 52, 'm': 55}, 'away': {'t': 48, 'm': 45}}})], 1500, us)
    assert not L['rows'] and L['meta']['dropped'] == 1, 'a tag that went away before kickoff leaves no row'
    snap(L, [g], 1600, us)
    snap(L, [g], 1900, us)
    assert L['rows']['nba:1|sp']['firstTs'] == 1600 and L['rows']['nba:1|sp']['ts'] == 1900
    # kickoff freezes; a later read (even a changed tag) never rewrites the row
    freeze_and_grade(L, {}, 2100)
    assert L['rows']['nba:1|sp']['frozen']
    snap(L, [game(start=3000, splits={})], 2200, us)
    assert 'nba:1|sp' in L['rows'] and L['rows']['nba:1|sp']['side'] == 'home'
    # grading: home -5 wins by 6, loses by 4, pushes by 5
    for margin, want in ((6, 1), (4, -1), (5, 0)):
        L2 = {'v': 1, 'meta': {'born': 1}, 'rows': {k: dict(v, result=None, units=None) for k, v in L['rows'].items()}}
        freeze_and_grade(L2, {'nba:1': {'final': {'home': 100 + margin, 'away': 100}}}, 2100)
        r = L2['rows']['nba:1|sp']
        assert r['result'] == want, (margin, r)
        assert r['units'] == ({1: 0.952, -1: -1, 0: 0}[want]), r
    r = tally([{'result': 1, 'units': .9}, {'result': -1, 'units': -1}, {'result': 1, 'units': None}, {'result': None}])
    assert (r['w'], r['l'], r['pending'], r['unitsN'], r['units']) == (2, 1, 1, 2, -0.1), r
    # ml and total grading
    L3 = {'v': 1, 'meta': {'born': 1}, 'rows': {'x|ml': {'game': 'x', 'sport': 'nba', 'start': 1, 'm': 'ml', 'side': 'away', 'hline': None, 'line': None, 'price': None, 'frozen': True, 'result': None},
                                                  'x|tot': {'game': 'x', 'sport': 'nba', 'start': 1, 'm': 'tot', 'side': 'under', 'hline': None, 'line': 200.5, 'price': None, 'frozen': True, 'result': None}}}
    freeze_and_grade(L3, {'x': {'final': {'home': 90, 'away': 100}}}, 5)
    assert L3['rows']['x|ml']['result'] == 1 and L3['rows']['x|tot']['result'] == 1 and L3['rows']['x|ml']['units'] is None
    leg = legacy_from_picks({'a': {'sport': 'cfb', 'm': 'sp', 'kinds': ['line', 'money'], 'result': 1}, 'b': {'sport': 'cfb', 'm': 'sp', 'kinds': ['line'], 'result': 1, 'conflict': True},
                             'c': {'sport': 'nba', 'm': 'ml', 'kinds': ['behind', 'line', 'money'], 'result': -1, 'conflict': True}})
    assert leg['rows'] == 2 and leg['conflicted'] == 1 and leg['by_sport']['cfb']['sp']['w'] == 1
    print('selftest ok')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='sharp-out')
    ap.add_argument('--rules', default=os.path.join(ROOT, 'data', 'topreads_rules.json'))
    ap.add_argument('--now', type=int)
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    ledger, rec = run(a.dir, a.rules, a.now)
    o = rec['record']['all']['all']
    print('sharp tag record: %d rows, %d-%d-%d graded, %d pending, %d live now' % (rec['rows'], o['w'], o['l'], o['p'], o['pending'], len(rec['today'])))


if __name__ == '__main__':
    main()

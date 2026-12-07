#!/usr/bin/env python3
"""Reopen Sharp Money V2 game rows that were voided only because no final score was stored, once a final is stored.

scripts/track-v2-plays.mjs voids a game row (kind book or exch) 72h after tip when data/exchange_edge_results.json has no final for it, and a
void is never looked at again. Until Nov 12 2026 scripts/backfill_edge_results.py could not match ESPN's short NBA codes (SA, GS, NY, NO, UTAH),
so every NBA game with the Spurs, Warriors, Knicks, Pelicans or Jazz that the live feed missed went void instead of being graded.

This sets such a row back to open, stamped regraded {from: 'void', at}, and the track-v2-plays.mjs run right after it settles the row from the
stored final with its own arithmetic. A game row is only ever voided for a missing final, so a void game row with a final stored is always this
case. Prop rows are not touched. Run it after the results backfill and before track-v2-plays.mjs:

  python3 scripts/reopen_v2_game_voids.py --dir sharp-out [--results data/exchange_edge_results.json]
  python3 scripts/reopen_v2_game_voids.py --dir sharp-out --check     # exit 1 with the ids when a v2_plays.json game play has stayed void over 7 days (--check-all adds watch and passed)
"""
import argparse
import json
import os
import sys
import time

FILES = ('v2_plays.json', 'v2_watch.json', 'v2_passed.json')
STALE_DAYS = 7      # a game row that is still void this long after tip has a final nobody stored: the join or the source is broken


def reopen(ledger, results, now):
    n = 0
    for p in (ledger.get('plays') or {}).values():
        gk = (p.get('game') or {}).get('gk')
        if p.get('status') == 'void' and p.get('kind') in ('book', 'exch') and gk in results and not p.get('regraded'):
            p['status'] = 'open'
            p.pop('settledAt', None)
            p.pop('units', None)
            p['regraded'] = {'from': 'void', 'at': int(now)}
            n += 1
    return n


def stale_voids(ledger, results, now, days=STALE_DAYS):
    """Ids of V2 game rows (kind book or exch) still void more than `days` days after tip. A game row is only voided for a missing final, so
    each of these is a real result that was never stored (the NC State at Stanford moneyline of Oct 23 2026 sat void for that reason: ESPN's
    code for NC State football is NCSU, the feed's is NCST). Rows with a stored final are not listed: reopen() takes them."""
    out = []
    for pid, p in (ledger.get('plays') or {}).items():
        gk = (p.get('game') or {}).get('gk')
        if (p.get('status') == 'void' and p.get('kind') in ('book', 'exch') and gk not in results and (p.get('start') or now) < now - days * 86400):
            out.append(p.get('id') or pid)
    return sorted(out)


def check(dirpath, results, now, days=STALE_DAYS, files=FILES[:1]):
    """{file: [ids]} of stale voids in the play ledger (v2_plays.json, the bets), or in all three V2 ledgers with files=FILES. A ledger that does
    not parse is skipped here (reopen stops on it)."""
    out = {}
    for f in files:
        fp = os.path.join(dirpath, f)
        if not os.path.exists(fp):
            continue
        try:
            ids = stale_voids(json.load(open(fp)), results, now, days)
        except (OSError, ValueError, AttributeError):
            continue
        if ids:
            out[f] = ids
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--results', default=os.path.join(os.path.dirname(__file__), '..', 'data', 'exchange_edge_results.json'))
    ap.add_argument('--check', action='store_true', help='only fail (exit 1, ids on stderr) when a V2 game play in v2_plays.json has stayed void over 7 days')
    ap.add_argument('--check-all', action='store_true', help='--check over v2_watch.json and v2_passed.json too (107 old CBB and CFB rows fail it today)')
    a = ap.parse_args()
    try:
        results = json.load(open(a.results))
    except (OSError, ValueError):
        return 1 if (a.check or a.check_all) else 0      # no results file: nothing can be proved, and the guard must not pass silently
    now = time.time()
    if a.check or a.check_all:
        bad = check(a.dir, results, now, files=FILES if a.check_all else FILES[:1])
        for f, ids in bad.items():
            print(f'::error::{f}: {len(ids)} V2 game rows void for over {STALE_DAYS} days with no final stored: {", ".join(ids)}', file=sys.stderr)
        return 1 if bad else 0
    for f in FILES:
        fp = os.path.join(a.dir, f)
        if not os.path.exists(fp):
            continue
        L = json.load(open(fp))            # a ledger that does not parse stops here; it is never replaced
        n = reopen(L, results, now)
        if n:
            json.dump(L, open(fp, 'w'), separators=(',', ':'))
            print(f'{f}: {n} game rows voided for a missing final reopened; settled from the stored final this run')


if __name__ == '__main__':
    sys.exit(main() or 0)

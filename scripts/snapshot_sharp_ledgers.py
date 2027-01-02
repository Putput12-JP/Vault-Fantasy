#!/usr/bin/env python3
"""Daily append-only copy of the Sharp Money ledgers, so no single bad publish can erase the graded history.

The live ledgers are carried forward run to run and published to `sharp-data`, which is force-pushed as ONE commit. That is fine for the page, but
each ledger then has exactly one copy. This writes the ledgers into a checkout of the ordinary (never force-pushed) `sharp-history` branch, where
the git history is the append-only log.

Ledgers:
  prop_plays.json        every prop board call, first sight to settlement (keyed by id)
  picks_ledger.json      the graded bet-signal picks and the dropped sharp-only reads, taken from data.json (keyed game|market|side)
  ev_alert_history.json  every graded +EV alert (keyed by key)
  prop_close_tape.json   every book's last read before kickoff (keyed season|pid|market|date)
  v2_plays.json          every Sharp Money V2 play, written once at first sight and frozen (keyed by pick), then settled

Guard (nothing is written if any check fails, exit code 2, and the previous snapshot stays as it was):
  - an id in the previous snapshot must still exist, except tape entries older than the tape's own 150-day prune
  - a settled play/pick (won, lost, push, void, or result 1/-1/0) must not go back to open
  - a V2 play's first-sight record (`first`, `firstSeen`, `start`) must not change once written, except to exactly what the append-only NBA
    T-15 lock log (v2_nba_locks.jsonl on nba-data, passed as --lock-log) holds for that id: the lock rewrites `first` and `firstSeen` by design

usage: snapshot_sharp_ledgers.py --src DIR_WITH_SHARP_DATA_FILES --dest CHECKOUT_OF_sharp-history [--today YYYY-MM-DD]"""
import argparse, datetime as dt, json, os, sys

TAPE_PRUNE_DAYS = 150
FROZEN = ('first', 'firstSeen', 'start')      # what a V2 play looked like when it was first seen
V2 = ('v2_plays.json', 'v2_watch.json', 'v2_passed.json')
LEDGERS = ('prop_plays.json', 'picks_ledger.json', 'ev_alert_history.json', 'prop_close_tape.json') + V2
MAY_BE_EMPTY = V2     # a forward log starts with no rows; the four older ledgers are never empty


def load(path):
    with open(path) as f:
        return json.load(f)


def picks_ledger(data):
    return dict(ts=data.get('ts'), picks=data.get('picks') or [], sharpContext=data.get('sharpContext') or [])


def pick_id(p):
    return '|'.join(str(p.get(k)) for k in ('game', 'm', 'side', 'hline', 'line'))


def ids_of(name, doc):
    """{id: settled?} for one ledger."""
    if name == 'prop_plays.json' or name in V2:
        return {k: v.get('status') in ('won', 'lost', 'push', 'void') for k, v in (doc.get('plays') or {}).items()}
    if name == 'picks_ledger.json':
        out = {}
        for part in ('picks', 'sharpContext'):
            for p in doc.get(part) or []:
                out[part[0] + ':' + pick_id(p)] = p.get('result') in (1, -1, 0)
        return out
    if name == 'ev_alert_history.json':
        return {e.get('key') or e.get('id'): e.get('result') in (1, -1, 0) for e in doc.get('entries') or []}
    if name == 'prop_close_tape.json':
        return {k: bool(v.get('frozen')) for k, v in (doc.get('props') or {}).items()}
    raise ValueError(name)


def tape_old(key, today):
    """True if a tape key (season|pid|market|YYYY-MM-DD) is old enough that the tape's own prune may have dropped it."""
    try:
        d = dt.date.fromisoformat(key.rsplit('|', 1)[1])
    except (ValueError, IndexError):
        return False
    return (today - d).days > TAPE_PRUNE_DAYS


def first_moved(old, new):
    """True when a play's first-sight record changed. A `price.shop` label added to a row that had none is not a change: track-v2-plays.mjs
    tagNbaShop labels old NBA prop rows 'DraftKings only' (the price and book were never touched), and counting that as a rewrite blocked
    every snapshot from 2026-11-19. A shop that already existed and then changed is still a change."""
    if old == new:
        return False
    op, np_ = (old or {}).get('price'), (new or {}).get('price')
    if isinstance(op, dict) and isinstance(np_, dict) and 'shop' not in op and 'shop' in np_:
        return {**old, 'price': {**op, 'shop': np_['shop']}} != new
    return True


LOCKS = {}            # {id: row} from --lock-log; empty means no first-sight change is accepted


def load_locks(path):
    """{id: locked row}. The first line for an id is the lock (same rule as nba/scripts/lock_v2_plays.py load_lock_log)."""
    out = {}
    with open(path) as f:
        for line in f:
            if line.strip():
                e = json.loads(line)
                if e.get('id') and e.get('row'):
                    out.setdefault(e['id'], e['row'])
    return out


def locked(pid, row):
    """True when this row's first-sight record is exactly the one in the T-15 lock log."""
    lock = LOCKS.get(pid)
    return bool(lock) and all(lock.get(f) is not None and lock.get(f) == row.get(f) for f in ('first', 'firstSeen', 'start'))


def check(name, old, new, today):
    """Problems moving from the previous snapshot to this one (empty list = safe to write)."""
    a, b = ids_of(name, old), ids_of(name, new)
    bad = []
    # A V2 row folded into an earlier row for the same pick (track-v2-plays.mjs mergeDupPicks) is listed in `merged`; it is not lost if the row it
    # went into is still there.
    merged = (new.get('merged') or {}) if name in V2 else {}
    lost = [k for k in a if k not in b and not (name == 'prop_close_tape.json' and tape_old(k, today)) and not (merged.get(k) in b)]
    if lost:
        bad.append(f'{name}: {len(lost)} ids in the previous snapshot are missing now, e.g. {lost[:3]}')
    back = [k for k in a if a[k] and k in b and not b[k]]
    if back:
        bad.append(f'{name}: {len(back)} settled rows went back to open, e.g. {back[:3]}')
    if name in V2:
        old_p, new_p = old.get('plays') or {}, new.get('plays') or {}
        moved = [k for k in old_p if k in new_p and any(first_moved(old_p[k].get(f), new_p[k].get(f)) if f == 'first' else old_p[k].get(f) != new_p[k].get(f) for f in FROZEN)
                 and not (old_p[k].get('start') == new_p[k].get('start') and locked(k, new_p[k]))]
        if moved:
            bad.append(f'{name}: {len(moved)} plays changed their first-sight record, e.g. {moved[:3]}')
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True); ap.add_argument('--dest', required=True); ap.add_argument('--today')
    ap.add_argument('--lock-log', help='v2_nba_locks.jsonl from nba-data')
    a = ap.parse_args()
    if a.lock_log:
        LOCKS.update(load_locks(a.lock_log))
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(dt.timezone.utc).date()
    docs = {}
    for n in LEDGERS:
        src = os.path.join(a.src, 'data.json' if n == 'picks_ledger.json' else n)
        if not os.path.exists(src):
            print(f'::warning::{src} missing, snapshot of {n} skipped')
            continue
        d = load(src)
        docs[n] = picks_ledger(d) if n == 'picks_ledger.json' else d
        if not ids_of(n, docs[n]) and n not in MAY_BE_EMPTY:
            sys.exit(f'{n} is empty: refusing to snapshot an empty ledger')
    problems = []
    for n, new in docs.items():
        prev = os.path.join(a.dest, n)
        if os.path.exists(prev):
            problems += check(n, load(prev), new, today)
    if problems:
        print('::error::snapshot refused, the ledgers lost history:\n' + '\n'.join(problems))
        sys.exit(2)
    for n, d in docs.items():
        tmp = os.path.join(a.dest, n + '.tmp')
        with open(tmp, 'w') as f:
            json.dump(d, f, separators=(',', ':'))
        os.replace(tmp, os.path.join(a.dest, n))
    print('snapshot written: ' + ', '.join(f'{n} ({len(ids_of(n, d))})' for n, d in docs.items()))


if __name__ == '__main__':
    main()

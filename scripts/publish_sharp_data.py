#!/usr/bin/env python3
"""Publish sharp-out to the sharp-data branch with fetch, V2-ledger absorb, and --force-with-lease.

The workflow currently does `git init` + `git push -f` in place (update-sharp-money.yml Publish).
This script is the safer replacement: it fetches the tip, copies this run's files, restores any
T-15 lock that landed in the publish window (from the just-written ledgers and from the nba-data
lock log), then pushes with --force-with-lease, retrying once on a rejected lease.

  python3 scripts/publish_sharp_data.py --dir=sharp-out [--repo URL] [--lock-log PATH]

A workflow-scope token is still needed to change the YAML to call this. Until then, lock_v2_plays.py
re-asserts missing locks from v2_nba_locks.jsonl on the next NBA recorder poll.
"""
from __future__ import annotations

import argparse, json, os, subprocess, sys, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEDGERS = ('v2_plays.json', 'v2_watch.json', 'v2_passed.json')
# Files the current Publish step adds. Keep this list in the workflow patch too.
ADD = [
    'data.json', 'state.json', 'summary.json', 'alerts.json', 'accounts.json', 'props.json', 'reads.json',
    'novig_props.json', 'prop_plays.json', 'prop_close_tape.json', 'ev_alert_history.json',
    'v2_plays.json', 'v2_watch.json', 'v2_passed.json', 'topreads_ledger.json', 'topreads_record.json',
]


def run(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.stderr.write((r.stderr or r.stdout or '')[-800] + '\n')
        raise SystemExit(r.returncode or 1)
    return r


def absorb_plays(dest, src, lock_log=None):
    """Keep dest's first-sight and graded fields for any id dest already has; add missing dest ids;
    re-assert lock-log rows. Never resurrects dest.merged tombstones."""
    dpath, spath = os.path.join(dest, 'v2_plays.json'), os.path.join(src, 'v2_plays.json')
    if not os.path.isfile(spath):
        return
    ours = json.load(open(spath))
    tip = json.load(open(dpath)) if os.path.isfile(dpath) else {'v': 1, 'plays': {}}
    tomb = dict(ours.get('merged') or {})
    tomb.update(tip.get('merged') or {})
    plays = dict(ours.get('plays') or {})
    for i, row in (tip.get('plays') or {}).items():
        if tomb.get(i):
            continue
        if i not in plays:
            plays[i] = row
            continue
        have = plays[i]
        if row.get('first'):
            have['first'] = row['first']
        if row.get('firstSeen') is not None:
            have['firstSeen'] = row['firstSeen']
        if row.get('status') in ('won', 'lost', 'push', 'void'):
            for k in ('status', 'units', 'actual', 'close', 'clv', 'closeFrom', 'settledAt', 'voidWhy', 'regraded'):
                if k in row:
                    have[k] = row[k]
    if lock_log and os.path.isfile(lock_log):
        sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
        from lock_v2_plays import load_lock_log, reassert_ledger
        reassert_ledger(plays, load_lock_log(lock_log), tomb)
    ours['plays'] = plays
    if tomb:
        ours['merged'] = {**(ours.get('merged') or {}), **tomb}
    json.dump(ours, open(spath, 'w'), separators=(',', ':'))
    shutil.copy(spath, dpath)


def publish(src, repo, lock_log=None, retries=2):
    dest = tempfile.mkdtemp(prefix='sharp-data-pub-')
    try:
        r = run(['git', 'clone', '-q', '--depth=1', '--branch', 'sharp-data', repo, dest], check=False)
        if r.returncode != 0:
            raise SystemExit('could not clone sharp-data')
        run(['git', '-C', dest, 'config', 'user.name', 'vault-bot'])
        run(['git', '-C', dest, 'config', 'user.email', 'vault-bot@users.noreply.github.com'])
        absorb_plays(dest, src, lock_log)
        # Copy the rest of this run's tree onto the tip (ledgers already absorbed).
        for name in os.listdir(src):
            if name in ('.git',):
                continue
            s, d = os.path.join(src, name), os.path.join(dest, name)
            if os.path.isdir(s):
                if os.path.exists(d):
                    shutil.rmtree(d)
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
        add = [n for n in ADD if os.path.exists(os.path.join(dest, n))]
        if any(True for n in os.listdir(dest) if n.startswith('ev_alert_history.pending')):
            add += [n for n in os.listdir(dest) if n.startswith('ev_alert_history.pending')]
        if os.path.isdir(os.path.join(dest, 'g')):
            add.append('g')
        run(['git', '-C', dest, 'add', *add])
        if run(['git', '-C', dest, 'diff', '--cached', '--quiet'], check=False).returncode == 0:
            print('publish: unchanged')
            return 0
        from datetime import datetime, timezone
        msg = 'sharp money: %s [skip ci]' % datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        run(['git', '-C', dest, 'commit', '-q', '-m', msg])
        for i in range(retries):
            p = run(['git', '-C', dest, 'push', '-q', '--force-with-lease', 'origin', 'HEAD:sharp-data'], check=False)
            if p.returncode == 0:
                print('publish: pushed')
                return 0
            if i + 1 == retries:
                sys.stderr.write((p.stderr or p.stdout or '')[-500] + '\n')
                return p.returncode or 1
            run(['git', '-C', dest, 'fetch', '-q', '--depth=1', 'origin', 'sharp-data'])
            run(['git', '-C', dest, 'reset', '--hard', 'origin/sharp-data'])
            absorb_plays(dest, src, lock_log)
            for name in os.listdir(src):
                if name in ('.git',):
                    continue
                s, d = os.path.join(src, name), os.path.join(dest, name)
                if os.path.isdir(s):
                    continue  # already copied ledgers via absorb; skip wholesale overwrite of dest tip extras on retry? 
                if name in LEDGERS:
                    continue  # absorb already wrote dest ledgers
                if os.path.isfile(s):
                    shutil.copy2(s, d)
            run(['git', '-C', dest, 'add', *add])
            if run(['git', '-C', dest, 'diff', '--cached', '--quiet'], check=False).returncode != 0:
                run(['git', '-C', dest, 'commit', '-q', '-m', msg])
        return 1
    finally:
        shutil.rmtree(dest, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='sharp-out')
    ap.add_argument('--repo', default='')
    ap.add_argument('--lock-log', default='')
    args = ap.parse_args()
    src = os.path.abspath(args.dir)
    repo = args.repo or os.environ.get('SHARP_DATA_REPO') or ''
    if not repo:
        r = subprocess.run(['git', '-C', ROOT, 'remote', 'get-url', 'origin'], capture_output=True, text=True)
        repo = (r.stdout or '').strip()
    lock = args.lock_log or os.environ.get('V2_LOCK_LOG') or ''
    sys.exit(publish(src, repo, lock or None))


if __name__ == '__main__':
    main()

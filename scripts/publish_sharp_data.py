#!/usr/bin/env python3
"""Publish sharp-out to the sharp-data branch with fetch, V2-ledger absorb, and --force-with-lease.

The workflow currently does `git init` + `git push -f` in place (update-sharp-money.yml Publish).
This script is the safer replacement: it fetches the tip, copies this run's files, restores any
T-15 lock that landed in the publish window (from the just-written ledgers and from the nba-data
lock log), stamps the nightly caps, then pushes with --force-with-lease, retrying with a fresh
copy and re-absorb on a rejected lease.

  python3 scripts/publish_sharp_data.py --dir=sharp-out [--repo URL] [--lock-log PATH]

This script never mutates the source tree (--dir). A workflow-scope token is still needed to
change the YAML to call this.
"""
from __future__ import annotations

import argparse, json, os, re, subprocess, sys, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEDGERS = ('v2_plays.json', 'v2_watch.json', 'v2_passed.json')
# Files the current Publish step adds. Keep this list in the workflow patch too.
ADD = [
    'data.json', 'state.json', 'summary.json', 'alerts.json', 'accounts.json', 'props.json', 'reads.json',
    'novig_props.json', 'prop_plays.json', 'prop_close_tape.json', 'ev_alert_history.json',
    'v2_plays.json', 'v2_watch.json', 'v2_passed.json', 'topreads_ledger.json', 'topreads_record.json',
    'sharp_tag_ledger.json', 'sharp_tag_record.json',
]


class PublishError(Exception):
    """A publish failure with a short reason. main() prints it as a GitHub ::error:: annotation and exits non-zero."""


def _scrub(text):
    """Drop credentials from a git URL (https://user:token@host) before the text reaches the log."""
    return re.sub(r'(https?://)[^/@\s]+@', r'\1***@', text or '')


def run(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        tail = _scrub((r.stderr or r.stdout or '')[-300:]).strip().replace('\n', ' ')
        raise PublishError('git %s failed (exit %s): %s' % (cmd[3] if len(cmd) > 3 and cmd[1] == '-C' else cmd[1], r.returncode, tail))
    return r


def stamp_caps(path, workspace=None):
    """Stamp capOut / rebCapOut on dest's v2_plays.json. Never touches src."""
    if not path or not os.path.isfile(path):
        return
    ws = workspace or ROOT
    script = os.path.join(ws, 'scripts', 'track-v2-plays.mjs')
    if not os.path.isfile(script):
        return
    node = shutil.which('node') or 'node'
    r = subprocess.run([node, script, '--stamp-caps=' + path], cwd=ws, capture_output=True, text=True)
    if r.returncode != 0:
        raise PublishError('stamp-caps failed (exit %s): %s' % (r.returncode, _scrub((r.stderr or r.stdout or '')[-300:]).strip().replace('\n', ' ')))


def _union_rows(ours, tip):
    """Plays/tombstones after merging the tip into this run's ledger: dest's first-sight and graded fields win for ids dest has,
    ids only dest has are added, tombstoned ids stay gone."""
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
            for k in ('status', 'units', 'actual', 'close', 'clv', 'closeFrom', 'settledAt', 'voidWhy', 'regraded', 'actualSrc', 'statWeek'):
                if k in row:
                    have[k] = row[k]
    return plays, tomb


def absorb_ledger(dest, src, name, lock_log=None):
    """Merge the tip's copy of one V2 ledger (dest/name) into this run's copy (src/name) and write dest/name only. Never mutates src.
    Used for v2_watch.json and v2_passed.json (the NBA lock job writes them between polls) and, with a lock log, v2_plays.json."""
    dpath, spath = os.path.join(dest, name), os.path.join(src, name)
    if not os.path.isfile(spath) and not os.path.isfile(dpath):
        return None
    ours = json.load(open(spath)) if os.path.isfile(spath) else {'v': 1, 'plays': {}}
    tip = json.load(open(dpath)) if os.path.isfile(dpath) else {'v': 1, 'plays': {}}
    plays, tomb = _union_rows(ours, tip)
    if lock_log:
        if not os.path.isfile(lock_log):
            raise PublishError('lock log not found: ' + lock_log)
        sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
        from lock_v2_plays import load_lock_log, reassert_ledger
        reassert_ledger(plays, load_lock_log(lock_log), tomb)
    merged = dict(ours)
    merged['plays'] = plays
    if tomb:
        merged['merged'] = {**(ours.get('merged') or {}), **tomb}
    os.makedirs(dest, exist_ok=True)
    with open(dpath, 'w') as f:
        json.dump(merged, f, separators=(',', ':'))
    return dpath


def absorb_plays(dest, src, lock_log=None, stamp_workspace=None):
    """Keep dest's first-sight and graded fields for any id dest already has; add missing dest ids;
    re-assert lock-log rows. Write ONLY dest/v2_plays.json. Never mutates src. Then stamp caps."""
    dpath = absorb_ledger(dest, src, 'v2_plays.json', lock_log)
    if dpath:
        stamp_caps(dpath, stamp_workspace or ROOT)


def _copy_tree(src, dest, skip=()):
    for name in os.listdir(src):
        if name in ('.git',) or name in skip:
            continue
        s, d = os.path.join(src, name), os.path.join(dest, name)
        if os.path.isdir(s):
            if os.path.exists(d):
                shutil.rmtree(d)
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)


def _stage(dest, src):
    add = [n for n in ADD if os.path.exists(os.path.join(dest, n))]
    if any(True for n in os.listdir(dest) if n.startswith('ev_alert_history.pending')):
        add += [n for n in os.listdir(dest) if n.startswith('ev_alert_history.pending')]
    if os.path.isdir(os.path.join(dest, 'g')):
        add.append('g')
    return add


def prepare_dest(dest, src, lock_log=None):
    """dest must already be the sharp-data tip. Copy this run's non-ledger files, then absorb ledgers into dest only."""
    _copy_tree(src, dest, skip=LEDGERS)
    absorb_plays(dest, src, lock_log)
    # watch/passed get the same id-union as plays (NBA lock job writes them to sharp-data between polls); no lock-log reassert or cap stamp.
    for name in LEDGERS:
        if name != 'v2_plays.json':
            absorb_ledger(dest, src, name)


def publish(src, repo, lock_log=None, retries=2):
    dest = tempfile.mkdtemp(prefix='sharp-data-pub-')
    try:
        r = run(['git', 'clone', '-q', '--depth=1', '--branch', 'sharp-data', repo, dest], check=False)
        if r.returncode != 0:
            raise PublishError('could not clone sharp-data: ' + _scrub((r.stderr or r.stdout or '')[-300:]).strip().replace('\n', ' '))
        run(['git', '-C', dest, 'config', 'user.name', 'vault-bot'])
        run(['git', '-C', dest, 'config', 'user.email', 'vault-bot@users.noreply.github.com'])
        prepare_dest(dest, src, lock_log)
        add = _stage(dest, src)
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
                sha = run(['git', '-C', dest, 'rev-parse', '--short', 'HEAD']).stdout.strip()
                print('publish: pushed ' + sha)
                return 0
            if i + 1 == retries:
                raise PublishError('push rejected after %d tries: %s' % (retries, _scrub((p.stderr or p.stdout or '')[-300:]).strip().replace('\n', ' ')))
            run(['git', '-C', dest, 'fetch', '-q', '--depth=1', 'origin', 'sharp-data'])
            run(['git', '-C', dest, 'reset', '--hard', 'origin/sharp-data'])
            # Recopy this run's files and re-absorb the new tip + lock log. Never mutate src.
            prepare_dest(dest, src, lock_log)
            add = _stage(dest, src)
            run(['git', '-C', dest, 'add', *add])
            if run(['git', '-C', dest, 'diff', '--cached', '--quiet'], check=False).returncode != 0:
                run(['git', '-C', dest, 'commit', '-q', '-m', msg])
        raise PublishError('push did not complete')
    finally:
        shutil.rmtree(dest, ignore_errors=True)


def fail(reason):
    """One annotation line the Actions UI shows on the run, then a non-zero exit."""
    print('::error::sharp-data publish failed: ' + str(reason).replace('\r', ' ').replace('\n', ' '), flush=True)
    return 1


def main():
    try:
        return _main()
    except PublishError as e:
        return fail(e)
    except SystemExit as e:
        if e.code in (0, None):
            return 0
        return fail(e.code if isinstance(e.code, str) else 'exited with code %s' % e.code)
    except BaseException as e:   # anything unexpected must still turn the run red with a reason
        return fail('unexpected %s: %s' % (type(e).__name__, _scrub(str(e))[:300]))


def _main():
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
    return publish(src, repo, lock or None)


if __name__ == '__main__':
    sys.exit(main())

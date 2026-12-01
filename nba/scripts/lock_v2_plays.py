"""Short Sharp Money V2 NBA lock. Called from snapshot.py after each poll, with no workflow edit.

When any NBA tip is inside WINDOW_MIN minutes, pull the live ledgers from sharp-data, run
scripts/track-v2-plays.mjs against this poll's board, and if the ledgers changed, force-push
them back onto sharp-data (other sharp-data files are kept). A failure here never stops the
recorder. The long Sharp Money job re-fetches the ledger before it writes, so it does not
overwrite a lock that landed during its poll.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

WINDOW_MIN = 25
LEDGERS = ('v2_plays.json', 'v2_watch.json', 'v2_passed.json')
NEEDED = (
    'scripts/track-v2-plays.mjs',
    'scripts/track-prop-plays.mjs',
    'sharp-money/v2/gates.js',
)


def tips_soon(board, now, window_s=WINDOW_MIN * 60):
    """True if any game tips in (now, now+window] or is inside its T-15 lock window."""
    if not board:
        return False
    for g in board.get('games') or []:
        tip = g.get('tip')
        if not tip:
            continue
        if now < tip <= now + window_s:
            return True
    return False


def _run(cmd, cwd=None, check=False, quiet=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or '')[-500] or ' '.join(cmd))
    return r


def _ensure_files(ws):
    missing = [f for f in NEEDED if not os.path.isfile(os.path.join(ws, f))]
    if not missing:
        return
    _run(['git', '-C', ws, 'sparse-checkout', 'add', *missing] , quiet=True)
    if any(not os.path.isfile(os.path.join(ws, f)) for f in missing):
        _run(['git', '-C', ws, 'checkout', '-f', 'HEAD', '--', *missing])


def _show(git_cwd, ref, path, dest):
    r = _run(['git', 'show', f'{ref}:{path}'], cwd=git_cwd)
    if r.returncode != 0 or not r.stdout:
        return False
    os.makedirs(os.path.dirname(dest) or '.', exist_ok=True)
    with open(dest, 'w') as f:
        f.write(r.stdout)
    return True


def run(board_path, now, workspace, repo='origin'):
    if not os.path.isfile(board_path):
        return 'no-board'
    board = json.load(open(board_path))
    if not tips_soon(board, now):
        return 'quiet'
    _ensure_files(workspace)
    tmp = tempfile.mkdtemp(prefix='v2lock-')
    try:
        shutil.copy(board_path, os.path.join(tmp, 'nba_board.json'))
        _run(['git', '-C', workspace, 'fetch', '-q', '--depth=1', repo, 'sharp-data'])
        for f in ('data.json',) + LEDGERS:
            _show(workspace, f'{repo}/sharp-data', f, os.path.join(tmp, f))
        if not os.path.isfile(os.path.join(tmp, 'data.json')):
            # game-line cands need a data.json; an empty slate still lets props lock
            json.dump({'games': []}, open(os.path.join(tmp, 'data.json'), 'w'))
        data_dir = os.path.join(tmp, 'data')
        os.makedirs(data_dir, exist_ok=True)
        if not _show(workspace, 'HEAD', 'data/exchange_edge_live.json', os.path.join(data_dir, 'exchange_edge_live.json')):
            json.dump({'rows': []}, open(os.path.join(data_dir, 'exchange_edge_live.json'), 'w'))
        before = {}
        for f in LEDGERS:
            p = os.path.join(tmp, f)
            before[f] = open(p).read() if os.path.isfile(p) else ''
        node = shutil.which('node') or 'node'
        for tier in ('play', 'watch', 'pass'):
            extra = ['--tier=' + tier] if tier != 'play' else []
            r = _run([node, os.path.join(workspace, 'scripts/track-v2-plays.mjs'),
                      '--dir=' + tmp, '--data=' + data_dir, '--now=' + str(int(now)), '--no-refetch=1', *extra],
                     cwd=workspace)
            if r.returncode != 0:
                print('v2 lock track failed', tier, (r.stderr or r.stdout or '')[-400], flush=True)
                return 'track-fail'
            if r.stdout:
                print('v2 lock', tier, r.stdout.strip(), flush=True)
        changed = [f for f in LEDGERS if (open(os.path.join(tmp, f)).read() if os.path.isfile(os.path.join(tmp, f)) else '') != before[f]]
        if not changed:
            return 'unchanged'
        return _publish(workspace, repo, tmp, changed)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _publish(workspace, repo, tmp, changed):
    """Copy updated ledgers onto a fresh sharp-data checkout and push. If the long Sharp Money
    job force-pushed in the meantime, retry once from the latest tip, then force-with-lease."""
    url = (_run(['git', '-C', workspace, 'remote', 'get-url', repo]).stdout or '').strip() or repo
    dest = tempfile.mkdtemp(prefix='v2lock-sd-')
    try:
        r = _run(['git', 'clone', '-q', '--depth=1', '--branch', 'sharp-data', url, dest])
        if r.returncode != 0:
            r2 = _run(['git', '-C', workspace, 'worktree', 'add', '--detach', dest, f'{repo}/sharp-data'])
            if r2.returncode != 0:
                print('v2 lock checkout failed', (r.stderr or r2.stderr or '')[-300], flush=True)
                return 'push-fail'
        def commit_ledgers():
            for f in changed:
                shutil.copy(os.path.join(tmp, f), os.path.join(dest, f))
            _run(['git', '-C', dest, 'config', 'user.name', 'vault-bot'])
            _run(['git', '-C', dest, 'config', 'user.email', 'vault-bot@users.noreply.github.com'])
            _run(['git', '-C', dest, 'add', *changed])
            if _run(['git', '-C', dest, 'diff', '--cached', '--quiet']).returncode == 0:
                return False
            _run(['git', '-C', dest, 'commit', '-q', '-m', 'sharp money: NBA T-15 lock [skip ci]'], check=True)
            return True
        if not commit_ledgers():
            return 'unchanged'
        p = _run(['git', '-C', dest, 'push', '-q', 'origin', 'HEAD:sharp-data'])
        if p.returncode != 0:
            _run(['git', '-C', dest, 'fetch', '-q', '--depth=1', 'origin', 'sharp-data'])
            _run(['git', '-C', dest, 'reset', '--hard', 'origin/sharp-data'])
            if not commit_ledgers():
                return 'unchanged'
            p2 = _run(['git', '-C', dest, 'push', '-q', '--force-with-lease', 'origin', 'HEAD:sharp-data'])
            if p2.returncode != 0:
                print('v2 lock push failed', (p2.stderr or p.stderr or '')[-300], flush=True)
                return 'push-fail'
        return 'published'
    finally:
        shutil.rmtree(dest, ignore_errors=True)
        _run(['git', '-C', workspace, 'worktree', 'prune'])


if __name__ == '__main__':
    # usage: python3 nba/scripts/lock_v2_plays.py --board=... --now=UNIX --workspace=...
    args = {a.split('=', 1)[0].lstrip('-'): (a.split('=', 1)[1] if '=' in a else True) for a in sys.argv[1:]}
    board = args.get('board') or os.environ.get('BOARD')
    ws = os.path.abspath(args.get('workspace') or os.path.join(os.path.dirname(__file__), '..', '..'))
    now = int(args.get('now') or __import__('time').time())
    print(run(board, now, ws))

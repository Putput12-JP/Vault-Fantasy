"""Short Sharp Money V2 NBA lock. Called from snapshot.py after each poll, with no workflow edit.

When any NBA tip is inside WINDOW_MIN minutes, pull the live ledgers from sharp-data, run
scripts/track-v2-plays.mjs against this poll's board, and if the ledgers changed, push them
back onto sharp-data with fetch + absorb + --force-with-lease (retry). A failure here never
stops the recorder.

Every newly locked play is also appended to v2_nba_locks.jsonl on nba-data, a branch the
long Sharp Money job never force-pushes. Each later poll, and every track-v2-plays run,
re-asserts any lock-log row missing or repriced on sharp-data, so a lock overwritten by
the long job's git push -f is restored on the next poll, still before tip or grade.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

WINDOW_MIN = 25
REASSERT_AFTER = 40 * 3600         # keep restoring through settle (starts at tip+3h, voids at tip+36h)
LOCK_LOG = 'v2_nba_locks.jsonl'
LEDGERS = ('v2_plays.json', 'v2_watch.json', 'v2_passed.json')
NEEDED = (
    'scripts/track-v2-plays.mjs',
    'scripts/track-prop-plays.mjs',
    'scripts/build-props-board.mjs',     # imported by track-prop-plays.mjs; missing on the runner, node died with ERR_MODULE_NOT_FOUND
    'scripts/publish_sharp_data.py',     # imported by _absorb_tip; missing on the runner, the absorb was skipped and v2_plays.json never copied
    'sharp-money/v2/gates.js',
)
# The Novig bot's dry run at the lock (scripts/novig_bot/at_lock.py). Missing files only turn that dry run off, never the lock.
NOVIG_NEEDED = tuple('scripts/novig_bot/%s.py' % m for m in ('__init__', 'account', 'at_lock', 'config', 'engine', 'exec_live', 'ledger', 'markets', 'pool', 'safe_error', 'settings')) + \
    tuple('scripts/polymarket_bot/%s' % m for m in ('__init__.py', 'engine.py', 'feed.py', 'http.py', 'ledger.py', 'match.py', 'play_set.py',
                                                     'preset7.py', 'pricing.py', 'config.py', 'official_set.mjs')) + \
    ('novig-bot/config.json', 'scripts/novig_client.py')   # the signed reads and live orders import it; missing, the live pass crashed (Dec 21)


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


def load_lock_log(path):
    """First line for an id is the lock. Returns {id: entry}."""
    out = {}
    if not path or not os.path.isfile(path):
        return out
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get('id') and e.get('row') and e['id'] not in out:
                out[e['id']] = e
    return out


def lock_log_fallback_path():
    tmp = os.environ.get('V2_LOCK_LOG_FALLBACK') or os.path.join(os.environ.get('RUNNER_TEMP') or tempfile.gettempdir(), LOCK_LOG)
    return tmp


def load_lock_logs(*paths):
    """Merge lock logs; earlier paths and earlier lines win."""
    out = {}
    for path in paths:
        for i, e in load_lock_log(path).items():
            if i not in out:
                out[i] = e
    return out


def save_lock_log_fallback(path):
    """Copy the log to a local durable path so a failed nba-data push does not lose it."""
    if not path or not os.path.isfile(path):
        return None
    dest = lock_log_fallback_path()
    os.makedirs(os.path.dirname(dest) or '.', exist_ok=True)
    shutil.copy2(path, dest)
    return dest


def official_new_rows(after, before_ids):
    """Rows this lock run added that still occupy a cap slot (not stamped out)."""
    rows = []
    for i, row in (after.get('plays') or {}).items():
        if i in before_ids:
            continue
        if row.get('sport') != 'nba':
            continue
        if row.get('capOut') or row.get('rebCapOut') or row.get('m6CapOut') or row.get('p7CapOut'):
            continue
        rows.append(row)
    return rows


def append_lock_log(path, now, rows, tier='play'):
    """Append newly locked rows. An id already in the log is not written again.
    Caps must already have been stamped so a night never logs past the m6-edge cap (5 a night; 10 and 2 per game from Dec 19 2026) or the 7 Presets cap (Rule C and nba-reb-a were retired forward-only 2026-12-19: gates.js GATES.NBA_RULEC_RETIRED_SINCE, so no new row of either is logged)."""
    if not path or not rows:
        return 0
    have = load_lock_logs(path, lock_log_fallback_path())
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    n = 0
    with open(path, 'a') as f:
        for row in rows:
            i = row.get('id')
            if not i or i in have:
                continue
            if row.get('capOut') or row.get('rebCapOut') or row.get('m6CapOut') or row.get('p7CapOut'):
                continue
            f.write(json.dumps({'t': int(now), 'id': i, 'tier': tier, 'row': row}, separators=(',', ':')) + '\n')
            have[i] = True
            n += 1
        f.flush()
        os.fsync(f.fileno())
    if n:
        save_lock_log_fallback(path)
    return n


SAME_GAME = 6 * 3600


def _pick_of(row):
    p = (row or {}).get('prop') or {}
    if p.get('pid') is not None:
        return '|'.join([str(p.get('pid')), str(p.get('mkt')), str(p.get('line')), str(p.get('side'))])
    g = (row or {}).get('game') or {}
    if g.get('gk') is not None or g.get('m') is not None:
        return '|'.join(['g', str(g.get('gk')), str(g.get('m')), str(g.get('side')), str(g.get('hline')), str(g.get('line'))])
    return None


def _same_game(plays, row):
    pk = _pick_of(row)
    if not pk:
        return None
    start = row.get('start') or 0
    for r in (plays or {}).values():
        if _pick_of(r) == pk and abs((r.get('start') or 0) - start) <= SAME_GAME:
            return r
    return None


def locks_pending(entries, now):
    return any((e.get('row') or {}).get('start', 0) > now - REASSERT_AFTER for e in (entries or {}).values())


def reassert_ledger(plays, entries, merged=None):
    """Copy any lock-log row that is missing or whose first-sight price drifted. Never resurrects merge tombstones
    or adds a same-pick twin. Returns how many rows were restored or repaired."""
    tomb = merged if merged is not None else {}
    n = 0
    for i, e in (entries or {}).items():
        if tomb.get(i):
            continue
        row = e.get('row')
        if not row:
            continue
        have = plays.get(i)
        if not have:
            hit = _same_game(plays, row)
            if hit:
                tomb[i] = hit.get('id') or hit.get('id')
                continue
            plays[i] = json.loads(json.dumps(row))
            n += 1
            continue
        want = ((row.get('first') or {}).get('price') or {}).get('p')
        got = ((have.get('first') or {}).get('price') or {}).get('p')
        if row.get('first') and (got != want or have.get('first') != row.get('first')):
            have['first'] = json.loads(json.dumps(row['first']))
            n += 1
        if row.get('firstSeen') is not None and have.get('firstSeen') != row.get('firstSeen'):
            have['firstSeen'] = row['firstSeen']
            n += 1
    return n


def _run(cmd, cwd=None, check=False, quiet=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or '')[-500:] or ' '.join(cmd))
    return r


def _ensure_files(ws):
    missing = [f for f in NEEDED + NOVIG_NEEDED if not os.path.isfile(os.path.join(ws, f))]
    if not missing:
        return
    _run(['git', '-C', ws, 'sparse-checkout', 'add', *missing], quiet=True)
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


def _ledger(path):
    if not os.path.isfile(path):
        return {'v': 1, 'plays': {}}
    return json.load(open(path))


def run(board_path, now, workspace, repo='origin', data_root=None):
    if not os.path.isfile(board_path):
        return 'no-board'
    board = json.load(open(board_path))
    log_path = os.path.join(data_root, LOCK_LOG) if data_root else None
    entries = load_lock_logs(log_path, lock_log_fallback_path()) if (log_path or True) else {}
    soon = tips_soon(board, now)
    pending = locks_pending(entries, now)
    if not soon and not pending:
        return 'quiet'
    _ensure_files(workspace)
    statuses = []
    if soon:
        statuses.append(_lock_now(board_path, now, workspace, repo, log_path))
    if pending or (log_path and os.path.isfile(log_path)):
        statuses.append(_reassert_published(workspace, repo, log_path, now))
    # Prefer a concrete outcome over 'quiet'
    for s in ('published', 'reasserted', 'track-fail', 'push-fail', 'absorb-fail', 'unchanged'):
        if s in statuses:
            return s
    return statuses[-1] if statuses else 'quiet'


def _lock_now(board_path, now, workspace, repo, log_path):
    tmp = tempfile.mkdtemp(prefix='v2lock-')
    try:
        shutil.copy(board_path, os.path.join(tmp, 'nba_board.json'))
        _run(['git', '-C', workspace, 'fetch', '-q', '--depth=1', repo, 'sharp-data'])
        for f in ('data.json',) + LEDGERS:
            _show(workspace, f'{repo}/sharp-data', f, os.path.join(tmp, f))
        if not os.path.isfile(os.path.join(tmp, 'data.json')):
            json.dump({'games': []}, open(os.path.join(tmp, 'data.json'), 'w'))
        data_dir = os.path.join(tmp, 'data')
        os.makedirs(data_dir, exist_ok=True)
        if not _show(workspace, 'HEAD', 'data/exchange_edge_live.json', os.path.join(data_dir, 'exchange_edge_live.json')):
            json.dump({'rows': []}, open(os.path.join(data_dir, 'exchange_edge_live.json'), 'w'))
        before = {}
        before_ids = set()
        for f in LEDGERS:
            p = os.path.join(tmp, f)
            before[f] = open(p).read() if os.path.isfile(p) else ''
            if f == 'v2_plays.json' and before[f]:
                try:
                    before_ids = set(json.loads(before[f]).get('plays') or {})
                except json.JSONDecodeError:
                    before_ids = set()
        try:                                             # qualifiers whose Passed row was overwritten: put back, so the tracker below grades them
            if log_path:
                if workspace not in sys.path:
                    sys.path.insert(0, workspace)
                from scripts.novig_bot import pool
                n = pool.restore(os.path.join(os.path.dirname(log_path), pool.FILE), tmp, now)
                if n:
                    print('v2 lock restored passed rows', n, flush=True)
        except Exception as e:
            print('v2 lock restore skipped', type(e).__name__, str(e)[:200], flush=True)
        node = shutil.which('node') or 'node'
        # Combine the nba-data log and any local fallback so capNba sees already-locked slots.
        picks = _novig_picks(tmp, data_dir, now, log_path, workspace, node)
        lock_arg = []
        combined = None
        if log_path or os.path.isfile(lock_log_fallback_path()):
            combined = os.path.join(tmp, LOCK_LOG)
            have = load_lock_logs(log_path, lock_log_fallback_path())
            with open(combined, 'w') as f:
                for e in have.values():
                    f.write(json.dumps(e, separators=(',', ':')) + '\n')
            lock_arg = ['--lock-log=' + combined]
        for tier in ('play', 'watch', 'pass'):
            extra = ['--tier=' + tier] if tier != 'play' else (['--novig-picks=' + picks] if picks else [])
            r = _run([node, os.path.join(workspace, 'scripts/track-v2-plays.mjs'),
                      '--dir=' + tmp, '--data=' + data_dir, '--now=' + str(int(now)), '--no-refetch=1', *lock_arg, *extra],
                     cwd=workspace)
            if r.returncode != 0:
                print('v2 lock track failed', tier, (r.stderr or r.stdout or '')[-400:], flush=True)
                return 'track-fail'
            if r.stdout:
                print('v2 lock', tier, r.stdout.strip(), flush=True)
        # Stamp is already applied by track-v2; only append official (not cap-trimmed) new NBA rows.
        after = _ledger(os.path.join(tmp, 'v2_plays.json'))
        new_rows = official_new_rows(after, before_ids)
        if log_path and new_rows:
            n = append_lock_log(log_path, now, new_rows, 'play')
            if n:
                print('v2 lock log', n, flush=True)
        nv = _novig_dry_start(os.path.join(tmp, 'v2_plays.json'), now, log_path, workspace)   # prices the Plays now, beside the publish
        try:
            changed = [f for f in LEDGERS if (open(os.path.join(tmp, f)).read() if os.path.isfile(os.path.join(tmp, f)) else '') != before[f]]
            if not changed:
                return 'unchanged'
            return _publish(workspace, repo, tmp, changed, log_path=log_path)
        finally:
            _novig_dry_finish(nv)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _novig_picks(tmp, data_dir, now, log_path, workspace, node):
    """The night's Plays rule from Dec 22 2026: list every M6 Edge and 7 Presets qualifier in its lock window, price them on Novig (public books, no key), and
    write the picks, best price first, for the tracker to log. Returns the picks file, or None. A failure means no new play this poll, never a stopped lock."""
    if not log_path or os.environ.get('NOVIG_DRY_AT_LOCK', '1') == '0':
        return None
    try:
        pool = os.path.join(tmp, 'novig_pool.json')
        r = _run([node, os.path.join(workspace, 'scripts/track-v2-plays.mjs'), '--dir=' + tmp, '--data=' + data_dir, '--now=' + str(int(now)), '--novig-pool=' + pool], cwd=workspace)
        if r.returncode != 0:
            print('::warning title=Novig picks::could not list the qualifiers: ' + (r.stderr or r.stdout or '')[-300:].replace('\n', ' '), flush=True)
        if workspace not in sys.path:
            sys.path.insert(0, workspace)
        from scripts.novig_bot import at_lock
        return at_lock.pick(os.path.join(tmp, 'v2_plays.json'), now, os.path.dirname(log_path), workspace, os.path.join(tmp, 'novig_picks.json'))
    except Exception as e:
        print('::warning title=Novig picks::no picks this poll: %s %s' % (type(e).__name__, str(e)[:200]), flush=True)
        return None


def _novig_dry_start(plays_path, now, log_path, workspace):
    """Start the Novig bot's DRY RUN on this poll's Plays ledger (scripts/novig_bot/at_lock.py): it prices every open Play, the new locks
    included, against Novig's public books seconds after the lock, and logs what it would have bought to novig/bot_dry_ledger.json on
    nba-data. No key, no order. Off with NOVIG_DRY_AT_LOCK=0. Anything wrong here prints a line and returns None: the lock goes on."""
    if not log_path or os.environ.get('NOVIG_DRY_AT_LOCK', '1') == '0':
        return None
    try:
        if workspace not in sys.path:
            sys.path.insert(0, workspace)
        from scripts.novig_bot import at_lock
        return at_lock.start(plays_path, now, os.path.dirname(log_path), workspace)
    except BaseException as e:
        print('novig dry skipped', type(e).__name__, str(e)[:200], flush=True)
        return None


def _novig_dry_finish(th):
    try:
        if th is not None:
            from scripts.novig_bot import at_lock
            at_lock.finish(th)
    except BaseException as e:
        print('novig dry skipped', type(e).__name__, str(e)[:200], flush=True)


def _reassert_published(workspace, repo, log_path, now):
    entries = load_lock_logs(log_path, lock_log_fallback_path())
    if not locks_pending(entries, now):
        return 'unchanged'
    tmp = tempfile.mkdtemp(prefix='v2lock-ra-')
    try:
        _run(['git', '-C', workspace, 'fetch', '-q', '--depth=1', repo, 'sharp-data'])
        if not _show(workspace, f'{repo}/sharp-data', 'v2_plays.json', os.path.join(tmp, 'v2_plays.json')):
            return 'unchanged'
        L = _ledger(os.path.join(tmp, 'v2_plays.json'))
        n = reassert_ledger(L.setdefault('plays', {}), entries, L.setdefault('merged', {}))
        if not n:
            return 'unchanged'
        json.dump(L, open(os.path.join(tmp, 'v2_plays.json'), 'w'), separators=(',', ':'))
        _stamp_caps(os.path.join(tmp, 'v2_plays.json'), workspace)
        rec = _publish(workspace, repo, tmp, ['v2_plays.json'], log_path=log_path)
        return 'reasserted' if rec == 'published' else rec
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _stamp_caps(path, workspace):
    if not os.path.isfile(path):
        return
    node = shutil.which('node') or 'node'
    script = os.path.join(workspace, 'scripts/track-v2-plays.mjs')
    if not os.path.isfile(script):
        return
    r = _run([node, script, '--stamp-caps=' + path], cwd=workspace)
    if r.returncode != 0:
        print('v2 lock stamp failed', (r.stderr or r.stdout or '')[-300:], flush=True)


def _absorb_tip(dest, src, log_path, workspace):
    """Merge dest (the sharp-data tip) into a write of src's ledger at dest. Never mutates src.

    Returns None on success, or an error string on failure. A missing lock log is not an error:
    the path is passed to absorb_plays only when the file exists, so a first-night run (no
    v2_nba_locks.jsonl on nba-data yet) cannot SystemExit out of the recorder.
    """
    try:
        sys.path.insert(0, os.path.join(workspace, 'scripts'))
        from publish_sharp_data import absorb_plays
        log = log_path if log_path and os.path.isfile(log_path) else None
        absorb_plays(dest, src, log, stamp_workspace=workspace)
        return None
    except (Exception, SystemExit) as e:
        print('v2 lock absorb skipped', type(e).__name__, str(e)[:200], flush=True)
        return type(e).__name__ + ': ' + str(e)[:200]


def _auth_config(workspace):
    """The push credentials actions/checkout stored for the workspace (http.<url>.extraheader), as (key, value) pairs. A fresh clone does not
    inherit them, so every lock push from the temp clone failed with 'could not read Username' (seen nightly from Dec 10 2026 or earlier).
    `git config` follows includes, so this also finds credentials kept in an included file. Values are never printed."""
    r = _run(['git', '-C', workspace, 'config', '--includes', '--get-regexp', r'^http\..*\.extraheader$'])
    out = []
    for line in (r.stdout or '').splitlines():
        k, _, v = line.partition(' ')
        if k and v:
            out.append((k, v))
    return out


def _publish(workspace, repo, tmp, changed, log_path=None):
    """Copy updated ledgers onto a fresh sharp-data checkout and push. If the long Sharp Money
    job published in the meantime, retry from the latest tip (re-absorb locks), then force-with-lease."""
    url = (_run(['git', '-C', workspace, 'remote', 'get-url', repo]).stdout or '').strip() or repo
    dest = tempfile.mkdtemp(prefix='v2lock-sd-')
    try:
        r = _run(['git', 'clone', '-q', '--depth=1', '--branch', 'sharp-data', url, dest])
        if r.returncode != 0:
            r2 = _run(['git', '-C', workspace, 'worktree', 'add', '--detach', dest, f'{repo}/sharp-data'])
            if r2.returncode != 0:
                print('v2 lock checkout failed', (r.stderr or r2.stderr or '')[-300:], flush=True)
                return 'push-fail'
        auth = _auth_config(workspace)
        for k, v in auth:
            _run(['git', '-C', dest, 'config', '--add', k, v])
        if not auth:
            print('v2 lock: no push credentials found in the workspace git config', flush=True)

        def commit_ledgers():
            # dest is the current tip. Absorb tip + lock log into dest from src, then copy any non-ledger extras.
            # A failed absorb must not be reported as published: v2_plays.json is not copied and would be left stale.
            err = _absorb_tip(dest, tmp, log_path, workspace)
            if err:
                return 'absorb-fail'
            for f in changed:
                if f == 'v2_plays.json':
                    continue
                src_f, dest_f = os.path.join(tmp, f), os.path.join(dest, f)
                if os.path.isfile(src_f):
                    shutil.copy(src_f, dest_f)
            _run(['git', '-C', dest, 'config', 'user.name', 'vault-bot'])
            _run(['git', '-C', dest, 'config', 'user.email', 'vault-bot@users.noreply.github.com'])
            _run(['git', '-C', dest, 'add', *changed])
            if _run(['git', '-C', dest, 'diff', '--cached', '--quiet']).returncode == 0:
                return False
            _run(['git', '-C', dest, 'commit', '-q', '-m', 'sharp money: NBA T-15 lock [skip ci]'], check=True)
            return True

        rec = commit_ledgers()
        if rec == 'absorb-fail':
            return 'absorb-fail'
        if not rec:
            return 'unchanged'
        p = _run(['git', '-C', dest, 'push', '-q', 'origin', 'HEAD:sharp-data'])
        if p.returncode != 0:
            _run(['git', '-C', dest, 'fetch', '-q', '--depth=1', 'origin', 'sharp-data'])
            _run(['git', '-C', dest, 'reset', '--hard', 'origin/sharp-data'])
            rec = commit_ledgers()
            if rec == 'absorb-fail':
                return 'absorb-fail'
            if not rec:
                return 'unchanged'
            p2 = _run(['git', '-C', dest, 'push', '-q', '--force-with-lease', 'origin', 'HEAD:sharp-data'])
            if p2.returncode != 0:
                print('v2 lock push failed', (p2.stderr or p.stderr or '')[-300:], flush=True)
                return 'push-fail'
        return 'published'
    finally:
        shutil.rmtree(dest, ignore_errors=True)
        _run(['git', '-C', workspace, 'worktree', 'prune'])


if __name__ == '__main__':
    # usage: python3 nba/scripts/lock_v2_plays.py --board=... --now=UNIX --workspace=... [--data-root=...]
    args = {a.split('=', 1)[0].lstrip('-'): (a.split('=', 1)[1] if '=' in a else True) for a in sys.argv[1:]}
    board = args.get('board') or os.environ.get('BOARD')
    ws = os.path.abspath(args.get('workspace') or os.path.join(os.path.dirname(__file__), '..', '..'))
    root = args.get('data-root') or args.get('data_root')
    now = int(args.get('now') or __import__('time').time())
    print(run(board, now, ws, data_root=root))

"""The NBA T-15 lock must run from the same sparse checkout the nba-snapshots workflow uses.

On Dec 1 2026 every lock poll failed (37 of 37) because the runner's sparse checkout lacked scripts/build-props-board.mjs (node ERR_MODULE_NOT_FOUND)
and scripts/publish_sharp_data.py (python ModuleNotFoundError, swallowed as "absorb skipped"). CI always uses a full checkout, so nothing caught it.

This test clones the repo with no checkout, applies the workflow's own sparse-checkout list (read from .github/workflows/nba-snapshots.yml), also
the bare minimum list the workflow had before the fix, points origin at a local bare repo that holds a sharp-data branch, then runs
nba/scripts/lock_v2_plays.py on a hand-built board with one play 10 minutes from tip. The lock must publish the play to sharp-data and write the lock log.
run: python3 -m unittest tests.test_lock_v2_sparse
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = 1_800_000_000
BOARD = os.path.join(ROOT, 'tests', 'fixtures', 'sharp_v2', 'nba_board_lock.json')
# What the workflow listed before the fix: enough for snapshot.py, none of the files the lock needs.
BASE_LIST = ['/nba/scripts/', '/nba/data/', '/scripts/pm_data_api.py', '/data/pm_wallets*.json', '/data/pm_wallet_rank.json', '/data/pm_closes.json']


def sh(cmd, cwd=None, check=True, env=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise AssertionError('%s failed: %s' % (' '.join(cmd), (r.stderr or r.stdout)[-600:]))
    return r


def workflow_sparse_list():
    text = open(os.path.join(ROOT, '.github', 'workflows', 'nba-snapshots.yml')).read()
    m = re.search(r'sparse-checkout: \|\n((?:\s+/\S+\n)+)', text)
    assert m, 'sparse-checkout list not found in nba-snapshots.yml'
    return [l.strip() for l in m.group(1).splitlines() if l.strip()]


# From Dec 22 2026 the lock prices each qualifier on Novig before it logs a Play. This stands in for Novig's public books: python runs it at startup.
FAKE_NOVIG = '''
import io, json, time, urllib.request
time.time = lambda: %d.0
MK = [('m1', 'Play Er 24.5 POINTS', 'POINTS', '24.5'), ('m6', 'Quest Quinn 2.5 THREE_POINTERS_MADE', 'THREE_POINTERS_MADE', '2.5')]
def urlopen(req, timeout=None):
    url = req.full_url
    if '/events?' in url:
        d = {'items': [{'eventId': 'e1', 'description': 'DET @ BOS', 'status': 'OPEN_PREGAME', 'startsTs': 1800000600000}]}
    elif '/markets?' in url:
        d = {'items': [{'marketId': i, 'description': n, 'marketType': t, 'strike': k, 'status': 'OPEN', 'fee': {'preGame': {'coefficient': '0.03'}},
                        'outcomes': [{'outcomeId': i + '-o', 'side': 'OVER'}, {'outcomeId': i + '-u', 'side': 'UNDER'}]} for i, n, t, k in MK]}
    else:
        i = url.split('/markets/')[1].split('/')[0]
        d = {'marketId': i, 'orders': {i + '-o': [], i + '-u': [{'price': '%s', 'qty': 100000}]}}
    return io.BytesIO(json.dumps(d).encode())
urllib.request.urlopen = urlopen
'''


def fake_novig(where, under_bid='0.60'):
    os.makedirs(where, exist_ok=True)
    with open(os.path.join(where, 'sitecustomize.py'), 'w') as f:
        f.write(FAKE_NOVIG % (NOW, under_bid))
    return where


def head_commit():
    return sh(['git', 'rev-parse', 'HEAD'], cwd=ROOT).stdout.strip()


class LockFromSparseCheckout(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='sparse-lock-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bare = os.path.join(self.tmp, 'origin.git')
        sh(['git', 'init', '-q', '--bare', self.bare])
        seed = os.path.join(self.tmp, 'seed')
        os.makedirs(seed)
        sh(['git', 'init', '-q', '-b', 'sharp-data'], cwd=seed)
        sh(['git', 'config', 'user.name', 't'], cwd=seed)
        sh(['git', 'config', 'user.email', 't@example.com'], cwd=seed)
        for f in ('v2_plays.json', 'v2_watch.json', 'v2_passed.json'):
            json.dump({'v': 1, 'plays': {}}, open(os.path.join(seed, f), 'w'))
        json.dump({'games': []}, open(os.path.join(seed, 'data.json'), 'w'))
        sh(['git', 'add', '-A'], cwd=seed)
        sh(['git', 'commit', '-q', '-m', 'seed'], cwd=seed)
        sh(['git', 'push', '-q', 'file://' + self.bare, 'sharp-data'], cwd=seed)

    def clone_sparse(self, patterns):
        ws = os.path.join(self.tmp, 'ws')
        sh(['git', 'clone', '-q', '--no-checkout', ROOT, ws])
        sh(['git', '-C', ws, 'sparse-checkout', 'init', '--no-cone'])
        r = subprocess.run(['git', '-C', ws, 'sparse-checkout', 'set', '--no-cone', '--stdin'], input='\n'.join(patterns) + '\n', text=True, capture_output=True)
        assert r.returncode == 0, r.stderr
        sh(['git', '-C', ws, 'checkout', '-q', head_commit()])
        sh(['git', '-C', ws, 'remote', 'set-url', 'origin', 'file://' + self.bare])
        sh(['git', '-C', ws, 'config', 'user.name', 't'])
        sh(['git', '-C', ws, 'config', 'user.email', 't@example.com'])
        # Overlay the working tree so uncommitted fixes are what the test runs (on CI this is a no-op, tree == HEAD).
        for rel in ('nba/scripts/lock_v2_plays.py', 'nba/scripts/snapshot.py',
                    'scripts/publish_sharp_data.py', 'scripts/track-v2-plays.mjs',
                    'scripts/track-prop-plays.mjs', 'scripts/build-props-board.mjs',
                    'sharp-money/v2/gates.js', 'scripts/novig_bot/at_lock.py', 'scripts/novig_bot/pool.py'):
            src, dest = os.path.join(ROOT, rel), os.path.join(ws, rel)
            if os.path.isfile(src):
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy2(src, dest)
        return ws

    def run_lock(self, patterns, under_bid='0.60'):
        ws = self.clone_sparse(patterns)
        data_root = os.path.join(self.tmp, 'nba-data')
        os.makedirs(data_root)
        env = dict(os.environ, V2_LOCK_LOG_FALLBACK=os.path.join(self.tmp, 'fallback.jsonl'), RUNNER_TEMP=self.tmp,
                   PYTHONPATH=fake_novig(os.path.join(self.tmp, 'fake'), under_bid))
        r = sh([sys.executable, os.path.join(ws, 'nba', 'scripts', 'lock_v2_plays.py'), '--board=' + BOARD, '--now=%d' % NOW,
                '--workspace=' + ws, '--data-root=' + data_root], env=env, check=False)
        return ws, data_root, r

    def assert_locked(self, data_root, r, label):
        out = (r.stdout or '') + (r.stderr or '')
        self.assertEqual(r.returncode, 0, label + ': ' + out[-500:])
        for bad in ('track failed', 'absorb skipped', 'ModuleNotFoundError', 'ERR_MODULE_NOT_FOUND', 'push failed', 'checkout failed'):
            self.assertNotIn(bad, out, label + ': ' + out[-500:])
        self.assertEqual(r.stdout.strip().splitlines()[-1], 'published', label + ': ' + out[-500:])
        plays = json.loads(sh(['git', '--git-dir', self.bare, 'show', 'sharp-data:v2_plays.json']).stdout)['plays']
        nba = sorted(p['id'] for p in plays.values() if p.get('sport') == 'nba')
        # board fixture: prop 1 (Play Er Over 24.5 Points) and prop 6 (a Questionable 3pm play) are the two plays 10 minutes from tip
        self.assertEqual(nba, ['p|1800000600|nba:1|pts|24.5|over', 'p|1800000600|nba:6|3pm|2.5|over'], label + ': the board\'s two plays are locked on sharp-data')
        self.assertEqual({p['first']['price']['book'] for p in plays.values()}, {'Novig'}, label + ': priced at Novig, fee included')
        log = open(os.path.join(data_root, 'v2_nba_locks.jsonl')).read().strip().splitlines()
        self.assertEqual(sorted(json.loads(l)['id'] for l in log), nba, label + ': the lock log holds the same two plays')

    def test_workflow_sparse_list_locks_a_play(self):
        _, data_root, r = self.run_lock(workflow_sparse_list())
        self.assert_locked(data_root, r, 'workflow list')

    def test_lock_fetches_its_own_missing_files(self):
        # Even with the pre-fix list, _ensure_files (NEEDED) must pull in every file the lock imports.
        ws, data_root, r = self.run_lock(BASE_LIST)
        self.assert_locked(data_root, r, 'base list')
        for f in ('scripts/build-props-board.mjs', 'scripts/publish_sharp_data.py'):
            self.assertTrue(os.path.isfile(os.path.join(ws, f)), f)

    def test_a_prop_above_fair_on_novig_is_not_a_play(self):
        _, data_root, r = self.run_lock(workflow_sparse_list(), under_bid='0.20')     # the Over costs 80 cents
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        plays = json.loads(sh(['git', '--git-dir', self.bare, 'show', 'sharp-data:v2_plays.json']).stdout)['plays']
        self.assertEqual([p for p in plays.values() if p.get('sport') == 'nba'], [], r.stdout[-600:])

    def test_workflow_list_covers_the_lock_imports(self):
        listed = set(workflow_sparse_list())
        for f in ('/scripts/track-v2-plays.mjs', '/scripts/track-prop-plays.mjs', '/scripts/build-props-board.mjs', '/scripts/publish_sharp_data.py', '/sharp-money/v2/gates.js'):
            self.assertIn(f, listed)


class LockFailureIsLoudButKeepsTheSnapshot(unittest.TestCase):
    """A failed T-15 lock must set the lock_failed step output (the workflow then turns the run red after the push), and the snapshot commit and push
    in snapshot.commit must still happen."""

    def run_commit(self, rec):
        sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
        import snapshot, lock_v2_plays
        from unittest import mock
        tmp = tempfile.mkdtemp(prefix='lock-fail-')
        self.addCleanup(shutil.rmtree, tmp, True)
        bare, root = os.path.join(tmp, 'o.git'), os.path.join(tmp, 'nba-data')
        sh(['git', 'init', '-q', '--bare', bare])
        sh(['git', 'init', '-q', '-b', 'nba-data', root])
        sh(['git', 'config', 'user.name', 't'], cwd=root)
        sh(['git', 'config', 'user.email', 't@example.com'], cwd=root)
        sh(['git', 'remote', 'add', 'origin', 'file://' + bare], cwd=root)
        os.makedirs(os.path.join(root, 'snapshots', '2026-12-01'))
        open(os.path.join(root, 'status.json'), 'w').write('{}')
        open(os.path.join(root, 'snapshots', '2026-12-01', 'meta.jsonl'), 'w').write('{}\n')
        sh(['git', 'add', '-A'], cwd=root)
        sh(['git', 'commit', '-q', '-m', 'seed'], cwd=root)
        sh(['git', 'push', '-q', '-u', 'origin', 'nba-data'], cwd=root)
        open(os.path.join(root, 'snapshots', '2026-12-01', 'meta.jsonl'), 'a').write('{"t":1}\n')
        out = os.path.join(tmp, 'github_output')
        env = {'GITHUB_OUTPUT': out}
        with mock.patch.object(snapshot, 'push_board'), mock.patch.object(lock_v2_plays, 'run', side_effect=rec if isinstance(rec, BaseException) else None, return_value=None if isinstance(rec, BaseException) else rec), mock.patch.dict(os.environ, env):
            snapshot.commit(root)
        flag = open(out).read() if os.path.exists(out) else ''
        pushed = sh(['git', '--git-dir', bare, 'log', '--format=%s', 'nba-data']).stdout
        return flag, pushed

    def test_track_fail_sets_the_flag_and_the_snapshot_is_still_pushed(self):
        flag, pushed = self.run_commit('track-fail')
        self.assertIn('lock_failed=true', flag)
        self.assertIn('nba snapshots', pushed)

    def test_a_raised_lock_error_sets_the_flag_and_the_snapshot_is_still_pushed(self):
        flag, pushed = self.run_commit(RuntimeError('boom'))
        self.assertIn('lock_failed=true', flag)
        self.assertIn('nba snapshots', pushed)

    def test_a_systemexit_is_caught_and_the_snapshot_is_still_pushed(self):
        flag, pushed = self.run_commit(SystemExit('lock log not found: /tmp/v2_nba_locks.jsonl'))
        self.assertIn('lock_failed=true', flag)
        self.assertIn('nba snapshots', pushed)

    def test_absorb_fail_sets_the_flag_and_the_snapshot_is_still_pushed(self):
        flag, pushed = self.run_commit('absorb-fail')
        self.assertIn('lock_failed=true', flag)
        self.assertIn('nba snapshots', pushed)

    def test_a_good_lock_leaves_the_flag_unset(self):
        for rec in ('published', 'quiet', 'unchanged', 'reasserted'):
            flag, pushed = self.run_commit(rec)
            self.assertNotIn('lock_failed', flag, rec)
            self.assertIn('nba snapshots', pushed)


class MissingLockLogDoesNotKillTheRecorder(LockFromSparseCheckout):
    """QA BLOCK A (repro_sysexit.sh): fresh nba-data with no v2_nba_locks.jsonl, sharp-data already holding
    the plays (0 new), watch/pass changing. absorb_plays used to SystemExit, the Record step died, and the
    snapshot commit was never pushed. A missing log is now skipped, the snapshot is pushed, and lock_failed
    is unset."""

    def test_missing_lock_log_still_commits_the_snapshot(self):
        ws, data_root, r = self.run_lock(workflow_sparse_list())
        self.assert_locked(data_root, r, 'setup lock')
        nd_bare, nd = os.path.join(self.tmp, 'nd.git'), os.path.join(self.tmp, 'nba-data2')
        sh(['git', 'init', '-q', '--bare', nd_bare])
        sh(['git', 'init', '-q', '-b', 'nba-data', nd])
        sh(['git', 'config', 'user.name', 't'], cwd=nd)
        sh(['git', 'config', 'user.email', 't@example.com'], cwd=nd)
        sh(['git', 'remote', 'add', 'origin', 'file://' + nd_bare], cwd=nd)
        os.makedirs(os.path.join(nd, 'snapshots', '2026-12-01'))
        open(os.path.join(nd, 'status.json'), 'w').write('{}')
        open(os.path.join(nd, 'snapshots', '2026-12-01', 'meta.jsonl'), 'w').write('{}\n')
        sh(['git', 'add', '-A'], cwd=nd)
        sh(['git', 'commit', '-q', '-m', 'seed'], cwd=nd)
        sh(['git', 'push', '-q', '-u', 'origin', 'nba-data'], cwd=nd)
        open(os.path.join(nd, 'snapshots', '2026-12-01', 'meta.jsonl'), 'a').write('{"t":9}\n')
        self.assertFalse(os.path.isfile(os.path.join(nd, 'v2_nba_locks.jsonl')))
        out = os.path.join(self.tmp, 'github_output')
        shutil.copy(BOARD, os.path.join(self.tmp, 'nba_board.json'))
        env = dict(os.environ,
                   RUNNER_TEMP=self.tmp,
                   GITHUB_OUTPUT=out,
                   V2_LOCK_LOG_FALLBACK=os.path.join(self.tmp, 'no-fallback.jsonl'),
                   PYTHONPATH=os.path.join(ws, 'nba', 'scripts') + os.pathsep + fake_novig(os.path.join(self.tmp, 'fake')))
        script = (
            'import snapshot\n'
            'from unittest import mock\n'
            'with mock.patch.object(snapshot, "push_board"), mock.patch.object(snapshot.time, "time", return_value=%d):\n'
            '    snapshot.commit(%r)\n'
        ) % (NOW, nd)
        rec = sh([sys.executable, '-c', script], cwd=ws, env=env, check=False)
        self.assertEqual(rec.returncode, 0, 'recorder must not exit: ' + (rec.stdout or '') + (rec.stderr or ''))
        self.assertNotIn('lock log not found', (rec.stdout or '') + (rec.stderr or ''))
        flag = open(out).read() if os.path.exists(out) else ''
        self.assertNotIn('lock_failed', flag, flag)
        pushed = sh(['git', '--git-dir', nd_bare, 'log', '--format=%s', 'nba-data']).stdout
        self.assertIn('nba snapshots', pushed)


if __name__ == '__main__':
    unittest.main()

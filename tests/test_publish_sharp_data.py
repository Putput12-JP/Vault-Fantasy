"""publish_sharp_data.absorb_plays writes dest only and never mutates src."""
import contextlib, io, json, os, shutil, stat, subprocess, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from publish_sharp_data import absorb_plays, main

class AbsorbSrc(unittest.TestCase):
    def test_absorb_does_not_mutate_src_and_keeps_tip_lock(self):
        d = tempfile.mkdtemp()
        src, dest = os.path.join(d, 'src'), os.path.join(d, 'dest')
        os.makedirs(src); os.makedirs(dest)
        src_ledger = {'v': 1, 'plays': {
            'stale': {'id': 'stale', 'firstSeen': 200, 'first': {'price': {'p': 0.57}}, 'status': 'open'},
            'ours': {'id': 'ours', 'firstSeen': 1, 'first': {'price': {'p': 0.5}}},
        }}
        dest_ledger = {'v': 1, 'plays': {
            'stale': {'id': 'stale', 'firstSeen': 100, 'first': {'price': {'p': 0.55, 'book': 'DK'}}, 'status': 'won', 'units': 0.8, 'settledAt': 300},
            'lock': {'id': 'lock', 'firstSeen': 100, 'first': {'price': {'p': 0.6}}, 'status': 'open'},
        }}
        sp, dp = os.path.join(src, 'v2_plays.json'), os.path.join(dest, 'v2_plays.json')
        json.dump(src_ledger, open(sp, 'w'))
        json.dump(dest_ledger, open(dp, 'w'))
        before = open(sp).read()
        absorb_plays(dest, src, lock_log=None, stamp_workspace=ROOT)
        self.assertEqual(open(sp).read(), before, 'src is not mutated')
        got = json.load(open(dp))
        self.assertEqual(got['plays']['stale']['first']['price']['p'], 0.55)
        self.assertEqual(got['plays']['stale']['status'], 'won')
        self.assertEqual(got['plays']['lock']['first']['price']['p'], 0.6)
        self.assertIn('ours', got['plays'])
        shutil.rmtree(d)

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.com')


def git(*a, cwd=None):
    subprocess.run(['git', *a], cwd=cwd, env=GIT_ENV, check=True, capture_output=True)


class PublishFailsLoudly(unittest.TestCase):
    """publish_sharp_data.main() against a local bare repo: every failure prints one ::error:: line and returns non-zero."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.remote = os.path.join(self.d, 'remote.git')
        self.src = os.path.join(self.d, 'sharp-out')
        os.makedirs(self.src)
        json.dump({'v': 1, 'plays': {'a': {'id': 'a', 'firstSeen': 1, 'first': {}, 'status': 'open'}}}, open(os.path.join(self.src, 'v2_plays.json'), 'w'))
        json.dump({'n': 1}, open(os.path.join(self.src, 'data.json'), 'w'))

    def make_remote(self, branch='sharp-data'):
        git('init', '-q', '--bare', self.remote)
        work = os.path.join(self.d, 'seed')
        git('init', '-q', '-b', branch, work)
        json.dump({'n': 0}, open(os.path.join(work, 'data.json'), 'w'))
        git('add', '.', cwd=work)
        git('commit', '-q', '-m', 'seed', cwd=work)
        git('push', '-q', self.remote, branch, cwd=work)

    def run_main(self):
        out, err = io.StringIO(), io.StringIO()
        argv = sys.argv
        sys.argv = ['publish_sharp_data.py', '--dir=' + self.src, '--repo=' + self.remote]
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main()
        finally:
            sys.argv = argv
        return code, out.getvalue()

    def test_success_prints_pushed_and_short_sha(self):
        self.make_remote()
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'publish: pushed [0-9a-f]{7,}')
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn('publish: unchanged', out)

    def test_missing_sharp_data_branch_is_an_error(self):
        self.make_remote(branch='other')
        code, out = self.run_main()
        self.assertNotEqual(code, 0)
        self.assertIn('::error::sharp-data publish failed: could not clone sharp-data', out)

    def test_push_rejected_after_retries_is_an_error(self):
        self.make_remote()
        hook = os.path.join(self.remote, 'hooks', 'pre-receive')
        with open(hook, 'w') as f:
            f.write('#!/bin/sh\necho nope >&2\nexit 1\n')
        os.chmod(hook, os.stat(hook).st_mode | stat.S_IXUSR)
        code, out = self.run_main()
        self.assertNotEqual(code, 0)
        self.assertRegex(out, r'::error::sharp-data publish failed: push rejected after 2 tries')
        self.assertEqual(out.count('::error::'), 1)

    def test_missing_lock_log_is_an_error(self):
        self.make_remote()
        out = io.StringIO()
        argv = sys.argv
        sys.argv = ['publish_sharp_data.py', '--dir=' + self.src, '--repo=' + self.remote, '--lock-log=' + os.path.join(self.d, 'nope.jsonl')]
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = main()
        finally:
            sys.argv = argv
        self.assertNotEqual(code, 0)
        self.assertIn('::error::sharp-data publish failed: lock log not found', out.getvalue())

    def test_unexpected_exception_is_an_error(self):
        import publish_sharp_data as pub
        real = pub.publish
        pub.publish = lambda *a, **k: 1 / 0
        try:
            code, out = self.run_main()
        finally:
            pub.publish = real
        self.assertEqual(code, 1)
        self.assertIn('::error::sharp-data publish failed: unexpected ZeroDivisionError', out)


if __name__ == '__main__':
    unittest.main()

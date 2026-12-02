"""check_sharp_freshness: the age rules, the exit codes, and one run against real temporary git repos."""
import json, os, shutil, subprocess, sys, tempfile, unittest, contextlib, io
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import check_sharp_freshness as cf

H = 3600


def ct(h, m=0):
    """Dec 2 2026 at h:m Central, as unix seconds."""
    return datetime(2026, 12, 2, h, m, tzinfo=ZoneInfo('America/Chicago')).timestamp()


def run_quiet(mode, now, body):
    """body is the v2_plays.json text (data) or the git log stdout (history); None means the read failed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cf.run(mode, now_ts=now, reader=lambda ref: body)
    return code, out.getvalue()


class AgeRules(unittest.TestCase):
    def test_gap_switches_at_940_and_1130(self):
        self.assertEqual(cf.max_gap_hours(ct(9, 39)), 8)
        self.assertEqual(cf.max_gap_hours(ct(9, 40)), 2)
        self.assertEqual(cf.max_gap_hours(ct(23, 29)), 2)
        self.assertEqual(cf.max_gap_hours(ct(23, 30)), 8)
        self.assertEqual(cf.max_gap_hours(ct(3)), 8)

    def test_data_mode(self):
        now = ct(14)
        self.assertTrue(cf.check('data', now - 1 * H, now)[0])
        self.assertFalse(cf.check('data', now - 3 * H, now)[0])
        now = ct(3)
        self.assertTrue(cf.check('data', now - 3 * H, now)[0])
        self.assertFalse(cf.check('data', now - 9 * H, now)[0])

    def test_history_mode_limit_is_36_hours_at_any_hour(self):
        for now in (ct(3), ct(14)):
            self.assertTrue(cf.check('history', now - 35 * H, now)[0])
            ok, msg = cf.check('history', now - 37 * H, now)
            self.assertFalse(ok)
            self.assertIn('37 hours old', msg)
            self.assertIn('the limit is 36', msg)
            self.assertIn('Snapshot Sharp Money ledgers', msg)

    def test_data_message_names_the_workflow(self):
        ok, msg = cf.check('data', ct(14) - 5 * H, ct(14))
        self.assertIn('live Sharp Money data stopped updating', msg)
        self.assertIn('Update Sharp Money', msg)

    def test_unusable_updated_is_a_failure(self):
        for bad in (None, 'x', float('nan'), True):
            self.assertFalse(cf.check('data', bad, ct(14))[0])

    def test_no_dashes_in_messages(self):
        for mode in ('history', 'data'):
            self.assertNotRegex(cf.check(mode, ct(14) - 99 * H, ct(14))[1], '\\u2014|\\u2013')


class ExitCodes(unittest.TestCase):
    def test_fresh_stale_missing_and_bad_json(self):
        now = ct(14)
        code, out = run_quiet('data', now, json.dumps({'updated': now - 600}))
        self.assertEqual(code, 0)
        self.assertNotIn('::error::', out)
        code, out = run_quiet('data', now, json.dumps({'updated': now - 5 * H}))
        self.assertEqual(code, 1)
        self.assertIn('::error::the live Sharp Money data stopped updating', out)
        code, out = run_quiet('data', now, None)
        self.assertEqual(code, 1)
        self.assertIn('is missing on origin/sharp-data', out)
        self.assertIn('::error::', out)
        code, out = run_quiet('data', now, 'not json')
        self.assertEqual(code, 1)

    def test_history_fresh_stale_missing_and_unreadable(self):
        now = ct(14)
        code, out = run_quiet('history', now, '%d\n' % (now - 20 * H))
        self.assertEqual(code, 0)
        self.assertNotIn('::error::', out)
        code, out = run_quiet('history', now, '%d\n' % (now - 40 * H))
        self.assertEqual(code, 1)
        self.assertIn('::error::the newest sharp ledgers snapshot is 40 hours old', out)
        code, out = run_quiet('history', now, '\n')
        self.assertEqual(code, 1)
        self.assertIn('::error::no sharp ledgers snapshot in the last 4 days', out)
        code, out = run_quiet('history', now, None)
        self.assertEqual(code, 1)
        self.assertIn('::error::', out)
        code, out = run_quiet('history', now, 'garbage')
        self.assertEqual(code, 1)

    def test_step_summary_is_written(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, 'summary.md')
        old = os.environ.get('GITHUB_STEP_SUMMARY')
        os.environ['GITHUB_STEP_SUMMARY'] = path
        try:
            run_quiet('history', ct(14), '%d\n' % (ct(14) - 40 * H))
        finally:
            if old is None:
                del os.environ['GITHUB_STEP_SUMMARY']
            else:
                os.environ['GITHUB_STEP_SUMMARY'] = old
        text = open(path).read()
        self.assertIn('STALE', text)
        self.assertIn('Snapshot Sharp Money ledgers', text)


class RealGit(unittest.TestCase):
    def test_reads_origin_branches_with_real_git(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@e.com', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@e.com')
        g = lambda *a, cwd=d, **e: subprocess.run(['git', *a], cwd=cwd, env=dict(env, **e), check=True, capture_output=True)
        remote, work = os.path.join(d, 'r.git'), os.path.join(d, 'w')
        g('init', '-q', '--bare', remote)
        g('init', '-q', '-b', 'sharp-history', work)
        snap = '2026-12-01T10:00:00+00:00'
        pm = '2026-12-02T10:00:00+00:00'
        with open(os.path.join(work, 'v2_plays.json'), 'w') as f:
            json.dump({'updated': 1000}, f)
        g('add', '.', cwd=work)
        g('commit', '-q', '-m', 'sharp ledgers: 2026-12-01', cwd=work, GIT_COMMITTER_DATE=snap, GIT_AUTHOR_DATE=snap)
        g('commit', '-q', '--allow-empty', '-m', 'pm ledger: 2026-12-02', cwd=work, GIT_COMMITTER_DATE=pm, GIT_AUTHOR_DATE=pm)
        g('push', '-q', remote, 'sharp-history', cwd=work)
        clone = os.path.join(d, 'c')
        g('init', '-q', clone)
        g('remote', 'add', 'origin', remote, cwd=clone)
        g('fetch', '-q', 'origin', 'sharp-history:refs/remotes/origin/sharp-history', cwd=clone)
        cwd = os.getcwd()
        os.chdir(clone)
        try:
            want = int(datetime.fromisoformat(snap).timestamp())
            self.assertEqual(cf.read_updated('history'), (want, None))  # the later pm ledger commit does not count
            up, problem = cf.read_updated('data')
            self.assertIsNone(up)
            self.assertIn('missing', problem)
        finally:
            os.chdir(cwd)

    def test_no_sharp_ledgers_commit_is_a_problem(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@e.com', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@e.com')
        g = lambda *a: subprocess.run(['git', *a], cwd=d, env=env, check=True, capture_output=True)
        g('init', '-q', '-b', 'sharp-history')
        g('commit', '-q', '--allow-empty', '-m', 'pm ledger: 2026-12-02')
        g('update-ref', 'refs/remotes/origin/sharp-history', 'HEAD')
        cwd = os.getcwd()
        os.chdir(d)
        try:
            up, problem = cf.read_updated('history')
            self.assertIsNone(up)
            self.assertIn('no sharp ledgers snapshot in the last 4 days', problem)
        finally:
            os.chdir(cwd)


if __name__ == '__main__':
    unittest.main()

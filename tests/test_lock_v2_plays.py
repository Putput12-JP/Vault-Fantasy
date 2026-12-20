"""Window helper for the short NBA T-15 lock. run: python3 -m unittest tests.test_lock_v2_plays"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nba", "scripts"))
from lock_v2_plays import tips_soon, WINDOW_MIN, REASSERT_AFTER, append_lock_log, load_lock_log, reassert_ledger, locks_pending, LOCK_LOG, official_new_rows, save_lock_log_fallback, load_lock_logs

NOW = 1_800_000_000

class TipsSoon(unittest.TestCase):
    def test_window_is_25_minutes(self):
        self.assertEqual(WINDOW_MIN, 25)

    def test_a_tip_inside_the_window_is_soon(self):
        self.assertTrue(tips_soon({"games": [{"tip": NOW + 20 * 60}]}, NOW))
        self.assertTrue(tips_soon({"games": [{"tip": NOW + 25 * 60}]}, NOW))

    def test_a_tip_outside_the_window_or_already_started_is_not(self):
        self.assertFalse(tips_soon({"games": [{"tip": NOW + 26 * 60}]}, NOW))
        self.assertFalse(tips_soon({"games": [{"tip": NOW}]}, NOW))
        self.assertFalse(tips_soon({"games": []}, NOW))
        self.assertFalse(tips_soon({}, NOW))


class LockLog(unittest.TestCase):
    def test_append_keeps_the_first_lock_and_reassert_restores_it_before_tip(self):
        import tempfile
        root = tempfile.mkdtemp()
        path = os.path.join(root, LOCK_LOG)
        tip = NOW + 15 * 60
        row = {"id": "p|1", "sport": "nba", "kind": "prop", "status": "open", "start": tip, "firstSeen": NOW, "first": {"title": "Locked", "price": {"p": 0.55}}}
        self.assertEqual(append_lock_log(path, NOW, [row]), 1)
        self.assertEqual(append_lock_log(path, NOW + 10, [{**row, "first": {"title": "Later", "price": {"p": 0.62}}}]), 0, "the first line for an id stands")
        entries = load_lock_log(path)
        self.assertEqual(entries["p|1"]["row"]["first"]["price"]["p"], 0.55)
        self.assertTrue(locks_pending(entries, NOW))
        # the long job force-pushed a ledger without the lock, or with a worse price
        plays = {"other": {"id": "other", "first": {"price": {"p": 0.4}}}}
        self.assertGreater(reassert_ledger(plays, entries), 0)
        self.assertIn("p|1", plays)
        self.assertEqual(plays["p|1"]["first"]["price"]["p"], 0.55)
        self.assertEqual(plays["p|1"]["first"]["title"], "Locked")
        self.assertLess(NOW, tip, "restored before tip")
        plays["p|1"]["first"] = {"title": "Stale", "price": {"p": 0.62}}
        reassert_ledger(plays, entries)
        self.assertEqual(plays["p|1"]["first"]["price"]["p"], 0.55)

    def test_reassert_skips_merge_tombstones(self):
        entries = {"gone": {"id": "gone", "row": {"id": "gone", "first": {"price": {"p": 0.5}}, "start": NOW + 600}}}
        plays = {"kept": {"id": "kept"}}
        self.assertEqual(reassert_ledger(plays, entries, merged={"gone": "kept"}), 0)
        self.assertNotIn("gone", plays)

    def test_reassert_skips_same_pick_twin(self):
        kept = {"id": "kept", "sport": "nba", "kind": "prop", "start": NOW + 600, "firstSeen": NOW,
                "first": {"price": {"p": 0.55}}, "prop": {"pid": "nba:1", "mkt": "pts", "line": 24.5, "side": "over"}}
        twin = {"id": "twin", "sport": "nba", "kind": "prop", "start": NOW + 630, "firstSeen": NOW,
                "first": {"price": {"p": 0.56}}, "prop": {"pid": "nba:1", "mkt": "pts", "line": 24.5, "side": "over"}}
        plays = {"kept": kept}
        merged = {}
        self.assertEqual(reassert_ledger(plays, {"twin": {"id": "twin", "row": twin}}, merged), 0)
        self.assertNotIn("twin", plays)
        self.assertEqual(merged.get("twin"), "kept")

    def test_restore_window_covers_settle(self):
        self.assertGreaterEqual(REASSERT_AFTER, 36 * 3600)
        tip = NOW + 600
        entries = {"p|1": {"id": "p|1", "row": {"id": "p|1", "start": tip}}}
        self.assertTrue(locks_pending(entries, tip + 4 * 3600))
        self.assertTrue(locks_pending(entries, tip + 36 * 3600))
        self.assertFalse(locks_pending(entries, tip + REASSERT_AFTER + 1))

    def test_append_skips_cap_trimmed_rows_and_stays_at_five(self):
        import tempfile
        root = tempfile.mkdtemp()
        path = os.path.join(root, LOCK_LOG)
        tip = NOW + 600
        rows = [{"id": "g%d" % i, "sport": "nba", "kind": "prop", "status": "open", "start": tip,
                 "firstSeen": NOW, "first": {"price": {"p": 0.55}}} for i in range(5)]
        self.assertEqual(append_lock_log(path, NOW, rows), 5)
        late = {"id": "late", "sport": "nba", "kind": "prop", "status": "open", "start": tip + 300,
                "firstSeen": NOW, "first": {"price": {"p": 0.6}}, "capOut": True}
        self.assertEqual(append_lock_log(path, NOW, [late]), 0, "a stamped-out row is not appended")
        after = {"plays": {**{r["id"]: r for r in rows}, "late": late, "extra": {**late, "id": "extra", "capOut": False}}}
        # official_new_rows after a wipe-and-refill: only unstamped new ids
        got = official_new_rows(after, before_ids={r["id"] for r in rows})
        self.assertEqual([r["id"] for r in got], ["extra"])
        dest = save_lock_log_fallback(path)
        self.assertTrue(dest and os.path.isfile(dest))
        self.assertEqual(len(load_lock_logs(path, dest)), 5)

if __name__ == "__main__":
    unittest.main()


class PushAuth(unittest.TestCase):
    """The lock pushes from a fresh clone, which does not inherit actions/checkout's credentials: _auth_config reads them from the workspace."""
    def _repo(self, d):
        import subprocess
        subprocess.run(['git', 'init', '-q', d], check=True)
        return lambda *a: subprocess.run(['git', '-C', d, *a], check=True, capture_output=True, text=True)

    def test_reads_the_extraheader_from_the_workspace_config(self):
        import tempfile
        from lock_v2_plays import _auth_config
        with tempfile.TemporaryDirectory() as d:
            g = self._repo(d)
            g('config', 'http.https://github.com/.extraheader', 'AUTHORIZATION: basic dGVzdA==')
            self.assertEqual(_auth_config(d), [('http.https://github.com/.extraheader', 'AUTHORIZATION: basic dGVzdA==')])

    def test_follows_an_included_credentials_file(self):
        import tempfile
        from lock_v2_plays import _auth_config
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as e:
            inc = os.path.join(e, 'creds.config')
            with open(inc, 'w') as f:
                f.write('[http "https://github.com/"]\n\textraheader = AUTHORIZATION: basic aW5j\n')
            g = self._repo(d)
            g('config', 'include.path', inc)
            self.assertEqual(_auth_config(d), [('http.https://github.com/.extraheader', 'AUTHORIZATION: basic aW5j')])

    def test_none_when_the_workspace_has_no_credentials(self):
        import tempfile
        from lock_v2_plays import _auth_config
        with tempfile.TemporaryDirectory() as d:
            self._repo(d)
            self.assertEqual(_auth_config(d), [])


class RulesFailureFlag(unittest.TestCase):
    """snapshot.flag_rules_failure: an error annotation and rules_failed=true for nba-snapshots.yml's red-run step."""
    def test_writes_the_step_output_and_an_error_line(self):
        import ast, io, tempfile, contextlib
        src = open(os.path.join(os.path.dirname(__file__), '..', 'nba', 'scripts', 'snapshot.py')).read()
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'flag_rules_failure')
        ns = {'os': os}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'snapshot.py', 'exec'), ns)   # just the function: snapshot.py's imports need the runner's packages
        with tempfile.NamedTemporaryFile('r', suffix='.out') as out:
            old = os.environ.get('GITHUB_OUTPUT'); os.environ['GITHUB_OUTPUT'] = out.name
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    ns['flag_rules_failure']('TypeError: unhashable type')
            finally:
                if old is None: os.environ.pop('GITHUB_OUTPUT', None)
                else: os.environ['GITHUB_OUTPUT'] = old
            self.assertIn('rules_failed=true', open(out.name).read())
        self.assertTrue(buf.getvalue().startswith('::error title=NBA rules step failed'))

    def test_the_workflow_turns_it_into_a_red_run(self):
        wf = open(os.path.join(os.path.dirname(__file__), '..', '.github', 'workflows', 'nba-snapshots.yml')).read()
        self.assertIn("steps.rec.outputs.rules_failed == 'true'", wf)

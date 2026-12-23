"""Sharded pending store (scripts/pm_pending_store.py)."""
import json, os, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPT)
import pm_pending_store as PS  # noqa: E402

WA = "0xab" + "1" * 38
WB = "0xAB" + "2" * 38     # upper-case hex still lands in shard "ab"
WC = "0xcd" + "3" * 38


def sample():
    return {WA: {"c1": {"fills": [{"p": 1}, {"p": 2}]}, "c2": {"fills": None}}, WB: {"c3": {"fills": []}}, WC: {"c4": {"fills": None}}}


def write_legacy(root, obj):
    with open(os.path.join(root, "pending.json"), "w") as f:
        json.dump(obj, f)


class Store(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.root = self._d.name
        self.addCleanup(self._d.cleanup)

    def test_round_trip(self):
        PS.save_pending(self.root, sample())
        self.assertEqual(PS.load_pending(self.root), sample())
        self.assertEqual(sorted(os.listdir(self.root + "/pending")), ["ab.json", "cd.json", "manifest.json"])

    def test_nothing_returns_empty(self):
        self.assertEqual(PS.load_pending(self.root), {})

    def test_legacy_migrated_and_removed(self):
        write_legacy(self.root, sample())
        self.assertEqual(PS.load_pending(self.root), sample())
        PS.save_pending(self.root, PS.load_pending(self.root))
        self.assertFalse(os.path.exists(self.root + "/pending.json"))
        self.assertEqual(PS.load_pending(self.root), sample())

    def test_read_back_mismatch_raises_and_keeps_legacy(self):
        write_legacy(self.root, sample())
        pend = PS.load_pending(self.root)
        with mock.patch.object(PS, "load_shards", return_value={WA: {"c1": {"fills": None}}}):
            with self.assertRaises(RuntimeError):
                PS.save_pending(self.root, pend)
        self.assertTrue(os.path.exists(self.root + "/pending.json"))
        with open(self.root + "/pending.json") as f:
            self.assertEqual(json.load(f), sample())

    def test_shards_override_legacy(self):
        write_legacy(self.root, {WA: {"c1": {"fills": None}, "old": {"fills": None}}, "0xlegacy": {"x": {"fills": None}}})
        os.makedirs(self.root + "/pending")
        with open(self.root + "/pending/ab.json", "w") as f:
            json.dump({WA: {"c1": {"fills": [1]}}}, f)
        got = PS.load_pending(self.root)
        self.assertEqual(got[WA], {"c1": {"fills": [1]}, "old": {"fills": None}})
        self.assertIn("0xlegacy", got)

    def test_empty_wallets_dropped(self):
        PS.save_pending(self.root, {WA: {}, WC: {"c4": {"fills": None}}})
        self.assertEqual(sorted(os.listdir(self.root + "/pending")), ["cd.json", "manifest.json"])
        self.assertEqual(PS.load_pending(self.root), {WC: {"c4": {"fills": None}}})

    def test_stale_shard_deleted_and_other_files_kept(self):
        PS.save_pending(self.root, sample())
        open(self.root + "/keep.txt", "w").close()
        PS.save_pending(self.root, {WC: {"c4": {"fills": None}}})
        self.assertEqual(sorted(os.listdir(self.root + "/pending")), ["cd.json", "manifest.json"])
        self.assertTrue(os.path.exists(self.root + "/keep.txt"))

    def test_unchanged_shard_not_rewritten(self):
        PS.save_pending(self.root, sample())
        p = self.root + "/pending/ab.json"
        st = os.stat(p)
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns - 5_000_000_000))
        before = os.stat(p)
        changed = sample()
        changed[WC]["c5"] = {"fills": None}
        PS.save_pending(self.root, changed)
        after = os.stat(p)
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.assertEqual(PS.load_pending(self.root), changed)

    def test_odd_wallet_goes_to_underscore(self):
        self.assertEqual(PS.shard_key("not-a-wallet"), "_")
        self.assertEqual(PS.shard_key("0xab"), "_")
        self.assertEqual(PS.shard_key(WB), "ab")
        PS.save_pending(self.root, {"odd": {"c": {"fills": None}}})
        self.assertEqual(sorted(os.listdir(self.root + "/pending")), ["_.json", "manifest.json"])
        self.assertEqual(PS.load_pending(self.root), {"odd": {"c": {"fills": None}}})

    def test_size_guard_splits_and_loads_mixed(self):
        PS.save_pending(self.root, sample())
        self.assertTrue(os.path.exists(self.root + "/pending/ab.json"))
        old = PS.MAX_SHARD_BYTES
        PS.MAX_SHARD_BYTES = 60
        self.addCleanup(setattr, PS, "MAX_SHARD_BYTES", old)
        PS.save_pending(self.root, sample())
        self.assertFalse(os.path.exists(self.root + "/pending/ab.json"))
        self.assertTrue(os.path.exists(self.root + "/pending/ab/11.json"))
        self.assertTrue(os.path.exists(self.root + "/pending/ab/22.json"))
        self.assertEqual(PS.load_pending(self.root), sample())      # split ab, flat cd
        PS.MAX_SHARD_BYTES = old
        PS.save_pending(self.root, sample())                        # merged back, sub dir removed
        self.assertFalse(os.path.exists(self.root + "/pending/ab"))
        self.assertEqual(PS.load_pending(self.root), sample())

    # ---------- manifest and crash safety ----------

    def crash_remove(self, victim):
        real = os.remove

        def fake(path, *a, **k):
            if os.path.abspath(path) == os.path.abspath(victim):
                raise OSError("simulated crash")
            return real(path, *a, **k)
        return mock.patch.object(PS.os, "remove", side_effect=fake)

    def test_manifest_lists_sorted_shards(self):
        PS.save_pending(self.root, sample())
        with open(self.root + "/pending/manifest.json") as f:
            self.assertEqual(json.load(f)["shards"], ["ab.json", "cd.json"])
        self.assertNotIn(self.root + "/pending/manifest.json", PS.shard_files(self.root))

    def test_crash_deleting_stale_shard_does_not_resurrect(self):
        PS.save_pending(self.root, sample())
        second = {WA: sample()[WA], WB: sample()[WB]}       # cd shard fully gone
        with self.crash_remove(self.root + "/pending/cd.json"):
            with self.assertRaises(OSError):
                PS.save_pending(self.root, second)
        self.assertTrue(os.path.exists(self.root + "/pending/cd.json"))     # leftover on disk
        self.assertEqual(PS.load_pending(self.root), second)
        PS.save_pending(self.root, second)
        self.assertFalse(os.path.exists(self.root + "/pending/cd.json"))
        self.assertEqual(PS.load_pending(self.root), second)

    def test_crash_deleting_stale_sub_shard(self):
        old = PS.MAX_SHARD_BYTES
        PS.MAX_SHARD_BYTES = 60
        self.addCleanup(setattr, PS, "MAX_SHARD_BYTES", old)
        PS.save_pending(self.root, sample())
        self.assertTrue(os.path.exists(self.root + "/pending/ab/22.json"))
        second = {WA: sample()[WA], WC: sample()[WC]}       # sub-shard ab/22 (WB) gone
        with self.crash_remove(self.root + "/pending/ab/22.json"):
            with self.assertRaises(OSError):
                PS.save_pending(self.root, second)
        self.assertTrue(os.path.exists(self.root + "/pending/ab/22.json"))
        self.assertEqual(PS.load_pending(self.root), second)
        PS.save_pending(self.root, second)
        self.assertFalse(os.path.exists(self.root + "/pending/ab/22.json"))
        self.assertEqual(PS.load_pending(self.root), second)

    def test_crash_before_manifest_keeps_previous_state(self):
        PS.save_pending(self.root, sample())
        WE = "0xef" + "4" * 38
        second = {WA: sample()[WA], WB: sample()[WB], WE: {"c9": {"fills": None}}}   # cd dropped, ef added
        with mock.patch.object(PS, "write_manifest", side_effect=OSError("simulated crash")):
            with self.assertRaises(OSError):
                PS.save_pending(self.root, second)
        self.assertTrue(os.path.exists(self.root + "/pending/ef.json"))     # new shard written but not listed
        self.assertEqual(PS.load_pending(self.root), sample())
        PS.save_pending(self.root, second)
        self.assertEqual(PS.load_pending(self.root), second)
        self.assertFalse(os.path.exists(self.root + "/pending/cd.json"))

    def test_no_manifest_fallback_reads_every_shard(self):
        PS.save_pending(self.root, sample())
        os.remove(self.root + "/pending/manifest.json")
        self.assertEqual(PS.load_pending(self.root), sample())

    def test_manifest_listing_missing_shard_raises(self):
        PS.save_pending(self.root, sample())
        os.remove(self.root + "/pending/cd.json")
        with self.assertRaises(RuntimeError) as cm:
            PS.load_pending(self.root)
        self.assertIn("cd.json", str(cm.exception))

    def test_migration_from_legacy_writes_manifest(self):
        write_legacy(self.root, sample())
        before = PS.load_pending(self.root)
        PS.save_pending(self.root, before)
        self.assertFalse(os.path.exists(self.root + "/pending.json"))
        self.assertTrue(os.path.exists(self.root + "/pending/manifest.json"))
        after = PS.load_pending(self.root)
        self.assertEqual(after, sample())
        self.assertEqual(PS.counts(after), PS.counts(before))
        self.assertEqual(PS.digest(after), PS.digest(before))

    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(SCRIPT, "pm_pending_store.py"), *args], capture_output=True, text=True)

    def test_migrate_cli(self):
        write_legacy(self.root, sample())
        dry = self.run_cli("migrate", "--root", self.root, "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertTrue(os.path.exists(self.root + "/pending.json"))
        self.assertFalse(os.path.exists(self.root + "/pending"))
        r = self.run_cli("migrate", "--root", self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("'wallets': 3, 'pairs': 4, 'fills': 2, 'fills_null': 2", r.stdout)
        self.assertEqual(r.stdout.count("'wallets': 3, 'pairs': 4, 'fills': 2, 'fills_null': 2"), 2)    # BEFORE and AFTER
        self.assertIn("largest:", r.stdout)
        self.assertFalse(os.path.exists(self.root + "/pending.json"))
        self.assertEqual(PS.load_pending(self.root), sample())
        chk = self.run_cli("check", "--root", self.root)
        self.assertEqual(chk.returncode, 0, chk.stderr)
        self.assertIn("'wallets': 3", chk.stdout)


if __name__ == "__main__":
    unittest.main()

"""Sharded pending store (scripts/pm_pending_store.py)."""
import json, os, subprocess, sys, tempfile, unittest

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
        self.assertEqual(sorted(os.listdir(self.root + "/pending")), ["ab.json", "cd.json"])

    def test_nothing_returns_empty(self):
        self.assertEqual(PS.load_pending(self.root), {})

    def test_legacy_migrated_and_removed(self):
        write_legacy(self.root, sample())
        self.assertEqual(PS.load_pending(self.root), sample())
        PS.save_pending(self.root, PS.load_pending(self.root))
        self.assertFalse(os.path.exists(self.root + "/pending.json"))
        self.assertEqual(PS.load_pending(self.root), sample())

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
        self.assertEqual(os.listdir(self.root + "/pending"), ["cd.json"])
        self.assertEqual(PS.load_pending(self.root), {WC: {"c4": {"fills": None}}})

    def test_stale_shard_deleted_and_other_files_kept(self):
        PS.save_pending(self.root, sample())
        open(self.root + "/keep.txt", "w").close()
        PS.save_pending(self.root, {WC: {"c4": {"fills": None}}})
        self.assertEqual(os.listdir(self.root + "/pending"), ["cd.json"])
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
        self.assertEqual(os.listdir(self.root + "/pending"), ["_.json"])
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

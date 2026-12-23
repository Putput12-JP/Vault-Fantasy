"""build_pm_ledger.main() saves pending through the sharded store (scripts/pm_pending_store.py), never the legacy pending.json."""
import os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import build_pm_ledger as L  # noqa: E402
import pm_pending_store as PS  # noqa: E402

W = "0x" + "a1" * 20
SEEDED = {"0xcd" + "3" * 38: {"c9": {"fills": [{"p": 1}]}}}


class MainSavesShards(unittest.TestCase):
    def test_main_writes_sharded_pending_only(self):
        with tempfile.TemporaryDirectory() as root:
            PS.save_pending(root, SEEDED)

            def sync(cli, w, a, st, markets, pend, have, fs_ts, now, note, positions=True, kick=None):
                pend.setdefault(w, {})["cnew"] = {"fills": None}
                return []

            argv = ["build_pm_ledger.py", "--out", root, "--today", "2026-01-24", "--no-kickoff", "--no-benchmark-board", "--workers", "1"]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(L.Client, "get", return_value=None), \
                    mock.patch.object(L, "build_universe", return_value={W: {"name": "t", "why": []}}), \
                    mock.patch.object(L, "discover", return_value=({}, {}, {}, {})), \
                    mock.patch.object(L, "refresh_unresolved"), \
                    mock.patch.object(L, "sync_wallet", side_effect=sync), \
                    mock.patch("builtins.print"):
                self.assertEqual(L.main(), 0)
            self.assertFalse(os.path.exists(os.path.join(root, "pending.json")))
            self.assertTrue(os.path.exists(os.path.join(root, "pending", "manifest.json")))
            want = {**SEEDED, W: {"cnew": {"fills": None}}}
            self.assertEqual(PS.load_pending(root), want)
            self.assertEqual(PS.load_shards(root), want)


if __name__ == "__main__":
    unittest.main()

"""KickoffSource must survive worker threads adding markets while it iterates (scripts/pm_start_guard.py)."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import pm_start_guard as G  # noqa: E402


class GrowingDict(dict):
    """values() yields lazily and inserts a new key mid-iteration, as another thread would."""

    def values(self):
        grown = False
        for v in list(super().values()):
            if not grown:
                grown = True
                self["late-%d" % len(self)] = {"mt": "moneyline", "slug": "nba-x-y-2026-01-02", "outs": ["X", "Y"], "closed_at": 5}
            yield v


class ResizingDict(dict):
    """values() is a live view that inserts a key once mid-iteration, so a bare list(d.values()) raises."""

    def __init__(self, *a):
        super().__init__(*a)
        self.armed = True

    def values(self):
        it = iter(super().values())
        yield next(it)
        if self.armed:
            self.armed = False
            self["late"] = {"mt": "moneyline", "slug": "nba-x-y-2026-01-02", "outs": ["X", "Y"], "closed_at": 5}
        yield from it


def resizing_src():
    return G.KickoffSource(None, ResizingDict({
        "a": {"mt": "moneyline", "slug": "nba-a-b-2026-01-01", "outs": ["A", "B"], "closed_at": 1000},
        "b": {"mt": "spreads", "slug": "nba-a-b-2026-01-01", "outs": ["A", "B"]},
    }))


def src():
    mk = GrowingDict()
    mk["a"] = {"mt": "moneyline", "slug": "nba-a-b-2026-01-01", "outs": ["A", "B"], "closed_at": 1000}
    mk["b"] = {"mt": "spreads", "slug": "nba-a-b-2026-01-01", "outs": ["A", "B"]}
    return G.KickoffSource(None, mk)


class ThreadSafe(unittest.TestCase):
    def test_plain_dict_raises_without_snapshot(self):
        d = {"a": 1, "b": 2}
        with self.assertRaises(RuntimeError):
            for _ in d.values():
                d["c"] = 3

    def test_index_survives_growth(self):
        s = src()
        s._index()
        self.assertEqual(s.teams["nba-a-b-2026-01-01"], {"A", "B"})

    def test_closed_ref_survives_growth(self):
        s = src()
        self.assertEqual(s.closed_ref({"mt": "totals", "slug": "nba-a-b-2026-01-01"}), 1000)

    def test_resizing_dict_breaks_bare_list(self):
        with self.assertRaises(RuntimeError):
            list(resizing_src().markets.values())

    def test_index_survives_resize_mid_copy(self):
        s = resizing_src()
        s._index()
        self.assertEqual(s.teams["nba-a-b-2026-01-01"], {"A", "B"})
        self.assertEqual(s.seen, len(s.markets))

    def test_closed_ref_survives_resize_mid_copy(self):
        s = resizing_src()
        self.assertEqual(s.closed_ref({"mt": "totals", "slug": "nba-a-b-2026-01-01"}), 1000)

    def test_growth_after_snapshot_reindexes(self):
        s = src()
        s._index()
        self.assertNotEqual(len(s.markets), s.seen)


if __name__ == "__main__":
    unittest.main()

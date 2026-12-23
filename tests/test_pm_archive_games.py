"""pm_archive.games must fail loudly on a non-list Gamma response and skip malformed items."""
import io, os, sys, unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import pm_archive as A  # noqa: E402

KO = 1767225600  # 2026-01-01T00:00Z
GOOD = {"id": "1", "slug": "nba-a-b-2026-01-01", "title": "A vs B", "startTime": A.iso(KO), "markets": [
    {"sportsMarketType": "moneyline", "conditionId": "0x" + "ab" * 32, "clobTokenIds": '["1","2"]', "outcomes": '["A","B"]'}]}


def run(resp):
    calls = []

    def fake(url, tries=3):
        calls.append(url)
        return resp

    out = io.StringIO()
    with mock.patch.object(A, "curl_json", fake), mock.patch.object(A.time, "sleep", lambda s: None), redirect_stdout(out):
        try:
            return A.games("nba", KO - 3600, KO + 3600), calls, out.getvalue(), None
        except RuntimeError as ex:
            return None, calls, out.getvalue(), ex


class Games(unittest.TestCase):
    def test_string_response_raises_after_retries(self):
        _, calls, _, ex = run("rate limited")
        self.assertIsNotNone(ex)
        self.assertIn("nba", str(ex))
        self.assertIn("str", str(ex))
        self.assertEqual(len(calls), 4)

    def test_dict_response_raises(self):
        _, _, _, ex = run({"error": "bad gateway"})
        self.assertIsNotNone(ex)
        self.assertIn("dict", str(ex))

    def test_non_dict_item_skipped_with_warning(self):
        g, _, out, ex = run(["oops", GOOD])
        self.assertIsNone(ex)
        self.assertIn("warning", out)
        self.assertEqual([x["slug"] for x in g], ["nba-a-b-2026-01-01"])

    def test_non_dict_market_skipped(self):
        e = dict(GOOD, markets=["junk"] + GOOD["markets"])
        g, _, _, ex = run([e])
        self.assertIsNone(ex)
        self.assertEqual(len(g[0]["markets"]), 1)

    def test_normal_list(self):
        g, calls, out, ex = run([GOOD])
        self.assertIsNone(ex)
        self.assertEqual(out, "")
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["kickoff"], KO)
        self.assertEqual(len(calls), 2)  # closed=true and closed=false, same event deduped

    def test_retry_then_success(self):
        seq = iter(["err", [GOOD], []])
        with mock.patch.object(A, "curl_json", lambda u, tries=3: next(seq)), mock.patch.object(A.time, "sleep", lambda s: None):
            self.assertEqual(len(A.games("nba", KO - 3600, KO + 3600)), 1)


if __name__ == "__main__":
    unittest.main()

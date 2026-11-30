"""Unit tests for the Polymarket ask capture (docs/sharps-v2-pmask-splits-note.md, part A): the holders scan logs Gamma's bestBid / bestAsk on its price
rows, the keyframe carries them, and `plays_v2.pm_ask` turns them into `v2.pm_ask`. Synthetic inputs only; no network. Run from the repo root:
    python3 -m unittest tests.test_sharps_v2_pm_ask
"""
import contextlib, copy, io, json, os, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, HERE)
import scan_pm_holders as H  # noqa: E402
import build_side_cards as C  # noqa: E402
from sharps_v2 import plays_v2 as P  # noqa: E402
import test_side_cards as T  # noqa: E402
from test_sharps_v2_plays import market  # noqa: E402

EV = "nba-bos-tor-2027-01-15"
GST = 1_800_000_000
CUT = GST - 900


def state(rows=()):
    st = H.State()
    st.apply({"k": "m", "c": "c1", "ev": EV, "mt": "moneyline", "line": None, "outs": ["Celtics", "Raptors"], "tok": ["t0", "t1"], "gst": GST})
    for r in rows:
        st.apply(r)
    st.apply({"k": "r", "c": "c1", "rt": CUT - 30, "n": [0, 0], "lim": [False, False]})
    return st


def kf_of(rows):
    return H.keyframe(state(rows), EV, GST, CUT + 60)["mk"]["c1"]


class Cli:
    def __init__(self, **m):
        self.m = dict({"conditionId": "c1", "gameStartTime": None, "outcomePrices": '["0.6","0.4"]'}, **m)

    def get(self, url):
        return {"markets": [self.m]}


class Capture(unittest.TestCase):
    def rows(self, **m):
        st = H.State()
        st.apply({"k": "m", "c": "c1", "ev": EV, "mt": "moneyline", "line": None, "outs": ["A", "B"], "tok": ["t0", "t1"], "gst": GST})
        return H.price_rows(Cli(**m), st, ["c1"])

    def test_the_ask_is_read_from_the_same_gamma_response(self):
        r = self.rows(bestBid=0.27, bestAsk=0.28)
        self.assertEqual([(x["k"], x["px"], x["ba"]) for x in r], [("p", [0.6, 0.4], [0.27, 0.28])])

    def test_a_missing_or_bad_ask_is_null_never_zero(self):
        for bad in ({}, {"bestBid": 0.5}, {"bestAsk": 0.5}, {"bestBid": None, "bestAsk": 0.5}, {"bestBid": "0.5", "bestAsk": 0.6},
                    {"bestBid": True, "bestAsk": 0.6}, {"bestBid": float("nan"), "bestAsk": 0.6}, {"bestBid": 0.5, "bestAsk": float("inf")}):
            r = self.rows(**bad)
            self.assertEqual(len(r), 1)
            self.assertIn("ba", r[0])
            self.assertIsNone(r[0]["ba"], bad)

    def test_a_real_zero_bid_is_stored_as_zero_not_dropped(self):
        self.assertEqual(self.rows(bestBid=0, bestAsk=0.02)[0]["ba"], [0.0, 0.02])

    def test_when_a_row_is_logged_does_not_change(self):
        st = state([{"k": "p", "c": "c1", "t": 1, "px": [0.6, 0.4], "ba": [0.59, 0.61]}])
        self.assertEqual(H.price_rows(Cli(bestBid=0.5, bestAsk=0.7), st, ["c1"]), [])           # the ask moved, the price did not: nothing logged
        self.assertEqual(len(H.price_rows(Cli(bestBid=0.5, bestAsk=0.7), st, ["c1"], confirm={"c1"})), 1)   # the freeze read still logs
        st2 = state()
        moved = H.price_rows(Cli(outcomePrices='["0.7","0.3"]', bestBid=0.5, bestAsk=0.7), st2, ["c1"])
        self.assertEqual(moved[0]["px"], [0.7, 0.3])

    def test_a_row_after_the_cut_is_dropped(self):
        st = state()
        st.m["c1"]["gst"] = 0                                                                   # the price row guard is `t <= gst - 900`
        self.assertEqual(H.price_rows(Cli(bestBid=0.5, bestAsk=0.6), st, ["c1"]), [])


class KeyframeCarries(unittest.TestCase):
    def test_keyframe_takes_the_ask_of_the_same_row_as_the_price(self):
        mk = kf_of([{"k": "p", "c": "c1", "t": CUT - 600, "px": [0.6, 0.4], "ba": [0.59, 0.61]},
                    {"k": "p", "c": "c1", "t": CUT - 120, "px": [0.62, 0.38], "ba": [0.61, 0.63]}])
        self.assertEqual((mk["px"], mk["px_t"], mk["ba"], mk["ba_t"]), ([0.62, 0.38], CUT - 120, [0.61, 0.63], CUT - 120))

    def test_a_row_after_the_cut_is_not_in_the_keyframe(self):
        mk = kf_of([{"k": "p", "c": "c1", "t": CUT - 120, "px": [0.6, 0.4], "ba": [0.59, 0.61]},
                    {"k": "p", "c": "c1", "t": CUT + 30, "px": [0.9, 0.1], "ba": [0.89, 0.91]}])
        self.assertEqual((mk["px"], mk["ba"], mk["ba_t"]), ([0.6, 0.4], [0.59, 0.61], CUT - 120))

    def test_gamma_with_no_book_is_a_stored_null_with_its_time(self):
        mk = kf_of([{"k": "p", "c": "c1", "t": CUT - 120, "px": [0.6, 0.4], "ba": None}])
        self.assertIn("ba", mk)
        self.assertEqual((mk["ba"], mk["ba_t"]), (None, CUT - 120))

    def test_old_rows_add_no_key_so_a_keyframe_from_before_the_capture_is_unchanged(self):
        mk = kf_of([{"k": "p", "c": "c1", "t": CUT - 120, "px": [0.6, 0.4]}])
        self.assertNotIn("ba", mk)
        self.assertNotIn("ba_t", mk)
        self.assertEqual(set(mk), {"mt", "line", "outs", "tok", "px", "px_t", "read_rt", "frz_lag", "lim"})

    def test_an_old_row_after_a_new_one_cannot_borrow_its_ask(self):
        mk = kf_of([{"k": "p", "c": "c1", "t": CUT - 600, "px": [0.6, 0.4], "ba": [0.59, 0.61]},
                    {"k": "p", "c": "c1", "t": CUT - 120, "px": [0.62, 0.38]}])                 # a later row without `ba`
        self.assertNotIn("ba", mk)
        self.assertEqual(mk["px_t"], CUT - 120)

    def test_the_ask_survives_the_log_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            log = [{"k": "m", "c": "c1", "ev": EV, "mt": "moneyline", "line": None, "outs": ["Celtics", "Raptors"], "tok": ["t0", "t1"], "gst": GST},
                   {"k": "p", "c": "c1", "t": CUT - 300, "px": [0.6, 0.4], "ba": [0.59, 0.61]},
                   {"k": "r", "c": "c1", "rt": CUT - 200, "n": [0, 0], "lim": [False, False]}]
            H.write_log(d, "nba", CUT - 300, log)
            st, _ = H.replay(d, "nba", CUT + 60)
            mk = H.keyframe(st, EV, GST, CUT + 60)["mk"]["c1"]
            self.assertEqual((mk["ba"], mk["ba_t"], mk["px_t"]), ([0.59, 0.61], CUT - 300, CUT - 300))

    def test_px_hist_keeps_its_two_tuple_shape(self):
        st = state([{"k": "p", "c": "c1", "t": 5, "px": [0.6, 0.4], "ba": [0.59, 0.61]}])
        self.assertEqual(st.m["c1"]["px_hist"], [(5, [0.6, 0.4])])


def KF(ba=None, outs=("A", "B"), ba_t=CUT - 120, extra=None):
    """A keyframe with one moneyline market m1; ba False = the key is absent (a keyframe from before the capture)."""
    mk = {"outs": list(outs), "px": [0.55, 0.45], "px_t": CUT - 120}
    if ba is not False:
        mk["ba"], mk["ba_t"] = ba, ba_t
    mk.update(extra or {})
    return {"mk": {"m1": mk}}


def sf(side="A"):
    return {"side": side, "cid": "m1", "price": 0.55}


class PmAsk(unittest.TestCase):
    def test_outcome_zero_pays_the_best_ask(self):
        b, why = P.pm_ask(sf("A"), KF([0.27, 0.28]), CUT)
        self.assertEqual((b, why), ({"px": 0.28, "t": CUT - 120, "since_min": 2}, None))

    def test_outcome_one_pays_one_minus_the_best_bid(self):
        b, why = P.pm_ask(sf("B"), KF([0.27, 0.28]), CUT)
        self.assertEqual((b["px"], why), (0.73, None))                                            # the second token's own book: ask 0.73 (checked against the CLOB)

    def test_the_two_sides_cannot_sum_below_one(self):
        a, _ = P.pm_ask(sf("A"), KF([0.40, 0.45]), CUT)
        b, _ = P.pm_ask(sf("B"), KF([0.40, 0.45]), CUT)
        self.assertGreaterEqual(round(a["px"] + b["px"], 4), 1.0)

    def test_nothing_to_buy_is_no_ask_never_100c(self):
        self.assertEqual(P.pm_ask(sf("A"), KF([0.49, 1.0]), CUT), (None, "no_ask"))             # Gamma's own placeholder for an empty ask side
        self.assertEqual(P.pm_ask(sf("B"), KF([0.0, 0.02]), CUT), (None, "no_ask"))             # no bid on token 0: nothing to buy on token 1
        self.assertEqual(P.pm_ask(sf("A"), KF([0.0, 0.0]), CUT), (None, "no_ask"))

    def test_a_crossed_book_is_refused(self):
        self.assertEqual(P.pm_ask(sf("A"), KF([0.6, 0.5]), CUT), (None, "crossed_book"))

    def test_forward_only_a_keyframe_without_the_key_says_not_logged_and_infers_nothing(self):
        got = P.pm_ask(sf("A"), KF(False), CUT)                                                   # the displayed price 0.55 is right there and is not used
        self.assertEqual(got, (None, "not_logged"))

    def test_gamma_with_no_book_and_malformed_values(self):
        self.assertEqual(P.pm_ask(sf("A"), KF(None), CUT), (None, "gamma_no_book"))
        for bad in ([0.5], [0.5, None], ["0.5", "0.6"], [True, 0.6], "x", {}):
            self.assertEqual(P.pm_ask(sf("A"), KF(bad), CUT)[0], None, bad)
        self.assertEqual(P.pm_ask(sf("A"), KF([0.5, 0.6], ba_t=None), CUT), (None, "gamma_no_book"))

    def test_side_unmapped_and_no_market(self):
        self.assertEqual(P.pm_ask(sf("Z"), KF([0.5, 0.6]), CUT), (None, "side_unmapped"))
        self.assertEqual(P.pm_ask({"side": "A", "cid": "nope"}, KF([0.5, 0.6]), CUT), (None, "side_unmapped"))
        self.assertEqual(P.pm_ask(sf("A"), None, CUT), (None, "side_unmapped"))
        self.assertEqual(P.pm_ask(None, KF([0.5, 0.6]), CUT), (None, "side_unmapped"))

    def test_reads_stop_at_asof(self):
        self.assertEqual(P.pm_ask(sf("A"), KF([0.5, 0.6], ba_t=CUT + 1), CUT), (None, "after_asof"))
        self.assertEqual(P.pm_ask(sf("A"), KF([0.5, 0.6], ba_t=CUT), CUT)[0]["px"], 0.6)          # at the cut exactly is in

    def test_since_min_is_minutes_before_asof(self):
        self.assertEqual(P.pm_ask(sf("A"), KF([0.5, 0.6], ba_t=CUT - 900), CUT)[0]["since_min"], 15)
        self.assertEqual(P.pm_ask(sf("A"), KF([0.5, 0.6], ba_t=CUT - 20), CUT)[0]["since_min"], 0)

    def test_the_value_is_arithmetic_on_stored_numbers_only(self):
        b, _ = P.pm_ask(sf("B"), KF([0.123, 0.456]), CUT)
        self.assertEqual(b["px"], round(1 - 0.123, 4))


class OnTheCard(unittest.TestCase):
    NORMS = {"A": "home", "B": "away"}

    def v2(self, kf, **kw):
        return P.market_v2("nba", "ml", market(**kw), [], {}, kf, CUT, self.NORMS)[0]

    def test_a_pick_carries_pm_ask_beside_pm_and_never_inside_exec(self):
        v2 = self.v2(KF([0.54, 0.56]))
        self.assertEqual(v2["pm_ask"], {"px": 0.56, "t": CUT - 120, "since_min": 2})
        self.assertNotIn("pm_ask_why", v2)
        self.assertNotIn("pm_ask", v2["exec"])
        self.assertEqual(v2["pm"]["kind"], "displayed")                                           # the displayed price is a different key and still says so

    def test_a_pick_without_a_logged_ask_has_null_and_the_reason(self):
        v2 = self.v2(KF(False))
        self.assertIsNone(v2["pm_ask"])
        self.assertEqual(v2["pm_ask_why"], "not_logged")

    def test_no_pick_has_no_ask_key(self):
        v2 = self.v2(KF([0.54, 0.56]), units=0)
        self.assertNotIn("pm_ask", v2)

    def test_the_ask_changes_no_tier_size_or_fair(self):
        with_ask, without = self.v2(KF([0.54, 0.56]), pts=0.4), self.v2(KF(False), pts=0.4)
        for k in ("tier", "shown_units", "shadow_units", "facts", "vs_fair", "conflict", "side", "price_src", "pm"):
            self.assertEqual(with_ask[k], without[k], k)

    def test_frozen_at_the_cut_a_live_build_reads_to_the_build_time(self):
        mk_late = KF([0.54, 0.56], ba_t=CUT - 10)
        v2 = P.market_v2("nba", "ml", market(), [], {}, mk_late, CUT - 600, self.NORMS)[0]       # a live card built 10 min before the cut
        self.assertEqual((v2["pm_ask"], v2["pm_ask_why"]), (None, "after_asof"))

    def test_strip_removes_the_ask_with_the_block(self):
        card = {"markets": {"ml": {"v2": self.v2(KF([0.54, 0.56])), "sf": {}}}}
        self.assertNotIn("v2", P.strip_plays_v2(card)["markets"]["ml"])

    def test_the_card_without_the_block_is_byte_identical_with_or_without_ask_keys_in_the_keyframe(self):
        rows = T.proven("0xp") + T.proven("0xq")
        k = T.kf([("m1", 0, "0xp", 400), ("m1", 1, "0xq", 350), ("m1", 1, "0xu", 900), ("s1", 1, "0xp", 500)])
        k2 = copy.deepcopy(k)
        for m in k2["mk"].values():
            m["ba"], m["ba_t"] = [0.4, 0.45], k["cut"] - 90
        out = []
        for kk in (k, k2):
            with mock.patch.object(time, "time", return_value=T.CUT + 5):
                out.append(json.dumps(P.strip_plays_v2(C.card(copy.deepcopy(kk), T.ledger(rows), "nba", frozen=True)), separators=(",", ":")))
        self.assertEqual(out[0], out[1])

    def test_no_em_dash_in_the_new_files(self):
        for p in (os.path.join(ROOT, "scripts", "scan_pm_holders.py"), os.path.join(ROOT, "scripts", "sharps_v2", "plays_v2.py"), os.path.abspath(__file__)):
            with open(p, encoding="utf-8") as f:
                self.assertNotIn(chr(0x2014), f.read(), p)


if __name__ == "__main__":
    unittest.main()

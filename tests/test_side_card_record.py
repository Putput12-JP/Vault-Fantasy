"""Unit tests for scripts/grade_side_cards.py and scripts/benchmark_h2h.py: the grading rules of docs/sharp-card-prereg.md."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import grade_side_cards as G  # noqa: E402
import benchmark_h2h as H  # noqa: E402

GST = 1_800_000_000
CUT = GST - 900


def card(lock=None, sf=None, counts=True, sport="nba", group="spread"):
    m = {"lock_shadow": {"all": lock or {"side": None}, "fwd": {"side": None}}}
    if sf:
        m["sf"] = {"all": sf, "fwd": {"side": None, "units": 0}}
    return {"sport": sport, "ev": "nba-orl-uta-2026-11-11", "gst": GST, "cut": CUT,
            "test": {"counts": counts, "why_not": [] if counts else ["built after game start"]}, "markets": {group: m}}


LOCK = {"side": "Jazz", "cid": "c1", "line": -4.5, "outs": ["Magic", "Jazz"], "price": 0.515, "price_t": CUT - 60,
        "units_clean_ladder": 3}
FACT = {"c1": {"mt": "spreads", "line": -4.5, "outs": ["Magic", "Jazz"], "final": [1.0, 0.0]}}
CLOSES = {"games": {"nba|nba-orl-uta-2026-11-11": {"spreads": [{"line": -4.5, "outcomes": ["Magic", "Jazz"], "p": 0.52}]}}}


class Grade(unittest.TestCase):
    def test_loss_by_polymarket_resolution_with_clv(self):
        rows, wait = G.grade(card(LOCK), "nba/frozen/d/x.json", None, FACT, CLOSES, GST + 3600)
        self.assertEqual(wait, [])
        r, c = rows
        self.assertEqual((r["res"], r["flat"], r["units_pl"]), ("loss", -1.0, -3.0))
        self.assertEqual((c["kind"], c["of"]), ("close", r["key"]))
        self.assertAlmostEqual(c["close"], 0.48)                  # the Jazz side is outcomes[1]: 1 - p
        self.assertAlmostEqual(c["clv"], 0.48 - 0.515)

    def test_win_pays_one_over_price_minus_one(self):
        f = {"c1": {**FACT["c1"], "final": [0.0, 1.0]}}
        r = G.grade(card(LOCK), "k", None, f, CLOSES, GST + 3600)[0][0]
        self.assertAlmostEqual(r["flat"], 1 / 0.515 - 1, places=5)

    def test_half_resolution_is_a_push(self):
        f = {"c1": {**FACT["c1"], "final": [0.5, 0.5]}}
        self.assertAlmostEqual(G.grade(card(LOCK), "k", None, f, CLOSES, GST + 3600)[0][0]["flat"], 0.5 / 0.515 - 1, places=5)

    def test_push_pays_half_per_share(self):
        self.assertEqual(G.flat_profit([0.5, 0.5], 0, 0.5), ("push", 0.0))
        lab, v = G.flat_profit([0.5, 0.5], 1, 0.4)
        self.assertEqual(lab, "push")
        self.assertAlmostEqual(v, 0.25)
        self.assertEqual(G.flat_profit([1.0, 0.0], 0, 0.4)[0], "win")
        self.assertEqual(G.flat_profit([1.0, 0.0], 1, 0.4), ("loss", -1.0))

    def test_push_counts_in_n_and_units(self):
        f = {"c1": {**FACT["c1"], "final": [0.5, 0.5]}}
        rows = G.grade(card(LOCK), "k", None, f, CLOSES, GST + 3600)[0]
        s = G.summarize(rows, boot=False)
        self.assertEqual((s["n"], s["w"], s["l"], s["p"]), (1, 0, 0, 1))
        self.assertAlmostEqual(s["flat_roi"], 0.5 / 0.515 - 1, places=4)

    def test_stale_push_and_void_corrections(self):
        f = {"c1": {**FACT["c1"], "final": [0.5, 0.5]}}
        new = G.grade(card(LOCK), "k", None, f, CLOSES, GST + 3600)[0][0]
        self.assertTrue(G.push_flat_stale(dict(new, flat=0.0), new))
        self.assertFalse(G.push_flat_stale(new, new))
        void = {"status": "void", "res": None}
        self.assertTrue(G.void_regrade_ok(void, new))
        win = G.grade(card(LOCK), "k", None, FACT, CLOSES, GST + 3600)[0][0]
        self.assertFalse(G.void_regrade_ok(void, win))          # a replayed game decided win or loss stays void
        self.assertFalse(G.void_regrade_ok(new, new))

    def test_unresolved_waits(self):
        f = {"c1": {**FACT["c1"], "final": None}}
        rows, wait = G.grade(card(LOCK), "k", None, f, CLOSES, GST + 3600)
        self.assertEqual(rows, [])
        self.assertEqual(wait[0][1], "not resolved")

    def test_result_never_waits_for_a_close_and_a_late_close_still_lands(self):
        rows, wait = G.grade(card(LOCK), "k", None, FACT, {}, GST + 3600)
        self.assertEqual([r["kind"] for r in rows], ["result"])
        self.assertEqual(wait[0][1], "no close stored yet")
        s = G.summarize(rows)
        self.assertEqual((s["n"], s["no_close"], s["clv_n"]), (1, 1, 0))
        late = G.grade(card(LOCK), "k", None, FACT, CLOSES, GST + 30 * 86400)[0]   # weeks later, the close arrives
        closes = {r["of"]: r for r in late if r["kind"] == "close"}
        s = G.summarize(rows, closes=closes)
        self.assertEqual((s["no_close"], s["clv_n"]), (0, 1))

    def test_cfb_has_no_close_row(self):
        rows, wait = G.grade(card(LOCK, sport="cfb"), "k", None, FACT, CLOSES, GST + 3600)
        self.assertEqual(([r["kind"] for r in rows], wait), (["result"], []))

    def test_cbb_gets_a_close_row_when_stored_and_waits_when_not(self):
        cbb_closes = {"games": {"cbb|nba-orl-uta-2026-11-11": {"spreads": [{"line": -4.5, "outcomes": ["Magic", "Jazz"], "p": 0.52}]}}}
        rows, wait = G.grade(card(LOCK, sport="cbb"), "k", None, FACT, cbb_closes, GST + 3600)
        self.assertEqual(([r["kind"] for r in rows], wait), (["result", "close"], []))
        self.assertAlmostEqual(rows[1]["clv"], 0.48 - 0.515)
        rows, wait = G.grade(card(LOCK, sport="cbb"), "k", None, FACT, {}, GST + 3600)      # a CBB game with no close is never estimated
        self.assertEqual(([r["kind"] for r in rows], wait[0][1]), (["result"], "no close stored yet"))
        self.assertEqual(G.NO_CLOSES, {"cfb"})

    def test_stale_price_is_unpriced_and_kept_out_of_roi(self):
        lock = {**LOCK, "price_t": CUT - G.STALE_PRICE - 1}
        r = G.grade(card(lock), "k", None, FACT, CLOSES, GST + 3600)[0][0]
        self.assertEqual((r["status"], r["flat"], r["res"]), ("unpriced", None, "loss"))
        s = G.summarize([r])
        self.assertEqual((s["n"], s["unpriced"]), (0, 1))

    def test_close_needs_identical_outcome_list(self):
        flipped = {"games": {"nba|nba-orl-uta-2026-11-11": {"spreads": [{"line": -4.5, "outcomes": ["Jazz", "Magic"], "p": 0.5}]}}}
        self.assertIsNone(G.close_for(flipped, "nba", "nba-orl-uta-2026-11-11", "spread", -4.5, ["Magic", "Jazz"], "Jazz"))

    def test_sf_market_found_in_keyframe_when_card_has_no_cid(self):
        kf = {"mk": {"c1": {"mt": "spreads", "line": -4.5, "outs": ["Magic", "Jazz"], "px": [0.485, 0.515]},
                     "c2": {"mt": "spreads", "line": -6.5, "outs": ["Magic", "Jazz"], "px": [0.4, 0.6]}}}
        sf = {"side": "Jazz", "units": 2, "line": -4.5, "price": 0.515, "price_t": CUT - 60, "rung": "PRESS"}
        rows = [r for r in G.grade(card(sf=sf), "k", kf, FACT, CLOSES, GST + 3600)[0] if r["kind"] == "result"]
        self.assertEqual([(r["play"], r["cid"], r["units_pl"]) for r in rows if r["play"] != "solo"], [("sf", "c1", -2.0)])
        solo = [r for r in rows if r["play"] == "solo"]               # the cap shadow grades beside it (no wallet counts on this card: no cap)
        self.assertEqual([(r["units"], r["capped"]) for r in solo], [(2, False)])

    def test_record_reads_counted_cards_only(self):
        a = G.grade(card(LOCK), "a", None, FACT, CLOSES, GST + 3600)[0]
        b = G.grade(card(LOCK, counts=False), "b", None, FACT, CLOSES, GST + 3600)[0]
        rec = G.record(a + b, [card(LOCK), card(LOCK, counts=False)], 0)
        s = rec["sports"]["nba"]
        self.assertEqual(s["lock"]["all"]["spread"]["counted"]["n"], 1)
        self.assertEqual(s["lock"]["all"]["spread"]["all_cards"]["n"], 2)
        self.assertEqual(s["cards"]["not_counted_by_reason"], {"built after game start": 1})
        self.assertEqual(s["lock"]["all"]["spread"]["counted"]["clv_n"], 1)

    def test_unpriced_share_over_ten_percent_fails_data_quality(self):
        ml = {"c1": {"mt": "moneyline", "line": None, "outs": ["Magic", "Jazz"], "final": [1.0, 0.0]}}
        good = {**LOCK, "line": None}
        stale = {**good, "price_t": CUT - G.STALE_PRICE - 1}
        rows = []
        for i, lk in enumerate([good] * 8 + [stale] * 2):
            rows += G.grade(card(lk, group="ml"), f"c{i}", None, ml, {}, GST + 3600)[0]
        dq = G.record(rows, [], 0)["sports"]["nba"]["data_quality"]
        self.assertEqual((dq["counted_ml_locks"], dq["unpriced_share"], dq["fail"]), (10, 0.2, True))

    def test_result_and_close_rows_save_and_load(self):
        import tempfile
        rows = G.grade(card(LOCK), "nba/frozen/d/x.json", None, FACT, CLOSES, GST + 3600)[0]
        self.assertEqual([r["kind"] for r in rows], ["result", "close"])
        with tempfile.TemporaryDirectory() as d:
            G.append_rows(d, rows)                                      # every row kind carries gst for its month file
            self.assertEqual(sorted(G.load_rows(d)), sorted(r["key"] for r in rows))

    def test_benchmark_list_variant_is_graded_and_compared(self):
        sf = {"side": "Jazz", "units": 2, "line": -4.5, "price": 0.515, "price_t": CUT - 60, "cid": "c1", "outs": ["Magic", "Jazz"]}
        c = card(LOCK)
        c["markets"]["spread"]["sf"] = {"all": {"side": None, "units": 0}, "sfx": sf}
        rows = [r for r in G.grade(c, "k", None, FACT, CLOSES, GST + 3600)[0] if r["kind"] == "result"]
        self.assertIn(("sf", "sfx", -2.0), [(r["play"], r["variant"], r["units_pl"]) for r in rows])
        rec = G.record(rows, [c], 0)["sports"]["nba"]
        self.assertEqual(rec["sf"]["sfx"]["spread"]["all_cards"]["n"], 1)
        h = H.h2h([], rows, 0)["sports"]["nba"]["spread"]
        self.assertEqual((h["vault_sfx"]["n"], h["vault_shown_size"]["n"]), (1, 0))

    def test_open_plays_list_locked_unsettled_plays_only(self):
        c = card(LOCK)
        c["markets"]["spread"]["sf"] = {"all": {"side": "Jazz", "units": 2, "line": -4.5, "price": 0.515, "price_t": CUT - 60, "cid": "c1",
                                                "outs": ["Magic", "Jazz"]}}
        todo = [("nba/frozen/d/x.json", c, None)]
        got = G.open_plays(todo, set(), GST + 3600)
        self.assertEqual(sorted((r["play"], r["side"], r["units"]) for r in got), [("lock", "Jazz", 3), ("sf", "Jazz", 2)])
        graded = {"nba/frozen/d/x.json|spread|all|sf", "nba/frozen/d/x.json|spread|all|lock"}
        self.assertEqual(G.open_plays(todo, graded, GST + 3600), [])                 # settled: gone from the open list
        self.assertEqual(G.open_plays(todo, set(), GST + 8 * 86400), [])             # older than 7 days: dropped
        c["test"]["counts"] = False
        self.assertEqual([r["play"] for r in G.open_plays(todo, set(), GST + 3600)], ["sf"])   # a lock that does not count is not listed

    def test_steady_price_confirmed_by_a_later_read_is_priced(self):
        import gzip, json, tempfile
        stale = {**LOCK, "price_t": CUT - 4 * 3600}                     # logged 4h before the lock, never changed after
        r = G.grade(card(stale), "k", None, FACT, CLOSES, GST + 3600)[0][0]
        self.assertEqual(r["status"], "unpriced")
        with tempfile.TemporaryDirectory() as d:
            day = __import__("datetime").datetime.fromtimestamp(CUT, __import__("datetime").timezone.utc).strftime("%Y-%m-%d")
            os.makedirs(os.path.join(d, "nba", "log", day))
            def cyc(name, t, err=None):
                with gzip.open(os.path.join(d, "nba", "log", day, name + ".jsonl.gz"), "wt") as f:
                    for row in ({"k": "r", "c": "c1", "rt": t + 5}, {"k": "cyc", "t": t, "ok": True, "price_err": err}):
                        f.write(json.dumps(row) + "\n")
            cyc("a", CUT - 300)                                           # a good read 5 min before the lock
            cyc("b", CUT - 120, err="gamma down")                         # a later cycle whose price read failed: not a confirmation
            cyc("c", CUT + 60)                                            # after the lock: never used
            conf = G.price_confirmations(d, "nba", {"c1"}, CUT - G.STALE_PRICE, CUT)
        self.assertEqual([t for t, _ in conf["c1"]], [CUT - 300])
        r = G.grade(card(stale), "k", None, FACT, CLOSES, GST + 3600, conf)[0][0]
        self.assertEqual((r["status"], r["price_t"], r["flat"]), ("graded", CUT - 300, -1.0))
        self.assertEqual(r["price_t_src"], "confirmed by a later unchanged read")

    def test_no_confirmation_stays_unpriced(self):
        stale = {**LOCK, "price_t": CUT - 4 * 3600}
        conf = {"c1": [(CUT - 3600, CUT - 3595)]}                         # a read, but more than 30 min before the lock
        self.assertEqual(G.grade(card(stale), "k", None, FACT, CLOSES, GST + 3600, conf)[0][0]["status"], "unpriced")

    def test_bootstrap_is_seeded(self):
        xs = [1.0, -1.0, 0.9, -1.0, 0.5]
        self.assertEqual(G.boot_ci(xs), G.boot_ci(xs))
        self.assertIsNone(G.boot_ci([1.0]))


class WalletPush(unittest.TestCase):
    MK = {"c1": {"slug": "cbb-aaa-bbb-2026-11-15", "outs": ["A", "B"]}}

    def row(self, res, pnl, oi=0):
        return {"cid": "c1", "oi": oi, "mt": "moneyline", "stake": 100.0, "pnl": pnl, "settled_at": 5, "avg": 0.5, "res": res}

    def test_wallet_push_is_not_a_win_or_loss(self):
        import build_side_cards as B
        for pnl in (12.5, -7.0, 0.0):
            ps = B.positions([self.row("push", pnl)], self.MK)
            self.assertEqual(ps[0]["res"], "push")
        self.assertEqual(B.positions([self.row("win", 5.0)], self.MK)[0]["res"], "win")
        self.assertEqual(B.positions([self.row("loss", -5.0)], self.MK)[0]["res"], "loss")
        b = B.book([self.row("push", 12.5)], 10, self.MK)
        self.assertEqual((b["w"], b["l"], b["p"], b["n"]), (0, 0, 1, 0))


class ShadowRules(unittest.TestCase):
    """scripts/sf_shadows.py: only / two / seas, shadows of the shown size registered 2026-11-16."""
    SF = {"side": "Jazz", "units": 2, "line": -4.5, "price": 0.515, "price_t": CUT - 60, "rung": "PRESS", "cid": "c1"}

    def market(self, mine, other):
        side = lambda proven, ns: {"all": {"counts": {"hc": 0, "sharp": proven}, "list": [{"w": str(i), "n": n} for i, n in enumerate(ns)]}}
        return {"sf": {"all": self.SF}, "sides": {"Jazz": side(*mine), "Magic": side(*other)}}

    def kept(self, mine, other):
        return sorted(r for r, p in G.SHD.shadow_plays(self.market(mine, other)).items() if p["side"])

    def test_no_proven_wallet_for_keeps_nothing(self):
        self.assertEqual(self.kept((0, []), (0, [])), [])

    def test_one_thin_proven_wallet_is_sharps_only(self):
        self.assertEqual(self.kept((1, [8]), (0, [])), ["only"])

    def test_two_seasoned_wallets_pass_every_rule(self):
        self.assertEqual(self.kept((2, [40, 25]), (0, [])), ["only", "seas", "two"])

    def test_proven_wallet_against_blocks_only_and_two(self):
        self.assertEqual(self.kept((2, [40, 25]), (1, [8])), ["seas"])     # the wallet against is thin, so `seas` does not count it
        self.assertEqual(self.kept((2, [40, 25]), (1, [30])), [])

    def test_no_shown_size_gives_no_play_and_missing_sf_gives_none(self):
        m = self.market((2, [40, 25]), (0, []))
        m["sf"]["all"] = {"side": None, "units": 0}
        self.assertEqual({p["reason"] for p in G.SHD.shadow_plays(m).values()}, {"no_shown_size"})
        self.assertIsNone(G.SHD.shadow_plays({"sides": {}}))

    def test_graded_beside_the_shown_size_and_flagged_in_sample(self):
        for cut, flag in ((G.SHD.REGISTERED_T - 1, True), (G.SHD.REGISTERED_T, False)):
            c = card(sf=self.SF)
            c["cut"], c["gst"] = cut, cut + 900
            sf = dict(self.SF, price_t=cut - 60)
            c["markets"]["spread"] = dict(self.market((2, [40, 25]), (0, [])), sf={"all": sf}, lock_shadow={"all": {"side": None}})
            rows = [r for r in G.grade(c, "k", None, FACT, {}, cut + 9000)[0] if r["kind"] == "result"]
            by = {r["play"]: r for r in rows}
            self.assertEqual(sorted(by), ["only", "seas", "sf", "solo", "two"])
            self.assertEqual({by[k]["units_pl"] for k in ("sf", "only", "two", "seas")}, {-2.0})
            self.assertEqual((by["two"]["in_sample"], by["two"]["proven_for"]), (flag, 2))
            rec = G.record(rows, [c], 0)["sports"]["nba"]
            self.assertEqual((rec["two"]["all"]["spread"]["all_cards"]["n"], rec["two"]["all"]["spread"]["forward"]["n"]), (1, 0 if flag else 1))

    def test_shadows_are_never_open_plays(self):
        c = card(sf=self.SF)
        c["markets"]["spread"] = dict(self.market((2, [40, 25]), (0, [])), lock_shadow={"all": {"side": None}})
        self.assertEqual([p["play"] for p in G.open_plays([("k", c, None)], {}, GST)], ["sf"])

    def test_open_shadow_lists_only_shadows(self):
        c = card(sf=self.SF)
        c["markets"]["spread"] = dict(self.market((2, [40, 25]), (0, [])), lock_shadow={"all": {"side": None}})
        got = G.open_plays([("k", c, None)], {}, GST, shadows=True)
        self.assertTrue(all(p["play"] in G.SHADOWS for p in got))     # never the shown size
        self.assertNotIn("sf", [p["play"] for p in got])
        self.assertEqual(G.open_plays([("k", c, None)], {"k|spread|all|sf"}, GST), [])   # the shown-size list is unchanged


class Benchmark(unittest.TestCase):
    def test_american_odds_to_price(self):
        self.assertAlmostEqual(H.american_to_price(128), 100 / 228)
        self.assertAlmostEqual(H.american_to_price(-150), 0.6)
        self.assertIsNone(H.american_to_price(None))

    def test_commit_at_or_before_the_cut(self):
        commits = [{"sha": "a", "t": CUT - 600}, {"sha": "b", "t": CUT}, {"sha": "c", "t": CUT + 1}]
        self.assertEqual(H.commit_before(commits, CUT)["sha"], "b")
        self.assertIsNone(H.commit_before(commits, CUT - 3 * 3600))   # nothing in the lookback window

    def test_game_entry_found_by_slug(self):
        j = {"NBA": {"orl_uth": {"away": "Magic", "home": "Jazz", "positions": [{"slug": "nba-orl-uta-2026-11-11-spread-away-4pt5"}]},
                     "was_ind": {"away": "Wizards", "home": "Pacers", "positions": [{"slug": "nba-was-ind-2026-11-11"}]}}}
        key, g = H.game_entry(j, "nba", "nba-orl-uta-2026-11-11")
        self.assertEqual((key, g["home"]), ("orl_uth", "Jazz"))

    def test_pick_mapped_to_polymarket_market(self):
        markets = {"ml": {"mt": "moneyline", "line": None, "outs": ["Magic", "Jazz"], "final": [1.0, 0.0]},
                   "s45": {"mt": "spreads", "line": -4.5, "outs": ["Magic", "Jazz"], "final": [1.0, 0.0]},
                   "s65": {"mt": "spreads", "line": -6.5, "outs": ["Magic", "Jazz"], "final": [0.0, 1.0]},
                   "t": {"mt": "totals", "line": 229.5, "outs": ["Over", "Under"], "final": [0.0, 1.0]}}
        money = {"s45": {"Jazz": 9000.0}, "s65": {"Jazz": 100.0}}
        self.assertEqual(H.map_pick({"marketType": "ml", "team": "Magic"}, markets, money), ("ml", "Magic", "exact"))
        self.assertEqual(H.map_pick({"marketType": "total", "team": "Under 229.5"}, markets, money), ("t", "Under", "exact"))
        self.assertEqual(H.map_pick({"marketType": "spread", "team": "Jazz"}, markets, money), ("s45", "Jazz", "most_money_rung"))
        self.assertEqual(H.map_pick({"marketType": "total", "team": "Over 231.5"}, markets, money), (None, None, "no_market"))

    def test_at_cut_plays_are_the_headline_and_later_changes_are_flagged(self):
        g = {"sport": "nba", "ev": "nba-cle-nyk-2026-11-11", "gst": GST}
        mk = {"ml": {"mt": "moneyline", "line": None, "outs": ["Cavaliers", "Knicks"], "final": [1.0, 0.0]},
              "s": {"mt": "spreads", "line": -3.5, "outs": ["Knicks", "Cavaliers"], "final": [0.0, 1.0]}}
        money = {"s": {"Knicks": 5000.0}}
        arc = {"picks_at_cut": {"picks": [
            {"marketType": "ml", "team": "Cavaliers", "units": 2, "cancelled": False, "oddsLock": 150},
            {"marketType": "spread", "team": "Knicks", "units": 1, "cancelled": False, "oddsLock": -110},
            {"marketType": "ml", "team": "Knicks", "units": 0, "cancelled": False, "oddsLock": -194}]}}
        fin = {"picks": [
            {"marketType": "ml", "team": "Cavaliers", "units": 0, "cancelled": True, "outcome": "WIN", "profit": 0},
            {"marketType": "spread", "team": "Knicks", "units": 1, "cancelled": False, "outcome": "LOSS", "profit": -1},
            {"marketType": "ml", "team": "Knicks", "units": 1, "cancelled": False, "outcome": "LOSS", "profit": -1, "oddsLock": -194}]}
        rows = {(r["set"], r["team"], r["group"]): r for r in H.play_rows(g, arc, fin, mk, money, 0)}
        cav = rows[("at_cut", "Cavaliers", "ml")]
        self.assertEqual((cav["res"], cav["cancelled_later"], cav["units_pl"]), ("win", True, 3.0))   # cancelled later, still graded
        spr = rows[("at_cut", "Knicks", "spread")]
        self.assertEqual((spr["res"], spr["res_mapped"], spr["flat"]), (None, "loss", None))          # no line: no priced result
        self.assertIn(("after_cut", "Knicks", "ml"), rows)                                            # sized up after the cut
        rec = H.h2h(list(rows.values()), [], 0)["sports"]["nba"]["ml"]
        self.assertEqual((rec["benchmark"]["n"], rec["benchmark_after_cut"]["n"], rec["benchmark_at_cut_cancelled_later"]), (1, 1, 1))

    def test_h2h_reads_card_results_and_skips_close_rows(self):
        rows = G.grade(card(LOCK), "nba/frozen/d/x.json", None, FACT, CLOSES, GST + 3600)[0]
        self.assertEqual([r["kind"] for r in rows], ["result", "close"])
        rec = H.h2h([], rows, 0)["sports"]["nba"]["spread"]
        self.assertEqual(rec["vault_lock"]["n"], 1)

    def test_unresolved_market_writes_nothing(self):
        g = {"sport": "nba", "ev": "e", "gst": GST}
        mk = {"ml": {"mt": "moneyline", "outs": ["A", "B"], "final": None}}
        arc = {"picks_at_cut": {"picks": [{"marketType": "ml", "team": "A", "units": 1, "oddsLock": 100}]}}
        self.assertEqual(H.play_rows(g, arc, {"picks": []}, mk, {}, 0), [])

    def test_real_play_rule(self):
        self.assertTrue(H.real_play({"units": 1, "cancelled": False}))
        self.assertFalse(H.real_play({"units": 0, "cancelled": False}))
        self.assertFalse(H.real_play({"units": 2, "cancelled": True}))


class SignalSlices(unittest.TestCase):
    def row(self, key, group, res, flat):
        return {"key": key, "card": "c1", "group": group, "variant": "all", "play": "sf", "status": "graded", "res": res, "flat": flat,
                "units": 1, "units_pl": flat, "sport": "nba", "kind": "result", "counts": False}

    def test_record_splits_by_signal_with_unknown(self):
        rows = [self.row("a", "ml", "win", 0.5), self.row("b", "spread", "loss", -1.0), self.row("c", "total", "win", 1.0)]
        sig = {("c1", "ml", "all"): {"limit": {"rising": True}, "ev": {"on": False}},
               ("c1", "spread", "all"): {"limit": {"rising": False}, "ev": {"on": None}}}
        s = G.signal_slices(rows, sig, {})
        self.assertEqual((s["limit_rising"]["yes"]["w"], s["limit_rising"]["no"]["l"], s["limit_rising"]["unknown"]["n"]), (1, 1, 1))
        self.assertEqual((s["ev_on"]["yes"]["n"], s["ev_on"]["no"]["n"], s["ev_on"]["unknown"]["n"]), (0, 1, 2))
        c = card(sf={"side": "Jazz", "units": 1, "line": -4.5, "price": 0.5, "cid": "c1", "outs": ["Magic", "Jazz"]})
        rec = G.record(rows, [c], 0, sig)["sports"]["nba"]["signals"]
        self.assertEqual(rec["sf"]["limit_rising"]["yes"]["n"], 1)
        self.assertNotIn("signals", G.record(rows, [c], 0)["sports"]["nba"])


if __name__ == "__main__":
    unittest.main()

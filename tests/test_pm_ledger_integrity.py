"""Sharps V3 ledger integrity: the start-time guard (scripts/pm_start_guard.py, fix_pm_ledger_start.py) and the one-sample-per-game
rule (scripts/pm_game_unit.py, build_side_cards.book, pm_clv_tiers.observations)."""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import build_pm_ledger as L  # noqa: E402
import build_side_cards as C  # noqa: E402
import fix_pm_ledger_start as FIX  # noqa: E402
import pm_clv_tiers as CT  # noqa: E402
import pm_game_unit as GU  # noqa: E402
import pm_pending_store as PS  # noqa: E402
import pm_start_guard as SG  # noqa: E402

GST = 1_800_000_000
H = 3600


class Guard(unittest.TestCase):
    def test_gst_agrees_or_is_earlier_keeps_gst(self):
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, GST), (GST, "ok", None))
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, GST + 20 * 60), (GST, "ok", None))      # gst earlier: harmless
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, GST - 5 * 60), (GST - 300, "ok", None))  # inside the tolerance: the earlier start, no flag
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H), (GST, "ok", None))                    # no kickoff known: trust gst

    def test_gst_later_than_the_kickoff_uses_the_kickoff(self):
        ko = GST - 29 * H
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, ko), (ko, "gst_late", None))
        self.assertEqual(SG.cutoff_for("nba", GST, GST + 5 * H, ko)[0], ko - SG.CUTOFF_SEC)

    def test_quarantine_rules(self):
        self.assertEqual(SG.effective_start("nba", GST, GST + 1 * H)[1:], ("quarantine", "closed_early"))
        self.assertEqual(SG.effective_start("nba", GST, GST - 3 * H)[1:], ("quarantine", "closed_early"))    # settled before the start
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, None, moved=True)[1:], ("quarantine", "gst_moved"))
        self.assertEqual(SG.effective_start("nba", None, GST)[1:], ("quarantine", "no_game_start"))
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, GST - 40 * H)[1:], ("quarantine", "kickoff_conflict"))
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, GST + 40 * H)[1:], ("quarantine", "kickoff_conflict"))
        # an independent kickoff resolves a moved start
        self.assertEqual(SG.effective_start("nba", GST, GST + 5 * H, GST, moved=True)[1], "ok")
        # the closed-early floor is measured from the START USED, so a late gst cannot hide a postponement
        self.assertEqual(SG.effective_start("nba", GST, GST - 28 * H, GST - 29 * H)[1:], ("quarantine", "closed_early"))

    def test_match_kickoff_names(self):
        ev = [{"date": "2026-01-24T00:30Z", "teams": ["Chicago Bulls", "Brooklyn Nets"]},
              {"date": "2026-01-24T02:00Z", "teams": ["Boston Celtics", "Miami Heat"]}]
        ko = SG.parse_iso("2026-01-24T00:30Z")
        self.assertEqual(SG.match_kickoff(["Bulls", "Nets"], ev), ko)                      # nicknames
        self.assertEqual(SG.match_kickoff(["Bulls", "Nets", "Over", "Under"], ev), ko)     # totals outcomes are ignored
        self.assertIsNone(SG.match_kickoff(["Bulls", "Celtics"], ev))                        # two teams from different games
        self.assertIsNone(SG.match_kickoff(["Bulls"], ev))
        col = [{"date": "2026-01-24T19:00Z", "teams": ["Connecticut Huskies", "Boston College Eagles"],
                "aliases": [["Connecticut Huskies", "Connecticut", "UConn", "Huskies", "CONN"],
                            ["Boston College Eagles", "Boston College", "Boston College", "Eagles", "BC"]]}]
        self.assertEqual(SG.match_kickoff(["UConn", "Boston College"], col), SG.parse_iso("2026-01-24T19:00Z"))   # school names
        dh = ev[:1] * 2                                                                      # doubleheader: two candidates, no guess
        self.assertIsNone(SG.match_kickoff(["Bulls", "Nets"], dh))

    def test_reader_caches_and_a_failed_read_is_no_kickoff(self):
        calls = []

        def fetch(sport, date):
            calls.append((sport, date))
            if date == "2026-01-23":
                raise OSError("down")
            return [{"date": "2026-01-25T00:00Z", "teams": ["Chicago Bulls", "Brooklyn Nets"]}] if date == "2026-01-25" else []
        r = SG.KickoffReader(fetch)
        self.assertEqual(r.kickoff("nba", "2026-01-24", ["Bulls", "Nets"]), SG.parse_iso("2026-01-25T00:00Z"))   # next day found
        self.assertIsNone(r.kickoff("nba", "2026-01-24", ["Bulls", "Hawks"]))
        self.assertEqual(len(calls), len(set(calls)))                                       # one read per sport and date
        self.assertIn(("nba", "2026-01-23"), r.failed)

    def test_source_gets_teams_from_the_sibling_market_for_a_total(self):
        markets = {"ml": {"slug": "nba-chi-bkn-2026-01-24", "mt": "moneyline", "outs": ["Bulls", "Nets"]},
                   "tot": {"slug": "nba-chi-bkn-2026-01-24-total-220pt5", "mt": "totals", "outs": ["Over", "Under"]}}
        r = SG.KickoffReader(lambda s, d: [{"date": "2026-01-24T00:30Z", "teams": ["Chicago Bulls", "Brooklyn Nets"]}] if d == "2026-01-24" else [])
        src = SG.KickoffSource(r, markets)
        ko = SG.parse_iso("2026-01-24T00:30Z")
        self.assertEqual(src.get(markets["tot"]), ko)
        self.assertEqual(src.get(markets["ml"]), ko)
        self.assertIsNone(src.get({"slug": "nba-x-y-2026-01-24-total-1", "mt": "totals", "outs": ["Over", "Under"]}))   # unknown event


def fact(**kw):
    f = {"slug": "nba-chi-bkn-2026-01-24", "mt": "moneyline", "line": None, "outs": ["Bulls", "Nets"], "gst": GST,
         "closed_at": GST + 4 * H, "final": [1.0, 0.0]}
    f.update(kw)
    return f


def buy(ts, oi=0, size=100, price=.5):
    return {"timestamp": ts, "type": "TRADE", "side": "BUY", "size": size, "usdc_size": size * price, "price": price,
            "outcome_index": oi, "transaction_hash": "0x%d" % ts}


class LedgerRows(unittest.TestCase):
    def test_in_play_fill_after_the_real_cutoff_is_not_a_holding(self):
        ko = GST - 29 * H
        fills = [buy(ko - 3600, size=100), buy(ko + 30 * 60, size=900)]                      # the second fill is in play
        old, _ = L.bet_rows("0xw", "0xc", fact(), fills, None)
        self.assertEqual(old[0]["sh"], 1000.0)                                               # what the ledger wrote before the guard
        rows, why = L.bet_rows("0xw", "0xc", fact(), fills, None, kickoff=ko)
        self.assertIsNone(why)
        self.assertEqual((rows[0]["sh"], rows[0]["ko"], rows[0]["gst"]), (100.0, ko, GST))
        self.assertNotIn("q", rows[0])

    def test_only_in_play_fills_write_no_row(self):
        ko = GST - 29 * H
        rows, why = L.bet_rows("0xw", "0xc", fact(), [buy(ko + 600)], None, kickoff=ko)
        self.assertEqual((rows, why), ([], "exited_or_no_pretip"))

    def test_src_is_judged_against_the_real_cutoff(self):
        ko = GST - 29 * H
        fs = ko + 3600                                                                       # picked after the real cutoff, before gst - 15 min
        self.assertEqual(L.bet_rows("0xw", "0xc", fact(), [buy(ko - 7200)], fs)[0][0]["src"], "forward")
        self.assertEqual(L.bet_rows("0xw", "0xc", fact(), [buy(ko - 7200)], fs, kickoff=ko)[0][0]["src"], "backfill")

    def test_quarantined_market_comes_back_tagged(self):
        rows, why = L.bet_rows("0xw", "0xc", fact(closed_at=GST - 3 * H), [buy(GST - 3600)], None)
        self.assertEqual((why, rows[0]["q"]), ("start_quarantine", "closed_early"))
        rows, why = L.bet_rows("0xw", "0xc", fact(), [buy(GST - 3600)], None, moved=True)
        self.assertEqual((why, rows[0]["q"]), ("start_quarantine", "gst_moved"))
        rows, why = L.bet_rows("0xw", "0xc", fact(), [buy(GST - 3600)], None, moved=True, kickoff=GST)
        self.assertIsNone(why)

    def test_a_totals_market_may_close_early_without_being_quarantined(self):
        # an Over on a line the game already passed resolves mid-game: 110 NFL and 119 CFB such totals closed under 2 h after a normal start
        tot = fact(mt="totals", outs=["Over", "Under"], slug="nba-chi-bkn-2026-01-24-total-100pt5", closed_at=GST + 1 * H)
        rows, why = L.bet_rows("0xw", "0xc", tot, [buy(GST - 3600)], None, closed_ref=None)
        self.assertIsNone(why)
        rows, why = L.bet_rows("0xw", "0xc", tot, [buy(GST - 3600)], None, closed_ref=GST + 1 * H)   # the event's moneyline also closed early
        self.assertEqual(why, "start_quarantine")
        ml = {"slug": "nba-chi-bkn-2026-01-24", "mt": "moneyline", "outs": ["Bulls", "Nets"], "closed_at": GST + 4 * H}
        src = SG.KickoffSource(SG.KickoffReader(lambda s, d: []), {"ml": ml, "tot": tot})
        self.assertEqual(src.closed_ref(tot), GST + 4 * H)                                   # totals borrow the moneyline close
        self.assertEqual(src.closed_ref(ml), GST + 4 * H)
        self.assertIsNone(SG.KickoffSource(SG.KickoffReader(lambda s, d: []), {"tot": tot}).closed_ref(tot))

    def test_a_normal_row_is_unchanged(self):
        rows, why = L.bet_rows("0xw", "0xc", fact(), [buy(GST - 3600)], None, kickoff=GST)
        self.assertNotIn("ko", rows[0])
        self.assertNotIn("q", rows[0])


class Repair(unittest.TestCase):
    def test_classify(self):
        ko = GST - 29 * H
        v = SG.effective_start("nba", GST, GST + 5 * H, ko)
        self.assertEqual(FIX.classify({"first": ko + 600, "last": ko + 600}, v), ("quarantine", "in_play_only"))
        self.assertEqual(FIX.classify({"first": ko - 1800, "last": ko + 600}, v), ("quarantine", "regrade"))
        self.assertEqual(FIX.classify({"first": ko - 9000, "last": ko - 8000, "exited": 0.0}, v), ("keep", None))
        self.assertEqual(FIX.classify({"first": ko - 9000, "last": ko - 8000, "exited": 5.0}, v), ("quarantine", "regrade"))
        self.assertEqual(FIX.classify({"first": 1, "last": 2}, SG.effective_start("nba", GST, GST + 1 * H)), ("quarantine", "closed_early"))
        self.assertEqual(FIX.classify({"first": 1, "last": 2}, SG.effective_start("nba", GST, GST + 5 * H)), ("keep", None))

    def test_apply_moves_rows_and_requeues_regrades(self):
        ko = GST - 29 * H
        root = tempfile.mkdtemp()
        os.makedirs(root + "/markets"), os.makedirs(root + "/bets/nba")
        mk = {"c1": fact(), "c2": fact(slug="nba-lal-bos-2026-01-24", outs=["Lakers", "Celtics"])}
        json.dump(mk, open(root + "/markets/nba.json", "w"))
        base = {"w": "0xw", "oi": 0, "sport": "nba", "mt": "moneyline", "gst": GST, "settled_at": GST + 4 * H, "stake": 50.0, "pnl": 10.0}
        rows = [dict(base, cid="c1", first=ko - 1800, last=ko + 600), dict(base, cid="c1", w="0xv", first=ko + 600, last=ko + 600),
                dict(base, cid="c2", first=GST - 7200, last=GST - 7000)]
        with open(root + "/bets/nba/2026-01.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        import datetime as dt
        iso = dt.datetime.fromtimestamp(ko, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        fetch = lambda s, d: [{"date": iso, "teams": ["Chicago Bulls", "Brooklyn Nets"]}] if d == "2026-01-24" else []
        dry = FIX.run(root, ["nba"], fetch, apply=False)
        self.assertEqual(dry["sports"]["nba"]["quarantine"], {"in_play_only": 1, "regrade": 1})
        self.assertEqual(len(open(root + "/bets/nba/2026-01.jsonl").read().splitlines()), 3)               # dry run wrote nothing
        st = FIX.run(root, ["nba"], fetch, apply=True)
        self.assertEqual(st["requeued"], 1)
        kept = [json.loads(l) for l in open(root + "/bets/nba/2026-01.jsonl")]
        self.assertEqual([r["cid"] for r in kept], ["c2"])
        quar = [json.loads(l) for l in open(root + "/quarantine/nba.jsonl")]
        self.assertEqual(sorted(r["q"] for r in quar), ["in_play_only", "regrade"])
        self.assertEqual(PS.load_pending(root), {"0xw": {"c1": {"fills": None}}})

    def test_apply_keeps_sharded_pending_entries(self):
        ko = GST - 29 * H
        root = tempfile.mkdtemp()
        os.makedirs(root + "/markets"), os.makedirs(root + "/bets/nba")
        mk = {"c1": fact(), "c2": fact(slug="nba-lal-bos-2026-01-24", outs=["Lakers", "Celtics"])}
        json.dump(mk, open(root + "/markets/nba.json", "w"))
        base = {"w": "0xw", "oi": 0, "sport": "nba", "mt": "moneyline", "gst": GST, "settled_at": GST + 4 * H, "stake": 50.0, "pnl": 10.0}
        rows = [dict(base, cid="c1", first=ko - 1800, last=ko + 600), dict(base, cid="c1", w="0xv", first=ko + 600, last=ko + 600),
                dict(base, cid="c2", first=GST - 7200, last=GST - 7000)]
        with open(root + "/bets/nba/2026-01.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        PS.save_pending(root, {"0xother": {"cx": {"fills": [{"p": 1}]}}})       # shards only, no legacy pending.json
        import datetime as dt
        iso = dt.datetime.fromtimestamp(ko, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        fetch = lambda s, d: [{"date": iso, "teams": ["Chicago Bulls", "Brooklyn Nets"]}] if d == "2026-01-24" else []
        st = FIX.run(root, ["nba"], fetch, apply=True)
        self.assertEqual(st["requeued"], 1)
        self.assertEqual(PS.load_pending(root), {"0xother": {"cx": {"fills": [{"p": 1}]}}, "0xw": {"c1": {"fills": None}}})
        self.assertFalse(os.path.exists(root + "/pending.json"))


def mk_markets():
    return {"ml": {"slug": "nba-chi-bkn-2026-01-24", "mt": "moneyline", "outs": ["Bulls", "Nets"]},
            "sp1": {"slug": "nba-chi-bkn-2026-01-24-spread-home-3pt5", "mt": "spreads", "outs": ["Bulls", "Nets"]},
            "sp2": {"slug": "nba-chi-bkn-2026-01-24-spread-home-5pt5", "mt": "spreads", "outs": ["Bulls", "Nets"]},
            "tot1": {"slug": "nba-chi-bkn-2026-01-24-total-220pt5", "mt": "totals", "outs": ["Over", "Under"]},
            "tot2": {"slug": "nba-chi-bkn-2026-01-24-total-225pt5", "mt": "totals", "outs": ["Over", "Under"]}}


def r(w, cid, oi, res="win", stake=100.0, mt="moneyline", ev_suffix="", avg=.5, settled=GST, hedged=False):
    pnl = stake if res == "win" else -stake
    return {"w": w, "cid": cid, "oi": oi, "mt": mt, "res": res, "stake": stake, "pnl": pnl, "avg": avg, "settled_at": settled,
            "gst": GST, "src": "backfill", "hedged": hedged, "split": False}


class FlagOn(unittest.TestCase):
    """PM_GAME_LEVEL_RECORDS=1 for the tests that exercise game-level counting."""
    def setUp(self):
        self._old = os.environ.get("PM_GAME_LEVEL_RECORDS")
        os.environ["PM_GAME_LEVEL_RECORDS"] = "1"

    def tearDown(self):
        if self._old is None:
            os.environ.pop("PM_GAME_LEVEL_RECORDS", None)
        else:
            os.environ["PM_GAME_LEVEL_RECORDS"] = self._old


class GameUnit(FlagOn):
    def flagged(self, rows):
        GU.mark_cross_hedged(rows, mk_markets(), C.event_of)
        return {(x["cid"], x["oi"]) for x in rows if x.get("xh")}

    def test_a_clean_ladder_is_not_hedged(self):
        rows = [r("w", "ml", 0), r("w", "sp1", 0, mt="spreads"), r("w", "sp2", 0, mt="spreads"), r("w", "tot1", 0, mt="totals"), r("w", "tot2", 0, mt="totals")]
        self.assertEqual(self.flagged(rows), set())

    def test_both_teams_across_moneyline_and_spread_contradict(self):
        rows = [r("w", "ml", 1), r("w", "sp1", 0, mt="spreads"), r("w", "tot1", 0, mt="totals")]
        self.assertEqual(self.flagged(rows), {("ml", 1), ("sp1", 0)})                        # the total is a different group: it still counts

    def test_over_and_under_at_different_lines_contradict(self):
        rows = [r("w", "tot1", 0, mt="totals"), r("w", "tot2", 1, mt="totals"), r("w", "ml", 0)]
        self.assertEqual(self.flagged(rows), {("tot1", 0), ("tot2", 1)})

    def test_other_wallets_and_other_games_do_not_mix(self):
        rows = [r("a", "ml", 0), r("b", "sp1", 1, mt="spreads")]
        self.assertEqual(self.flagged(rows), set())

    def test_game_units_collapse_a_ladder_to_one_result(self):
        mk = mk_markets()
        rows = [r("w", "ml", 0, "win"), r("w", "sp1", 0, "win", mt="spreads"), r("w", "sp2", 0, "loss", mt="spreads"), r("w", "tot1", 0, "win", mt="totals")]
        ps = C.positions(rows, mk)
        self.assertEqual(len(ps), 3)                                 # the two spread rungs on one side are already one position
        gu = GU.game_units(ps)
        self.assertEqual(len(gu), 1)
        self.assertEqual((gu[0]["stake"], gu[0]["pnl"], gu[0]["res"], gu[0]["legs"]), (400.0, 200.0, "win", 3))

    def test_book_counts_one_sample_per_game(self):
        mk = {}
        rows = []
        for g in range(6):                                          # six games, each a three-leg ladder, all won: old n was 18
            for k, mt in enumerate(("moneyline", "spreads", "totals")):
                cid = "g%d%s" % (g, mt)
                mk[cid] = {"slug": "nba-chi-bkn-2026-01-%02d%s" % (g + 1, "" if k == 0 else "-x%d" % k), "mt": mt, "outs": ["Over", "Under"] if mt == "totals" else ["Bulls", "Nets"]}
                rows.append(r("w", cid, 0, "win", mt=mt, settled=GST - 86400 * 30 + g))
        led = C.Ledger(rows, mk, {"w": GST - 86400 * 100}, [], GST - 3600)
        b = led.stats("w", GST)["all"]
        self.assertEqual((b["n"], b["w"], b["l"]), (6, 6, 0))
        self.assertTrue(b["proven"])
        # five games are not a record: the same wallet with five ladders is not proven although it has 15 rows
        led5 = C.Ledger(rows[:15], mk, {"w": GST - 86400 * 100}, [], GST - 3600)
        self.assertEqual(led5.stats("w", GST)["all"]["n"], 5)
        self.assertFalse(led5.stats("w", GST)["all"]["proven"])

    def test_cross_hedged_legs_leave_the_record_and_count_in_the_hedger_share(self):
        mk, rows = {}, []
        for g in range(8):
            for cid, oi, mt, outs in ((f"m{g}", 0, "moneyline", ["Bulls", "Nets"]), (f"s{g}", 1, "spreads", ["Bulls", "Nets"])):
                mk[cid] = {"slug": f"nba-chi-bkn-2026-01-{g + 1:02d}", "mt": mt, "outs": outs}
                rows.append(r("w", cid, oi, "win" if oi == 0 else "loss", mt=mt, settled=GST - 86400 * 30 + g))
        s = C.Ledger(rows, mk, {"w": GST - 86400 * 100}, [], GST - 3600).stats("w", GST)
        self.assertEqual(s["all"]["n"], 0)                          # every game contradicts: no record at all
        self.assertEqual(s["excluded"], "hedger")                   # and the share of hedged markets is 100%

    def test_clv_observation_is_one_per_game_and_skips_a_contradiction(self):
        mk = mk_markets()
        closes = {("ml", 0): .60, ("sp1", 0): .55, ("tot1", 0): .52}
        rows = [r("w", "ml", 0, avg=.50), r("w", "sp1", 0, mt="spreads", avg=.50), r("w", "tot1", 0, mt="totals", avg=.50, stake=200.0)]
        obs = CT.observations(rows, mk, closes, C.event_of)
        self.assertEqual(len(obs["w"]), 1)                           # was 3 (one per market type)
        self.assertAlmostEqual(obs["w"][0][1], (0.10 * 100 + 0.05 * 100 + 0.02 * 200) / 400)   # stake weighted
        rows.append(r("w", "tot2", 1, mt="totals", avg=.50))        # Under at another line: the totals contradict, ML and spread still count
        closes[("tot2", 1)] = .48
        obs = CT.observations(rows, mk, closes, C.event_of)
        self.assertAlmostEqual(obs["w"][0][1], (0.10 * 100 + 0.05 * 100) / 200)


class FlagOffKeepsRegisteredCounting(unittest.TestCase):
    """Default (flag off): the registered side-card test population is untouched (docs/sharp-card-prereg.md)."""
    def setUp(self):
        self._old = os.environ.pop("PM_GAME_LEVEL_RECORDS", None)

    def tearDown(self):
        if self._old is not None:
            os.environ["PM_GAME_LEVEL_RECORDS"] = self._old

    def test_default_is_off(self):
        self.assertFalse(GU.game_level())

    def test_book_counts_every_position_and_keeps_cross_hedged_legs(self):
        mk, rows = {}, []
        for g in range(6):
            for k, mt in enumerate(("moneyline", "spreads", "totals")):
                cid = "g%d%s" % (g, mt)
                mk[cid] = {"slug": "nba-chi-bkn-2026-01-%02d%s" % (g + 1, "" if k == 0 else "-x%d" % k), "mt": mt, "outs": ["Over", "Under"] if mt == "totals" else ["Bulls", "Nets"]}
                rows.append(r("w", cid, 0, "win", mt=mt, settled=GST - 86400 * 30 + g))
        b = C.Ledger(rows, mk, {"w": GST - 86400 * 100}, [], GST - 3600).stats("w", GST)["all"]
        self.assertEqual((b["n"], b["w"], b["l"]), (18, 18, 0))     # old per-position count
        mk2, rows2 = {}, []
        for g in range(8):
            for cid, oi, mt in ((f"m{g}", 0, "moneyline"), (f"s{g}", 1, "spreads")):
                mk2[cid] = {"slug": f"nba-chi-bkn-2026-01-{g + 1:02d}", "mt": mt, "outs": ["Bulls", "Nets"]}
                rows2.append(r("w", cid, oi, "win", mt=mt, settled=GST - 86400 * 30 + g))
        s = C.Ledger(rows2, mk2, {"w": GST - 86400 * 100}, [], GST - 3600).stats("w", GST)
        self.assertEqual(s["all"]["n"], 16)                          # contradicting legs still count, as before
        self.assertFalse(any(x.get("xh") for x in rows2))

    def test_clv_observation_is_one_per_game_and_market(self):
        mk = mk_markets()
        closes = {("ml", 0): .60, ("sp1", 0): .55, ("tot1", 0): .52}
        rows = [r("w", "ml", 0, avg=.50), r("w", "sp1", 0, mt="spreads", avg=.50), r("w", "tot1", 0, mt="totals", avg=.50, stake=200.0)]
        obs = CT.observations(rows, mk, closes, C.event_of)
        self.assertEqual(len(obs["w"]), 3)


if __name__ == "__main__":
    unittest.main()

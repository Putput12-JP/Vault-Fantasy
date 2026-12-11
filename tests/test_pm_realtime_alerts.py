"""Unit tests for scripts/pm_realtime_alerts.py (Polygon OrderFilled decoder + US book/Novig cross-check)."""
import json
import os
import tempfile
import unittest

from scripts import pm_realtime_alerts as rt


def _pad_addr(addr: str) -> str:
    return "0x" + addr.lower().removeprefix("0x").rjust(64, "0")


def _pad_u256(n: int) -> str:
    return f"{n:064x}"


def _make_log(
    maker: str,
    taker: str,
    maker_asset: int,
    taker_asset: int,
    maker_amt: int,
    taker_amt: int,
    fee: int = 0,
    tx_hash: str = "0x" + "1" * 64,
    block_num: int = 100,
    log_idx: int = 0,
    block_ts: int = 1_800_000_000,
) -> dict:
    return {
        "address": rt.CTF_EXCHANGE,
        "topics": [
            rt.ORDER_FILLED_TOPIC,
            "0x" + "a" * 64,
            _pad_addr(maker),
            _pad_addr(taker),
        ],
        "data": "0x" + "".join(_pad_u256(x) for x in (maker_asset, taker_asset, maker_amt, taker_amt, fee)),
        "transactionHash": tx_hash,
        "blockNumber": hex(block_num),
        "logIndex": hex(log_idx),
        "blockTimestamp": hex(block_ts),
    }


class TestPmRealtimeAlerts(unittest.TestCase):
    SHARP = "0x5268527977f700f9bf9b6d5cd843859e4e70135d"
    OTHER = "0x000000000000000000000000000000000000beef"
    TOKEN_ML = 12345678901234567890
    TOKEN_TOT = 98765432109876543210

    def test_decode_maker_buy_and_taker_buy(self):
        # Maker spends 500 USDC (asset 0) to buy 1000 shares -> 50c fill
        log1 = _make_log(self.SHARP, self.OTHER, 0, self.TOKEN_ML, 500_000_000, 1_000_000_000, 1_000_000)
        f1 = rt.decode_order_filled(log1)
        self.assertIsNotNone(f1)
        self.assertEqual(f1["buyer"], self.SHARP)
        self.assertEqual(f1["role"], "maker")
        self.assertEqual(f1["token_id"], str(self.TOKEN_ML))
        self.assertEqual(f1["usd"], 500.0)
        self.assertAlmostEqual(f1["fill_px"], 0.50, places=4)

        # Taker spends 300 USDC to buy 500 shares -> 60c fill
        log2 = _make_log(self.OTHER, self.SHARP, self.TOKEN_ML, 0, 500_000_000, 300_000_000)
        f2 = rt.decode_order_filled(log2)
        self.assertIsNotNone(f2)
        self.assertEqual(f2["buyer"], self.SHARP)
        self.assertEqual(f2["role"], "taker")
        self.assertEqual(f2["usd"], 300.0)
        self.assertAlmostEqual(f2["fill_px"], 0.60, places=4)

        # Non-USDC swap ignored
        log3 = _make_log(self.SHARP, self.OTHER, 111, 222, 500_000_000, 500_000_000)
        self.assertIsNone(rt.decode_order_filled(log3))

    def test_cross_check_venues_picks_best_and_enforces_line(self):
        # Pinnacle ML: away +100 (0.50), home -100 (0.50) -> fair = 0.50
        # DraftKings away +105 (0.4878 -> +1.22 pts), Novig ex_ml [0.515, 0.525] -> away ask 0.485 (+1.50 pts)
        game_q = {
            "t": 1_800_000_005,
            "start": 1_800_010_000,
            "books": {
                "Pinnacle": [[100, -100], [-3.5, -105, -105], [220.5, -105, -105], [5000, 5000, 5000], None, None, None],
                "DraftKings": [[105, -125], [-4.5, 110, -130], [220.5, -110, -110], None, None, None, None],
                "Novig": [None, None, None, None, [0.515, 0.525], [-3.5, 0.51, 0.52], [220.5, 0.50, 0.51]],
            },
        }
        xc_ml = rt.cross_check_venues(game_q, "ml", "away")
        self.assertIsNotNone(xc_ml)
        self.assertEqual(xc_ml["best_venue"], "Novig")
        self.assertAlmostEqual(xc_ml["edge_pts"], 1.5, places=2)
        self.assertEqual(xc_ml["us_best"]["book"], "DraftKings")

        # Spread: DraftKings is on -4.5 while Pinnacle is -3.5 -> DraftKings skipped, Novig -3.5 matches
        xc_sp = rt.cross_check_venues(game_q, "spread", "away", line=-3.5)
        self.assertIsNotNone(xc_sp)
        self.assertIsNone(xc_sp["us_best"])
        self.assertEqual(xc_sp["best_venue"], "Novig")
        self.assertAlmostEqual(xc_sp["edge_pts"], 1.0, places=2)

    def test_evaluate_logs_and_cli_mock_flow(self):
        now = 1_800_000_010
        beats = {
            self.SHARP: {
                "sports": {
                    "nba": {"wallet": self.SHARP, "sport": "nba", "name": "SharpOne", "clv_mean": 0.012, "clv_n": 180}
                }
            }
        }
        token_map = {
            str(self.TOKEN_ML): {
                "sport": "nba",
                "gk": "nba:310282",
                "ev": "nba-sas-mem-2026-12-11",
                "market": "ml",
                "side": "away",
                "side_label": "Spurs",
                "line": None,
                "start_ts": now + 3600,
            }
        }
        quotes = {
            "nba": {
                "nba:310282": {
                    "t": now - 5,
                    "start": now + 3600,
                    "books": {
                        "Pinnacle": [[100, -100], None, None, None, None, None, None],
                        "DraftKings": [[108, -128], None, None, None, None, None, None],
                    },
                }
            }
        }
        # 1. Valid $400 sharp BUY -> emits alert
        # 2. Small $100 sharp BUY -> skipped (< $250)
        # 3. Sharp SELL (other buys) -> skipped
        logs = [
            _make_log(self.SHARP, self.OTHER, 0, self.TOKEN_ML, 400_000_000, 800_000_000, tx_hash="0x" + "1" * 64, block_ts=now - 4),
            _make_log(self.SHARP, self.OTHER, 0, self.TOKEN_ML, 100_000_000, 200_000_000, tx_hash="0x" + "2" * 64, block_ts=now - 3),
            _make_log(self.OTHER, self.SHARP, 0, self.TOKEN_ML, 500_000_000, 1_000_000_000, tx_hash="0x" + "3" * 64, block_ts=now - 2),
        ]
        alerts = rt.evaluate_logs(logs, beats, token_map, quotes, now_ts=now)
        self.assertEqual(len(alerts), 1)
        a = alerts[0]
        self.assertEqual(a["wallet"], self.SHARP)
        self.assertEqual(a["best_venue"], "DraftKings")
        self.assertGreater(a["edge_pts"], 1.5)
        self.assertEqual(a["detect_latency_s"], 4.0)
        self.assertTrue(a["context_only"])

    def test_load_wallets_and_token_map_excludes_totals_by_default(self):
        with tempfile.TemporaryDirectory() as td:
            w_path = os.path.join(td, "wallets.json")
            t_path = os.path.join(td, "tokens.json")
            with open(w_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "sports": {
                            "nba": {
                                self.SHARP: {"name": "SharpOne", "rk": {"tier": "sharp", "n": 100, "post": 0.011}},
                                self.OTHER: {"name": "DullOne", "rk": {"tier": "dull", "n": 100, "post": -0.02}},
                            },
                            "cbb": {
                                self.SHARP: {"name": "CollegeOnly", "rk": {"tier": "sharp", "n": 50, "mean": 0.01}},
                            },
                        }
                    },
                    fh,
                )
            with open(t_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        str(self.TOKEN_ML): {"sport": "nba", "gk": "nba:1", "market": "ml", "side": "away"},
                        str(self.TOKEN_TOT): {"sport": "nba", "gk": "nba:1", "market": "total", "side": "over", "line": 220.5},
                    },
                    fh,
                )
            beats = rt.load_beats_wallets(w_path)
            self.assertIn(self.SHARP, beats)
            self.assertNotIn(self.OTHER, beats)
            self.assertIn("nba", beats[self.SHARP]["sports"])
            self.assertNotIn("cbb", beats[self.SHARP]["sports"])

            t_default = rt.load_token_map(t_path, include_totals=False)
            self.assertIn(str(self.TOKEN_ML), t_default)
            self.assertNotIn(str(self.TOKEN_TOT), t_default)

            t_all = rt.load_token_map(t_path, include_totals=True)
            self.assertIn(str(self.TOKEN_TOT), t_all)

    def test_evaluate_data_api_trades_and_discord_embed(self):
        now = 1_800_000_020
        beats = {
            self.SHARP: {
                "sports": {
                    "nba": {"wallet": self.SHARP, "sport": "nba", "name": "SharpOne", "clv_mean": 0.014, "clv_n": 240}
                }
            }
        }
        event_index = {
            "nba-sas-mem-2026-12-11": {
                "sport": "nba",
                "gk": "nba:310282",
                "ev": "nba-sas-mem-2026-12-11",
                "start_ts": now + 3600,
                "away_names": {"spurs", "san antonio spurs", "sas"},
                "home_names": {"grizzlies", "memphis grizzlies", "mem"},
                "away_abbr": "SAS",
                "home_abbr": "MEM",
            }
        }
        gamma_cache = {
            "nba-sas-mem-2026-12-11": {
                "0xcid_ml": {"market": "ml", "line": None, "outcomes": ["Spurs", "Grizzlies"]},
                "0xcid_tot": {"market": "total", "line": 226.5, "outcomes": ["Over", "Under"]},
            }
        }
        quotes = {
            "nba": {
                "nba:310282": {
                    "t": now - 5,
                    "start": now + 3600,
                    "books": {
                        "Pinnacle": [[100, -100], None, [226.5, -105, -105], None, None, None, None],
                        "DraftKings": [[108, -128], None, [226.5, -102, -118], None, None, None, None],
                    },
                }
            }
        }
        trades = {
            self.SHARP: [
                # Valid ML BUY >= $250
                {"timestamp": now - 8, "side": "BUY", "eventSlug": "nba-sas-mem-2026-12-11", "conditionId": "0xcid_ml", "outcome": "Spurs", "price": 0.49, "size": 1000, "transactionHash": "0xtx1", "asset": "111"},
                # Total BUY -> excluded by default
                {"timestamp": now - 6, "side": "BUY", "eventSlug": "nba-sas-mem-2026-12-11", "conditionId": "0xcid_tot", "outcome": "Over", "price": 0.50, "size": 1000, "transactionHash": "0xtx2", "asset": "222"},
                # SELL -> skipped
                {"timestamp": now - 4, "side": "SELL", "eventSlug": "nba-sas-mem-2026-12-11", "conditionId": "0xcid_ml", "outcome": "Spurs", "price": 0.49, "size": 1000, "transactionHash": "0xtx3", "asset": "111"},
            ]
        }
        seen = set()
        last_ts = {}
        alerts = rt.evaluate_data_api_trades(trades, beats, event_index, gamma_cache, quotes, now_ts=now, seen_keys=seen, last_ts_by_wallet=last_ts)
        self.assertEqual(len(alerts), 1)
        a = alerts[0]
        self.assertEqual(a["source"], "pm_data_api")
        self.assertEqual(a["best_venue"], "DraftKings")
        self.assertEqual(a["detect_latency_s"], 8.0)
        self.assertTrue(a["context_only"])
        self.assertEqual(last_ts[self.SHARP], now - 4)

        # Second pass with same trades -> deduped / watermarked to 0
        alerts2 = rt.evaluate_data_api_trades(trades, beats, event_index, gamma_cache, quotes, now_ts=now + 10, seen_keys=seen, last_ts_by_wallet=last_ts)
        self.assertEqual(len(alerts2), 0)

        # Discord payload checks: context-only label, no @everyone mentions
        emb = rt.format_discord_embed(a)
        self.assertEqual(emb["allowed_mentions"], {"parse": []})
        self.assertIn("[Context only]", emb["embeds"][0]["title"])
        self.assertIn("DraftKings", emb["embeds"][0]["description"])
        self.assertIn("Not a V2 Play or bet signal", emb["embeds"][0]["description"])


if __name__ == "__main__":
    unittest.main()

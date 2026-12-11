#!/usr/bin/env python3
"""Real-time Polygon OrderFilled watcher + US book / Novig cross-check for CLV-proven wallets.

Context-only research & execution collector (Audit Step 4):
  1. Loads NBA & NFL Polymarket wallets in the CLV "beats the close" tier (`rk.tier == "sharp"`).
  2. Polls Polygon JSON-RPC `eth_getLogs` for Polymarket CTF Exchange and NegRisk CTF Exchange
     `OrderFilled` events (zero third-party dependencies, stdlib-only).
  3. Filters to pre-game BUY fills >= $250 by tracked CLV-beats wallets on NBA/NFL ML and Spread
     markets (Totals excluded by default; negative CLV in audit).
  4. Immediately cross-checks the latest `data/book_tape` snapshot for Pinnacle no-vig fair,
     the five stored US sportsbooks (DraftKings, FanDuel, BetMGM, BetRivers, bet365), and Novig
     on the exact same line.
  5. Emits append-only JSONL alert rows only when a US book or Novig still offers a price at or
     near Pinnacle's fair (`edge_pts >= min_edge_pts`, default -0.5 pts), logging detection
     latency (`detect_latency_s`) so forward slippage can be measured honestly.

Context only: never modifies V2 Play/Watch/Passed gates, Top Reads, SM_GATE, or bet sizes.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

CTF_EXCHANGE = "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e"
NEGRISK_EXCHANGE = "0xc5d563a36ae78145c45a50134d48a1215220f80a"
EXCHANGES = (CTF_EXCHANGE, NEGRISK_EXCHANGE)
ORDER_FILLED_TOPIC = "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6"

USDC_DECIMALS = 1_000_000.0
DEFAULT_MIN_USD = 250.0
DEFAULT_MIN_EDGE_PTS = -0.5
CUT_SECS = 900
ALLOWED_SPORTS = frozenset(("nba", "nfl"))
US_BOOKS = ("DraftKings", "FanDuel", "BetMGM", "BetRivers", "bet365")


def amer_to_prob(odds: float | int | None) -> float | None:
    """Convert American odds to implied probability in (0, 1)."""
    if odds is None or not isinstance(odds, (int, float)) or odds == 0:
        return None
    if odds < 0:
        return (-odds) / (-odds + 100.0)
    return 100.0 / (odds + 100.0)


def prob_to_amer(prob: float | None) -> int | None:
    """Convert probability in (0, 1) to rounded American odds."""
    if prob is None or not (0.0 < prob < 1.0):
        return None
    if prob >= 0.5:
        return int(round(-100.0 * prob / (1.0 - prob)))
    return int(round(100.0 * (1.0 - prob) / prob))


def devig_two_way(am_a: float | int | None, am_b: float | int | None) -> tuple[float, float] | None:
    """Proportional devig for a two-way American-odds market."""
    pa = amer_to_prob(am_a)
    pb = amer_to_prob(am_b)
    if pa is None or pb is None or (pa + pb) <= 0:
        return None
    total = pa + pb
    return (pa / total, pb / total)


def _topic_addr(topic: str) -> str:
    """Extract lowercase 0x-prefixed 20-byte address from a 32-byte indexed topic."""
    h = topic.lower().removeprefix("0x").rjust(64, "0")
    return "0x" + h[-40:]


def decode_order_filled(log: dict[str, Any]) -> dict[str, Any] | None:
    """Decode a Polymarket CTF / NegRisk Exchange `OrderFilled` event log.

    Returns a normalized dict with buyer, seller, token_id, usd, shares, fill_px, tx_hash,
    block_number, log_index, block_ts (if present), or None if malformed or non-USDC fill.
    """
    topics = log.get("topics") or []
    if len(topics) < 4 or str(topics[0]).lower() != ORDER_FILLED_TOPIC:
        return None
    raw = str(log.get("data") or "").removeprefix("0x")
    if len(raw) < 64 * 5:
        return None
    try:
        words = [int(raw[i * 64 : (i + 1) * 64], 16) for i in range(5)]
    except ValueError:
        return None
    maker_asset, taker_asset, maker_amt, taker_amt, fee_amt = words
    maker = _topic_addr(str(topics[2]))
    taker = _topic_addr(str(topics[3]))

    if maker_asset == 0 and taker_asset != 0:
        # Maker paid USDC (asset 0) to BUY outcome shares (taker_asset)
        buyer = maker
        seller = taker
        token_id = str(taker_asset)
        usd = maker_amt / USDC_DECIMALS
        shares = taker_amt / USDC_DECIMALS
        role = "maker"
    elif taker_asset == 0 and maker_asset != 0:
        # Taker paid USDC (asset 0) to BUY outcome shares (maker_asset)
        buyer = taker
        seller = maker
        token_id = str(maker_asset)
        usd = taker_amt / USDC_DECIMALS
        shares = maker_amt / USDC_DECIMALS
        role = "taker"
    else:
        return None

    if shares <= 0 or usd <= 0:
        return None
    fill_px = usd / shares
    if not (0.0 < fill_px < 1.0):
        return None

    block_raw = log.get("blockNumber")
    block_num = int(block_raw, 16) if isinstance(block_raw, str) and block_raw.startswith("0x") else (int(block_raw) if block_raw is not None else None)
    idx_raw = log.get("logIndex")
    log_idx = int(idx_raw, 16) if isinstance(idx_raw, str) and idx_raw.startswith("0x") else (int(idx_raw) if idx_raw is not None else None)
    ts_raw = log.get("blockTimestamp")
    block_ts = int(ts_raw, 16) if isinstance(ts_raw, str) and ts_raw.startswith("0x") else (int(ts_raw) if ts_raw is not None else None)

    return {
        "order_hash": str(topics[1]).lower(),
        "buyer": buyer,
        "seller": seller,
        "role": role,
        "token_id": token_id,
        "usd": round(usd, 2),
        "shares": round(shares, 4),
        "fill_px": round(fill_px, 4),
        "fee_usd": round(fee_amt / USDC_DECIMALS, 4),
        "tx_hash": str(log.get("transactionHash") or "").lower(),
        "block_number": block_num,
        "log_index": log_idx,
        "block_ts": block_ts,
        "exchange": str(log.get("address") or "").lower(),
    }


def load_beats_wallets(path: str, sports: frozenset[str] = ALLOWED_SPORTS) -> dict[str, dict[str, Any]]:
    """Load CLV 'beats the close' (`rk.tier == 'sharp'`) wallets for NBA/NFL from wallets.json."""
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    by_sport = data.get("sports") if isinstance(data.get("sports"), dict) else data
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(by_sport, dict):
        return out
    for sp, wallets in by_sport.items():
        sp_l = str(sp).lower()
        if sp_l not in sports or not isinstance(wallets, dict):
            continue
        for addr, info in wallets.items():
            if not isinstance(info, dict):
                continue
            rk = info.get("rk") if isinstance(info.get("rk"), dict) else info
            tier = rk.get("tier")
            if tier != "sharp":
                continue
            addr_l = str(addr).lower()
            entry = {
                "wallet": addr_l,
                "sport": sp_l,
                "name": info.get("name_disp") or info.get("name") or addr_l[:10],
                "clv_mean": rk.get("post") if isinstance(rk.get("post"), (int, float)) else rk.get("mean"),
                "clv_n": rk.get("n"),
            }
            # Keep per-(wallet, sport) lookup and a sport-agnostic fast map
            out.setdefault(addr_l, {"sports": {}})
            out[addr_l]["sports"][sp_l] = entry
    return out


def load_token_map(path: str, include_totals: bool = False) -> dict[str, dict[str, Any]]:
    """Load mapping of Polymarket ERC-1155 token_id -> {sport, gk, ev, market, side, line, start_ts}.

    Supports either a flat dict `{token_id: {...}}` or a `live.json` file whose market sides
    carry `token_id`. Totals are excluded by default unless `include_totals=True`.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    out: dict[str, dict[str, Any]] = {}
    if isinstance(data, dict) and isinstance(data.get("games"), list):
        for gm in data["games"]:
            if not isinstance(gm, dict):
                continue
            sp = str(gm.get("sport") or "").lower()
            if sp not in ALLOWED_SPORTS:
                continue
            vault = gm.get("vault") if isinstance(gm.get("vault"), dict) else {}
            gk = vault.get("key")
            ev = gm.get("ev")
            start_ts = gm.get("gst") or vault.get("start")
            for mkt_name, mkt in (gm.get("markets") or {}).items():
                if mkt_name == "total" and not include_totals:
                    continue
                if mkt_name not in ("ml", "spread", "total"):
                    continue
                if not isinstance(mkt, dict):
                    continue
                for side_name, side_obj in (mkt.get("sides") or {}).items():
                    if not isinstance(side_obj, dict):
                        continue
                    tid = side_obj.get("token_id")
                    if not tid:
                        continue
                    out[str(tid)] = {
                        "sport": sp,
                        "gk": gk,
                        "ev": ev,
                        "market": mkt_name,
                        "side": str(side_obj.get("role") or side_name).lower(),
                        "side_label": side_name,
                        "line": side_obj.get("line") if side_obj.get("line") is not None else mkt.get("line"),
                        "start_ts": start_ts,
                    }
    elif isinstance(data, dict):
        for tid, meta in data.items():
            if not isinstance(meta, dict):
                continue
            sp = str(meta.get("sport") or "").lower()
            mkt_name = str(meta.get("market") or "").lower()
            if sp not in ALLOWED_SPORTS:
                continue
            if mkt_name == "total" and not include_totals:
                continue
            out[str(tid)] = {
                "sport": sp,
                "gk": meta.get("gk"),
                "ev": meta.get("ev"),
                "market": mkt_name,
                "side": str(meta.get("side") or "").lower(),
                "side_label": meta.get("side_label") or meta.get("side"),
                "line": meta.get("line"),
                "start_ts": meta.get("start_ts"),
            }
    return out


def load_latest_book_tape(tape_root: str, sport: str) -> dict[str, dict[str, Any]]:
    """Read the latest book_tape snapshot per game key (`gk`) for `sport`.

    Prefers `{tape_root}/{sport}/last.json` (compact O(1) snapshot maintained by the book tape),
    falling back to scanning the latest monthly `{YYYY-MM}.jsonl` file if `last.json` is absent.
    Returns `{gk: {"t": ts, "start": start_ts, "books": {book: payload}}}`.
    """
    latest_by_gk: dict[str, dict[str, Any]] = {}
    last_path = os.path.join(tape_root, sport, "last.json")
    if os.path.isfile(last_path):
        mtime = int(os.path.getmtime(last_path))
        with open(last_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            for k, val in data.items():
                if "|" not in k or not isinstance(val, list) or len(val) < 2:
                    continue
                gk, book = k.split("|", 1)
                start_ts, payload = val[0], val[1]
                if not isinstance(payload, list) or len(payload) < 7:
                    continue
                slot = latest_by_gk.setdefault(gk, {"t": mtime, "start": start_ts, "books": {}})
                slot["start"] = start_ts or slot["start"]
                slot["books"][book] = payload
        return latest_by_gk

    files = sorted(glob.glob(os.path.join(tape_root, sport, "[0-9][0-9][0-9][0-9]-[0-9][0-9].jsonl")))
    if not files:
        return {}
    with open(files[-1], "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            gk = rec.get("gk")
            book = rec.get("book")
            if not gk or not book:
                continue
            ts = rec.get("t")
            payload = [
                rec.get("ml"),
                rec.get("sp"),
                rec.get("tot"),
                rec.get("lim"),
                rec.get("ex_ml"),
                rec.get("ex_sp"),
                rec.get("ex_tot"),
            ]
            slot = latest_by_gk.setdefault(gk, {"t": ts, "start": rec.get("start"), "books": {}})
            if ts is not None and (slot["t"] is None or ts >= slot["t"]):
                slot["t"] = ts
            slot["start"] = rec.get("start") or slot["start"]
            slot["books"][book] = payload
    return latest_by_gk


def _same_line(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return True
    return abs(float(a) - float(b)) <= 0.01


def cross_check_venues(
    game_quotes: dict[str, Any] | None,
    market: str,
    side: str,
    line: float | None = None,
) -> dict[str, Any] | None:
    """Compare stored US books and Novig ask against Pinnacle no-vig fair on the same line.

    `side` must be 'away'/'home' (for ml/spread) or 'over'/'under' (for total).
    `line` for spread is the home spread convention used in `book_tape` (e.g. -3.5 when home is -3.5),
    or None to match Pinnacle's current line.
    """
    if not game_quotes or not isinstance(game_quotes.get("books"), dict):
        return None
    books = game_quotes["books"]
    pin = books.get("Pinnacle")
    if not isinstance(pin, list) or len(pin) < 7:
        return None

    pin_fair: float | None = None
    ref_line: float | None = line
    side_l = side.lower()

    if market == "ml":
        ml = pin[0]
        if not (isinstance(ml, list) and len(ml) >= 2):
            return None
        dv = devig_two_way(ml[0], ml[1])
        if dv is None:
            return None
        pin_fair = dv[0] if side_l == "away" else dv[1] if side_l == "home" else None
    elif market == "spread":
        sp = pin[1]
        if not (isinstance(sp, list) and len(sp) >= 3):
            return None
        pin_line = sp[0]
        if ref_line is not None and not _same_line(ref_line, pin_line):
            return None
        ref_line = pin_line
        dv = devig_two_way(sp[1], sp[2])
        if dv is None:
            return None
        pin_fair = dv[0] if side_l == "away" else dv[1] if side_l == "home" else None
    elif market == "total":
        tot = pin[2]
        if not (isinstance(tot, list) and len(tot) >= 3):
            return None
        pin_line = tot[0]
        if ref_line is not None and not _same_line(ref_line, pin_line):
            return None
        ref_line = pin_line
        dv = devig_two_way(tot[1], tot[2])
        if dv is None:
            return None
        pin_fair = dv[0] if side_l == "over" else dv[1] if side_l == "under" else None
    else:
        return None

    if pin_fair is None:
        return None

    us_best: dict[str, Any] | None = None
    for bk in US_BOOKS:
        row = books.get(bk)
        if not isinstance(row, list) or len(row) < 3:
            continue
        odds = None
        if market == "ml" and isinstance(row[0], list) and len(row[0]) >= 2:
            odds = row[0][0] if side_l == "away" else row[0][1]
        elif market == "spread" and isinstance(row[1], list) and len(row[1]) >= 3 and _same_line(row[1][0], ref_line):
            odds = row[1][1] if side_l == "away" else row[1][2]
        elif market == "total" and isinstance(row[2], list) and len(row[2]) >= 3 and _same_line(row[2][0], ref_line):
            odds = row[2][1] if side_l == "over" else row[2][2]
        px = amer_to_prob(odds)
        if px is None:
            continue
        edge_pts = round((pin_fair - px) * 100.0, 2)
        cand = {"book": bk, "odds": int(odds), "px": round(px, 4), "edge_pts": edge_pts}
        if us_best is None or cand["edge_pts"] > us_best["edge_pts"]:
            us_best = cand

    novig: dict[str, Any] | None = None
    nv_row = books.get("Novig")
    if isinstance(nv_row, list) and len(nv_row) >= 7:
        nv_px = None
        if market == "ml" and isinstance(nv_row[4], list) and len(nv_row[4]) >= 2:
            # ex_ml = [home_bid, home_ask]; away ask = 1 - home_bid
            nv_px = (1.0 - nv_row[4][0]) if side_l == "away" else nv_row[4][1]
        elif market == "spread" and isinstance(nv_row[5], list) and len(nv_row[5]) >= 3 and _same_line(nv_row[5][0], ref_line):
            nv_px = (1.0 - nv_row[5][1]) if side_l == "away" else nv_row[5][2]
        elif market == "total" and isinstance(nv_row[6], list) and len(nv_row[6]) >= 3 and _same_line(nv_row[6][0], ref_line):
            nv_px = nv_row[6][2] if side_l == "over" else (1.0 - nv_row[6][1])
        if nv_px is not None and 0.0 < nv_px < 1.0:
            novig = {
                "book": "Novig",
                "odds": prob_to_amer(nv_px),
                "px": round(nv_px, 4),
                "edge_pts": round((pin_fair - nv_px) * 100.0, 2),
                "pre_fee": True,
            }

    best_venue = None
    for cand in (us_best, novig):
        if cand is not None and (best_venue is None or cand["edge_pts"] > best_venue["edge_pts"]):
            best_venue = cand
    if best_venue is None:
        return None

    return {
        "pinnacle_fair": round(pin_fair, 4),
        "line": ref_line,
        "quote_ts": game_quotes.get("t"),
        "us_best": us_best,
        "novig": novig,
        "best_venue": best_venue["book"],
        "best_odds": best_venue["odds"],
        "best_px": best_venue["px"],
        "edge_pts": best_venue["edge_pts"],
    }


def evaluate_logs(
    logs: list[dict[str, Any]],
    beats_wallets: dict[str, dict[str, Any]],
    token_map: dict[str, dict[str, Any]],
    quotes_by_sport: dict[str, dict[str, dict[str, Any]]],
    *,
    now_ts: float | None = None,
    min_usd: float = DEFAULT_MIN_USD,
    min_edge_pts: float = DEFAULT_MIN_EDGE_PTS,
) -> list[dict[str, Any]]:
    """Filter raw Polygon `OrderFilled` logs into executable cross-book alert dicts."""
    now = time.time() if now_ts is None else float(now_ts)
    alerts: list[dict[str, Any]] = []
    seen_ids: set[tuple[str, int | None]] = set()

    for log in logs:
        fill = decode_order_filled(log)
        if fill is None or fill["usd"] < min_usd:
            continue
        dedup_key = (fill["tx_hash"], fill["log_index"])
        if fill["tx_hash"] and dedup_key in seen_ids:
            continue
        meta = token_map.get(fill["token_id"])
        if meta is None:
            continue
        sport = meta["sport"]
        w_rec = beats_wallets.get(fill["buyer"])
        if not w_rec or sport not in w_rec.get("sports", {}):
            continue
        start_ts = meta.get("start_ts")
        if start_ts is not None and now >= float(start_ts) - CUT_SECS:
            continue
        gk = meta.get("gk")
        game_q = (quotes_by_sport.get(sport) or {}).get(gk) if gk else None
        xc = cross_check_venues(game_q, meta["market"], meta["side"], meta.get("line"))
        if xc is None or xc["edge_pts"] < min_edge_pts:
            continue

        if fill["tx_hash"]:
            seen_ids.add(dedup_key)
        w_info = w_rec["sports"][sport]
        latency = round(now - fill["block_ts"], 2) if fill.get("block_ts") is not None else None
        alerts.append(
            {
                "detected_at": round(now, 2),
                "detect_latency_s": latency,
                "sport": sport,
                "gk": gk,
                "ev": meta.get("ev"),
                "market": meta["market"],
                "side": meta["side"],
                "side_label": meta.get("side_label"),
                "line": xc["line"],
                "wallet": fill["buyer"],
                "wallet_name": w_info.get("name"),
                "wallet_clv_mean": w_info.get("clv_mean"),
                "wallet_clv_n": w_info.get("clv_n"),
                "wallet_fill_usd": fill["usd"],
                "wallet_fill_px": fill["fill_px"],
                "wallet_role": fill["role"],
                "pinnacle_fair": xc["pinnacle_fair"],
                "us_best": xc["us_best"],
                "novig": xc["novig"],
                "best_venue": xc["best_venue"],
                "best_odds": xc["best_odds"],
                "best_px": xc["best_px"],
                "edge_pts": xc["edge_pts"],
                "quote_ts": xc["quote_ts"],
                "tx_hash": fill["tx_hash"],
                "block_number": fill["block_number"],
                "context_only": True,
            }
        )
    return alerts


def rpc_call(rpc_url: str, method: str, params: list[Any], timeout: float = 15.0) -> Any:
    """Perform a single JSON-RPC 2.0 POST call using urllib."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    req = urllib.request.Request(
        rpc_url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "vault-pm-realtime-alerts/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if "error" in payload:
        raise RuntimeError(f"RPC error ({method}): {payload['error']}")
    return payload.get("result")


def fetch_order_filled_logs(rpc_url: str, from_block: int, to_block: int) -> list[dict[str, Any]]:
    """Fetch `OrderFilled` logs across Polymarket CTF and NegRisk exchanges for [from_block, to_block]."""
    params = [
        {
            "fromBlock": hex(from_block),
            "toBlock": hex(to_block),
            "address": list(EXCHANGES),
            "topics": [ORDER_FILLED_TOPIC],
        }
    ]
    res = rpc_call(rpc_url, "eth_getLogs", params)
    return res if isinstance(res, list) else []


def append_jsonl(path: str, rows: list[dict[str, Any]]) -> None:
    """Append alert rows to a JSONL file, creating parent directories if needed."""
    if not rows:
        return
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, separators=(",", ":")) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Real-time Polygon OrderFilled watcher + US book/Novig cross-check.")
    ap.add_argument("--rpc-url", default=os.environ.get("POLYGON_RPC_URL", ""), help="Polygon JSON-RPC HTTPS endpoint")
    ap.add_argument("--wallets", required=True, help="Path to wallets.json (or pm_clv_tiers JSON)")
    ap.add_argument("--token-map", required=True, help="Path to token_id map JSON or live.json")
    ap.add_argument("--book-tape", default="data/book_tape", help="Root directory of data/book_tape")
    ap.add_argument("--out", default="data/pm_realtime_alerts.jsonl", help="Append-only JSONL output path")
    ap.add_argument("--min-usd", type=float, default=DEFAULT_MIN_USD, help="Minimum fill USD notional (default 250)")
    ap.add_argument("--min-edge-pts", type=float, default=DEFAULT_MIN_EDGE_PTS, help="Min pts vs Pinnacle fair (default -0.5)")
    ap.add_argument("--include-totals", action="store_true", help="Include Totals (excluded by default)")
    ap.add_argument("--lookback-blocks", type=int, default=25, help="Initial Polygon block lookback (~50s)")
    ap.add_argument("--poll-seconds", type=float, default=6.0, help="Polling interval when not using --once")
    ap.add_argument("--once", action="store_true", help="Run a single poll iteration and exit")
    ap.add_argument("--dry-run", action="store_true", help="Print alerts to stdout without writing --out")
    ap.add_argument("--mock-logs", default="", help="Optional JSON file of mock eth_getLogs entries (skips RPC)")
    args = ap.parse_args(argv)

    beats = load_beats_wallets(args.wallets)
    tmap = load_token_map(args.token_map, include_totals=args.include_totals)
    quotes = {sp: load_latest_book_tape(args.book_tape, sp) for sp in ALLOWED_SPORTS}

    if args.mock_logs:
        with open(args.mock_logs, "r", encoding="utf-8") as fh:
            raw_logs = json.load(fh)
        alerts = evaluate_logs(raw_logs, beats, tmap, quotes, min_usd=args.min_usd, min_edge_pts=args.min_edge_pts)
        if args.dry_run:
            for a in alerts:
                print(json.dumps(a))
        else:
            append_jsonl(args.out, alerts)
        return 0

    if not args.rpc_url:
        print("Error: --rpc-url or POLYGON_RPC_URL is required unless --mock-logs is given.", file=sys.stderr)
        return 2

    last_block: int | None = None
    while True:
        try:
            head_hex = rpc_call(args.rpc_url, "eth_blockNumber", [])
            head = int(head_hex, 16)
            from_blk = max(0, head - args.lookback_blocks) if last_block is None else last_block + 1
            if from_blk <= head:
                logs = fetch_order_filled_logs(args.rpc_url, from_blk, head)
                quotes = {sp: load_latest_book_tape(args.book_tape, sp) for sp in ALLOWED_SPORTS}
                alerts = evaluate_logs(logs, beats, tmap, quotes, min_usd=args.min_usd, min_edge_pts=args.min_edge_pts)
                if args.dry_run:
                    for a in alerts:
                        print(json.dumps(a))
                else:
                    append_jsonl(args.out, alerts)
                last_block = head
        except (urllib.error.URLError, RuntimeError, ValueError) as exc:
            print(f"[pm_realtime_alerts] poll error: {exc}", file=sys.stderr)
        if args.once:
            break
        time.sleep(max(1.0, args.poll_seconds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

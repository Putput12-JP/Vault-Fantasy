#!/usr/bin/env python3
"""One sample per wallet per game (Sharps V3 ledger integrity, finding 2). Pure functions, no I/O.

The ledger writes one row per wallet x full-game condition x outcome. A wallet that ladders a game (moneyline + a spread rung or two
+ a total) has 3 to 5 rows on it, and any record, n threshold or win rate that counts rows counts that game 3 to 5 times. This module
holds the two rules every wallet record uses instead (build_pm_wallets.py already works this way for its scorecards):

  cross-market hedge   inside one wallet x game, the legs that contradict each other are flagged `xh` and kept out of records, the way
                       a same-market `hedged` row already is:
                         team side     moneyline and spread legs on BOTH teams (a middle, or a dog moneyline against a favourite spread)
                         total side    Over and Under at different lines
                       Legs outside the contradicting group still count (a clean spread bet next to an Over/Under hedge).
  game unit            the remaining legs of one wallet x game collapse into ONE unit: stake and PnL summed, result by the sign of
                       the summed PnL, entry price stake-weighted, settled when its last leg settles. That unit is what n, the win
                       rate, flat ROI and the CLV counts are made of.

Stored values only; nothing is estimated.

FLAG. The registered side-card test (docs/sharp-card-prereg.md) is graded on the old per-position population: the past-winner
n / W-L / ROI / last-30 / CLV counts that decided which wallets qualified. Changing that count mid-test would change who qualifies,
so the game-level counting is OFF by default and turns on only with PM_GAME_LEVEL_RECORDS=1 (set it when the test closes or after
the owner re-registers). Off = exactly the old numbers.
"""
import os


def game_level():
    return os.environ.get("PM_GAME_LEVEL_RECORDS", "") == "1"


def _group(mt, outs, oi):
    """('total', 'over'|'under') or ('team', name) for a ledger leg, None when the market's outcomes are not known."""
    if oi is None or not outs or oi >= len(outs):
        return None
    name = str(outs[oi]).strip().lower()
    return ("total", name) if mt == "totals" else ("team", name)


def cross_hedged_keys(rows, markets, event_of):
    """{(wallet, cid, oi)} of the legs that sit in a contradicting group of their wallet x game. `markets` is {cid: {slug, outs}},
    `event_of` maps a slug to its game key (build_side_cards.event_of)."""
    seen = {}
    for r in rows:
        if (r.get("stake") or 0) <= 0:
            continue
        mk = markets.get(r["cid"]) or {}
        g = _group(r.get("mt"), mk.get("outs"), r.get("oi"))
        ev = event_of(mk.get("slug"))
        if g is None or not ev:
            continue
        seen.setdefault((r["w"], ev), {}).setdefault(g[0], {}).setdefault(g[1], []).append((r["w"], r["cid"], r.get("oi")))
    out = set()
    for groups in seen.values():
        for kind, sides in groups.items():
            if len(sides) > 1:                       # both teams, or both Over and Under
                for keys in sides.values():
                    out.update(keys)
    return out


def mark_cross_hedged(rows, markets, event_of):
    """Set r["xh"] = True on every contradicting leg (in memory; the ledger files are never rewritten). Returns the count flagged."""
    keys = cross_hedged_keys(rows, markets, event_of)
    n = 0
    for r in rows:
        if (r["w"], r["cid"], r.get("oi")) in keys:
            r["xh"] = True
            n += 1
    return n


def game_units(positions):
    """Collapse positions (build_side_cards.positions(): one per game x market type x side) into one unit per game. Returns dicts with
    ev, stake, pnl, settled_at, split, px (stake-weighted entry price), res (sign of the summed PnL), clv (stake-weighted, None when no
    leg has a stored close) and legs (the number of positions that went into it)."""
    by = {}
    for p in positions:
        u = by.setdefault(p["ev"], {"ev": p["ev"], "stake": 0.0, "pnl": 0.0, "settled_at": 0, "split": False, "pxs": 0.0,
                                    "clv_s": 0.0, "clv_st": 0.0, "legs": 0})
        u["stake"] += p["stake"]
        u["pnl"] += p["pnl"]
        u["pxs"] += (p.get("px") or 0.0) * p["stake"]
        u["settled_at"] = max(u["settled_at"], p["settled_at"])
        u["split"] = u["split"] or bool(p.get("split"))
        if p.get("clv") is not None and p["stake"] > 0:
            u["clv_s"] += p["clv"] * p["stake"]
            u["clv_st"] += p["stake"]
        u["legs"] += 1
    for u in by.values():
        u["px"] = u["pxs"] / u["stake"] if u["stake"] > 0 else None
        u["res"] = "win" if u["pnl"] > 1e-9 else "loss" if u["pnl"] < -1e-9 else "push"
        u["clv"] = u["clv_s"] / u["clv_st"] if u["clv_st"] > 0 else None
    return list(by.values())

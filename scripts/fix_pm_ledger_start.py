#!/usr/bin/env python3
"""One-time historical repair for the start-time guard (scripts/pm_start_guard.py, docs/pm-ledger.md "Start-time guard").

build_pm_ledger.py now applies the guard to every row it writes from today. This script applies the same rule to the rows already in
pm_ledger/bets/, so the history and the records built from it agree with the new rows (CLAUDE.md: a tracking change must also fix the
historical data). It never touches a data branch by itself: it works on whatever --out directory it is given (a checkout of
sharp-history's pm_ledger/, as the ledger workflow has) and does nothing without --apply.

For every resolved ledger market it takes the independent ESPN kickoff (cached in --espn-cache when given, else read once per sport and
date) and decides, per stored row:

  keep        the guard agrees with the stored cutoff, or the row's fills all sit before the earlier cutoff (nothing in play).
  quarantine  moved to quarantine/<sport>.jsonl with `q`, out of bets/:
                closed_early / kickoff_conflict / no_game_start   the market cannot be trusted (postponement, wrong schedule match)
                in_play_only      gst is late and the row's first fill is after the real cutoff: a pure in-play bet
                regrade           gst is late and the row holds fills near the real cutoff: its holding must be rebuilt from the fills
  requeue     every `regrade` pair is added to pending.json with fills None, so the next ledger run reads the fills again and writes the
              corrected row (new cutoff, new stake, new src) through the normal path. The old row stays in quarantine/ for the diff.

Known gap: a wallet that held a position at the real cutoff but sold it before the old cutoff has no row today and gets none from a
requeue (the ledger writes rows only for positions it still held). That needs a position re-walk, not a regrade.

usage: fix_pm_ledger_start.py --out DIR [--sports nba,nfl,cfb,cbb] [--espn-cache DIR] [--apply] [--report FILE]
"""
import argparse, glob, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pm_start_guard as SG  # noqa: E402

CUT = SG.CUTOFF_SEC


def verdicts(markets, source):
    """{cid: (start, status, reason)} for every resolved full-game market, kickoff from `source` (a KickoffSource)."""
    out = {}
    for cid, m in markets.items():
        if m.get("final") is None or m.get("closed_at") is None:
            continue
        sport = (m.get("slug") or "").split("-", 1)[0]
        out[cid] = SG.effective_start(sport, m.get("gst"), source.closed_ref(m), source.get(m) if m.get("gst") else None)
    return out


def classify(row, verdict):
    """-> ("keep", None) | ("quarantine", reason). `verdict` is (start, status, reason) for the row's market, None when unknown."""
    if verdict is None:
        return "keep", None
    start, status, reason = verdict
    if reason:
        return "quarantine", reason
    if status != "gst_late":
        return "keep", None
    cut = start - CUT
    last, first = row.get("last"), row.get("first")
    if first is not None and first >= cut:
        return "quarantine", "in_play_only"
    if last is not None and last < cut and not row.get("exited"):
        return "keep", None                       # every fill and no exit before the real cutoff: the holding is unchanged
    return "quarantine", "regrade"


def run(root, sports, fetch, apply=False):
    stats = {"sports": {}, "requeued": 0}
    pend_path = os.path.join(root, "pending.json")
    pend = json.load(open(pend_path)) if os.path.exists(pend_path) else {}
    for sport in sports:
        mk_path = os.path.join(root, "markets", sport + ".json")
        if not os.path.exists(mk_path):
            continue
        markets = json.load(open(mk_path))
        source = SG.KickoffSource(SG.KickoffReader(fetch), markets)
        vd = verdicts(markets, source)
        s = stats["sports"].setdefault(sport, {"rows": 0, "keep": 0, "quarantine": {}, "stake_moved": 0.0, "pnl_moved": 0.0,
                                               "kickoff_reads_failed": 0})
        quarantined = []
        for fn in sorted(glob.glob(os.path.join(root, "bets", sport, "*.jsonl"))):
            keep, changed = [], False
            with open(fn) as f:
                lines = [l for l in f if l.strip()]
            for line in lines:
                r = json.loads(line)
                s["rows"] += 1
                act, why = classify(r, vd.get(r["cid"]))
                if act == "keep":
                    s["keep"] += 1
                    keep.append(line if line.endswith("\n") else line + "\n")
                    continue
                changed = True
                s["quarantine"][why] = s["quarantine"].get(why, 0) + 1
                s["stake_moved"] += r["stake"]
                s["pnl_moved"] += r["pnl"]
                quarantined.append({**r, "q": why})
                if why == "regrade":
                    pend.setdefault(r["w"], {})[r["cid"]] = {"fills": None}
                    stats["requeued"] += 1
            if apply and changed:
                tmp = fn + ".tmp"
                with open(tmp, "w") as f:
                    f.writelines(keep)
                os.replace(tmp, fn)
        s["kickoff_reads_failed"] = len(source.reader.failed)
        s["stake_moved"], s["pnl_moved"] = round(s["stake_moved"]), round(s["pnl_moved"])
        if apply and quarantined:
            p = os.path.join(root, "quarantine", sport + ".jsonl")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "a") as f:
                for r in sorted(quarantined, key=lambda r: (r["w"], r["cid"], r["oi"])):
                    f.write(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n")
    if apply and stats["requeued"]:
        tmp = pend_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(pend, f, separators=(",", ":"), sort_keys=True)
        os.replace(tmp, pend_path)
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sports", default="nba,nfl,cfb,cbb")
    ap.add_argument("--espn-cache", help="folder of <sport>-<date>.json scoreboard reads; missing days are fetched")
    ap.add_argument("--apply", action="store_true", help="write the changes; without it nothing is written")
    ap.add_argument("--report")
    a = ap.parse_args()
    import build_pm_ledger as L

    def fetch(sport, date):
        fn = os.path.join(a.espn_cache, f"{sport}-{date}.json") if a.espn_cache else None
        if fn and os.path.exists(fn):
            return json.load(open(fn))
        ev = L.espn_fetch(sport, date)
        if fn:
            os.makedirs(a.espn_cache, exist_ok=True)
            json.dump(ev, open(fn, "w"))
        return ev
    stats = run(a.out, [s for s in a.sports.split(",") if s], fetch, a.apply)
    stats["applied"] = a.apply
    print(json.dumps(stats, indent=1, sort_keys=True))
    if a.report:
        json.dump(stats, open(a.report, "w"), indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

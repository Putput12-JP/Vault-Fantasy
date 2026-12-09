#!/usr/bin/env python3
"""Compare Lighthouse JSON reports with the floors in perf-budget.json.

  python3 scripts/check_lighthouse.py report1.json report2.json ...

Each report's final URL is matched to a page in perf-budget.json. Exit 1 if any
category score is below its floor or the total transfer size is above its cap.
Prints a table either way so the run log shows the numbers.
"""
import json, sys, pathlib

budget = json.loads((pathlib.Path(__file__).resolve().parent.parent / "perf-budget.json").read_text())["pages"]
failed = False
for path in sys.argv[1:]:
    d = json.loads(pathlib.Path(path).read_text())
    url = d.get("requestedUrl") or d.get("finalUrl")
    want = budget.get(url)
    if not want:
        print(f"{path}: {url} not in perf-budget.json, skipped")
        continue
    if d.get("runtimeError"):
        print(f"{url}: Lighthouse could not load the page: {d['runtimeError'].get('code')}")
        failed = True
        continue
    print(url)
    for cat in ("performance", "accessibility", "best-practices", "seo"):
        got = round(d["categories"][cat]["score"] * 100)
        ok = got >= want[cat]
        failed |= not ok
        print(f"  {cat:15} {got:3}  (floor {want[cat]})  {'ok' if ok else 'BELOW FLOOR'}")
    kib = d["audits"]["total-byte-weight"]["numericValue"] / 1024
    ok = kib <= want["max_total_kib"]
    failed |= not ok
    print(f"  {'total size':15} {kib:5.0f} KiB (cap {want['max_total_kib']})  {'ok' if ok else 'OVER CAP'}")
    for k in ("first-contentful-paint", "largest-contentful-paint", "total-blocking-time", "cumulative-layout-shift"):
        print(f"  {k:26} {d['audits'][k]['displayValue']}")
sys.exit(1 if failed else 0)

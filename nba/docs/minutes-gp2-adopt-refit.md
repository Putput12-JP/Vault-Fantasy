# Minutes GP2 phase 5 adoption: the prop model refit on GP minutes goes live

Written 2026-11-30 (Central). Decision record. The registered rule ([minutes-gp2-phase5.md](minutes-gp2-phase5.md)) did **not** pass: items 1 to 3 passed and item 4 failed on one market (ESPN assists, 811 rows: S1's gap to the market +0.0051 against S0's +0.0043).
At the owner's instruction the refit is adopted anyway. That is a decision, not a pass, and it is recorded as one.

## What changed (live)
- `data/prop_model_v2.json` is replaced by the refit run (GP minutes in the walk; stacker, variance models, calibration and blend weights all refit on 2024-25; fit 2024-25, test 2025-26) and now carries `minutes_basis: gp`. `docs/prop-model-v2.md` is the same run's report.
- `team_min` stays 264.9 (the v2 minutes target): v2 minutes remain the ledger's column 0 and the fallback, and `check_pricing_regression.py` shows v2 minutes, v3 minutes and v3 minutes with starters **identical** to main. A first refit run had re-tuned `team_min` to 249.6 as a side effect of the GP walk; that is blocked by a hook (`PROP_V2_PM_OVERRIDE` keeps the live value) and the numbers did not move to the shown precision.
- Pricing reads this file through `render_app.pricing()`: stacker, variance, calibration, Kalshi and book blend weights, and the GO / WATCH gate. The page (`nba/projections.html`) is re-rendered by the daily job; this PR does not commit it.
- `lean_backtest.json`, `lean_rows_nba_gp.json` and `backtests.json` are restated on the new basis (below). `build_backtests.py` now writes `minutes_basis` from the model file instead of a hand-patched note.

## Old and new numbers (2025-26 test season, fit 2024-25)
| | Published (v2 minutes) | Live until now (GP minutes, old fit) | New (refit) |
|---|---|---|---|
| Mean projection MAE, 8 markets | 3.4316 | 3.3933 | 3.3845 |
| ESPN close lines, mean model log loss | 0.69435 | 0.69273 | 0.69201 |
| Kalshi ladders, mean model log loss | 0.55173 | 0.55157 | 0.54707 |
Stacker weights move modestly (points: opp 0.348 to 0.395, pace 0.070 to 0.090, market 0.417 to 0.423, scale -0.009 to -0.021).

## The gate changes, and why it matters
Verdicts (Kalshi blend ROI rule, `verdicts()`): pts **WATCH (YES) to NO-GO**; reb WATCH (YES), ast WATCH (YES), 3pm GO (NO), pra/pr/pa/ra NO-GO are unchanged.
The old points WATCH (YES) rested on **one game** (1 bet, ROI +61.6%). Under GP minutes with even the old fit the points YES side has 0 bets and the NO side does not beat the price-only baseline (blend +1.9% against +2.2%), so points would already be NO-GO on a GP backtest. The live effect: Kalshi points YES edges stop being offered (the gate allows Kalshi only, and only the verdict's side). On the example board, 57 of 640 candidates (all points) move watch to no-go, 36 flip edge sign, mean |change in projection| is 0.16.

## Records restated (history is restated where a number can be rebuilt; logged live rows are never rewritten)
Lean backtest, 5,207 lines, same rule, same bootstrap, `lean_backtest.json` (the file before this change is kept under `before_refit`, which holds the GP-scaled restatement and, below it, the original v2 numbers):
| Slice | v2 minutes (original) | GP-scaled (until now) | Refit (new) |
|---|---|---|---|
| Overall lean hit rate (5,207) | 53.0% | 51.53% | 51.89% [50.02, 53.76] |
| Lean minus always-under | -0.15 | -1.65 pts | -1.29 pts |
| Over share of leans | 50.1% (v2, as restated earlier) | 70.3% | 66.1% |
| Assists (811) | 56.0% | 53.39% | 54.38% |
| Rebounds (901) | 52.5% | 52.83% | 54.05% |
| Reb + ast (583) | | 53.34% | 54.37% |
| Under leans | 56.2% (1,545) | 57.93% (1,545) | 57.48% (1,764) |
`backtests.json` signals, Kalshi, prop model v2 engine: 3pm NO (GO) 3,269 bets, +8.6%, z 2.9 to 2,985 bets, +10.6%, z 3.27; assists YES (WATCH) 94 bets, +35.5%, z 1.8 to 62 bets, +39.2%, z 1.96; rebounds YES (WATCH) 148 bets +15.2% to 9 bets +21.3%; points YES (WATCH) 1 bet to none.
Sportsbook edge finder, points at a 3% edge: 53 bets, -6.0% ROI to 92 bets, +9.2% ROI, z 0.87.

**Records that improve, flagged for close monitoring (sample size in brackets):** 3pm NO on Kalshi +10.6% (2,985 bets, z 3.27); assists YES on Kalshi +39.2% (62 bets, z 1.96); assists lean 54.4% (811) and rebounds lean 54.1% (901); points at a 3% edge on sportsbook lines +9.2% (92 bets, z 0.87, not significant). The in-sample caveat holds: the 2025-26 season was used to choose the rules and gates, so these are not clean tests; the forward record is.
Nothing is claimed as an edge from the restated lean series: the overall interval [50.02%, 53.76%] only just includes 50%, and the rebounds, assists, reb + ast and 3pm intervals have lower bounds of 50.5% to 50.9% on this season, which is not a clean test.

## Tracking and forward monitoring
- Live ledger, leans and Track Record rows logged before the merge keep the model they were priced with; the new model applies from the first recorder run after merge. The merge date is the model-change date for any forward read.
- Forward check (shadow comparison) for the first 20 live days: compare the model's live projection MAE and Kalshi log loss with and without the refit on the same rows. The old file is `git show` of the pre-merge `prop_model_v2.json`; no parallel record was built for this PR, so the check is by replay on logged lines.
- Rollback: restore `nba/data/prop_model_v2.json`, `lean_backtest.json`, `lean_rows_nba_gp.json` and `backtests.json` from the commit before this PR.

## Reproduce
```bash
nba/.venv/bin/python nba/scripts/build_gp_pm_override.py DIR/gp_pm.json
PROP_V2_OUT=DIR/S1 PROP_V2_PM_OVERRIDE=DIR/gp_pm.json nba/.venv/bin/python nba/scripts/build_prop_model_v2.py
PROP_V2_PM_OVERRIDE=DIR/gp_pm.json nba/.venv/bin/python nba/scripts/restate_lean_backtest_refit.py
python3 nba/scripts/build_backtests.py
```

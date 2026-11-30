# Signals (5/5, 4/5) and prop grades (A+ to A-) on 2025-26 closing lines: a backtest on the new minutes and refit model. Registered before any number was computed

Written 2026-11-30 (Central), before `scripts/build_signals_backtest.py` produced a result. Option B of [signals-grades-minutes-scope.md](signals-grades-minutes-scope.md). Descriptive and low power by construction; nothing here changes pricing or any record.

## Population and model
- ESPN **pre-tip closing main lines** for 2025-26 (the 5,207 lines of the lean backtest, `cur_is_pretip = 1`, prices inside the usual no-vig bounds, pushes dropped), joined to walk player-games. Eight markets: pts, reb, ast, 3pm, pra, pr, pa, ra.
- **Model p** (the live record's `p`, P(over), calibrated) = the refit prop model on GP minutes: the walk with `PROP_V2_PM_OVERRIDE` (GP minutes, out of sample), `data/prop_model_v2.json` (refit stacker, variance and calibration, fit on 2024-25), computed exactly as `build_prop_model_v2.py` main does (`p_over` then `apply_cal`). 2025-26 is the test season for the fit, so p is out of sample. **Market p** = the line's no-vig over probability. **Minutes** = the walk's GP minutes for the player.
- Context run, same code: B = v2 minutes with the pre-adoption v2 stacker, variance and calibration (what was live until 2026-10-29).

## Definitions: the live builders' own code, no re-tuning
`build_prop_signals.signals()`, `level()`, `tier_of()` and `build_prop_grades.points()`, `grade_of()` are imported and called unchanged; `Rec`, `units` too. Frozen cuts as in those files (level cuts 0.0345 / 0.0683 / 0.1223, rank 5+ games and 21st / 10th, minutes +-2, opp +-10%, form 70% / 30%, matchup points 26 / 21 / 10 / 5).
The only new code builds the point-in-time inputs the live builders read from `gamelogs.json`, from box scores: games before the prop's day (no playoffs, newest first, 100 per player, all seasons), position group by the player's last known box position, and allowed-per-game ranks by position group from current-season games before that day.
Differences from the live record, stated now: (1) lines and prices are ESPN's books only (live includes exchange and ladder prices); units are 1-unit results at ESPN's closing price on the model's side, only when the graded side is the model's side; (2) `move` is context only and is left out; (3) the grade's teammate-out part is run two ways: **live-style** (a roster teammate averaging 20+ minutes this season who has no game that night, the live rule, generous because it knows late scratches) and **report-based** (Out or Doubtful on the as-of injury report at 30 minutes before tip); the live-style one is the primary because it matches the live record.

## Validation before any outcome is read
On the 2026-27 season, rows from the live leans record are scored with the live `Logs` (from `gamelogs.json`) and with the new box-built logs; the matchup, minutes, opp and form checks must agree on every sampled row (target: 100%, any difference investigated and reported before the 2025-26 outcomes are looked at). This is the check that the new inputs are the live inputs.

## What is reported (fixed now)
For the primary run: the agree-total table (5|0, 4|0, 4|1, 4+|0 for none against), the strong tier, the grades A+, A, A-, A+/A/A- together, B+/B and all graded props; each as n, win rate, market-expected rate, edge in points, clustered z, units, first and second half of the season (split at the median date). The same table for B and for the live record to 2026-11-29, for comparison, with the sample sizes beside every number.
Expected sizes from the live tier frequencies: about 5 props at 5/5, 60 at 4+ with none against, 55 A+, 110 A, 280 A-, so only the A+/A/A- group (about 440, standard error near 2.4 points) can say anything.
**Read rule, fixed now (primary group A+/A/A- together and the 4+/5 group)**: the result **supports** a tier if its edge is positive with z >= 2; it is **inconclusive** if z is between -2 and 2; it **contradicts** if z <= -2 with a negative edge. Groups with fewer than 100 props are reported and never described as supported or contradicted. No cut, weight or tier is changed after the run, and the run is not repeated on different lines.

## Not tested here
Exchange and ladder prices (Kalshi, Polymarket); lines from other books; the live clock `f` versus `c` distinction (closing lines only); 2024-25 (opening lines only, and the stacker's fit season).

# Prop model V4: shared eval infrastructure (incumbent rows and the price evaluator)

Written 2026-12-08. Binding rules are in [prop-model-v4-prereg.md](prop-model-v4-prereg.md); this file only says how the shared pieces work.
No 2025-26 outcome was scored to build or validate any of it.

## Pieces

| Piece | File | Notes |
|---|---|---|
| Incumbent walk rows | `nba/raw/v4/walk_rows_incumbent.json` (local, gitignored) | 109,308 player-games, seasons 2023 to 2026; columns `[gid, aid, season, minutes, {stat: [actual, frozen, refit]}]` |
| Cap minutes | `nba/raw/v4/cap_pm.json` (+ `.gp.json`, `.gbm.json`) | `build_cap_pm_override.py`, cap 3.0; 68,604 player-games; covers every 2024-25 and 2025-26 row (55,154 of 55,154) |
| Price evaluator | `nba/scripts/v4_eval_price.py` | takes the rows and one candidate projections JSON |
| Validation outputs | `nba/raw/v4/price_selftest_{identity,noisy}.{json,md}`, `price_eval_f1_fit2024_test2025.{json,md}` | local |

Rebuild the rows (about 40 seconds):

```
nba/.venv/bin/python nba/scripts/build_cap_pm_override.py nba/raw/v4/cap_pm.json 3.0
PROP_V2_PM_OVERRIDE=nba/raw/v4/cap_pm.json PROP_V2_GP_FILE=nba/raw/v4/cap_pm.gp.json nba/.venv/bin/python nba/scripts/dump_walk_rows.py nba/raw/v4/walk_rows_incumbent.json
```

Inputs it needed were all present: `/tmp/rotation_pool.json` (the bake-off cache, dated 2026-12-07; `/tmp` can be cleared, `build_cap_pm_override.py` rebuilds it through
`test_rotation_minutes.walk_data()` if missing), `nba/data/rotation_minutes_model.json`, lightgbm in `nba/.venv`. Nothing under `nba/data` was written.

## What the incumbent rows are, and are not

In: v2 walk with GP minutes capped at the GBM number plus 3.0 (`PROP_V2_PM_OVERRIDE`), stacker frozen (`frozen`, column 1) and refit on 2024-25 (`refit`, column 2).
Both feature evals layer on `refit`.

NOT in the rows (both are pricing-time terms, applied after the walk, so no `dump_walk_rows.py` output can carry them):

- **Shot matchup term** (`pricing.py matchup_term`, 3pm, ast, pts, reb). It cannot be added to the rows honestly: its inputs (`diet_defense.json`, `team_allowance.json`) are the
  current-season snapshot, not point-in-time history, so any 2024-25 or 2025-26 value would use information from after the game. Size, from `docs/matchup-live.md`: for 3pm and ast
  the multiplier runs 0.93 to 1.07 for 90% of pairs, median 1.00 (a spread, not a shift); pts and reb use team-level allowance slopes. Live pricing includes it, so the
  incumbent rows are a slightly less sharp mean than live. Because it is a mean-preserving spread on the same players for both arms, candidate-minus-incumbent deltas are
  the thing to trust, not absolute levels compared with the Track Record.
- **Stretch term** (`STRETCH_B` 0.78, -0.28, 0.73, 0.39 times the GP-over-capped-minutes gap, applied in `build_signals_backtest.py` variant `cap`). Measured on these rows from
  projections only: it applies to 3.8% of 2024-25 and 4.6% of 2025-26 rows; among those rows the multiplier averages +3.0% (pts), +2.9% (ast), +1.6% (3pm), -1.1% (reb); mean
  absolute shift over all rows is 0.04% to 0.14%. Negligible for pricing deltas; documented, not applied.

## Using the price evaluator

```
# the look (logged first; N = running count in experiment-log.md)
nba/.venv/bin/python nba/scripts/v4_eval_price.py eval --cand nba/raw/v4/f1/eval_fit2025_test2026.json --fit 2025 --test 2026 --confirm-look N --label "F1 look N"
# plumbing run inside the fit window
nba/.venv/bin/python nba/scripts/v4_eval_price.py eval --cand nba/raw/v4/f1/eval_fit2024_test2025.json --fit 2024 --test 2025
# validation (never reads 2025-26)
nba/.venv/bin/python nba/scripts/v4_eval_price.py selftest
```

`--rows` defaults to `walk_rows_incumbent.json`, `--pm-override` to `cap_pm.json`. The candidate JSON is what `v4_f1_schedule.py eval` and `v4_f2_lineups.py eval` write (they must have been
run with `--rows` the SAME incumbent file, or the comparison is invalid; the evaluator warns when the candidate's mean absolute shift from the incumbent exceeds 5% of RMSE).
Output: `nba/raw/v4/price_eval_<candidate file name>.json` and `.md` (override with `--out`), the markdown in the prereg's bar format.

Guards: refuses `--test 2026` without `--confirm-look N` before loading anything; refuses a rows file that is not the walk it rebuilt (max absolute difference of the refit column
must be at most 1e-6 on all 109,308 rows; it is 0.0); refuses a candidate whose `base` is not `refit` or whose `test` differs from `--test`. The tool does not write to
`experiment-log.md`; log the look there first.

### Method (prior pipeline's functions, nothing re-derived)

- Incumbent: stacker (`V2.fit_stacker`), spread (`V2.fit_var`, with the minutes term) and line calibration (`pav` on the fit season's ESPN open lines) fit on 2024-25 only, exactly as
  `build_prop_model_v2.main()` does for one model. Probabilities: `V2.p_over` then `apply_cal`.
- Candidate: its projection replaces the mean; spread and calibration are the incumbent's, frozen (the evals write test-season projections only, so a candidate cannot refit them,
  and a refit on the test season is not allowed anyway).
- Rows: the candidate's test-season player-games that have a walk row; both arms are scored on exactly those. Price rows come from `build_prop_model_v3.load_markets` (ESPN main
  lines with the pipeline's vig and sanity filters, Kalshi strikes at `yes_vwap30_pretip`), filtered to the same rows. Only the four stats (pts, reb, ast, 3pm); combos are not candidates.
- Prior-pipeline numbers: `build_prop_model_v3.eval_markets` is called as is (Kalshi log loss, blend t, deciles, first-half-fit second-half-score blended log loss, gated
  ROI after Kalshi fees with the game-clustered z, 3% edge). GO cell = a stat and side that satisfies `V2.verdicts` (blend ROI above zero, 50+ games, z at least 2, beats the price-only
  baseline); the per-stat `V2.verdicts` label is computed and asserted consistent with the cell flags.
- Added on the same rows: model-only Brier; calibration deciles (both sources, both arms); blended log loss by **2-fold time cross-fit** (`build_prop_model.blend`, intercept kept,
  fit on the other half, scored on this half) so every half has an out-of-sample blended log loss, with a game-clustered paired t; pooled blended change over stats and sources.
- Halves: RMSE halves are cut at the median tip of the candidate rows (identical to the feature evals; the RMSE, % and t columns tie out with `v4_f1_schedule.py eval` to every printed digit
  on the fit-window run). Price-metric halves are cut at each source's own median tip date, because ESPN lines cover only part of a season (a candidate-row median put every ESPN row in one half).

### Bar mapping and interpretations (flag if you disagree)

1. RMSE bar: change at most -0.5% and clustered t at least 2.5 on both halves. Others bar: no other stat's RMSE worse than +0.3% on either half.
2. Blended log loss bar: the prereg says "vs close". I check it on both closes (Kalshi ladder AND ESPN pre-tip close), on both halves, change under +0.0005; **all must hold**.
   This is conservative; ESPN has roughly 800 rows per stat. In a fit-window run only the ESPN open proxy exists and the bar says so.
3. Ship gate 1: incumbent GO cells (stat x side) all still GO and ROI not lower. If the incumbent has no GO cell on the real look, gate 1 is reported as "none to keep", not a pass.
   Ship gate 2: pooled blended log loss improvement at least 0.0010 with clustered t at least 2.5, pooled over four stats and both sources. Gate 3 is forward only.
4. Sign convention: "change" columns are candidate minus incumbent (negative is better for RMSE and log loss); "improvement" is incumbent minus candidate (negative means the candidate is worse).

## Validation (fit window 2024-25 only, no 2025-26 row scored)

- **Incumbent vs incumbent** (`selftest`): 76 deltas (RMSE %, MAE, bias, both halves, model log loss, Brier, blended log loss all/h1/h2, ROI/z/n and GO flags of every Kalshi-shaped cell,
  prior-pipeline Kalshi log loss and blended OOS log loss) all exactly 0.0; pooled improvement exactly 0.0.
- **Noisy candidate** (multiplicative Gaussian noise sd 0.25 on the refit mean, seed 7): RMSE worse on every stat and half (+5% to +14%, t about -13 to -33), model log loss and Brier worse,
  blended log loss worse on every stat (+0.0001 to +0.003 per half), pooled improvement -0.0015 (t -3.6), family verdict FAIL, GO cells kept 1 of 3 (gate 1 False).
  Checks 'every delta goes the wrong way' pass for all stats; the script asserts both outcomes.
- **Real F1 sanity candidate** (`eval_cap_fit2024_test2025.json`, F1 eval run on the incumbent rows, fit 2023-24, test 2024-25): RMSE changes +0.04%, +0.15%, +0.01%, +0.07% (pts, reb, ast, 3pm),
  t from the evaluator equal the F1 eval's own; blended log loss changes against the ESPN open proxy between -0.0001 and +0.0007; family FAIL.
- The Kalshi code path cannot run in the fit window (there is no 2024-25 Kalshi data). It is exercised in `selftest` through a **synthetic** ladder (the 2024-25 ESPN open lines relabelled),
  which checks the code path and the identity property, not any price result. Its first real run is the look, so read that output for plumbing errors before the numbers.
- Fit-window runs price with a stacker, spread and calibration fit on the test season itself (in-sample for both arms); the output says so. They test plumbing, never a verdict.

## Known limits

- The candidate cannot be re-spread or re-calibrated (no fit-season projections are written by the feature evals), so a feature that mainly changes variance is under-credited here.
- ESPN close rows are few per stat per half; a log loss bar on them is noisy. Report them, do not over-read a single half.
- Stretch and shot matchup terms: see above.

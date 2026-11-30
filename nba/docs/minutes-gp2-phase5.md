# Minutes GP2 phase 5: refit the stacker, variance and calibration on GP minutes. Registered before any number was computed

Written 2026-11-30 (Central), before any variant of `build_prop_model_v2.py` ran with GP minutes. Results go to `minutes-gp2-phase5-results.md`. **Nothing here changes the live files**; adoption, if the rule passes, is a separate PR with old and new numbers.
Why: since 2026-10-29 the priced minutes are GP, but the live stacker, variance models and calibration (`data/prop_model_v2.json`, fit 2026-10-06) were fit on a walk that used v2 minutes. [minutes-gp-promotion.md](minutes-gp-promotion.md) says so: the restated lean record fell from 53.0% to 51.5% with those pieces left as they were, and `backtests.json` signals are still tagged `minutes_basis: v2`.
The mismatch is real (stacker terms such as `scale` and the per-minute variance were fit around v2's roughly 2 minute low bias on rotation players), and its size is unknown. This phase measures it.

## Method
`build_prop_model_v2.py` gets two opt-in environment hooks (default behaviour unchanged, proven by a default run that must reproduce the committed `prop_model_v2.json` MAE, ESPN and Kalshi blocks):
- `PROP_V2_PM_OVERRIDE`: a file of {game id: {athlete id: minutes}}; the walk replaces each candidate's projected minutes with it after its own rescale.
- `PROP_V2_FROZEN`: a path to the live `prop_model_v2.json`; the run then uses that file's stacker, variance model and calibration tables instead of refitting.
- `PROP_V2_OUT`: a directory for the run's JSON and markdown, so no variant touches the repo's outputs.
GP minutes for the override are the bake-off's, out of sample for each season: 2025-26 scored by a GBM fit on 2023-2025, 2024-25 scored by a GBM fit on 2023-2024 (both with the frozen C3 model, which saw 2024-25 in its plays fit; the same GP feeds every variant, so it does not favour one).

## Variants (fit season 2024-25, test season 2025-26, as the published run)
- **B (baseline, published)**: v2 minutes, stacker, variance and calibration fit on v2 minutes. Reproduced, context only.
- **S0 (live state)**: GP minutes in the walk, with the live file's frozen stacker, variance and calibration. This is what has been priced since 2026-10-29.
- **S1 (refit)**: GP minutes in the walk, stacker, variance models and calibration all refit on the 2024-25 GP walk.

## Rule (fixed now). S1 is recommended for adoption only if ALL hold against S0 on 2025-26
1. Projection MAE, mean over the eight markets (pts, reb, ast, 3pm, pra, pr, pa, ra): S1 lower than S0 by at least 0.005, and no market worse than S0 by more than 0.005.
2. ESPN pre-tip close lines, model log loss: mean over markets lower than S0's by at least 0.0005, and no market worse by more than 0.001.
3. Kalshi ladders, model log loss: mean over markets lower than S0's by at least 0.0005, and no market worse by more than 0.001.
4. Calibration sanity: S1's model log loss does not exceed the market's (`logloss_market`) by more than S0's does in any market with 500+ rows.
These are point-estimate comparisons on one test season (the run reports no paired t), so a pass recommends a forward check, not a switch: adoption would be its own PR, with the lean backtest and `backtests.json` signals restated on S1 (old and new numbers) and a shadow record beside the live one.
If any item fails, the live stacker stays and the gap S0 minus B (what the mismatch costs) is reported as the finding.

## Not tested here
Per-stat re-selection of which stats are GO or WATCH; the Kalshi ROI blend (reported inside the run, not a gate); the v3 variants.

## Results, 2026-11-30 (Central)
Tables: [minutes-gp2-phase5-results.md](minutes-gp2-phase5-results.md), `data/minutes_phase5.json`, scripts `build_gp_pm_override.py` and `test_minutes_phase5.py`. The default run of `build_prop_model_v2.py` with the new hooks unset reproduced the committed `prop_model_v2.json` exactly (team minutes, MAE, RMSE, bias, ESPN, Kalshi, stacker, variance and calibration blocks all identical). **Not adopted**: items 1, 2 and 3 pass; item 4 fails on one market by 0.0008.

| 2025-26 test (fit 2024-25) | B published (v2 minutes) | S0 live state (GP minutes, old fit) | S1 refit on GP minutes |
|---|---|---|---|
| Mean projection MAE, 8 markets | 3.4316 | 3.3933 | 3.3845 |
| ESPN close lines, mean model log loss (8 markets) | 0.69435 | 0.69273 | 0.69201 |
| Kalshi ladders, mean model log loss (4 markets) | 0.55173 | 0.55157 | 0.54707 |

- **The mismatch cost is negative.** With the old stacker, GP minutes already beat v2 minutes (mean MAE 3.4316 to 3.3933, every market lower except 3pm flat), so the live state is better than the published record, not worse. The earlier worse lean record (53.0% to 51.5%) came from a hit-rate rule on projection-over-line, not from projection error.
- **Refitting helps further, and is consistent.** S1 beats S0 on MAE in all eight markets (mean gain 0.0088), on Kalshi log loss in all four (mean gain 0.0045; pts 0.5557 to 0.5449) and on ESPN log loss in six of eight (mean gain 0.00071); on Kalshi S1's gap to the market narrows in every market (pts 0.0266 to 0.0158, 3pm to -0.0007).
- **Why it still fails as registered.** Item 4 requires S1's log loss gap to the market to be no worse than S0's in every market with 500+ rows. ESPN assists (811 rows) has S0 +0.0043 and S1 +0.0051, a 0.0008 difference. The rule is not loosened here.
- **Limits.** One test season, no paired t, one fit season; the GP for 2024-25 comes from a GBM fit on 2023-2024 with the C3 model that saw 2024-25. Kalshi is where the gain is, and it is the venue the live gate prices (only Kalshi, GO or WATCH stats).
- **Not done (conditional on adoption):** replacing the live `prop_model_v2.json`, restating the lean backtest and the `backtests.json` signals (`minutes_basis`) on S1, and a shadow record beside the live one. Adoption would be its own PR with old and new numbers.

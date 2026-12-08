# Prop model V4: results of looks 28 to 31 (2025-26, fit 2024-25)

Run 2026-12-08, once each, on the incumbent walk rows (cap 3.0; no shot-matchup or stretch term). Rule and bars:
[prop-model-v4-prereg.md](prop-model-v4-prereg.md). Full outputs: `prop-model-v4-look28-f1-output.md`,
`prop-model-v4-look29-f2-output.md` (the two evaluator runs wrote the same JSON/markdown filename, so these console
copies are the record).

## Verdict: both families FAIL the backtest bars. Neither ships. No improving record to flag.

| Look | Family | RMSE change (pts / reb / ast / 3pm) | Best clustered t | Pooled blended log loss vs close | GO cells kept |
|---|---|---|---|---|---|
| 28 | F1 schedule load | -0.010% / +0.014% / -0.041% / -0.013% | 1.14 (ast) | -0.0001, t -0.83 | 1 of 1 |
| 29 | F2 lineups and on/off | -0.098% / -0.016% / -0.049% / -0.035% | 3.87 (pts) | +0.0000, t 0.04 | 1 of 1 |

The bar needs RMSE at least 0.5% better with t at least 2.5 on both halves. The largest gain anywhere is F2 points at
0.098% (t 3.87; halves t 2.22 and 3.26): real in direction, about a fifth of the size the bar asks for, and it does
not reach the price (Kalshi points blended log loss -0.00003, t 0.50). F2 assists worsens ESPN blended log loss by
+0.0016 to +0.0021 (n 811, t -2.84), which is why that cell fails the log-loss bar.

## Reading

- Schedule load adds nothing: the incumbent already carries back-to-back and home, and rest acts through minutes that
  the GBM and GP minutes already model.
- Lineup and on/off adds a small real points signal (usage term positive, on/off term negative) that the price
  already contains. Consistent with earlier rounds: more accurate is not more edge.
- Caveats: the base omits the live shot-matchup and stretch terms (documented gap); ESPN closes are about 800 rows per
  stat; the Kalshi and ROI path had no fit-window rehearsal on real data. None of these could turn a 0.1% gain into a
  0.5% one.
- Looks 28 and 29 are logged in experiment-log.md. Real holdout (2026-27 forward) was not touched.

## Looks 30 and 31 (run 2026-12-08, once each; same rows, same bars)

Outputs: `prop-model-v4-look30-f3-output.md`, `prop-model-v4-look31-f4-output.md`. Independent leak review of both: CLEAN.

**Verdict: both FAIL the backtest bars. Neither ships. No improving record to flag.**

| Look | Family | RMSE change (pts / reb / ast / 3pm) | Best clustered t | Pooled blended log loss vs close | GO cells kept |
|---|---|---|---|---|---|
| 30 | F3 injury-status history | -0.034% / +0.018% / -0.010% / +0.067% | 1.54 (pts half 2); 3pm worse at t -2.17 | -0.0001, t -0.76 | gate 1 reported False (see output) |
| 31 | F4 shot and game-state proxies | -0.037% / +0.008% / +0.011% / -0.051% | 1.82 (3pm) | +0.0000, t 0.76 | 1 of 1 |

- F3: 3pm RMSE is worse in both halves (+0.071%, +0.064%; first half t -2.08). ESPN blended log loss worsens on pts and
  reb. Expected, since a Questionable player who played is 0.3% to 0.8% of scored rows. The ship-gate line for GO cells
  reads False for F3 in the evaluator output; this does not change the verdict, which already fails.
- F4: gains of at most 0.051% (3pm), nowhere near 0.5%. Its opponent terms mostly replicate the live matchup term the
  incumbent rows omit, so even this is not a gain over live pricing.

## Overall V4 conclusion (all four families)

None of F1 to F4 clears the bar; the largest single gain is 0.098% RMSE (F2 points) and no family moves the blended
log loss vs the close by a usable amount. Deferred and untested: F5 referee crew (needs a terms decision), F6 tracking
and play types (needs a licence). The 2026-27 forward holdout was not touched. Next steps, if any, are a decision for
the owner (see PR description).

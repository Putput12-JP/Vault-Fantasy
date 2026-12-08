# Prop model V4: results of looks 28 and 29 (2025-26, fit 2024-25)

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

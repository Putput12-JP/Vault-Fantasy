# Minutes GP2 phase 3: early-exit mixture, results (rule: [minutes-gp2-phase3.md](minutes-gp2-phase3.md))

`data/minutes_dist.json` holds every number. B point baseline, Q quantile GBM (left-tail v1), M early-exit mixture. Scores on the odd-game holdout half of each season.

## holdout_2025_26: train [2023, 2024, 2025], score season id 2026 (13,978 rows, 656 games; train exit rate 5.7%)

| | B | Q | M |
|---|---|---|---|
| CRPS | 3.3472 | 3.3362 | 3.3287 |
| Share under 0.4 x GP (actual 0.0595) | 0.0347 | 0.0425 | 0.0683 |
| Mean error (min) | 0.0867 | 0.2816 | 0.1319 |
| Share of actual below q10 / q25 / q50 / q75 / q90 | 10.3 / 25.5 / 50.2 / 75.5 / 90.0 | 10.5 / 26.4 / 52.0 / 76.7 / 91.1 | 11.2 / 26.8 / 52.0 / 76.2 / 90.1 |
| Props log loss, all lines | 0.61256 | 0.61276 | 0.6126 |

- pts: B 0.67285, Q 0.67289, M 0.67252
- reb: B 0.63943, Q 0.6397, M 0.6399
- ast: B 0.60719, Q 0.60738, M 0.60696
- 3pm: B 0.53077, Q 0.53106, M 0.53103

CRPS gain M vs B +0.0225 (t 3.75), M vs Q +0.0064 (t 3.26), Q vs B +0.0162 (t 2.92).
Props log loss gain M vs B -5e-05 (t -0.24), M vs Q +0.00013 (t 1.08), Q vs B -0.00018 (t -0.93).
Context: {'early_exit_rows': {'rows': 831, 'B_minus_M': 0.01188, 'B_minus_Q': -5e-05}, 'top5': {'rows': 6389, 'B_minus_M': -4e-05, 'B_minus_Q': 5e-05}, 'rank_6_plus': {'rows': 7588, 'B_minus_M': -0.0001, 'B_minus_Q': -0.00047}, 'under_side_lines_logloss': {'B': 0.48818, 'Q': 0.49553, 'M': 0.49222}}
Platt (slope, intercept): [1.043, 0.261]

Rule: 1_calibration PASS, 2_crps PASS, 3_early_exit PASS, 4_props FAIL, 5_mean PASS

## holdout_2024_25: train [2023, 2024], score season id 2025 (13,544 rows, 653 games; train exit rate 5.7%)

| | B | Q | M |
|---|---|---|---|
| CRPS | 3.3344 | 3.3179 | 3.3101 |
| Share under 0.4 x GP (actual 0.056) | 0.0358 | 0.0397 | 0.0597 |
| Mean error (min) | -0.1162 | 0.0921 | -0.0033 |
| Share of actual below q10 / q25 / q50 / q75 / q90 | 9.5 / 24.2 / 48.7 / 74.4 / 89.4 | 10.0 / 25.4 / 50.8 / 75.7 / 90.2 | 11.0 / 25.9 / 50.9 / 75.3 / 89.5 |
| Props log loss, all lines | 0.61248 | 0.61283 | 0.61251 |

- pts: B 0.67782, Q 0.67803, M 0.67736
- reb: B 0.64345, Q 0.64394, M 0.64382
- ast: B 0.60245, Q 0.60299, M 0.60258
- 3pm: B 0.52619, Q 0.52636, M 0.52627

CRPS gain M vs B +0.027 (t 4.88), M vs Q +0.0067 (t 3.55), Q vs B +0.0203 (t 3.85).
Props log loss gain M vs B +1e-05 (t 0.04), M vs Q +0.00034 (t 3.11), Q vs B -0.00033 (t -1.51).
Context: {'early_exit_rows': {'rows': 759, 'B_minus_M': 0.00378, 'B_minus_Q': -0.00134}, 'top5': {'rows': 6417, 'B_minus_M': 0.00055, 'B_minus_Q': 0.00039}, 'rank_6_plus': {'rows': 7121, 'B_minus_M': -0.00061, 'B_minus_Q': -0.00112}, 'under_side_lines_logloss': {'B': 0.48717, 'Q': 0.49565, 'M': 0.49473}}
Platt (slope, intercept): [1.063, 0.219]

Rule: 1_calibration PASS, 2_crps PASS, 3_early_exit PASS, 4_props FAIL, 5_mean PASS

**DO NOT REGISTER**

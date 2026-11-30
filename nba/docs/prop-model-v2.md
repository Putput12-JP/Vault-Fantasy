# Prop model v2: backtest against v1

Generated 2026-11-30T20:24Z by `nba/scripts/build_prop_model_v2.py`. Fit on 2024-25, tested on 2025-26,
identical player-games and prices for both models. Lower log loss is better; the market row is the bar to beat.

## Projection accuracy, 2025-26

MAE rewards the median, RMSE the mean; bias = average (projection - actual).

| Stat | MAE v1 | MAE v2 | RMSE v1 | RMSE v2 | Bias v1 | Bias v2 |
|---|---|---|---|---|---|---|
| pts | 4.508 | 4.455 | 5.879 | 5.832 | +0.328 | +0.082 |
| reb | 1.859 | 1.844 | 2.449 | 2.432 | +0.074 | +0.017 |
| ast | 1.327 | 1.318 | 1.801 | 1.785 | +0.019 | +0.004 |
| 3pm | 0.884 | 0.888 | 1.232 | 1.221 | +0.008 | +0.017 |
| pra | 5.873 | 5.810 | 7.566 | 7.497 | +0.420 | +0.102 |
| pr | 5.396 | 5.339 | 6.973 | 6.916 | +0.402 | +0.098 |
| pa | 4.954 | 4.896 | 6.431 | 6.374 | +0.346 | +0.086 |
| ra | 2.547 | 2.526 | 3.326 | 3.295 | +0.092 | +0.021 |

## Kalshi ladder, 2025-26: every strike at its pre-tip price

| Stat | Rows | Log loss market | v1 | v2 | v2 spread only | Blend t v1 | Blend t v2 |
|---|---|---|---|---|---|---|---|
| pts | 18,803 | 0.5291 | 0.5535 | 0.5449 | 0.5532 | 3.29 | 3.96 |
| reb | 14,087 | 0.5618 | 0.5755 | 0.5686 | 0.5736 | 4.38 | 5.94 |
| ast | 10,726 | 0.5405 | 0.5583 | 0.5472 | 0.5576 | 3.55 | 6.11 |
| 3pm | 10,791 | 0.5283 | 0.5347 | 0.5276 | 0.5347 | 6.55 | 6.98 |

## ESPN pre-tip close lines, 2025-26

| Stat | Rows | Log loss market | v1 | v2 | Blend t v1 | Blend t v2 |
|---|---|---|---|---|---|---|
| pts | 884 | 0.6920 | 0.6947 | 0.6947 | 1.69 | 1.86 |
| reb | 901 | 0.6937 | 0.6917 | 0.6898 | 2.2 | 2.58 |
| ast | 811 | 0.6783 | 0.6880 | 0.6834 | 0.36 | 0.79 |
| 3pm | 776 | 0.6715 | 0.6805 | 0.6755 | 0.31 | 0.56 |
| pra | 403 | 0.6913 | 0.7107 | 0.7044 | -0.85 | -0.2 |
| pr | 457 | 0.6911 | 0.7029 | 0.7024 | -0.11 | -0.42 |
| pa | 392 | 0.6902 | 0.7005 | 0.7039 | 0.5 | -0.23 |
| ra | 583 | 0.6900 | 0.6926 | 0.6820 | 1.16 | 3.08 |

## Betting it: blended fair price, out of sample, 3%+ edge

Kalshi: blend fit on the first half of 2025-26, bet on the second half, fees in, ROI per dollar risked, z by game.
Price only = the same recalibration with no model (the overs-bias baseline the model has to beat).

| Stat | Side | Price only | v1 blend | v2 blend |
|---|---|---|---|---|
| pts | YES | none | none | none |
| pts | NO | +2.2% (5,771, z 1.8) | +2.4% (4,823, z 1.72) | +1.9% (4,792, z 1.55) |
| reb | YES | none | +17.3% (30, z 0.72) | +21.3% (9, z 0.0) |
| reb | NO | none | +2.6% (1,988, z 0.71) | +6.5% (2,000, z 0.71) |
| ast | YES | none | -8.3% (64, z 0.68) | +39.2% (62, z 1.96) |
| ast | NO | none | -0.2% (1,022, z 0.21) | +1.8% (1,327, z 0.83) |
| 3pm | YES | none | -29.1% (23, z -1.09) | +25.2% (18, z 0.65) |
| 3pm | NO | +5.4% (3,832, z 2.3) | +10.7% (3,009, z 3.36) | +10.6% (2,985, z 3.27) |

| Sportsbook stat (ESPN 24-25 fit, 25-26 close test) | v1 ROI (n, z) | v2 ROI (n, z) |
|---|---|---|
| pts | +27.8% (42, z 1.94) | +9.2% (92, z 0.87) |
| reb | +6.0% (545, z 1.01) | +7.7% (523, z 1.27) |
| ast | -2.7% (530, z -0.46) | -10.3% (407, z -1.69) |
| 3pm | -2.7% (504, z -0.44) | -4.8% (295, z -0.64) |
| pra | -12.4% (33, z -0.65) | +11.8% (62, z 0.87) |
| pr | -2.6% (34, z -0.13) | -18.8% (37, z -0.98) |
| pa | +14.2% (20, z 0.65) | -24.4% (34, z -1.4) |
| ra | -3.1% (278, z -0.49) | +1.5% (357, z 0.26) |

## Gates (Kalshi blend vs the price-only baseline)

| Stat | v1 | v2 |
|---|---|---|
| pts | WATCH (NO) | NO-GO |
| reb | WATCH (YES) | WATCH (YES) |
| ast | NO-GO | WATCH (YES) |
| 3pm | GO (NO) | GO (NO) |
| pra | NO-GO | NO-GO |
| pr | NO-GO | NO-GO |
| pa | NO-GO | NO-GO |
| ra | NO-GO | NO-GO |

## What the stacker learned (fit on 2024-25; t in brackets)

Each weight multiplies a feature already in stat units, so 1.0 means "take the adjustment at face value".

| Stat | opp | pace | market | shooting | season | home | b2b | scale | const |
|---|---|---|---|---|---|---|---|---|---|
| pts | +0.395 (+6.7) | +0.090 (+0.6) | +0.239 (+3.1) | +0.267 (+8.5) | +0.423 (+8.9) | +0.011 (+1.9) | +0.002 (+0.3) | -0.021 (-3.9) | -0.004 (-0.1) |
| reb | +0.368 (+7.0) | -0.001 (-0.0) | +0.269 (+3.5) | +0.000 (+0.0) | +0.541 (+11.3) | +0.003 (+0.5) | +0.002 (+0.2) | -0.028 (-4.6) | +0.058 (+2.0) |
| ast | +0.521 (+12.4) | -0.227 (-1.6) | +0.551 (+6.4) | +0.000 (+0.0) | +0.408 (+9.9) | +0.020 (+2.9) | -0.006 (-0.7) | -0.042 (-7.4) | +0.083 (+4.8) |
| 3pm | +0.268 (+5.4) | +0.009 (+0.1) | +0.391 (+4.1) | +0.325 (+11.4) | +0.510 (+11.3) | +0.025 (+2.6) | -0.019 (-1.5) | -0.060 (-7.3) | +0.074 (+5.9) |

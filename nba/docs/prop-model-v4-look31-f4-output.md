incumbent rows check: {'rows': 109308, 'matched': 109308, 'missing': 0, 'max_abs_refit_diff': 0.0}
  kalshi pts  logloss market 0.5291  incumbent 0.5451 (t 3.89)  candidate 0.5449 (t 4.06)
  kalshi reb  logloss market 0.5618  incumbent 0.5683 (t 6.02)  candidate 0.5685 (t 5.92)
  kalshi ast  logloss market 0.5405  incumbent 0.5475 (t 5.86)  candidate 0.5470 (t 6.34)
  kalshi 3pm  logloss market 0.5283  incumbent 0.5276 (t 6.84)  candidate 0.5274 (t 7.0)
# V4 price evaluation: F4 look 31

Fit 2025, test 2026 (look 31). Identical rows: 27,799 candidate player-games (0 candidate rows had no walk row). ESPN source: 2025-26 pre-tip close. Kalshi source: ladder pre-tip price, 2025-26.

Change = candidate minus incumbent; for RMSE and log loss negative is better. Blended = logistic blend of price and model, 2-fold time cross-fit (each half scored with a blend fit on the other half). Price-metric halves are cut at each source's own median tip date (Kalshi 2026-03-09, ESPN 2026-04-29); RMSE halves are cut at the median tip of the candidate rows.

## Bars (prereg), per stat

| Stat | RMSE chg % h1 / h2 | RMSE t h1 / h2 | RMSE bar | Blended LL chg Kalshi h1 / h2 | Blended LL chg ESPN h1 / h2 | LL bar | worst other-stat RMSE % | others bar | stat |
|---|---|---|---|---|---|---|---|---|---|
| pts | -0.023 / -0.050 | 0.78 / 1.28 | FAIL | +0.00002 / -0.00006 | -0.00144 / -0.00135 | PASS | +0.059 | PASS | **FAIL** |
| reb | -0.008 / +0.023 | 0.37 / -0.98 | FAIL | +0.00017 / +0.00006 | +0.00019 / +0.00018 | PASS | +0.059 | PASS | **FAIL** |
| ast | +0.059 / -0.036 | -1.84 / 0.90 | FAIL | +0.00017 / -0.00055 | +0.00137 / -0.00100 | FAIL | +0.023 | PASS | **FAIL** |
| 3pm | -0.039 / -0.064 | 1.00 / 1.57 | FAIL | +0.00024 / -0.00039 | +0.00017 / -0.00047 | PASS | +0.059 | PASS | **FAIL** |

**Family backtest verdict: FAIL** (a stat must pass RMSE, blended log loss and the others bar on both halves).

## Ship gate (informational for this look)

| Gate | Result |
|---|---|
| 1. every incumbent GO cell still GO, gated ROI not lower | True (incumbent GO cells 1, kept 1) |
| 2. pooled blended LL better by 0.0010, clustered t 2.5 | FAIL: all +0.0000 (t 0.76), Kalshi +0.0000, ESPN +0.0003 (improvement = incumbent minus candidate) |
| 3. forward shadow | not available (2026-27 forward only) |

## Projection accuracy (all candidate rows)

| Stat | n | RMSE inc | RMSE cand | chg % | t | MAE inc | MAE cand | bias inc | bias cand | mean abs shift |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 27,799 | 5.8310 | 5.8289 | -0.037 | 1.49 | 4.4534 | 4.4533 | +0.0763 | +0.0981 | 0.1503 |
| reb | 27,799 | 2.4310 | 2.4312 | +0.008 | -0.51 | 1.8429 | 1.8438 | +0.0143 | +0.0212 | 0.0411 |
| ast | 27,799 | 1.7845 | 1.7847 | +0.011 | -0.44 | 1.3180 | 1.3188 | +0.0030 | +0.0094 | 0.0419 |
| 3pm | 27,799 | 1.2205 | 1.2199 | -0.051 | 1.82 | 0.8879 | 0.8877 | +0.0164 | +0.0189 | 0.0314 |

## Kalshi ladder: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 18,803 | 0.5291 | 0.5451 | 0.5449 | 0.1829 | 0.1828 | 0.52607 | 0.52605 | -0.00002 | 0.46 |
| reb | 14,087 | 0.5618 | 0.5683 | 0.5685 | 0.1934 | 0.1934 | 0.55999 | 0.56010 | +0.00011 | -1.36 |
| ast | 10,726 | 0.5405 | 0.5475 | 0.5470 | 0.1852 | 0.1849 | 0.53769 | 0.53749 | -0.00020 | 1.21 |
| 3pm | 10,791 | 0.5283 | 0.5276 | 0.5274 | 0.1758 | 0.1757 | 0.52129 | 0.52123 | -0.00006 | 0.27 |

## ESPN pre-tip close: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 884 | 0.6920 | 0.6942 | 0.6932 | 0.2505 | 0.2500 | 0.69869 | 0.69728 | -0.00141 | 1.94 |
| reb | 901 | 0.6937 | 0.6916 | 0.6921 | 0.2493 | 0.2495 | 0.68957 | 0.68976 | +0.00019 | -0.78 |
| ast | 811 | 0.6783 | 0.6831 | 0.6810 | 0.2450 | 0.2440 | 0.68454 | 0.68462 | +0.00008 | -0.12 |
| 3pm | 776 | 0.6715 | 0.6752 | 0.6772 | 0.2411 | 0.2421 | 0.67415 | 0.67395 | -0.00020 | 0.24 |

## Calibration deciles (hit rate minus mean model P(over), by model-P decile; n shown; deciles under 100 rows omitted)

- kalshi pts incumbent: 0.0: +0.006 (n 1280), 0.1: -0.043 (n 2196), 0.2: -0.097 (n 2423), 0.3: -0.065 (n 2761), 0.4: -0.041 (n 3578), 0.5: +0.022 (n 2501), 0.6: +0.051 (n 2090), 0.7: +0.033 (n 1275), 0.8: +0.019 (n 646)
- kalshi pts candidate: 0.0: +0.004 (n 1276), 0.1: -0.043 (n 2228), 0.2: -0.098 (n 2389), 0.3: -0.071 (n 2762), 0.4: -0.040 (n 3577), 0.5: +0.024 (n 2512), 0.6: +0.045 (n 2089), 0.7: +0.046 (n 1274), 0.8: +0.016 (n 644)
- kalshi reb incumbent: 0.0: -0.017 (n 352), 0.1: -0.049 (n 1109), 0.2: -0.070 (n 2059), 0.3: -0.036 (n 2272), 0.4: +0.025 (n 3178), 0.5: +0.033 (n 1564), 0.6: +0.003 (n 1195), 0.7: +0.009 (n 1146), 0.8: -0.016 (n 807), 0.9: +0.008 (n 405)
- kalshi reb candidate: 0.0: -0.011 (n 336), 0.1: -0.046 (n 1123), 0.2: -0.074 (n 2049), 0.3: -0.035 (n 2280), 0.4: +0.022 (n 3158), 0.5: +0.030 (n 1580), 0.6: +0.012 (n 1187), 0.7: +0.003 (n 1146), 0.8: -0.014 (n 821), 0.9: +0.008 (n 407)
- kalshi ast incumbent: 0.0: -0.014 (n 667), 0.1: -0.051 (n 1009), 0.2: -0.052 (n 1942), 0.3: +0.002 (n 1337), 0.4: +0.006 (n 2203), 0.5: -0.003 (n 1052), 0.6: +0.015 (n 924), 0.7: +0.009 (n 772), 0.8: -0.013 (n 580), 0.9: -0.011 (n 240)
- kalshi ast candidate: 0.0: -0.013 (n 679), 0.1: -0.054 (n 1013), 0.2: -0.049 (n 1924), 0.3: -0.002 (n 1346), 0.4: +0.003 (n 2209), 0.5: +0.012 (n 1015), 0.6: +0.013 (n 954), 0.7: +0.006 (n 762), 0.8: -0.018 (n 587), 0.9: -0.017 (n 237)
- kalshi 3pm incumbent: 0.0: -0.026 (n 613), 0.1: -0.051 (n 1387), 0.2: -0.054 (n 2332), 0.3: -0.040 (n 1365), 0.4: -0.007 (n 1278), 0.5: -0.023 (n 1137), 0.6: +0.036 (n 1151), 0.7: +0.006 (n 811), 0.8: +0.015 (n 599), 0.9: +0.007 (n 118)
- kalshi 3pm candidate: 0.0: -0.028 (n 626), 0.1: -0.054 (n 1393), 0.2: -0.053 (n 2326), 0.3: -0.042 (n 1372), 0.4: +0.011 (n 1265), 0.5: -0.035 (n 1133), 0.6: +0.035 (n 1142), 0.7: +0.013 (n 821), 0.8: +0.009 (n 598), 0.9: +0.030 (n 115)
- espn pts incumbent: 0.4: +0.002 (n 338), 0.5: -0.051 (n 432)
- espn pts candidate: 0.4: -0.009 (n 333), 0.5: -0.043 (n 432)
- espn reb incumbent: 0.3: +0.013 (n 120), 0.4: +0.050 (n 467), 0.5: -0.021 (n 239)
- espn reb candidate: 0.3: +0.022 (n 120), 0.4: +0.048 (n 475), 0.5: -0.021 (n 236)
- espn ast incumbent: 0.3: +0.007 (n 116), 0.4: -0.032 (n 419), 0.5: -0.061 (n 189)
- espn ast candidate: 0.3: +0.013 (n 122), 0.4: -0.024 (n 427), 0.5: -0.074 (n 177)
- espn 3pm incumbent: 0.3: -0.005 (n 123), 0.4: -0.044 (n 316), 0.5: -0.008 (n 220)
- espn 3pm candidate: 0.3: +0.023 (n 127), 0.4: -0.042 (n 297), 0.5: -0.025 (n 235)

## Gated Kalshi ROI after fees (3% edge, blend fit on the first half of the ladder, bet on the second; z by game)

| Cell | inc ROI (n, z) | cand ROI (n, z) | inc GO | cand GO | ROI not lower |
|---|---|---|---|---|---|
| pts/YES | none | none | False | False | False |
| pts/NO | +2.1% (4,841, z 1.75) | +2.9% (4,844, z 2.03) | False | True | True |
| reb/YES | +33.9% (9, z 0.73) | +36.5% (8, z 0.64) | False | False | True |
| reb/NO | +7.1% (1,956, z 0.73) | +8.0% (1,881, z 1.14) | False | False | True |
| ast/YES | +28.4% (54, z 2.24) | +34.4% (61, z 2.79) | False | False | True |
| ast/NO | +1.9% (1,304, z 0.9) | +4.5% (1,344, z 1.3) | False | False | True |
| 3pm/YES | +63.0% (12, z 0.95) | +66.4% (14, z 1.16) | False | False | True |
| 3pm/NO | +10.6% (2,957, z 3.36) | +11.3% (3,043, z 3.63) | True | True | True |

Incumbent GO cells: ['3pm/NO']; kept by the candidate: ['3pm/NO']. Per-stat gate labels: {'incumbent': {'pts': 'NO-GO', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}, 'candidate': {'pts': 'GO (NO)', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}}

wrote nba/raw/v4/price_eval_f4_cand_fit2025_test2026.json and nba/raw/v4/price_eval_f4_cand_fit2025_test2026.md

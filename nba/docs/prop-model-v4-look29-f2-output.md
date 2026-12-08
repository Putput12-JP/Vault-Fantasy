incumbent rows check: {'rows': 109308, 'matched': 109308, 'missing': 0, 'max_abs_refit_diff': 0.0}
  kalshi pts  logloss market 0.5291  incumbent 0.5451 (t 3.89)  candidate 0.5447 (t 4.06)
  kalshi reb  logloss market 0.5618  incumbent 0.5683 (t 6.02)  candidate 0.5685 (t 6.11)
  kalshi ast  logloss market 0.5405  incumbent 0.5475 (t 5.86)  candidate 0.5470 (t 6.43)
  kalshi 3pm  logloss market 0.5283  incumbent 0.5276 (t 6.84)  candidate 0.5281 (t 6.45)
# V4 price evaluation: F2 look 29

Fit 2025, test 2026 (look 29). Identical rows: 27,799 candidate player-games (0 candidate rows had no walk row). ESPN source: 2025-26 pre-tip close. Kalshi source: ladder pre-tip price, 2025-26.

Change = candidate minus incumbent; for RMSE and log loss negative is better. Blended = logistic blend of price and model, 2-fold time cross-fit (each half scored with a blend fit on the other half). Price-metric halves are cut at each source's own median tip date (Kalshi 2026-03-09, ESPN 2026-04-29); RMSE halves are cut at the median tip of the candidate rows.

## Bars (prereg), per stat

| Stat | RMSE chg % h1 / h2 | RMSE t h1 / h2 | RMSE bar | Blended LL chg Kalshi h1 / h2 | Blended LL chg ESPN h1 / h2 | LL bar | worst other-stat RMSE % | others bar | stat |
|---|---|---|---|---|---|---|---|---|---|
| pts | -0.080 / -0.118 | 2.22 / 3.26 | FAIL | -0.00001 / -0.00005 | -0.00015 / +0.00003 | PASS | +0.011 | PASS | **FAIL** |
| reb | -0.040 / +0.007 | 0.88 / -0.20 | FAIL | +0.00001 / -0.00004 | -0.00071 / +0.00015 | PASS | +0.011 | PASS | **FAIL** |
| ast | -0.051 / -0.047 | 0.91 / 0.78 | FAIL | +0.00003 / -0.00062 | +0.00210 / +0.00119 | FAIL | +0.011 | PASS | **FAIL** |
| 3pm | -0.080 / +0.011 | 2.49 / -0.31 | FAIL | +0.00027 / +0.00030 | +0.00007 / -0.00046 | PASS | +0.007 | PASS | **FAIL** |

**Family backtest verdict: FAIL** (a stat must pass RMSE, blended log loss and the others bar on both halves).

## Ship gate (informational for this look)

| Gate | Result |
|---|---|
| 1. every incumbent GO cell still GO, gated ROI not lower | True (incumbent GO cells 1, kept 1) |
| 2. pooled blended LL better by 0.0010, clustered t 2.5 | FAIL: all +0.0000 (t 0.04), Kalshi +0.0000, ESPN -0.0002 (improvement = incumbent minus candidate) |
| 3. forward shadow | not available (2026-27 forward only) |

## Projection accuracy (all candidate rows)

| Stat | n | RMSE inc | RMSE cand | chg % | t | MAE inc | MAE cand | bias inc | bias cand | mean abs shift |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 27,799 | 5.8310 | 5.8253 | -0.098 | 3.87 | 4.4534 | 4.4501 | +0.0763 | +0.0949 | 0.1334 |
| reb | 27,799 | 2.4310 | 2.4306 | -0.016 | 0.57 | 1.8429 | 1.8440 | +0.0143 | +0.0294 | 0.0564 |
| ast | 27,799 | 1.7845 | 1.7836 | -0.049 | 1.19 | 1.3180 | 1.3184 | +0.0030 | +0.0184 | 0.0494 |
| 3pm | 27,799 | 1.2205 | 1.2201 | -0.035 | 1.49 | 0.8879 | 0.8878 | +0.0164 | +0.0156 | 0.0232 |

## Kalshi ladder: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 18,803 | 0.5291 | 0.5451 | 0.5447 | 0.1829 | 0.1827 | 0.52607 | 0.52604 | -0.00003 | 0.50 |
| reb | 14,087 | 0.5618 | 0.5683 | 0.5685 | 0.1934 | 0.1935 | 0.55999 | 0.55997 | -0.00002 | 0.16 |
| ast | 10,726 | 0.5405 | 0.5475 | 0.5470 | 0.1852 | 0.1849 | 0.53769 | 0.53738 | -0.00030 | 1.30 |
| 3pm | 10,791 | 0.5283 | 0.5276 | 0.5281 | 0.1758 | 0.1760 | 0.52129 | 0.52157 | +0.00028 | -1.45 |

## ESPN pre-tip close: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 884 | 0.6920 | 0.6942 | 0.6937 | 0.2505 | 0.2502 | 0.69869 | 0.69860 | -0.00009 | 0.48 |
| reb | 901 | 0.6937 | 0.6916 | 0.6913 | 0.2493 | 0.2491 | 0.68957 | 0.68930 | -0.00027 | 0.71 |
| ast | 811 | 0.6783 | 0.6831 | 0.6831 | 0.2450 | 0.2450 | 0.68454 | 0.68615 | +0.00160 | -2.84 |
| 3pm | 776 | 0.6715 | 0.6752 | 0.6762 | 0.2411 | 0.2417 | 0.67415 | 0.67391 | -0.00024 | 0.56 |

## Calibration deciles (hit rate minus mean model P(over), by model-P decile; n shown; deciles under 100 rows omitted)

- kalshi pts incumbent: 0.0: +0.006 (n 1280), 0.1: -0.043 (n 2196), 0.2: -0.097 (n 2423), 0.3: -0.065 (n 2761), 0.4: -0.041 (n 3578), 0.5: +0.022 (n 2501), 0.6: +0.051 (n 2090), 0.7: +0.033 (n 1275), 0.8: +0.019 (n 646)
- kalshi pts candidate: 0.0: +0.004 (n 1275), 0.1: -0.041 (n 2210), 0.2: -0.097 (n 2402), 0.3: -0.071 (n 2713), 0.4: -0.041 (n 3606), 0.5: +0.023 (n 2517), 0.6: +0.043 (n 2094), 0.7: +0.036 (n 1281), 0.8: +0.025 (n 647)
- kalshi reb incumbent: 0.0: -0.017 (n 352), 0.1: -0.049 (n 1109), 0.2: -0.070 (n 2059), 0.3: -0.036 (n 2272), 0.4: +0.025 (n 3178), 0.5: +0.033 (n 1564), 0.6: +0.003 (n 1195), 0.7: +0.009 (n 1146), 0.8: -0.016 (n 807), 0.9: +0.008 (n 405)
- kalshi reb candidate: 0.0: -0.019 (n 337), 0.1: -0.048 (n 1107), 0.2: -0.070 (n 2040), 0.3: -0.038 (n 2284), 0.4: +0.020 (n 3160), 0.5: +0.026 (n 1587), 0.6: +0.011 (n 1184), 0.7: +0.002 (n 1170), 0.8: -0.012 (n 814), 0.9: +0.009 (n 404)
- kalshi ast incumbent: 0.0: -0.014 (n 667), 0.1: -0.051 (n 1009), 0.2: -0.052 (n 1942), 0.3: +0.002 (n 1337), 0.4: +0.006 (n 2203), 0.5: -0.003 (n 1052), 0.6: +0.015 (n 924), 0.7: +0.009 (n 772), 0.8: -0.013 (n 580), 0.9: -0.011 (n 240)
- kalshi ast candidate: 0.0: -0.015 (n 642), 0.1: -0.062 (n 986), 0.2: -0.053 (n 1919), 0.3: -0.012 (n 1314), 0.4: +0.002 (n 2187), 0.5: -0.007 (n 1075), 0.6: +0.004 (n 962), 0.7: +0.014 (n 785), 0.8: -0.020 (n 596), 0.9: -0.024 (n 260)
- kalshi 3pm incumbent: 0.0: -0.026 (n 613), 0.1: -0.051 (n 1387), 0.2: -0.054 (n 2332), 0.3: -0.040 (n 1365), 0.4: -0.007 (n 1278), 0.5: -0.023 (n 1137), 0.6: +0.036 (n 1151), 0.7: +0.006 (n 811), 0.8: +0.015 (n 599), 0.9: +0.007 (n 118)
- kalshi 3pm candidate: 0.0: -0.027 (n 612), 0.1: -0.052 (n 1387), 0.2: -0.054 (n 2328), 0.3: -0.034 (n 1387), 0.4: +0.004 (n 1273), 0.5: -0.040 (n 1124), 0.6: +0.037 (n 1153), 0.7: +0.003 (n 813), 0.8: +0.020 (n 606), 0.9: +0.017 (n 108)
- espn pts incumbent: 0.4: +0.002 (n 338), 0.5: -0.051 (n 432)
- espn pts candidate: 0.4: -0.003 (n 344), 0.5: -0.054 (n 425)
- espn reb incumbent: 0.3: +0.013 (n 120), 0.4: +0.050 (n 467), 0.5: -0.021 (n 239)
- espn reb candidate: 0.3: -0.005 (n 115), 0.4: +0.053 (n 464), 0.5: -0.023 (n 249)
- espn ast incumbent: 0.3: +0.007 (n 116), 0.4: -0.032 (n 419), 0.5: -0.061 (n 189)
- espn ast candidate: 0.3: +0.006 (n 117), 0.4: -0.028 (n 427), 0.5: -0.063 (n 181)
- espn 3pm incumbent: 0.3: -0.005 (n 123), 0.4: -0.044 (n 316), 0.5: -0.008 (n 220)
- espn 3pm candidate: 0.3: -0.016 (n 124), 0.4: -0.030 (n 312), 0.5: -0.016 (n 226)

## Gated Kalshi ROI after fees (3% edge, blend fit on the first half of the ladder, bet on the second; z by game)

| Cell | inc ROI (n, z) | cand ROI (n, z) | inc GO | cand GO | ROI not lower |
|---|---|---|---|---|---|
| pts/YES | none | none | False | False | False |
| pts/NO | +2.1% (4,841, z 1.75) | +1.9% (4,943, z 1.57) | False | False | False |
| reb/YES | +33.9% (9, z 0.73) | +36.5% (8, z 0.64) | False | False | True |
| reb/NO | +7.1% (1,956, z 0.73) | +6.4% (1,966, z 0.8) | False | False | False |
| ast/YES | +28.4% (54, z 2.24) | +48.8% (65, z 2.52) | False | False | True |
| ast/NO | +1.9% (1,304, z 0.9) | +7.1% (1,400, z 1.95) | False | False | True |
| 3pm/YES | +63.0% (12, z 0.95) | +104.8% (9, z 1.37) | False | False | True |
| 3pm/NO | +10.6% (2,957, z 3.36) | +11.3% (3,062, z 3.56) | True | True | True |

Incumbent GO cells: ['3pm/NO']; kept by the candidate: ['3pm/NO']. Per-stat gate labels: {'incumbent': {'pts': 'NO-GO', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}, 'candidate': {'pts': 'NO-GO', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}}

wrote nba/raw/v4/price_eval_eval_fit2025_test2026.json and nba/raw/v4/price_eval_eval_fit2025_test2026.md

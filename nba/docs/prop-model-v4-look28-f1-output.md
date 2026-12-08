incumbent rows check: {'rows': 109308, 'matched': 109308, 'missing': 0, 'max_abs_refit_diff': 0.0}
  kalshi pts  logloss market 0.5291  incumbent 0.5451 (t 3.89)  candidate 0.5453 (t 3.61)
  kalshi reb  logloss market 0.5618  incumbent 0.5683 (t 6.02)  candidate 0.5682 (t 6.07)
  kalshi ast  logloss market 0.5405  incumbent 0.5475 (t 5.86)  candidate 0.5471 (t 6.34)
  kalshi 3pm  logloss market 0.5283  incumbent 0.5276 (t 6.84)  candidate 0.5278 (t 6.85)
# V4 price evaluation: F1 look 28

Fit 2025, test 2026 (look 28). Identical rows: 27,799 candidate player-games (0 candidate rows had no walk row). ESPN source: 2025-26 pre-tip close. Kalshi source: ladder pre-tip price, 2025-26.

Change = candidate minus incumbent; for RMSE and log loss negative is better. Blended = logistic blend of price and model, 2-fold time cross-fit (each half scored with a blend fit on the other half). Price-metric halves are cut at each source's own median tip date (Kalshi 2026-03-09, ESPN 2026-04-29); RMSE halves are cut at the median tip of the candidate rows.

## Bars (prereg), per stat

| Stat | RMSE chg % h1 / h2 | RMSE t h1 / h2 | RMSE bar | Blended LL chg Kalshi h1 / h2 | Blended LL chg ESPN h1 / h2 | LL bar | worst other-stat RMSE % | others bar | stat |
|---|---|---|---|---|---|---|---|---|---|
| pts | +0.016 / -0.036 | -0.47 / 1.03 | FAIL | +0.00015 / +0.00005 | +0.00040 / +0.00038 | PASS | +0.039 | PASS | **FAIL** |
| reb | -0.012 / +0.039 | 0.30 / -1.02 | FAIL | +0.00044 / -0.00000 | -0.00016 / -0.00023 | PASS | +0.016 | PASS | **FAIL** |
| ast | -0.018 / -0.064 | 0.39 / 1.18 | FAIL | +0.00029 / -0.00059 | +0.00021 / +0.00044 | PASS | +0.039 | PASS | **FAIL** |
| 3pm | +0.012 / -0.039 | -0.30 / 1.03 | FAIL | +0.00017 / -0.00013 | -0.00033 / -0.00014 | PASS | +0.039 | PASS | **FAIL** |

**Family backtest verdict: FAIL** (a stat must pass RMSE, blended log loss and the others bar on both halves).

## Ship gate (informational for this look)

| Gate | Result |
|---|---|
| 1. every incumbent GO cell still GO, gated ROI not lower | True (incumbent GO cells 1, kept 1) |
| 2. pooled blended LL better by 0.0010, clustered t 2.5 | FAIL: all -0.0001 (t -0.83), Kalshi -0.0001, ESPN -0.0001 (improvement = incumbent minus candidate) |
| 3. forward shadow | not available (2026-27 forward only) |

## Projection accuracy (all candidate rows)

| Stat | n | RMSE inc | RMSE cand | chg % | t | MAE inc | MAE cand | bias inc | bias cand | mean abs shift |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 27,799 | 5.8310 | 5.8304 | -0.010 | 0.41 | 4.4534 | 4.4518 | +0.0763 | +0.0634 | 0.1326 |
| reb | 27,799 | 2.4310 | 2.4313 | +0.014 | -0.50 | 1.8429 | 1.8436 | +0.0143 | +0.0060 | 0.0601 |
| ast | 27,799 | 1.7845 | 1.7837 | -0.041 | 1.14 | 1.3180 | 1.3176 | +0.0030 | +0.0053 | 0.0482 |
| 3pm | 27,799 | 1.2205 | 1.2203 | -0.013 | 0.50 | 0.8879 | 0.8876 | +0.0164 | +0.0166 | 0.0263 |

## Kalshi ladder: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 18,803 | 0.5291 | 0.5451 | 0.5453 | 0.1829 | 0.1830 | 0.52607 | 0.52617 | +0.00010 | -1.74 |
| reb | 14,087 | 0.5618 | 0.5683 | 0.5682 | 0.1934 | 0.1933 | 0.55999 | 0.56020 | +0.00021 | -1.62 |
| ast | 10,726 | 0.5405 | 0.5475 | 0.5471 | 0.1852 | 0.1850 | 0.53769 | 0.53752 | -0.00016 | 0.77 |
| 3pm | 10,791 | 0.5283 | 0.5276 | 0.5278 | 0.1758 | 0.1759 | 0.52129 | 0.52132 | +0.00003 | -0.12 |

## ESPN pre-tip close: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 884 | 0.6920 | 0.6942 | 0.6935 | 0.2505 | 0.2501 | 0.69869 | 0.69908 | +0.00039 | -1.64 |
| reb | 901 | 0.6937 | 0.6916 | 0.6914 | 0.2493 | 0.2491 | 0.68957 | 0.68937 | -0.00020 | 0.57 |
| ast | 811 | 0.6783 | 0.6831 | 0.6824 | 0.2450 | 0.2447 | 0.68454 | 0.68488 | +0.00033 | -0.73 |
| 3pm | 776 | 0.6715 | 0.6752 | 0.6745 | 0.2411 | 0.2408 | 0.67415 | 0.67393 | -0.00022 | 0.91 |

## Calibration deciles (hit rate minus mean model P(over), by model-P decile; n shown; deciles under 100 rows omitted)

- kalshi pts incumbent: 0.0: +0.006 (n 1280), 0.1: -0.043 (n 2196), 0.2: -0.097 (n 2423), 0.3: -0.065 (n 2761), 0.4: -0.041 (n 3578), 0.5: +0.022 (n 2501), 0.6: +0.051 (n 2090), 0.7: +0.033 (n 1275), 0.8: +0.019 (n 646)
- kalshi pts candidate: 0.0: +0.008 (n 1319), 0.1: -0.045 (n 2229), 0.2: -0.090 (n 2406), 0.3: -0.064 (n 2732), 0.4: -0.044 (n 3590), 0.5: +0.027 (n 2514), 0.6: +0.054 (n 2057), 0.7: +0.039 (n 1274), 0.8: +0.009 (n 631)
- kalshi reb incumbent: 0.0: -0.017 (n 352), 0.1: -0.049 (n 1109), 0.2: -0.070 (n 2059), 0.3: -0.036 (n 2272), 0.4: +0.025 (n 3178), 0.5: +0.033 (n 1564), 0.6: +0.003 (n 1195), 0.7: +0.009 (n 1146), 0.8: -0.016 (n 807), 0.9: +0.008 (n 405)
- kalshi reb candidate: 0.0: -0.016 (n 364), 0.1: -0.044 (n 1145), 0.2: -0.072 (n 2078), 0.3: -0.025 (n 2301), 0.4: +0.026 (n 3162), 0.5: +0.037 (n 1537), 0.6: +0.014 (n 1184), 0.7: +0.003 (n 1134), 0.8: -0.014 (n 794), 0.9: +0.008 (n 388)
- kalshi ast incumbent: 0.0: -0.014 (n 667), 0.1: -0.051 (n 1009), 0.2: -0.052 (n 1942), 0.3: +0.002 (n 1337), 0.4: +0.006 (n 2203), 0.5: -0.003 (n 1052), 0.6: +0.015 (n 924), 0.7: +0.009 (n 772), 0.8: -0.013 (n 580), 0.9: -0.011 (n 240)
- kalshi ast candidate: 0.0: -0.015 (n 681), 0.1: -0.054 (n 1016), 0.2: -0.045 (n 1914), 0.3: -0.005 (n 1354), 0.4: +0.004 (n 2196), 0.5: +0.001 (n 1036), 0.6: +0.013 (n 960), 0.7: +0.003 (n 736), 0.8: -0.006 (n 598), 0.9: -0.014 (n 235)
- kalshi 3pm incumbent: 0.0: -0.026 (n 613), 0.1: -0.051 (n 1387), 0.2: -0.054 (n 2332), 0.3: -0.040 (n 1365), 0.4: -0.007 (n 1278), 0.5: -0.023 (n 1137), 0.6: +0.036 (n 1151), 0.7: +0.006 (n 811), 0.8: +0.015 (n 599), 0.9: +0.007 (n 118)
- kalshi 3pm candidate: 0.0: -0.020 (n 628), 0.1: -0.050 (n 1382), 0.2: -0.058 (n 2322), 0.3: -0.037 (n 1371), 0.4: -0.005 (n 1285), 0.5: -0.030 (n 1093), 0.6: +0.036 (n 1195), 0.7: +0.009 (n 781), 0.8: +0.016 (n 622), 0.9: +0.020 (n 112)
- espn pts incumbent: 0.4: +0.002 (n 338), 0.5: -0.051 (n 432)
- espn pts candidate: 0.4: -0.013 (n 352), 0.5: -0.038 (n 428)
- espn reb incumbent: 0.3: +0.013 (n 120), 0.4: +0.050 (n 467), 0.5: -0.021 (n 239)
- espn reb candidate: 0.3: +0.024 (n 122), 0.4: +0.056 (n 484), 0.5: -0.032 (n 225)
- espn ast incumbent: 0.3: +0.007 (n 116), 0.4: -0.032 (n 419), 0.5: -0.061 (n 189)
- espn ast candidate: 0.3: +0.029 (n 125), 0.4: -0.030 (n 428), 0.5: -0.055 (n 173)
- espn 3pm incumbent: 0.3: -0.005 (n 123), 0.4: -0.044 (n 316), 0.5: -0.008 (n 220)
- espn 3pm candidate: 0.3: +0.004 (n 136), 0.4: -0.047 (n 319), 0.5: +0.011 (n 209)

## Gated Kalshi ROI after fees (3% edge, blend fit on the first half of the ladder, bet on the second; z by game)

| Cell | inc ROI (n, z) | cand ROI (n, z) | inc GO | cand GO | ROI not lower |
|---|---|---|---|---|---|
| pts/YES | none | none | False | False | False |
| pts/NO | +2.1% (4,841, z 1.75) | +1.6% (5,105, z 1.31) | False | False | False |
| reb/YES | +33.9% (9, z 0.73) | +39.7% (7, z 0.54) | False | False | True |
| reb/NO | +7.1% (1,956, z 0.73) | +7.5% (1,910, z 0.99) | False | False | True |
| ast/YES | +28.4% (54, z 2.24) | +42.6% (60, z 3.5) | False | False | True |
| ast/NO | +1.9% (1,304, z 0.9) | +4.0% (1,310, z 1.26) | False | False | True |
| 3pm/YES | +63.0% (12, z 0.95) | +72.6% (12, z 1.11) | False | False | True |
| 3pm/NO | +10.6% (2,957, z 3.36) | +10.7% (3,025, z 3.55) | True | True | True |

Incumbent GO cells: ['3pm/NO']; kept by the candidate: ['3pm/NO']. Per-stat gate labels: {'incumbent': {'pts': 'NO-GO', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}, 'candidate': {'pts': 'NO-GO', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}}

wrote nba/raw/v4/price_eval_eval_fit2025_test2026.json and nba/raw/v4/price_eval_eval_fit2025_test2026.md

incumbent rows check: {'rows': 109308, 'matched': 109308, 'missing': 0, 'max_abs_refit_diff': 0.0}
  kalshi pts  logloss market 0.5291  incumbent 0.5451 (t 3.89)  candidate 0.5445 (t 4.06)
  kalshi reb  logloss market 0.5618  incumbent 0.5683 (t 6.02)  candidate 0.5686 (t 6.04)
  kalshi ast  logloss market 0.5405  incumbent 0.5475 (t 5.86)  candidate 0.5472 (t 6.06)
  kalshi 3pm  logloss market 0.5283  incumbent 0.5276 (t 6.84)  candidate 0.5280 (t 6.46)
# V4 price evaluation: F3 look 30

Fit 2025, test 2026 (look 30). Identical rows: 27,799 candidate player-games (0 candidate rows had no walk row). ESPN source: 2025-26 pre-tip close. Kalshi source: ladder pre-tip price, 2025-26.

Change = candidate minus incumbent; for RMSE and log loss negative is better. Blended = logistic blend of price and model, 2-fold time cross-fit (each half scored with a blend fit on the other half). Price-metric halves are cut at each source's own median tip date (Kalshi 2026-03-09, ESPN 2026-04-29); RMSE halves are cut at the median tip of the candidate rows.

## Bars (prereg), per stat

| Stat | RMSE chg % h1 / h2 | RMSE t h1 / h2 | RMSE bar | Blended LL chg Kalshi h1 / h2 | Blended LL chg ESPN h1 / h2 | LL bar | worst other-stat RMSE % | others bar | stat |
|---|---|---|---|---|---|---|---|---|---|
| pts | +0.023 / -0.092 | -0.43 / 1.54 | FAIL | -0.00004 / -0.00004 | +0.00234 / +0.00180 | FAIL | +0.127 | PASS | **FAIL** |
| reb | +0.030 / +0.006 | -0.52 / -0.08 | FAIL | -0.00026 / +0.00001 | +0.00289 / -0.00073 | FAIL | +0.127 | PASS | **FAIL** |
| ast | +0.127 / -0.145 | -2.09 / 1.56 | FAIL | +0.00071 / -0.00052 | +0.00119 / -0.00137 | FAIL | +0.071 | PASS | **FAIL** |
| 3pm | +0.071 / +0.064 | -2.08 / -1.23 | FAIL | +0.00043 / +0.00016 | -0.00059 / -0.00031 | PASS | +0.127 | PASS | **FAIL** |

**Family backtest verdict: FAIL** (a stat must pass RMSE, blended log loss and the others bar on both halves).

## Ship gate (informational for this look)

| Gate | Result |
|---|---|
| 1. every incumbent GO cell still GO, gated ROI not lower | False (incumbent GO cells 1, kept 1) |
| 2. pooled blended LL better by 0.0010, clustered t 2.5 | FAIL: all -0.0001 (t -0.76), Kalshi -0.0000, ESPN -0.0007 (improvement = incumbent minus candidate) |
| 3. forward shadow | not available (2026-27 forward only) |

## Projection accuracy (all candidate rows)

| Stat | n | RMSE inc | RMSE cand | chg % | t | MAE inc | MAE cand | bias inc | bias cand | mean abs shift |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 27,799 | 5.8310 | 5.8290 | -0.034 | 0.85 | 4.4534 | 4.4528 | +0.0763 | +0.0836 | 0.2028 |
| reb | 27,799 | 2.4310 | 2.4314 | +0.018 | -0.38 | 1.8429 | 1.8439 | +0.0143 | +0.0240 | 0.0805 |
| ast | 27,799 | 1.7845 | 1.7843 | -0.010 | 0.18 | 1.3180 | 1.3181 | +0.0030 | +0.0039 | 0.0692 |
| 3pm | 27,799 | 1.2205 | 1.2213 | +0.067 | -2.17 | 0.8879 | 0.8882 | +0.0164 | +0.0172 | 0.0262 |

## Kalshi ladder: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 18,803 | 0.5291 | 0.5451 | 0.5445 | 0.1829 | 0.1827 | 0.52607 | 0.52603 | -0.00004 | 0.54 |
| reb | 14,087 | 0.5618 | 0.5683 | 0.5686 | 0.1934 | 0.1935 | 0.55999 | 0.55988 | -0.00011 | 0.62 |
| ast | 10,726 | 0.5405 | 0.5475 | 0.5472 | 0.1852 | 0.1852 | 0.53769 | 0.53776 | +0.00008 | -0.28 |
| 3pm | 10,791 | 0.5283 | 0.5276 | 0.5280 | 0.1758 | 0.1760 | 0.52129 | 0.52159 | +0.00030 | -1.48 |

## ESPN pre-tip close: log loss and Brier

| Stat | n | market LL | inc model LL | cand model LL | inc Brier | cand Brier | inc blended LL | cand blended LL | blended chg | t (improve) |
|---|---|---|---|---|---|---|---|---|---|---|
| pts | 884 | 0.6920 | 0.6942 | 0.6933 | 0.2505 | 0.2500 | 0.69869 | 0.70084 | +0.00215 | -2.51 |
| reb | 901 | 0.6937 | 0.6916 | 0.6919 | 0.2493 | 0.2494 | 0.68957 | 0.69063 | +0.00106 | -0.98 |
| ast | 811 | 0.6783 | 0.6831 | 0.6793 | 0.2450 | 0.2432 | 0.68454 | 0.68434 | -0.00021 | 0.22 |
| 3pm | 776 | 0.6715 | 0.6752 | 0.6742 | 0.2411 | 0.2407 | 0.67415 | 0.67372 | -0.00043 | 0.96 |

## Calibration deciles (hit rate minus mean model P(over), by model-P decile; n shown; deciles under 100 rows omitted)

- kalshi pts incumbent: 0.0: +0.006 (n 1280), 0.1: -0.043 (n 2196), 0.2: -0.097 (n 2423), 0.3: -0.065 (n 2761), 0.4: -0.041 (n 3578), 0.5: +0.022 (n 2501), 0.6: +0.051 (n 2090), 0.7: +0.033 (n 1275), 0.8: +0.019 (n 646)
- kalshi pts candidate: 0.0: +0.004 (n 1335), 0.1: -0.042 (n 2209), 0.2: -0.097 (n 2433), 0.3: -0.063 (n 2723), 0.4: -0.038 (n 3567), 0.5: +0.023 (n 2509), 0.6: +0.054 (n 2073), 0.7: +0.035 (n 1270), 0.8: +0.017 (n 627)
- kalshi reb incumbent: 0.0: -0.017 (n 352), 0.1: -0.049 (n 1109), 0.2: -0.070 (n 2059), 0.3: -0.036 (n 2272), 0.4: +0.025 (n 3178), 0.5: +0.033 (n 1564), 0.6: +0.003 (n 1195), 0.7: +0.009 (n 1146), 0.8: -0.016 (n 807), 0.9: +0.008 (n 405)
- kalshi reb candidate: 0.0: -0.025 (n 342), 0.1: -0.044 (n 1106), 0.2: -0.075 (n 2000), 0.3: -0.035 (n 2326), 0.4: +0.017 (n 3092), 0.5: +0.026 (n 1594), 0.6: +0.009 (n 1221), 0.7: +0.001 (n 1187), 0.8: -0.025 (n 807), 0.9: +0.014 (n 412)
- kalshi ast incumbent: 0.0: -0.014 (n 667), 0.1: -0.051 (n 1009), 0.2: -0.052 (n 1942), 0.3: +0.002 (n 1337), 0.4: +0.006 (n 2203), 0.5: -0.003 (n 1052), 0.6: +0.015 (n 924), 0.7: +0.009 (n 772), 0.8: -0.013 (n 580), 0.9: -0.011 (n 240)
- kalshi ast candidate: 0.0: -0.016 (n 715), 0.1: -0.051 (n 1025), 0.2: -0.042 (n 1941), 0.3: +0.018 (n 1380), 0.4: +0.006 (n 2172), 0.5: +0.009 (n 1066), 0.6: +0.016 (n 887), 0.7: +0.015 (n 764), 0.8: -0.013 (n 538), 0.9: -0.015 (n 238)
- kalshi 3pm incumbent: 0.0: -0.026 (n 613), 0.1: -0.051 (n 1387), 0.2: -0.054 (n 2332), 0.3: -0.040 (n 1365), 0.4: -0.007 (n 1278), 0.5: -0.023 (n 1137), 0.6: +0.036 (n 1151), 0.7: +0.006 (n 811), 0.8: +0.015 (n 599), 0.9: +0.007 (n 118)
- kalshi 3pm candidate: 0.0: -0.025 (n 624), 0.1: -0.049 (n 1395), 0.2: -0.053 (n 2327), 0.3: -0.031 (n 1377), 0.4: -0.010 (n 1280), 0.5: -0.022 (n 1131), 0.6: +0.032 (n 1152), 0.7: +0.009 (n 786), 0.8: +0.018 (n 605), 0.9: +0.022 (n 114)
- espn pts incumbent: 0.4: +0.002 (n 338), 0.5: -0.051 (n 432)
- espn pts candidate: 0.4: -0.019 (n 373), 0.5: -0.037 (n 394)
- espn reb incumbent: 0.3: +0.013 (n 120), 0.4: +0.050 (n 467), 0.5: -0.021 (n 239)
- espn reb candidate: 0.3: -0.004 (n 123), 0.4: +0.064 (n 493), 0.5: -0.051 (n 216)
- espn ast incumbent: 0.3: +0.007 (n 116), 0.4: -0.032 (n 419), 0.5: -0.061 (n 189)
- espn ast candidate: 0.3: -0.011 (n 150), 0.4: -0.018 (n 420), 0.5: -0.037 (n 166)
- espn 3pm incumbent: 0.3: -0.005 (n 123), 0.4: -0.044 (n 316), 0.5: -0.008 (n 220)
- espn 3pm candidate: 0.3: -0.002 (n 136), 0.4: -0.038 (n 320), 0.5: +0.015 (n 214)

## Gated Kalshi ROI after fees (3% edge, blend fit on the first half of the ladder, bet on the second; z by game)

| Cell | inc ROI (n, z) | cand ROI (n, z) | inc GO | cand GO | ROI not lower |
|---|---|---|---|---|---|
| pts/YES | none | none | False | False | False |
| pts/NO | +2.1% (4,841, z 1.75) | +2.1% (4,865, z 1.19) | False | False | True |
| reb/YES | +33.9% (9, z 0.73) | +3.5% (15, z 0.32) | False | False | False |
| reb/NO | +7.1% (1,956, z 0.73) | +6.8% (2,068, z 1.04) | False | False | False |
| ast/YES | +28.4% (54, z 2.24) | +30.3% (41, z 2.4) | False | False | True |
| ast/NO | +1.9% (1,304, z 0.9) | +6.1% (1,333, z 1.32) | False | False | True |
| 3pm/YES | +63.0% (12, z 0.95) | +51.5% (9, z 0.32) | False | False | False |
| 3pm/NO | +10.6% (2,957, z 3.36) | +9.8% (3,153, z 3.46) | True | True | False |

Incumbent GO cells: ['3pm/NO']; kept by the candidate: ['3pm/NO']. Per-stat gate labels: {'incumbent': {'pts': 'NO-GO', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}, 'candidate': {'pts': 'NO-GO', 'reb': 'WATCH (YES)', 'ast': 'WATCH (YES)', '3pm': 'GO (NO)', 'pra': 'NO-GO', 'pr': 'NO-GO', 'pa': 'NO-GO', 'ra': 'NO-GO'}}

wrote nba/raw/v4/price_eval_f3_cand_fit2025_test2026.json and nba/raw/v4/price_eval_f3_cand_fit2025_test2026.md

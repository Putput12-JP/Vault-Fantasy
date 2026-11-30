# Minutes GP2 phase 5: refit on GP minutes, results (rule: [minutes-gp2-phase5.md](minutes-gp2-phase5.md))

`data/minutes_phase5.json` holds every number. Fit 2024-25, test 2025-26, point-estimate comparison. B = published (v2 minutes), S0 = GP minutes with the live frozen stacker, variance and calibration, S1 = GP minutes, everything refit.

## Projection MAE (test season)

| | mean | pts | reb | ast | 3pm | pra | pr | pa | ra |
|---|---|---|---|---|---|---|---|---|---|
| B | 3.4316 | 4.509 | 1.862 | 1.324 | 0.891 | 5.917 | 5.426 | 4.969 | 2.555 |
| S0 | 3.3933 | 4.466 | 1.849 | 1.321 | 0.891 | 5.825 | 5.353 | 4.908 | 2.533 |
| S1 | 3.3845 | 4.455 | 1.844 | 1.318 | 0.888 | 5.81 | 5.339 | 4.896 | 2.526 |

## ESPN pre-tip close lines, model log loss

| | mean | pts | reb | ast | 3pm | pra | pr | pa | ra |
|---|---|---|---|---|---|---|---|---|---|
| B | 0.69435 | 0.6967 | 0.6955 | 0.6813 | 0.6778 | 0.7091 | 0.6978 | 0.7056 | 0.691 |
| S0 | 0.69273 | 0.6966 | 0.6917 | 0.6826 | 0.6764 | 0.7044 | 0.7019 | 0.7048 | 0.6834 |
| S1 | 0.69201 | 0.6947 | 0.6898 | 0.6834 | 0.6755 | 0.7044 | 0.7024 | 0.7039 | 0.682 |
| rows | | 884 | 901 | 811 | 776 | 403 | 457 | 392 | 583 |
| market | | 0.692 | 0.6937 | 0.6783 | 0.6715 | 0.6913 | 0.6911 | 0.6902 | 0.69 |

## Kalshi ladders, model log loss

| | mean | pts | reb | ast | 3pm |
|---|---|---|---|---|---|
| B | 0.55173 | 0.5543 | 0.575 | 0.5482 | 0.5294 |
| S0 | 0.55157 | 0.5557 | 0.5716 | 0.5493 | 0.5297 |
| S1 | 0.54707 | 0.5449 | 0.5686 | 0.5472 | 0.5276 |
| rows | | 18803 | 14087 | 10726 | 10791 |
| market | | 0.5291 | 0.5618 | 0.5405 | 0.5283 |

Mean MAE gain S0 minus S1: 0.0088; mismatch cost (S0 minus B) -0.0384 (negative = GP minutes already help even with the old fit). Mean log loss gain S0 minus S1: ESPN 0.00071, Kalshi 0.0045.

## Rule

1_mae PASS, 2_espn_logloss PASS, 3_kalshi_logloss PASS, 4_calibration_vs_market FAIL

**DO NOT ADOPT**

# Minutes GP2 phase 2: P(plays) with injury status, results, 2025-26 (rule: [minutes-gp2-phase2.md](minutes-gp2-phase2.md))

Fit rows 34,161 (2024-25), test rows 34,443 (2025-26). `data/minutes_pplays.json` holds every number.

## Play rate by status and role (both seasons; context only)

| Status | Role | n | Played | Mean C3 P |
|---|---|---|---|---|
| none | starter | 22657 | 0.9715 | 0.9696 |
| none | other | 40896 | 0.7055 | 0.6945 |
| Questionable | starter | 311 | 0.5981 | 0.9272 |
| Questionable | other | 274 | 0.4197 | 0.6615 |
| Probable | starter | 146 | 0.9589 | 0.9662 |
| Probable | other | 87 | 0.8161 | 0.7488 |
| Doubtful | starter | 0 | None | None |
| Doubtful | other | 0 | None | None |
| Available | starter | 2298 | 0.9887 | 0.9492 |
| Available | other | 1935 | 0.7788 | 0.6958 |

## Test scores

Brier: C3 0.09364, P2 0.09283, gain +0.00081 (t 3.1, 1308 games). Log loss: C3 0.30248, P2 0.29672.
Expected-minutes MAE (DNP = 0, v2 minutes, rescaled to T): C3 5.1405, P2 5.1407, gain -0.0001 (t 0.21).
Worst reliability-decile gap: C3 0.0479, P2 0.048.

## By status (test)

| Status | n | Played | C3 mean | P2 mean | Brier C3 | Brier P2 |
|---|---|---|---|---|---|---|
| none | 31888 | 0.8044 | 0.7929 | 0.7967 | 0.092 | 0.09192 |
| Questionable | 411 | 0.5426 | 0.7947 | 0.4421 | 0.32012 | 0.30197 |
| Probable | 157 | 0.9299 | 0.8841 | 0.8795 | 0.05595 | 0.05754 |
| Available | 1987 | 0.8948 | 0.8296 | 0.8873 | 0.07607 | 0.06704 |

## Reliability by decile (test)

| Decile | C3 pred | C3 actual | P2 pred | P2 actual | n |
|---|---|---|---|---|---|
| 1 | 0.2121 | 0.2526 | 0.2078 | 0.2558 | 3444 |
| 2 | 0.4638 | 0.4689 | 0.4676 | 0.4672 | 3444 |
| 3 | 0.6544 | 0.6643 | 0.6593 | 0.6536 | 3444 |
| 4 | 0.8072 | 0.8551 | 0.8117 | 0.8415 | 3444 |
| 5 | 0.9217 | 0.9338 | 0.9254 | 0.9335 | 3444 |
| 6 | 0.9586 | 0.9666 | 0.9625 | 0.9704 | 3444 |
| 7 | 0.9737 | 0.9756 | 0.9769 | 0.9782 | 3444 |
| 8 | 0.9825 | 0.9808 | 0.985 | 0.9875 | 3444 |
| 9 | 0.9881 | 0.9843 | 0.9901 | 0.9904 | 3444 |
| 10 | 0.9923 | 0.9887 | 0.9943 | 0.9927 | 3447 |

Coefficients: {'logit_c3': 1.021, 'st_Questionable': -2.15, 'st_Probable': -0.11, 'st_Doubtful': 0.0, 'st_Available': 0.666, 'start_x_Questionable': -1.529, 'start_x_Probable': -0.052, 'start_x_Doubtful': 0.0, 'start_x_Available': 0.747, 'starter': 0.009}

## Rule

1_brier PASS, 2_logloss PASS, 3_calibration FAIL, 4_expected_minutes FAIL, 5_no_status_worse PASS -> **DO NOT REGISTER**

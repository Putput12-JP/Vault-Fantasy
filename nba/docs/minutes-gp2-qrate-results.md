# Minutes GP2 phase 2b: Questionable play rate, walk-forward both ways (rule: [minutes-gp2-qrate.md](minutes-gp2-qrate.md))

`data/minutes_qrate.json` holds every number. Q = the other season's Questionable play rate by role (shrunk, 20 pseudo-rows); C3 everywhere else.

## Questionable rows

| Direction | Q rows | Played | C3 mean | Q mean | Brier C3 | Brier Q | gain | t |
|---|---|---|---|---|---|---|---|---|
| fit 2025 to 2026 | 411 | 0.5426 | 0.7947 | 0.4472 | 0.32012 | 0.25172 | +0.0684 | 3.92 |
| fit 2026 to 2025 | 174 | 0.4483 | 0.8218 | 0.5489 | 0.41768 | 0.26102 | +0.15666 | 5.14 |

## All pool rows

| Direction | Brier C3 | Brier Q | gain (t) | Expected-minutes MAE C3 | Q | gain (t) |
|---|---|---|---|---|---|---|
| fit 2025 to 2026 | 0.09364 | 0.09283 | +0.000816 (2.97) | 5.1405 | 5.1422 | -0.0017 (-0.13) |
| fit 2026 to 2025 | 0.09448 | 0.09369 | +0.000798 (4.38) | 5.0723 | 5.0585 | +0.0138 (3.19) |

## Questionable play rates used (raw, n)

- fit 2025: starter 0.4792 (96), other 0.4103 (78), all 0.4483
- fit 2026: starter 0.6512 (215), other 0.4235 (196), all 0.5426

Gap between seasons by role: {'starter': 0.172, 'other': 0.0132}

## Context, other statuses (test rows)

- fit 2025 to 2026: {'Probable': {'n': 157, 'played': 0.9299, 'mean_c3': 0.8841}, 'Available': {'n': 1987, 'played': 0.8948, 'mean_c3': 0.8296}}
- fit 2026 to 2025: {'Probable': {'n': 76, 'played': 0.8553, 'mean_c3': 0.8869}, 'Available': {'n': 2246, 'played': 0.8909, 'mean_c3': 0.8366}}

## Rule

- forward: 1_q_brier PASS, 2_q_calibration FAIL, 3_all_brier PASS, 4_expected PASS
- backward: 1_q_brier PASS, 2_q_calibration FAIL, 3_all_brier PASS, 4_expected PASS
- 5_rate_stable FAIL

**DO NOT REGISTER**

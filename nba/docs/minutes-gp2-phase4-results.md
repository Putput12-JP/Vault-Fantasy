# Minutes GP2 phase 4: extra signals, results (rule: [minutes-gp2-phase4.md](minutes-gp2-phase4.md))

`data/minutes_signals.json` holds every number. One-season fit, scored on the other season, base = bake-off G features, candidate = base + the extra.

Extra coverage on played rows: market opening line {2025: 0.296, 2026: 0.18}, game total {2025: 1.0, 2026: 1.0}.

## 4a_return_ramp (extras: games_back, absence_len)

| Direction | rows | games | MAE base | MAE cand | gain | t | bias base / cand |
|---|---|---|---|---|---|---|---|
| fit_2025_score_2026 | 27,408 | 1308 | 4.6439 | 4.6375 | +0.0059 | 2.19 | +0.074 / +0.062 |
| fit_2026_score_2025 | 26,977 | 1307 | 4.6632 | 4.6611 | +0.0014 | 0.48 | -0.059 / -0.063 |

fit_2025_score_2026: props MAE pts 4.5217 to 4.5206, reb 1.8639 to 1.8629, ast 1.3295 to 1.3293, 3pm 0.8856 to 0.8854
cuts (base to cand, t): first_game_back (gap>=3) 4.845 to 4.812 (+1.91); 2plus_rotation_out 4.868 to 4.862 (+0.51); back_to_back 4.882 to 4.881 (-0.28); blowout_fm15 4.533 to 4.518 (+3.22)
rule: 1_gain FAIL, 2_top8 PASS, 3_props PASS, 4_cuts PASS

fit_2026_score_2025: props MAE pts 4.5916 to 4.5902, reb 1.8903 to 1.8899, ast 1.3303 to 1.3297, 3pm 0.8944 to 0.8942
cuts (base to cand, t): first_game_back (gap>=3) 4.681 to 4.693 (-0.81); 2plus_rotation_out 5.002 to 4.997 (+0.72); back_to_back 4.829 to 4.827 (+0.15); blowout_fm15 4.505 to 4.49 (+3.0)
rule: 1_gain FAIL, 2_top8 PASS, 3_props PASS, 4_cuts PASS

**4a_return_ramp: DO NOT REGISTER**

## 4b_game_total (extras: total)

| Direction | rows | games | MAE base | MAE cand | gain | t | bias base / cand |
|---|---|---|---|---|---|---|---|
| fit_2025_score_2026 | 27,408 | 1308 | 4.6439 | 4.643 | +0.0002 | 0.06 | +0.074 / +0.041 |
| fit_2026_score_2025 | 26,977 | 1307 | 4.6632 | 4.6644 | +0.0005 | 0.13 | -0.059 / +0.016 |

fit_2025_score_2026: props MAE pts 4.5217 to 4.5202, reb 1.8639 to 1.8641, ast 1.3295 to 1.3291, 3pm 0.8856 to 0.885
cuts (base to cand, t): first_game_back (gap>=3) 4.845 to 4.827 (+1.48); 2plus_rotation_out 4.868 to 4.87 (-0.28); back_to_back 4.882 to 4.886 (-0.54); blowout_fm15 4.533 to 4.533 (-0.14)
rule: 1_gain FAIL, 2_top8 PASS, 3_props FAIL, 4_cuts PASS

fit_2026_score_2025: props MAE pts 4.5916 to 4.5988, reb 1.8903 to 1.8923, ast 1.3303 to 1.3316, 3pm 0.8944 to 0.8954
cuts (base to cand, t): first_game_back (gap>=3) 4.681 to 4.704 (-1.24); 2plus_rotation_out 5.002 to 5.003 (-0.3); back_to_back 4.829 to 4.821 (+0.75); blowout_fm15 4.505 to 4.519 (-1.89)
rule: 1_gain FAIL, 2_top8 PASS, 3_props FAIL, 4_cuts PASS

**4b_game_total: DO NOT REGISTER**

## 4c_market_open (extras: rho_open)

| Direction | rows | games | MAE base | MAE cand | gain | t | bias base / cand |
|---|---|---|---|---|---|---|---|
| fit_2025_score_2026 | 4,965 | 379 | 4.4955 | 4.4357 | +0.0552 | 4.53 | -0.605 / -0.354 |
| fit_2026_score_2025 | 8,091 | 525 | 4.6596 | 4.6386 | +0.027 | 1.87 | -0.464 / +0.321 |

fit_2025_score_2026: props MAE pts 5.1025 to 5.1025, reb 2.0413 to 2.0402, ast 1.5018 to 1.504, 3pm 0.9973 to 0.9977
cuts (base to cand, t): first_game_back (gap>=3) 4.394 to 4.737 (-2.63); 2plus_rotation_out 4.373 to 4.352 (+0.81); back_to_back 4.455 to 4.373 (+2.05); blowout_fm15 4.385 to 4.359 (+0.78)
rule: 1_gain PASS, 2_top8 PASS, 3_props FAIL, 4_cuts FAIL

fit_2026_score_2025: props MAE pts 5.0532 to 5.0869, reb 2.0435 to 2.0574, ast 1.4785 to 1.4879, 3pm 1.006 to 1.0116
cuts (base to cand, t): first_game_back (gap>=3) 5.091 to 4.778 (+2.57); 2plus_rotation_out 4.774 to 4.707 (+2.89); back_to_back 4.601 to 4.562 (+1.55); blowout_fm15 4.499 to 4.523 (-0.52)
rule: 1_gain FAIL, 2_top8 FAIL, 3_props FAIL, 4_cuts PASS

**4c_market_open: DO NOT REGISTER**

## Context: 4a on the 3-season fit (not a gate)

- fit_2023_2025_score_2026: 27,408 rows, MAE 4.6237 to 4.6267 (gain -0.0035, t -1.56)
- fit_2023_2024_score_2025: 26,977 rows, MAE 4.6333 to 4.6314 (gain +0.0017, t 0.66)

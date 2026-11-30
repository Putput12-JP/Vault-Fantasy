# Minutes GP2 phases 0 and 1: results, 2025-26 (rule: [minutes-gp2.md](minutes-gp2.md))

Fit rows 80,397 (2023-2025); 27,799 player-games who played in the test pool; confirmed lineup present for 100.0% of them. `data/minutes_gp2.json` holds every number.

## 1. Players who played, conditional minutes

| Model | MAE | Bias | Misses 8+ | MAE gain vs G | t |
|---|---|---|---|---|---|
| G | 4.6359 | -0.004 | 16.5% | | |
| GO | 4.6527 | -0.288 | 16.5% | -0.0167 | -6.64 |
| GS | 4.4712 | +0.038 | 15.3% | +0.1647 | 18.52 |
| GB | 4.6424 | +0.052 | 16.5% | -0.0065 | -5.31 |

GO is the shipped-style (oracle-trained) model scored with serve-time Out: the gap to G is the cost of the train/serve skew.

## 2. Top 8 bias by pool size

| Pool | n | G | GO | GS | GB |
|---|---|---|---|---|---|
| size_le_12 | 7078 | -0.384 | -0.6 | -0.225 | -0.345 |
| size_13_14 | 8413 | +0.127 | -0.183 | +0.152 | +0.154 |
| size_ge_15 | 4606 | -0.107 | -0.537 | -0.106 | -0.08 |

## 3. Props proxy (MAE)

| Stat | n | v2 | G | GO | GS | GB |
|---|---|---|---|---|---|---|
| pts | 27797 | 4.5495 | 4.5013 | 4.4875 | 4.4707 | 4.5055 |
| reb | 27797 | 1.8702 | 1.8574 | 1.8522 | 1.8434 | 1.8588 |
| ast | 27797 | 1.3289 | 1.3249 | 1.3214 | 1.3174 | 1.3261 |
| 3pm | 27797 | 0.8849 | 0.8817 | 0.8796 | 0.8792 | 0.8823 |

## 4. Cuts (MAE; t is paired against G, positive = better)

| Cut | n | G | GO | GS | GB |
|---|---|---|---|---|---|
| first_game_back (gap>=3) | 974 | 4.767 | 4.724 (+1.18) | 4.549 (+4.29) | 4.791 (-2.89) |
| starter_flip | 2697 | 6.155 | 6.201 (-4.63) | 4.877 (+15.45) | 6.121 (+8.2) |
| 2plus_rotation_out | 12939 | 4.871 | 4.867 (-0.27) | 4.642 (+14.05) | 4.874 (-2.04) |
| back_to_back | 4567 | 4.889 | 4.889 (-0.71) | 4.696 (+7.24) | 4.891 (-0.62) |
| blowout_fm15 | 11274 | 4.54 | 4.49 (+7.83) | 4.407 (+9.8) | 4.533 (+3.09) |

## 5. GP form (conditional x C3 P(plays), rescaled to T)

| | G | GO | GS | GB |
|---|---|---|---|---|
| Expected-minutes MAE (DNP = 0) | 4.9829 | 4.9821 | 4.8102 | 4.9852 |
| Played-only MAE | 4.6554 | 4.6559 | 4.4965 | 4.6599 |

Bias correction table (band_bigmargin: mean residual): {'4_1': -0.293, '2_1': 0.325, '3_1': 0.253, '1_1': -0.029, '0_1': 0.042, '4_0': -0.171, '3_0': -0.098, '2_0': 0.175, '1_0': 0.099, '0_0': 0.193}

## Rule

- GS: 1_played_gain PASS, 2_top8_bias PASS, 3_props PASS, 4_cuts PASS, 5_expected PASS -> **REGISTER AS SHADOW**
- GB: 1_played_gain FAIL, 2_top8_bias PASS, 3_props FAIL, 4_cuts FAIL, 5_expected FAIL -> **DO NOT REGISTER**

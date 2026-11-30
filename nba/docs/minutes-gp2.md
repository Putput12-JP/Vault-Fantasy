# Minutes GP2, phases 0 and 1: registered before any number was computed

Written 2026-11-30 (Central), before `scripts/test_minutes_gp2.py` ran. Results go to `minutes-gp2-results.md`. Nothing here changes pricing.
Why: [live audit 2026-11-30](#live-audit-numbers-that-motivate-this) found GP works (live MAE 4.42 vs v2 4.65) but over-projects (+0.53),
the priced GBM file was trained with oracle absences and on 2025-26, and confirmed starters are not used.
The name is GP2, not v3 or v4: "minutes v3" is the never-priced September model, and v4 is used by the Kalman files.

## Live audit numbers that motivate this
Last pre-tip row per player-game, 2026-10-20 to 2026-11-29, 296 games. Played-only MAE: v2 4.650, GP 4.423, GBM 4.440, v3 4.516, C3 4.566
(n = 5,119 common). Paired by game after the promotion: GP minus v2 = -0.226 MAE, t -8.9. GP minus GBM = -0.023, t -0.8 (a tie).
Bias +0.53 overall; stars (34+ projected) +2.16; blowouts (margin 15+) +1.39. Starter-status flip MAE 5.55; first game back 4.95.

## Candidates (all scored once on 2025-26, fit on 2023-2025 only, the pool the bake-off uses)
- **G**: the bake-off's LightGBM conditional minutes (`minutes_gbm.py` features, `build_minutes_spread.MEAN_KW`), Out = rotation player not in the pool. Baseline.
- **GO**: same model trained with oracle absences (rotation player who did not play), the way the shipped `data/minutes_gbm.json` was built, scored with the serve-time Out set. Measures the train/serve skew.
- **GS**: G plus two features known at about 30 minutes before tip: `start_tonight` (1 if on the confirmed lineup, from `raw/tables/lineups.csv`) and `starters_known` (1 when a lineup row exists). Seasons without lineup history (2022-23, 2023-24) carry missing values, which LightGBM handles; serve time always has the lineup.
- **GB**: G with an out-of-fold bias correction by predicted band and |margin| (fit only on training seasons, never on 2025-26).
Each candidate also gets GP form: conditional minutes x C3 P(plays), pool rescaled to T = 239.67.

## Rule (fixed now). A candidate is registered as a shadow only if ALL hold, versus G
1. Players who played: MAE gain of at least 0.05 minutes with game-clustered paired t >= 3.
2. Top 8 by `m`: |mean(projected - actual)| no larger than G's in each pool-size bucket with 500+ player-games (12 or fewer, 13-14, 15 or more).
3. Props proxy (`mu x new / pm`, pts, reb, ast, 3pm): no stat's MAE worse than G's.
4. No cut (first game back, starter flip, 2+ rotation teammates out, back-to-back, blowout) with t <= -2.5 against G.
5. GP form: expected-minutes MAE (DNP = 0) no worse than G's GP.
Otherwise nothing is registered. GO is context only (it measures skew; it is never a candidate). Starters in history are stamped about 2.5 hours after tip
(see starters-feed.md), so GS is an upper bound on what a live T-30 lineup gives; the live recorder measures the true gap from 2026-27.

## Not tested here, and why
- **Market spread in training**: odds history exists for two seasons only (`raw/tables/game_lines.csv`), so a 3-season train cannot use it. Training keeps the game model's margin, serving keeps the market spread, and the live audit is the check.
- **Questionable and Probable play rates**: Phase 2.
- **Distribution and early exits**: Phase 3.

## Forward rule for anything registered
Shadow only, never priced. One read on or after 20 live days and 3,000 player-games, on the Minutes record, against GP, with the same rule above. Records that improve are flagged with their sample size.

## Results, 2026-11-30 (Central)
Full tables: [minutes-gp2-results.md](minutes-gp2-results.md), `data/minutes_gp2.json`. Script: `scripts/test_minutes_gp2.py`. G reproduces the bake-off exactly (conditional MAE 4.6359, GP form 4.6554, expected-minutes MAE 4.9829), which is the check that the harness is the same.

| | MAE | Bias | Misses 8+ | Gain vs G | t |
|---|---|---|---|---|---|
| G (baseline) | 4.6359 | -0.004 | 16.5% | | |
| GO (oracle-trained, shipped style) | 4.6527 | -0.288 | 16.5% | -0.0167 | -6.64 |
| GS (G + confirmed lineup) | 4.4712 | +0.038 | 15.3% | +0.1647 | +18.52 |
| GB (out-of-fold bias correction) | 4.6424 | +0.052 | 16.5% | -0.0065 | -5.31 |

- **Rule outcome: neither GS nor GB is registered.** GS passes rules 1, 3, 4 and 5 (GP-form expected-minutes MAE 4.8102 vs 4.9829) and fails rule 2 by a hair: top-8 bias in the 13-14 pool bucket is +0.152 against G's +0.127; the other two buckets improve (-0.225 vs -0.384, -0.106 vs -0.107). The rule was written as "no larger than G's in every 500+ bucket", so it is a FAIL. The bake-off used a 0.5 minute tolerance there; I did not loosen it after seeing the result. Whether to re-register with that tolerance is the owner's call.
- **Skew (Phase 0):** the oracle-trained model scored with serve-time Out loses 0.0167 minutes of MAE (t -6.6) and runs 0.29 low. Real but small; it does not explain the live +0.53 over-projection. The priced file also includes 2025-26 in its fit, so its held-out claims are void either way.
- **Bias correction: no.** A band x blowout correction fit on training seasons makes MAE worse. The live over-projection (+0.53; stars +2.16) is not a fixed offset a calibration table can remove from this feature set.
- **Confirmed lineup is the big lever.** Starter flips go from MAE 6.155 to 4.877 (t +15.5), 2+ teammates out 4.871 to 4.642, first game back 4.767 to 4.549. Caveat: history carries the lineup's final stamp (about 2.5 hours after tip), so this is an upper bound on a live T-30 pass; the live recorder measures the real gap.
- **Not done:** market spread in training (two seasons of odds only), Phases 2 to 5.

## Amendment, 2026-11-30 (Central), made after seeing the results above
At the owner's instruction, rule 2 is re-registered with the bake-off's tolerance: in each 500+ bucket, top-8 |bias| must be no larger than G's **or** within 0.5 minutes
(this is the rule `minutes-bakeoff.md` used). This was changed after the first run showed GS missing the strict version by 0.025 minutes, so it is a post-hoc loosening and is
labelled as one. Rules 1, 3, 4 and 5 are unchanged. The script is rerun with the amended rule; nothing else about the candidates or the data changes.
GS is then registered as a **never-priced shadow** (conditional minutes from a refit GS model, logged beside GP in the Minutes record), with the forward rule above.

## Shadow registered, 2026-11-30 (Central)
With the amended rule GS passes all five (`minutes-gp2-results.md`). It is wired as a never-priced shadow: `scripts/minutes_gp2.py` (stdlib scorer, missing-lineup aware),
`scripts/export_minutes_gp2.py` (fit on 2023-2026, parity with LightGBM 1.6e-11 with the lineup known and 1.4e-11 with it missing) writing `data/minutes_gp2_model.json`,
`pricing.game_minutes_gp2`, ledger raw slot 12 and ledger column 16, and a per-day `gp2` block (GP2 against GP on the same players). `check_pricing_regression.py` shows the example board, v2 minutes and v3 minutes identical to main.
Forward read: one read on or after 20 live days and 3,000 player-games, GP2 against GP on the Minutes record, same five rules, scored on the last pre-tip row (so the lineup is in when it was posted). Start: first daily run after merge.

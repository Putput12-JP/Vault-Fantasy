# Prop model V4, family F4: play-by-play shot and game-state proxies

Built 2026-12-08 on branch `nba-prop-model-v4-features`. Definition frozen in [prop-model-v4-prereg.md](prop-model-v4-prereg.md).
Code: `nba/scripts/v4_f4_shot_state.py`. Scratch and outputs: `nba/raw/v4/f4/` (gitignored). **No 2025-26 scoring has been run.**
The only eval run was the fit-window sanity run (fit 2023-24, test 2024-25), and it is not a look. The 2025-26 command refuses without `--confirm-look`
(checked: it exits before loading anything).

Reuse by import, nothing copied or edited: `v4_f2_lineups.parse_game` and `load_box_roster` (lineup and period reconstruction), its `GLOBAL_LAG`,
`_ridge`, `clustered_t`, `load_walk`, `_frame_equal`; `build_diet_defense.zone`, `kind`, `assist_loc`, `HOOP_Y`, `TRANS_SECS` (the incumbent's own zone geometry).
Seasons are the hoopR year (2025 = 2024-25).

## What it is

Every column is state before the game: a decayed sum over earlier games only. A game's row never reads its own play-by-play or box stats.

### State update timing (same-tip and in-progress rule)

The F2 rule, same constant. A game enters ANY state (player, team, and the league-wide garbage-time bins) only once a later game's tip is at least
3 hours after that game's tip (`GLOBAL_LAG`), applied in (tip, game_id) order. Games in one tip slot, and games still in progress at a later tip, never
see each other. The garbage-time probability a row saw (`pg_tonight`) is stored with the game and used for that game's own player tallies at apply time
(not recomputed).

### Shot extraction

Source: `pbp_<season>.csv` rows with `shooting_play` true, an `athlete_id_1`, a type that is not `Free Throw*`, and text containing makes, misses or blocks
(a blocked shot is one row, shooter in `athlete_id_1`, blocker in `athlete_id_2`). The shooter's team is taken from the box roster. Everything is
cross-checked against the box score (table below).

- **Coordinates and the sentinel.** `coordinate_x_raw`, `coordinate_y_raw` are used (feet, hoop at x = 25, y = 0, far end mirrored through y = 83.5). Any value
  below -1000 (the -214748340 sentinel) is dropped. The sentinel sits on about 19% of all play-by-play rows (non-shot rows: timeouts, substitutions, rebounds,
  fouls) and on **0.0% of shot rows in every season 2021-22 to 2025-26**, so every attempt has usable coordinates (100%). The code still handles it (unit-checked);
  an attempt with no coordinate counts toward totals and transition and second-chance tallies, never toward a zone.
- **Zones** (incumbent's `build_diet_defense.zone`): restricted area = within 4 ft of the hoop; paint = other shots inside the lane (|x - 25| <= 8, up to 13.75 ft);
  mid-range = all other twos; corner three = a three with the mirrored y <= 8.5 (the straight part of the line); above-break three = other threes. Distance check on the
  data: threes have 1st percentile 22.0 ft, median 25.8, 99th 32 ft; twos have 99th percentile 21.4 ft and a maximum of 24.4 ft (2024-25). A few threes carry a coordinate
  near the hoop (minimum 1.1 ft in 2024-25, 8.7 ft in 2025-26): bad coordinates in the feed, a few of 99,000 attempts, left as is.
- **Three or two.** The feed fills `points_attempted` only from 2024-25 on (it is empty in 2021-22 to 2023-24), so one rule is used for every season: text contains
  "three point", else a make worth 3, else (a miss with neither "three point" nor "two point" in the text, usually step-back and fadeaway wording) a three if it is
  beyond the corner line (|x - 25| >= 22 ft and mirrored y <= 8.5) or at least 23.8 ft from the hoop. Where `points_attempted` exists it agrees with this rule on
  99.97% (2024-25) and 99.97% (2025-26) of attempts.
- **Heaves are excluded.** 2025-26 adds a `Heave Jump Shot` type (0.49% of attempts, end-of-period heaves) that the box score does not count as a field goal attempt; without
  dropping it, pbp attempts ran 0.5% above the box in 2025-26 and 4.2% of player-games disagreed.
- **Second chance and transition.** The feed has no fast-break or second-chance tag in the text (0 matches for "fast break"; "second" appears only in violations, "transition"
  only in "transition take foul"). Both are therefore derived from event order, exactly as the incumbent's `build_diet_defense.py`: transition = a shot by the team that just gained
  the ball (defensive rebound or steal) within 5 s of the live-ball change; second chance = a shot after an offensive rebound with no shot in between. A timing proxy, not tracking
  data. Putback and tip are also visible as a type (`putback_share`).
- **Assisted** = a made shot whose text ends "(Name assists)" with `athlete_id_2` a teammate. Assist location = the zone of the assisted make (rim, short mid, long mid, corner 3, arc 3, as the incumbent).
- **Garbage time (d).** Stint minutes by score margin come from `F2.parse_game`, with the scores handed to it only for period 4 (and the last row of period 3, so the first Q4 stint
  has its entering margin) and the F2 margin classes temporarily set so that a stint counts as garbage time when the margin when the stint began is at least **20**. This gives, per
  player and game, minutes, 4th quarter minutes and garbage minutes. A team-game "had garbage time" if its players' garbage minutes sum to at least 1 team-minute (5 player-minutes).
  Cross-check from the score trace: 38.9% of 2024-25 games reach a margin of 20 in the 4th at some point; the flag, being stricter, is 33.4%. The margin is taken when a stint begins, so
  a margin that crosses 20 in the middle of a stint is missed.

### Validation of the extraction against the box (parse level, no model number)

| Season | Games | Player-games | FGA equal to box | FGM equal | 3PA equal | Attempts, pbp / box | Coordinates usable | Games with garbage flag |
|---|---|---|---|---|---|---|---|---|
| 2021-22 (2022) | 1,324 | 27,964 | 99.62% | 99.97% | 99.57% | 0.99998 | 100% | 30.8% |
| 2022-23 (2023) | 1,321 | 27,659 | 99.53% | 99.91% | 99.52% | 0.99974 | 100% | 25.5% |
| 2023-24 (2024) | 1,320 | 28,122 | 99.66% | 99.95% | 99.66% | 0.99994 | 100% | 32.3% |
| 2024-25 (2025) | 1,324 | 28,197 | 99.65% | 99.98% | 99.56% | 1.00000 | 100% | 33.4% |
| 2025-26 (2026) | 1,325 | 28,627 | 99.62% | 99.97% | 99.55% | 1.00004 | 100% | 35.9% |

### Features (counts are decayed 0.98 per game played, half life 34 games; shares are shrunk toward the league share with the pseudo-counts below)

| Column | Definition |
|---|---|
| `sh_ra, sh_paint, sh_mid, sh_c3, sh_ab3` (a) | Share of the player's attempts with a coordinate in each zone, shrunk toward the league zone mix with K = 100 attempts |
| `three_share`, `c3_of_3` (a) | Threes as a share of attempts, and corner threes as a share of threes (K = 100 and 30 pseudo-threes) |
| `assisted_share` (b) | Assisted makes over makes, K = 25 makes toward the league share |
| `pullup_share, driving_share, cut_share, putback_share` (b) | Type-text shares of attempts (the incumbent's `kind`), K = 100 |
| `ast_rim_share` (b) | Assists passed that were at the rim, over assists passed with a location, K = 25 |
| `trans_share`, `second_share` (c) | Transition and second-chance shares of attempts, K = 100 |
| `gt_share`, `q4_share` (d) | Garbage minutes and 4th quarter minutes over all minutes (descriptive) |
| `pg_tonight`, `pg_avg`, `gt_dmin`, `gt_dgm` (d) | `pg_tonight` is P(garbage-time game) from an expanding table by rounded absolute closing spread (K = 20 games, pooled league-wide, the F2 construction). `gt_dmin` = (`pg_tonight` - the player's average `pg` at his past games) x (shrunk minutes in garbage games - minutes in other games), K = 6 pseudo-games. `gt_dgm` = the same probability difference x the player's decayed mean garbage minutes per garbage game (K = 6). Both are minutes shifts. |
| `opp_fga_idx, opp_3pa_idx, opp_trans_idx, opp_second_idx` (e) | The opponent's decayed (0.97 per team game, half life 23 games) attempts allowed per 48 minutes, against the league mean, minus 1, shrunk toward the league with K = 8 pseudo-games; clipped to +-0.30 |
| `opp_z_<zone>`, `opp_al_<loc>` (e) | Same for each zone and each assist location allowed |
| `pace_idx` (e) | Half of (own team's attempts per 48 vs league, minus 1) plus half of `opp_fga_idx`: shot pace of the game |
| `zone_idx`, `three_idx`, `ast_idx` (e) | The incumbent's "diet score" form, point in time: sum over zones of the player's zone share x the opponent's allowed index (for threes, corner share of threes x corner index + the rest x above-break index; for assists, the player's assist-location mix x the opponent's assists-allowed index) |
| `n_prior, m_hist, fga_hist, xy_share, opp_g, spread_abs` | Descriptive state |

The league baseline (per-48 rates) is the pooled sum over teams of their decayed state, so it is a function of applied games only. All teams carry history from 2021-22 on (warm start), so `opp_g` is saturated
at its limit 33.3 in every emitted row: the new-season roll-over is gradual, never a cold start. A player has no features until 60 decayed minutes (97% of rows have them).

### Tonight's inputs

Only `spread_abs`, which is the closing spread where the project holds it (2024-25 on) and else the incumbent's pre-game model margin (`MM.expected_margins`, the series its minutes model uses).
That is F2's choice and it is inherited: a closing line is a tip-time fact, and `MM.expected_margins` was not audited in this pass (it is recomputed from the altered box in the leak test).
F4 uses no injury report, no out set and no box stat of the game being described.

## What the incumbent already carries, and what is new

Incumbent (`docs/matchup-live.md`, `build_diet_defense.py`, `build_team_allowance.py`, the minutes model):

- **Shot location and zone, opponent allowed rates:** carried live from `nba/data/diet_defense.json`, a current-season snapshot (blended with the last full season until a team has 15 games). Live terms: 3PM (shot mix of corner and above-break threes vs the opponent), AST (assist-location mix vs the opponent), PTS and REB (team-level: attempts allowed and points per attempt, misses per 48; `team_allowance.json`). Steals and turnovers display only. Player-specific mix added nothing over the opponent-only allowance in the registered test (3PM t 3.59, AST t 3.88 on volume).
- **Transition and shot kinds:** built into the same file, not used in any live projection term.
- **Garbage time:** the minutes model has a linear blowout term on the pre-game spread. A pre-game garbage-time shape and a pbp garbage-minutes split were NO-GO (reverse-engineering-targets.md items 3 and 5; 0.00% on next-game minutes). F2's `shape_dmin` already tested minutes in final-margin-15 games. This part of F4 is a **repeat look** by construction.
- Not carried anywhere: assisted share, pull-up and driving shares, second-chance share, shot pace, point-in-time (as of the game) versions of any opponent rate.

New in F4:

1. **Point in time.** The live snapshot cannot be put on 2024-25 or 2025-26 rows without using later games (`prop-model-v4-eval-infra.md`). F4 rebuilds the same quantities as of the game, so the opponent terms CAN be scored on history. This is a replication of the live term's inputs, not an independent signal: the incumbent walk rows do **not** carry the live matchup term, so a gain from the F4 opponent terms on those rows is not a gain over live pricing, which already contains them. Read the result for pts, 3pm and ast against that. (REB and the pace and second-chance terms are new even against live.)
2. The player-side shot-creation proxies (assisted share, creation types, second-chance share) and transition share, used as interactions with the opponent's allowed transition and second-chance rates.
3. Garbage minutes defined on Q4 stints at margin 20 (not the final margin), and the garbage-exposure share.
4. Shot pace of the game from both teams.

## Fixed constants and why

| Constant | Value | Reason |
|---|---|---|
| Player decay | 0.98 per game | The same as F2 (half life 34 games), a priori, not tuned |
| Team decay | 0.97 per team game | Half life 23 games; a priori, not tuned. The incumbent uses season to date with a 15-game blend |
| K_FGA 100, K_AST 25 | pseudo-attempts, pseudo-makes and assists | About half of the incumbent's display thin flags (200 attempts, 40 assists); a priori |
| K_TG 8 | pseudo-games | Shrinks a team's allowed rate toward the league; a priori |
| K_GAMES 6, K_BIN 20, MIN_M 60 | | The same as F2 |
| GT_MARGIN 20, GT_FLAG_MIN 1 | points, team-minutes | Conventional garbage-time margin; a flag needs at least one team-minute; a priori |
| IDX_CLIP 0.30 | | The incumbent clips its multiplier to 0.7 to 1.3 |
| Transition window 5 s | | The incumbent's `TRANS_SECS` (the valley in its histogram) |
| Three rule, 23.8 ft and 22 ft corner | | From the geometry check above (twos end at 24.4 ft in the 99.99th percentile, incumbent's note says 23.4), fixed before any model fit |

No constant was fit on 2024-25 or 2025-26. The ridge weights in the eval are fit on the fit season only.

## Leak test (asserts, passes)

`v4_f4_shot_state.py test` (output saved in `nba/raw/v4/f4/test_out.txt`). For each of six cut games it checks that every earlier row is bit-identical (a) when all later games are deleted from the box, play-by-play
packets and game list, and (b) when the cut game's own packet and box stats and everything after it are replaced by random numbers (played flags kept). The incumbent expected-margin series is recomputed from each
altered box.

```
season 2024 cut game 401585059 (2023-12-30, 9,897 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2024 cut game 401585654 (2024-03-24, 22,542 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2025 cut game 401704998 (2024-12-29, 9,950 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2025 cut game 401705593 (2025-03-23, 22,551 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2026 cut game 401810291 (2025-12-28, 10,057 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2026 cut game 401810883 (2026-03-22, 22,836 earlier rows): truncation identical=True  own-game+later scrambled identical=True
leak test: OK
```

Same-tip test (F2's reviewer repro, game 401810334, tip 2026-01-03 00:30Z, 21 rows): the three games that tipped at the same time or within 3 hours before it (including the earlier-sorted same-tip sibling)
get a flipped garbage flag and 3x inflated shot tallies, minutes and allowed rates. Result: max absolute difference over all 45 feature columns = 0.0 (exact), while later games do move (pg_tonight 0.0065,
opp_fga_idx 0.043, sh_ra 0.020, gt_dmin 1.01), so the test is not vacuous. With the lag set to 0 the same modification moves the row (max abs diff 0.0145), so the test is sensitive to the rule it checks.

```
same-tip test game 401810334: 21 rows, 3 siblings altered, max abs diff over 45 columns = 0.0; max later-game shift: pg_tonight 0.00652, opp_fga_idx 0.0434, sh_ra 0.0197, gt_dmin 1.01
```

Also: unit checks on a hand-built game (assisted corner three, putback second chance, transition after a defensive rebound, sentinel coordinate, free throws not attempts, far-end mirror, state decay, index endpoints and clip). Build is deterministic (three builds, one with a forced re-parse, same md5).
The leak and same-tip tests are mine, not the independent code review the prereg requires.

## Coverage

Every played box row gets a row (100%, keyed game_id, team_id, player_id): 27,637 / 28,098 / 28,154 / 28,588 rows for 2022-23 to 2025-26 (all equal to played rows in the box for games the walk reads).
Games with play-by-play: 100% (1,320 of 1,320; 1,319; 1,321; 1,321 of 1,322, one 2025-26 game has none, so its rows exist and nothing from it enters state).
Rows with at least 60 decayed minutes of history (features present): 97.3% / 97.0% / 97.0% / 97.4%. Rows with at least 100 decayed attempts: 87.4% / 88.5% / 87.0% / 88.5%.
Rows whose history has usable coordinates: 100% (every shot row carries one). Opponent index present: 100%. `pg_tonight` present: 100% (the bins need 200 games, which 2022-23 supplies).

## Fit-window sanity run (not a look)

`eval --rows nba/raw/v4/walk_rows_incumbent.json --fit 2024 --test 2025` (fit season 2023-24, test 2024-25, base = the walk's refit projection), 27,269 fit rows, 27,355 test rows, all joined.
Seven standardised terms per stat (`vol, pace, spec, trans, second, gt_dmin, gt_dgm`; `spec` = zone_idx for pts, three_idx for 3pm, ast_idx for ast, none for reb), ridge lambda = 0.002 n.

| Stat | RMSE incumbent | RMSE + F4 | Change | t | Half 1 (change, t) | Half 2 (change, t) |
|---|---|---|---|---|---|---|
| pts | 5.8898 | 5.8898 | +0.001% | -0.02 | +0.043%, -1.24 | -0.039%, 1.11 |
| reb | 2.4695 | 2.4697 | +0.008% | -0.42 | +0.016%, -0.67 | +0.000%, -0.00 |
| ast | 1.7844 | 1.7843 | -0.003% | 0.09 | +0.086%, -1.75 | -0.090%, 1.67 |
| 3pm | 1.2389 | 1.2389 | +0.001% | -0.03 | +0.105%, -2.18 | -0.100%, 1.71 |

Read: nothing, in either direction, at the 0.1% level; this is a pipeline check, not evidence for or against F4. **Contamination caveat:** the walk rows' `refit` column is a stacker fit on 2024-25, which is this
run's test season, so the base has seen the test data (as noted for F2). Output `nba/raw/v4/f4/f4_cand_fit2024_test2025.json`; the 2025-26 file name is `f4_cand_fit2025_test2026.json` (distinct from F1 and F2's `eval_*`).

## Eval commands (the prereg bars; do not run on 2025-26 before the look is logged)

```
# the incumbent rows already exist: nba/raw/v4/walk_rows_incumbent.json (see prop-model-v4-eval-infra.md for the rebuild)
# F4 add-on, fit 2024-25, test 2025-26, same rows in both arms (N = the running look count in experiment-log.md; prereg numbers V4 looks from 28, F1 28 and F2 29 are used)
nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py eval --rows nba/raw/v4/walk_rows_incumbent.json --fit 2025 --test 2026 --confirm-look N
# then the price evaluator on the candidate (log loss vs the ESPN close and the Kalshi ladder, ROI, GO cells)
nba/.venv/bin/python nba/scripts/v4_eval_price.py eval --cand nba/raw/v4/f4/f4_cand_fit2025_test2026.json --fit 2025 --test 2026 --confirm-look N --label "F4 look N"
# plumbing, fit window only
nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py eval --rows nba/raw/v4/walk_rows_incumbent.json --fit 2024 --test 2025
# everything else
nba/.venv/bin/python nba/scripts/v4_f4_shot_state.py parse | build | validate | test
```

Method: per stat, residual of the incumbent refit projection on the seven standardised terms (opponent terms = projection x index, trans and second = projection x player share x opponent index, the two garbage
terms = minutes shift x the player's per-minute projection), ridge, no free scale or constant, standardised on the fit season only; same rows for both arms. Output: RMSE, MAE, bias, game-clustered t, both halves split at the
median tip. The RMSE parts of the bar are evaluated per half (change at most -0.5% and t at least 2.5 on both halves; no other stat worse by more than +0.3%).

## Known gaps

- **Blended log loss vs close is not computed by this script** (third prereg condition); the projections are written for `v4_eval_price.py`. A family cannot pass on RMSE alone.
- **The incumbent rows lack the live matchup and stretch terms.** The opponent half of F4 reproduces the inputs of the live matchup term, so on those rows it can only show what the incumbent already has. It cannot show whether a point-in-time version beats the snapshot version live. Garbage time, creation proxies, second chance and shot pace are the parts that are new against live.
- **Garbage-time is a repeat look** (prior NO-GO). It is built only as a minutes input (`gt_dmin`, `gt_dgm`), per the prereg.
- **No 2026-27 play-by-play** in this checkout (`pbp_2027.csv` is absent; per-game releases reported stalled), so 2026-27 rows have frozen state from 2025-26. A forward shadow needs that feed.
- **No separate period 2 to 4 lineup truth** for garbage minutes beyond F2's minute reconstruction check (MAE 0.26 min); garbage minutes inherit it.
- **Spread input** is the closing line or the incumbent's pre-game model margin (inherited from F2, not audited here); a leak there would enter only `pg_tonight`, `gt_dmin`, `gt_dgm`.
- **Heave rows** and the **three rule** are fixed by checks against the box and `points_attempted`; 0.4% of player-games still differ from the box on attempts (row quirks in the feed, not diagnosed further).
- 28 shot rows in 2025-26 name a shooter who is not on the box roster; they are skipped. A few threes carry near-hoop coordinates (bad feed values, left in).
- Team history is saturated (`opp_g` at its limit), so the opponent indices carry no early-season uncertainty; they are shrunk only by K = 8 pseudo-games.
- Needs a reviewer who reads the code (prereg requires it) before any result is read.

# Prop model V4, family F1: schedule load

Built 2026-12-08 under [prop-model-v4-prereg.md](prop-model-v4-prereg.md) (the rules and bars there are binding). Code:
`nba/scripts/v4_f1_schedule.py`. Status: feature table built, leak test passed, fit-window sanity run done.
**The 2025-26 eval has NOT been run** (the script refuses to without `--confirm-look`).

## Definition (frozen)

All columns are state before the game. A game's row reads only the schedule rows and player box rows of games that tipped
earlier (ordered by tip time, then game id), plus the schedule fact of where and when the game itself is played (known in
advance). Calendar days are US Eastern dates (zoneinfo, exact DST). Only `schedule_*.csv` and `player_box_*.csv` from
`nba/raw/hoopr` are read. Season = hoopR year (2025 = 2024-25, 2027 = live 2026-27). Games counted: 30 NBA teams, types
STD, CC, RD16, QTR, SEMI, FINAL (same as `nba_common.KEEP_TYPES`; no All-Star, no preseason).

Team columns (per team, per game):

| Column | Meaning |
|---|---|
| `rest_days` | calendar days since the team's last game minus 1 (0 = back-to-back), capped at 7; 7 at a season opener |
| `b2b` | played yesterday (ET date) |
| `g_3in4` | this is the 3rd game in 4 calendar nights (2 or more games on the 3 prior nights) |
| `g_4in6` | this is the 4th game in 6 calendar nights |
| `n_prior_7d` | games in the 7 prior days |
| `road_n` | position of this game in the current road trip (1 = first away game, 0 if home); neutral-site counts as away |
| `home_n` | position of this game in the current home stand (0 if away) |
| `is_home`, `neutral`, `playoff`, `team_gn`, `season_open` | context flags; `season_open` = first game after a 60 day gap (the team is treated as starting from its own arena) |
| `tz_shift` | hours, this venue UTC offset minus previous venue UTC offset at tip (+ = moved east); 0 at season open |
| `travel_mi` | great-circle miles from the previous game's venue (own home arena at season open) |
| `travel_7d_mi` | this leg plus legs of games in the prior 7 days |
| `alt_ft`, `alt_high`, `alt_delta` | venue altitude (ft), flag for 4,000 ft or more (Denver, Utah, Mexico City), and altitude minus previous venue's |
| `opp_rest_days`, `opp_b2b`, `opp_travel_mi`, `rest_adv` | the opponent's same state, and rest_days minus the opponent's |
| `venue_fb` | 1 if the venue id was not in the arena table (fell back to the home team's arena); 0 in every season today |

Player columns (from `player_box`, an appearance is `did_not_play` false and minutes above 0):

| Column | Meaning |
|---|---|
| `p_rest_days` | calendar days since his last appearance minus 1, capped at 14; NaN if no appearance in the data |
| `p_b2b` | appeared yesterday |
| `p_games_missed` | his current team's games since his last appearance, capped at 30; NaN if none |
| `p_apps_last7` | appearances in the 7 prior days |
| `p_first` | no prior appearance in the data (2022 is loaded as history only) |

`build(season)` returns one row per player-game in the box, keyed `(game_id, team_id, player_id)`, sorted deterministically.
`team_table(season)` has team rows including scheduled games not yet played (used live). `build(season, candidates={game_id:
{team_id: [player ids]}})` adds player rows for an unplayed game, from the same pre-game state.

## Arena table

Hand-entered public location and elevation figures per arena (Wikipedia / OpenStreetMap as the public record), coordinates
to 0.001 degrees, altitude to about 50 ft. **These were entered from that record by hand, not fetched or cross-checked by
code in this build.** Distance only needs about 1 mile accuracy; altitude only needs to separate Denver (5,280), Utah
(4,226) and Mexico City (about 7,300) from the rest (all under 1,300).

The table is `ARENAS` in the script, keyed by the ESPN venue id in the schedule files. It covers 30 home arenas (the
Clippers are at crypto.com Arena before 2024-25 and Intuit Dome after; Phoenix, Philadelphia and Houston carry one id across
renames) and the neutral sites present in the files (Hinkle, Alamodome, T-Mobile Arena, Mexico City, Paris, London,
Manchester, Berlin, Austin). Time zone is the venue's IANA zone (Phoenix and Indiana have no or special DST, handled by
zoneinfo).

## Leak test (run, passed)

`v4_f1_schedule.py test`: for 13 cut points in each of 2024, 2025, 2026, 2027 (52 total, random plus mid-season):
1. Delete every game that sorts after game g (schedule and box) and rebuild: every row for games up to and including g is
   identical (team and player rows, all columns, `assert_frame_equal`).
2. Mark g not completed and delete its box rows: g's team features are identical.

The test caught a real look-ahead in the first draft: the season-opener location used the most common home arena of the whole
season. It now uses the team's last home venue seen in the data, else a static map. After the fix all 52 pass.

Also unit checks on a hand-built schedule (b2b, 3 in 4, road and home counts, distance, first game flags), and Boston to
Los Angeles haversine within 2,550 to 2,650 miles.

## Coverage (completed games, from `test`)

| Season | Team games | Scheduled, not played | Player rows | Venue fallback | b2b | 3 in 4 | 4 in 6 | alt high | Duplicate keys |
|---|---|---|---|---|---|---|---|---|---|
| 2023 | 2,640 | 2 | 34,033 | 0 | 15.2% | 23.2% | 27.1% | 7.1% | 0 |
| 2024 | 2,638 | 4 | 35,004 | 0 | 16.0% | 23.3% | 26.8% | 6.8% | 0 |
| 2025 | 2,642 | 10 | 35,198 | 0 | 17.0% | 25.0% | 29.2% | 6.8% | 0 |
| 2026 | 2,644 | 8 | 34,777 | 0 | 16.7% | 25.0% | 28.3% | 6.5% | 0 |
| 2027 (live, partial) | 672 | 1,788 | 8,846 | 0 | 16.7% | 24.4% | 25.6% | 6.9% | 0 |

Every box row of a completed game gets a feature row (rows equal box rows in every season). Walk rows joined to F1: 54,624 of
54,624 for 2024 plus 2025. No NaN in any team column. `p_first` is under 1.3% in every season. Unplayed games in 2023 to
2026 are postponed or never-completed games and are excluded from history.

## Eval (ridge stacker add-on)

`eval` reads the walk rows written by `dump_walk_rows.py` (rows `[gid, aid, season, minutes, {stat: [actual, frozen,
refit]}]`), uses the `refit` column (stacker refit on the fit season, "fit 2024-25, no refit on test") as the incumbent
projection (`--base frozen` for the live stacker), and joins F1 on `(game_id, player_id)`. Per stat it fits
`actual - projection ~ projection x z_k` over 17 frozen F1 features (`EVAL_FEATS`, standardized on the fit season, missing
set to the fit mean), ridge lambda = n x 0.002 (the v2 stacker's rule), with no free scale or constant so only F1 can move
the projection. It reports per stat RMSE, MAE and bias for both arms, the RMSE change with a game-clustered t of the paired
squared-error difference, and both halves of the test season (split at the median tip time), then applies the RMSE parts of the
prereg bar (improve at least 0.5% with t at least 2.5 on both halves for some stat, no other stat worse than +0.3%). It writes
the new test projections to `nba/raw/v4/f1/eval_fit<F>_test<T>.json` so the log loss step can consume them.

**Not implemented here:** the blended log loss vs close condition (and Brier, calibration, Kalshi ROI). Those need the ESPN
close and Kalshi blend pipeline; the eval prints that the bar is therefore RMSE-parts-only until it is hooked.

### Fit-window sanity run (done; not a look at 2025-26)

Fit the add-on on 2023-24 (season 2024), test on 2024-25 (season 2025, the fit season). Base walk rows: the **plain v2 walk**
from `dump_walk_rows.py` with no minutes override (the incumbent needs `build_cap_pm_override.py`, lightgbm and the GP files,
not run here). The `refit` base is fit on 2025, so it is in-sample on the test side and conservative against F1.

| Stat | RMSE base | RMSE + F1 | change | clustered t |
|---|---|---|---|---|
| pts | 5.9581 | 5.9611 | +0.05% | -2.02 |
| reb | 2.4967 | 2.4979 | +0.05% | -1.29 |
| ast | 1.7956 | 1.7963 | +0.04% | -0.89 |
| 3pm | 1.2447 | 1.2458 | +0.08% | -2.27 |

F1 does not help on this split (slightly worse in every stat). It is a plumbing and sanity check only: it shows the pipeline
runs end to end and that the add-on is not leaking (a leak would help, not hurt). It says nothing about the bar. The v2
stacker already carries `b2b` and `home`, which removes much of what F1 could add.

## Commands

Build the tables (CSV; parquet is skipped because pyarrow is not installed in `nba/.venv`):

    nba/.venv/bin/python nba/scripts/v4_f1_schedule.py build 2023 2024 2025 2026 2027

Tests (about 35 seconds):

    nba/.venv/bin/python nba/scripts/v4_f1_schedule.py test

Incumbent walk rows (PM_OVERRIDE is the capped-minutes file from `build_cap_pm_override.py`, as in prop-minutes-fix.md):

    PROP_V2_PM_OVERRIDE=cap_pm.json nba/.venv/bin/python nba/scripts/dump_walk_rows.py nba/raw/v4/f1/walk_rows_incumbent.json

The eval (a logged look: add the row to experiment-log.md first and pass the running count):

    nba/.venv/bin/python nba/scripts/v4_f1_schedule.py eval --rows nba/raw/v4/f1/walk_rows_incumbent.json --fit 2025 --test 2026 --confirm-look N

Sanity run inside the fit window (no flag needed):

    nba/.venv/bin/python nba/scripts/v4_f1_schedule.py eval --rows nba/raw/v4/f1/walk_rows_incumbent.json --fit 2024 --test 2025

## Known gaps

- Arena coordinates and altitudes were entered by hand from public records and not machine-verified.
- The incumbent walk rows (GP minutes, cap 3.0 and stretch, shot matchup term) were not generated here; the sanity run used the
  plain v2 walk. The eval uses whatever file it is given, so the numbers change with the incumbent.
- Log loss vs close, Brier, calibration and Kalshi ROI are not implemented in `eval`; the passes-the-backtest verdict is
  RMSE parts only until they are.
- The prereg lists no extra-stat handling for combos (pra and similar); eval covers pts, reb, ast, 3pm only.
- Travel is measured from the previous game's venue, not from where the team actually was (a long break usually means it flew
  home). The first game of a season starts at the team's own arena. Time zone shift and altitude delta use the same source.
- `p_games_missed` uses the player's current team's games since his last appearance, even if he arrived mid-gap.
- Preseason and All-Star games are not in the schedule history, so rest around the break is calendar-based only.
- Player rows for live games need a candidate list from the caller; no live wiring or env flag exists (none was asked for).
- 2026-27 (file 2027) is partial and live; `game_rosters_2027`, `team_box_2027` are not used.
- Data hygiene: `schedule_2026 2.csv`, `player_box_2026 2.csv`, `game_rosters_2026 2.csv` are byte-identical to the canonical
  files (`cmp` clean). They are ignored here; the script reads only the canonical names.

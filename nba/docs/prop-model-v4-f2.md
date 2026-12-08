# Prop model V4, family F2: lineups and on/off from ESPN play-by-play

Built 2026-12-08 on branch `nba-prop-model-v4-features`. Definition frozen in [prop-model-v4-prereg.md](prop-model-v4-prereg.md).
Code: `nba/scripts/v4_f2_lineups.py`. Scratch and outputs: `nba/raw/v4/f2/` (gitignored). **No 2025-26 scoring has been run.**
The only eval run was the fit-window sanity run (fit 2023-24, test 2024-25), and it is not a look.

## What it is

Every column is state before the game. A game's row reads only the play-by-play and box rows of games that tipped earlier, plus
tonight's out set (below). Seasons are the hoopR year (2025 = 2024-25).

### State update timing (same-tip and in-progress rule)

A game's result (its final margin, minutes, stats) enters ANY state only once a later game's tip is at least 3 hours after that game's tip
(`GLOBAL_LAG`; NBA games run about 2.5 hours, so by then the game is over). Updates are applied in (tip, game_id) order when that condition
first holds. Consequences: games in the same tip slot never see each other (582 of 1,741 tip slots in 2024-26 hold more than one game, and the
old game_id-order walk let an earlier-sorted sibling's final margin move the league-wide blowout bins behind `p_blow` and `shape_dmin` of a
later-sorted sibling, about 4e-6 on `p_blow` in the reviewer's repro), and a game still in progress at a later same-night tip is not read
either. The `p_blow` stored for a game's own per-player blowout tallies is the value its own row saw, not a value recomputed at apply time.
Per-team and per-player state moves under the same rule; since a team never plays twice within 3 hours this changes no per-team value, and one
rule covers everything. The incumbent `MM.State` (`build_minutes_model.py`) updates in game_id order within a tip, but its state is per player
(minutes, team, last) and per team (`team_last`), and a player or team is in one game per tip slot, so a sibling cannot reach another game's
row through it. It has no league-wide state. Not edited. (`MM.expected_margins`, the game model's pre-game margin used as the spread before 2025,
was not audited in this pass.)

### Lineup reconstruction

Source: `pbp_<season>.csv` (ESPN) and `player_box_<season>.csv`. Per game and team:

- Substitution rows: `athlete_id_1` enters, `athlete_id_2` leaves. When an id is missing the text "X enters the game for Y" is matched to the
  game's box roster by name (6 rows in 2024-25, 0.2% of team-games). A row with neither id usable is dropped and counted.
- **Period-start lineups, inference.** Pass 1 walks the period's events in order. A player who acts (shot, rebound, foul, turnover, assist,
  steal, block, jump ball) or is subbed OUT before ever being subbed IN was on the floor at the start. Technical fouls, delay, timeouts,
  ejections and violations are not evidence, because bench players and coaches appear in them. If fewer than five are found, the missing
  places are filled from the players on the floor when the previous period ended and never touched this period (period 1: from the box starter
  flags, only after the evidence pass). If more than five, period 1 keeps box starters first, otherwise the earliest-evidenced five. Counts of
  every fill, trim and conflict are kept in `diag`.
- Pass 2 replays with that start and accumulates seconds on the floor. Quirks handled: a sub-out for a player not on the floor (ignored,
  counted), a sub-in for a player already on (ignored), an action by a player who is "off" (a missed sub-in: he is added, and if that makes six the
  most stale player, the one with the oldest last evidence, is evicted). Time never runs backward inside a period (clamped), periods 5 and up
  are 5 minutes.
- **Junk values.** The coordinate sentinels (-214748340, about 19% of rows) are never read: F2 uses no shot location (that is F4). Team
  rebounds and coach events have no athlete id and are ignored. `Free Throw - Technical` still counts its points and attempt for the shooter.
- Per stint the code tallies, for each player, points, rebounds, assists, 3PM, FGA, FTA, turnovers (usage = FGA + 0.44 FTA + TOV) and, for
  each ordered teammate pair (i, j), minutes together and i's counts while j was on the floor. It also tallies minutes by period (Q1 to Q4, OT) and by score
  margin at the start of each stint (close = within 10, blowout = 15 or more).

### Validation of the reconstruction (nothing here is a model number)

Reconstructed minutes vs box score minutes, every player with box minutes above zero. Box minutes are whole minutes, so a perfect
reconstruction would still show MAE about 0.25 from rounding alone.

| Season | Player-games | MAE (min) | Bias | RMSE | Within 1 min | Within 0.5 | Over 3 min off | Team-games where every player is within 1 min | Q1 starters = box starters (evidence only, no box) |
|---|---|---|---|---|---|---|---|---|---|
| 2022-23 (2023) | 27,660 | 0.270 | -0.015 | 0.429 | 99.29% | 98.56% | 0.17% | 96.5% | 99.89% |
| 2023-24 (2024) | 28,122 | 0.256 | -0.008 | 0.323 | 99.61% | 99.15% | 0.06% | 97.8% | 100.00% |
| 2024-25 (2025) | 28,198 | 0.268 | -0.010 | 0.383 | 99.29% | 98.72% | 0.21% | 96.7% | 100.00% |
| 2025-26 (2026) | 28,627 | 0.262 | -0.007 | 0.384 | 99.52% | 98.88% | 0.12% | 97.1% | 99.92% |

(2021-22: MAE 0.256, within 1 min 99.69%.) Team minute totals vs box: MAE 0.7 min. The pbp stat tallies match the box exactly for 99.9% of
player-games on points, 99.3% on rebounds, 99.7% on assists, 99.99% on 3PM. Per team-game the repair counters average: evicted 0.09,
action-while-off 0.09, fill from carry 0.004, short of five 0.004 (2025-26 only), more than five 0.0004. There is no ground truth for the start of
periods 2 to 4; period-1 starters and box minutes are the only external checks, so the period 2 to 4 error rate is not separately known
(it is bounded by the minutes error above, which would show a wrong start as several minutes of error).

### Features (rate columns are per minute, so the eval multiplies them by projected minutes)

State per player: decayed (0.98 per game played, half life 34 games) minutes, stat counts and per-pair on/off tallies. All on/off rates are shrunk
toward the player's own mean rate with **K = 1000 pseudo-minutes**: `rate_off = (counts_off + K x own_rate) / (minutes_off + K)`.

| Column | Definition |
|---|---|
| `onoff_<stat>` (a) | Sum over tonight's out teammates j with history of `rate_off(i, j) - own_rate`. Stats: pts, reb, ast, 3pm. Total clipped to +-50% of own rate. |
| `usage_<stat>` (b) | Same sum on usage possessions per minute, times the player's own stat per usage possession. Lower noise than (a), same inputs. |
| `shape_dmin` (c) | `(P(blowout tonight) - own average P at his past games) x (shrunk minutes in blowout games - minutes in other games)`. Blowout game = final margin 15 or more. P comes from an expanding table by rounded absolute spread (K = 20 games). The spread is the closing line where held (2025 on), else the incumbent's pre-game model margin (the series its minutes model uses before 2025). Shrinkage 6 pseudo-games. |
| `overlap_<stat>` (d) | For the two highest-usage available teammates: `(recent overlap share - long-run overlap share) x (rate with him on - rate with him off)`. Recent half life 4.3 games. Shares use minutes since the pair was first tracked. |
| `q1..q4_share, ot_share, close_share, blow_share, starter_share, costar_overlap, costar_overlap_recent, rate_<stat>, own_usage_pm, n_prior, m_hist, n_out_hist, n_out, p_blow, spread_abs` | Descriptive state, not stacker inputs (except `rate_*`, used as scale). |

**Tonight's out set is the incumbent's, verbatim** (`build_prop_model_v2.walk`): before 2025 the rotation players (the minutes model's
`rotation()`, same `MM.State`) who did not dress; from 2025 the injury report at 30 minutes pre-tip, statuses Out and Doubtful. The candidate pool uses the incumbent's
30-day rule. So for pre-2025 rows the out set uses the game's own "who dressed" fact, as the incumbent does. Nothing else of the game's own data enters.

### Fixed constants and why

| Constant | Value | Reason |
|---|---|---|
| K (on/off shrinkage) | 1000 pseudo-minutes | `calibrate-k`, scored on 2022-23 only (outside the fit and test windows), at actual minutes. Gain of the shift on the residual (1.0 = shrinkage right): K=1000 gives pts 0.86 (on/off) and 1.12 (usage), ast 1.02 and 1.28; K=500 gave 0.59 and 0.79 (over-trusted noise); K=2000 gave 1.34 and 1.80. reb (0.55) and 3pm (0.27) stay below 1 at every K tested up to 1000, so those two are noisier and the stacker weight scales them down. One K for all stats, rounded, not tuned further. |
| 0.98 / 0.85 decay | per game | Half lives of 34 and 4.3 games, a priori; neither tuned. |
| K_GAMES 6, K_BIN 20 | pseudo-games | A priori, set so a six-game sample gets half weight. Not tuned. |
| Clip 50% of own rate | | Safety against several stars out at once; the sum of single-teammate shifts double counts overlap. Hit rarely (max shift 0.28 pts/min). |
| Blowout 15 / close 10 | points | Conventional, not tuned. |

### Does it add anything beyond `usage_cascade`?

The existing cascade (`build_usage_cascade.py`) is one league-wide beta set per stat on the **production of out rotation teammates by position
group**, used live for pts, reb (and fga, pra), not ast or 3pm (`use` flags in `data/usage_cascade.json`). It has no player-specific term. F2 differs
in three ways: the shift is the player's own measured response to that named teammate being out, it uses on/off by lineup (not by game DNP), and it
adds shape and overlap. Whether that is **more** than the cascade cannot be settled without the 2025-26 look, because the incumbent already contains the cascade
for pts and reb. The fit-window sanity run (below) found a very small addition (at most 0.1% RMSE).

## Leak test (asserts, passes)

`v4_f2_lineups.py test`: for each of six cut games (seasons 2023-24, 2024-25 and 2025-26, at 35% and 80% of the season) it checks that
every earlier row is bit-identical (a) when all later games are deleted from the box, play-by-play and game list, and (b) when the cut game's own
play-by-play and box stats and everything after it are replaced by random numbers (played flags kept). The incumbent's expected-margin series is recomputed from each altered box.

```
season 2024 cut game 401585059 (2023-12-30, 9,897 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2024 cut game 401585654 (2024-03-24, 22,542 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2025 cut game 401704998 (2024-12-29, 9,950 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2025 cut game 401705593 (2025-03-23, 22,551 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2026 cut game 401810291 (2025-12-28, 10,057 earlier rows): truncation identical=True  own-game+later scrambled identical=True
season 2026 cut game 401810883 (2026-03-22, 22,836 earlier rows): truncation identical=True  own-game+later scrambled identical=True
leak test: OK
```

Same-tip test (`v4_f2_lineups.py same-tip`, also run by `test`): the reviewer's repro. Game 401810334 (tip 2026-01-03 00:30Z, 21 rows). The
three games that tipped at the same time or within 3 hours before it (including the earlier-sorted same-tip sibling) are all set to a 150-60
final. Result: max absolute difference over all 35 feature columns = 0.0 (exact), while later games' `p_blow` does move (max 0.0065), so the
test is not vacuous. With the lag set to 0 the test fails, as it should.

```
same-tip test game 401810334: 21 rows, 3 siblings set to 150-60, max abs diff over 35 columns = 0.0; max later-game p_blow shift = 0.00654
```

Also: 8 unit checks on a hand-built game (minutes, pairs, text-fallback substitution, technical foul not counted as evidence), lazy
discount equals direct discount, shrinkage endpoints, clipping. Build is deterministic (two builds give the same md5).

## Coverage

Every played box row gets a row (100%, keyed game_id, team_id, player_id, no duplicates). Share with at least 60 decayed minutes of
history (otherwise rate and shift columns are blank or zero): 97.3% / 97.0% / 97.0% / 97.4% for 2022-23 to 2025-26. Share of rows with at least one out teammate who has history
with the player (so `onoff` can be nonzero): 85% / 85% / 90% / 90%. `shape_dmin` nonzero 97%; two-costar pair 96%. Games with play-by-play: 100%,
100%, 100%, 99.92% (one 2025-26 game has none).

## Fit-window sanity run (not a look)

`eval --rows nba/raw/v4/f1/walk_rows_plain_v2.json --fit 2024 --test 2025` (fit season 2023-24, test 2024-25, base = the walk's refit projection),
27,269 fit rows and 27,355 test rows, all joined. RMSE change vs the incumbent, game-clustered t on the squared-error difference:

| Stat | RMSE incumbent | RMSE + F2 | Change | t | Half 1 (change, t) | Half 2 (change, t) | MAE | Bias |
|---|---|---|---|---|---|---|---|---|
| pts | 5.9581 | 5.9546 | -0.058% | 1.37 | +0.011%, -0.17 | -0.122%, 2.09 | 4.5610 to 4.5619 | 0.000 to +0.052 |
| reb | 2.4967 | 2.4954 | -0.052% | 2.80 | -0.052%, 1.81 | -0.052%, 2.18 | 1.8915 to 1.8899 | 0.000 to -0.003 |
| ast | 1.7956 | 1.7940 | -0.089% | 1.60 | +0.020%, -0.25 | -0.196%, 2.56 | 1.3209 to 1.3203 | 0.000 to +0.016 |
| 3pm | 1.2447 | 1.2447 | -0.004% | 0.13 | -0.084%, 1.86 | +0.073%, -1.53 | 0.8987 to 0.8989 | 0.000 to +0.001 |

Read: effects are tiny and far from the 0.5% bar; this is a pipeline check, not evidence for or against F2. **Contamination caveat:** the walk rows' `refit`
column is a stacker fit on 2024-25, which is this run's test season, so the base has seen the test data and the table slightly understates
what an honest base would show or hide. The `usage` and `onoff` weights have opposite signs for pts (they are collinear by design). Which should survive
is for the real eval.

## Eval command (the prereg bars; do not run on 2025-26 before the look is logged)

```
# 1. the incumbent rows: capped GP minutes (PROP_V2_PM_OVERRIDE) as the incumbent uses them
PROP_V2_PM_OVERRIDE=<cap_pm.json> nba/.venv/bin/python nba/scripts/dump_walk_rows.py nba/raw/v4/walk_rows_incumbent.json
# 2. F2 add-on, fit 2024-25, test 2025-26, same rows in both arms
nba/.venv/bin/python nba/scripts/v4_f2_lineups.py eval --rows nba/raw/v4/walk_rows_incumbent.json --fit 2025 --test 2026 --confirm-look N
```

`--confirm-look N` is the running look count from experiment-log.md; the script refuses to score 2026 without it. Method: per stat, residual of the
incumbent refit projection on four standardised terms (minutes x `onoff`, minutes x `usage`, minutes x `overlap`, `shape_dmin` x own rate), ridge with
lambda = 0.002 n, no free scale or constant, standardised on the fit season only, same rows for both arms. Output: per-stat RMSE, MAE, bias,
game-clustered t of the squared-error difference, and both halves of the test season split at the median tip time. The RMSE parts of the bar are
evaluated per half (change at most -0.5% and t at least 2.5 on both halves; no other stat worse by more than +0.3%). It writes the new projections to
`nba/raw/v4/f2/eval_fit2025_test2026.json` (same shape as F1's) for the shared price pipeline.

## Known gaps

- **Blended log loss vs close is not computed here** (the third prereg condition). It needs the shared ESPN close and Kalshi blend pipeline; the projections are written for it.
  A family cannot pass on RMSE alone.
- **The incumbent is not fully reproduced.** The eval consumes `dump_walk_rows.py` rows (v2 stacker, optionally GP and capped minutes through
  `PROP_V2_PM_OVERRIDE`). The shot matchup term is not in those rows. I did not verify which exact file the owner treats as the incumbent.
- **Walk rows with no F2 row are dropped from both arms**; in the sanity run none were.
- **No 2026-27 play-by-play** in this checkout (`pbp_2027.csv` is absent; per-game releases reported stalled), so 2027 rows have frozen state from 2025-26 and
  `n_out_hist`, `onoff`, `shape` are 0 there. There is also no `reports_2027.jsonl`, so tonight's out set for 2026-27 is empty. A forward shadow needs both feeds.
- **Pre-2025 rows use the game's own dressed list** for the out set (incumbent rule), so the fit season 2024-25 uses reports but a pre-2025 fit season does not. That is
  an incumbent property, not F2's, but it means oracle-regime and report-regime out sets differ in kind.
- **Period 2 to 4 starting lineups have no independent check** beyond minute reconstruction (above).
- The incumbent's expected-margin series (used as the spread before 2025) is inherited; I recomputed it from the altered box in the leak test, but it reads
  the schedule file for scores, so that part is covered by the incumbent's own audit (docs/leakage-audit-2026-10-06.md), not by this test.
- `InjuryAsOf` maps names to ids with the full box in memory (identity only, same as the incumbent).
- Constants K=1000 etc. were chosen on 2022-23 only (K) or a priori; they were not tuned on 2024-25. Several stats (reb, 3pm) are under-shrunk even at K=1000.
- Needs a reviewer who reads the code (prereg requires it) before any result is read; the leak test is mine and is not that review.

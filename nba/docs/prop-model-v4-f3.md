# Prop model V4, family F3: injury-status history

Built 2026-12-08 under [prop-model-v4-prereg.md](prop-model-v4-prereg.md) (the rules and bars there are binding). Code:
`nba/scripts/v4_f3_injury_history.py`. Status: feature table built, leak tests and same-tip test passed, fit-window sanity run
done. **The 2025-26 eval has NOT been run** (the script refuses to without `--confirm-look`). Look number is not assigned here:
log it in experiment-log.md first (the prereg numbers F1 and F2 as looks 28 and 29, so F3 is the next free number once logged).

## Definition (frozen)

Inputs, all already stored, no new pulls: `nba/raw/injuries/reports_2025.jsonl` and `reports_2026.jsonl` (the PDF-derived reports;
**together** they hold the 2024-25 regular season and the 2025-26 season plus the May and June 2025 playoff days, which sit in
`reports_2026.jsonl`, so both files are always loaded, exactly the incumbent's `InjuryAsOf([2025, 2026])`), and
`nba/raw/hoopr/player_box_*.csv` plus `schedule_*.csv` (through `nba_common.games`) for outcomes.

**The cutoff.** A game's report is the latest snapshot at or before tip minus 30 minutes, on the game's ET date, per team
(`nba_common.InjuryAsOf.status`). This is the incumbent's rule (`build_prop_model_v2.walk`: `clk = tip_et - 30 min`). Statuses
seen: Out, Doubtful, Questionable, Probable, Available. A player not on the report is `none`. A game is "report-missing" when no
snapshot for any team exists at the cutoff on its date (176 rows of 2024-25 in the incumbent universe were missing when only
`reports_2025.jsonl` was loaded; with both files loaded, 0 of 35,198 in 2024-25 and 0.17% in 2025-26).

**State before the game.** Per player and per team, built only from earlier games. A finished game joins the state
`GLOBAL_LAG` = 3 hours after its tip (same constant and rule as `v4_f2_lineups.GLOBAL_LAG`), so a game never sees its own result,
a same-tip sibling's result, or a game still in progress. What a game learns when it joins: the status each player of both
teams carried at that game's own cutoff, whether he played (box: not `did_not_play` and minutes above 0), and his minutes. Games
without a report at their cutoff update minutes only; status runs carry over.

| Column | Meaning |
|---|---|
| `st_q`, `st_p`, `st_d`, `st_avail`, `st_out` | tonight's status at the cutoff (one-hot; all 0 for `none` and for report-missing rows) |
| `p_hist` | the player's play rate when listed at tonight's status (Q, P or D only), shrunk to the league rate at that status: `(plays + K x L_s) / (n + K)`. NaN for other statuses |
| `n_hist` | his earlier listings at tonight's status (the count behind `p_hist`) |
| `q_dev` | `p_hist` minus the league rate `L_s`: his excess play rate vs league at tonight's status; 0 when not Q, P, D |
| `q_pool` | his excess play rate pooled over Q, P and D: `sum_s(plays_s - n_s x L_s) / (sum_s n_s + K)`; defined for every row, so it carries to a player who is healthy tonight |
| `days_chg` | calendar days (ET) since the player's status last changed, counted to tonight (0 if tonight's status differs from his last game's), capped at 60 |
| `lst_run` | consecutive team games listed Out, Q, P or D including tonight (0 if tonight is not listed; Available does not count) |
| `prev_out`, `prev_q` | listed Out in his last team game; listed Q or D in his last team game |
| `ret_q` | the status-transition flag: Out last game, now Questionable or Probable |
| `is_return` | tonight is the first non-Out game after a run of 3 or more Out games |
| `gsr` | games he has played since that return (0 on the return game; counted to 10, then 10 for "no active return window") |
| `team_soft` | expected number of rotation teammates unavailable who are Q, P or D tonight: sum of `1 - p_hist` (his own shrunk rate at his own status), the player himself excluded |
| `team_soft_min` | the same weighted by each teammate's mean minutes (last 10 games played) |
| `team_hard` | rotation teammates listed Out tonight, himself excluded |
| `opp_soft`, `opp_soft_min` | the same expected-unavailable load for the opponent |
| `rep_missing` | no report at the cutoff (the row's status columns are 0 or NaN) |

Rotation player: at least 3 games in memory, mean of his last 10 played games at least 15 minutes, played within 30 days of tip
(30 days is the incumbent's own candidate window, `build_prop_model_v2.walk`). Status runs, history and rotation state follow
the player across teams; a mid-season trade moves him to the new team's roster the first time he plays for it, and a player listed
for his new team before he has played for it is counted on the old team's load for that game (documented small gap).

## Constants and why (none set on 2025-26)

| Constant | Value | Source |
|---|---|---|
| `K_PLAYER` (shrink pseudo-count) | 5 | Chosen a priori before any run (a player sees a handful of listings at a status in a year). `calibrate-k` afterwards, on the **fit season 2024-25 only**, walk-forward, 322 listings: log loss K=0.5 0.6495, 1 0.6214, 2 0.6062, 3 0.6022, **5 0.6004**, 8 0.6006, 15 0.6018, 40 0.6037, league-rate-only 0.6054. K=5 is the minimum and is not tuned further |
| `PRIOR` (league start values) | Q 0.39, P 0.77, D 0.07 | Raw play rates when listed, 2024-25 only (Q 0.394 of 208, P 0.770 of 87, D 0.074 of 27; fit data). Used only until the running league rate has data. Note these are fit-season values, so a 2024-25 row sees a constant that was read off its own season; the test season does not |
| `PRIOR_N` | 100 | A priori: the start value counts as 100 listings, then the running league rate takes over |
| `MIN_ABS` | 3 | A priori: an "absence" is 3 or more consecutive team games listed Out |
| `RET_CAP` | 10 | A priori: the return window is 10 games played |
| rotation: 3 games, 15.0 min, last 10 games, 30 days | | A priori; 30 days is the incumbent's own candidate window |
| `DAYS_CAP` | 60 | A priori (the offseason is longer than 60 days; the cap just flattens it) |
| `GLOBAL_LAG` | 3 h | Same as F2 |

The league rates are state too: they are the running totals over earlier games only (with the lag), never a full-season rate.

## Coverage

2024-25 is the first season with reports. Seasons before 2025 return an empty table (`build(2024)` has no rows by design; 2023-24
is loaded only to warm the rotation minutes state, with `FIRST_LOAD = 2024`). 2026-27 (`season = 2027`) has no stored reports:
every row is `rep_missing`. No pulls were made.

| Season | Box rows (one per row of the table) | Report-missing | Listed Q / P (share of box rows) | Raw play rate when listed, Q / P / D (n listings) |
|---|---|---|---|---|
| 2024-25 (2025) | 35,198 | 0.0% | 0.38% / 0.22% | 0.394 (208) / 0.770 (87) / 0.074 (27) |
| 2025-26 (2026) | 34,777 | 0.17% | 0.97% / 0.46% | 0.505 (475) / 0.876 (169) / 0.000 (102) |
| 2026-27 (2027) | 8,846 | 100% | none | no reports |

Q rows with at least one earlier listing at that status: 29% in 2024-25 (it is the first season, so history starts empty on
opening night) and 69% in 2025-26. In the incumbent walk universe (players who played, 27,355 rows in 2024-25 and 27,799 in
2025-26, all joined, 0 dropped): Questionable 78 and 223 rows, Probable 65 and 146, Doubtful 0 and 0 (a Doubtful player is in the
incumbent's out set and is not scored), Available 2,001 and 1,778, `ret_q` 52 and 118, `is_return` 326 and 304, rotation-load
`team_soft > 0.5` 1,026 and 2,047. These counts are feature occurrence only, not scores. **The statuses F3 learns from are rare in the scored universe**
(a Questionable player who plays is 0.3% of 2024-25 rows and 0.8% of 2025-26 rows), so the single-player history columns have
little power by construction; the team and return columns are denser.

Data problems: 3,388 report rows have a player name that matches no box player (`InjuryAsOf.unmatched`): mostly two-way and
rookie players who never appear in a box score (Out, GLeague reasons), a few real name mismatches (Available 73 and
Questionable 72 non-G-League rows in 2024-25 that never match). Same matching as the incumbent, unchanged. Report rows with
name collisions fall back to the incumbent's rule (unique name league-wide, else dropped).

## What F3 adds beyond the incumbent (read from code; not measured separately)

- The walk rows (what the eval scores) remove only Out and Doubtful at the 30-minute report; every other listed player (Q, P)
  stays in the candidate pool and, if he dressed, is scored. The GP and GBM minutes the rows carry use the report only through
  that out set, the pool's team-out count and the player's own days since last game (`last_days` in the rotation pool). They do
  not use a per-player Questionable history.
- Live pricing already weights Questionable teammates in minutes: `pricing.prop_minutes` re-runs the GBM with each Questionable
  teammate out and moves minutes by `(1 - q)`, with `q` from `minutes_gp2.q_plays`, a **flat** role rate (starter 0.598, other
  0.420, frozen forward-only, `PROP_MIN_MAX_U` = 4). This is a pricing-time term, not in the walk rows (the rows are a walk of
  the minutes pool, see prop-model-v4-eval-infra.md "What the incumbent rows are, and are not"). So the eval cannot see it
  either way.
- F3 adds what neither carries: the player's own history at his status (shrunk), Probable and Doubtful alongside Questionable,
  the transition and return-ramp columns, and a soft-availability team load. Overlap to expect: `gsr`, `is_return` and
  `prev_out` overlap F1's `p_games_missed` and `p_rest_days` and the GBM's own days-since-last-game, and `team_hard` is the
  incumbent's out count. F1 failed on exactly the rest and return channel, so a thin result here is the prior.
- Honest expectation: it adds little. The selection that matters (does he play) is already conditioned out because only players
  who played are scored, and the history shrinks to the league rate with 5 pseudo-listings against a median of 0 (2024-25) and 1 (2025-26)
  earlier listings at the status.

## Leak tests (all pass; `python nba/scripts/v4_f3_injury_history.py test`, about 30 seconds)

1. Unit checks on a synthetic 8-game schedule with hand-computed values: return flag and games since return, days since change,
   consecutive listed, the shrinkage formula to 1e-12 (league rate and player rate), team load with own-player exclusion,
   hard-out count.
2. Scramble test, 8 cut points in each of 2024-25 and 2025-26 (random plus the median and next-to-last game): the rows of game g are
   unchanged when g's own played flags and minutes, every later game's outcome, every later report snapshot (later days and g's
   own snapshots after its cutoff) are scrambled, and when the outcomes of same-tip siblings and games within 3 hours before g
   are scrambled. Sensitivity check inside the test: the scramble changes later games' features (max shift 143 and 161 in a
   column), so the identity is not vacuous.
3. Truncation test: delete every game after g (by tip, then game id) and every row through g is identical, including all
   earlier rows.
4. Same-tip test (`same_tip_test`): a tip slot of 8 games; for one game, every sibling and every game that tipped within 3 hours
   before it is scrambled; its 27 rows by 22 columns are identical; later games do change (max later-game shift 7.42).
5. Determinism: two builds of 2024-25 are `equals`; no duplicate keys.

Not covered by a test, and stated plainly: (a) the injury-report cutoff rule is the incumbent's; a snapshot stamped at or before
tip minus 30 minutes is trusted as available then (the files carry `report_et`, there is no independent publish time);
(b) the name to player-id index is built from the box files 2022 through 2026, which names a player only after he first dressed
(the incumbent's index is built the same way: it carries no outcome, but it is not strictly point-in-time); (c) tonight's
`played` appears in the table as a column for scoring and is never an input to the row's features (the scramble test checks this
for g).

## Eval design

Same as F1 and F2: a ridge add-on over the incumbent walk rows `nba/raw/v4/walk_rows_incumbent.json`, base column `refit`. Per
stat, the residual (actual minus refit projection) is regressed on `projection x z` for each standardized F3 column (standardized
on the fit season only, missing set to the fit mean), ridge lambda = n x 0.002, no free scale or constant. Fit 2024-25 (`--fit
2025`), test 2025-26 (`--test 2026`), the same rows for both arms. Output per stat: RMSE, MAE, bias, change in RMSE, game-clustered
t, both halves (cut at the median tip of the test rows). Columns used in the add-on: `rep_missing, st_q, st_p, st_avail, q_dev,
q_pool, days_chg, lst_run, prev_out, prev_q, ret_q, is_return, gsr, team_soft, team_soft_min, team_hard, opp_soft, opp_soft_min`
(18; `st_d` and `st_out` are absent in the scored universe, `n_hist` and `p_hist` are carried through `q_dev`).

`--test 2026` without `--confirm-look N` exits before reading anything (verified: `REFUSED`).

## Fit-window sanity run (2024-25 only; no 2025-26 row scored)

There are no 2023-24 reports, so the F1 style `--fit 2024 --test 2025` run is impossible. The sanity mode is a 60/40 time split of
2024-25 (`--fit 2025 --test 2025 --split`; fit on the first 60% of rows, score the last 40% = 10,941 rows). It tests plumbing only.

| Stat | RMSE incumbent | RMSE with F3 | change | clustered t | half 1 (change, t) | half 2 (change, t) |
|---|---|---|---|---|---|---|
| pts | 6.0075 | 6.0059 | -0.026% | 0.39 | +0.039%, -0.50 | -0.090%, 0.84 |
| reb | 2.5213 | 2.5208 | -0.020% | 0.27 | +0.041%, -0.45 | -0.084%, 0.70 |
| ast | 1.8061 | 1.8052 | -0.051% | 0.58 | -0.022%, 0.20 | -0.081%, 0.58 |
| 3pm | 1.2524 | 1.2520 | -0.031% | 0.88 | +0.002%, -0.03 | -0.064%, 1.53 |

Bias and MAE move in the fourth decimal. Nothing close to the bar (0.5% with t at least 2.5 on both halves); the in-window result is
consistent with "adds little". Written to `nba/raw/v4/f3/f3_cand_fit2025_test2025_split.json` (scratch, never priced).

## Gaps

- No injury reports before 2024-25: the 2024-25 fit season starts with empty history on opening night (29% of Q rows have any
  earlier listing). The fit therefore learns on thinner history than the test season will have (69%).
- No reports for 2026-27 (`season = 2027`): the table has the rows but all are `rep_missing`. A forward shadow would need the
  recorder's live status feed (the incumbent's `pricing.py` reads statuses live); not built here.
- Sample: 78 Questionable and 65 Probable scored rows in the fit season (223 and 146 in the test season). Single-player history
  has little to learn from; the clustered t will be driven by the dense columns (`team_soft*`, `is_return`, `gsr`).
- The walk rows omit the live shot-matchup and stretch terms (prop-model-v4-eval-infra.md), and the flat-role-rate Questionable
  minutes weighting is a pricing-time term the rows do not carry, so any incumbent overlap with F3 through that route cannot be
  measured in this eval.
- Scheduled but unplayed games have no rows (no `candidates` argument as in F1): a live use would need one.
- "Available" players are those the report clears; `lst_run` does not count them as listed. This was set a priori.
- The soft load is computed from rotation teammates in state; a teammate traded in who has not yet played for the team is missed
  (small).

## Exact commands

```
# unit checks, leak tests, same-tip test, coverage (about 30 s)
nba/.venv/bin/python nba/scripts/v4_f3_injury_history.py test
# shrinkage pseudo-count check on the fit season only
nba/.venv/bin/python nba/scripts/v4_f3_injury_history.py calibrate-k
# build the feature tables (scratch in nba/raw/v4/f3/)
nba/.venv/bin/python nba/scripts/v4_f3_injury_history.py build 2025 2026
# fit-window sanity run
nba/.venv/bin/python nba/scripts/v4_f3_injury_history.py eval --rows nba/raw/v4/walk_rows_incumbent.json --fit 2025 --test 2025 --split

# THE LOOK (log it in experiment-log.md first; N = the running look number). Not run.
nba/.venv/bin/python nba/scripts/v4_f3_injury_history.py eval --rows nba/raw/v4/walk_rows_incumbent.json --fit 2025 --test 2026 --confirm-look N
# then the price evaluator on the candidate file it wrote
nba/.venv/bin/python nba/scripts/v4_eval_price.py eval --cand nba/raw/v4/f3/f3_cand_fit2025_test2026.json --fit 2025 --test 2026 --confirm-look N --label "F3 look N"
```

The candidate JSON is `nba/raw/v4/f3/f3_cand_fit2025_test2026.json` (distinct from F1 and F2 outputs; the price evaluator names
`price_eval_f3_cand_fit2025_test2026.{json,md}` from it). It has the same shape as F1's: `fit, test, base, confirm_look, stats,
verdict_rmse_parts, rmse_pass, projections {game_id, player_id, pts, reb, ast, 3pm}`, plus a `split` flag.

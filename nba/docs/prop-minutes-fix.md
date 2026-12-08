# Prop minutes: no pool stretch (build, not yet backtested)

Written 2026-12-07 (Central). Branch `nba-prop-minutes-fix`.

## Problem
Props were priced on GP minutes: raw GBM minutes with the pool rescaled so P(plays) x minutes sums to 239.7. Low-P(plays) players (Questionable, rotation-model doubt) shrink the pool's expected total, so everyone else is stretched at once. 2026-12-07 GS: Podziemski raw GBM 32.1, v2 32.7, average 33.9, priced 38.6 (x1.2).

## Change (Model/data)
- `Pricer.prop_minutes` (and the page's matching block in `ui/projections.template.html`): raw GBM minutes if he plays, plus (1 - q) x the change in his minutes when each Questionable teammate (q = frozen role rate, `minutes_gp2.Q_RATE`) is out. Up to 4 Questionable teammates by minutes; first order, no interactions. No team-total rescale.
- `game_minutes` returns the new number as `min` (what props read) and the old GP/v2/blend number as `min_pool` (the pool view). `PROP_MIN_MODE = 'gp'` restores the old behaviour.
- `prop_board.py`: a G League assignment or two-way reason puts the player in `outs` even when the status column says Available (Nique Clifford, 2026-12-06: projected 14.8, did not play).
- `ledger.py`: slot 10 now logs the pool's GP number (`min_pool`), new slot 14 logs the prop minutes when they differ.

## Numbers (live board 2026-12-07, GS vs NO)
| Player | Old priced | New | Raw GBM | Average |
|---|---|---|---|---|
| Podziemski | 38.6 | 32.1 | 32.1 | 33.9 |
| Lendeborg | 37.8 | 31.5 | 31.5 | 33.2 |
| Green | 30.6 | 25.4 | n/a | 25.2 |

Finding: Curry is not in the GBM's rotation (long absence), so the GBM already assumes him out and the Questionable weighting adds nothing for GS. The returning player's effect (teammates fall when he returns) is not modelled; `returning_hold` covers the props.

## Checks
`scripts/check_prop_minutes.py`: no stretch with no Questionable player, the weighting formula, largest move 2.05 min.

## Not done
- Backtest against v2, raw GBM and current GP (next step, pre-register the rule first).
- JS port is the same formula but not machine-proven against Python; the existing GBM JS parity check covers the GBM it calls.
- Historical prop records are not restated yet; the Lab record's priced column changes meaning from this version on (old rows keep the GP number in slot 10).
- A Questionable player whose injury row vanishes (McDaniels) is unchanged.

## Backtest pre-registration (written 2026-12-07 before any number was computed)
Data: the Minutes record's logged rows, 2026-10-20 to 2026-12-06: last value before tip against the box score, players who played, regular season, game final.
Candidates (as logged): A v2 (slot 0), B raw GBM (slot 4), C GP as priced since 10/29 (slot 10).
D (scenario) equals B exactly wherever no Questionable rotation teammate exists, and cannot be replayed otherwise (the historical model state is not kept). It is therefore scored as B, and the Questionable-teammate subset is reported on its own with n.
Primary metric: mean absolute minutes error and mean bias on players the model projects at 28+ minutes (the prop-relevant group; low-minute bench props are not bets). Secondary: all players, starters (slot 3 = confirmed five), games where a teammate is Questionable, and the 8+ minute miss rate.
Rule: B (and so D) replaces C for props only if on the 28+ group its MAE is lower or within 0.05 minutes of C's AND its bias is closer to 0 AND this holds in both halves of the sample split by date. If C wins MAE by more than 0.05 on 28+, we keep C and look at fixing only its stretch. Bootstrap by team-game for the 95% interval of the B minus C MAE difference. Props-level hit rate and ROI are not claimed from this test (the stored prop prices pair with the prop model, a separate step).

## Backtest results (2026-12-07; `scripts/backtest_prop_minutes.py`, 5,949 players who played, 38 tip days, rows with A, B and C logged)
Group used for the primary metric: recent average of 28+ minutes (neutral to the models; the pre-registration said "players the model projects at 28+", which would let each model pick its own group; that version is also shown: A 4.06, B 3.74, C 3.95 MAE).

| Group | n | A v2 MAE / bias | B raw GBM MAE / bias | C GP (priced) MAE / bias | B - C MAE, 95% interval |
|---|---|---|---|---|---|
| All | 5,949 | 4.63 / +0.45 | 4.44 / -0.39 | 4.41 / +0.50 | +0.027 [-0.018, +0.071] |
| Average 28+ (primary) | 1,835 | 4.12 / +0.23 | 3.83 / -0.55 | 3.97 / +0.60 | -0.148 [-0.264, -0.032] |
| 28+, first half | 952 | 4.47 / +0.57 | 3.99 / -0.03 | 4.32 / +0.98 | -0.333 [-0.499, -0.170] |
| 28+, second half | 883 | 3.73 / -0.13 | 3.66 / -1.11 | 3.60 / +0.18 | +0.052 [-0.112, +0.212] |

**Verdict under the pre-registered rule: not met.** B wins the primary group and the first half, but in the second half B is 0.052 worse than C (tolerance 0.05) and its bias is -1.11 against C's +0.18. The rule says keep C and look at fixing only its stretch.

Exploratory, NOT pre-registered (average 28+, by how far the pool stretch lifted C above B):
| C - B | n | B MAE / bias / miss 8+ | C MAE / bias / miss 8+ | B - C MAE, 95% interval |
|---|---|---|---|---|
| under 1 | 810 | 3.69 / -0.42 / 8.6% | 3.86 / -0.82 / 8.0% | -0.169 [-0.278, -0.061] |
| 1 to 3 | 785 | 3.87 / -0.77 / 9.7% | 3.84 / +1.08 / 10.3% | +0.030 [-0.146, +0.203] |
| 3 and over | 240 | 4.14 / -0.27 / 9.2% | 4.80 / +3.81 / 20.8% | -0.657 [-1.202, -0.119] |

Reading: C is fine when the stretch is small and clearly over-projects when it is 3+ minutes (bias +3.8, 8+ minute misses 20.8% against 9.2%). That is the Podziemski case. B is not a free swap: it runs 0.5 to 1.1 minutes low on starters, worst in the recent half. D cannot be replayed (historical state not kept); only 12 rows (5 at 28+) sit on teams with a logged Questionable player, so the Questionable weighting is untested. The "confirmed starters" row in the script is the lineup-posted flag, which is on for every row, so it is not a subgroup.
Limits: one season so far, bootstrap by team-game, thresholds above chosen after seeing the data, so any rule built on the exploratory split needs a forward test.

## Decision (2026-12-07, user): cap the stretch
`PROP_MIN_MODE = 'cap'` (default): props use GP's number, never more than `PROP_MIN_CAP = 2.0` minutes above the scenario number (`min(GP, scenario + 2.0)`); it only ever lowers GP's number. Python (`pricing.py`) and the page template carry the same rule; `min_pool` keeps the uncapped pool number, ledger slot 14 logs the priced prop minutes. 2.0 was frozen between the exploratory buckets, not fitted.
In-sample replay (average 28+, n=1,835; the same data that suggested the cap, so treat as a ceiling, not a result):
| | MAE | bias | miss 8+ | E - C MAE, 95% |
|---|---|---|---|---|
| C (before) | 3.974 | +0.60 | 10.7% | |
| E (cap 2.0) | 3.853 | +0.25 | 9.4% | -0.122 [-0.169, -0.074] |
| E, first half | 4.158 | +0.66 | 12.2% | -0.160 |
| E, second half | 3.523 | -0.18 | 6.5% | -0.080 |
| E where C - B >= 3 (n=240) | 4.030 | +1.73 | 10.8% | -0.771 |
Live example, GS vs NO 2026-12-07: Podziemski 38.6 to 34.1, Lendeborg 37.8 to 33.5, Green 30.6 to 27.4.
Forward test: from the first slate after merge, same metrics on slot 14 vs slot 10, read after 300 starter rows (about 3 weeks). The cap is not retuned before then. Record to monitor closely if it improves: starters (28+), n=1,835 in-sample, 0 forward.
Still open: Questionable weighting untested historically; McDaniels-style vanished rows; misses table split; historical prop records not restated.

## Prop-level replay (2026-12-07; `scripts/replay_prop_minutes.py`, output `data/prop_minutes_replay.json`)
Method: every stored lean row (leans/<day>.json, 74,868 rows, Oct 22 to Dec 6) re-priced on the capped minutes: E = min(minutes as priced, raw GBM + 2.0) from the Minutes ledger; mu scaled by (E / minutes)^k (k = 1.0 pts, .99 reb, .98 ast, .96 3pm; measured on the live board); p moved by the change in the model's own distribution so the stored calibration offset is kept; side = p > 0.5. The existing Signals and Grades builders then ran on old and new rows. The old rebuild matches the live record exactly (35,193 props, every tier). 64,946 rows had a matched minutes row; 13,725 changed (21%); 2,375 flipped side. A flipped side has no stored price (never inferred), so its units are left out: unit totals are not like-for-like, edge against the market's own chance is.

| Record (graded side vs market-expected) | Old | New |
|---|---|---|
| A+ | 367, 57.8%, edge +5.2 (se 3.8) | 187, 62.6%, +8.8 (se 4.8) |
| A | 804, 54.6%, +2.9 (se 2.5) | 598, 54.2%, +2.0 (se 2.8) |
| A- | 1,907, 55.4%, +3.4 (se 1.6) | 1,642, 57.1%, +4.7 (se 1.7) |
| Strong tier | 1,377, 59.8%, +2.2 | 1,342, 60.5%, +2.8 |
| 5 agree, none against | 33, 78.8%, +15.1 | 30, 83.3%, +19.2 |
| 4 agree, none against | 394, 62.4%, +4.3 | 373, 61.1%, +2.6 |
| 4 agree, 1 against | 164, 62.8%, +4.9 | 147, 62.6%, +4.3 |

Reading: every difference is inside one standard error. The structural change is that the A+ grade halves (367 to 187 props, 1.0% to 0.5% of props) because the inflated minutes were adding the minutes points; the grade cuts were fixed by how often each grade should appear, so this is a calibration decision, not a tuning one.

**Calibration of the model's probability (the part that matters for picks): the cap makes it worse where it moves most.** On the 7,219 resolved rows the cap changed:
| Minutes cut by the cap | n | Brier old | Brier new | mean P(over) old / new | actual over rate |
|---|---|---|---|---|---|
| under 1.5 | 5,382 | .2512 | .2503 | .502 / .486 | .473 |
| 1.5 to 3 | 1,247 | .2503 | .2526 | .503 / .448 | .491 |
| 3 to 5 | 387 | .2507 | .2657 | .502 / .404 | .532 |
| 5 and over | 203 | .2491 | .2767 | .521 / .363 | .527 |
Where the old stretch was 3+ minutes (590 rows) the old probabilities were calibrated (about 51% against 53% actual) and the new ones put 36% to 40% on the Over. Of 1,316 resolved flips, old side right 50.2%, new side right 49.8%; with a cut of 3+ minutes (281 flips) the old side was right 56.2%.
Why, as far as the data says: the prop model's mean and the market line are both built around players whose teammates are out; the stretch is inflated minutes, but the prop model's stacker, cascade terms and the posted line carry a matching lift, so lowering minutes alone moves the player's mean under the line while he keeps clearing it. Minutes accuracy and prop accuracy are different targets. The stacker and variance were fitted on v2 minutes, not on these.
Limits: approximation by scaling (elasticity 0.96 to 1.0 checked on 74 live player-stats); raw GBM stands in for the scenario number; one season; the 3+ minute group is 590 rows. The gap in the 3+ group is about 5 standard errors on Brier, so it is not noise.

## Refit (2026-12-07): what the prop model walk says, and the stretch term
Pipeline: the November GP refit's (`build_gp_pm_override.py`, `PROP_V2_PM_OVERRIDE`), with capped minutes E = min(GP, raw GBM + cap) for every walk candidate, each season scored by a GBM fit only on earlier seasons (`build_cap_pm_override.py`, `dump_walk_rows.py`). Fit 2024-25, test 2025-26, all 27,799 test player-games.
**1. A plain refit on capped minutes changes almost nothing overall and does not fix the starters the cap moves most.** Projection MAE (points) 4.455 (GP, live stacker), 4.450 (capped, live stacker), 4.452 (capped, refit); Kalshi and ESPN-close log loss move in the fourth decimal in both directions. But for starters whose minutes the cap cuts by 3+ (250 test rows, 202 fit rows, about 1.4% of starters) points projections go from bias +0.53 to -1.59 (refit: -1.47), the same on the fit season (-0.15 to -2.29). Rebounds, assists and 3-pointers are nearly unaffected there. These are players whose teammates are out: their minutes were over-projected, but their per-minute production is higher than average, so cutting the minutes alone under-projects points.
**2. Stretch term (the refit that works).** One extra term per stat, `mu x b x (minutes the cap took off GP / his minutes)`, b fitted on 2024-25 starters only: points +0.65, rebounds -0.07, assists +0.55, 3-pointers +0.29 (`STRETCH_B` in `pricing.py` and the page, frozen). Out of sample on 2025-26 starters in the 3+ group: points bias -1.59 to -0.22, MAE 6.075 to 6.010; assists bias -0.39 to -0.15; all-starter MAE moves by +0.003 (noise).
**3. Live-row replay with the stretch term (`replay_prop_minutes.py --stretch`, CAP env var).** Calibration of P(over) on the rows the cap changed, Brier old / new (actual over rate):
| Cap | Rows changed | Cut 3-5 min | Cut 5+ min | Flips |
|---|---|---|---|---|
| 2.0, no stretch | 13,725 | .2507 / .2657 | .2491 / .2767 | 2,375 |
| 2.0 + stretch | 13,725 | .2511 / .2590 (n=403, actual .533) | .2491 / .2578 (n=203, .527) | 1,357 |
| 3.0 + stretch | 5,663 | .2580 / .2634 (n=268) | .2215 / .2325 (n=93) | 534 |
| 4.0 + stretch | 2,145 | .2537 / .2549 (n=164) | .2297 / .2431 (n=39) | 238 |
Minutes accuracy for the same caps (starters, average 28+, n=1,835; group where GP was 3+ above raw, n=240):
| Cap | All 28+ MAE (GP 3.974) | 28+ bias | Stretch 3+ group MAE / bias / miss 8+ (GP 4.80 / +3.81 / 20.8%) |
|---|---|---|---|
| 2.0 | 3.853 | +0.25 | 4.03 / +1.73 / 10.8% |
| 3.0 | 3.900 | +0.46 | 4.23 / +2.73 / 16.7% |
| 4.0 | 3.927 | +0.54 | 4.44 / +3.32 / 18.3% |
| 6.0 | 3.956 | +0.58 | 4.66 / +3.67 / 19.2% |
Reading: the stretch term recovers about half to two thirds of the calibration the cap lost, but at cap 2.0 the 3+ cut group is still 0.008 Brier worse than the old number (about 2 standard errors). A looser cap costs less calibration and keeps less of the minutes gain: that trade is the decision. Signals and grades replay (graded side vs market-expected, old to new): cap 2.0 + stretch: A+ 367 (+5.2) to 207 (+9.2), A 804 (+2.9) to 621 (+2.5), A- 1,907 (+3.4) to 1,750 (+4.8), strong 1,377 (+2.2) to 1,341 (+2.9); cap 3.0: A+ 272 (+6.8), A 741 (+2.8), A- 1,810 (+4.2), strong 1,358 (+2.7); cap 4.0: A+ 323 (+5.7), A 777 (+3.6), strong 1,375 (+2.3). All inside one standard error (1.5 to 4.5 points).
Limits: elasticity scaling in the live replay; raw GBM stands in for the scenario number; b was fitted on the cap-2.0 cut, so it is only approximately right for other caps; 3+ groups are 250 to 600 rows.

## Decision (2026-12-07, user): cap 3.0 with the stretch term; this supersedes the cap 2.0 sections above
`PROP_MIN_CAP = 3.0`, `STRETCH_B` refit at cap 3.0 on 2024-25 starters (pts +0.78, reb -0.28, ast +0.73, 3pm +0.39; out-of-sample on 2025-26 starters the 3+ cut group, n=110, points bias -1.16 to +0.53, all-starter MAE +0.002 for points, i.e. unchanged). Python and page carry the same numbers; the unit checks, GBM JS parity and the page script check pass. Podziemski 34.1 (cap 2.0) becomes 35.1; the cap only ever lowers GP's number.

### Records restated (replay; logged rows are never rewritten; `data/prop_minutes_replay.json`)
Same 35,193 props, rebuilt by the unchanged Signals and Grades builders on the replayed rows (5,663 rows changed, 478 flipped side; flipped rows carry no stored price, so units cover unchanged-side rows only; edge is against the market's own chance):
| Record | Old | New |
|---|---|---|
| A+ | 367, 57.8%, edge +5.2 (se 3.8), +9.5 u | 278, 59.4%, +6.3 (se 4.1), +11.1 u |
| A | 804, 54.6%, +2.9 (se 2.5), +11.8 u | 739, 55.2%, +3.3 (se 2.6), +17.2 u |
| A- | 1,907, 55.4%, +3.4 (se 1.6), +16.7 u | 1,819, 56.1%, +3.9 (se 1.6), +24.6 u |
| B+ | 3,180, 54.4%, +2.3, -64.3 u | 3,120, 53.9%, +1.7, -88.5 u |
| 5 agree, none against | 33, 78.8%, +15.1 (se 7.2) | 33, 78.8%, +15.1 |
| 4 agree, none against | 394, 62.4%, +4.3 (se 2.6), +2.6 u | 385, 61.6%, +3.3 (se 2.6), -3.6 u |
| 4 agree, 1 against | 164, 62.8%, +4.9 (se 3.8) | 157, 63.7%, +5.6 (se 3.9) |
| Strong tier | 1,377, 59.8%, +2.2 (se 1.5), -19.6 u | 1,358, 60.3%, +2.7 (se 1.5), -8.0 u |
Every difference is inside one standard error. The A+ grade shrinks 24% (367 to 278): the grade cuts were fixed by frequency, not results, and are not re-cut.
Calibration of P(over) on the rows the cap changed (Brier old / new): cut 0 to 1.5 min .2531 / .2528 (n=2,114); 1.5 to 3 .2526 / .2542 (n=421); 3 to 5 .2580 / .2635 (n=268, mean P(over) .505 / .451, actual .519); 5+ .2215 / .2313 (n=93, .518 / .439, actual .570). The 361 props cut 3+ minutes are still leaned slightly toward the Under (about 1.4 standard errors); that is the residual cost of this cap.
Forward rule: see "Forward read, registered" below (this line first said 300 starter rows, about three weeks; the accrual rates below correct that).
Records to monitor closely if they improve: A+ and A- (A+ 278, A- 1,819 in the replay, 0 forward), starters at 28+ minutes (minutes MAE, 1,835 in-sample, 0 forward).
How history is handled: Track Record, Signals and Grades are rebuilt each day from the logged leans, so every logged row keeps the minutes it was priced with and the new model applies from the first recorder run after merge (that date is the model-change date for any forward read). The restated replay above is the old-and-new comparison; nothing logged is rewritten.


## Follow-ups built (2026-12-07)
- **Vanished Questionable rows** (`prop_board.keep_vanished_questionable`, `scripts/check_vanished_questionable.py`): a Questionable player whose injury row disappears before tip stays Questionable unless NBA.com confirms him as a starter. Measured 2026-10-20 to 2026-12-06: 78 such players played 53.8%, against 84.6% of the 273 whose row changed to Available (and 0 of 249 who became Out, 80% of 5 who stayed Questionable). Before this a vanished row was priced as healthy (McDaniels, 2026-12-06: Questionable until 1:57pm CT, then gone, projected 35.0, did not play). The Questionable chance of playing used downstream is the frozen role rate (0.598 starters, 0.420 others). Not replayable on past props (the status feed changes, not logged rows).
- **Lab record misses table**: "Biggest misses" now ranks only players who played; players projected but not announced out who did not play are listed in one line below it ("not misses"; books void their props). New days store the 12 biggest misses among players who played plus the 8 largest did-not-play projections (`dnp_rows`); older days are filtered on the page. No accuracy number changes.


## Forward read, registered 2026-12-07 (before any forward row exists)
Runner: `scripts/read_prop_minutes_forward.py FROM ROOT` (self-test: `--selftest`). FROM is the first tip day on the new model, the day PR 653 merges. Nothing is retuned (cap 3.0, STRETCH_B, scenario weighting) until every item that has enough rows has been read.
Accrual in the 2026 record so far: starters averaging 28+ minutes about 41 a day (1,835 in 44 days); starters where GP was 3+ above raw about 6 a day (240 in 38); props the cap cut 3+ minutes about 8 a day (361 in 44). So the thresholds below arrive at roughly:
| Item | Rows needed | About |
|---|---|---|
| M1 minutes: slot 14 (priced prop minutes) MAE <= slot 10 (pool GP) MAE and |bias| no larger, starters 28+ | 1,000 | 24 days |
| M2 minutes: 8+ minute miss share for rows cut 3+ is not higher for slot 14 | 150 | 25 days |
| P1 P(over) of props cut 3+ minutes is within 2 standard errors of the actual over rate (the replay found .45 against .52 to .57) | 300 | 37 days |
| P2 same rows: model Brier not worse than the no-vig market Brier by more than 0.005 | 300 | 37 days |
Signals and grades (A+, A, A-, strong tier) are reported against the market's own chance, not graded pass/fail: the A+ grade alone is about 6 props a day.
If P1 or P2 FAIL: raise `PROP_MIN_CAP` (4.0 was the nearest tested value) or set `PROP_MIN_MODE = 'gp'`; if M1 or M2 FAIL: the minutes change did not hold and `'gp'` is restored for props. A WAIT is not a result.
Context already in the record (old model, before the merge, rows 2026-12-01 to 2026-12-06): A+ 49 props 49.0% (edge -3.7, se 9.1), A 116 at 46.6% (-5.6, se 7.5), A- 201 at 48.8% (-3.3, se 4.4); a week this small is noise, but it is the baseline the forward read starts beside.

## Track Record restated (2026-12-07)

Every record built from the stored prop rows now reads them on the capped minutes. `data/prop_minutes_restated.json` holds the re-priced `[min, mu, sd, p, side]` for each of the 5,398 rows the cap 3.0 plus stretch changed (leans through 2026-12-06, made by `replay_prop_minutes.py --stretch --export`). `scripts/restate_prop_minutes.py` lays them over the rows inside `build_prop_signals.load_days()`, so `prop_signals.json`, `prop_grades.json` and `prop_grade_plays.json` rebuild on every run with the restated season (`VAULT_NO_RESTATE=1` reads the raw rows). The Leans panel in Track Record applies the same overlay in the browser. A flipped side loses its stored price (never inferred), so its units are left out and its win is scored on the new side. Rows logged after the merge are priced by the new model and need no entry.

Prop signals card, verdict tiers (old to new):

| Tier | Forward (from 11/08) | vs mkt | ROI | Rebuilt in-sample |
|---|---|---|---|---|
| Strong | 512-369 n 881 to 506-356 n 862 | +0.6 to +1.0 | -4.4% to -3.5% | 311-185 (+4.1%) to 313-183 (+4.9%), n 496 |
| Lean | 4448-3724 to 4411-3708 | +1.1 to +1.0 | -3.5% to -3.7% | 2600-2046 to 2595-2044 |
| Split | 4200-3990 to 4213-4019 | +0.2 to +0.1 | -4.8% to -5.0% | 2778-2625 to 2779-2626 |
| Against | 2267-2412 to 2284-2425 | -0.7 to -0.7 | -7.5% to -7.2% | 1296-1430 to 1298-1433 |

Flagged for close monitoring: Strong forward improves, n 862 (ROI is still negative at -3.5%; part of the move is the ROI base shrinking when flipped sides lose their price). Grades: A+ 367 (+9.5u) to 278 (+11.1u), A 804 to 739, A- 1,907 to 1,819, all within 1 se of the old.

Not restated, and why: logged bets (cube, Props Sim, Best Bets, signal ledgers) are what was actually published at the prices then stored; re-deciding which props would have crossed the edge floor needs prices for sides that never had one.

## Frozen rule records and the 2025-26 backtest restated (2026-12-07)

**Sharp V2 NBA prop rules**, rebuilt on the restated rows (`prop_grade_plays.json` and `prop_signals.json`, nights Oct 22 to Dec 6; old = stored model, new = capped minutes). Win-loss, then ROI on priced props. The 11/08 forward slice is the part that was out of sample when the rules were set.

| Rule | All nights, old | All nights, new | Forward from 11/08, old | Forward from 11/08, new |
|---|---|---|---|---|
| nba-sig5 (5 of 5, none against) | 26-7 n 33, +17.7% | 26-7 n 33, +17.7% | not split | not split |
| nba-aplus (A+ on PRA, RA, PA) | 82-50 n 132, +12.2% | 64-36 n 100, +14.0% | 70-45 n 115, +10.9% | 53-33 n 86, +10.7% |
| nba-reb-a (reb A+, A, A-, grade side = model side) | 247-191 n 438, +5.6% | 221-169 n 390, +5.5% | 166-136 n 302, +2.8% | 145-116 n 261, +3.2% |
| nba-ast-a (ast A- over, 3 or 4 agree) | 42-11 n 53, +33.2% | 41-11 n 52, +31.5% | 32-8 n 40, +32.7% | 32-8 n 40, +32.5% |

Inside nba-aplus: PRA 27-19 (+7.5%) to 23-15 (+10.4%), RA 26-16 (+13.6%) to 17-9 (+16.5%), PA 29-15 (+16.0%) to 24-12 (+16.3%). Inside nba-reb-a: A+ 36-28 n 64 (+2.1%) to 25-14 n 39 (+16.1%), A 56-43 (+6.6%) to 53-42 (+4.0%), A- 155-120 (+6.1%) to 143-113 (+4.4%). Flagged for close monitoring: nba-reb-a A+ improves from +2.1% to +16.1% on n 39 only, which is a sample-size effect, not evidence; nba-aplus RA is 17-9 on n 26. The rules' live gates run on the capped minutes from the merge; their records here are history only. nba-ast-a barely moves (one prop out).

**2025-26 backtest** (`build_signals_backtest.py run cap`, `PROP_V2_PM_OVERRIDE` = `build_cap_pm_override.py` output, `PROP_V2_GP_FILE` = its `.gp.json`, stretch term applied; the registered `new` run reproduces byte for byte with the same override files). Primary read under the registered rule: A+/A/A- together n 580 to 565, 51.0% won against 52.8% expected, edge -1.7 to -1.8 points (z -0.72 to -0.75), still INCONCLUSIVE. 4+ agree with none against: n 43, edge +1.7, unchanged. Strong tier n 163, 64.4%, edge +7.6, unchanged. A+ n 71 to 67 (edge -2.4 to -1.0), A n 152 to 155 (-2.4 to -2.7), A- n 357 to 343 (-1.3 to -1.6). 4 agree, 1 against 41-13 unchanged. Numbers: `data/signals_backtest_cap.json` (the `new` file is untouched).

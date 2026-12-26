# NBA experiment log and live-ledger accept rules

Written 2026-10-07 as part of the leakage audit (docs/leakage-audit-2026-10-06.md, finding 3). Written and committed
before anyone looks at the live shadow ledger results (`nba/data/track.json`, `bets/`, recorded since 2026-09-30). I have
not read those results.

## 1. What has already used the 2025-26 season

Everything below tested on 2025-26 (or fit on 2024-25 and tested on 2025-26). Whether the rule was written first is taken
from each doc's own words; "not stated" means the doc does not say.

| Experiment | Doc | Rule written first? | Outcome |
|---|---|---|---|
| Game model tune and test | game-model.md | not stated | context only, t 1.23 vs close |
| Minutes model v1, v3 | minutes-model.md, minutes-model-v3.md | not stated | v3 candidate |
| Prop model v1, v2, v3 ladder, v3 full | prop-model*.md, v3-plan.md | v3 plan exists; v1/v2 not stated | v2 shipped; v3 candidate |
| Rates v3 (per-stat memory) | rates-v3.md | not stated | candidate |
| Starters feed | starters-feed.md | not stated | candidate |
| Minutes v3 pricing | minutes-v3-pricing.md | yes ("pre-registered") | decision per doc |
| Moved players | moved-players-test.md | yes (committed before) | NO-GO |
| Season start | season-start-test.md | yes (committed before) | NO-GO |
| Game venue sharpness | game-venues-test.md | yes (committed before) | blend NO-GO (log-loss change +0.0011, SE 0.0011) |
| Hit rates | hit-rates.md | yes ("rule fixed first") | per backtests.json, a streak is not enough to beat the price |
| Pick'em correlation | pickem-correlation.md | yes | GO |
| Copula step A | copula-fit.md | yes | NO-GO |
| Copula step A2 | copula-fit-a2.md, copula-freeze.md | yes, and moved to the **2026-27 holdout** | frozen, waiting |
| Consensus engine | consensus-engine.md | not stated | 3 Kalshi GO cells |
| Lean search (11 trials) | lean_trials_nba.json | yes (all trials logged, bar rises with trials) | all 11 rejected |
| Public-data sweep: RAPM, PBP garbage time, Kalman rates (volume, percentages) | reverse-engineering-targets.md items 2-7 | pass bars written in each script before running (one amendment, disclosed) | RAPM NO-GO; garbage time NO-GO; Kalman volume tiny (<= 0.3% RMSE), percentages NO-GO |
| Minutes GBM vs linear (two holdouts: 2024-25, 2025-26) | minutes-gbm.md | yes (bar in the script header) | PASS on accuracy, oracle absences; shadow only |
| Minutes spread model | minutes-spread.md | yes | FAIL (+0.75% / +0.80% CRPS vs a 1% bar) |
| Simulation challenger (10k and 50-draw sims vs analytic v2, single props) | sim-challenger.md | yes (one disclosed amendment after run 1: calibration) | sim10k = v2 (8/8 cells same); 50-draw sims same or worse (0 better); NO-GO as a probability engine |
| SmartStake multi-book closes, Circa/Bookmaker lead, fitted book weights, ladder fits | docs/smartstake-experiment-log.md | yes (written 2026-10-17, no outcomes read) | not graded yet |
| Kalshi total ladder anchored to the sportsbook open | game-model-experiments.md, game-model-experiments-results.md | yes (committed before scoring) | NO-GO. 8% one-contract ROI +18.0% then −3.4% (z 4.13, 0.57). Second half not positive |
| Game-model widened retune (K, REP, ALPHA, CT, and C on the 1pm report) | game-model-experiments.md, game-model-experiments-results.md | yes (committed before scoring) | NOT SHIPPED. Spread MAE t −1.45, total MAE t 1.51. Candidate CT 0.2 would stop the paper bot. game_model.json unchanged |
| NBA lean tracking: the model's side (model-only P(over) at the modal line) on every priced prop, graded against the box score, compared with always-under and the market side | lean-tracking.md | yes (written 2026-10-22 before any lean was recorded) | FORWARD ONLY from the 2026-10-22 recorder merge (PR 216). No outcome yet: nothing is quoted under 100 graded leans. Backtest series (2025-26, lean 53.3% vs always-under 53.2%, gap +0.1 pts, CI -2.6 to +3.0) and a 13-game psim backfill are descriptive and not counted as clean tests |
| Prop calibration tests: (1) cap the gap at its 90th percentile in the lean-search stack, (2) last-look gate on ledger bets, (3) halve the blend's distance from the market in the first four weeks | prop-calibration-tests.md | yes (committed before the runner; written 2026-10-25) | Test 1 (look 27 on the 2025-26 lines) REJECT 2026-10-25: capped gap better in 3 of 3 folds but +0.0004 log-loss, t 0.92 vs 2.5 needed (prop-calibration-results.md). Tests 2 and 3 are forward only (games from 2026-10-26) and unread until their sample rules are met. |
| Early-season minutes: blend a team's first three games into the projected minutes (w fitted on 2024-25 window, scored on 2025-26, team games 4 to 10) | early-minutes-blend-test.md | yes (committed before the runner; written 2026-10-25) | PASS 2026-10-25: w 0.394; minutes MAE 5.12 to 4.62 (t 7.25), props pooled gain 1.9% (t 5.97), all four stats better, both halves positive. Approximated through minutes only; no price-level test yet (early-minutes-blend-results.md) |
| Early-season minutes blend, round 2: frozen w 0.3939 on walk seasons 2023 and 2024 (2022-23, 2023-24; in-sample for the minutes model, not for the blend) | early-minutes-blend-round2.md | yes (committed before the runner; written 2026-10-25) | MIXED 2026-10-25: 2023-24 PASS (minutes t 6.99, props t 5.78); 2022-23 FAIL on minutes (gain 0.06 min, t 1.87; props t 3.75, direction positive). Round 1 stands for 2025-26 and 2023-24 only (early-minutes-blend-round2-results.md) |
| Matchup volume test, Stage 1: shot-diet and assist-location matchup index against the miss in 3-point attempts and assists (fit 2024-25, test 2025-26, control = random defense) | matchup-volume-test.md | yes (committed before any index was built; written 2026-10-25) | RUN 1 INVALID (league mean counted All-Star game teams); corrected run PASS 2026-10-25 for 3PM and AST, all six conditions, frozen 2024-25 slopes 0.881 / 0.778 (volume t 3.59 / 3.88; control fails; player mix no better than opponent-only) (matchup-volume-corrected-results.md). Run 1 text: FAIL on the registered rule (slope from 2024-25 overshoots: 3PM 0.885 vs 0.119 own, AST 0.752 vs 0.364), but 2025-26 own slopes are positive (t 3.50, 6.88) with a monotone dose response (top fifth +10.4% 3PA, +13.0% assists vs projection). Next: freeze 2025-26 slopes, forward 2026-27 shadow (matchup-volume-results.md) |
| Prop model V4 (new data families on top of the live model) | prop-model-v4-prereg.md | yes (committed before any feature or runner; written 2026-12-08) | REGISTERED 2026-12-08. Looks 28 (F1 schedule load) and 29 (F2 lineups and on/off) run 2026-12-08: both FAIL the bars (best RMSE gain 0.098%, F2 points, t 3.87, vs 0.5% needed; no close log-loss gain), see prop-model-v4-results.md. Looks 30 (F3 injury-status history) and 31 (F4 shot and game-state proxies) run 2026-12-08: both FAIL (best RMSE gain 0.037% F3 pts, 0.051% F4 3pm; F3 3pm worse, t -2.17). Real holdout is 2026-27 forward |
| Matchup volume test, Stage 1: shot-diet and assist-location matchup index against the miss in 3-point attempts and assists (fit 2024-25, test 2025-26, control = random defense) | matchup-volume-test.md | yes (committed before any index was built; written 2026-10-25) | FAIL 2026-10-25 on the registered rule (slope from 2024-25 overshoots: 3PM 0.885 vs 0.119 own, AST 0.752 vs 0.364), but 2025-26 own slopes are positive (t 3.50, 6.88) with a monotone dose response (top fifth +10.4% 3PA, +13.0% assists vs projection). Next: freeze 2025-26 slopes, forward 2026-27 shadow (matchup-volume-results.md) |
| Shot matchup term LIVE for 3PM and AST (slopes 0.881 / 0.778 frozen from 2024-25, in force from 2026-10-26, at the owner's direction ahead of the forward read) | matchup-live.md | yes (forward read, KEEP / DEMOTE rules and early stop registered before any 2026-10-26 game) | READ 2026-12-23 (`data/matchup_forward.json`): **DEMOTE both** — 3PM gain `-0.0031`, t `-1.77` (`n=23,268`, 55 nights); AST gain `-0.0161`, **t `-3.17`** (`n=26,555`, 55 nights; also crossed `-2.5` early-stop). Demotion PR pending owner approval. |
| Shot matchup term LIVE for points (0.6845 x P_vol + 0.700 x P_eff) and rebounds (0.259 x R_miss), team-level, frozen 2024-25 slopes, from 2026-10-27 | matchup-live.md | yes (forward read, KEEP / DEMOTE and early stop registered before any 2026-10-27 game) | READ 2026-12-23 (`data/matchup_forward.json`): **DEMOTE both** — PTS gain `-0.0102`, t `-1.23` (`n=44,233`, 54 nights); REB gain `-0.0013`, t `-1.58` (`n=38,313`, 54 nights). Demotion PR pending owner approval. |
| Matchup test for points (volume P_vol, efficiency P_eff) and rebounds (R_miss), Stage 1: opponent-only indices, fit 2024-25, test 2025-26, control = random defense, real teams only | matchup-points-rebounds-test.md | yes (committed before any index or event extraction exists; written 2026-10-25) | PASS 2026-10-26 for all three alone: P_vol (stat t 4.71, slope 0.706), P_eff (t 3.43, 0.727), R_miss (t 3.23, 0.259, tiny). Points live form = joint pair (0.6845, 0.700; beats P_vol alone t 3.14). Controls fail (matchup-points-rebounds-results.md) |
| Matchup test for steals (S_tov), blocks (B_2pa) and turnovers (T_forced), Stage 1: opponent-only indices, incremental over a pace control, fit 2024-25, test 2025-26, control = random defense, real teams only; extra stats are display-only, so no live step without a forward record | matchup-stl-blk-tov-test.md | yes (committed before any index exists; written 2026-10-26) | 2026-10-26: steals PASS (incremental over pace t 3.74, slope 0.68), turnovers PASS (t 4.61, 0.79), blocks FAIL (t 0.62). Display-only stats: no live change without wiring and a new forward record (matchup-stl-blk-tov-results.md) |
| Matchup term for steals and turnovers: wiring (joint pace + matchup form, frozen slopes) and a new forward record (xstat source) registered before any build | matchup-extras-wiring.md | yes (written 2026-10-26, nothing built) | READ 2026-12-23 (`data/xstat_forward.json`): **DEMOTE both** — STL gain `+0.00072`, t `+0.98` (`n=8,579`, 55 nights); TOV gain `+0.00032`, t `+0.26` (`n=8,579`, 55 nights; bar `t >= 1.65`). Demotion PR pending owner approval. |
| Rotation-aware minutes: per-game-state P(plays), P(rotation), minutes, mixed by blowout probability (fit 2022-23 to 2024-25, test 2025-26) | rotation-minutes-test.md | yes (committed before any model was fitted; written 2026-10-25) | FAIL 2026-10-25: minutes MAE 4.922 to 4.797 (t 8.84) but ranks 9-12 worse (-0.035, t -1.69), starters in blowouts +0.001, props +0.15% (t 2.11), 3PM worse. Mixture C no better than single model B (-0.005, t -3.06); oracle state 4.637 (rotation-minutes-results.md) |
| Rotation-aware minutes round 2: C2 = C plus a rank-group bias calibration fitted on the last 40% of 2024-25; pool-size robustness of top-8 bias (2025-26 already read for diagnostics) | rotation-minutes-round2.md | yes (committed before round 2 was fitted; written 2026-10-25) | FAIL 2026-10-25 (2 of 6): C2 minutes 4.922 to 4.794 (t 9.06), but the calibration moved top-8 bias to +0.65, short pools still +1.10, fringe -0.015, props -0.09% (t -1.32). Padded pools fixed (-1.83 to +0.09). Next: pool size as a feature, validated on earlier seasons, forward shadow as the test (rotation-minutes-round2-results.md) |
| Rotation-aware minutes round 3: C3 = C plus pool-size features; fit 2022-23, 2023-24, first 60% of 2024-25; verdict on the last 40% of 2024-25 (2025-26 context only) | rotation-minutes-round3.md | yes (committed before round 3 was fitted; written 2026-10-25) | FAIL 2026-10-25 (3 of 6) on the 2024-25 validation slice, but pool-size bias fixed: top-8 bias +0.07 / -0.07 / -0.22 (A: +0.67 / -0.50 / -2.50); minutes MAE 5.155 to 4.971 (t 6.96); fringe -0.07, ranks 9-10 -0.80, props -0.02% (t -0.16). Next: forward shadow with padded/short pool cuts (rotation-minutes-round3-results.md) |
| Rotation-aware minutes C3 as a never-priced shadow: frozen round 3 model (fit 2022-23 to 2024-25), logged in the Minutes record from the first poll after merge; forward read on or after 2026-12-15 (150 games, 3,000 player-games) | rotation-minutes-shadow.md | yes (rule registered before any row exists; written 2026-10-26) | READ 2026-12-23 (`track.json` `minutes_days`): **FAIL** — MAE `4.634 -> 4.572` (`+0.062`, `day_t=+2.81`, `n=8,589`, 55d), but fails top-8 `±0.5` min pool-bias bar (`size<=12` `+0.670`, `n=2,791`; `size>=15` `+1.050`, `n=460`). Superseded by GP2/M6 (`4.198` MAE). |
| Overs cohorts (tracked, not bets): O1 over leans gap >= 0.25, O2 overs where the market also leans over, O3 overs against the market (check), U1 strongest unders (check); forward only from 2026-10-26, WORKS if the game-clustered interval lower end > 52.4% with 300 rows and 100 games, read once on or after 2026-11-23 | overs-cohorts.md | yes (registered before any new game is scored; the first four nights are excluded; written 2026-10-26) | READ 2026-12-23 (`data/overs_cohorts.json`): **O1 WORKS** (`58.65%`, `[56.6%, 60.6%]`, `+0.45%` u/priced, `n=3,794`), **O2 WORKS on hit rate** (`55.42%`, `-4.22%` u/priced, `n=7,754`), **O3 FAILS** (`48.23%`, `n=3,413`), **U1 WORKS** (`63.57%`, `[60.2%, 67.0%]`, `+3.03%` u/priced, `n=1,455`). |
| Closing-line shadow: price movement toward the minutes model's side at the first look (same line, gap >= 0.03, free props; forward from 2026-10-30; WORKS at 500 props, 30 games, CLV > 0, z >= 2) | clv-shadow.md | yes (rule registered before any forward row; discovery window 2026-10-19 to 29 looked at several ways, descriptive only) | READ 2026-12-23 (`data/clv_shadow.json`): **WORKS** — forward free cohort `n=9,833` props, `369` games, CLV **`+0.49` pts** (`+0.00489`, SE `0.00033`, **`z = 15.0`**), positive across all 4 stats. |

So the NBA side is in better shape than the NFL side: most later tests were pre-registered, and the copula test already uses
a season nobody has looked at. The gaps are the early model builds (game, minutes, prop v1/v2) with no written accept rule,
and no single place that counts how many looks the 2025-26 season has had. This file is that place; append a row for every
new test.

## 2. Multiplicity on the Kalshi GO signals

The GO gate is z >= 2 per cell, and there are many cells. Re-counting the cells with 50+ bets across the v2 and consensus
backtests gives 68 (engine variants overlap heavily, so 68 overstates independent tests and the correction below is
conservative). At z >= 2, 68 cells should produce about 1.5 false GO cells by chance alone. Holm-adjusted one-sided p-values,
after the consensus backtest was rebuilt with the as-of candidate rule (see section 5):

| Cell | n | ROI | z | Holm p (68 cells) |
|---|---|---|---|---|
| v1 blend 3pm NO | 3,200 | +10.2% | 3.56 | 0.013 |
| v2 blend 3pm NO | 3,262 | +8.7% | 2.86 | 0.133 |
| Consensus + model 3pm NO | 1,545 | +16.5% | 2.84 | 0.140 |
| Consensus + model pts NO | 1,835 | +8.8% | 2.38 | 0.511 |

Read: only the strongest 3-pointer NO cell clears a 5% family-wise bar; the other two 3-pointer cells sit at about 0.13 to
0.14 and the consensus points NO cell at 0.51. These are the conservative bound, not proof of no edge: the variants are
correlated, so the true family is smaller than 68. Treat points NO as WATCH, and the 3-pointer NO cells as probable but
unproven until the live ledger agrees. These ROIs are also before the Kalshi structural bias check: any NO-side edge must beat
the price-only "bet every NO" baseline (nba/README gotchas). On the ladder test price-only NO earns +5.2% on 3-pointers and
makes no points NO bets at all, so the consensus 3-pointer edge is about 11 points above the plain bias.

## 3. Accept rules for the live ledger (fixed now)

Frozen candidate list, as of the commit that adds this file: **(a)** v2 blend 3pm NO, **(b)** consensus + model 3pm NO,
**(c)** consensus + model pts NO. Live ledger = shadow bets recorded since 2026-09-30, one 1-unit bet per key at its first
3% price, per `nba/scripts/ledger.py`.

- **Evidence needed to promote a cell to a shipped GO:** at least 300 live bets and 50 game days; ROI > 0 after fees; live z >= 2.13
  (one-sided 0.05 split across the 3 frozen cells); mean CLV against the close not negative.
- **Which price counts:** promotion is judged on the **entry price**, the first poll the edge reached 3% (the price a live
  bettor could actually take, paying the ask for YES or 1 minus the bid for NO, plus the taker fee). Close ROI and CLV are
  reported beside it as diagnostics, never as a substitute. The backtest's clock (Kalshi 30-minute pre-tip VWAP, no spread, no
  size limit) is not comparable to either, so backtest ROI is never used to meet or excuse a live threshold. Added 2026-10-07,
  before the ledger was read.
- **Demote (GO becomes WATCH):** live ROI < 0 with z <= -1 once there are 150 live bets.
- **Anything not on this list** (a new stat, side, venue or engine) gets no live credit; it must be pre-registered here first
  and wait for its own 300 bets. Reading the ledger for a new pattern and then proposing it does not count.
- **Looks:** the ledger may be read monthly for monitoring; promotion or demotion decisions are made only when a cell reaches
  its bet count, using the first time it does, not the best time.
- **Changes after the fact:** if this file is edited after the ledger has been read, record the date and the reason below, and
  the result is exploratory.

## 4. Gaps this does not close

- The early NBA models (game, minutes v1, prop v1 and v2) were tuned on 2025-26 and cannot be unseen. Only live and the 2026-27
  copula holdout are clean.
- The multiplicity count is of cells in files on disk; any test that was run and not saved is not in it.
- Not audited this pass: `build_consensus.py` candidates, the live pricing code's bet clock, `lean_search_nba.py` internals.

## 5. Consensus audit (2026-10-07)

`build_consensus.py` uses the v2 walk, so its saved results were built with the old box-score candidate rule and were stale
after the candidate fix. Rebuilt. Changes: consensus 3pm NO z 3.30 -> 2.84 (ROI +16.8% -> +16.5%), pts NO z 2.26 -> 2.38,
ast NO z 1.99 -> 0.41, ast YES dropped below the signal list. Robustness (`nba/scripts/audit_consensus.py`, ladder test,
consensus + model): last trade instead of the 30-minute VWAP leaves 3pm NO intact (+17.3%, z 3.01) and weakens pts NO
(+5.3%, z 1.59). Requiring 500+ contracts in the last 30 minutes leaves too few rungs to test (pts NO n 221, z 0.84; the other
cells fall under the 400-row minimum): median 30-minute volume per rung is 105 contracts and 86% of rungs trade under 1,000, so
none of these edges has been shown to be executable at size. Only the live ledger can show that.

## 6. Starters feed and minutes v3 (2026-10-07)

The starters feed used in backtests is stamped about 2.5 hours after tip and is effectively post-game truth (5,285 of 5,286
team-games all five starters right; 0 of 21,485 listed inactives played). Rule fixed now: **minutes v3 with starters (v3s) does
not ship, and its backtest gain is not cited, until it is re-tested on live Expected -> Confirmed timestamps (recorder logs them
from 2026-27) with candidates built by the as-of rule.** Minutes v3 without the feed is unaffected in ranking (still ahead of v2
by about 0.04 minutes) but its absolute error is 5.00, not 4.65, once non-dressed candidates take minutes
(`nba/scripts/audit_minutes_v3.py`).

## 7. Execution cost sensitivity (2026-10-07), `nba/scripts/audit_spread.py`

Historical Kalshi data here is trades only (no bid or ask), and the live recorder has almost no Kalshi player-prop books yet
(8 points rungs on 2026-10-05, none for 3-pointers), so the real spread is unmeasured. Instead, an extra half-spread h was added to
both the 3% edge test and the bet cost (YES at the ask, NO at 1 minus the bid). Consensus + model, Kalshi ladder, second half:

| Half-spread h | 3pm NO | pts NO |
|---|---|---|
| 0.00 | +15.7%, z 2.80, n 1,548 | +8.9%, z 2.38, n 1,834 |
| 0.01 | +17.0%, z 2.41, n 1,109 | +3.9%, z 1.68, n 1,105 |
| 0.02 | +15.0%, z 1.86, n 794 | -2.5%, z 0.22, n 614 |
| 0.03 | +14.8%, z 1.15, n 527 | -11.0%, z -1.70, n 331 |

Read: the 3-pointer NO edge keeps its ROI up to a 3-cent half-spread (fewer bets qualify, so z falls), while the points NO edge is
gone by 2 cents. Points NO therefore needs a half-spread under about 1 cent, which thin rungs (median 105 contracts per 30 minutes)
rarely offer. Once regular-season props list, measure the real half-spread per stat from the recorder's bid and ask before
trusting either cell; this section's table is the bar to compare it against.

## 8. Tier 2 trading gate (SIGNED 2026-10-10, in force)

Written before the live ledger has been read (the file header still holds: no one has looked at `track.json` or `bets/`). It replaces
the "300 live bets and 50 game days" promotion rule in section 3 **for real-money sizing only**. Section 3 still governs the page's
"Proven" label. Context and tiers: `docs/update-plan.md` Phase 1.5. Numbers below are computed from `data/consensus_bets.json`
(consensus + model, 3PM NO, 2,022 bets over 277 games, `kalshi_ladder` plus `books_to_kalshi`), game-clustered like `calibrate_edge.py`.

### 8.1 What the data can and cannot prove

Backtest ROI on this cell is +16.6% per bet (z 3.5, game-clustered). The game-clustered SE is about **0.79 / sqrt(games)** per unit
risked. Games needed for z >= 2.13 at a true ROI of:

| True ROI | Games |
|---|---|
| 15% | ~130 |
| 10% | ~285 |
| 7% | ~580 |
| 5% | ~1,140 |
| 3% | ~3,170 |

About half of all games produce a 3PM NO entry bet (277 games in the backtest's second half), so a season is roughly 600 such games.
A fixed "prove it first" bar therefore cannot open at a realistic edge this season. Group-sequential test with looks at 150, 300 and 450
games, one-sided alpha 0.05/3 (boundaries z 3.76, 2.66, 2.17, simulated): chance of passing by game 450 is **21% at a true 5% ROI, 39% at
7%, 69% at 10%, 97% at 15%**, and 1.5% at 0%. That is a sound test and a slow one.

### 8.2 Rule: size on the evidence, do not wait for a verdict

Real-size stake for a cell is **quarter Kelly on the posterior-mean ROI**, after every game day, so size grows as evidence accumulates
and falls if it does not.

- **Prior (judgement, fixed here):** true ROI ~ Normal(mean 5%, sd 5%). About 30% of the backtest's 16.6%, consistent with the calibration
  table (promised edges keep about half) and the 68-cell multiplicity. The sd lets the data move it.
- **Data:** shadow-ledger entry-price bets for the cell, ROI per unit risked after fees, game-clustered SE = 0.79 / sqrt(games).
- **Posterior:** normal-normal update. Examples (observed ROI -> posterior mean, P(ROI > 0)): at 150 games, 5% -> 5.0%, 90%; 10% -> 6.9%,
  96%; 15% -> 8.7%, 99%. At 300 games, 5% -> 5.0%, 93%; 10% -> 7.7%, 99%. At 150 games, 0% observed -> 3.1% posterior, 79%.
- **Conditions to trade above Tier 1 size** (all required): at least 100 games on the cell; **observed** ROI after fees > 0 (the prior must
  not carry a flat or losing cell); P(ROI > 0) >= 0.90; mean CLV against the close not negative; cell not demoted.
- **Caps:** 1% of bankroll per order, 3% per game, daily loss stop, and no more than 2x the previous week's average order size in any week
  (so a lucky run cannot jump the size).
- **Demote (stop real size, back to Tier 1):** observed ROI < 0 with z <= -1 after 150 games, or P(ROI > 0) falls below 0.80.
- **Frozen cells:** 3PM NO (consensus + model) first. Points NO needs a measured half-spread under about 1 cent before it trades at all.
  Anything else follows section 3's "pre-register first" rule.
- **"Proven" label unchanged:** the page's Proven badge still needs section 3 (or the group-sequential bound in 8.1 at games 150, 300,
  450). Sizing on the posterior is not a claim of proof.

### 8.3 Why this is acceptable

Decision-wise, a modest stake on a plausible 5% edge has positive expected value even when it is not proven, and the posterior shrinks
it toward zero size if the live record disagrees. The costs are a prior chosen by judgement and no formal false-positive guarantee on the
trading decision. Both are disclosed here, and the demote rule and the loss budget bound the damage.

### 8.4 Owner sign-off

- Prior (mean 5%, sd 5%), the 100-game minimum, P(ROI > 0) >= 0.90 and the weekly size ramp are **proposals**. Replace any before signing.
- **Signed by the owner, 2026-10-10, by chat message ("I accept"), as drafted:** prior mean 5% / sd 5%, 100-game minimum, P(ROI > 0) >= 0.90,
  weekly size ramp 2x. The stricter option offered (3% prior, 150 games, 95%) was not chosen. The live ledger had not been read at signing.
- After signing, any edit is dated with its reason, and a result read after the edit is exploratory (see section 3).

## 9. Novig paper trading (pre-registered 2026-10-10)

A new venue with no history, so under section 3 it earns no live credit until it has its own rule. The rule, the simulator's settings and its limits are in
`docs/novig-paper-trading.md`, written before the first paper order and before any Novig result was read. Summary: simulated resting orders at our price on Novig player
props (3% edge after a placeholder 2% fee, $5 stake), filled only from the public tape (`touch` and `thru` kept apart), settled from the box score. First look at **100
filled orders under `thru`**: return above zero at z >= 2 clustered by game day, with Novig's real fee confirmed and the results recomputed. Nothing else on Novig
(takers, game markets, other stats) is credited. No real order exists or is authorised by this section.


## 8. Minutes GBM shadow (2026-10-11), fixed before the live ledger is read

What was run: a LightGBM minutes model (`nba/scripts/build_minutes_gbm.py`, `minutes_gbm.py`) tested on 2024-25 and 2025-26 against a
linear stand-in for the shipped features: 6.001 vs 6.311 RMSE and 6.030 vs 6.369, paired t above 20 on both. Those two seasons were
used; the 300-tree size was chosen from a five-size sweep scored on 2025-26, so treat that number as slightly optimistic.

Why the backtest gain is not the evidence: it used **oracle absences** (who actually sat) and only players who played, which is
the weakness section 6 found in the minutes v3 backtest (absolute error 5.00 not 4.65 once non-dressed candidates take minutes).
Live, the GBM sees report-status absences and as-of rosters, so expect a smaller gain than the table shows. Also, the
backtest's expected margin came from the game model while live uses the market spread.

Live ledger rule for the GBM shadow (logged next to v2 and v3 in `track.json` `minutes_days[*].gbm`, never priced):
- **Promote to a pricing candidate** only with at least 3,000 settled player-games over at least 20 game days, a lower
  average miss than v2 on the same players, a lower 8+ minute miss count, and a day-level paired t of the MAE difference of at
  least 3.
- Promotion to a pricing candidate is not promotion to pricing. It still needs its own pre-registered Kalshi-edge test, because
  minutes v3 and rates v3 were more accurate than v2 and did not move the edge.
- Same looks rule as section 3: monthly monitoring, decision only when the sample size is met, using the first time it is met.
- If this section is edited after the ledger has been read, record the date and reason here and the result is exploratory.

Added 2026-10-11 (before the ledger was read): with no price archive available, a market-free check was run
(`nba/docs/minutes-gbm-ladder.md`). It found the GBM improves rung log loss on points, rebounds and assists (+0.4% to +0.8%) and
not on 3PM. That is a reason to expect little from the GBM on the 3PM NO cell, recorded here so a later positive 3PM result is read
as surprising. It does not replace the live rule above.


## 10. Returning-player hold (2026-10-20), a guard, not a model change

Trigger: Haliburton (back from an Achilles tear, no games in 2025-26) was projected at 19.6 minutes for IND at NO, and the owner expects 30+ as the
starting PG. Decomposition from the live state: base 26.0 (his recent-minutes average, dragged by his last two games, 23 and 7 minutes), minus 1.8
(return from absence), minus 4.7 (the team rescale, everyone x0.81). His 2024-25 regular season was 33.6.

Check on 2022-26 hoopR box scores (`player_box_*.csv`), run once, no rule written first, so exploratory: players returning after missing a full
season (330+ days since their last game, 25+ prior games): 57 cases; the 13 with 26+ minutes a game before: those who started their first game back
averaged 30.5 minutes (2 players), those who came off the bench 18.0 (11 players). Across the 8 players with 28+ before, the first game averaged 21.9
and the first five 23.1, against a healthy mean of 32.7; both the healthy mean and the recent-minutes average missed the first game by about 11.5
minutes. Tiny samples; the direction (starter status decides) matches the starters-feed result in section 6.

Rule shipped (page `returningHold`, `pricing.returning_hold`, same rule): a player whose last game was 150+ days before his team's last game is held
(priced and shown, never a Bet / Lean, an edge, a pick'em leg, a shadow bet, a Novig paper order or a prop-sim record) until he plays a game, or on
the page until the user sets his minutes in the Lab or on Tonight. On the 2026-10-19 state it holds 11 players: Irving, Niang, Beekman, VanVleet,
Lyles, Simmons, Lillard, Haliburton, Kessler, Beal, Garcia. Not changed: the minutes model itself. **Open (option B):** a pre-registered test of
"returning player confirmed as a starter gets his healthy-baseline minutes", which needs more returning-starter games than the data holds.


## 11. Combo Check call record (fixed 2026-10-20, before any call has settled)

Every call Combo Check makes is logged by `scripts/combo_calls.py` (local: the prices are SmartStake's), run inside the 5-minute publish job.
- **Calls:** straight (alt bet at a sportsbook, priced -140 to +200, a point off main, edge 3%+), mates (teammate parlay from the two passed pairings, same
  side, one book, edge 3%+, top 6), cross (a book's two best alt legs from different games, edge 3%+, top 4). Edge = fair chance x decimal odds - 1; fair
  chance = median of OTHER venues quoting both sides of the SAME line (margin removed, 2+ venues); parlay chance = legs multiplied plus the measured lift.
- **Entry** = the first poll a call appears; its price then is the bet. Calls that stop being shown stay in the record. **Close** = the last price seen
  for the same legs at the same book before tip. **Grade** = flat 1 unit at the entry price from the ESPN box score; a player who did not play voids the call.
- **Not in the record:** exchange straights (Kalshi, Polymarket, Novig) shown on the page: their fees are not in the tape. The page also sees Pinnacle, Kalshi
  and Polymarket as fair-price sources, and the model's minutes and holds; the tracker uses the tape alone, recent minutes >= 15 and the returning-player hold.
  So the record is "what this rule set called", not a replay of one browser session.
- **Reading it:** monitoring only. No call type is called good or bad before **100 settled calls of that type** and a closing-line value that is positive
  (mean entry price against close, 2 SE). Edges are measured against other books' prices, not against outcomes, so a positive edge with a negative CLV
  means the other books moved toward this book, i.e. the edge was a stale line in the benchmark, not in this book.
- Tested on real box scores with constructed calls (won / lost / under / PRA / two-leg / did-not-play void) and on the live tape (38 calls on the first
  pass: 28 straight, 6 mates, 4 cross). No call has settled yet.

## 12. Bankroll Builder pick record (rules v3, 2026-10-24; v2 fixed 2026-10-22, before any live pick had settled)

**v3 (2026-10-24) = v2 + UNDERS ONLY, chosen after looking at six nights (in-sample).** Overs that pass every other rule are logged in the `over_watch` shadow (never counted). A `chalk_watch` shadow
tracks unders priced -300 or heavier (not bets). The record was rebuilt from the whole tape under v3 (`--backtest`, then `--adopt-v3`); the v2 record is kept as `bankroll_*_v2_final.json`. Audit, numbers and
limits: `nba/docs/bankroll-builder-backtest.md` (Audit, 2026-10-24). Everything below is v2 except where it says unders.

`scripts/bankroll_builder.py` (local: the prices are SmartStake's), run inside the 5-minute publish job after Combo Check. The page is NBA > Bankroll Builder.
**v1 was a 4% edge plus a model gate; it made 8 picks in two nights (-1.74u, n=7 settled) and was replaced before any live pick settled.** The price band alone is not
an edge: every sportsbook leg priced -110 to -220, bet at its best price at the last pre-tip snapshot, lost 7.3% (n=5,376 legs, 13 games); the -180 to -220 end was worst
(-12.1%). Legs priced at or better than the other books' fair price did better. v2 is built on that, and **was chosen after looking at those same two nights, so its
backtest is in-sample. Only picks logged live from now on are evidence.**
- **Pick:** one sportsbook leg, no parlays, main or alt line, priced **-110 to -220**. Exchanges are fair-price sources only (fees are not in the tape).
- **Market gate:** fair chance = median of **3+ other venues** quoting both sides of the same line, margin removed (books up to 16% overround, exchanges 8%); the price must be at
  or better than it: market edge = fair x decimal odds - 1 **>= 0%**.
- **Player gate:** recent minutes >= 20, not a preseason game, not Out / Doubtful / Questionable / Inactive. A roster or returning-player hold guards the *model's* minutes, which no
  longer select picks, so it is recorded on the pick (`held`), not blocking.
- **Caps:** one pick per player per game, at most 2 per team-game, 20 per slate (ET day); a game within 36 hours. First come, ranked by market edge within a poll.
- **Tier:** Core = market edge >= 4%; Standard = 0% to 4%.
- **Model:** its calibrated chance (nba/scripts/pricing.py, the page's `pv`) is recorded on every pick, and the record splits by whether it cleared the price by 2+ points. It is not a gate.
- **Entry / close / grade:** logged at the first poll it qualifies (entry price); close = the last price seen for the same leg at the same book before tip;
  graded flat **1 unit at the entry price** from the ESPN box score; a player who did not play voids it.
- **Bankroll:** $1,000 paper, 1 unit = $10 (as Vault Ledger). A quarter-Kelly line (cap 2% of the bankroll, on the market's fair chance, sequential by tip)
  is a **shadow** for comparison and never the headline.
- **Shadow log (never counted):** `model_only` = the model clears the price by 4+ points while the market says the price is worse than fair (edge < 0).
- **Reading it:** monitoring only. Nothing is called good or bad before **100 settled picks** and a closing-line value that is positive by 2 SE. Changing a threshold starts a new record.
- **One record (2026-10-22):** the replayed first nights are merged into the live record, each pick tagged `source: replay`; the page's Record counts live + replayed by default and has a
  **Live only** switch. Only live picks count as evidence: the rules were chosen after seeing those nights. Merge rule (`--merge-replay`, idempotent): take replayed picks first seen
  before the live tracker began (cutoff stored in the record); a replayed pick replaces a later live pick on the same player-game (first sighting wins, one pick per player per game).
  The live tracker then follows and settles any replayed pick still open, like a live pick. Merged on 2026-10-22: 42 replayed picks (32 settled); 3 later live picks and 27 later live
  shadow picks were replaced by the earlier replayed sightings.
- **Backtest** (`--backtest`): the stored tape replayed poll by poll through the same code, with each poll's board rebuilt from the recorder's snapshots
  (nba-data branch) and the model files as they stood in git at that moment. Limits: the prop model's fitted parameters are the ones on hand, last refit 2026-10-09, before any
  regular-season game; poll cadence is the tape's (5 to 30 minutes, with gaps). Replayed picks are labelled and never merged into the live record.

## 13. Bankroll Builder combos, shadow record (rules v1, fixed 2026-10-27, before any live combo had settled)

The Combo Check page is folded into Bankroll Builder. The old alt-line price tool is a collapsed section at the bottom of the page and `#combo` links open it. New: two-leg slips built ONLY from
Bankroll Builder picks, `scripts/bankroll_combos.py` (local: SmartStake prices), run in the 5-minute publish job after the picks are settled. **A shadow: never in the Bankroll Builder record, never a bet.**
- **Legs:** two open picks (not settled, game not tipped) at the SAME sportsbook, each leg's fair chance = the one logged on its pick. Price = the product of the two legs' prices at that book (legs not quoted there cannot be priced, so none are).
- **mates:** same game, same team, same side, and the pair is assists with 3-pointers or points with assists (the two passed pairings, `nba/docs/pickem-correlation-results.md`). Chance = legs multiplied plus the measured lift (`combo_calls.joint`).
- **cross:** two different games, chance = legs multiplied, no lift. Opponents in one game and teammate pairings with no measured lift are not combos.
- **Gate / caps:** edge = chance x decimal odds - 1 >= 0%. At most 6 mates and 6 cross per slate (ET day of the earlier tip), first come, ranked by edge within a pass.
- **Entry / close / grade:** logged at the first pass it qualifies; close = last price seen for both legs at that book before tip; graded flat 1 unit at entry from the picks' own results (a lost leg loses it, a void leg voids it).
- **Reading it:** monitoring only. Nothing is called good or bad before **100 settled combos** and CLV positive by 2 SE. Changing a rule starts a new record.
- **Backfill (`--backfill`):** rebuilt from the picks on file for games already played, same rules. Entry = product of the legs' own logged entry prices, close = product of their logged closes (the other leg's price at the later pick's moment was not stored, so nothing is invented). Tagged `source: replay`; the page splits live from replayed. In-sample: the picks themselves were chosen after seeing those nights. Refuses to run when live combos are on file unless `--force`.
- **Backfilled result (2026-10-27):** 50 combos, 49 settled, +3.59u, ROI +7.3% (z 0.33), CLV +12.2% (n 50). mates 8 settled, +4.74u (**n=8**); cross 41 settled, -1.15u. All improvements are small, in-sample and correlated within a night.


## 2026-11-16 Exchange depth against a side (shadow, `p_dep`)

- **Registered:** `docs/exchange-depth-prereg.md`. Novig prop strike with $500+ at the top of one side's book and 2x the other side's; the alert is the heavier side. Context only, no page, no gate.
- **Reading it:** first look at 100 graded alerts and not before 2026-12-07; mean CLV against Pinnacle's close above zero with t >= 2 (clustered by game), positive in both halves. No history exists to backfill: per-side depth was not stored before today.
- **READ 2026-12-23 (FAIL):** `3,268` CLV-graded alerts across 35 days (`2026-11-16..2026-12-22`): mean CLV **`-0.143` pts** (`day_t = -2.60`, `46.7%` positive); H1 `-0.171` pts (`t = -2.33`), H2 `-0.112` pts (`t = -1.31`). Negative in both halves; keep off UI.

## 2026-12-23 Forward-Test Closeout Batch

Full report in `docs/nba-forward-reads-2026-12-23.md` (zero live model/UI changes in that PR):
- **Minutes GBM shadow (§8):** **PASS** (`9,282` player-games, 61 days; `v2` MAE `4.761 -> 4.496`, `day_t = +6.33`, `miss8` `1,639 -> 1,431`; already superseded by GP/M6).
- **Novig paper trading (§9):** **FAIL** (`2,715` `thru` fills, 60 days; `-5.34%` ROI at 2% fee, **`-4.42%` ROI**, `z = -1.95` at 0% real maker fee).
- **Edge rules (`docs/nba-edge-rules-prereg.md`, `2026-11-19..12-09`, `n=54,065`):** **R1 FAIL** (`-3.0%` vs `-5.3%`), **R2 FAIL** (`-6.2%` vs `-4.9%`), **R3 INCONCLUSIVE** (`n=829`, `+5.9%`).
- **Signals & Prop Grades (`signals-grades-forward-read.md`, `2026-12-01..22`, `n=13,338`):** **INCONCLUSIVE** on `A+`/`A` (`n=371`, `+3.3` pts, `z=1.1`, `+8.7u`); `4+|0` **reported only** (`n=79 < 100`, `+5.3` pts, `+1.9u`).
- **Near-exact side pockets (`near-edge-forward-prereg.md`, Dec 1 read):** **FAIL (0 of 4 passed)**; drop all 4.
- **Favorite unders (`fav-unders.md`, `>= 2026-11-04`):** **NO-GO** (`107` team-games, `462` props, `+3.84% ± 8.81%`, `z=+0.85 < 2.0`, close EV **`-3.50%`**); removal from Summary pending separate PR.
- **Novig prop steam (`p_nov`, `steam-chaser-prereg.md`):** **FAIL** (`814` CLV-graded alerts, mean CLV **`-0.95` pts**, `37.0%` positive).

## 2026-12-26 NBA Game Picks V3 (Market-Anchored Ratings + Execution Fixes)

Full writeup: `nba/docs/game-picks-v3.md`.
- **Market-anchored rating updates (`K=0.07`, `MKT_W=0.50`):** Validated walk-forward across `1,694` regular-season games (2025–26 `n=1,236` MAE `11.057 -> 11.017`, `t=+1.70`; 2026–27 `n=458` MAE `11.204 -> 11.148`, `t=+1.81`; pooled **`t=+2.31`**, SU `68.0% -> 68.5%`, `5+` outliers `-46%` / `-22%`).
- **Execution fixes:** BetMGM Action Network main-line filtering (`snapshot._an_select_main`), NBA-calibrated juice-to-points constant (`NBA_JUICE_PTS=35.0` vs old `23.0`), zero-edge shopping, honest Spread gap tiers (`Tight <2`, `2–5`, `! 5+` Outlier caution), US + Novig venue toggle, and Pinnacle-EV Value ML slice.
- **Rebuilt 2026–27 comparison (`n=458`, V2 archived in `game_picks_v2_archive.json`):** US5 ATS `238-217 (-0.91u) -> 243-213 (+9.15u)`; US+Novig ATS `242-214 (+21.25u)`; Value ML (`Pin EV > -1.5%`, `n=54`) `34-20 (+5.34u)`.
- **Forward rule:** Cutover `LOCK_V2_FROM = 2026-12-26` (`n=0` live V3). All improved slices flagged for close monitoring until `100+` live forward picks settle.



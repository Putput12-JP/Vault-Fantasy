# Signals (5/5, 4/5) and prop grades (A+ to A-) on the new minutes model: scope

Written 2026-11-30 (Central). A scoping note; no test was run beyond the sensitivity check in section 2, and nothing here changes pricing.

## 1. What exists today
- The Signals agree totals (`build_prop_signals.py`, 5 counted checks: market, matchup, minutes, opp, form) and the Prop Grades (`build_prop_grades.py`, A+ to D from matchup, projection level, minutes and teammate-out) are **live records**, rebuilt each day from the lean recorder (`leans/<day>.json` on the nba-data branch: every prop at its last look before tip, with the model's mu, sd and p, the line, the no-vig market p and the result). First night 2026-10-22, through 2026-11-29, 29,632 graded props.
- They are **not backtests**. The matchup ranks need five games per team, so A+ and A grades only exist from about 2026-10-29, which is when GP minutes went live. The record is therefore almost entirely on GP minutes with the old stacker; the refit went live on 2026-11-30 and is not in it.
- Only two inputs depend on the minutes or the prop model: the **minutes** check and grade part (projected minutes against his last five games; GP, unchanged by the refit) and the **model side and level** (`p`, from the stacker, variance and calibration; changed by the refit). Matchup, opp, form, market and teammate-out do not depend on either.

## 2. Sensitivity check, run now: does the refit move these tiers?
The refit changes projections by about -1.0% on average with a spread of 0.8% (points -1.05%, rebounds -1.18%, assists -0.86%, 3pm -0.88%; 27,799 player-games, 2025-26 walk). I applied that observed spread to every live row's mu, recomputed p from the stored sd and line, then rebuilt Signals and Grades with the unchanged build scripts (8 random draws, averaged). It is an approximation (calibration slope taken as 1, change independent of the row), not a restatement.
- 32,519 rows perturbed; on average 5,824 (18%) change level and 1,530 (4.7%) flip side, almost all near 50%.

| Group (live record to 2026-11-29) | Now | With refit-sized shift |
|---|---|---|
| 5/5 agree, none against | 29 props, 75.9%, edge +12.3 pts, +3.7 u | 29, 75.9%, +12.3, +3.7 u |
| 4 agree, none against | 329, 62.3%, +4.3, +0.5 u | 328, 62.3%, +4.2, +0.8 u |
| 4 agree, 1 against | 140, 64.3%, +6.0, +6.3 u | 138, 64.5%, +6.2, +6.8 u |
| Strong tier | 1,167, 61.4%, +3.8, +10.5 u | 1,176, 61.0%, +3.4, +2.1 u |
| A+ | 303, 59.4%, +7.0, +16.5 u | 270, 60.7%, +8.1, +21.8 u |
| A | 619, 57.0%, +5.1, +30.3 u | 580, 58.2%, +6.1, +35.8 u |
| A- | 1,597, 55.7%, +3.6, +13.6 u | 1,546, 55.7%, +3.5, +10.2 u |
Read: the top tiers hold their win rate and edge; A+ and A lose about 10% of their members (props that drop a level) and the survivors do slightly better. Nothing in the record depends on the refit in a way that reverses it. The unchanged 5/5 row is mostly because those props are far from 50%.

## 3. Options for a real test, with what each needs and what it can show
**A. Forward read (cheap, recommended).** The recorder and builders keep running; the model-change date 2026-11-30 splits the record into before and after. Register a rule now (proposal: after 3 weeks and 3,000 graded props on or after 2026-12-01, report win rate minus market-expected for 4+/5-with-none-against and for A+ and A together, with a clustered standard error and the same tiers on the earlier record; no re-tuning of any cut). Cost: a script, no new data. Shows: whether the tiers still beat the market on the refit model.

**B. Historical backtest on 2025-26 closing lines (expensive, low power).**
- Buildable from local data: model side and level (walk with GP minutes and the refit stacker, ESPN pre-tip close main lines: 5,207 lines, `lean_rows_nba_gp.json`); market p (the lines' prices); matchup rank by position group as of each morning (box scores, positions); minutes (GP minutes against the last five box games); opp (FGA and 3PA trend); form (last ten games against tonight's line); teammate-out (the as-of injury report, better than the live rebuild).
- Not the same population as the live record: live rows include exchange and ladder prices (Kalshi, Polymarket, several books); the historical file has ESPN's books only, and its lines are mostly post-game except the 5,207 flagged pre-tip.
- **Power is the problem.** Using the live tier frequencies, 5,207 lines would hold about 5 props at 5/5, 60 at 4+/5 with none against, 55 A+, 110 A, 280 A-. The A group (about 440 props) has a standard error near 2.4 points, so a true +4.4 point edge would show at z about 1.8; the 5/5 and 4/5 groups cannot be judged at all. It can reject a large negative, not confirm a positive.
- Cost: roughly two days (position-group allowance by day, the five checks and four grade parts on historical data, validation against the live builders on the overlapping dates).

**C. Wider historical sample from opening lines (both seasons, about 100,000 main lines).** More power (about 1,000 props in the A group) but two known biases: opening lines predate the injury news the model uses (it looks better than it is, see `pick-grades.md`), and 2024-25 is the stacker's own fit season. Useful only as a direction check; not recommended as evidence.

## 4. Recommendation
Do A now (register the forward rule), keep B optional and scoped as a low-power sanity check, skip C. The sensitivity check says the refit should not reverse the live record; the forward read is the test that matters.

## 5. Decisions needed
1. Register the forward read (A)? Proposed rule above; windows and tiers are fixed in the PR that registers it.
2. Build B anyway as a sanity check (about two days)?

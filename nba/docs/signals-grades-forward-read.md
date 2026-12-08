# Signals and prop grades: the forward read on the new minutes and refit model. Registered before any window row was read

Written 2026-11-30 (Central), before `scripts/read_signals_forward.py` read a single settled prop from the window. Option A of [signals-grades-minutes-scope.md](signals-grades-minutes-scope.md). Descriptive; nothing here changes pricing, a record, a cut or a tier.
Why: the live A grades and agree tiers beat the market on the GP minutes model (A+/A/A- +4.4 pts on 2,519 props, z 3.2 to 2026-11-29), but that record is almost entirely before the refit (live from 2026-11-30), and the 2025-26 closing-line backtest on the new model was inconclusive ([signals-grades-backtest-2025-26.md](signals-grades-backtest-2025-26.md): A+/A/A- 580 props, -1.7 pts, z -0.7). This read is the test on the model as priced.

## Window and population (fixed now)
- **Window**: tip days (the leans day folders, Eastern) **from 2026-12-01 on**. 2026-11-30 is excluded (the refit went live that afternoon, so it is a mixed day).
- **Rows**: exactly the live builders' rows: the lean recorder's closing look (`clock = c`) for every settled prop with a model p and a market p, pushes dropped, as `build_prop_signals.py` and `build_prop_grades.py` count them. The same code is run unchanged on the window's days (`S.build()`, `G.build()`), with the repo's current `gamelogs.json` and `player_projections.json`.
- **When the read happens**: **once**, on or after **2026-12-22** and only when the window holds **3,000 or more** graded props. At the recent rate (about 780 graded props a day) the date is the binding limit. Before then only the count mode may be run (`--count`): it prints the number of graded props in each group and no win, loss, edge or unit.

## Groups and rule (fixed now)
Primary groups (the two that carry the verdict):
1. **A+ and A together** (grades from `build_prop_grades.py`, graded side as the grade points).
2. **4+ agree, none against**: the model's side with 4 or 5 of the 5 counted checks agreeing and none against (agree keys `4|0` and `5|0`).
For each: n, won, market-expected rate for the side, edge (won minus expected, in points), clustered z (by player-night), units on priced plays when the graded side is the model's side.
**Verdict per primary group**: **SUPPORTS** if edge > 0 and z >= 2; **CONTRADICTS** if edge < 0 and z <= -2; **INCONCLUSIVE** otherwise; a group with fewer than 100 props is **reported only** and never described as supported or contradicted.
Reported, not gated: A+, A, A- separately and together; 5/5 (`5|0`); 4 agree 1 against (`4|1`); the strong tier; B+/B; all graded props; first and second half of the window; the same groups on the record before the window (2026-10-22 to 2026-11-29) for comparison, with the sizes beside every number.
Expected sizes from the live tier frequencies over three weeks: about 650 in A+/A/A-, about 200 in 4+ agree none against, about 20 at 5/5.

## Not changed by the read
No cut, weight, tier, grade or signal is changed after the read; a CONTRADICTS or INCONCLUSIVE result is reported as it is and any change is its own registered decision. The read is not repeated on a different window to get a different verdict; a later window would be a new registration.

## Known limits, stated now
- 2026-12-01 onward is one stretch of the season (December), with its own rotations and schedule; a result describes that stretch.
- The records include exchange and ladder prices and the best price across books, so market-expected rates are not one book's closing price.
- The refit and the GP minutes cannot be separated in this window (both are live); the earlier record is on GP minutes with the old stacker, so the comparison with it is the closest thing to a before and after, not a controlled one.

## Addendum 2026-12-07 (before any window row is read): capped prop minutes
The prop minutes fix (docs/prop-minutes-fix.md, PR 653) changes the minutes behind every row from the merge. The loader `build_prop_signals.load_days()` now lays the restated rows (`data/prop_minutes_restated.json`) over the stored ones, so the window December 1 onward is read on ONE model (the capped minutes) instead of a mix of the old minutes before the merge and the new after. Rows from the first run after the merge are priced natively and have no entry. The read rule, groups, sizes and the December 22 date are unchanged. The restated file must be regenerated for the days between December 6 and the merge date at merge time (`replay_prop_minutes.py --stretch --export`), or those days are read on the old minutes. The earlier record this is compared with stays as stored (GP minutes), as before.

## Audit of the other Track Record cards (2026-12-07)
Near-exact props: restating every stored lean row on the capped minutes moves the share of projections within 1 of the actual by 0.1 point or less (3PM 55.5% to 55.6%, AST 41.4% to 41.5%, PTS 12.8% to 12.7%, REB 31.7% to 31.8%) and the mean miss by 0.002, so that card is left as stored. Props Sim, the confidence ladder, Biggest gap, Held by the roster guard and the bet cube are logged picks or shadow bets at the prices stored then; they are not rewritten (a restated pick list would need prices for sides that never had one).

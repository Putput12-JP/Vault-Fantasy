# Minutes GP2 phase 4c, live: the T-30 market line against GP. Registered before the outcome mode ran

Written 2026-11-30 (Central), before `scripts/test_minutes_market_gap.py` read a single box score. Results go to the bottom of this file and `data/minutes_market_gap.json`. Nothing here changes pricing.
Why: [phase 4](minutes-gp2-phase4.md) could not test the late market (the backtest file's current line is post-game for most rows; the opening-line version was unstable and thinly covered).
The live market-implied test in [minutes-autopsy-and-implied-results.md](minutes-autopsy-and-implied-results.md) passed against v2 minutes only (slope 0.41, t 8.1, 632 player-games) and was never repeated on GP.

## Logging: no change was needed
The live recorder already logs every pre-tip ESPN prop line change-only with its timestamp (`snapshots/<day>/espn.jsonl`, key `game|book|athlete|type|ord`, value `[line, price]`, meta carries the type name),
and GP minutes with their timestamp (`minutes.jsonl`, row slot 10). The line and the GP value as of 30 minutes before tip are therefore read at analysis time from the series; nothing new is logged.
Limits found in the coverage check (no outcomes read): 6,761 pool rows 2026-10-29 to 2026-11-29 have a GP value at T-30; 3,131 (46%) also have two or more of the pts, reb, ast main lines at T-30.
Coverage by GP band, rows with 2+ lines: 28+ min 1,742 of 1,797; 22-28 904 of 1,135; 15-22 465 of 1,391; 8-15 20 of 1,430; 0-8 none. The test therefore speaks to players above about 20 minutes only.

## Quantities (fixed now)
- **GP**: last non-null GP minutes at or before tip minus 30 minutes. **y** = actual minutes minus GP, players who played.
- **L_s**: median over books of the last `Total Points / Rebounds / Assists` line (ord 0) at or before tip minus 30 minutes; a stat counts only if the line is at least 4.5 (pts), 2.5 (reb), 1.5 (ast).
- **rate_s**: the player's season-to-date stat per minute from box scores strictly before the game (3+ games and 60+ minutes); stats with a zero rate are skipped.
- **implied** = mean over available stats of L_s / rate_s (need 2 or more); **gap** = implied minus GP, clipped to +-15.
This mixes minutes and per-minute rate (a pass means the market knows something about our minutes or our rates, not that it knows minutes), exactly as the earlier note says.

## Rule (fixed now). The market gap is registered as a shadow guard only if ALL hold on the dev window (tip days 2026-10-29 to 2026-11-29)
1. Slope of y on gap (through the origin) is positive with game-clustered t >= 3.
2. Out of time: b fit on tip days through 2026-11-12, then GP + b x gap scored on tip days after 2026-11-12: MAE gain over GP of at least 0.03 minutes with game-clustered paired t >= 3.
3. Bias of GP + b x gap no larger in absolute value than GP's, or within 0.3 minutes.
The dev window is read once. If it passes, the **confirm window** is tip days from 2026-12-01 on: b is frozen at the whole-dev-window value, and one read on or after 1,500 scored rows must show MAE gain >= 0.03 with t >= 3. Only a pass on both registers a guard; nothing is priced either way.
Anything else (rate-free versions, other stats, different lead times) is context and not run before the read.

## Known weaknesses, stated now
- The T-30 line contains news the model may already have (confirmed lineups feed GP at T-30), so a positive result can be "the market read the same lineup"; the second stage tells us whether GP2 removes it.
- Selection: only rotation players with posted lines; lines are from the books ESPN lists, not a sharp book.
- GP's own T-30 value is used, not the last pre-tip value the Minutes record scores, so numbers will differ from the record.

## Results, 2026-11-30 (Central): dev window read once
Script `scripts/test_minutes_market_gap.py`, numbers `data/minutes_market_gap.json`. **Not registered**: items 1 and 3 pass, item 2 (out-of-time gain) fails on t.

| | |
|---|---|
| Scored rows (players who played, 2+ lines at T-30, rate available) | 2,955 in 228 games |
| Slope of (actual minus GP) on gap | 0.289 per gap minute, game-clustered t 8.7 |
| Correlation of gap with the miss | 0.182; gap sd 3.3 minutes |
| Out of time: b fit on 1,382 rows through 11-12, scored on 1,573 rows after | b 0.284 |
| MAE, GP vs GP + b x gap | 4.0882 vs 4.0404, gain 0.0506, t 1.72 (needed t >= 3) |
| Bias, GP vs GP + b x gap | +0.206 vs -0.194 |

- **The market line tells us something GP does not.** A strong, clean slope (t 8.7) on GP, the same direction and similar size (0.29 against 0.41) as the earlier test on v2: when the line implies more minutes than GP, players play more than GP says. It is a real signal.
- **It is a small gain in minutes.** Using it as a correction takes MAE from 4.09 to 4.04 on the out-of-time half, a 0.05 gain that clears the size bar (0.03) but not the significance bar on 1,573 rows (t 1.72); it moves the bias from +0.21 to -0.19, so it overcorrects slightly in the second half.
- **The caveats stated before the run apply.** The T-30 line can carry the same lineup news GP already has (confirmed lineups at T-30); the signal mixes minutes and per-minute rate; only players above about 20 minutes are covered.
- **The confirm window does not open under the rule** (it opens only on a dev-window pass). Whether to read it anyway, from 2026-12-01 with b frozen at 0.289 and 1,500 rows, is the owner's call; the point estimate meets the size bar, so more rows could settle it.

## Confirm read registered by owner decision, 2026-11-30 (Central) (the rule's own gate did not open)
The dev window did not pass item 2, so under the rule above the confirm window stays closed. At the owner's instruction one confirm read is registered anyway, as an explicit choice rather than a pass. Frozen now, before any confirm-window row is scored:
- **b = 0.289** (the whole dev-window slope, 0.2887). No refit, no change to the quantities, the line floors, the clip at +-15 or the rate rule.
- **Window**: tip days (Central) from 2026-12-01 on, up to the read date. **One read, on or after 1,500 scored rows** (the dev window scored about 95 per day, so about 16 days: on or after 2026-12-17).
- **Rule**: MAE of GP + 0.289 x gap below GP's by at least 0.03 minutes with game-clustered paired t >= 3, and bias of the corrected value no larger than GP's in absolute value or within 0.3 minutes. A pass registers a **shadow guard** only (logged, never priced); anything else closes this line.
- **Context, not a gate**: the same gap against GP2 (the lineup shadow, logged from the first daily run after 2026-11-30) on rows that carry it, reported as slope and MAE, to show whether confirmed lineups absorb the signal.
- **How to run**: `git worktree add <dir> origin/nba-data` (it holds `snapshots/` and `results/`), then
  `python3 nba/scripts/test_minutes_market_gap.py --min-root <dir> --espn-root <dir> --since 2026-12-01 --until <last tip day> --b 0.289`
  which writes `data/minutes_market_gap_confirm.json` and reports `confirm_rule`. Do not run it before 1,500 rows exist; the coverage mode (`--coverage`) reads no outcomes and may be used to count rows.

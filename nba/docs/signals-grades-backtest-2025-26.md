# Signals (5/5, 4/5) and prop grades (A+ to A-) on 2025-26 closing lines: a backtest on the new minutes and refit model. Registered before any number was computed

Written 2026-11-30 (Central), before `scripts/build_signals_backtest.py` produced a result. Option B of [signals-grades-minutes-scope.md](signals-grades-minutes-scope.md). Descriptive and low power by construction; nothing here changes pricing or any record.

## Population and model
- ESPN **pre-tip closing main lines** for 2025-26 (the 5,207 lines of the lean backtest, `cur_is_pretip = 1`, prices inside the usual no-vig bounds, pushes dropped), joined to walk player-games. Eight markets: pts, reb, ast, 3pm, pra, pr, pa, ra.
- **Model p** (the live record's `p`, P(over), calibrated) = the refit prop model on GP minutes: the walk with `PROP_V2_PM_OVERRIDE` (GP minutes, out of sample), `data/prop_model_v2.json` (refit stacker, variance and calibration, fit on 2024-25), computed exactly as `build_prop_model_v2.py` main does (`p_over` then `apply_cal`). 2025-26 is the test season for the fit, so p is out of sample. **Market p** = the line's no-vig over probability. **Minutes** = the walk's GP minutes for the player.
- Context run, same code: B = v2 minutes with the pre-adoption v2 stacker, variance and calibration (what was live until 2026-10-29).

## Definitions: the live builders' own code, no re-tuning
`build_prop_signals.signals()`, `level()`, `tier_of()` and `build_prop_grades.points()`, `grade_of()` are imported and called unchanged; `Rec`, `units` too. Frozen cuts as in those files (level cuts 0.0345 / 0.0683 / 0.1223, rank 5+ games and 21st / 10th, minutes +-2, opp +-10%, form 70% / 30%, matchup points 26 / 21 / 10 / 5).
The only new code builds the point-in-time inputs the live builders read from `gamelogs.json`, from box scores: games before the prop's day (no playoffs, newest first, 100 per player, all seasons), position group by the player's last known box position, and allowed-per-game ranks by position group from current-season games before that day.
Differences from the live record, stated now: (1) lines and prices are ESPN's books only (live includes exchange and ladder prices); units are 1-unit results at ESPN's closing price on the model's side, only when the graded side is the model's side; (2) `move` is context only and is left out; (3) the grade's teammate-out part is run two ways: **live-style** (a roster teammate averaging 20+ minutes this season who has no game that night, the live rule, generous because it knows late scratches) and **report-based** (Out or Doubtful on the as-of injury report at 30 minutes before tip); the live-style one is the primary because it matches the live record.

## Validation before any outcome is read
On the 2026-27 season, rows from the live leans record are scored with the live `Logs` (from `gamelogs.json`) and with the new box-built logs; the matchup, minutes, opp and form checks must agree on every sampled row (target: 100%, any difference investigated and reported before the 2025-26 outcomes are looked at). This is the check that the new inputs are the live inputs.

## What is reported (fixed now)
For the primary run: the agree-total table (5|0, 4|0, 4|1, 4+|0 for none against), the strong tier, the grades A+, A, A-, A+/A/A- together, B+/B and all graded props; each as n, win rate, market-expected rate, edge in points, clustered z, units, first and second half of the season (split at the median date). The same table for B and for the live record to 2026-11-29, for comparison, with the sample sizes beside every number.
Expected sizes from the live tier frequencies: about 5 props at 5/5, 60 at 4+ with none against, 55 A+, 110 A, 280 A-, so only the A+/A/A- group (about 440, standard error near 2.4 points) can say anything.
**Read rule, fixed now (primary group A+/A/A- together and the 4+/5 group)**: the result **supports** a tier if its edge is positive with z >= 2; it is **inconclusive** if z is between -2 and 2; it **contradicts** if z <= -2 with a negative edge. Groups with fewer than 100 props are reported and never described as supported or contradicted. No cut, weight or tier is changed after the run, and the run is not repeated on different lines.

## Not tested here
Exchange and ladder prices (Kalshi, Polymarket); lines from other books; the live clock `f` versus `c` distinction (closing lines only); 2024-25 (opening lines only, and the stacker's fit season).

## Results, 2026-11-30 (Central)
Tables: [signals-grades-backtest-2025-26-results.md](signals-grades-backtest-2025-26-results.md); numbers `data/signals_backtest_{new,old,report,validation}.json`; code `scripts/build_signals_backtest.py`.

**Validation first (as registered).** On 12,526 live 2026-27 leans rows from the last 14 nights, the box-built logs and the live `Logs` agree on the minutes, opp and form checks in **100%** of rows and on the matchup check in 99.3% (87 differ). Two fixes were needed before that: the live gamelogs keep regular-season games only (preseason, play-in and playoffs are out) and only the current and previous season. The remaining matchup differences come from the live side (its position group is missing for some players and its allowed-per-game ranks use only currently rostered players).

**Population, found while building and recorded before any outcome was read.** The 5,207 closing lines are 2025-10-23 to 2026-06-13, and about 70% of them are **play-in and playoff** lines (the closing-line flag exists mostly from April). A regular-season versus playoff split was added as context for that reason.

**Primary read (new model, GP minutes and refit)**
| Group | n | Won | Market expected | Edge (z) | Verdict under the rule |
|---|---|---|---|---|---|
| A+/A/A- together | 580 | 51.0% | 52.8% | -1.7 pts (-0.7) | **INCONCLUSIVE** |
| 4+ agree, none against | 43 | 58.1% | 56.4% | +1.7 (0.2) | reported only (under 100) |
| 5/5 agree, none against | 3 | | | | reported only |
| A+ / A / A- | 71 / 152 / 357 | 53.5 / 51.3 / 50.4% | 55.9 / 53.7 / 51.8% | -2.4 / -2.4 / -1.3 | |
| Strong tier | 163 | 64.4% | 56.8% | +7.6 (1.9) | |
Old model on the same 5,207 lines (v2 minutes, pre-adoption fit): A+/A/A- 428 props, 55.6% against 52.4%, +3.2 pts (z 1.2). Report-based teammate-out version of the grade (new model): A+/A/A- 293 props, +0.5 pts (z 0.2).

**What this says, and does not say**
- **The backtest does not support the A grades on the new model; it does not reject them either.** 580 props cannot tell an edge of a few points from none (standard error about 2.4 points). 5/5 has 3 props and 4+/5 has 43, so nothing can be said about them from this data.
- **The A-group edge moved from +3.2 pts (old model) to -1.7 (new).** The two groups are not the same props (the new model's levels differ), but the model's own side tells the same story on identical lines: overall model-side win rate against the market-expected rate is +0.8 pts (z 1.0, 52.9%) for the new model and +2.3 pts (z 3.0, 54.2%) for the old one. This is the known GP effect documented in [minutes-gp-promotion.md](minutes-gp-promotion.md): the old v2 minutes ran about 2 minutes low on rotation players, which made unders on closing lines look better than they were. A tier that scored well on the old model partly scored well on that bias.
- **It disagrees with the live record**, where A+/A/A- is +4.4 pts (2,519 props, z 3.2) on GP minutes. The populations differ: the backtest is ESPN's books only and 70% playoff lines, the live record is regular season, with exchange and ladder prices and the best price across books. Neither is a clean test; the live record is the only one on the model as priced. The backtest is a caution, not a reversal.
- No cut, weight or tier was changed. The A+/A/A- grades and the agree tiers stay as they are; the forward read (see the scope note) is what settles them.

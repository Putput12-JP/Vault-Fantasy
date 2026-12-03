# NBA Assists A- over: a registered "untested rule". Frozen 2026-12-03 (Central)

Requested by Jacob on 2026-12-03 ("Yes, wire AST A- over"). It is the same kind of rule as nba-sig5, nba-aplus and nba-reb-a: a Play at the board's US book price, labelled "untested rule", never part of Top Reads, never capped by rule C's nightly cap.

## Definition (frozen)
An NBA assists prop is an `nba-ast-a` Play when all of these hold at the board's main line:
1. The prop grade (`build_prop_grades.py`) is **A-**.
2. The grade side and the Vault model side are both the **over**, and the play is the over.
3. **3 or 4** of the 5 counted signals agree with the model (any number against). At 5 of 5 the play is `nba-sig5`, which ranks first.
4. A live pregame price at the board's US book, one side per market, T-15 lock like every NBA rule play.

No nightly cap. No backfill: only plays first seen from 2026-12-03 carry the tag (rule convention).

## In-sample record when set (stored rows, `nba/data/prop_grade_plays.json`, Oct 22 to Dec 2 2026)
- 53 props, 42-11, +17.6u, ROI **+33.2%** (all priced).
- Since the Nov 8 signals freeze: 40 props, 32-8, +13.1u, +32.7%.
- The slice was picked on these rows after looking at many grade x stat x side x agree cells, so it is in-sample and selected. **Flagged for close monitoring, sample 53.** Expect it to shrink.
- Not wired: REB A- under and 3PM A- under (dry-run candidates only).

## Forward test
- Window: plays first seen 2026-12-03 on. Read at **100 settled plays or 2027-01-31, whichever is later**; before that, counts only.
- Verdict: SUPPORTS if ROI > 0 and the 95% interval on win rate excludes the market-implied rate; CONTRADICTS if ROI < 0 with the interval below it; otherwise INCONCLUSIVE. Under 100 settled plays it is reported only.
- Nothing is changed after the read except by a new registration. The record sits under the tag in the Plays record and the T-15 table.

## Polymarket bot
Weight 1u, same price rule as the other triggers (buy only while ask plus fee is at or under the logged price). Wired in the bot PR (`polymarket-bot`), dry run until live is switched on by the user.

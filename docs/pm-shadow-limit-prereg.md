# Polymarket shadow limit test: registered before any forward row exists

Written 2026-12-03 (Central). Requested by Jacob after the Polymarket price read. Shadow only: no order is placed, no rule, threshold, tier, record or bot setting changes, and nothing here feeds Top Reads, SM_GATE or an agree total.

## Why

Every Vault NBA prop record is graded at the sportsbook price the play was logged at. Jacob trades only on Polymarket. The read on 2026-12-03 (150 settled Rule C plays, 83-67, +7.9% at the logged price):
- 101 of them had a real Polymarket ask at the lock (36 more showed only a 0.99 placeholder, 13 had no quote or no market). Bought at that ask with the modelled fee they went 57-44 at about -4.8% (fee 0.033 x p x (1-p)) and about -6.2% (fee 0.0695 x p x (1-p)). The same 101 plays at the logged price: +11.7%.
- Polymarket's ask averaged about 9 cents worse than the logged price. The bot's price rule (ask plus fee at or under the logged price) passed 1 of 101.
- Slices were small (most under 30 plays) and about ten cuts were looked at, so none of them is a finding.
- Caveats on that read: the recorder reads Polymarket's global feed, not the Polymarket US API the bot trades; it has best bid and ask only, no depth; "Yes = Over" was assumed, not independently confirmed; almost all rows are on the old T-60 lock, not the T-15 lock.

The bot buys at the ask and only if it is cheap enough, so it almost never buys. The open question is different: if an order **rests at the logged price** instead of crossing the spread, does it fill, and are the fills worth having (or only the plays that lose)? This test measures that without risking money.

## Hypotheses (fixed now)

- **H1.** Plays whose resting order would have filled return more than 0% per unit staked at the limit price plus fee.
- **H2 (adverse selection check).** The win rate of filled plays is not lower than the win rate of unfilled plays from the same group by more than the noise band (two-sided, reported as a difference with a 95% interval).

## Population (fixed now)

Plays first seen from the date the logger ships (the window start, set by the merge commit, written into this doc then; no backfill, no rebuilding history).

- **Primary group (carries the verdict):** official-set NBA prop Plays, that is Rule C plays (untagged, the set the Plays page counts, `capOut` excluded) that are **overs on pts, ast or 3pm**, plus all **`nba-reb-a`** plays.
- **Reported, not gated:** all other Rule C plays (unders and the rest), `nba-ast-a`, `nba-sig5`, each shown separately with its own n.
- Not tradable on Polymarket and left out with a count: combo stats (pa, ra, pra), whole-number lines, plays with no matching market.

Why this group: in the 2026-12-03 read the gap between the Polymarket ask and the logged price was smallest there (about 3 cents on average). That choice was made after seeing those rows, so treat it as a hypothesis, not a result; it is the reason the test is forward-only.

## The shadow order (fixed now)

For each play at its lock (T-15 min before that game's tip for plays first seen from 2026-12-01 7:20 AM CT, T-60 otherwise; the logger uses the same lock the ledger does):
- **Limit price q** = the logged price p minus the modelled per-contract fee at p (fee = 0.033 x p x (1-p)), rounded down to the whole cent. The all-in cost of a fill is therefore at or under the logged price.
- **Contract:** over L.5 is Yes on (L+1)+; under L.5 is No on (L+1)+. Whole-number lines are skipped.
- **Resting window:** from the lock to tip.
- **Fill rule:** the order counts as filled the first time a recorded reading shows the side's ask at or below q (Yes ask for Yes; 1 minus the Yes bid for No). Stricter variant, also reported: the ask strictly below q.
- **Stake:** flat 1 contract-unit at q plus fee, win pays 1 - q - fee, loss costs q + fee. Unfilled plays are never counted as a bet and are tracked separately.
- **Fee sensitivity:** every ROI is also shown with 0.0695 x p x (1-p). The fee coefficient in the bot (0.11 with the 70% rebate, 0.033 effective) is unconfirmed until real fills exist.

## Logged per play

Play id, rule, stat, side, line, p and q, lock time, quote times and the best ask in the window, fill time (if any), fill under the strict variant, the result when settled, and the quote source (global feed vs the US API, if the bot's dry-run rows can supply it). The log is in this repo's data area, not published to the public page.

## Read and verdict (fixed now)

- **When:** once, on the later of **60 filled primary-group plays** and **2027-02-01**. Before then only counts (plays, fills, fill rate) may be looked at; no win, loss or ROI.
- **SUPPORTS** if, for the primary group, ROI at limit price plus fee (0.033 coefficient) is above 0% and the 95% interval on the filled plays' win rate excludes the limit price's implied rate (q plus fee).
- **CONTRADICTS** if ROI is below 0% and that interval's upper bound is under the implied rate.
- **INCONCLUSIVE** otherwise. A group with fewer than 30 filled plays is reported only.
- A fill rate under 20% is reported as "does not fill" regardless of ROI: the strategy cannot be run at size.
- A positive ROI under the 0.0695 coefficient is a separate line, not a condition.

## Not changed by the read

No rule, weight, price rule, limit or bot setting changes after the read. A SUPPORTS result is a reason to register a small live test, not to turn it on. A contradiction or inconclusive result is reported as it is. The window is not re-cut to get a different answer; a later window is a new registration.

## Known limits, stated now

- Fills are upper-bound: a reading showing the ask at or below q does not mean our order would have been first in the queue, and the recorder keeps change-only snapshots of the best price, not depth or trades. Real fill rates will be lower.
- The recorder reads Polymarket's global feed. If the Polymarket US API differs, the bot's dry-run rows (once running daily) are the cross-check.
- Samples will be small: 33 Rule C overs settled in about a month, and not all in pts, ast or 3pm. Expect the read date to bind, not the 60 fills.
- Rules and slices were chosen after looking at 2026-12-03 data; the forward window is the only test.
- The logger is a separate change. This document is registered first, and the window starts when that logger merges.

## Running the logger

The logger is `scripts/pm_shadow_limit.py` (stdlib only) with a node helper, `scripts/pm_shadow_limit_plays.mjs`, that builds the official-set NBA props exactly as the Plays page does. Nothing runs on a schedule; run it by hand when you want counts.

```
node scripts/pm_shadow_limit_plays.mjs <dir with v2_plays.json and v2_passed.json> /tmp/official.json
python3 scripts/pm_shadow_limit.py --plays-json /tmp/official.json --snapshots <nba-data snapshots dir>
```

- `--snapshots` is a folder of per-day folders, each with `meta.jsonl` and `polymarket.jsonl` (the nba-data branch layout). `--ledger <dir>` can replace `--plays-json` and runs the helper itself.
- The output is `data/pm_shadow_limit.json` (override with `--out`). It is a data-branch style file in this repo's data area, not under any Pages path, and it is recomputed in full on every run. Rows have no win, loss or ROI.
- `WINDOW_START` in the script is a far-future placeholder (2100-01-01 UTC) so a run logs nothing. At merge, set it to the merge commit's epoch and write that instant, in Central, into this document. `--window-start` overrides it for dry runs only.
- `--read` is refused until 2027-02-01 (Central) has arrived AND 60 primary-group plays have filled; it then adds results, ROI (fee 0.033 and 0.0695, normal and strict fill), filled vs unfilled win rates and the mechanical verdict.
- Fill details fixed by the logger: the quote standing at the lock counts as a reading at the lock; a fill is priced at q; the verdict compares the Wilson 95% interval of the filled win rate with the average q plus fee.

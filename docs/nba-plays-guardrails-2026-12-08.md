# NBA Sharp Plays guardrails (2026-12-08)

Request: NBA Plays lost ROI and units. Find where, and add guardrails. Sharp money stays context only (CLAUDE.md); these are gates on the existing prop Plays, not a signal.

Data: `v2_plays.json` on `origin/sharp-data`, 402 settled NBA prop Plays (Oct 19 to Dec 8), flat 1u at the stored price, voids left out.
Every number below is in-sample and was picked after seeing it. Flagged for close monitoring.

## Where it decayed

| Slice | Record | ROI | n |
|---|---|---|---|
| All NBA prop Plays | 212-190, -7.2u | -1.8% | 402 |
| Rule C (no rule tag) | 137-123 | -1.3% | 260 |
| Rule C unders on 3PM / Reb / Pts | 90-95, -20.6u | -11.1% | 185 |
| Rule C overs | 28-17 | +27.9% | 45 |
| Rule C Ast unders | 19-11 | +15.3% | 30 |
| `nba-aplus` (A+ combos), forward since Nov 25 | 46-48, -7.8u | -8.3% | 94 |
| `nba-reb-a` | 20-10 | +26.3% | 30 |

By week the plays were +11% to +15% in the first weeks, then -21% (Nov 16), +14.5% (Nov 23), -19.5% (Nov 30), -30% (Dec 7, n=19).
CLV stayed positive every week (+1 to +5 pts), so the price edge did not vanish. The losses sit in two named slices, not in the whole book.

## Guardrails shipped

1. **Rule C holds unders on 3PM, Rebounds and Points** (`GATES.NBA_UNDER_HOLD`, reason code `under`). Assists unders and every over still play.
2. **`nba-aplus` is retired from new plays.** Its stored rows are re-scored out of the Play record (`retired`) and stay in the ledger. When the rule was set its stats were
   PRA 21-11, RA 16-5, PA 21-9 (58-25); forward it is 46-48.

Both read the stored first-sight fields, so the historical record is re-scored the same way as live (CLAUDE.md: fix the history, not only new rows). No row is edited or deleted.

## Old number, new number (official NBA prop Play record, same ledger)

| | Record | Units | ROI | n |
|---|---|---|---|---|
| Before | 138-131 | -6.8u | -2.5% | 269 |
| After | 58-40 | +13.6u | +13.8% | 98 |
| Moved to Passed | 80-91 | -20.4u | -11.9% | 171 |

Plays a night fall from about 4 to about 2. Last two weeks after: Nov 30 week 19-13 (+2.9%), Dec 7 week 4-3 (+7.1%).

## What this cannot promise

- Both rules were found on the same rows they are scored on. A time split (pick on the first 60%, grade on the last 40%) kept +8.4% (30-23) in the last 40% against
  -9.3% for the unguarded book, but the unders rule alone still lost 8.8% (65-70) in that window; the retired `nba-aplus` rows explain the rest. This is a smaller leak, not a fix.
- Permutation test on the kept set: p about 0.001, but roughly 30 slices were looked at, so treat it as p near 0.03.
- 98 plays has a 90% ROI interval of roughly +6% to +34% when resampled. A real edge of 3% to 5% needs thousands of plays to confirm.
- The `nba-aplus` call rests on 94 forward plays (under 1 standard error). It is the weaker of the two. Kept in Passed so the forward record keeps accruing.
- **Not shipped, tested and rejected:** a circuit breaker that skips plays after a bad trailing 25 or 40 (0.3% ROI kept, skipped plays still lost only -6%, no help);
  price bands (`.50` to `.58` dropped: -0.6%, p 0.37); dropping 3PM entirely (+0.4%, p 0.25); hours-to-tip cut (p 0.11); worst-edge floor of 4% (p 0.14).

## Read

The forward record from Dec 8 is the test. Suggested read: Jan 8 or 200 guarded plays, whichever is later. If the guarded book is not above the unguarded shadow
(the held rows keep logging in Passed), revert.

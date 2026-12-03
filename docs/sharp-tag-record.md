# Sharp tag record

The "Sharp: <side>" tag on the Sharp Money Board was computed live in the browser and never stored, so there was no record of how it did.
This adds one. Context only: it is a record of a tag, not a bet signal, and it never feeds Top Reads, SM_GATE or an agree total (CLAUDE.md).

## The tag

Two signals agree on one side and nothing points the other way (`readGame` in `sharp-money/index.html`, mirrored in `cardSignals` in `scripts/fetch-sharp-money.mjs`):

- **line**: Pinnacle moved toward the side since the open. Spread 0.5 pt, total 1 pt, moneyline 3 points of no-vig chance.
- **money**: the side has 10 or more points more of the money than of the tickets, on 50% or fewer of the tickets.

Sharp-wallet money and a book still behind Pinnacle are not part of the tag.

## What is recorded

`scripts/build_sharp_tag_record.py` runs after every poll (`update-sharp-money.yml`, step "Sharp tag record") and reads `data.json` and `state.json`.

- One row per game and market, the tag **as shown at the last read before kickoff**. While the game is upcoming the row is rewritten each run; a tag that goes away deletes its row (counted as `dropped`). At kickoff the row freezes.
- Graded from the final score in `state.json`, on Pinnacle's number at that last read. Spread, total and moneyline; win, loss, push.
- Price is stored only when a US book on `data/topreads_rules.json` `us_books` has the tagged side at the same number. Units are reported on priced rows only; unpriced rows count for win-loss.
- Files on `sharp-data`: `sharp_tag_ledger.json` (append-only, one copy, loaded back before each run) and `sharp_tag_record.json` (what the page reads).
- Refresh cadence is 10 minutes in busy windows and 30 otherwise, so the "last read" can be up to 30 minutes before kickoff.

## What cannot be rebuilt

The inputs (open line, ticket and money splits) are only kept for games still on the board, so past tags cannot be recomputed. The record starts empty on the day it ships.
The `legacy` block is a rough rebuild from the Top Reads pick ledger (first line and money signal per game, side and market, since Sep 29): 113 reads, 42-67-2 over 111 graded.
It includes reads that later conflicted (48 of them) and has no CBB, so it is not what the Board showed and is never added to the forward record.

## Test

`python3 scripts/build_sharp_tag_record.py --selftest`

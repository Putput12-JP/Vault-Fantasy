# Sharps V2: Polymarket ask (A) and the splits backfill (B), evidence note

Written 2026-11-24, before any code, from `origin/main` 73ce2ee698f and `origin/pm-holders-data` f9fb7db8759. Both items were deferred in
`docs/sharps-v2-plays-spec.md` (D-P1 and D-P4). Sharp money is context only (CLAUDE.md): neither item is a bet signal, a tier input, a grade or
a size. Times are Central. Nothing here edits a registered pre-registration or rewrites a frozen card.

**Verdicts**

| Item | Verdict |
|---|---|
| A. Polymarket ask (`v2.pm_ask`) | **Build, forward only.** The scan already fetches the one Gamma response that carries the best bid and best ask. No new request. No past play can be filled in. |
| B. Splits backfill | **Dropped (see the addendum of 2026-11-30).** Written as "build, partial" on 2026-11-24 (84 of 211 recoverable, shrinking daily); by 2026-11-30 it recovers 0 plays. |

---

## A. The Polymarket ask

### What exists today

- The holders scan (`scripts/scan_pm_holders.py`, workflow `pm-holders.yml`) calls Gamma `GET /markets/keyset?condition_ids=...` (`price_rows`) for
  every market it is about to read. It keeps only `outcomePrices` (the displayed price, a mid or a last trade) and `gameStartTime`, and logs a
  `{"k":"p","c","t","px"}` row when the price changes, plus a confirming row on the freeze read (gst - 20 to gst - 15 minutes).
- The keyframe (`frozen/<date>/<slug>@<gst>.json`, written once at the cut) carries `mk[cid].px` and `px_t`, the last price row at or before the cut.
  The card builder copies them into `sf.all.price` and `price_t` (and `v2.pm`, `kind: "displayed"`).
- No order book is fetched anywhere in the scan. No CLOB call is made. No ask or bid is stored in any keyframe, card, log row or record.

### What the ask is, and where it is already in the response

The ask is the price to BUY the side right now: the lowest resting sell order. The displayed price is not that (a mid when the spread is 10c or
less, otherwise the last trade). Measured on 2026-11-24 at about 7:25 PM CT on live NBA, NFL, CFB and CBB game markets: the same Gamma markets
response the scan already makes carries `bestBid`, `bestAsk`, `spread`, `lastTradePrice` and `updatedAt` as plain numbers on every market, with no
extra request.

- `bestBid` and `bestAsk` describe the book of the FIRST outcome's token (`clobTokenIds[0]`). Checked against the CLOB `/book` of both tokens of a
  Mavericks at Nuggets moneyline: token 0 bid 0.27, ask 0.28 (Gamma: 0.27, 0.28); token 1 bid 0.72, ask 0.73. So for the second outcome the ask is
  `1 - bestBid` (the books mirror: 1 - 0.27 = 0.73). This is the same arithmetic the Kalshi and Novig lines already use ("1 minus the bid when the
  side is away").
- Agreement with the live book: 100 game markets (NBA, NFL, CFB, CBB; moneyline, spread, total), Gamma against the CLOB top of book for token 0:
  **88 of 100 identical on both bid and ask.** Of the 12 that differ, 5 are thin college books where Gamma shows an ask of 98c or 100c and the CLOB
  has no resting ask at all, and 7 differ by 1c to 2c (the Gamma row is older than the book: `updatedAt` was 55 s to 1,137 s old on those). On a
  normal row Gamma lags the book by 20 to 150 seconds. So the ask is "Polymarket's best ask as Gamma reported it at the read", not a quote you can lift.
- A `bestAsk` of exactly 1 is Gamma's own "nothing to buy" placeholder: there is no purchasable price at 100c. It is stored as no ask, with the
  reason, never as 100c.

### Can it be captured without a new heavy fetch?

Yes. `price_rows` already holds each market object. Adding `bestBid` and `bestAsk` to the logged `p` row costs two numbers per logged row, no new
request, and no change to when a row is logged (so `px_t`, the price time on every card, cannot move). The keyframe takes the ask from the same
last row it takes `px` from, so the ask and the price it sits beside are one read.

### How it joins a shown play

`sf.all.cid` (the condition id) and `sf.all.side` give the market and the outcome name; `kf.mk[cid].outs` gives the outcome index. Outcome 0: ask
= `bestAsk`. Outcome 1: ask = `1 - bestBid`. The same join `price_src()` already uses.

### History

**None.** No ask, bid or book was stored at any cut for any past play. (A) is forward only. No past play is back-filled, and no ask is inferred from
the first-seen price, the last price, the displayed price, Kalshi or Novig. A card built before the capture has no `pm_ask` value and a
`pm_ask_why` of `not_logged`. The keyframes already written are never rewritten.

### How it is used

Display only, as a fact line: "Polymarket ask 44c, read 11:50 AM CT (7 min old)". Context only: never a tier, a grade, the Move grade, a size, an
edge or a gap against fair, and not in the share image. Age rule (the same one the Novig line follows): the "N min old" wording only while the
read is 30 minutes old or less and the play is not frozen; otherwise the plain value with its date. It is never offered as an executable price.

### Decision

Build, forward only: `v2.pm_ask` = `{px, t, since_min}` or null with `pm_ask_why`, frozen with the card at or before the cut, plus one fact row in
the card's Price section.

---

## B. The splits backfill

### Where the splits history is stored

- Live: sharp-data `data.json` `games[].splits` (current) and `games[].splitHist` (rows `{ts, ml, sp, tot}`, home or over side only, written when the
  value changes). It is the same list as `state.json` `games[key].split`. `scripts/fetch-sharp-money.mjs` caps it at 201 rows (`splice(1, ...)`); the
  longest game today has 95.
- `state.json` on the force-pushed `sharp-data` branch (79 MB) keeps a game until 7 days after its start (`G.meta.start < t - 7 * DAY` is deleted).
  Earliest game in it now: Nov 17, 7:30 PM CT. `data.json` holds only the current window (earliest Nov 24, 2:30 PM CT).
- `plays_v2.splits_at()` is the one reader: the last `splitHist` row with `ts` at or before the cut, the other side 100 minus it, marked `comp`.
- No other store holds per game history. `data/cbb_split_move.json` holds one frozen row per CBB game 30 to 90 minutes before tip: it is the
  registered CBB split-move test's own file (`docs/cbb-split-move-prereg.md`), is not the cut, and is not read or edited here.

### Frozen shown plays without a `splits` block, today

Shown plays = frozen cards, variant `all`, `sf` side set and ladder units above 0 (the graded `sf` rows). All are November 2026 games.

| Sport | Shown plays | With `splits` on the card | Without | Card built before the V2 block existed | V2 card, no split at the cut |
|---|---|---|---|---|---|
| NBA | 72 | 14 | 58 | 58 | 0 |
| NFL | 33 | 0 | 33 | 33 | 0 |
| CFB | 64 | 3 | 61 | 61 | 0 |
| CBB | 78 | 19 | 59 | 57 | 2 |
| All | 247 | 36 | 211 | 209 | 2 |

**Why they lack it.** 209 of the 211 were frozen before `markets[g].splits` shipped. It is not a missing feed and not a failed join on those cards:
the field did not exist. The other 2 are CBB cards built with the block where the feed had no usable row at the cut.

### What is recoverable, point in time

The test: the card's `vault.key` joins `state.json` `games[key]`; the last `split` row with `ts` at or before the card's cut is read through the
same `splits_at()` the builder uses (the card's own side names, mapped by the builder's `side_norms`). Nothing after the cut is read.

| Sport | Without | Recoverable | Game already pruned from `state.json` | No Vault key on the card | Row at the cut has no split for the group |
|---|---|---|---|---|---|
| NBA | 58 | 29 | 28 | 1 | 0 |
| NFL | 33 | 15 | 18 | 0 | 0 |
| CFB | 61 | 18 | 32 | 11 | 0 |
| CBB | 59 | 22 | 31 | 5 | 1 |
| All | 211 | **84** | 109 | 17 | 1 |

By the stored history alone, coverage goes from 36 of 247 (14.6%) to 120 of 247 (48.6%). The other 127 are unrecoverable and stay forward-only:
109 had their game pruned (7 day horizon: `state.json` loses about a day of games every day), 17 have no Vault key (Vault did not carry the game;
a name-and-time join would be a guess and is not made), 1 has no split at the cut. The recoverable count falls every day until the backfill has
run once, which is why this cannot wait.

### Frozen cards are never rewritten

A frozen card is permanent and append-only on `pm-holders-data`. The backfill goes in a new side file, never into the card:

`pm_cards/<sport>/splits_backfill/<YYYY-MM>.jsonl` (month = Central date of game start, like `v2_tier`). Append-only, one row per graded `sf` play key
(`<card path>|<group>|all|sf`, the key every other record uses). A row stores the source row time `t`, both sides' bets % and money % (the logged
side as stored, the other side `100 - it` with `comp: true`), the source file, the time of the backfill and the reason. A play whose answer is
final and negative (no row at the cut, the group has no split in that row, a side that does not map, a refused guard) gets a row with `none: true`
and the reason and no percentages, so no later run reads the 79 MB file again for it. A game missing from the source is never written as a negative:
it is simply not a row. Readers merge: the card's own `splits` first, always; the side file only when the card has none.

### Guards (refused, not guessed)

A history at the 201 row cap whose chosen row is its first row (the row nearest the cut may have been spliced out), and a game whose `meta.start`
differs from the card's Vault start by more than an hour.

### Decision

Build: `scripts/sharps_v2/splits_backfill.py`, a fail-soft step in `pm-cards.yml` (the workflow that already has `pmdata` and the `sharp-data`
snapshot checked out, and that pushes `pm_cards/` through `commit_push`), a Python and a JS merge reader, and the coverage report above, which the
script recomputes.

---

## Addendum, 2026-11-30: B was evaluated and is moot; A goes ahead

The original B analysis above is kept for the record. The backfill script was written and tested on 2026-11-24 (it recovered 84 of the 211 plays then,
and reproduced the builder's own stored `splits` on 36 of 36 cards that had one). It was not run against the data branch and was never shipped. The
note warned that the 7 day `state.json` horizon would close the window, and it did. The same script, dry-run on 2026-11-30 against `pm-holders-data`
and the `sharp-data` `state.json` at origin:

| 2026-11-30 | Shown frozen plays (variant all, `sf`) |
|---|---|
| Total | 359 |
| `splits` on the card | 139 |
| Recoverable from stored history at or before the cut | **0** |
| Game already past the `state.json` window | 172 |
| No Vault key on the card | 26 |
| Pending (inside the window, nothing to read) | 22 |

Every play frozen before the splits block shipped is now past the 7 day horizon, so there is nothing left to backfill and no side file, script,
workflow step or reader for it is shipped. Coverage on new plays comes from the card's own `splits` block, written at the cut (forward). Plays frozen
before it have no split and stay that way; nothing is inferred for them.

Part A (the Polymarket ask) is unaffected and ships as described above, forward only.

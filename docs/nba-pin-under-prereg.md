# NBA Pinnacle Total-Under Moves: forward shadow test (registration)

**Status: Registered (2026-12-11).** Approved by the user on 2026-12-11 following the Sharp Money Board audit. The commit landing this file is the registration: nothing below may be tuned after the first counted game is graded. Any threshold change requires a new dated registration.

This is a **shadow / context-only measurement**. It does not alter V2 Play/Watch/Passed gates, Top Reads, sizes, or agree totals.

## Why this exists

In the Dec 11, 2026 Board audit (`sharp-data/data.json` `picks`, with zero hindsight `conflict` filter):
- NBA 1-signal `line` Total **Unders** (`n=152`): `94-58 (61.8%), +30.6u (+20.1% ROI at Pinnacle prices; +18.1% at -110), +0.51% CLV, z = +2.95, H1 +20.1%, H2 +20.1%`.
- Because `data.json` `picks` logs Pinnacle's price (`-104` to `-108`), it does not prove profitability at live takeable US sportsbook prices (`-110` to `-115`). This shadow logger tests the signal strictly forward-only at live US book quotes with zero hindsight filtering.

## Fixed rule

Logged by `scripts/nba_pin_under_shadow.py log --data sharp-out/data.json` on each scheduled `update-sharp-money.yml` run.

- **Sport & market:** NBA game totals (`sport == "nba"`, `tot`), pregame (`0 < start - now <= 48h`, `status in (None, "scheduled", "pre")`).
- **Opening total (`open_line`):** Earliest recorded Pinnacle total in `g["pinHist"]` (entry index `4`), falling back to `g["open"]["tot"]["line"]` only if `pinHist` has no total.
- **Primary cell (`under`):**
  1. Pinnacle's live total (`g["pin"]["tot"]["line"]`) has dropped by **1.5 points or more** from `open_line` (`open_line - pin_line >= 1.5`).
  2. At least one bettable US book in `g["soft"]` (`DraftKings`, `FanDuel`, `BetMGM`, `BetRivers`, `bet365`, `Caesars`, `ESPN BET`, `Fanatics`, `Hard Rock`; never Pinnacle) hangs a total line `>= pin_line` at **-115 or better** (`implied_prob(under_px) <= 115 / 215`).
  3. Pick the single best qualifying US book quote: highest total line first, then best Under payout.
  4. **Freeze once at first sight.** A frozen row is never edited or deleted if the line later reverses (zero hindsight `conflict` filtering).
- **Control cell (`over_control`):**
  - Exact mirror on upward moves: `pin_line - open_line >= 1.5`, best bettable US book hanging `line <= pin_line` with `over_px` at **-115 or better**, frozen once at first sight.
- **Price misses (`no_us_price`):** Games where the `>= 1.5` move fires pregame without a qualifying US book quote at `-115` or better are tracked in `missed_price` so fill-rate friction is reported honestly.

## Settlement, CLV, and buckets

- **Final score:** From `data.json` `final` or `data/exchange_edge_results.json`.
- **Units:** Flat `1.0u` at the frozen US book line and American odds (`W`: profit at `px`, `L`: `-1.0`, `P`: `0.0`).
- **Line CLV (points):** `frozen_us_line - pin_close_line` for `under` (`pin_close_line - frozen_us_line` for `over_control`), where `pin_close_line` is Pinnacle's last total at or before tip in `data/book_tape/nba/`. Positive means the follower got a better number than the close.
- **Pre-registered diagnostics (report-only):** Move size buckets (`1.5-2.0` vs `>= 2.5` pts), `H1` vs `H2` chronological split, and `z`-score vs frozen US book implied break-even probability.
- **Bootstrap:** 95% percentile CI, 10,000 resamples, seed `20261211`.

## Which games count

Rows frozen at or after **2026-12-11 20:00 UTC** (`REGISTERED_FROM = 1797019200`).

## Pass rule

Evaluate once at **100 graded `under` games** or the end of the 2026-27 NBA regular season, whichever is first. Promotion to a candidate Play rule requires a separate PR and all three of:
1. `under` ROI > 0 with 95% bootstrap CI lower bound > 0 at real US sportsbook prices,
2. `z >= 1.64` against the frozen US sportsbook implied break-even win rate, and
3. Non-negative mean line CLV (`>= 0.0` pts) and positive ROI margin over `over_control`.

# Novig price against our fair, and the buffer (2026-12-22)

The owner asked for a buffer so plays are still bought when Novig sits a little over our fair price.

## Data

Every prop that qualified under M6 Edge or 7 Presets at the T-15 lock, Oct 30 to Dec 21, 2026, with the last Novig ask stored by then. Cost = ask + 0.03 x ask x (1 - ask).
Fair = the repo's 0.75 market / 0.25 model blend. Picks follow the bot: games in tip order, then closest to fair first, 10 a night, 2 a game, 1 per player. ROI is per dollar at equal stakes, and
ranges are 95%, resampling whole nights. Rows on Nov 4 and 10 whose US price was over 45 minutes old are left out, and so is Nov 11, whose poll file is not on hand. Oct 30 to Nov 2
(48 as-logged rows) have no poll file either and are kept unchecked; without them the picture is the same. The README's 75-43 for no buffer comes
from an earlier, separately built set; the four-win gap was not traced play by play.

Two versions of the past leans: **as logged** (the older minutes model before Dec 10) and **restated** (the current model rerun, with a slight look-ahead).

## Where Novig sits

As logged, 366 of 1,124 qualifiers had a stored Novig ask. After the fee:

| | Plays | Typical gap to fair | At or under fair | Within 1 pt | Within 2 pt | Within 3 pt |
|---|---|---|---|---|---|---|
| All | 366 | 1.1 pt over | 38% | 48% | 58% | 68% |
| M6 Edge | 199 | 0.3 pt under | 55% | 60% | 72% | 79% |
| 7 Presets only | 167 | 2.8 pt over | 19% | 33% | 41% | 55% |

On restated leans M6 Edge is at 50% at or under fair, and all plays at 38%.

## Buffer sizes

| Buffer | As logged | ROI (range) | Restated | ROI (range) | ROI our own fair expects |
|---|---|---|---|---|---|
| 0 | 71-43 | +15.6% (-8 to +38) | 83-58 | +9.6% (-13 to +30) | +6.3% / +5.8% |
| 1 pt | 87-49 | +17.8% (-2 to +36) | 101-71 | +8.5% (-12 to +27) | +5.1% / +4.6% |
| 2 pt | 97-61 | +12.4% (-5 to +29) | 115-83 | +6.0% (-12 to +23) | +4.1% / +3.7% |
| 3 pt | 115-70 | +12.7% (-2 to +26) | 135-90 | +8.1% (-7 to +23) | +2.8% / +2.7% |
| 5 pt | 140-82 | +12.9% (-1 to +26) | 155-108 | +5.2% (-9 to +19) | +1.3% / +1.4% |

Only the plays the buffer adds:

| Buffer | As logged | ROI (range) | Restated | ROI (range) |
|---|---|---|---|---|
| 1 pt | 16-6 | +29.2% (-1 to +59) | 18-13 | +3.5% (-29 to +37) |
| 2 pt | 26-18 | +4.1% (-21 to +29) | 32-25 | -3.1% (-29 to +23) |
| 3 pt | 44-27 | +7.9% (-12 to +27) | 52-32 | +5.5% (-15 to +26) |
| 5 pt | 69-39 | +10.0% (-6 to +25) | 72-50 | +0.2% (-18 to +18) |

## Reading it

- No size is proven better or worse than none: every range includes zero, and so does every paired difference against no buffer.
- A play bought over fair loses money by our own numbers: about 1% of the stake inside 1 pt, 2% inside 2 pt, 3% inside 3 pt. The no-vig market puts it at about 4%, 5% and 6%.
- The results do not pick a size. In units, 1, 3 and 5 pt all came out ahead of no buffer on both versions, and 2 pt did not on restated leans, all inside the noise. 1 pt was chosen
  because it is the smallest size tested, so it costs the least by our own fair. It adds about a fifth more plays. The two versions share many plays, so they are not two separate tests.
- An over-fair play uses a slot. The past data prices each play once, on a third of qualifiers, so it does not show how often that shuts out a better play.
- With only asks seen to change in the last hour, no size made clear money (0 buffer: 25-26 as logged, 35-31 restated).
- Only a third of qualifiers had a stored ask, and about 70% of those had not been seen to change in the last hour, so some may not have been there at the lock. Counts per night will be higher live and results may differ.

## Decision and check

`fair_buffer` = 0.01 in `scripts/novig_bot/config.py`. Untested forward. Every order row stores `fair_buffer`, `p_ceiling` and `net` (minus when over fair), and
`novig/qualifiers.jsonl` keeps the plays not bought, so the plays inside the buffer can be graded on their own. Look again at 100 settled buffer plays: that is
a check for something badly wrong, not proof (the range on 100 plays is about 17 points either way). Cost against the closing price will say more, sooner.

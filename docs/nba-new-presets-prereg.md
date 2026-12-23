# NBA new presets: Bench Rebounds Under and Threes Under, Low Minutes

Written Dec 22, 2026 (Central). Forward record starts with the games of **Dec 23, 2026** at 0-0.

## The two presets (frozen)

Both are unders. Neither uses Vault's grade, signals or edge.

| | `reb_un_bench` | `3pm_un_lowmin` |
|---|---|---|
| Prop | Rebounds | 3-pointers |
| Matchup | Opponent is 10th or better this season at holding down this stat for his position | Same |
| Market chance of the under, vig removed | 55% to 68% | 62% to 68% |
| Share of his games this season under the line | 60%+ (5+ games, a tie is not a hit) | not used |
| Starts in his last 10 games | 5 or fewer | not used |
| Minutes a game this season | not used | 24 or less |

The 68% top is a stand-in for the -233 price limit the research used. The record stores a price for the model's side only, so a price rule would drop props the model leans over on. From Oct to Dec, about half the 3-point props at 68% still paid -233 or better. It was set from that, not from results.

Code: `NEW_PRESET_DEFS` in `nba/scripts/build_prop_grades.py`, mirrored by `NPRESETS` in `nba/ui/props_board.js` (a test compares them).

## What they do not touch

They are not in `PRESET_DEFS`, so they are not part of the `nba-7preset` rule, Plays, the bots, the shared cap, or the combined 7-preset record. The 7 presets and their records are unchanged.

## What we knew when we froze them

Both were chosen after looking at every number below, so none of it is a fair test.

**Research: best offer across books and lines, one play per player, prices -233 to +130**

| | Bench Rebounds | Threes, Low Minutes |
|---|---:|---:|
| Jan to Jun 2024 | 65.2% (112) | 75.7% (74) |
| 2024-25 | 64.6% (384) | 71.6% (183) |
| 2025-26 | 65.9% (466) | 67.6% (287) |
| Oct to Nov 2026 | 79.2% (77) | 65.4% (52) |
| Dec 1 to 21, 2026 | 72.1% (61) | 71.4% (35) |
| All | 66.6% (1,100), +10.8% ROI | 69.7% (631), +4.1% ROI |

**The board's own record: headline line, at the lock, Oct 22 to Dec 21, 2026**

| | Bench Rebounds | Threes, Low Minutes |
|---|---:|---:|
| Won-lost | 66-19 (77.6%) | 35-29 (54.7%) |
| Market chance | 57.9% | 64.2% |
| ROI where a price is stored | +26.7% (63) | -19.5% (53) |

**Threes needs watching.** The two versions agree on 51 plays, which won 29. The research had 21 more that used a different line from the board's, and those won 18. So much of its research win rate came from shopping for a friendlier line, which the board's record does not do.

## Judging them

- Each has its own record on the Track Record page. The season columns are in-sample. Only the Forward column counts.
- First look at 100 settled forward plays each. No change to any cutoff before then; a changed cutoff is a new preset with a new start date.
- Keep as a 65% preset only if, at 100 or more forward plays, it has won 65%+ and more often than the market's chance. Retire it if it is below the market's chance at that point.
- Our own forward guess was 62% to 65% for Bench Rebounds and about 66% for Threes. The Threes guess was made before the board record above was seen.

# NBA new presets on trial: Bench Rebounds Under, R+A Under (Ast Allowed #1-6), and P+R Under (3+ Sig)

Updated Dec 22, 2026 (Central) before any forward game tipped. Forward record starts with the games of **Dec 23, 2026** at 0-0.

- Replaced `3pm_un_lowmin` (Threes Under, Low Minutes) before its Dec 23 start after auditing its Vault headline-line record: 35-29 (54.7% vs 64.2% market, -19.5% ROI, -10.3u) across Oct 22 to Dec 21, losing in both halves (-25.0% H1, -16.6% H2). Its research edge relied on shopping off-board alternate lines, which Vault's headline line does not do.

## The three trial presets (frozen)

| | `reb_un_bench` | `ra_un_bp_ast` | `pr_un_3ag` |
|---|---|---|---|
| Prop | Rebounds Under | R+A Under | P+R Under |
| Grade / Signals | none | Grade B+ or better | 3+ of 4 signals agree |
| Matchup / Opp rank | Soft position matchup (top 10) | Opp season assists allowed #1-6 (PIT) | none |
| Market / Odds | Market chance 55% to 68% | Stored odds -160 to +115 | Stored odds -160 to +115 |
| Player usage | 60%+ season under rate (5+ g), <=5 starts in L10 | none | none |

Code: `NEW_PRESET_DEFS` in `nba/scripts/build_prop_grades.py`, mirrored by `NPRESETS` in `nba/ui/props_board.js` (a test compares them).

## What they do not touch

They are not in `PRESET_DEFS`, so they are not part of the `nba-7preset` rule, Plays, the bots, the shared cap, or the combined 7-preset record (`_mkt65`). The 7 active presets and their records are unchanged.

## In-sample baseline (Oct 22 to Dec 21, 2026, headline line at the lock)

Chosen after seeing these numbers, so none of this is a fair test. Only the Forward column from Dec 23 counts.

| Preset | Won-lost | Market chance | ROI (priced) | H1 / H2 | Net-new (not in 7) |
|---|---:|---:|---:|---:|---:|
| `reb_un_bench` | 66-19 (77.6%) | 57.9% | +26.7% (n 63) | 81.1% / 75.0% | 72 of 85 |
| `ra_un_bp_ast` | 100-51 (66.2%) | 51.5% | +22.1% (n 151) | 68.1% / 65.4% | 120 of 151 |
| `pr_un_3ag` | 54-27 (66.7%) | 51.9% | +20.2% (n 81) | 64.3% / 69.2% | 73 of 81 |

## Judging them

- Each has its own record on the Track Record page. The season columns are in-sample. Only the Forward column counts.
- First look at 100 settled forward plays each. No change to any cutoff before then; a changed cutoff is a new preset with a new start date.
- Keep as a 65% preset only if, at 100 or more forward plays, it has won 65%+ and beats the market's chance with positive ROI. Retire it if it is below the market's chance at that point.

## Addendum 2027-01-02: `ra_un_bp_ast` retired

Replaced by `ra_bp_ast_l3` (R+A either side, B+ or better, Props Sim L3+, opponent assists allowed top 6 for the side, -125 to +125), a new trial preset from 0-0 on 2027-01-02. It was retired early, at 48 forward plays (23-25, -11.2% ROI), by Jacob's choice and before the 100-play look above. See `docs/nba-7preset-prereg.md`, second addendum.

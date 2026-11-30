# Signals and prop grades on 2025-26 closing lines, new minutes and refit model: results (rule: [signals-grades-backtest-2025-26.md](signals-grades-backtest-2025-26.md))

`data/signals_backtest_{new,old}.json`, `data/signals_backtest_report.json`, validation `data/signals_backtest_validation.json`. 5,207 ESPN closing lines, 2025-10-23 to 2026-06-13, split at 2026-04-17. Edge = win rate minus the market's own expected rate for the side. z is clustered by player-night (groups are combined assuming independence).

## Primary (new: GP minutes, refit model)

| Group | Result | Verdict |
|---|---|---|
| 5/5 agree, none against (5|0) | n 3, won 66.7%, market-expected 69.0%, edge -2.3 pts, z -0.1, -0.3 u on 3 priced |  |
| 4 agree, none against (4|0) | n 40, won 57.5%, market-expected 55.5%, edge +2.1 pts, z 0.3, -1.5 u on 40 priced |  |
| 4 agree, 1 against (4|1) | n 54, won 75.9%, market-expected 57.8%, edge +18.1 pts, z 3.2, +12.4 u on 54 priced |  |
| 4+ agree, none against | n 43, won 58.1%, market-expected 56.4%, edge +1.7 pts, z 0.2, -1.8 u on 43 priced | reported only (fewer than 100 props) |
| Strong tier | n 163, won 64.4%, market-expected 56.8%, edge +7.6 pts, z 1.9, +9.3 u on 163 priced |  |
| A+ | n 71, won 53.5%, market-expected 55.9%, edge -2.4 pts, z -0.4, -7.2 u on 71 priced |  |
| A | n 152, won 51.3%, market-expected 53.7%, edge -2.4 pts, z -0.6, -18.4 u on 152 priced |  |
| A- | n 357, won 50.4%, market-expected 51.8%, edge -1.3 pts, z -0.4, -30.0 u on 340 priced |  |
| A+/A/A- together | n 580, won 51.0%, market-expected 52.8%, edge -1.7 pts, z -0.7, -55.7 u on 563 priced | INCONCLUSIVE |
| B+/B | n 1574, won 49.3%, market-expected 51.0%, edge -1.7 pts, z -1.1, -91.0 u on 1218 priced |  |
| All graded | n 5192, won 50.1%, market-expected 51.0%, edge -0.9 pts, z -0.9, -245.6 u on 3681 priced |  |

## Same groups, old model (v2 minutes, pre-adoption fit), and the live record to 2026-11-29

| Group | Old model (2025-26 closing lines) | Live record (Oct 22 to Nov 29) |
|---|---|---|
| 5/5 agree, none against (5|0) | n 6, won 66.7%, market-expected 64.8%, edge +1.8 pts, z 0.1, -0.3 u on 6 priced | n 29, won 75.9%, market-expected 63.6%, edge +12.3 pts, z 1.5, +3.7 u on 28 priced |
| 4 agree, none against (4|0) | n 88, won 62.5%, market-expected 55.9%, edge +6.6 pts, z 1.2, +3.2 u on 88 priced | n 329, won 62.3%, market-expected 58.1%, edge +4.3 pts, z 1.5, +0.5 u on 300 priced |
| 4 agree, 1 against (4|1) | n 36, won 69.4%, market-expected 56.5%, edge +13.0 pts, z 1.7, +5.4 u on 36 priced | n 140, won 64.3%, market-expected 58.2%, edge +6.0 pts, z 1.5, +6.3 u on 130 priced |
| 4+ agree, none against | n 94, won 62.8%, market-expected 56.5%, edge +6.3 pts, z 1.2, +2.9 u on 94 priced | n 358, won 63.4%, market-expected 58.5%, edge +4.9 pts, z 1.8, +4.2 u on 328 priced |
| Strong tier | n 326, won 61.0%, market-expected 55.8%, edge +5.2 pts, z 1.7, +5.7 u on 326 priced | n 1167, won 61.4%, market-expected 57.6%, edge +3.8 pts, z 2.4, +10.5 u on 1076 priced |
| A+ | n 51, won 52.9%, market-expected 52.7%, edge +0.2 pts, z 0.0, -2.9 u on 51 priced | n 303, won 59.4%, market-expected 52.4%, edge +7.0 pts, z 1.7, +16.5 u on 290 priced |
| A | n 104, won 57.7%, market-expected 52.4%, edge +5.3 pts, z 1.0, +1.7 u on 104 priced | n 619, won 57.0%, market-expected 51.9%, edge +5.1 pts, z 1.9, +30.3 u on 591 priced |
| A- | n 273, won 55.3%, market-expected 52.3%, edge +3.0 pts, z 0.8, -2.7 u on 257 priced | n 1597, won 55.7%, market-expected 52.1%, edge +3.6 pts, z 2.1, +13.6 u on 1433 priced |
| A+/A/A- together | n 428, won 55.6%, market-expected 52.4%, edge +3.2 pts, z 1.2, -3.9 u on 412 priced | n 2519, won 56.5%, market-expected 52.1%, edge +4.4 pts, z 3.2, +60.4 u on 2314 priced |
| B+/B | n 1415, won 50.0%, market-expected 51.3%, edge -1.3 pts, z -0.8, -93.2 u on 1229 priced | n 7781, won 53.8%, market-expected 51.7%, edge +2.1 pts, z 2.6, -138.4 u on 6533 priced |
| All graded | n 5192, won 51.2%, market-expected 51.2%, edge -0.0 pts, z -0.0, -160.5 u on 4181 priced | n 29632, won 52.5%, market-expected 51.3%, edge +1.2 pts, z n/a, -836.1 u on 23376 priced |

## Context: regular season vs play-in and playoffs (new model)

| Group | Regular season | Play-in and playoffs |
|---|---|---|
| 5/5 agree, none against (5|0) | n=0 | n 3, won 66.7%, market-expected 69.0%, edge -2.3 pts, z -0.1, -0.3 u on 3 priced |
| 4 agree, none against (4|0) | n 13, won 46.2%, market-expected 53.4%, edge -7.2 pts, z -0.5, -2.4 u on 13 priced | n 27, won 63.0%, market-expected 56.4%, edge +6.6 pts, z 0.7, +0.9 u on 27 priced |
| 4 agree, 1 against (4|1) | n 4, won 75.0%, market-expected 58.0%, edge +17.0 pts, z 0.7, +0.7 u on 4 priced | n 50, won 76.0%, market-expected 57.8%, edge +18.2 pts, z 3.1, +11.7 u on 50 priced |
| 4+ agree, none against | n 13, won 46.2%, market-expected 53.4%, edge -7.2 pts, z -0.5, -2.4 u on 13 priced | n 30, won 63.3%, market-expected 57.7%, edge +5.7 pts, z 0.6, +0.6 u on 30 priced |
| Strong tier | n 50, won 76.0%, market-expected 56.2%, edge +19.8 pts, z 3.0, +12.8 u on 50 priced | n 113, won 59.3%, market-expected 57.1%, edge +2.2 pts, z 0.5, -3.5 u on 113 priced |
| A+ | n 11, won 45.5%, market-expected 53.1%, edge -7.6 pts, z -0.5, -2.0 u on 11 priced | n 60, won 55.0%, market-expected 56.4%, edge -1.4 pts, z -0.2, -5.2 u on 60 priced |
| A | n 18, won 44.4%, market-expected 55.8%, edge -11.4 pts, z -1.0, -4.8 u on 18 priced | n 134, won 52.2%, market-expected 53.4%, edge -1.2 pts, z -0.3, -13.6 u on 134 priced |
| A- | n 64, won 50.0%, market-expected 51.8%, edge -1.8 pts, z -0.3, -4.8 u on 63 priced | n 293, won 50.5%, market-expected 51.7%, edge -1.2 pts, z -0.3, -25.1 u on 277 priced |
| A+/A/A- together | n 93, won 48.4%, market-expected 52.7%, edge -4.3 pts, z -0.8, -11.7 u on 92 priced | n 487, won 51.5%, market-expected 52.8%, edge -1.2 pts, z -0.5, -44.0 u on 471 priced |
| B+/B | n 318, won 57.2%, market-expected 51.8%, edge +5.4 pts, z 1.5, +12.8 u on 266 priced | n 1256, won 47.3%, market-expected 50.8%, edge -3.6 pts, z -2.0, -103.8 u on 952 priced |

## Context: first and second half (new model)

| Group | First half | Second half |
|---|---|---|
| 5/5 agree, none against (5|0) | n=0 | n 3, won 66.7%, market-expected 69.0%, edge -2.3 pts, z -0.1, -0.3 u on 3 priced |
| 4 agree, none against (4|0) | n 13, won 46.2%, market-expected 53.4%, edge -7.2 pts, z -0.5, -2.4 u on 13 priced | n 27, won 63.0%, market-expected 56.4%, edge +6.6 pts, z 0.7, +0.9 u on 27 priced |
| 4 agree, 1 against (4|1) | n 4, won 75.0%, market-expected 58.0%, edge +17.0 pts, z 0.7, +0.7 u on 4 priced | n 50, won 76.0%, market-expected 57.8%, edge +18.2 pts, z 3.1, +11.7 u on 50 priced |
| 4+ agree, none against | n 13, won 46.2%, market-expected 53.4%, edge -7.2 pts, z -0.5, -2.4 u on 13 priced | n 30, won 63.3%, market-expected 57.7%, edge +5.7 pts, z 0.6, +0.6 u on 30 priced |
| Strong tier | n 50, won 76.0%, market-expected 56.2%, edge +19.8 pts, z 3.0, +12.8 u on 50 priced | n 113, won 59.3%, market-expected 57.1%, edge +2.2 pts, z 0.5, -3.5 u on 113 priced |
| A+ | n 11, won 45.5%, market-expected 53.1%, edge -7.6 pts, z -0.5, -2.0 u on 11 priced | n 60, won 55.0%, market-expected 56.4%, edge -1.4 pts, z -0.2, -5.2 u on 60 priced |
| A | n 18, won 44.4%, market-expected 55.8%, edge -11.4 pts, z -1.0, -4.8 u on 18 priced | n 134, won 52.2%, market-expected 53.4%, edge -1.2 pts, z -0.3, -13.6 u on 134 priced |
| A- | n 64, won 50.0%, market-expected 51.8%, edge -1.8 pts, z -0.3, -4.8 u on 63 priced | n 293, won 50.5%, market-expected 51.7%, edge -1.2 pts, z -0.3, -25.1 u on 277 priced |
| A+/A/A- together | n 93, won 48.4%, market-expected 52.7%, edge -4.3 pts, z -0.8, -11.7 u on 92 priced | n 487, won 51.5%, market-expected 52.8%, edge -1.2 pts, z -0.5, -44.0 u on 471 priced |
| B+/B | n 318, won 57.2%, market-expected 51.8%, edge +5.4 pts, z 1.5, +12.8 u on 266 priced | n 1256, won 47.3%, market-expected 50.8%, edge -3.6 pts, z -2.0, -103.8 u on 952 priced |

## Context: grades with the report-based teammate-out part (new model)

| Group | Result |
|---|---|
| A+ | n 20, won 50.0%, market-expected 57.4%, edge -7.4 pts, z -0.6, -3.3 u on 20 priced |
| A | n 75, won 50.7%, market-expected 54.6%, edge -3.9 pts, z -0.7, -9.9 u on 75 priced |
| A- | n 198, won 57.1%, market-expected 54.1%, edge +2.9 pts, z 0.8, -3.2 u on 192 priced |
| A+/A/A- together | n 293, won 54.9%, market-expected 54.5%, edge +0.5 pts, z 0.2, -16.4 u on 287 priced |
| B+/B | n 1240, won 53.8%, market-expected 51.8%, edge +2.0 pts, z 1.1, -37.8 u on 1085 priced |

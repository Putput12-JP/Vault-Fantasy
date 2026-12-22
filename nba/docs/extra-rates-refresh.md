# Extra markets: daily per-minute rates

Run 2026-12-22. Verdict on the rates: **GO** (refresh them daily). Verdict on the markets: still **NO-GO**, never a gated bet.

## The problem

The extra markets (steals, blocks, turnovers, steals + blocks, field goals and free throws made and attempted, 3-point attempts, offensive and defensive rebounds, fouls) are priced as minutes x a per-minute rate. The rates sat in `prop_model_extra.json`, built 2026-10-07, and nothing rebuilt them. Every veteran was frozen at the end of last season, and 65 players on current rosters who have played this season had no rate at all.

## The change

`refresh_extra_rates.py` runs in the NBA daily refresh. It walks the last four seasons of box scores with the builder's own recurrence (`build_prop_model_extra.final_rates`: position average first, then a moving average) and writes `data/extra_rates.json`. `render_app.py` lays those rates over the stored ones for tonight's board.

- Rates only. Variance fits, the ESPN scorecard and the NO-GO verdicts still come from `prop_model_extra.json`, which is unchanged.
- The example board is a June 2026 game, so it keeps the stored rates.
- A player with no NBA minutes in those seasons still has no rate and shows a dash (14 of 530 on Dec 22).
- If the box scores on disk are older than the stored file, the file is kept.

The walk reproduces the stored October rates exactly (1,031 of 1,031 players, difference 0) when it stops at the end of 2025-26. The daily job downloads four seasons, not the six on file here; the test gives the same answer on either (t 12.08 and 12.05).

## The test

`score_extra_rates.py`, games Oct 20 to Dec 21, 2026. Each game is scored with the stored rate and with the rate as it stood before that game. Same minutes, same variance, same rows. Minutes are the pregame minutes the recorder logged (54 nights from Oct 26); a second run uses the minutes played (60 nights from opening night).

The rule was written in the script before the first run: GO if the log score of the actual count, summed over the 11 base markets, is no worse (t above -1.65, night as the unit) and no single market is worse at t of -2.5 or below.

Pregame minutes, 7,740 player-games per market:

| Market | Error, stored | Error, refreshed | t | Log score, stored | Log score, refreshed | t |
|---|---|---|---|---|---|---|
| STL | 0.719 | 0.711 | 2.8 | -1.140 | -1.131 | 3.7 |
| BLK | 0.509 | 0.507 | 0.9 | -0.846 | -0.838 | 1.6 |
| TO | 0.928 | 0.901 | 6.1 | -1.402 | -1.378 | 6.3 |
| STL+BLK | 0.931 | 0.926 | 1.5 | -1.405 | -1.398 | 2.3 |
| FGM | 1.778 | 1.700 | 10.9 | -2.084 | -2.050 | 9.5 |
| FGA | 2.812 | 2.590 | 11.2 | -2.596 | -2.530 | 11.1 |
| FTM | 1.389 | 1.340 | 7.5 | -1.603 | -1.570 | 8.3 |
| FTA | 1.689 | 1.632 | 6.7 | -1.794 | -1.760 | 7.9 |
| 3PA | 1.543 | 1.457 | 9.7 | -1.916 | -1.846 | 9.7 |
| OREB | 0.880 | 0.877 | 0.7 | -1.317 | -1.309 | 2.5 |
| DREB | 1.529 | 1.487 | 6.4 | -1.935 | -1.916 | 7.3 |
| PF | 1.107 | 1.095 | 2.6 | -1.666 | -1.649 | 6.0 |

Summed: refreshed is better on 54 of 54 nights, t 12.1. With minutes played: 60 of 60, t 11.1. The gain grows as the stored rates age, as it should if staleness is the cause (summed log-score gain per player-game: 0.11 in October, 0.25 in early November, 0.35 in late November, 0.37 in December).

Blocks and offensive rebounds barely improve in error. Bias moves the wrong way a little for turnovers (+0.03 to +0.05) and fouls (+0.01 to +0.07), and stays small.

**Players with no stored rate** (772 player-games, pregame minutes) have no old number, so they are compared with the plain average for their position. Summed, the refreshed rate is better (45 of 53 nights, t 8.9). Steals and steals + blocks are no better than the position average (t -1.3 and -0.9), and blocks are even (t -0.1). Treat rookie steals and blocks as close to a position average.

This measures projection error, not betting. There is no price test here, and beating a stale projection says nothing about beating a book.

## Why not the rates in player_projections.json

That file already has this season's steals, blocks, turnovers and shot attempts for these rookies. They are not used to fill the gap:

- It covers 4 of the 11 base markets. The other seven would still be missing for rookies and stale for veterans.
- It is the same recurrence over three seasons, so it adds no information. Per 30 minutes the two differ by 0.003 to 0.008 on average.
- The test above scored one source. Two sources in one projection would be a different, untested thing.

It stays where it is: the Minutes Lab table and the steals and turnovers shadow log.

## Records

Nothing tracked reads these rates, so no history needs a fix. `pricing.price_board` skips the extra markets, so they are not in the bets, leans, grades, presets or signals. The `xstat` shadow log uses the `player_projections.json` rate. The three steals and blocks rows in `track.json` signals are Novig order-book depth alerts, with no projection in them.

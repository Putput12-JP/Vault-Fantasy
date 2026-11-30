# Minutes GP2 phase 4: three extra signals, each its own test. Registered before any number was computed

Written 2026-11-30 (Central), before `scripts/test_minutes_signals.py` ran. Results go to `minutes-gp2-phase4-results.md`. Nothing here changes pricing.
Why: the live audit's worst pre-tip cuts are first game back (MAE 4.95), starter flips and games with 2+ teammates out; the research brief ranked return ramps, game script and a market anchor. Built on [minutes-gp2.md](minutes-gp2.md).

## Common protocol (all three tests)
- Base: the bake-off G model (`minutes_gbm.py` features, `build_minutes_spread.MEAN_KW`, Out = rotation player not in the pool), conditional minutes for players who played, gn >= 5.
- Candidate: the same model with the extra features below. Base and candidate are fit on **one season** and scored on the other, **both directions** (fit 2024-25 and score 2025-26, fit 2025-26 and score 2024-25), on identical rows. One season because betting lines exist for only two seasons; every test uses the same footing so base and candidate are always like for like.
- Rows with a missing extra keep missing values for the candidate (LightGBM handles them); scoring rows are those with the extra present.
- Game is the cluster unit; no fit-half split (nothing is tuned on the test season).

## Tests
- **4a Return ramp.** Extra features, from state before the game: `games_back` = team games played since he returned from an absence of 3+ team games (0 if not in a return streak, capped 10), `absence_len` = team games he missed before that return (capped 20).
- **4b Game total.** Extra feature: the closing game total (`raw/tables/game_lines.csv` `total_close`), known pre-tip.
- **4c Market opening line.** Extra feature: log of (ESPN opening main line / our v2 projection) for the stat, averaged over pts, reb, ast, 3pm with a main opening line and v2 mu >= 1 (`raw/tables/props_espn.csv`, `kind` main, `line_open`, median over books; opening lines are posted a day or more before tip, so this is a T-day signal; `line_cur` is mostly post-game in this file and is not used). The v2 mu comes from the stored walk (`recs`).

## Rule (fixed now). A test registers its candidate as a shadow only if ALL hold in BOTH directions
1. Players who played: MAE gain of at least 0.03 minutes with game-clustered paired t >= 3.
2. Top 8 by `m`: |bias| in each pool-size bucket with 500+ rows no larger than the base's or within 0.5 minutes.
3. Props proxy (`mu x new / pm`, pts, reb, ast, 3pm): no stat's MAE worse than the base's.
4. No cut (first game back (gap >= 3), 2+ rotation teammates out, back-to-back, blowout) with t <= -2.5 against the base.
Three tests, one threshold: no multiplicity discount beyond t >= 3. Reported regardless, context only: the same table on the 3-season fit where the extra exists for all seasons (4a, 4b is not available before 2024-25).
If a test fails, nothing is registered and the failing item is reported as it is; the rule is not loosened after the run.

## Not tested here, and why
- **Minutes restrictions**: no historical data (beat-writer and team reports); not testable until a feed is logged.
- **Trades and rookies**: rookies already passed (`rookie-minutes-test.md`); a new-team feature exists in the v3 model; not repeated.
- **Late market lines (T-30)**: the file's current line is post-game for most rows; the forward record would have to log them.

## Forward rule for anything registered
Shadow only, never priced. Logged beside GP on the Minutes record; one read on or after 20 live days and 3,000 player-games, same four items.

## Results, 2026-11-30 (Central)
Tables: [minutes-gp2-phase4-results.md](minutes-gp2-phase4-results.md), `data/minutes_signals.json`, script `scripts/test_minutes_signals.py`. **None of the three registers.**

| Test | Fit 2024-25, score 2025-26 (gain, t) | Fit 2025-26, score 2024-25 (gain, t) | Failed |
|---|---|---|---|
| 4a return ramp | +0.0059 (2.19) on 27,408 rows | +0.0014 (0.48) on 26,977 rows | item 1 both directions |
| 4b game total | +0.0002 (0.06) | +0.0005 (0.13) | items 1 and 3 both directions (props worse, e.g. pts 4.5916 to 4.5988 in one) |
| 4c market opening line | +0.0552 (4.53) on 4,965 rows | +0.0270 (1.87) on 8,091 rows | items 1, 3, 4 (one direction) and 1, 2, 3 (other) |

- **4a Return ramp: nothing to gain.** The two features move MAE by 0.006 and 0.001 minutes, and first-game-back rows improve in one direction (4.845 to 4.812, t +1.91) and worsen in the other (4.681 to 4.693, t -0.81). The 3-season fit, as context, is flat (gain -0.0035 and +0.0017). The existing days-off, last-game and EWMA features already carry what a return counter adds.
- **4b Game total: nothing.** The closing total is already reflected in the margin and pace is not what drives minutes; the candidate is level on MAE and slightly worse on pts, reb and ast.
- **4c Market opening line: the only signal that moves anything, and it is unstable.** In one direction it cuts MAE by 0.055 (t 4.53) and the bias from -0.61 to -0.35; in the other the gain is 0.027 (t 1.87) and top-8 bias gets worse. It makes first-game-back rows worse in one direction (4.394 to 4.737, t -2.63) and better in the other (5.091 to 4.778, t +2.57), and props MAE is worse in both. Coverage is thin: an opening main line with our projection exists for only 29.6% (2024-25) and 18.0% (2025-26) of played rows, so the scored rows are a selected, higher-minutes subset. Opening lines are not the late information the earlier live test saw (it used the close), so this does not answer whether the late market adds to GP.
- **Read.** After the lineup (phase 1), the remaining pre-tip minutes error is not explained by return counters or game total. The one open lead is the late market line, which this data cannot test (the file's current line is post-game for most rows); it needs a logged T-30 line, which the live recorder can provide.
- **Not tested:** minutes restrictions (no history), trades and rookies (already covered).

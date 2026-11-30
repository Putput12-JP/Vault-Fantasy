# Minutes GP2 phase 3: an early-exit mixture for the minutes distribution. Registered before any number was computed

Written 2026-11-30 (Central), before `scripts/test_minutes_dist.py` ran. Results go to `minutes-gp2-phase3-results.md`. Nothing here changes pricing.
Why: [minutes-left-tail-results.md](minutes-left-tail-results.md) found a quantile model helps props where it should (831 early-exit rows improved 24 times the average) but is small overall (log loss gain 0.0009, t 3.6),
under-predicts early exits (4.2% predicted against 5.9% actual) and failed four of five rules, two by a hair. That doc's own next step was a dedicated early-exit component with a calibration step and a fresh rule.
The live audit adds: early exits (actual under 40% of the projection) are 310 of 4,998 played rows (6.2%), MAE 9.36, all over-projected, and are the single biggest error source nobody can see before tip.

## Candidates (conditional minutes for a player who plays, on GP's 239.67-expected scale, as in the left-tail test)
- **B, point baseline**: GP minutes plus the residual quantiles (19 levels, 0.05 to 0.95) of actual minus GP on the fit half. Equal weights.
- **Q, quantile model** (left-tail version 1): mean-GBM features, LightGBM quantile regression at the 19 levels, trained on all training rows, scaled by GP / G. Equal weights.
- **M, early-exit mixture**:
  1. Training label: exit = minutes under 0.4 x the row's in-sample mean-GBM prediction (G), played rows, gn >= 5.
  2. P(exit): LightGBM binary classifier (same features as G, 150 trees, learning rate 0.05, 15 leaves, 60 min child samples), then Platt scaling (a, b on logit P) fit on the fit half of the test season.
  3. Exit size: the 19 quantiles of minutes / G among training exit rows (one shared curve), times GP.
  4. Stay distribution: the quantile GBM of Q trained on training non-exit rows only, scaled by GP / G.
  5. Row distribution: 19 stay values with weight (1 - P)/19 each plus 19 exit values with weight P/19 each.
Rows with no GBM history keep B.

## Split and holdouts (fixed now)
Within each holdout season, games with an even id are the FIT half (baseline residuals, Platt scaling, dispersion), odd ids the HOLDOUT half; the game is the cluster unit.
**Two holdouts, both required**: train 2023-2025 and score 2025-26 (season id 2026; its odd games were seen by the version 1 test), and train 2023-2024 and score 2024-25 (season id 2025; never used for any tail or mixture design). The C3 model behind GP saw 2024-25 in its plays fit; B, Q and M share the same GP, so that does not favour any of them.
Props layer unchanged from version 1: per stat, rate = v2 mu / v2 minutes, negative binomial with dispersion phi chosen on the fit half over 0.01 to 0.59 per candidate, minutes uncertainty = the candidate's weighted sample; lines = floor(rate x GP) + 0.5 + {-1, 0, +1}; log loss of P(over).

## Rule (fixed now). M is registered as a shadow only if ALL hold in BOTH holdouts
1. **Calibration**: share of actual minutes below M's weighted q10, q25, q50, q75, q90 within 2 points of 10, 25, 50, 75, 90.
2. **CRPS** of M (weighted sample) below B's with paired cluster t >= 3 **and** below Q's with paired cluster t >= 2.5 (the mixture must justify itself over the plain quantile model).
3. **Early exit**: M's mean predicted mass below 0.4 x GP within 1.5 points of the actual share of rows under 0.4 x GP.
4. **Props**: mean log loss over all lines below B's with paired cluster t >= 3, and no stat's mean log loss worse than B's.
5. **Mean preserved**: mean of M's weighted mean minus actual minutes within 0.5 minutes of zero.
6. **Context, reported regardless, not a gate**: gains on early-exit rows, top-5 versus rank 6+ rows, under-side lines only.
If any item fails, nothing is registered and the failing item is reported as it is; the rule is not re-scored or loosened after the run.

## Not tested here
Pricing integration (expected minutes into the prop probability, JS twin, parity) is a separate step with old and new numbers, taken only if this passes. In-game causes (injury versus foul trouble) are not separated in the data.

## Forward rule for anything registered
Shadow only, never priced; logged as P(exit) and the mixture's q10 and q50 on the Minutes record. One read on or after 20 live days and 3,000 player-games, M against B and Q, same items 1 to 5.

## Results, 2026-11-30 (Central)
Tables: [minutes-gp2-phase3-results.md](minutes-gp2-phase3-results.md), `data/minutes_dist.json`, script `scripts/test_minutes_dist.py`. **M is not registered**: items 1, 2, 3 and 5 pass in both holdouts; item 4 (props) fails in both.

| | 2025-26 holdout (13,978 rows) | 2024-25 holdout (13,544 rows) |
|---|---|---|
| CRPS B / Q / M | 3.3472 / 3.3362 / 3.3287 | 3.3344 / 3.3179 / 3.3101 |
| M vs B (t) | +0.0225 (3.75) | +0.0270 (4.88) |
| M vs Q (t) | +0.0064 (3.26) | +0.0067 (3.55) |
| Share under 0.4 x GP, B / Q / M (actual) | 3.5 / 4.3 / 6.8 (5.95) | 3.6 / 4.0 / 6.0 (5.60) |
| Mean error, M (min) | +0.13 | -0.00 |
| Props log loss B / Q / M | 0.61256 / 0.61276 / 0.61260 | 0.61248 / 0.61283 / 0.61251 |
| M vs B props gain (t) | -0.00005 (-0.24) | +0.00001 (0.04) |

- **The minutes distribution is better.** The mixture beats both the baseline and the plain quantile model on CRPS in both seasons, fixes the early-exit undercount (6.8% and 6.0% predicted against 5.95% and 5.60% actual; version 1 had 4.2% and 4.0%), keeps the mean, and is calibrated at q10 to q90 within 2 points (q10 runs 11.2 and 11.0).
- **It does not improve prop probabilities.** Over all lines M, Q and B are indistinguishable (M vs B t -0.24 and 0.04); Q is slightly worse than B (t -0.93 and -1.51). On early-exit rows alone M gains 0.0119 and 0.0038 log loss per line (831 and 759 rows), and rank 6+ rows lose slightly. Under-side lines are worse for M and Q than for B (0.492 and 0.495 against 0.488).
- **Why this contradicts version 1's prop gain (+0.0009, t 3.6).** Version 1 scored its tail against a baseline with a single point of minutes and a fitted negative-binomial dispersion, which has to absorb the minutes uncertainty. This test registered a stronger baseline (B carries an empirical minutes spread), and against it the prop gain from a better-shaped distribution is zero. Version 1's gain is mostly "carry a minutes spread at all", which the current pricing already does through its per-player volatility term; I did not re-score version 1 or loosen this rule.
- **Read for pricing.** Phase 3 gives a better probability that a player leaves early, which matters for the display (an "early exit risk" flag) and for sizing, not for the over/under probability at the lines tested. A pricing integration is not justified by this result.
- **Not done:** expected-minutes pricing into props beyond this layer, Phases 4 and 5.

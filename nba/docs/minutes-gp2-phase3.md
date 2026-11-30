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

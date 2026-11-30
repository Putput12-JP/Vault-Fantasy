# Minutes GP2 phase 2: does injury status improve P(plays)? Registered before any number was computed

Written 2026-11-30 (Central), before `scripts/test_minutes_pplays.py` ran. Results go to `minutes-gp2-phase2-results.md`. Nothing here changes pricing.
Why: the live audit found P(plays) slightly low (players rated 0.32 to 0.41 played 41% of the time) and 11 surprise DNPs projected at 20+ minutes. The pricing path treats
Questionable and Probable as playing and the C3 P(plays) model never sees injury status (it only drops Out, Doubtful and Inactive from the pool). Phase 1 built on [minutes-gp2.md](minutes-gp2.md).

## Data
Official injury report snapshots, `raw/injuries/reports_2025.jsonl` (2024-25) and `reports_2026.jsonl` (2025-26). Status for a pool row = the latest snapshot at or before 30 minutes before tip (`InjuryAsOf`, the cutoff the pool already uses), else `none` (not listed). Statuses: Questionable, Probable, Doubtful, Available, none. Out never appears in the pool.
Reason text is not used here (descriptive tables only, if at all).

## Candidates (fit on 2024-25 pool rows, scored once on 2025-26)
- **C3**: the frozen rotation model's P(plays), as priced (`data/rotation_minutes_model.json`).
- **P2**: logistic regression of played on logit(C3 P), status dummies (Questionable, Probable, Doubtful, Available; none is the base), and status x starter (starter-rate >= 0.5) dummies. Fit on 2025 only (the only season with status and a clean fit window).
Both in expected-minutes form: v2 conditional minutes, pool rescaled to T = 239.67 with that P (`rotation_minutes.rescale`), so only P differs.

## Rule (fixed now). P2 is registered as a shadow only if ALL hold, versus C3, on 2025-26 pool rows
1. Brier score lower, with game-clustered paired t >= 3.
2. Log loss lower.
3. Calibration: in every status bucket with 200+ test rows, |mean P2 - played rate| <= 0.04; and P2's worst reliability-decile gap no larger than C3's.
4. Expected-minutes MAE (DNP = 0) lower than C3's, game-clustered t >= 2.5.
5. No status bucket with 200+ rows where P2's Brier is worse than C3's by more than 0.005.
Otherwise nothing is registered. The descriptive table (play rate by status, starter vs not, on both seasons) is reported regardless and is context only.

## Not tested here
Reason classes (rest, load management, personal), report lead time, player-level history, and in-game exits. The one-season fit is small; the forward read below is the real test.

## Forward rule for anything registered
Shadow only, never priced. P2 needs a live status feed at pricing time (the injuries board already carries status). One read on or after 20 live days and 3,000 pool rows, P2 against C3 on the Minutes record, same five rules.

## Results, 2026-11-30 (Central)
Tables: [minutes-gp2-phase2-results.md](minutes-gp2-phase2-results.md), `data/minutes_pplays.json`, script `scripts/test_minutes_pplays.py`. **P2 is not registered**: rules 1, 2 and 5 pass; rules 3 and 4 fail.

| | C3 | P2 |
|---|---|---|
| Brier (34,443 rows, 1,308 games) | 0.09364 | 0.09283 (gain +0.00081, t 3.1) |
| Log loss | 0.30248 | 0.29672 |
| Expected-minutes MAE (DNP = 0) | 5.1405 | 5.1407 (t 0.21) |
| Worst reliability-decile gap | 0.0479 | 0.0480 |

- **The finding that matters is descriptive.** C3 never sees status and it overrates Questionable players badly. 2025-26 test, Questionable: 411 rows, played 54.3%, C3 said 79.5%. Both seasons, Questionable starters played 59.8% (311) against C3's 92.7%; Questionable non-starters 42.0% (274) against 66.2%. Probable (157 test rows, played 93.0%) and Available (1,987, 89.5% against C3's 83.0%) run the other way, a little.
- **Why P2 still fails calibration.** Fit on 2024-25, P2 predicts 44.2% for Questionable in 2025-26 and the actual is 54.3%: the Questionable play rate moved between seasons (a gap of 0.10 against the 0.04 allowed). One season of fit is too thin to pin a rate that drifts.
- **Why expected-minutes MAE does not move.** Questionable is about 1.2% of pool rows, so fixing it cannot show up in an average dominated by other errors; the live audit's low-decile under-prediction (0.21 predicted, 0.25 played) is not a status effect and P2 leaves it where it was.
- **No Doubtful rows exist in the pool** (they are dropped before the pool is built), so Doubtful is untested here.
- **What I would do next, not done:** a registered walk-forward on both seasons both directions (fit 2024-25 test 2025-26, and the reverse) with a plain Questionable rate by role rather than a regression, and a hold or discount rule for Questionable players at pricing time instead of a P(plays) refit. That addresses the real error (a 25 point overrate on a visible status) without needing a stable fit.

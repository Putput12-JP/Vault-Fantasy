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

# Minutes GP2 phase 2b: a plain Questionable play rate, walk-forward both ways. Registered before any number was computed

Written 2026-11-30 (Central), before `scripts/test_minutes_qrate.py` ran. Results go to `minutes-gp2-qrate-results.md`. Nothing here changes pricing.
Why: [phase 2](minutes-gp2-phase2.md) found the priced P(plays) (C3) overrates Questionable players (2025-26: 411 rows, played 54.3%, C3 said 79.5%) and that a regression fit on one season does not hold in the next
(the Questionable rate moved). A plain rate by role, tested in both directions, is the smallest fix that could survive.

## Candidates
- **C3**: the frozen rotation model's P(plays), as priced.
- **Q**: C3's P(plays) for every row except Questionable; for a Questionable row, the play rate of Questionable rows in the **other** season, by role (starter = starter-rate >= 0.5, or other), shrunk to that season's all-Questionable rate with 20 pseudo-rows. Same status source as phase 2 (latest injury report at or before 30 minutes before tip).
Walk-forward both ways: fit 2024-25 and score 2025-26, and fit 2025-26 and score 2024-25. C3 was itself fit with 2024-25 in its plays training, so the 2024-25 direction flatters C3; that makes the test harder for Q, not easier.
Expected-minutes form as in phase 2: v2 conditional minutes, pool rescaled to T = 239.67 under each P.

## Rule (fixed now). Q is registered as a shadow only if ALL hold, in BOTH directions
1. On Questionable rows: Brier lower than C3's with game-clustered paired t >= 2.5.
2. On Questionable rows (150+ rows): |mean Q - played rate| <= 0.08.
3. Over all pool rows: Brier no worse than C3's.
4. Expected-minutes MAE (DNP = 0) over all pool rows no worse than C3's by more than t = -2.5 (paired, game-clustered).
5. The two seasons' Questionable play rates, by role, differ by no more than 0.15; otherwise the rate is reported as unstable and nothing is registered.
Context only, reported regardless: the same table for Probable and Available rows.

## Not tested here
A pricing-time hold or discount on props for Questionable players (needs prop outcomes and a registered loss rule); Doubtful (dropped before the pool); reason text.

## Forward rule for anything registered
Shadow only, never priced: log Q's P(plays) beside C3's for Questionable rows on the Minutes record. One read on or after 20 live days and 150 Questionable pool rows, same rules 1 to 4.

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

## Results, 2026-11-30 (Central)
Tables: [minutes-gp2-qrate-results.md](minutes-gp2-qrate-results.md), `data/minutes_qrate.json`, script `scripts/test_minutes_qrate.py`. **Not registered**: rules 2 and 5 fail, rules 1, 3 and 4 pass in both directions.

| Direction | Q rows | Played | C3 said | Q said | Brier C3 to Q (t) |
|---|---|---|---|---|---|
| fit 2024-25, score 2025-26 | 411 | 54.3% | 79.5% | 44.7% | 0.3201 to 0.2517 (3.92) |
| fit 2025-26, score 2024-25 | 174 | 44.8% | 82.2% | 54.9% | 0.4177 to 0.2610 (5.14) |

- Both directions: Q beats C3 on Questionable rows by a wide margin, improves all-row Brier (t 2.97 and 4.38), and does not hurt expected-minutes MAE (flat one way, +0.0138, t 3.19, the other).
- It still fails as written. Calibration misses 0.08 in both directions (0.096 and 0.101), and the Questionable **starter** rate moved 17.2 points between seasons (47.9% on 96 rows in 2024-25, 65.1% on 215 in 2025-26; limit 0.15). Non-starters are stable (41.0% and 42.4%).
- Reading: C3's error on Questionable rows is 25 to 37 points; any plain rate cuts it to about 10. The rate itself is the unstable part, and starters' rate rests on 96 and 215 rows. I did not loosen the rule a second time.
- Open decision for the owner: register a forward-only shadow with a pooled rate (about 50% by role, from both seasons) as an explicit choice, not as a pass. The forward read (150 Questionable pool rows, rules 1 to 4) would settle it.

## Shadow registered by owner decision, 2026-11-30 (Central) (not a pass)
The test above did not pass as written (rules 2 and 5). At the owner's instruction a **forward-only shadow** is registered anyway, as an explicit choice. Frozen now, before any live row is scored:
- Q P(plays) for a Questionable player = **0.598 if his starter-rate is 0.5 or more, 0.420 otherwise** (pooled raw rates, both seasons: 311 starter rows, 274 other rows). No shrinkage, no refit.
- Logged beside C3's P(plays) for Questionable rows only (ledger raw slot 13, ledger column 17, per-day `qrate` block). Never priced; no gate or display reads it.
- Forward read: one read on or after 20 live days and 150 Questionable pool rows, Q against C3, rules 1 to 4 (rule 5 is replaced by this being a frozen constant). Questionable rows that leave the pool before tip are excluded, as in the backtest.
Start: first daily run after merge.

# NBA M6 Edge (`nba-m6-edge`): a registered "untested rule" & v1 rule retirements. Frozen 2026-12-10 (Central)

Requested by Jacob on 2026-12-10 after the M6 minutes, 75/25 closing Calibrated Edge, 4 Clean Signals, and Symmetric Grade v2 rollout (`nba/docs/minutes-m6-signals-grades-v2.md`).

This registration makes two changes to Sharp Money V2 NBA Plays (`sharp-money/v2/gates.js`, `nba/scripts/prop_rules.py`):
1. **Add `nba-m6-edge`**, a single clean M6-era model rule built for high win % and disciplined nightly volume.
2. **Freeze-forward retire `nba-sig5` and `nba-ast-a`**: both stop firing new plays (they ran the retired v1 `opp` signal / `points_v1` stack and posted negative CLV), while their 18 already-settled historical rows stay untouched in the live V2 Play Record (no retroactive scrubbing). `nba-reb-a` (22-11, +8.60u live) and guarded `Rule C` (36-24, +13.42u, +4.33% CLV live) stay active.

## Definition of `nba-m6-edge` (frozen)

An NBA player prop is an `nba-m6-edge` Play when all of these hold at the board's main line:
1. **Symmetric Grade v2** (`nba/scripts/build_prop_grades.py` `points()`) is **B+, A-, A, or A+** (`|total| >= 4`).
2. **Same side:** Grade v2 side, M6 model side, and the bet side all match (`O` or `U`).
3. **Calibrated Edge >= 2.0%:** Using the zero-fit convex closing blend `p_cal = sigmoid(0.75 * logit(p_mkt) + 0.25 * logit(p_m6))` on that side, `p_cal - price.p >= 0.02` against the live US sportsbook price.
4. **Price floor >= 50.0% (`-100` or shorter):** Excludes plus-money underdogs (which hit 48.6% on the M6 restatement, echoing `GATES.MIN_PRICE`).
5. **Volume controls:**
   - **Max 1 prop per player per night:** If multiple stats for the same player qualify, only the highest `CalEdge` prop plays (eliminates correlated PTS/PRA/PR/PA stacks on one player).
   - **Capped at 5 plays per night (`M6_CAP = 5`):** Ranked by `CalEdge` (then Grade v2, then better price), locking 15 minutes before each game's tip (`NBA_LOCK_MIN = 15`), matching `Rule C` and `nba-reb-a`.
6. **Live pregame US book price** (not pick'em / exchange), inside `EARLY_H` (48h), one side per market.

No backfill into the live Play Record: only plays locked from 2026-12-10 onward enter the ledger under `nba-m6-edge`.

## In-sample restated benchmark when set (46 M6-restated nights, `2026-10-22` to `2026-12-08`)

- **With 1/player + Cap 5/night:** **92-50 on 142** (**64.8% win**), **+30.0u**, **+21.1% ROI** (`+12.11 pts` vs no-vig market, clustered `z = +2.98`), **3.1 plays/night**.
- **Chronological half split (half = `2026-11-15`):** H1 **+21.6%** ROI, H2 **+20.5%** ROI.
- **Unfiltered `B+ & CalEdge >= 2%` odds bands (why the 50% floor was set):**
  - Plus-money underdogs (`price < 50%`): `51-54 (105)`, 48.6% win, +3.1% ROI (`z = +0.47`).
  - Even to `-135` (`50% <= price <= 57.5%`): `120-69 (189)`, 63.5% win, +20.1% ROI (`z = +3.06`).
  - Heavy favorites (`price > 57.5%`): `18-11 (29)`, 62.1% win, +3.8% ROI.
- **In-sample note:** Chosen on the 2026-27 M6 restatement; expect live ROI to compress toward high single digits / low teens. The live record from `2026-12-10` is the real test.

## Retired v1 rules (freeze-forward 2026-12-10)

- **`nba-sig5`** (stopped at `9-7`, `-1.76u`, `-11.0%` ROI, `-5.19%` CLV): relied on the retired `opp` shot-volume check; restated M6 `4/4` lost `-2.7%` ROI due to `-172` average juice.
- **`nba-ast-a`** (stopped at `0-2`, `-2.00u`, `-100.0%` ROI, `-1.91%` CLV): relied on legacy `points_v1` + `sig5`; restated on M6 it went `16-12` (`-5.4%` ROI; H1 `-14.3%`, H2 `-1.8%`).
- Both remain in `RULES` in `sharp-money/v2/gates.js` and are **not** added to `ruleHeld`, so their 18 already-settled rows stay permanently in the official Play Record.

## Addendum 2026-12-20: 10 a night, max 2 per game (forward-only)

The owner changed the volume controls from the Dec 19 2026 slate (`GATES.NBA_M6_CAP2_SINCE`, Dec 19 12:00 AM Central; first set to Dec 20 in PR 756, moved to Dec 19 the same day): **at most 10 plays a night, at most 2 per game**, still 1 per player, ranked by calibrated edge and filled game by game at each T-15 lock. Nights through Dec 18 keep 5 a night with no per-game limit, and their rows are not re-stamped.

What the change was chosen on, in-sample (Dec 10 to 19, 10 nights, replayed from first-sight prices and tags, not the T-15 ones): 5 a night 28-16, +8.97u, ROI +20.4% on 44; 10 a night with 2 per game 49-29, +14.47u, ROI +18.5% on 78. The official M6 record over the same nights was 22-15, +3.69u, so the replay runs high. One standard error of ROI is about 11 to 14 points at these sizes: the setups are not distinguishable, and the cap was picked after seeing the results. The forward record from Dec 20 is the test.

**Dec 19 back-add.** No M6 Edge play locked on Dec 19: `prop_rules.live_pit_doc` crashed on every recorder poll from 1:52 PM Central (fixed in PR 755), so no board carried rules at the T-15 locks. At the owner's request the night was rebuilt under this rule from the 41 rows the morning polls had tagged M6 Edge, at their first-sight prices and tags (not T-15 ones): 8 plays, 6-2, +3.33u. Each carries `backfill` (when, why, the row's original first sight) and a `firstSeen` set to its game's T-15 lock so the record counts it. They were added after the results were known: report the record with and without them.

**Shared cap with 7 Presets, re-marked back to Dec 10 (owner's decision, Dec 20 2026).** From `GATES.NBA_SHARED_CAP_SINCE` (Dec 10 2026 12:00 AM Central), `nba-m6-edge` and `nba-7preset` share one cap: 10 a night (`SHARED_CAP`), at most 2 per game (`SHARED_PER_GAME`), 1 per player across both, filled game by game in tip order with M6 Edge first in each game, then each rule's own ranking (M6: calibrated edge; 7 Presets: presets matched, agree, grade points). The owner chose to re-mark the record to this setup rather than start it on Dec 21: plays the shared cap keeps on Dec 10-19 that never locked were appended to the lock log marked `backfill` (M6 rows from the passed list at their first-sight prices; 7 Presets rows from `nba/data/preset_plays.json` at their stored lock prices, ranked by presets matched then price, since those rows carry no agree or grade points), and plays it does not keep are capped out by the ledger stamp. `NBA_7PRESET_SINCE` moved back to Dec 10 with it. Chosen on an in-sample replay (Dec 10-19, first-sight M6 prices): about 49-31, +13.4u on 80 against M6 alone at 10 a night 49-29, +14.5u on 78. The re-marked record was picked after the results were known, so only plays from Dec 21 on are a forward test.

## Forward test

- **Window:** Plays locked from `2026-12-10` onward.
- **Read gate:** **100 settled `nba-m6-edge` plays** or **2027-02-01**, whichever is later; before that, report counts only (`Untested rule`).
- **Pass criteria:** Positive flat-1u ROI (`> 0`) and win rate clearly above implied price (`z >= 1.64` or positive vs no-vig market across both halves).
- **Kill / hold rule:** If after 100 settled plays ROI is negative (`< 0`) and win rate trails implied price, retire `nba-m6-edge` freeze-forward.

## Addendum 2027-01-01: the grade gate reads Grade v3

Since [PR 865](https://github.com/Putput12-JP/Vault-Fantasy/pull/865) the B+ gate reads Symmetric Grade v3 (with the opponent impact point), not v2 as frozen above. It stays on v3. Plays locked from 2027-01-01 are v3 plays and should be read apart from the v2 plays before them. Every prop passing the grade gate alone this season, before the edge, price and cap rules: v2 3,673-2,833 (-0.2% ROI), v3 4,331-3,440 (-0.6%); since Dec 10: v2 -1.5%, v3 -0.8%. No clear difference either way.

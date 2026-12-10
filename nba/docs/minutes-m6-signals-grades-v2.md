# NBA Minutes Model M6, Calibrated Closing Edge, 4 Clean Signals, and Symmetric Grade v2

**Registered:** 2026-12-10 (locked before the first live slate priced by this change)  
**Scope:** Live NBA prop minutes engine (`pricing.py`, `minutes_gbm.js`, `projections.template.html`), sportsbook Edge blend (`render_app.py`), Prop Signals (`build_prop_signals.py`, `props_board.js`), and Prop Grades (`build_prop_grades.py`, `props_board.js`).  
**One-line rollback:** Set `PROP_MIN_MODE = 'cap'` (or `'gp'`) in `nba/scripts/pricing.py` and `nba/ui/projections.template.html`, and restore `v2['blend_live']['book']` in `nba/scripts/render_app.py`.

---

## 1. What Changed (and Why)

A full chronological 2026-27 out-of-sample audit (`n = 6,049` played player-games; `n = 35,399` resolved closing props) identified four structural defects dragging down Player Prop accuracy, Edge, Signals, and Grades:

1. **Minutes Engine (`M6 = 80% GP2_soft50 + 20% v3`, replacing `GP + cap 3.0 + STRETCH_B`):**
   - `GP` used `minutes_gbm` (no confirmed starting five) rescaled hard to `ROTM['T'] = 239.67` via C3 `p_plays`, inflating `35+ min` starters by `+1.23` PTS and missing starter flips by `5.66` min MAE.
   - `M6` promotes the frozen `minutes_gp2_model.json` (which ingests serve-time Out/Doubtful/Inactive + confirmed starting five when posted, with LightGBM default-left missing handling pre-lineup), adds first-order Questionable-teammate weighting (`PROP_MIN_MAX_U = 4`, `GP2.q_plays`), applies dampened soft-normalization (`alpha = 0.50`, clamped `[0.92, 1.08]`), and blends `80% GP2_soft50 + 20% game_minutes_v3`. `STRETCH_B` is retired under `gp2_m6` (retained only under `'cap'` rollback).
   - **2026-27 OOS backtest (GP2 frozen on 2023–2026):** All Played MAE `4.419 → 4.241` (`-0.179`, `t = +6.92`), RMSE `5.686 → 5.436`, bias `+0.520 → +0.128`, `≥ 8m` misses `14.6% → 12.6%`, Starter Flips MAE `5.656 → 4.672` (`-0.984`, `t = +4.71`), High-Stretch MAE `5.126 → 4.371` (`-0.755`, `t = +4.62`). Raw closing prop lean win rate improved `52.38% → 53.26%`, with Overs flipping positive vs market (`-0.60% → +0.49%`).

2. **Sportsbook Edge Calibration (`75% Market + 25% Model`, `a = 0.0`):**
   - `prop_model_v2.json` `blend_live['book']` was fitted on 2024-25 opening lines with unconstrained intercept (`a = -0.04..-0.11`) and `wm + wp ≈ 1.15`, inverting sportsbook Edge out-of-sample.
   - Replaced in `render_app.py` `pricing_base()` with the zero-fit convex closing blend (`a = 0.0, wm = 0.75, wp = 0.25`). Kalshi blend is unchanged.
   - **2026-27 OOS backtest:** Monotonic Edge curve (`Edge ≥ 1%`: `+4.5%` VigROI; `Edge ≥ 2%`: `+12.6%` VigROI, `z = +3.9`; `Edge ≥ 3%`: `+16.4%` VigROI, `z = +3.3`).

3. **Prop Signals (`4 Clean Checks`: `market`, `matchup`, `minutes`, `form`):**
   - `opp` (`FGA / 3PA ±10%`) lost `-2.47` pts vs market on Overs across both season halves and was demoted to `CONTEXT = ('opp', 'move')`.
   - Counted checks are now strictly `('market', 'matchup', 'minutes', 'form')` using `M6` minutes.
   - Verdict tiers remain frozen (`strong`: `lv >= 3` and `k_for >= 3` and `k_against == 0`; `lean`: `k_for >= 2` and `k_for > k_against`; `against`: `k_against > k_for`; else `split`).
   - **2026-27 restated season:** Strictly monotonic `0/4 → 4/4` (`50.1% → 52.3% → 55.8% → 59.8% → 63.2%`).

4. **Prop Grade (`Symmetric Grade v2`, `|total| >= 7` for `A+`):**
   - Retired the Over-only `teammate_out` bonus (which caused live `A+` Overs to go `46-48` / `-8.3%` ROI after Nov 19 and starved Unders of top grades).
   - Replaced with 5 symmetric signed parts (`+` Over / `-` Under):
     - **Matchup (`±2`):** opponent rank vs position (`26–30: +2`, `21–25: +1`, `6–10: -1`, `1–5: -2`).
     - **Projection (`±1..3`):** M6 Props Sim level (`L1/L2: ±1`, `L3: ±2`, `L4: ±3`).
     - **Minutes (`±1..2`):** M6 vs last 5 avg (`±2 min: ±1`, `±5 min: ±2`).
     - **Form L10 (`±1`):** hit rate over line in last 10 games (`≥ 70%: +1`, `≤ 30%: -1`).
     - **Context:** confirmed starter flip (`+1` newly starting with prior starter rate `< 35%`, `-1` newly benched with prior starter rate `> 65%`, min 5 games) and mid-favorite under (`-1` when team spread is `-4.5` to `-8.5`).
   - Cuts unchanged: `7+ → A+`, `6 → A`, `5 → A-`, `4 → B+`, `3 → B`, `2 → C`, `0–1 → D`.
   - Added two Prop Board quick-filter presets: **Top Plays (`A- & Edge 1%+`)** and **High Edge (`2%+`)**.

5. **Sharp Money V2 Compatibility:**
   - Pre-registered Sharp Money V2 rules (`nba-sig5`, `nba-reb-a`, `nba-ast-a` in `prop_rules.py` and `sharp-money/v2/gates.js`) retain their frozen definitions (`SIG5_CHECKS` and `points_v1`) so ongoing Sharp Money V2 forward tests are unaffected.

---

## 2. Frozen Forward Test (Starts `2026-12-10`)

- **Forward-freeze date:** `2026-12-10` (`SIG_FWD = '2026-12-10'`, `GR_FWD = '2026-12-10'`).
- **Minimum read gate:** At least **21 calendar days** (`>= 2026-12-31`) AND:
  - `>= 1,000` resolved regular-season played player-games with logged `M6` (slot 14) vs `GP` (slot 10), AND
  - `>= 500` resolved `Top Plays` (`Grade v2 A+/A/A-` and `CalEdge >= 1%`) or `>= 300` `High Edge >= 2%` closing props.
- **Pass criteria:**
  1. **Minutes (`M6` vs `GP`):** Lower overall MAE and lower `35+ min` starter absolute bias than `GP` (slot 10) on the same live games.
  2. **Calibrated Edge:** Positive closing `vs market` (`> 0`) and positive flat-vig ROI on `Edge >= 2%` and `Top Plays (A- & Edge 1%+)`.
  3. **Signals (4 checks) & Grade v2:** Monotonic win rate (`3+/4 > 2/4 > 0–1/4` and `A+/A/A- > C/D`), with `A+` + `A` positive vs no-vig market (`> 0`).
- **Rollback rule:** If after the minimum gate `M6` trails `GP` in live MAE by `> 0.10` min, or `Top Plays (A- & Edge 1%+)` is negative vs no-vig market (`< -1.0` pts), flip `PROP_MIN_MODE` back to `'cap'` in `pricing.py` and `projections.template.html`.

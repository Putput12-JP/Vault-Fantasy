# NBA Game Picks V3: Market-Anchored Ratings, Execution Fixes, and Honest Tiers

Written 2026-12-26. Follows `docs/game-picks.md` and `docs/game-pick-lock.md`.
Cutover: `LOCK_V2_FROM = '2026-12-26'` (`nba/scripts/game_pick_record.py`, `nba/ui/projections.template.html`).
Frozen V2 comparison shadow: `nba/data/game_picks_v2_archive.json` (458 games, Oct 20 to Dec 25).

## 1. What changed

### Model & data
- **Market-anchored rating updates (`K = 0.07`, `MKT_W = 0.50` in `nba/data/game_model.json`, `nba/scripts/build_game_model.py`, `nba/scripts/build_model_state.py`):**
  - Strictly walk-forward: after each finished regular-season game, team ratings `R[home]` / `R[away]` update toward a 50/50 blend of actual score margin and that finished game's closing spread (`target = 0.5 * actual_margin + 0.5 * (-close_spread)`), using only past closing spreads from `nba/data/game_ctx.json` / `nba/data/game_picks.json` (never tonight's line).
  - Multi-season out-of-sample validation with full hoopR box scores & oracle absences (`n = 1,694` regular-season games across 2025–26 and 2026–27):
    - **2025–26 (`n = 1,236`):** Margin MAE `11.057 -> 11.017` (`t = +1.70`), Brier `0.1997 -> 0.1981`, `5+` pt outliers `69 -> 37` (`-46%`).
    - **2026–27 (`n = 458`):** Margin MAE `11.204 -> 11.148` (`t = +1.81`), Brier `0.2156 -> 0.2141`, `5+` pt outliers `18 -> 14` (`-22%`).
    - **Pooled (`n = 1,694`):** Margin MAE **`t = +2.31`**, Straight-Up winner accuracy **`68.0% -> 68.5%`** (vs Market Favorite `68.3%`).
    - Eliminates multi-week rating drift (e.g. `R['DEN']` updated from `+1.54` to `+2.44`, cutting false fades).
- **BetMGM Action Network main-line ingest fix (`nba/scripts/snapshot.py` `_an_select_main`):**
  - Action Network began returning unlabeled BetMGM alt spreads (`+290/-425`) alongside the main spread, overwriting the main spread before `prop_board.py` wiped alt lines — leaving BetMGM at `0/24` spreads live despite offering the best US spread on ~21% of December games on `book_tape`.
  - `_an_select_main` now selects the single most-balanced main-priced pair per book for spreads and totals, matching Pinnacle's balanced-line selection.
- **NBA-calibrated line-shopping math & zero-edge shopping (`nba/scripts/game_pick_record.py` `best_line`, `nba/ui/projections.template.html` `gpBestLine`):**
  - Changed the juice-to-points constant from `23.0` (`0.5 pt ≈ 10 cents`, `-110 -> -120`) to **`NBA_JUICE_PTS = 35.0`** (`0.5 pt ≈ 6–7 cents`, derived from `sd_margin = 13.15` where 0.5 pt is worth ~1.4–1.5% win probability). Stops overpaying `-118/-120` juice for half-point hooks.
  - When the reference spread agrees exactly with the model (`edge == 0`), `best_line` now checks `SHOP_BOOKS` for a better main spread before returning no pick.
- **Companion exchange & Pinnacle metadata (`px_meta` in `game_picks_backfill.json` and `game_picks.json`):**
  - Preserves `G.COLS` unchanged for full backward compatibility with `nba-data:gpicks/*.json`, while storing recorded lock-time Novig taker asks and Pinnacle reference lines (`458/458` games).

### UI
- **Honest Spread gap tiers:** Replaced inverted Spread `A/B/C` letter grades (`5+` pts was badged `A` despite winning 47.3% over 2,641 historical games and 0–6 live in Dec 10–25) with **Tight** (`<2 pts`), **2–5** pts, and **! 5+** Outlier caution. Removed `#1–#3` rank badges from spread disagreements (kept on calibrated Winner probabilities) and updated Summary's "Top spread pick" to prefer non-outlier (`<5 pt`) games.
- **US Books vs US + Novig venue toggle:** Added `#tgameven` on Track Record and a Novig comparison line in the hero card so users can compare 5-book US retail execution against recorded Novig taker asks side by side.
- **Pinnacle-priced Value ML breakdown:** Added a Units column and `Value ML (Pinnacle EV > −1.5%)` vs `Vig-heavy ML (≤ −1.5%)` rows to Track Record's Winner table.

## 2. Old vs New (2026–27 Season, Oct 20 to Dec 25, `n = 458`)

| Metric | Old (V2 Archive) | New (V3 Rebuilt) | Delta |
|---|---:|---:|---:|
| **ATS (US 5 Books)** | 238–217 (52.3%), **−0.91u** (−0.20%) | **243–213 (53.3%), +9.15u (+2.01%)** | **+10.06u** |
| **ATS (Dec 10–25 window, `n = 116`)** | 66–50 (56.9%), +9.93u | **68–47 (59.1%), +15.21u** | **+5.28u** |
| **ATS (US + Novig taker ask)** | — | **242–214 (53.1%), +21.25u (+4.66%)** | +12.10u vs US5 |
| **ATS Tight (`<2` pts)** | 147–112 (56.8%), +22.26u | **163–126 (56.4%), +24.27u** | +2.01u |
| **ATS Moderate (`2–5` pts)** | 83–94 (46.9%), −19.47u | **72–79 (47.7%), −14.36u** | +5.11u |
| **ATS Outlier (`5+` pts)** | 8–11 (42.1%), −3.70u | **8–8 (50.0%), −0.76u** | +2.94u |
| **Margin MAE** | 11.194 | **11.141** | **−0.053 pts** |
| **Winner SU (US 5 Books)** | 298–159 (65.2%), −19.49u | 297–160 (65.0%), −19.81u | −0.32u |
| **Winner Brier** | 0.2154 | **0.2139** | **−0.0015** |
| **Winner (US + Novig taker ask)** | — | 297–160 (65.0%), **−10.68u (−2.34%)** | +9.13u vs US5 |
| **Value ML (`Pin EV > −1.5%`, `n = 54`)** | — | **34–20 (63.0%), +5.34u** | vs −25.15u vig-heavy |

## 3. Flagged for Close Monitoring (Forward V3 starts 2026-12-26)

All 458 rows above are walk-forward rebuilt against the recorded tape (`src = bf`, oracle absences at lock); **clean forward V3 live sample is `n = 0` as of 2026-12-26**. Additionally, 2026–27 had an underdog tailwind (`Always DOG` went 53.9% over Oct 20–Dec 25). Every improved slice is flagged for close monitoring until it reaches 100+ clean forward live picks from `2026-12-26`:
- **ATS US 5 Books overall:** `243–213, +9.15u` (`n = 456` rebuilt; `0` live V3)
- **ATS Tight (`<2` pts):** `163–126, +24.27u` (`n = 289` rebuilt; `0` live V3)
- **ATS US + Novig:** `242–214, +21.25u` (`n = 456` rebuilt; `0` live V3)
- **Value ML (`Pinnacle EV > −1.5%`):** `34–20, +5.34u` (`n = 54` rebuilt, under 100-pick bar; `0` live V3)
- **Winner A (`75%+`):** `80–13, +2.18u` (`n = 93` rebuilt, under 100-pick bar; `0` live V3)

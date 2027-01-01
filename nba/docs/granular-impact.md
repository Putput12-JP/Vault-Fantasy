# Granular 10-Man Player Impact Decomposition

Built 2027-01-01 from free ESPN play-by-play via hoopR (`nba/raw/hoopr/pbp_<season>.csv` and `player_box_<season>.csv`). No optical tracking or NBA.com API access is required.

- **Code:** [`nba/scripts/build_granular_impact.py`](../scripts/build_granular_impact.py)
- **Output:** [`nba/data/granular_impact.json`](../data/granular_impact.json) (552 KB, 871 players, 2023–24 through 2026–27 as of 2026-12-31)
- **Tests:** [`tests/test_granular_impact.py`](../../tests/test_granular_impact.py)

## Method

1. **Simultaneous 10-man lineup stints.** Period-start lineups and substitution repairs follow the validated parser in [`v4_f2_lineups.py`](../scripts/v4_f2_lineups.py) (99.3–99.6% of player-games within 1 minute of the box score), replayed chronologically for both teams simultaneously so every event carries exact `(off_5, def_5, is_home)` lineups. Non-5v5 anomalies are skipped and counted (`0.04%–0.30%` of events across 2024–27).
2. **Play-ending 7-outcome multinomial (softmax).** Every play-ending event (`FGA + FT_trip + TOV`) falls into one mutually exclusive category:
   - `rim` (`<= 6.0 ft`, matching NBA's rim-defense zone), `smid` (`6–14 ft` 2PT), `lmid` (`> 14 ft` 2PT), `c3` (corner 3, `y <= 8.5 ft`), `ab3` (above-the-break 3), `ft_trip` (non-and-1 shooting/flagrant/clear-path trips; technical FTs and and-1 `1 of 1` FTs are not double-counted), and `tov` (all turnover types including `Traveling`).
   - Fitted with L2-regularized multinomial logistic regression (`L-BFGS-B` with unpenalized intercept and home-court term). Player deltas $\text{softmax}(\mu + \beta_p) - \text{softmax}(\mu)$ sum identically to `0.00%`, naturally capturing rim-deterrence spillover into above-the-break 3s.
3. **Conditional efficiency & glass (5 Bernoulli logistic models).**
   - `rim_fg`, `smid_fg`, `lmid_fg`, `fg3`, and `orb` (live rebounds after missed FGs or missed final FTs only; dead-ball team rebounds after missed non-final FTs like `1 of 2` are excluded).
   - `def.ft_fg` is locked to `0.00%` by construction (exogenous luck).
4. **Per-factor, per-side regularization.** Each factor tunes separate `(lam_off, lam_def)` via game-grouped 3-fold cross-validation on held-out log-loss. Noisy defensive skills (such as opponent 3PT FG%) automatically receive heavy regularization and shrink near zero, while real signals (rim contest, rim deterrence, glass, forced turnovers) retain full separation.
5. **Structural pts/100 synthesis.** Combines the 7 play frequencies, 4 shooting FG% models, live ORB%, and league FT/and-1 constants via the exact possession identity $\text{ORtg} = 100 \cdot (\text{Pts/Play}) / (1 - p_{\text{miss}} \cdot \text{ORB\%})$ to produce decomposed `off`, `def`, and `net` pts/100 plus marginal component attributions (`d_rim_contest`, `d_shot_mix_tov`, `d_glass`, `o_shoot`, `o_shot_mix_tov`, `o_glass`).

## Out-of-Sample Holdout Validation (Fit 2023–25 → Test 2025–26)

Fit strictly on 2023–24 (`w=0.75`) and 2024–25 (`w=1.0`, 126,375 stints across 2,466 games), then evaluated out of sample on the full unseen 2025–26 regular season (1,234 games, 68,289 stints, 279,220 plays). Baseline is intercept + home-court fit on train (zero player effects).

| Model | Unseen 2025–26 Events | Test Log-Loss | Baseline Log-Loss | OOS Gain |
|---|---|---|---|---|
| 7-outcome play softmax | 279,220 plays | 1.804621 | 1.814361 | **+97.39 bps** |
| Live `orb`% | 121,603 rebounds | 0.606542 | 0.609807 | **+32.66 bps** |
| `rim_fg`% (`<= 6 ft`) | 75,463 shots | 0.656784 | 0.658224 | **+14.40 bps** |
| `smid_fg`% (`6–14 ft`) | 35,384 shots | 0.685456 | 0.686566 | **+11.10 bps** |
| `lmid_fg`% (`> 14 ft` 2PT) | 17,128 shots | 0.678075 | 0.678417 | **+3.42 bps** |
| `fg3`% (all 3PT) | 90,901 shots | 0.652868 | 0.653102 | **+2.34 bps** |

All 6 models beat the constant + home-court baseline out of sample. On `fg3`, CV automatically set `lam_off = 1,000` vs. `lam_def = 12,000`, shrinking defensive 3PT FG% SD to `0.04%` while preserving real offensive 3PT shooting signal.

## 4-Season Production Fit (2023–24 through 2026–27, `decay=0.75`)

4,206 regular-season games through `2026-12-31`, 224,481 stints, 871 players. Game-grouped 3-fold CV log-loss gains: softmax `+169.79 bps`, `orb +40.59 bps`, `rim_fg +21.92 bps`, `smid_fg +13.81 bps`, `lmid_fg +8.13 bps`, `fg3 +2.98 bps`.

### Defense Factor Distribution (470 qualified players, `>= 2,500` defensive plays)

| Opponent Event (Defense) | League Base | Player SD | 5th → 95th Pct | Min / Max |
|---|---:|---:|---:|---:|
| Opp Rim FG% (*Rim Contest*) | 61.82% | 0.86% | -1.60% to +1.29% | -3.27% / +2.21% |
| Opp ORB% Allowed (*Def Glass*) | 30.19% | 0.82% | -1.36% to +1.22% | -3.63% / +2.06% |
| Opp Rim Freq% (*Rim Deterrence*) | 26.70% | 1.23% | -2.22% to +1.80% | -3.98% / +3.41% |
| Opp AB-3 Freq% (*Softmax Spillover*) | 24.39% | 1.07% | -1.53% to +2.04% | -2.47% / +3.66% |
| Opp TOV% (*Forced TOV*) | 13.70% | 0.67% | -0.95% to +1.23% | -1.71% / +2.89% |
| Opp SMid FG% (`6–14 ft`) | 43.15% | 0.25% | -0.40% to +0.42% | -0.91% / +0.83% |
| Opp LMid FG% (`> 14 ft` 2PT) | 40.63% | 0.45% | -0.70% to +0.70% | -2.03% / +1.94% |
| Opp C3 Freq% | 8.26% | 0.38% | -0.61% to +0.60% | -1.15% / +1.33% |
| Opp FT-Trip Freq% | 8.76% | 0.47% | -0.95% to +0.66% | -1.55% / +1.43% |
| Opp 3PT FG% (*Null Factor*) | 35.18% | 0.10% | -0.17% to +0.16% | -0.30% / +0.26% |
| Opp FT FG% (*Exogenous Luck*) | 77.50% | 0.00% | +0.00% to +0.00% | +0.00% / +0.00% |

### Face Validity Leaders (qualified `>= 2,500` defensive plays)

- **Rim Contest (`Opp Rim FG%`):** Chet Holmgren (`-3.27%`), Victor Wembanyama (`-3.07%`), Isaiah Stewart (`-2.82%`), Rudy Gobert (`-2.57%`), Neemias Queta (`-2.44%`), Walker Kessler (`-2.33%`), Daniel Gafford (`-2.27%`), Jaren Jackson Jr. (`-2.21%`)
- **Rim Deterrence (`Opp Rim Freq%`):** Dylan Cardwell (`-3.98%`), Neemias Queta (`-3.93%`), Victor Wembanyama (`-3.90%`, `+3.66%` AB-3 spillover), Donovan Clingan (`-3.89%`), Zach Edey (`-3.56%`), Jonas Valanciunas (`-3.45%`), Draymond Green (`-3.39%`)
- **Defensive Glass (`Opp ORB%`):** Jusuf Nurkic (`-3.63%`), Zach Edey (`-3.43%`), Ivica Zubac (`-2.79%`), Domantas Sabonis (`-2.61%`), Jonas Valanciunas (`-2.57%`), Bam Adebayo (`-2.44%`), Nikola Jokic (`-2.36%`), Victor Wembanyama (`-2.33%`)
- **Forced Turnovers (`Opp TOV%`):** Matisse Thybulle (`+2.89%`), Alex Caruso (`+2.49%`), Herbert Jones (`+2.15%`), Kris Dunn (`+2.14%`), Ronald Holland II (`+1.92%`), Dru Smith (`+1.91%`), Dyson Daniels (`+1.87%`)
- **Offensive Glass (`Off ORB%`):** Steven Adams (`+11.79%`, `oGlass +7.14 pts/100`), Moussa Diabate (`+9.21%`), Andre Drummond (`+8.25%`), Day'Ron Sharpe (`+8.07%`), Mitchell Robinson (`+7.70%`), Donovan Clingan (`+6.67%`), Zach Edey (`+6.08%`)
- **Net Structural Impact (`pts/100`):** Nikola Jokic (`+7.64`), Giannis Antetokounmpo (`+7.52`), Victor Wembanyama (`+6.87`), Neemias Queta (`+6.28`), Alex Caruso (`+6.25`), Dyson Daniels (`+6.00`), Shai Gilgeous-Alexander (`+5.74`), Steven Adams (`+5.58`), Jonathan Isaac (`+5.44`), Donovan Mitchell (`+5.35`)

## NBA Props Integration (Projections, Signals, Grades)

Wired end-to-end across [`granular_props.py`](../scripts/granular_props.py), [`build_granular_terms.py`](../scripts/build_granular_terms.py), [`pricing.py`](../scripts/pricing.py), [`build_prop_signals.py`](../scripts/build_prop_signals.py), [`build_prop_grades.py`](../scripts/build_prop_grades.py), [`prop_rules.py`](../scripts/prop_rules.py), [`projections.template.html`](../ui/projections.template.html), and [`props_board.js`](../ui/props_board.js).

- **Active-lineup 5-man opponent environment (`opp_env`):** Weights each active opponent player's defensive and offensive impact vectors by projected minutes (rebalancing Out/Doubtful/Inactive minutes identically in Python and JS via Minutes Lab rules) and subtracts the active 30-team baseline (`env_mean`, unsupervised) so an average 2026–27 opponent centers at `0.00%`. Reprices automatically when a key defender sits or minutes are edited.
- **Exact Python/JS parity:** [`check_granular_js_parity.py`](../scripts/check_granular_js_parity.py) verifies `7,200` player × opponent (full + star-out) × stat checks to `1e-9` (`0` mismatches).

### Fixes, 2027-01-01

- **Look-ahead.** The Signals check and the Grade point for past nights were computed from ratings that had already seen those games, and from who played that night. Each settled prop now has a stored lock-time value: `data/prop_impact_pit.json` through 2026-12-31 (`freeze_prop_impact.py`: ratings from earlier games, that morning's rotation, injuries known at the lock) and the recorder's own `gi` field after that (`lean_record.py`). A night with neither has no impact check. Edge over the no-vig market this season: +1.71 points before, **+0.96 points** (standard error 0.59, n 19,219) without the leak.
- **Double count.** Slopes were fit on a baseline with no opponent term, then added to a projection that already has one. The fit now includes it at the live stacker weight. Old to new: pts 0.4876 to 0.3466, reb 0.2835 to 0.2192, ast 0.7753 to 0.4180, 3pm 0.2339 to 0 (fails the keep rule, out-of-sample t 1.15). stl, blk and tov have no opponent term live and did not change. On this season's logged projections the new slopes beat the old ones on squared error: pts t +3.0, ast t +2.3, 3pm t +2.2, reb t +0.1. Against no term at all they are not yet proven (pts t -1.3, ast t -0.8, reb t +1.2 over the season; positive for pts and ast since Dec 24, about 600 props each).
- **One rotation.** The recorder gave players with no projected minutes last season's minutes (Washington summed to 405 minutes), and the page kept Doubtful players that the recorder removed. Both now use `min0` only and drop Out, Doubtful and Inactive.
- **Off switch.** `enabled: false` in `granular_terms.json` now also removes the Signals check and the Grade point.
- **Tracking.** The recorder logs the index (`gi`) and the projection term (`gt`), so `mu - gt` is the projection without it.

The tables below are the original fit; `granular_terms.json` holds the current one.

### 1. Out-of-Sample Prop Projection Slopes ([`granular_terms.json`](../data/granular_terms.json))

Fit strictly on 2024–25 box scores using a 2023–24 impact prior, then evaluated out of sample on unseen 2025–26 box scores using a 2023–25 prior with unsupervised feature-SD scaling (`sd_fit / sd_oos * 0.75`) and `clip = [0.85, 1.15]`. All 7 atomic stats beat baseline RMSE out of sample and outperformed random-opponent placebo controls:

| Stat | Calibrated `beta` | OOS RMSE Gain | OOS `t`-stat | Random-Opp Placebo `t` | Signal / Grade Cut (`0.80 SD`) |
|---|---:|---:|---:|---:|---:|
| `pts` | `+0.4876` | `+0.088%` | `+2.50` | `-4.86` | `±0.0329` |
| `reb` | `+0.2835` | `+0.287%` | `+6.82` | `-0.10` | `±0.0521` |
| `ast` | `+0.7753` | `+0.188%` | `+3.55` | `-4.24` | `±0.0306` |
| `3pm` | `+0.2339` | `+0.023%` | `+1.69` | `-0.95` | `±0.0382` |
| `stl` | `+0.4521` | `+0.215%` | `+7.42` | `-1.73` | `±0.0573` |
| `blk` | `+0.3751` | `+0.105%` | `+2.76` | `-1.07` | `±0.0757` |
| `tov` | `+0.5790` | `+0.266%` | `+4.98` | `-3.70` | `±0.0620` |

### 2. Signals (5 Counted Checks) & Symmetric Grade v3 (6 Signed Parts)

- **Strict OOS standalone check (2024–26 prior only, zero 2026–27 games) on 67 settled 2026–27 nights:** `n=14,467`, `51.28%` vs `49.99%` no-vig market (**`+1.28 pts`**, SE `0.67`, positive across 8 of 8 markets).
- **Rebuilt centered 4-season `impact` check (`2026-10-22` → `2026-12-31`, in-sample):** `n=19,368`, `51.77%` vs `50.06%` (**`+1.71 pts`**; Over `+0.94 pts` on `n=8,685`, Under `+2.34 pts` on `n=10,683`).
- **Signals Tiers (Old 4-check → New 5-check, `n=45,650`, forward test frozen `2027-01-01`):**
  - `Strong`: `n=1,676`, `+2.16 pts`, `-1.57%` ROI (`-21.64u`) → **`n=2,269`, `+2.71 pts`, `-0.73%` ROI (`-13.94u`)**
  - `Lean`: `n=14,018`, `+1.54 pts`, `-2.58%` ROI (`-311.81u`) → **`n=16,485`, `+2.04 pts`, `-1.65%` ROI (`-238.23u`)**
  - `Split`: `n=20,987`, `+0.69 pts` → **`n=16,651`, `+0.24 pts`**
  - `Against`: `n=8,969`, `-0.69 pts` → **`n=10,245`, `-1.00 pts`**
- **Symmetric Grade v3 (`gi ∈ {-1, 0, +1}`, Old Grade v2 → New Grade v3, `n=44,647`, forward test frozen `2027-01-01`):**
  - `A+`: `n=233`, `66.95%` (`+10.08 pts`, `+14.25%` ROI, `+29.49u`) → **`n=469`, `66.10%` (`+10.22 pts`, `+12.03%` ROI, `+50.53u`)**
  - `A`: `n=797`, `59.35%` (`+3.66 pts`, `+0.83%` ROI, `+5.76u`) → **`n=1,055`, `56.02%` (`+0.93 pts`, `-2.94%` ROI, `-27.08u`)**
  - `A-`: `n=1,996`, `57.62%` (`+3.29 pts`, `+1.31%` ROI, `+22.72u`) → **`n=2,459`, `58.07%` (`+4.55 pts`, `+3.38%` ROI, `+72.76u`)**
  - `B+`: `n=4,421`, `54.65%` (`+1.73 pts`) → **`n=4,944`, `53.40%` (`+0.94 pts`)**
  - `B`: `n=7,897`, `53.86%` (`+2.00 pts`) → **`n=7,717`, `54.93%` (`+3.23 pts`, `+0.57%` ROI)**
  - `_mkt65` 7-preset union: `n=956`, `65.59%`, `+14.98%` ROI (`+141.30u`) → **`n=1,586`, `60.34%`, `+7.95%` ROI (`+125.25u`)** (forward: `n=264`, `-8.69%` ROI / `-22.94u` → **`n=427`, `56.21%`, `+1.04%` ROI / `+4.44u`**).

## Usage & Limitations

```bash
# Fast rebuild with CV-tuned lambdas (~15 s once PBP is cached):
nba/.venv/bin/python nba/scripts/build_granular_impact.py --seasons 2024 2025 2026 2027 --decay 0.75 --no-cv --out nba/data/granular_impact.json

# Full re-tune of per-factor lambdas via 3-fold game-grouped CV (~8 min) + holdout check:
nba/.venv/bin/python nba/scripts/build_granular_impact.py --seasons 2024 2025 --test 2026

# Re-calibrate OOS prop slopes and verify 1e-9 Python/JS parity:
nba/.venv/bin/python nba/scripts/build_granular_terms.py
python3 nba/scripts/check_granular_js_parity.py
```

- **Forward-test monitoring (`2027-01-01`):** Projection slopes were validated out of sample on 2025–26 box scores and the standalone `impact` check passed strictly out of sample on 2026–27 leans, but the 5-check Signals and Grade v3 combinations were rebuilt over the 2026–27 season and begin their clean forward test on `2027-01-01`. Independent kill switch: set `"enabled": false` in `nba/data/granular_terms.json`.
- **No optical tracking or Synergy play types.** Estimates are purely on-court regularized impact (10-man stint attribution), not closest-defender tracking or play-type tagging.
- **Regular season only, no garbage-time strip.** Live-ball team rebounds (e.g. blocked or deflected misses out of bounds) are included in `orb`/`drb`, which puts league `orb` base at `30.2%` vs. player-only box `26.0%`.

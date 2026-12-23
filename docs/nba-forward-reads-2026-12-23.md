# NBA Pre-Registered Forward-Test Reads (Closeout: 2026-12-23)

Formal read of every NBA pre-registered forward test whose date and minimum sample bar were met on or before **2026-12-23**.

- **Scope:** Read and closeout only. No live model weights, slopes, gates, prices, records, or UI cards are changed in this PR. Any follow-up demotion or removal requires its own separate PR per each registration.
- **No early peeks:** Active tests that have not yet met their registered read date or minimum sample size are listed in Section 3 with sample counts only (no verdicts or outcome numbers).

---

## 1. Summary of Completed Forward Reads (2026-12-23)

| Test | Registration | Read Due / Bar | Forward Sample | Key Result | Verdict | Registered Next Action |
|---|---|---|---|---|---|---|
| **Live shot matchup (3PM, AST, PTS, REB)** | `nba/docs/matchup-live.md` | 500 rows & 25 nights/stat | 23,268–44,233 rows, 54–55 nights | 3PM `-0.0031` (t `-1.77`), **AST `-0.0161` (t `-3.17`)**, PTS `-0.0102` (t `-1.23`), REB `-0.0013` (t `-1.58`) | **DEMOTE (all 4)** | Separate PR: set matchup slopes to `0` (`ast` also crossed `-2.5` early-stop) |
| **Extra-stat matchup (STL, TOV)** | `nba/docs/matchup-extras-wiring.md` | 500 rows & 25 nights/stat | 8,579 rows, 55 nights each | STL `+0.00072` (t `+0.98`), TOV `+0.00032` (t `+0.26`) vs `t >= 1.65` bar | **DEMOTE (both)** | Separate PR: set `stl`/`tov` matchup slopes to `0` |
| **Signals & Prop Grades (refit + capped min)** | `nba/docs/signals-grades-forward-read.md` | `2026-12-22` & 3,000+ props | 13,338 graded props (`2026-12-01..22`) | `A+`/`A`: `n=371`, 59.0% vs 55.7% exp (`+3.3` pts, `z=1.1`, `+8.7u`); `4+|0`: `n=79` (`<100` min), `+5.3` pts, `z=0.9`, `+1.9u` | **INCONCLUSIVE** (`A+`/`A`); **reported only** (`4+|0`) | No change (leave cuts/tiers as-is) |
| **Edge rules (R1/R2/R3)** | `docs/nba-edge-rules-prereg.md` | `2026-12-10` (`2026-11-19..12-09`) | 54,065 shadow bets | R1 `12%+` `-3.0%` vs ctrl `-5.3%` (flipped); R2 `both` `-6.2%` vs ctrl `-4.9%` (flipped); R3 `n=829 < 1,500`, `+5.9%` (flipped) | **R1 FAIL, R2 FAIL, R3 INCONCLUSIVE** | No change to edge caps or gates |
| **Closing-line shadow (`clv_shadow`)** | `nba/docs/clv-shadow.md` | 500 props & 30 games (`>= 2026-10-30`) | 9,833 free props, 369 games | CLV `+0.49` pts (`+0.00489`, SE `0.00033`, **`z = 15.0`**), positive in all 4 stats | **WORKS** | Confirmed: market moves toward minutes model |
| **Overs cohorts (`O1`/`O2`/`O3`/`U1`)** | `nba/docs/overs-cohorts.md` | `2026-11-23` & 300 rows / 100 games | 1,455–7,754 rows, 352–391 games | O1 `58.65%` (`+0.45%` u/priced); O2 `55.42%` (`-4.22%`); O3 `48.23%` (`-4.16%`); U1 `63.57%` (`+3.03%`) | **O1/O2/U1 WORKS (hit rate); O3 FAILS** | Tracked cohorts only (note O2 loses on real prices) |
| **Favorite unders** | `nba/docs/fav-unders.md` | `2026-12-01` & 60 team-games (`>= 2026-11-04`) | 462 props, 107 team-games | `251-211` (`54.3%`), `+17.75u`, ROI `+3.84% ± 8.81%` (`z = +0.85 < 2.0`), close EV **`-3.50%`** (`n=457`) | **NO-GO** | Separate PR: remove `Fav under` watch list from Summary page |
| **Near-exact side pockets (4 pockets)** | `nba/docs/near-edge-forward-prereg.md` | `2026-12-01` (`2026-11-03..12-01`) | 271–2,838 props (`415–4,848` thru Dec 22) | Dec 1 no-vig ROI: `3pm_o_books` `+2.63%`, `ast_u_books` `+1.83%`, `reb_gap_1_2` `-12.24%`, `starter_u` `-0.22%` (all `< +4.5%` bar & 90% Wilson lo `<` BE) | **FAIL (all 4)** | Drop all 4 pockets (none becomes a bet rule) |
| **Exchange depth (`p_dep`)** | `nba/docs/exchange-depth-prereg.md` | `2026-12-07` & 100 graded alerts | 3,268 CLV-graded alerts, 35 days (`2026-11-16..12-22`) | Mean CLV **`-0.143` pts** (`day_t = -2.60`, `46.7%` pos); H1 `-0.171` (`t=-2.33`), H2 `-0.112` (`t=-1.31`) | **FAIL** | Keep off UI; do not promote |
| **Novig prop steam (`p_nov`)** | `nba/docs/steam-chaser-prereg.md` | 100 graded alerts | 814 CLV-graded alerts, 52 days (`2026-10-30..12-23`) | Mean CLV **`-0.95` pts** (`37.0%` positive) | **FAIL** | Keep context-only / consider retiring alert |
| **Novig paper trading (unfiltered 3% maker)** | `nba/docs/experiment-log.md` §9 | 100 `thru` fills | 2,715 `thru` fills, 60 days (`$13,575` staked) | `-5.34%` ROI (`z=-2.39`) at 2% fee; **`-4.42%` ROI** (`±4.43%`, `z=-1.95`) at Novig's real **0% maker fee** | **FAIL** | Confirms unfiltered board loses money; keep live bot strictly filtered to registered rules |
| **Minutes GBM shadow** | `nba/docs/experiment-log.md` §8 | 3,000 player-games & 20 days | 9,282 player-games, 61 days | `v2` MAE `4.761` -> `gbm` MAE `4.496` (`+0.265` min, **`day_t = +6.33`**), `miss8` `1,639 -> 1,431` | **PASS** | Already promoted/superseded by GP & M6 (`gp2`: `4.198` MAE over `3,006` rows / `22` days) |
| **Rotation-aware minutes C3 shadow** | `nba/docs/rotation-minutes-shadow.md` | `2026-12-15` & 150 games / 3,000 rows | 8,589 player-games, 55 days | Overall MAE `4.634 -> 4.572` (`+0.062`, `day_t=+2.81`), but fails top-8 pool bias `±0.5` bar: `size<=12` `+0.670` (`n=2,791`), `size>=15` `+1.050` (`n=460`) | **FAIL** | Do not ship; superseded by GP2 / M6 minutes |

---

## 2. Detailed Output Artifacts Saved in This PR

- `nba/data/matchup_forward.json` — generated by `python3 nba/scripts/score_matchup_forward.py read`
- `nba/data/xstat_forward.json` — generated by `python3 nba/scripts/score_xstat_forward.py read`
- `nba/data/overs_cohorts.json` — generated by `python3 nba/scripts/score_overs_cohorts.py read`
- `nba/data/signals_forward_read.json` and `nba/docs/signals-grades-forward-read-results.md` — generated by `python3 nba/scripts/read_signals_forward.py --read`

### Edge Rules Pre-Reg Detail (`python3 scripts/nba_edge_rules_read.py --from 2026-11-19 --to 2026-12-09`)

| Group | Baseline (thru 2026-11-18) | Forward (`2026-11-19..12-09`) | Verdict |
|---|---|---|---|
| R1 `12%+` edge | `n=15,581`, `-6.2%` (±1.5), win `49.5%` | `n=7,171`, `-3.0%` (±2.2), win `50.0%` | **FAIL** (+2.3 pts *above* control; needed `<= -1.0` pt below) |
| R1 control (`3-12%`) | `n=78,910`, `-4.9%` (±0.7), win `51.3%` | `n=46,894`, `-5.3%` (±0.9), win `50.2%` | — |
| R2 `both` agree | `n=6,993`, `-3.8%` (±2.1), win `51.7%` | `n=4,217`, `-6.2%` (±2.8), win `49.9%` | **FAIL** (-1.3 pts *below* control; needed `>= +2.0` pts above) |
| R2 control (`gap`/`model`) | `n=87,498`, `-5.2%` (±0.7), win `50.9%` | `n=49,848`, `-4.9%` (±0.9), win `50.2%` | — |
| R3 down-rank cells `12%+` | `n=3,085`, `-13.5%` (±3.3), win `45.8%` | `n=829`, `+5.9%` (±6.8), win `54.4%` | **INCONCLUSIVE** (`n < 1,500`, opposite direction) |
| ALL bets | `n=94,491`, `-5.1%` (±0.6), win `51.0%` | `n=54,065`, `-5.0%` (±0.9), win `50.2%` | — |

---

## 3. Active Forward Tests Still Collecting (Not Read Early)

| Test | Registration | Read Gate | Current Progress (Counts Only) |
|---|---|---|---|
| **Exchange Book Gap (`novig` / `kalshi`)** | `nba/docs/exchange-book-gap-prereg.md` | `n >= 500` in Cohort A, 30+ games, 28+ days, neither control clears | `collecting`: Novig A `n=445/500` (36d); Kalshi A `n=219/500` (36d) |
| **NBA Pinnacle Total-Under Moves** | `docs/nba-pin-under-prereg.md` | 100 graded `under` games or end of regular season | `34 / 100` graded `under` games (`29` `over_control`) |
| **NBA M6 Edge (`nba-m6-edge`)** | `docs/nba-m6-edge-prereg.md` | `2027-02-01` | Active since `2026-12-10` |
| **NBA 7 Presets (`nba-7preset`)** | `docs/nba-7preset-prereg.md` | `2027-02-01` | Active since `2026-12-19` |
| **NBA 3 New Trial Presets** | `docs/nba-new-presets-prereg.md` | 100 settled forward plays each | Starts `2026-12-23` (`0-0`) |
| **Vault NBA GA4 Usage Tracking** | `docs/nba-usage-tracking.md` | 14 days after Nov 18 (due Dec 2) | Manual read in Firebase/GA4 console (`G-E2XHWWQDEQ`) |

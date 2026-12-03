# NFL joint Monte Carlo prop sim: Phase 1 backtest

**Recommendation: NO-GO.** On 7,130 out-of-sample props the sim loses to the market on Brier and log loss, loses
money at both opening and closing prices, and has negative price CLV. It also adds almost no information beyond the
market line. Details, caveats and what would change the answer are below.

Research only. Nothing here is wired into the site. Code is in `scripts/nfl_sim/`, outputs in `data/nfl_sim/`.

## 1. How props are projected, graded and tracked today

| Piece | Where | What it holds |
|---|---|---|
| Projection model | `scripts/build_prop_projections.py` -> `data/prop_model.json`, served by `prop-model.js` | volume x efficiency, normal/Poisson tail, isotonic calibration, in-season overlay, blend toward the vig-free market (`blend_w`) |
| Versioning | `data/prop_model_versions.json` | each published model with go-live time, so a prop is graded by the model live when it was first graded |
| 2026 ledger | `data/bet_results.json` (3,551 settled props, weeks 1-5) | per prop: `line_open/close`, `open_over/under`, `close_over/under`, `proj`, `p_model`, `p_market`, `grade`, `actual`, CLV fields |
| Scoreboards | `data/model_scoreboard.json`, `data/edge_scoreboard.json` | Vault vs market log loss / Brier, reliability |
| Exchange-vs-sharp play ledger | `origin/sharp-data:prop_plays.json` (written by `scripts/track-prop-plays.mjs`) | logged +EV calls at first sighting, settled flat 1u |
| Historical lines | `data/espn_prop_lines_2024.json`, `_2025.json` | ESPN BET open and close line plus both prices, 2024 W1-18 and 2025 W1-13 |
| Line snapshots | `data/prop_line_history.json` | 2026 snapshots per prop (open/cur, book prices) |

**Season record.** I could not reproduce 272-291 / -16.58u exactly. The closest ledger is `prop_plays.json` on the
`sharp-data` branch (all 2026 week 5, flat 1u at the called price): **274 W, 294 L, 11 void, 10 open, -17.23u on 568
graded**. That is consistent with a snapshot a handful of settled plays earlier (5 fewer graded plays, +2 W, +3 L
would move it by roughly the -0.65u gap). No file in the repo contains 272-291 or -16.58 literally. This record is
the exchange-price-vs-Pinnacle-fair strategy, a different object from the prop-level model scoreboard below.

**Vault model at the prop level (2026 W1-5, all markets, from `model_scoreboard.json`).** Vault's probabilities are
worse than the market's: close log loss 0.7009 vs 0.6871, Brier 0.2534 vs 0.2470, skill -2.0% (z = -3.25). Flat
betting the model's side: 51.1% at the close (-4.1% ROI, 3,528 bets), 52.5% at the open (-3.1% ROI).

## 2. What was built (Phase 1)

Pure free data: nflverse GitHub release CSVs (play-by-play, weekly player stats, snap counts, injuries, players
table) plus `nfldata/games.csv` for final scores. The `spread_line`, totals and moneyline columns are never loaded.
**Zero sportsbook inputs reach a projection.** Lines and prices are used only to price a probability the sim has
already produced.

Per game, 10,000 sims, both teams together (`scripts/nfl_sim/model.py`):

1. **Game level, shared draws:** one pace shock and one margin draw per sim feed both teams. Margin mean is an
   internal points-for/points-against proxy plus 2.0 home-field points (no spread). Team plays = blend of own
   pace and opponent pace allowed + shared + per-team noise. Pass rate = own + opponent-allowed tendency, shifted by
   a script term (gamma fitted on realised margin vs pass-rate residual from prior games only). Dropbacks, sacks,
   attempts, and targets (targets per attempt measured from prior games) follow; carries are the remaining plays.
2. **Roles:** target and carry shares are recency-weighted (half-life 5 team games) over the team's last 8 games.
   A game missed while on the injury report is skipped for regulars; any other missed game counts as zero. Games
   before a player's debut with the team are skipped.
3. **Allocation:** Dirichlet-multinomial (concentration kappa) of team targets and carries across the roster plus
   an "other" bucket.
4. **Efficiency:** catch rate, yards per reception and yards per carry are shrunk to position priors (45 targets,
   30 receptions, 70 carries of pseudo-data), with a Beta/lognormal draw per sim for parameter uncertainty and one
   shared team passing-efficiency shock. Receiving and rushing yards are gamma sums over the simulated event
   counts, with the gamma shape measured from play-by-play before the first test season.
5. **QB passing yards = sum of every simulated receiving yard on the team** times the QB's share of attempts.
   QBs whose starter status is unclear (share under 0.6) get no projection.
6. **Injuries:** players listed Out are removed. Their share is first redistributed to teammates by the average
   share gain those teammates historically showed in games the player missed (shrunk, n+2), and the remainder goes
   proportionally to same-position teammates (70%) and all teammates (30%). The share already absorbed by recent
   absences is not double counted.

Markets: receiving yards, rushing yards, receptions, passing yards. Dispersion (kappa = 50, shared efficiency
shock 0.06) was tuned once on **2023 weeks 8-12 only**, against box scores (`tune.py`, pinball loss), before any
backtested week. kappa sits at the edge of its grid but the surface is flat (score 0.1559 -> 0.1541 from 20 to 50).

## 3. Backtest design

* **Walk-forward.** For every week with stored lines, the state is rebuilt from games strictly before that week
  (team ratings, shares, efficiency, share-gain table, residual structure, priors). The week's own injury report
  (Out) is used because it is public before kickoff.
* **Props:** 12,599 priced and settled props: ESPN BET 2024 W1-18 and 2025 W1-13 (10,570, open and close prices) and the
  Vault 2026 ledger W1-5 (2,029, open and close). Markets: rec_yd 4,699, rec 4,939, rush_yd 2,125, pass_yd 836.
  Props whose player has no real role history (fewer than 2 appearances in the team's last 8 games) get no
  projection and are excluded, as do voided players (no box score row).
* **Pricing:** each prop is priced at its stored odds. Missing prices are assumed -110: **62 open and 76 close
  props** across the sample (about 0.5-1%; the 2026 ledger has gaps). The bet is the side with the higher EV
  under the sim's probability, placed only if EV >= theta.
* **Two price points.** "Open" is the first stored price (ESPN's first post, or the Vault first-seen price); it can
  be stale or soft, so it flatters a model. "Close" is the last price before kickoff and is the stricter test.
  The decision below rests on the close.
* **CLV:** price CLV is reported only where the line did not move (no-vig close probability of our side divided by
  the implied probability we paid, minus 1). The share of bets where the line moved toward or against us is also
  shown. 2026 closes are the last pregame snapshot, not necessarily a sharp close.
* **Validation gate.** The 36 weeks (18 in 2024; 13 in 2025; 5 in 2026) were split by calendar order. Theta was
  chosen on the first 18 weeks only (all of 2024: max in-sample ROI at close prices over a grid, n >= 100). The
  last 18 weeks (2025 W1-13 and 2026 W1-5) are out-of-sample.
* **GO criteria (fixed before reading the final run):** OOS ROI at close prices above 0 with the bootstrap 90% interval
  excluding it, positive OOS price CLV, and OOS log loss at least equal to the market's. Anything less is NO-GO.

## 4. Results

### 4.1 Probability quality (same props, same line, pushes dropped)

| Slice | n | Sim Brier | Market Brier | Sim log loss | Market log loss |
|---|---|---|---|---|---|
| Open, all | 12,599 | 0.2720 | 0.2451 | 0.7600 | 0.6832 |
| Open, in-sample | 5,469 | 0.2660 | 0.2420 | 0.7443 | 0.6769 |
| Open, **out-of-sample** | 7,130 | 0.2766 | 0.2475 | 0.7721 | 0.6880 |
| Close, all | 12,599 | 0.2761 | 0.2476 | 0.7684 | 0.6884 |
| Close, in-sample | 5,469 | 0.2723 | 0.2471 | 0.7552 | 0.6874 |
| Close, **out-of-sample** | 7,130 | 0.2790 | 0.2480 | 0.7785 | 0.6892 |

By market (close, all weeks), sim vs market log loss: rec 0.774 vs 0.683, rec_yd 0.764 vs 0.692, rush_yd 0.781 vs
0.691, pass_yd 0.725 vs 0.688. A coin flip scores 0.693, so the sim's probabilities are worse than 50/50 in log loss:
they are far too confident. The realised over-rate stays between 41% and 51% in every sim-probability bin (from 5% to 85% claimed): the confident calls are not more right than the timid ones.

### 4.2 Betting results (flat 1u at stored odds)

Chosen theta = **15% EV** (best in-sample ROI at close; every in-sample theta lost between 3.8% and 5.2%).

| Slice | Price | Bets | Hit | Units | ROI | ROI 90% CI | Price CLV (same-line bets) |
|---|---|---|---|---|---|---|---|
| In-sample (2024) | open | 2,776 | 49.4% | -124.1 | -4.5% | [-7.5%, -1.4%] | -4.1% (25% positive) |
| In-sample (2024) | close | 2,851 | 50.6% | -108.4 | -3.8% | [-6.7%, -0.8%] | n/a |
| **Out-of-sample** | open | 3,920 | 51.4% | -78.2 | **-2.0%** | [-4.6%, +0.5%] | **-4.5%** (18% positive, n=1,888) |
| **Out-of-sample** | close | 4,013 | 51.3% | -114.0 | **-2.8%** | [-5.3%, -0.4%] | n/a |
| All weeks | open | 6,696 | 50.6% | -202.3 | -3.0% | [-5.1%, -1.0%] | -4.4% |
| All weeks | close | 6,864 | 51.0% | -222.4 | -3.2% | [-5.2%, -1.4%] | n/a |

No threshold (theta = 0% to 15%) is profitable out-of-sample at either price: OOS ROI ranges from -2.0% to -3.3%
at open and -2.8% to -4.0% at close. Betting every prop at theta 0: 10,882 bets, -4.1% at open. The line moved toward our side
on 26% of OOS bets and against us on 26%, so there is no sign the sim identifies line moves either.

Why 15% looks "better" than 0%: raising theta mostly drops bets where the sim and market nearly agree and those
bets lose to vig (about -4% is the book margin). It does not create an edge. Only 12 of 36 individual weeks were
positive at open at the chosen theta.

**By market, OOS (open / close ROI):** rush_yd +2.2% / +3.2% (758 / 786 bets); rec_yd -2.9% / -4.3% (1,387 /
1,447); rec -2.6% / -3.9% (1,634 / 1,645); pass_yd -9.3% / -9.6% (141 / 135). All-weeks rush_yd is +1.0% open and
+2.2% close on 1,254 / 1,297 bets, within noise (a 1,297 bet sample has a 90% half-width of roughly 5%). It is the
only market with a positive sign and I would not trust it without a fresh sample.

**By side (OOS, open):** 3,635 unders at -2.7%, 285 overs at +7.0%. 93% of bets are unders, because the sim's
level is below the market line (see 4.4). The over subsample is small and unreliable.

**By edge bucket (EV at theta 0, OOS, close):** 0-2%: 317 bets, 56.2% hit, +4.0%; 2-4%: 281, 51.6%, -4.1%; 4-6%:
306, 48.0%, -10.7%; 6-10%: 607, 51.4%, -4.3%; 10-20%: 1,409, 51.0%, -4.2%; 20%+: 3,340, 51.0%, -3.2%.
There is no monotone relation between claimed edge and realised return (all weeks, close: 0-2% -4.1%, 2-4% +1.7%,
4-6% -10.4%, 6-10% -6.4%, 10-20% -5.0%, 20%+ -3.3%). Open-price buckets look the same (OOS open: -11.0%, +3.1%,
-4.9%, -3.2%, -4.5%, -2.5%). About half of all bets claim 20%+ EV, which no real edge looks like: the sim disagrees
with the market by far more than it can be right.

### 4.3 Head to head vs the current Vault prop model (2026 ledger, same props)

Only 2026 has point-in-time Vault probabilities stored, so the comparison is on the 2,022 week 1-5 props with
a stored `p_model` (the 2024-25 ESPN weeks have no stored Vault probability; reconstructing one would require
refitting the production model, which I did not do). The ledger's `p_model` is for the open line.

| On the same 2,022 props, open price | Brier | Log loss |
|---|---|---|
| Market no-vig | 0.2471 | 0.6874 |
| Vault model | 0.2540 | 0.7026 |
| Sim | 0.2873 | 0.8155 |

| Bets, open price | Vault | Sim |
|---|---|---|
| theta 0 | 1,462 bets, 51.2%, -15.5u, **-1.1%** | 1,816 bets, 50.1%, -98.3u, **-5.4%** |
| theta 15% | 550 bets, 50.0%, -1.4u, -0.3% | 1,246 bets, 51.4%, -29.6u, -2.4% |
| Unchanged-line props at the close price, theta 0 | 787 bets, -7.0% | 960 bets, -7.8% |
| Same, theta 15% | 291 bets, -0.5% | 685 bets, -5.2% |

The sim is worse than Vault on probability quality and on ROI. Important context: the production Vault model is
not a market-free model. It blends toward the vig-free market (`blend_w`) and applies in-season and real-line
recalibration, so it stays close to the book and therefore close to break-even before vig. The sim is market-free
by design, which is why it is overconfident. The head-to-head is therefore "market-anchored model vs raw
market-free sim", not a clean model-vs-model comparison. Neither beats the market. Both ROIs are small-sample
noise around the vig; Vault's -1.1% CI is [-5.3%, +3.0%].

### 4.4 Does the sim know anything the line does not?

Out-of-sample (2025-26), `diagnostics.json`:

| Market | n | corr(actual, line) | corr(actual, sim) | corr(sim-line, actual-line) | RMSE line | RMSE sim | Gain from line+sim (fit in-sample) |
|---|---|---|---|---|---|---|---|
| rec | 2,736 | 0.548 | 0.476 | 0.063 | 2.01 | 2.18 | 0.21% |
| rec_yd | 2,715 | 0.560 | 0.496 | 0.013 | 28.02 | 29.65 | 0.94% |
| rush_yd | 1,271 | 0.663 | 0.628 | 0.093 | 27.48 | 29.13 | 0.39% |
| pass_yd | 408 | 0.331 | 0.119 | -0.049 | 70.06 | 74.20 | -0.26% |

The sim has real standalone skill on receptions, receiving and rushing yards (it explains most of what the line
explains) but the market already contains that information and more. In an OLS of the result on line and sim mean,
the best weight on the sim is 0.15 (rec_yd), 0.13 (rush_yd), 0.25 (rec) and about zero (pass_yd), and that blend
cuts OOS RMSE by under 1%. Pricing the sim at full confidence (weight 1.0) is why the log loss is so poor. A sim
shrunk hard toward the market could in principle gain a little, but that would be a market-anchored model (a
different product, and not Phase 1), and a 1% RMSE gain does not by itself clear the vig.

Sim calibration against box scores (all props): the sim's level is 5% below the line on rec_yd (32.6 vs 34.4), 11%
below on rush_yd (35.3 vs 39.5), 13% below on rec (2.71 vs 3.11) and about even on pass_yd (226.8 vs 227.8). Realised
means are higher still (39.0, 42.7, 3.25, 229.2), which is partly survivorship: props exist only for players the
market expects to play a role, and voided players are dropped. Books select props on information (role,
news) that a box-score-only model lacks, so the sim's gap to the line is mostly its own error. On an unselected
pool of every rostered player (DNP counted as zero, a spot check of 4 weeks) the sim's total level is within
1-5% of actual, so the aggregate bias comes from the prop-selection effect rather than from the volume
engine. The q10-q90 interval covered 80% on rec_yd and pass_yd, 86% on rec and only 70% on rush_yd (too narrow:
rushing needs a heavier tail).

### 4.5 Joint structure: QB passing yards vs top WR receiving yards

| | Corr |
|---|---|
| Sim, QB1 passing yds vs top WR receiving yds (mean over 1,030 team-games; p10 to p90) | **0.53** (0.44 to 0.61) |
| Sim, QB1 vs second WR | 0.42 |
| Sim, WR1 vs WR2 | 0.00 |
| Observed, 2023-26 regular season: QB1 vs team's pre-game WR1 (n = 1,517) | **0.48** |
| Sim team passing yards: mean / sd | 233 / 78 (league actual about 225) |

The sim's correlation is structural (the QB's yards are the receivers' yards) and lands 0.05 above the observed
value. It is plausible, so the joint machinery works as intended. But this backtest prices single legs; it cannot
show that the correlation is worth money. The value of a joint sim is in same-game parlays, pick'em pairs and
correlated-leg pricing, and I have no stored combo prices to test that. That is the one open question; see below.

## 5. Caveats

* **Sample size.** About 3,900 OOS bets give a 90% ROI half-width of roughly 2.5%. Anything between about -5% and
  +0.5% OOS is statistically consistent with "no edge, minus vig". Per-market OOS samples (141 to 1,634) are too
  small to trust a sign, including the positive rush_yd result.
* **Overfitting / iteration.** The model was debugged iteratively while looking at diagnostics from a few 2024-25
  weeks (and the first complete run). Fixes were mechanical (sack double count in nflverse `pass_attempt`, targets
  vs attempts, tail players inflating shares, new-QB debut handling, an unclear-starter coverage rule). None were
  tuned to maximise ROI, but they were made after seeing in-period diagnostics, so the OOS split is cleaner
  for the selection of theta than for model structure. Dispersion constants were tuned on 2023 only (before the
  QB debut fix, which would not move them materially). Even with that bias in the sim's favour it loses.
* **Prices.** 2024-25 lines are one book (ESPN BET). Open is "first stored", which can be stale. 62 open and 76 close
  props lacked a price and were assumed at -110. Props with a line move to the close are priced at the open line
  for the open results; close results use the close line and the sim probability at the close line. 2026 closes are
  last-pregame snapshots. No sharp-book (Pinnacle) close is used for 2024-25, so CLV is against ESPN's own close.
* **Coverage.** Players with fewer than 2 appearances in the team's last 8 games get no projection (rookies in early
  weeks, long-injury returnees). QBs with an unclear starter role get none. The excluded props are not
  counted as bets either way.
* **Injury information** is the nflverse weekly report (final designation before the game). Late scratches are not
  captured, which hurts accuracy on exactly the props that move.
* **No matchup model beyond team pace and pass-rate allowed.** No defence-vs-position, weather, QB-quality
  efficiency, route or coverage data. The pass_yd market is the weakest (corr 0.12 vs line 0.33) because efficiency
  heterogeneity between QBs is not modelled; this is a known gap in Phase 1, not a property of joint sims.
* **Head-to-head is 2026 only** (see 4.3) and compares a market-anchored model with a market-free one.
* **Season record not reproduced exactly** (1).
* Anytime TD, passing TDs, completions and attempts are not modelled.

## 6. Recommendation: NO-GO

Out-of-sample, at either price, on every threshold, the sim loses money (-2.0% open, -2.8% close at the gate's
theta; the 90% interval at close is [-5.3%, -0.4%]), has negative price CLV (-4.5%, only 18% of bets beat the
close), has Brier and log loss far worse than the market's (0.2790 vs 0.2480 and 0.7785 vs 0.6892 at close), and
is worse than the current Vault prop model on the same 2026 props. Claimed edge does not predict realised return.
The GO criteria set above are failed on every count.

I would not spend engineering time building a full joint Monte Carlo prop model *as a single-prop edge finder*.
The structure is sound (the QB/WR correlation is close to observed, role and injury reallocation work), but a
box-score-only simulator cannot out-forecast a line that already encodes the same information plus news.

**What could change this, in order of how cheap it is to test:**

1. **Same-game parlay / pick'em pricing.** The joint sim's real product is correlated legs. If pick'em or SGP
   prices treat legs as independent, the correlation of about 0.5 between a QB and his WR1 is a pricing edge that a marginal
   backtest like this one cannot see. This needs stored combo prices (`data/pickem_pairs_log.json` is currently empty, so
   there is nothing in the repo to test against yet) and real pick'em results, not the marginals tested here.
2. **A market-anchored version** (shrink sim means toward the line with weight about 0.1 to 0.25 and keep the sim's
   joint structure). The RMSE gain measured here is under 1%, so a single-leg edge is unlikely; the gain would
   come from joint pricing.
3. **Better inputs:** QB efficiency, defence vs position, weather, late injury news. These are the same signals
   the market uses, so expect the line to absorb them.

If (1) is not tested or fails, the NO-GO stands.

## 7. Reproduce

```
python3 -I scripts/nfl_sim/tune.py          # dispersion, 2023 weeks 8-12 only
python3 -I scripts/nfl_sim/backtest.py       # ~6 min, 4 procs; writes data/nfl_sim/*
python3 -I scripts/nfl_sim/diagnostics.py    # line-vs-sim information test + observed QB/WR correlation
```

Raw nflverse files are cached outside the repo (`NFL_SIM_CACHE`, default `/tmp/nfl_sim_cache`). Outputs:
`backtest_summary.json` (all tables above, plus per-week, per-source and per-theta grids), `sim_props.csv.gz` (one row
per backtested prop: lines, prices, sim mean and sd, probabilities, actual), `qb_wr_corr.csv`, `diagnostics.json`,
`tune_dispersion.json`.

(1) The `sharp-data` ledger is the only place a 568-play record exists; this file was read, not modified.

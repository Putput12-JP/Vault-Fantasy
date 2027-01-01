# Vault NBA betting model

Separate from the NFL betting code. Plan: [docs/PLAN.md](docs/PLAN.md). What data we have: [docs/data-coverage.md](docs/data-coverage.md).

Free data only. Rebuild everything from scratch (all outputs land in `raw/`, which is gitignored):

```bash
python3 nba/scripts/fetch_hoopr.py                              # box scores + schedules, 2022-2026 (~2 min)
python3 nba/scripts/backfill_espn_odds.py 2025 2026             # ESPN game lines + props (~15 min, resumable)
python3 nba/scripts/backfill_kalshi.py                          # Kalshi props + game markets, pre-tip prices (~2.5 h, resumable)
nba/.venv/bin/python nba/scripts/fetch_injury_reports.py 2025 2026   # NBA injury PDFs (slow on purpose, resumable)
python3 nba/scripts/build_backtest_tables.py                    # join -> raw/tables/*.csv + docs/data-coverage.md
python3 nba/scripts/build_game_model.py                         # week 2: game model tune + walk-forward backtest (~3 min)
python3 nba/scripts/backfill_kalshi.py --am KXNBAGAME KXNBASPREAD KXNBATOTAL   # 1pm ET Kalshi prices (bet clock)
python3 nba/scripts/backtest_game_vs_kalshi.py                  # game model vs prices tradeable at 1pm
python3 nba/scripts/build_minutes_model.py                      # minutes model (~30 s)
python3 nba/scripts/build_usage_cascade.py                      # per-minute cascade when teammates sit (~20 s)
python3 nba/scripts/build_prop_model.py                         # week 3: prop model + backtest vs ESPN + Kalshi (~1 min)
python3 nba/scripts/build_prop_model_v2.py                      # prop model v2 (opponent, market total, shooting, form, minutes swing) vs v1 (~40 s)
python3 nba/scripts/build_model_state.py                        # v2's current state for the page (daily)
python3 nba/scripts/build_prop_model_v3.py                      # v3 ladder distributions vs v2, all 8 markets (~90 s)
python3 nba/scripts/build_minutes_model_v3.py                   # v3 minutes (role, returns, new team, spread) vs v2 (~2 min)
python3 nba/scripts/build_rates_v3.py                           # per-stat memory: component rates, own half-lives (~1 min)
python3 nba/scripts/build_prop_model_v3_full.py                 # v3 candidate (B + C, with and without A's shape) vs v2 (~4 min)
python3 nba/scripts/pricing.py --check                          # the Props page's pricing in Python (the ledger uses it); prints example rows
python3 nba/scripts/check_minutes_parity.py [--games 40]         # proof live pricing projects players exactly as the backtest did (~40 s)
python3 nba/scripts/build_minutes_gbm.py                         # minutes GBM vs linear on two holdouts, oracle absences (needs: pip install lightgbm pandas) (~25 s)
python3 nba/scripts/build_minutes_spread.py                      # per-player minutes error size vs the EWMA volatility (FAIL, kept for the record) (~25 s)
python3 nba/scripts/export_minutes_gbm.py                        # refit the shipped GBM, write data/minutes_gbm.json, prove a pure-Python scorer matches (~30 s)
python3 nba/scripts/check_minutes_gbm_parity.py [--games 40]     # proof live pricing's GBM minutes equal the backtest's (~60 s)
python3 nba/scripts/check_minutes_gbm_js_parity.py              # proof the page's JavaScript GBM equals the Python scorer (needs node)
python3 nba/scripts/check_pricing_regression.py dump OUT.json [--root DIR] / compare A B   # did a change alter v2 pricing or the v3 shadow? (no price archive needed)
python3 nba/scripts/build_minutes_gbm_ladder.py                  # do minutes gains survive into rung probabilities? (market-free stand-in for the edge test)
python3 nba/scripts/build_pbp_stints.py CSV... --out raw/stints_X.csv   # lineup stints from nba_data play-by-play (docs/reverse-engineering-targets.md)
python3 nba/scripts/build_rapm.py --fit 2023 2024 --test 2025    # ridge RAPM from stints (no gain over box scores)
python3 nba/scripts/build_garbage_time.py                        # play-by-play garbage time vs the pregame gap (no gain)
python3 nba/scripts/build_pbp_minutes_test.py                    # garbage time stripped from recent minutes (no gain)
python3 nba/scripts/build_sim_challenger.py                 # 10,000- and 50-draw sims vs the exact prop probability (needs nba/.venv: numpy); feeds the Props Simulation page
python3 nba/scripts/build_kalman_rates.py                        # Kalman vs plain EWMA rates
python3 nba/scripts/build_kalman_rates_v4.py                     # Kalman volume rates vs rates v3 (tiny gain)
python3 nba/scripts/build_kalman_pct_v4.py                       # Kalman percentages + paired significance (percentages fail)
python3 nba/scripts/build_minutes_v3_pricing.py                # pre-registered: v2 pricing with minutes v3 (+ confirmed starters) vs v2 (~5 min)
python3 nba/scripts/build_consensus.py                          # consensus fair engine backtest: books <-> Kalshi, ladder leave-one-out (~3 min)
python3 nba/scripts/fetch_lineups.py [--backfill]               # NBA.com starting lineups: today -> data/lineups_today.json, or two seasons -> raw
python3 nba/scripts/build_starters.py                           # lineup feed accuracy + v3 with confirmed starters vs v2 (~5 min)
python3 nba/scripts/fetch_depth_charts.py                       # CURRENT depth charts -> data/depth_charts.json (~15 s, run daily)
python3 nba/scripts/build_data_health.py                        # Data Health snapshot (reads origin/nba-data) + re-render the app page
python3 nba/scripts/prop_board.py                               # Player Props snapshot (origin/nba-live) + example board + re-render
python3 nba/scripts/build_game_picks.py                          # Game Picks page snapshot: live days (origin/nba-data gpicks/) + rebuilt days -> data/game_picks.json (build_data_health.py calls it)
python3 nba/scripts/build_live_season.py                      # What Works: this season's settled shadow bets by market, venue, edge type and size, standard errors grouped by player-night -> data/live_season.json (build_data_health.py calls it)
nba/.venv/bin/python nba/scripts/backfill_game_picks.py --tape DIR   # rebuild earlier regular-season days from the tape (DIR = git archive of nba-data snapshots/<days> + results) -> data/game_picks_backfill.json
nba/.venv/bin/python nba/scripts/game_pick_record.py              # smoke test: today's board, 2h before the first tip: the Vault line's spread and winner pick per game
python3 nba/scripts/check_sim_parity.py [--seed=N]               # proof the Python simulation engine (sim_engine.py) plays the game as the page does (~30 s)
python3 nba/scripts/build_game_simulation_test.py                # the Game Simulation's live calibration test from track.json's sim_days -> docs/game-simulation-results.md
python3 nba/scripts/build_gamelogs.py                           # per-player game logs for hit rates + game-log chart (rerun after fetch_hoopr in season)
#   also writes data/season_totals.json (totals by season for the Player profile's season table; the page fetches it on that view only)
python3 scripts/smartstake_alts.py                              # LOCAL ONLY: alternate-line prices per book from the SmartStake tape -> data/smartstake/props_nba_alts.json (Combo Check, ?ss)
python3 scripts/smartstake_publish_alts.py                      # writes those prices to the owner's Firestore (nbaAlts), readable only by the owner's Google login (Combo Check on the site); needs ~/.config/smartstake/firebase-sa.json
python3 scripts/bankroll_combos.py                                # LOCAL ONLY: shadow two-leg combos built from Bankroll Builder picks -> data/smartstake/bankroll_combo_record.json (published to Firestore as _bkcombo)
python3 nba/scripts/fetch_hoopr.py --only-pbp 2026 2027            # ESPN play-by-play, ~290 MB a season (the daily job does this)
python3 nba/scripts/build_diet_defense.py                        # shot diet by zone vs zone defense for the Slate page (daily; blends last season early in a new one); docs/courtai-teardown.md
python3 nba/scripts/build_diet_test.py [--no-prior]                  # pre-registered: does the shot diet score beat v2 against the market? (NO; needs pbp 2024 to 2026 in raw/hoopr) docs/diet-test.md
nba/.venv/bin/python nba/scripts/build_granular_impact.py --seasons 2024 2025 2026 2027 --no-cv --out nba/data/granular_impact.json  # factorized 10-man player impact (rim contest/deterrence, ORB%, TOV%, shot mix); docs/granular-impact.md
```

## Daily refresh (GitHub Actions)

`.github/workflows/nba-daily.yml`, 7:23 AM ET: fetch_hoopr (last three seasons + this one), fetch_depth_charts,
build_player_projections, build_gamelogs, build_diet_defense (after fetching the play-by-play: this season fresh, last season cached), build_model_state (now also exports the minutes GBM's player state, `live.gbm`), prop_board, build_data_health, then commits
`nba/data/` and `nba/projections.html` to main. Refits (build_prop_model_v2.py) need the local price archive in
`nba/raw/tables` and stay manual; the job keeps the archive-derived pieces (example board, archive counts) as they
were.

## Novig exchange flow

`scripts/novig.py`: public, keyless reads of Novig's order books and trade tape (docs.novig.com, cached ~5 s at the edge).
`snapshot.py` also stores the prop ladders it reads as source `novigprops` (change-only, over side bid / ask / depth, from 2026-10-30). It runs on every poll and attaches `board['novig']`: per game the moneyline / main spread / main total
(bid, ask, depth, resting dollars, new trades), per player prop a ladder, and a tape of tickets of $25 and up.
One contract pays 1 cent, so dollars = price x qty / 100. State (trade cursors, the rolling tape) lives in
`nba-data/novig/state.json`. A poll is budgeted (`NOVIG_BUDGET`, default 220 requests, for the game lines; `NOVIG_PROP_BUDGET`, default 80, for player props, kept apart because the lines alone use all of the first) and honours `Retry-After`. Game lines rotate by whole game
(moneyline plus every spread and total strike, oldest read first); a game not reached keeps its last complete read with its age (`age`, `fresh`, `asof` per game), and `main_spread` / `main_total` only ever come from a complete
ladder ([docs/novig-rotation.md](docs/novig-rotation.md)). Props rotate across polls. Smoke test: `python3 nba/scripts/novig.py`. The signed client (`scripts/novig_client.py`) is only
needed for account endpoints, not for any of this.

**Paper trading on Novig** (`scripts/novig_paper.py`, rules in [docs/novig-paper-trading.md](docs/novig-paper-trading.md)): after each poll the recorder places *simulated*
resting orders on Novig's prop books where our fair chance beats the price, fills them from the public trade tape (`touch` and `thru` kept apart), and settles them from the
box score into `track.json` (`novig_days`). No order is ever sent to Novig and no key is used. Shown on Track Record. Smoke test: `python3 nba/scripts/novig_paper.py`.

## Live snapshots (week 4, from 2026-09-30)

`scripts/snapshot.py` records every venue's pre-tip price (Kalshi, ESPN/DraftKings, Pinnacle, Action Network's
books, Polymarket incl. player props, and the pick'em apps PrizePicks, Underdog and Sleeper), the injury report and
NBA.com's starting lineups, change-only, and runs on
GitHub Actions (`.github/workflows/nba-snapshots.yml`): an hourly poll, and on game days a loop from 9am ET
to the last tip (every 15 min, every 5 min inside 3h of a tip). Output goes to the **`nba-data` branch**,
not main, under `snapshots/<ET date>/`. Read it with:

```bash
git fetch origin nba-data && git worktree add nba/raw/nba-data nba-data   # then git -C nba/raw/nba-data pull
python3 nba/scripts/snapshot.py --dir=nba/raw/snap_test --ahead-h=500     # one local poll, all upcoming games
```

The app page (`projections.html`: Minutes Lab, Player Props, Data Health) is rendered by `render_app.py` from
`ui/projections.template.html`. As an artifact it shows the Data Health snapshot baked in at build time; served
from Pages (vaultfantasy.com/nba/projections.html#health) or localhost it reads `status.json` and the poll logs
live from the branch. The recorder also force-pushes `board.json` (current props matched to our player ids) to the
`nba-live` branch, one commit with no history; the Player Props page prices it in the browser from the Minutes Lab
minutes, so a minutes edit reprices the board. Row format and what each source holds: the docstring at the top of `snapshot.py`. The price of a key at
time X is its last row at or before X; `polls.jsonl` says whether each source actually answered around X.

**Game picks.** `scripts/game_pick_record.py` writes the Vault line's spread pick and winner pick for every regular-season game once, when both starting fives are confirmed (20 minutes before tip at the latest; it was 4 hours before tip until 2026-11-23, see [docs/game-pick-lock.md](docs/game-pick-lock.md)) (source `gpick`, never re-priced), and
`ledger.settle` grades them from the final score into `gpicks/<tip ET day>.json` on `nba-data` (+ `gpick_days` in `track.json`). They show on the Game Picks page and in Track Record. Not an edge:
the game model adds nothing the closing line has not priced. Rules, definitions, the rebuilt earlier days and their limits: [docs/game-picks.md](docs/game-picks.md). Tests: `python3 -m unittest tests.test_game_pick_record`.

**Shadow ledger and Track Record.** After each poll the recorder prices the board exactly as the Props page does
(`scripts/pricing.py`, checked against the page's JavaScript on every example candidate: equal to 1e-9), applying
injury-report Outs and NBA.com inactives to minutes. Every candidate whose edge reaches 3% for a game within 24 hours
is logged as source `ledger` in the day folder and followed to tip. `scripts/ledger.py` settles finished games from
ESPN's box score (cached in `results/`): one 1-unit shadow bet per key at its first 3% price (and again at close),
on every venue including Polymarket and the pick'em apps (flat lines settle at the flex break-even). Bets live in
`bets/<tip date>.json`; `track.json` holds the cube (tip day x stat x venue x book x side x gate x edge bucket, with
counts, units, sums of squares and CLV) plus the latest bets and the GO / WATCH backtest results. The Track Record
page slices that cube in the browser: every market in one grid, breakdowns by book, edge, gate and side, filters by
day and price clock. `build_data_health.py` bakes the cube and the latest 400 bets into the page.

The injury script needs `pdfplumber`: `python3 -m venv nba/.venv && nba/.venv/bin/pip install pdfplumber`.

## Gotchas (learned the hard way, week 1)

- ESPN's site API 403s a `Mozilla/5.0` user agent that isn't a real browser; plain curl works. Action
  Network is the opposite (needs one). `snapshot.py` sets it per source.

- **ESPN blocks Python's urllib (403).** Scripts shell out to `curl`.
- **ESPN prop pages cap silently at 25 items** if `limit` is too large (2000). Use `limit=1000` and page.
- **ESPN props have no over/under label.** `build_backtest_tables.py` infers sides from the alt-line ladder
  (ESPN BET) or row order (DraftKings, over first) and audits them against results before writing.
  ESPN BET rows with no ladder (Oct to mid-Dec 2024) have random order and are dropped, not guessed.
- **Book 59 "ESPN Bet - Live Odds" is in-game.** Excluded everywhere.
- **ESPN's "current" prop value is usually after tip.** Every 2024-25 prop's `current` is post-tip; only `open`
  is a usable pre-game price there. `cur_is_pretip` flags the rows where current is a real pre-tip close.
- **The NBA injury CDN (Akamai) blocks bursts.** 8 parallel downloads got every file 403'd within ~40 files, for
  hours. The fetcher runs one request at a time with a pause and stops itself on a 403 streak.
- **Kalshi rate-limits parallel readers.** Per-worker backoff stalled the first run at ~2 markets/s; a shared pacer
  (`RATE_PER_S`) runs ~12/s. All 2025-26 markets live under `/historical/*` (cutoff 2026-07-31).
- **ESPN depth charts lag the roster.** They miss new signings and keep departed players (80 unslotted,
  8 stale on 2026-09-29). `fetch_depth_charts.py` treats the roster as truth and the depth chart as order only.
- **Draft picks use prospect ids, not NBA athlete ids.** Joined by name; 54 of 60 2026 picks match a roster
  (the rest are unsigned or stashed overseas).
- **Injury report names glue suffixes on** ("LivelyII,Dereck", "PorterJr.,Kevin"). `nba_common.name_key` strips
  them; before that fix 45k report rows failed to match, including real rotation players.
- **ESPN's opening line has no timestamp.** The game model "beats" it (56-59% ATS at 4+ pts) mostly because the
  open predates the injury news. Only Kalshi's 1pm tape is an honest bet-time price.
- **ESPN "main" prop pairs can hold garbage prices** (a mis-paired alt, a half-updated row). Without the vig filter
  (both sides sum to 100-115%) the backtest showed "+67% ROI on 54% wins". Keep the filter.
- **Kalshi player-prop YES is overpriced in every bucket** (retail buys overs). Any Kalshi prop "edge" must beat the
  price-only baseline, or it is just the bias. `build_prop_model.py` reports both.
- **Per-game-weighted ROI flatters cheap long-shot contracts.** Quote per-contract ROI for money; per-game only for z.
- **Kalshi combo series (PRA, PR, PA, RA) have no 2025-26 history.** Only PTS, REB, AST, 3PT.

# Polymarket wallet ledger

`scripts/build_pm_ledger.py`, run daily by `.github/workflows/pm-ledger.yml` at 3:20 AM Central, writes `pm_ledger/` on the
`sharp-history` branch. It is step 1 of the "proven sharps" side card (the SharpFlow-style card: combined proven-sharp record, L30 ROI,
lifetime $, last 20, sharp / unproven / losers money). It only records and grades wallet bets. Deciding who is proven happens later,
point in time, from these rows. Sharp money stays context only (CLAUDE.md).

## What a row is

One wallet's net holding of one outcome of one full-game NBA, NFL or CFB market (moneyline, spread, total) at the **cutoff**, which is
game start minus 15 minutes (SharpFlow's T-15 freeze). It is graded against the market's own resolution on Polymarket.

| Field | Meaning |
|---|---|
| `w`, `cid`, `oi` | wallet, condition id, outcome index (the key) |
| `sport`, `mt` | nba / nfl / cfb; moneyline / spreads / totals |
| `gst`, `settled_at` | game start and the market's close time from Gamma (epoch seconds). Cutoff is `gst - 900`. |
| `sh`, `stake`, `avg` | shares held at the cutoff, their average-cost basis in USDC, and the average price |
| `res`, `pnl` | win / loss / push, and `sh x resolved price - stake` |
| `first`, `last` | first and last pre-cutoff buy |
| `exited`, `post` | shares sold before the cutoff; shares traded after it (in-play, ignored) |
| `hedged` | the wallet held both outcomes at the cutoff (both legs are written) |
| `split` | a SPLIT or MERGE touched the holding; its stake is a booked 0.5, not cash, so keep it out of dollar ROI |
| `src` | `forward` if the wallet was selected before the cutoff, else `backfill` |

Slug, outcome name and line live in `markets/<sport>.json`, looked up by `cid`.

No row is written when the wallet sold out before the cutoff, only bought in-play, or used a negRisk conversion before the cutoff.
Each case is counted in `summary.json` under `conditions`.

## Look-ahead rules

- **Settle time is the market's close, never the wallet's last trade.** Polymarket's `last_event_at` is often a pre-game trade.
- **A row is written only after the market resolves.** Until then its fills wait in the sharded `pending/` store (`scripts/pm_pending_store.py`).
- **Fills are read once the cutoff is 30 minutes old**, so the activity index has every pre-cutoff fill. If Gamma later moves the
  game start, the fills are read again for the new cutoff.
- **`first_seen.json` holds the epoch second a wallet was first selected**, from the real clock. A game whose cutoff is before
  that is `backfill`: the wallet was picked with hindsight. Anything built on `backfill` rows must say so and keep them apart.
- **Once selected, a wallet is read on every run**, whether it is still on a leaderboard or not. A forward record never depends on
  the wallet having kept winning.
- **`user_stats/<date>.jsonl` snapshots the market-maker features** (maker rebate, trade count, volume) per day, so an exclusion can
  be applied as of a date.

## Who is tracked

`universe/<date>.json` records why each wallet was polled:

- Polymarket's all-time sports PnL board, top 1,500 with positive PnL (SharpFlow's `LB_DEPTH`).
- The monthly sports board, top 1,000 with PnL of at least $20K (SharpFlow's `MIN_MONTHLY_PNL`).
- Vault's own classified wallets: the `sharp` and `dull` lists in `data/pm_wallets*.json`, and every tiered wallet in
  `data/pm_wallet_rank.json`.
- **Fat-ticket discovery** (SharpFlow's `discoverScanSupplement`). This runs on every full run and on three discovery-only runs at
  12:20, 4:20 and 8:20 PM Central. It reads the holders of every full-game market starting in the next 36 hours. A new wallet is
  added when it holds at least $2,000 on one market (valued at the current price) and its all-time and this-month sports PnL are
  both positive.

- **SharpFlow's public sharp boards** (`sharp_positions.json`, `sharp_spread_positions.json`, `sharp_total_positions.json` in its
  public repo): every wallet it lists on an NBA, NFL or CFB game. SharpFlow picks these from lifetime leaderboard PnL, which is
  hindsight, so they are treated like any other new wallet: `first_seen` is the moment Vault added them, and their earlier rows are
  `backfill`. Added after the 2026-11-11 comparison found 52 of the 105 wallets SharpFlow showed that night were not tracked here.

- **The benchmark's full sharp list** (`sports_sharps.json`, added 2026-11-12): every wallet it would scan (sport PnL above 0 or
  monthly-qualified), minus its published market makers and traders (`sharp_intel_excluded_wallets.json`). On 2026-11-12 that was 1,447
  wallets, 954 of them new to Vault. Like the board wallets they are hindsight picks: `first_seen` is the day Vault added them. A fetch
  failure skips the source; it is never read as an empty list.

Once a wallet is added it stays tracked, so the universe grows day by day, the same way SharpFlow's list grew to 1,646. Market-maker
and trader exclusion is NOT applied at this stage. It is decided point in time from `user_stats/` and the rows, in the side-card step.

## Read order: tonight's holders first

A wallet's first read costs about 150 requests (its whole history), so a 20,000-request night reaches only a few hundred new
wallets. On 2026-11-11 the run reached 429 of 1,943, and 28 wallets holding $545K on that night's NBA games had no graded NBA bet.

- **Every run reads hot wallets first:** tracked wallets holding at least $250 (the side card's floor) on a full-game market in the
  next 36 hours, soonest game first, then the bigger ticket. The holder lists come from the discovery read, so this costs no extra
  requests. Then today's universe by rank, then every earlier wallet.
- **Four daytime priority runs** (9:20 AM, 12:20, 4:20 and 8:20 PM Central) read only the hot wallets, capped at 12,000 requests
  and 55 minutes. They replace the old discovery-only runs and still run discovery.
- A priority run writes `summary_priority.json`. `summary.json` stays the nightly full run's, because its `run_at` is what the side
  card checks against the cut. Rows a priority run adds are still filtered by `settled_at < cut` on every card.

## Throughput

From 2026-11-12, full runs use 8 workers at 8 requests a second with a 40,000-request cap, and run twice a night (11:20 PM and 3:20 AM
Central); the daytime priority runs use the same pace. The 2026-11-11 run made 20,000 requests at 4 a second with no 429 and no
Retry-After; a live test at the new pace ran 1,500 requests at 5.7 a second, again with none. A wallet's first read still costs about
150 requests, so the never-graded backlog (about 2,800 wallets once the list lands) takes roughly 3 days instead of 6.

## Safety

- **Append-only.** A key already in the ledger is never rewritten. If a new grading disagrees with a stored row, the stored row stays
  and the disagreement goes to `conflicts.jsonl` for a person to read.
- **Bounded runs.** `--max-req` and `--max-secs` stop the run cleanly, and everything read so far is saved. Position reads go
  oldest-first from a per-wallet high-water mark that moves page by page, so a capped run resumes where it stopped.
- **Never a partial fill list.** If the activity feed for a batch of markets hits the page cap, the batch is split and re-read. A
  single market that still does not fit is dropped and counted as `too_many_fills`, with no row built.
- **A Gamma failure is not "unknown market".** The run records the failure and retries next run. A market Gamma does not know on 3
  separate runs is dropped and counted as `gamma_missing`.
- **Polite.** Requests are paced globally and honour `Retry-After` on 429 and 503.

## Dry run (2026-11-11)

See the PR description for the measured request counts, rate-limit probe, sizes and backfill estimate.

## Follow-only wallets (2026-11-17)

CBB markets are thin, so the $2,000 fat-ticket rule found almost no CBB specialists, and the Following page showed one open CBB bet
across 59 proven wallets (55 wallets held $250 or more on CBB games in the next 36 hours and 1 was tracked). Discovery now also reads
CBB games at the $250 board floor, with the same gate (all-time and this-month sports PnL both positive). Those wallets go to
`follow_only.json`, not `first_seen.json`:

- the registered tests (`docs/sharp-card-prereg.md`, `docs/sharp-card-prereg-cbb.md`) read only `first_seen.json`, so their wallet
  population, the cards and the locks are unchanged (decision A, option 1, stands);
- a follow-only wallet's ledger reads cover CBB only;
- only the wallets file (the Following page) loads them, through `Ledger.load(..., follow=True)`, and each still has to pass the same
  proven rule (n >= 6, win rate >= 55%, dollar ROI > 3%, not excluded) on its own CBB book;
- a wallet that later enters the registered universe by its own rule gets a `first_seen` date that day.

## Start-time guard and one sample per game (Sharps V3 ledger integrity, 2026-12-07)

**Start time.** The cutoff used to be `Gamma gameStartTime - 900`. Gamma's start is later than the real tip for some games (up to 29 h),
so in-play fills were graded as T-15 holdings. `scripts/pm_start_guard.py` now sets `cutoff = min(gst, ESPN scheduled start) - 900`
(ESPN scoreboard read once per sport and date, matched on the two teams). A row on a game whose gst is more than 10 min after the
kickoff carries `ko`. A market the guard cannot trust is **quarantined**: its rows go to `quarantine/<sport>.jsonl` with `q` and never
reach `bets/` or any wallet record. Reasons: `gst_moved` (the start moved after the fills were read and no kickoff exists),
`closed_early` (the moneyline or spread closed under 2 h after the start; a totals market is judged by its event's moneyline, because an
Over can resolve mid-game), `kickoff_conflict` (gst and ESPN differ by 36 h or more), `no_game_start`. A failed ESPN read gives no
kickoff, so the quarantine rule decides, never a bare trust of gst.

`scripts/fix_pm_ledger_start.py` applies the same rule to rows already in `bets/` (dry run unless `--apply`): quarantined markets move to
`quarantine/`, pure in-play rows (first fill after the real cutoff) move to `quarantine/` as `in_play_only`, and rows that held fills
near the real cutoff move as `regrade` and are re-queued in the sharded `pending/` store (`scripts/pm_pending_store.py`), so the next ledger run reads the fills again and writes the
corrected row through the normal path. Known gap: a wallet that held a position at the real cutoff but sold it before the old cutoff
has no row and gets none from a re-queue (that needs a position re-walk). Month files stay named by the UTC month of Gamma's gst; the
name is not read by any consumer (all load every file of a sport and key rows on wallet, condition and outcome), so renaming would
change nothing a reader sees and is left alone.

**One sample per wallet per game.** `scripts/pm_game_unit.py`: the wallet's legs on one game that contradict each other are flagged
`xh` in memory (both teams across moneyline and spread, Over and Under at different lines; the ledger files are not rewritten) and
kept out of records like a same-market `hedged` row; the rest collapse into one unit per game (stake and PnL summed, result by the sign of
the sum). `build_side_cards.book` takes n, W-L-P, win rate, flat ROI, last-30 n and the CLV counts from those units, and
`pm_clv_tiers.observations` makes one observation per wallet and game. Dollars are unchanged sums. `usual`, `bets`, `sizes` and the
per-lane reads stay per position (they size and describe legs; they are not a record).

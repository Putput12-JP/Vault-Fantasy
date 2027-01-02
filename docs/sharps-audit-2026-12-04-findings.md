# Sharp Money audit, findings appendix (2026-12-04)
Every finding below survived two independent skeptic checks unless marked. Evidence is quoted from the auditing agents; scratch scripts were under the session scratchpad and are not committed. Numbers differ by a few plays between dimensions because they were read at slightly different times (see the main doc, section 7).

## ingest

Game-level ingest is solid (a fresh Gamma pull shows every NBA and NFL November game has ledger rows, and 99.9% of CBB/CFB volume is covered). The weak points are who is in the universe and how rows are counted. Most wallets were seeded by hindsight on Nov 11-12, many have no relevant sports history, market-maker filtering is partial, and one row per condition overstates n. Across the whole universe, backfill rows look profitable and forward rows do not: NBA +2.38% on 346,320 rows backfill vs -3.30% on 59,103 rows forward. Secondary issues: preseason games mixed in, the CLV scorecards reading only the newest ~2,000 Gamma events, no join to a Vault game for 16% of CBB and 44% of CFB cards, a 20-day hole in the sharp-history play snapshots, and stale tracked duplicate files in sharp-money/. All numbers come from files on origin/sharp-history and origin/pm-holders-data, the repo scripts, and read-only Gamma queries run on Dec 3, 2026 (scripts in /private/tmp/claude-501/s/340578429796/scratchpad/ingest/). I changed no tracked file.

**Sound, keep:**
- Game-level coverage is real, not just tautological: a fresh Gamma pull of November 2026 game events with a moneyline shows ledger rows for 212 of 212 NBA and 70 of 70 NFL games, 439 of 467 CFB (the 28 misses are mostly under $1k volume), and 1,345 of 1,625 CBB (misses are mostly under $1k volume). Volume covered: NBA and NFL 100%, CFB 100.0% ($37k uncovered), CBB 99.9% ($21k uncovered). January 2026 backfill: NBA 236 of 237 games (99.6%), CBB 94.5% by games and 99.9% by volume.
- Frozen holder cards cover almost every game: 165 NBA cards vs 168 settled ML games since Nov 11 (the 3 extras are today's games), 44 NFL, 333 CFB cards vs 328, and CBB 1,130 cards vs 1,083. Tracked wallets hold 90.4% (NBA), 93.3% (NFL), 91.9% (CFB) and 77.2% (CBB, plus 7.1% follow-only) of holder dollars.
- Freeze timing is tight: median freeze lag 266-283 s, p95 288-296 s, zero reads over 300 s on NBA, NFL and CFB, 7 of 42,107 CBB markets over 300 s. Only 6 CBB cards missed a market and 1 had a late read. No market hit the 1,000-holder cap except 2 NBA tokens.
- Ledger integrity: zero duplicate wallet|condition|outcome keys across 868,303 rows, n_conflicts 0, settled_at comes from Gamma closedTime, fills after the T-15 cutoff are ignored, and Gamma or Data API failures raise instead of reading as empty (PMDataError). dedupe_positions keys on condition and outcome index. Avg-cost holdings with split/merge flags are handled correctly.
- Pending queue is clean: 2,257 pending conditions, 1,878 for future games, 370 waiting for fills, 0 past-start unresolved, 9 without market facts.
- Forward versus backfill separation exists and is immutable (first_seen.json, src field). Universe snapshots exist for every day Nov 11 to Dec 3 (23 files, no missing day), user_stats snapshots are dated, leaderboard walks stayed near depth (lb_all 1,500-1,511 every day), and former wallets are still polled so a forward record does not depend on a wallet staying on the board.
- Hot-first ordering, priority runs and the 36-hour discovery window keep tonight's holders current; the CLV scorecard uses per-game samples with Benjamini-Hochberg q stored.

### [critical] Universe is seeded with hindsight, and forward rows for the same wallets lose money

Evidence: scripts/build_pm_ledger.py:365-397 (build_universe) takes today's sports leaderboard top 1500 all-time PnL > 0 plus month top 1000 with PnL >= 20000 (docs say first_seen starts on the first run). first_seen.json: 1,963 wallets dated 2026-11-11 and 1,011 dated 2026-11-12 (CT) out of 3,862, so 77% were chosen after their record was made. Every ledger row before then is src=backfill. Stake-weighted ROI of ALL ledger wallets, split rows excluded (script an4.py over sharp-history pm_ledger/bets): NBA backfill +2.38% (n=346,320, stake $1.34B) vs forward -3.30% (n=59,103, stake $100.1M); NFL backfill +4.19% (n=89,195) vs forward +0.12% (n=10,543); CFB backfill +1.17% (n=94,368) vs forward -1.59% (n=16,039); CBB backfill -0.23% (n=108,982) vs forward +0.62% (n=19,955). Forward window is only Nov 11 to Dec 3 (23 days). Flag: CBB forward ROI is the only one that improves on backfill, n=19,955 rows, +$40,068 on $6.44M stake, not distinguishable from zero.

Impact: Any record, ROI or 'proven' status built from backfill rows measures survivors of the leaderboard, not skill. This is the same hindsight problem found in SharpFlow (docs/sharps-audit-2026-11-18.md) and it is built into our own seed. Forward evidence for the average tracked wallet is flat to negative.

Fix: Treat backfill as descriptive only: show forward-only (src=forward) numbers wherever a record, ROI or proven badge appears, with n. Keep first_seen immutable. Add a per-row 'selected_by' reason (board, month, benchmark list, fat ticket) so selection mechanism can be audited. Judge wallet quality only on rows after the wallet's first_seen, with a minimum forward n before any badge. Needs a historical backfill.

### [high] Most leaderboard-seeded wallets have no NBA/NFL/CFB/CBB history; they are polled every run anyway

Evidence: build_pm_ledger.py:370 uses category=sports (all sports: soccer, tennis, MLB and so on), not our four sports. Of 1,709 wallets seeded by the leaderboard on 2026-12-03, 660 (39%) have zero ledger rows and 968 (57%) have fewer than 10. Overall, 1,332 of 3,862 first_seen wallets have zero rows (2,530 have rows). Seeded floor is only $50,036 all-time PnL at rank 1500 (SharpFlow's floor was $247,417, docs/sharpflow-teardown.md:50). The 2026-11-12 snapshot jumped to 2,948 wallets because the benchmark list added 1,008 wallets (summary.json benchmark.list listed=1,972), all hindsight-picked by SharpFlow. Latest full run: 15,247 requests in 1,940 s (summary.json).

Impact: The universe is large and mostly irrelevant, so 'wallets per game' (median 111 on NBA in Nov) is dominated by marginal or non-specialist accounts and by market makers. It also dilutes any proven-wallet logic and wastes the request budget that should go to hot wallets.

Fix: Seed from sport-specific activity: wallets with at least N full-game NBA/NFL/CFB/CBB positions in the last 90 days from /holders and /positions, then apply a PnL gate computed from our own ledger rows. Drop zero-row wallets from the daily poll after a grace period. Do not seed from the SharpFlow list at all, or tag those wallets as 'benchmark copy' and keep them out of any proven rule. Needs a historical backfill.

### [high] No real market-maker filter at ingest; approximations leave large bot volume in the ledger

Evidence: build_pm_ledger.py ingests every universe wallet with no mm gate. Exclusion happens later, only on the card, in build_side_cards.py:86,254 (hedger: >=25% of >=8 markets hedged at the cut) and :465-470 (churn: realized PnL > 0 AND volume/PnL > 100). SharpFlow's own exclusion list is used only in the optional 'sfx' variant and benchmark_source() adds 'board' wallets without applying it (build_pm_ledger.py:486). Using the Dec 3 user_stats (3,883 rows) joined to ledger rows: 99 hedger wallets = 41.8% of all rows (15.5% of stake); 298 wallets flagged by the churn rule = 32.2% of rows (13.4% of stake); 182 wallets with realized PnL <= 0 and volume/|PnL| > 100 are NOT flagged by the churn rule = 7.1% of rows (7.2% of stake). 973 ledger wallets have all-time realized PnL <= 0 (35.7% of stake). Split/merge rows (mm signature, stake booked at 0.5) are 15.0% of NBA, 13.9% NFL, 12.8% CFB, 13.3% CBB rows. Top 10 wallets hold 22.7% of stake, top 50 hold 51.7%. Largest wallet has 50,785 rows and 71% hedged.

Impact: A third or more of the 'sharp' rows come from accounts that are not directional bettors. Money-weighted splits and win rates are contaminated unless every consumer re-applies the card-time exclusions. Loss-making bots escape the churn rule because it requires positive PnL.

Fix: Add a point-in-time mm score at ingest from stored user_stats (maker_rebate > 0, lp pnl, trades per market, hedged share, split/merge share, volume/|PnL| regardless of PnL sign) and write an 'mm' flag on the wallet, applied as of the snapshot date. Exclude flagged wallets from universe-level counts, not only from card display. Apply the benchmark exclusion list to board wallets too. Needs a historical backfill.

### [high] Sample unit is wallet x condition, so n and win rate are inflated by laddered and correlated bets

Evidence: bet_rows (build_pm_ledger.py:239-272) writes one row per wallet x full-game condition x outcome, and hedged is set only within one condition (:268). On sharp-history bets: NBA 182,334 wallet-games produce 477,103 rows (2.62 rows per wallet-game; 32.0% of wallet-games span more than one condition); NFL 49,338 wallet-games, 115,857 rows (2.35). In 24.6% of NBA and 20.5% of NFL wallet-games the wallet holds both teams across ML/spread conditions; 6,885 NBA and 2,788 NFL of those are not flagged hedged (4.1% and 6.6% of stake), and 10.7% of NBA wallet-games hold both Over and Under at different lines.

Impact: A proven rule that counts rows treats a spread ladder plus ML plus total on one game as 3 to 5 independent proofs of skill, so significance is overstated by roughly 2.5x in n. Cross-market hedges and middles are scored as two directional bets.

Fix: Collapse to one sample per wallet per game (net side, dollar-weighted) for any record, n threshold or win rate, as build_pm_wallets.py already does. Extend hedged to cross-market contradiction within a game (team side across ML and spread, Over and Under across lines). Needs a historical backfill.

### [high] CLV wallet scorecards only reach the newest ~2,000 Gamma events and score moneyline only

Evidence: build_pm_wallets.py:158 loops offsets 0..5000 on /events closed=true, but Gamma returns HTTP 422 beyond offset ~2,000-2,100 (probed Dec 3: offset 2000 ok, 3000+ 422). get() treats the failure as no data and breaks. Oldest reachable endDate at the last good page: NBA 2025-10-09, CBB 2026-03-08, CFB 2026-08-29, NFL 2024-09-29. Resulting processed games by month: NBA 2026-01 = 2, 2026-02 = 41 (ledger has 235 and 169 games), 2025-10 to 2025-12 = 0; CBB nothing before 2026-02 (2025-11 to 2026-01 is about 4,300 games in the ledger); CFB nothing before 2026-08 (entire 2025 season missing). Only the moneyline market is scored (:168) with $1,000+ taker trades (:178), so spread and total specialists are invisible. NBA backfill runs at --max=40 per day (update-pm-wallets.yml).

Impact: data/pm_wallet_rank.json and the sharp/dull lists (7 NFL, 14 NBA, 5 CFB, 9 CBB sharp) rest on partial history. CBB and CFB will never backfill with this endpoint, and NBA only catches up if it outruns the shrinking window.

Fix: Walk games by date window with start_time_min/max on /events/keyset (as discover() does) instead of offset paging, treat a 422 as an error not as end of list, and store coverage by month so gaps are visible. Add spread and total CLV samples. State the covered date range on the page next to every CLV tier. Needs a historical backfill.

### [medium] Preseason, summer league and NFL preseason games are in the ledger and the NBA CLV scorecard

Evidence: build_pm_ledger.py has no season filter. Ledger rows (split excluded): NBA 2026-10-01..10-20 preseason: 10,305 rows, 404 wallets, 768 conditions, ROI -1.75%; NBA July 2025 summer league: 611 rows, 54 wallets, ROI +11.49%; NFL Aug 2026 preseason: 3,416 rows, 180 wallets, ROI -2.58%; CFB Aug 2026: 893 rows. build_pm_wallets.py:48-53 skips NBA months 07-09 and NFL 07-08 but not October, so data/pm_wallets_nba.json 'processed' includes 69 games dated 2026-10-03..10-20 (regular season starts 2026-10-21, 11 games that day). CBB skips October. Flag: the summer league slice looks great (+11.49%) but n=611 rows from 54 wallets.

Impact: Thin, non-representative lines and tiny samples feed wallet records and CLV t-scores, and can create or hide 'proven' wallets.

Fix: Tag rows with a season phase from the schedule (preseason, regular, playoffs) and exclude preseason and summer league from every record and scorecard; add NBA October (before the first regular-season date) to skip rules. Needs a historical backfill.

### [medium] Vault game join is missing for a large share of CBB and CFB cards

Evidence: Frozen cards on origin/pm-holders-data (n=1,675): vault block empty on 182 of 1,132 CBB cards (16.1%), 148 of 334 CFB cards (44.3%), 6 of 165 NBA (3.6%), 0 of 44 NFL; 9 NBA, 3 CFB cards have a vault block with no team names. Examples: cfb-abchr-ausp, cfb-bryant-sacred (FCS games Vault does not carry). team_names() (build_side_cards.py:810) falls back to slug abbreviations only for NBA, so CBB/CFB outcome names cannot be mapped to home/away without the Vault game; no Pinnacle tape either (BookTape.game needs a vault key or team pair).

Impact: Those games cannot be graded against a close line or mapped to a side by name, so they are silently missing from line-based records while still counted in coverage.

Fix: Build a Polymarket-slug to ESPN/Vault team-id table for D1 CBB and FBS/FCS CFB, log join failures per day, and show a 'no line' state instead of dropping the card quietly.

### [medium] Six heavy wallets are permanently partial; one wallet failed to read

Evidence: summary.json (2026-12-03 full run): partial has 7 wallets, failed [0xada200...: /positions no response]. state.json: 6 wallets carry partial and a CLOSED backlog window (for example 0x03805a hi=1780109391, about May 30 2026; 0x2005d1 and 0x200ffb flagged on both Nov 12 and Dec 3). Their rows: 0x200ffb 6,262, 0x93118c 5,895, 0x2005d1 4,056, 0x03805a only 14.

Impact: Records for the highest-volume wallets mix a fully read recent window with an unread older book, so n, win rate and ROI are biased for exactly the wallets that move the aggregate.

Fix: Mark partial wallets as 'incomplete book' and exclude them from proven logic until the backlog drains; raise max_pages or page by narrower windows for heavy wallets; alert when a wallet stays partial more than 3 days.

### [medium] Cutoff trusts Gamma gameStartTime with no sanity check

Evidence: bet_rows uses cutoff = gst - 900 (build_pm_ledger.py:247). 29 conditions, 435 rows (NBA 388, NFL 20, CBB 27), stake $1,347,971 and PnL -$33,221, have settled_at earlier than the listed game start (e.g. nba-was-cha-2026-01-24 settled 1.5 h before gst; nba-nyk-phi-2026-05-14 72 h before; push rows are postponements). ML markets resolved less than 1.75 h after listed start: NBA 22 (19 negative), NFL 1, CBB 5. Bets are also filed into month files by UTC (append_bets, :333) while the app reports Central.

Impact: If Gamma's start is later than the true start, in-play fills are counted as pregame (look-ahead). Small today but unguarded; month files split games across the CT month boundary.

Fix: Reject or quarantine rows where closed_at < gst + a sport minimum duration, or gst moved after the wallet's fills; cross-check start against the schedule feed; bucket files by Central date. Needs a historical backfill.

### [medium] Freshness monitoring covers only two files; the play-ledger history has a 20-day hole and cadence slips

Evidence: scripts/check_sharp_freshness.py checks only the newest 'sharp ledgers:' commit (36 h) and v2_plays.json 'updated'. It does not watch pm-ledger, pm-holders or user_stats. On origin/sharp-history, v2_plays.json, picks_ledger.json, v2_watch.json, v2_passed.json and prop_plays.json each have 3 commits total: 2026-11-12 (pm ledger), 2026-12-02 and 2026-12-03 ('sharp ledgers:'), nothing between (the workflow header names 27 failed nightly snapshots Nov 4 to Nov 30). pm ledger commits per CT day: 4-5 on most days against 6 scheduled crons (full 3:20 AM and 11:20 PM CT, priority at 9:20, 12:20, 4:20, 8:20), 3 on Nov 23, 24, 30 and Dec 2, and 1 on Dec 1 (the stall). Ledger age at card cut: NBA p50 6.5 h, max 25.6 h, 3 cards over 24 h; CBB p50 4.6 h, p90 16.8 h, 37 cards over 24 h.

Impact: Point-in-time history of what plays said between Nov 12 and Dec 2 cannot be reconstructed, and a stalled ledger or holders job would not trip an alarm. Hot wallets can be read a day late on a card.

Fix: Extend the check to pm_ledger/summary.json date, per-sport pm_holders status.json and user_stats date, and fail if the newest card build has ledger_run_at older than 12 h. Snapshot the play ledgers on every change, not nightly only.

### [medium] Stale byte-different duplicates are tracked and served; others would run if committed

Evidence: git ls-files shows 5 tracked ' 2' files: sharp-money/following 2.js (42,592 vs 70,090 bytes), sharp-money/side-cards 2.js (160,467 vs 189,335; still carries the older proven wording, 80 'proven' mentions vs 23), sharp-money/new/index 2.html (94,888 vs 182,849), plus two nba docs. Untracked but byte-different from the original: .github/workflows/pm-cards 2.yml (4,570 vs 11,137), pm-holders 2.yml (3,498 vs 3,526), pm-record 2.yml (2,979 vs 4,303), watch-recorder 2.yml (1,418 vs 1,515), scripts/build_pm_ledger 2.py (48,795 vs 51,768), scripts/scan_pm_holders 2.py (33,562 vs 35,349), scripts/build_side_cards 2.py (69,493 vs 107,324), scripts/grade_side_cards 2.py, tests/test_pm_ledger 2.py, tests/test_side_cards 2.py, data/pm_wallets_cbb 2.json (352,533 vs 406,265, dated Nov 13), docs/side-cards 2.md and docs/side-card-record 2.md. Identical copies include pm-ledger 2.yml and nba-repair 2.yml.

Impact: The three tracked sharp-money duplicates are reachable on Pages and show outdated wording and logic. Four workflow duplicates with different content would be scheduled by GitHub as soon as someone commits them, running old logic on the data branches.

Fix: Delete the tracked ' 2' files in a PR, add a .gitignore pattern for '* 2.*', and remove the untracked copies after confirming nothing reads them.

**Open questions:**
- Does the Polymarket CLOSED positions endpoint drop old fully redeemed positions? The ledger can only be checked against Gamma games, not against a wallet's true full history, so 'no row' cannot be told from 'position not returned'. A spot check against /activity for a few heavy wallets would settle it.
- Do the proven-wallet rule and any shown record count preseason, summer league and NFL preseason rows? Not traced here (record logic is another dimension).
- Why did the leaderboard 'all' board return 1,501 to 1,511 entries when depth is 1,500 on most days? Possibly ties or a deeper run option; harmless but unexplained.
- What is the intended horizon for CLV scorecards on CBB and CFB? With the 422 cap, the 2025 CFB and Nov 2025 to Jan 2026 CBB history cannot be scored by build_pm_wallets.py at all.
- Should wallets seeded only because SharpFlow lists them (1,008 on Nov 12) stay in the universe? They add no independent evidence about our own formula.
- Does the NFL series id 12185 change at the next season rollover? The Jan 2026 query returned zero events.

## grading

Settlement is accurate. Grading was re-derived from ESPN final scores, nflverse stats and ESPN box scores, and no graded win, loss or push was wrong. All 3,761 side-card result rows I could join to a game match ESPN (868 of 909 distinct markets, 0 mismatches, 24 overtime games), and the other 214 rows could not be joined for lack of a name match or ESPN final. A further 27,251 Polymarket ledger markets also match ESPN once the sign of old spread lines is fixed (see the spread-line finding). The record arithmetic reconciles exactly: all 402 cards_record cells recompute from the result rows, and flat profit and units recompute on every graded row. The problems sit around the grading, not in it. (1) Gamma's gameStartTime is later than the real tip for 62 events, so 1,866 wallet-ledger rows treat in-play fills as pre-game bets. (2) CBB CLV is never graded although closes are stored. (3) One winning V2 play is stuck as a void. (4) A 50/50 resolution is handled three different ways. (5) Headline ROI uses mid or last price, not the ask. (6) Spread line signs are unreliable in 2025 market history. Records that improve, flagged for monitoring: NFL sf all is 36-18 for +20.5% (n=54 plays on 38 games, z 1.68), and CBB sf all is 75-59 for +10.0% (n=135, z 1.17). Both are in-sample-heavy and correlated within games. Scratch scripts are in /private/tmp/claude-501/s/340578429796/scratchpad/settleaud/.

**Sound, keep:**
- Side-card grading is correct against an outside source: of 909 distinct graded markets, 868 join to an ESPN game and all match, with 0 mismatches. That covers 3,761 of 3,975 result rows, across NBA 338, CBB 219, CFB 203 and NFL 108 markets, and includes 24 overtime games (211 rows). The 41 markets that did not join (214 rows) failed on team-name matching or have no ESPN final.
- Postponed and canceled games are handled right: pepp-ore, loulaf-ncw and oral-creigh resolve 50/50 and ESPN shows Postponed or Canceled.
- Result rows tie to the stored market facts. For all 3,972 rows with a cid, mt, outs, final and line (spreads) equal pm_record/markets.json, the side is in outs, and the slug starts with the event. No play is graded against a different line, side or market than the one stored.
- Profit arithmetic is exact: flat and units_pl recompute on every graded row (0 mismatches), and the 402 cards_record cells (n, w, flat_roi, units_pl) recompute from the result rows. tier_record n and units reconcile with the sf/all rows (NBA 122, -1.45u; NFL 54, +11.06u; CBB 135, +13.49u; CFB 90, -9.68u).
- Close rows: all 1,741 recompute from data/pm_closes.json with 0 differences. The rule of using the last quote before kickoff holds, and CLV is close minus the stored price. The spread-sign convention (stored line belongs to outs[0], the UI negates for outs[1]) is handled correctly in side-cards.js:128 and sv2-record.js:112 for 2026 data.
- Price at the cut is never after the cut: price age ranges from 177 s to 1,790 s (median 280 s). 38 rows use a confirmed-unchanged read and are labeled. Only 3 rows are unpriced.
- The wallet ledger re-derives cleanly: for 27,251 markets from late 2025 on, Gamma `final` agrees with ESPN scores (spread-line sign aside). For all 875,102 bet rows with a market fact, res equals the market final[oi] and pnl equals sh*final-stake. There are 0 duplicate keys, and no decisive market closed before the true tip (settled_at is clean).
- V2 plays: 527 settled props and 120 settled game plays are internally consistent (status, units, price to American odds). All 162 NFL props with an nflverse row match, 63 NBA props over 30 random games match ESPN boxes, and 87 game plays match ESPN scores (0 mismatches). picks_ledger.json: 3,565 settled picks re-graded from exchange_edge_results with 0 mismatches.
- grade_sharp_tape.py reproduces: NFL tests are identical to the stored record, and NBA differs only because newer closes were added (sharp follow n=946, CLV -0.0027, not cleared). Its clustering by game and halves check are sound.
- Row keys are append-only and unique. Rescheduled games (cbb-airf-pacfc) produce two cards, but only one is priced and neither counts.

### [medium] Gamma gameStartTime is later than the real tip for 62 events, so the ledger's T-15 cutoff lands after the game started and in-play fills count as pre-game bets

Evidence: I compared Gamma gst in sharp-history pm_ledger/markets/*.json with ESPN scheduled tip for 8,139 matched events (scripts gstgap.py and latebets.py). 62 events have gst more than 30 minutes AFTER the real tip, up to 29 h (nba-atl-nyk-2026-05-02 +29.0 h, cbb-stetsn-ausp-2026-01-24 +28 h, nba-min-den-2026-05-02 +26.5 h, 20 CBB events at 17 to 28 h). Another 253 events have gst earlier than tip, which is the harmless direction. build_pm_ledger.bet_rows uses cutoff = fact['gst'] - 900. On the 62 late events there are 1,866 bet rows, all src backfill, with $8.33M stake and +$185k pnl. 1,061 rows have a last fill after the real tip and 763 rows have their FIRST fill after the real tip, so they are pure in-play bets graded as T-15 holdings. Whole ledger for scale: 875,102 rows, 753,076 backfill (+$56.1M pnl on $2.575B stake) and 122,026 forward (-$2.31M on $197.4M). For cards, 9 counted frozen cards (7 CFB, 2 CBB) carry start_gap_flag true and are still counts:true. Only 7 of 520 matched card events have a gap over 10 minutes.

Impact: Wallet records, dollar ROI and proven-wallet status include bets placed after the outcome was partly known. The share is small (0.25% of backfill rows), but the rows are large and are exactly the kind that flatter a hindsight-selected wallet. They also fall outside the point-in-time claim the ledger makes.

Fix: Take the cutoff as min(Gamma gst, an independent kickoff such as ESPN or the book tape) - 900. Drop or flag any market whose gst differs from the independent kickoff by more than 10 minutes. Make start_gap_flag cards non-counting. Re-run the ledger rows for the 62 events, and recompute wallet books, proven status and the first_seen splits that read them. Needs a historical backfill.

### [medium] CBB CLV is never graded although 1,098 of 1,237 graded CBB rows now have a stored Polymarket close

Evidence: scripts/grade_side_cards.py:44 has NO_CLOSES = {'cfb','cbb'} with the comment 'data/pm_closes.json has none'. origin/main data/pm_closes.json (generated 2026-12-03T18:30:16Z, about 12:30 PM CT) holds 771 CBB games (kickoff 11-16 to 12-03), 357 NBA and 164 NFL, and no CFB. Running close_for on the CBB result rows gives a close for 1,098 of 1,237 graded rows. Mean CLV is -0.0002 over all of them and -0.0004 over the 109 sf/all rows. cards_record 'waiting' only counts 18 'no close stored yet', all NBA/NFL. docs/sharps-v2-grader-note.md already says every CBB play reads 'No closing price stored yet'.

Impact: The Record page shows no CLV for CBB, the sport with the best-looking record (+10.0%, n=135), and the prereg wording 'CBB has none' is stale. The data say CLV is about zero, so it is a missing check, not a hidden edge.

Fix: Remove cbb from NO_CLOSES, or key it on whether a close exists. Append close rows for the existing CBB results. Close rows are append-only and may arrive late, so this is safe. Update the prereg and Record wording. Needs a historical backfill.

### [medium] A winning V2 game play is stuck as a void (0u) because its final was never stored

Evidence: sharp-history v2_plays.json: id 'b|cfb:289606|ml|home|Stanford to win', status void, units 0, price 0.274, final absent. ESPN 401858272 shows NC State at Stanford Final 28-31 (Stanford won), played 2026-10-23 at 9:30 PM CT. origin/main data/exchange_edge_results.json (1,728 keys) has no 'cfb:289606'. scripts/backfill_edge_results.py and scripts/reopen_v2_game_voids.py only reopen a void once a final is stored, and this one never was. It is the only void game play of 135.

Impact: A +2.65u winner (1/0.274-1) is carried as 0u. The V2 game-play record is understated by that amount, and it shows that a missing-final void is silently biased toward dropping plays.

Fix: Backfill the final for gk cfb:289606 (NC State 28, Stanford 31). Reopen the row and settle it. Add an alert for any V2 game play void older than 7 days, because only the CFB abbreviation join can fail silently. Needs a historical backfill.

### [medium] A 50/50 (push) resolution is treated three different ways

Evidence: (a) grade_side_cards.flat_profit pays 0 on a 0.5 resolution. Polymarket pays 0.5 per share, which is 0.5/price-1. 25 result rows over 6 distinct play-markets (cbb-pepp-ore-2026-11-15 ml/spread/total, cbb-oral-creigh-2026-12-01 ml, cbb-loulaf-ncw-2026-11-14 ml, cbb-wash-utah-2026-11-14 ml) differ by +0.758u at 1u each. (b) Ledger bet rows keep a real pnl on res push (759 rows: -$154.7k backfill, -$34.2k forward). But build_side_cards.positions() (line 357) relabels a position win or loss by the sign of pnl, so 471 backfill rows (222 W, 249 L) and 182 forward rows (67 W, 115 L) from postponed or canceled games count as wins and losses in wallet records and luck. (c) cbb-pepp-ore sf|all rows are status void and excluded from n. The same game's sf|fwd, pub and solo rows are push and counted in n with flat 0. pm_record cards: 3 void and 3 unpriced rows exist, plus 25 push rows. summarize() divides ROI by n including pushes.

Impact: Small in size, but a postponed game can show as a W or L on a wallet and as 0 or void on a play, depending on the path. Pushes dilute the per-play ROI denominator slightly.

Fix: Pick one rule. Either a 0.5 resolution is a refund and is excluded from n, the ROI denominator and wallet W/L, or it pays 0.5/price-1 everywhere. Make positions() honor res=='push'. Re-grade the 3 void sf|all rows to match their siblings. Needs a historical backfill.

### [medium] Headline ROI is priced at Gamma mid or last price, not the ask, and the promised ask ROI line is never produced

Evidence: docs/sharp-card-prereg.md lines 51-53: 'It is a mid or last price, not the ask. A second ROI line at the stored ask is reported when one exists.' grep for 'ask' in pm_record/cards_record.json and in grade_side_cards.py finds nothing. Keyframes carry ba [bid, ask] only from about Nov 13. For sf/all graded plays with a stored ask within 30 minutes before the cut (n=45 of 401): mean ask minus stored price 0.0054, mean bid-ask spread 0.0107, ROI at stored price -2.74% versus at ask -3.80% (CBB n=23 +13.6% to +12.3%, NBA n=20 -11.8% to -12.7%, NFL n=2). The record applies no taker fee.

Impact: Every ROI on the Record and Track pages assumes a fill at mid. A follower pays about 0.5c more, which is roughly a 1.1 point ROI haircut on this slice. The n is tiny, but the direction is fixed. A promised report line is missing.

Fix: Store ask at the cut on every result row (it is already in the keyframe 'ba') and report ROI at ask beside ROI at mid. State plainly that older rows have no ask and are never repriced. Add the fee rule if Polymarket charges a sports taker fee, from a documented figure. Needs a historical backfill.

**Open questions:**
- Did Polymarket actually pay 50/50 on the four decisive-final ML markets (ATL-NYK, MIN-DEN, HOU-LAL, PennSt-Akron)? Only the on-chain payout or Polymarket's resolution page can settle that. Wallet 0xfe787d is down $52.9k on one of them.
- Does Polymarket charge a taker fee on these sports markets, and what is the typical fill versus Gamma mid on a $100 to $1,000 order? The record assumes zero fee and a mid fill, and only 45 plays have a stored ask.
- What is cbb-wash-utah-2026-11-14 (resolved 50/50, 'Washington Huskies' at 'Utah Utes' on 11-15)? ESPN's men's scoreboard has no such game that day, so it may be a women's or non-D1 market under a cbb slug. It could not be verified.
- Why does gameStartTime in Gamma drift later than the real tip for some CBB games (17 to 28 h)? Is it a Polymarket placeholder date, and can the scan detect the drift live so a bet is never graded after tip?
- Should a 50/50 resolution be a refund (excluded) or a 0.5/price-1 payout in plays, and the same in wallet W/L?
- Are the 214 side-card rows that did not join to ESPN (name mismatches such as Miami (FL), Louisiana-Monroe, UNCW, plus 3 postponed games) correct? Their results are plausible but not independently confirmed, and 323 older picks_ledger picks have no stored final.

## leakage

The live card path is point in time. I found no outcome leak and no post-cut input: all 1,675 frozen cards have ledger_run_at before the cut, all keyframe reads precede the cut (0 of 13,299 NBA/NFL markets read after it), and every tape read is capped at t <= cut. Flags re-derive from the tape for 182 of 182 frozen cards. The tier rule re-derives for 195 of 195. 416 shown picks are accounted for: 401 graded, 3 void, 12 pending, 0 dropped. The damage is elsewhere. (1) The audit that justifies V3 tiered its test sides with the current wallet rank file, which includes the games it then tested. (2) 51% of graded plays (206 of 401) get their tier retroactively from a rule written after the results, and the true forward tiers run in the wrong order (Clear 3-10, Thin 26-14). (3) The headline is a post-hoc universe (CFB dropped, CBB re-added after a 13-3 hidden window) on a hindsight-built `all` variant. The `all` variant carries 59% of its plays with no forward counterpart; the forward-only variant has NBA+NFL+CBB at -1.2%, n=216. (4) The staking rules are a replica of SharpFlow rules added on 10 dates between Oct 7 and Nov 10, so they were tuned on outcomes before our first play (Nov 12, 5:45 PM CT). (5) The card and Following pages display wallet "proven" records and "beats the close" tiers whose definitions are survivorship-inflated or mixed. Headline numbers from `pm_record` (read at `origin/pm-holders-data` cf2a6db4c2b3, Dec 4 2026): sf all +13.42u, +3.3%, n=401, se 4.7 (this record improved from -9.05u on the 119 plays in the Nov 18 audit; flagged for close monitoring); headline NBA+NFL+CBB +23.09u, +7.4%, n=311, se 5.5; plays with a tier frozen at lock +11.76u, +6.0%, n=195, se 6.9.

**Sound, keep:**
- Frozen cards are point in time: ledger_run_at is before the cut on all 1,675 cards, keyframe_written is within 380 s of the cut, 0 of 13,299 NBA/NFL market reads fall after the cut, and a card's wallet lists contain 0 wallets with first_seen after the cut (2,295 list entries checked).
- Result rows are append-only: 0 duplicate keys, 0 graded before game start, 416 shown picks = 401 graded + 3 void + 12 pending (0 dropped), the 3 voids are CBB markets with no final.
- Tape reads are capped at t <= cut (sf_signals.ev_read/limit_read, steam_read, flags _by_book). Re-deriving flag states from the tape matches the stored v2.flags on 182 of 182 frozen cards; re-deriving tier from stored facts matches 195 of 195; the 6 move-grade differences are cards with no stored grade block (built before Nov 24).
- The Pinnacle close in pinclose rows is outcome-free and capped at game start. The close_after_cut flag is honest, and GRACE/HELD rules prevent null rows from a stale tape.
- Ledger look-ahead rules hold: settled_at is Gamma closedTime, rows exist only after resolution, src is stamped from first_seen (0 mislabels outside CBB follow-only), and Ledger.stats cuts at settled_at < cut. pm_clv_tiers.fit uses only games started before asof, and sf_tiers freezes the universe at first_seen <= Nov 19 12:00 AM CT. tA/tB/tC rows start at cut 1795135500 (after that time).
- Shadow rows only/two/seas carry an in-sample/forward split at Nov 16 12:00 AM CT (REGISTERED_T) and the Record page splits In-sample/Forward/Since Nov 16 with plain notes. Forward v2_tier log rows match the card's frozen tier (207 of 207 and 0 side or price differences vs the result row) and the two logged after start have counts=false.
- CLV skill persists forward on a clean replication: NBA sharp tier +0.00766 (cluster SE 0.0015, 29 wallets) and NFL +0.00671 (SE 0.00188, 22 wallets) versus dull -0.009 and -0.007 on src=forward rows with daily refits. This is the one measured wallet skill to keep.
- Price staleness is small and stored (price_t on every graded play, 4 plays older than 5 min). The Polymarket price is used for every graded play (price_t present on all 401; no Pinnacle fallback price in the record). Entry-versus-cut and calibration findings of the Nov 18 audit are unaffected by the issues above.

### [high] Nov 18 audit section 4 tiers wallets with the CURRENT rank file, then tests them on the same games (look-ahead); the forward shadows contradict its leads

Evidence: scripts/sharps_audit_nov18/t23.py:3 loads data/pm_wallet_rank.json as it stood on Nov 18. That file is rebuilt from scorecard sums (rank_pm_wallets.py:21 says it stores 'sums, not dated games') that include the Nov 11 to 17 games, and t23.py grades the Nov 11 to 17 keyframe sides by it. docs/sharps-audit-2026-11-18.md section 4 headline leads: 'follow CLV-ranked sharps' NFL +15.2% (n 73), 'fade dull' +9.3% (n 230), NFL +37.1% (n 37). The registered, point-in-time forward shadows from Nov 19 (pm_record, play tA/tB, variant all, graded): tA follow-sharp n=189, 89 wins, -7.46u, -3.9% (se 8.2); tA NFL n=44, -14.38u, -32.7% (se 14.1); tA NBA n=145, +6.92u, +4.8% (se 9.7); tB fade-dull n=16, 5 wins, -5.74u, -35.9% (NBA 0-8, NFL 5-3).

Impact: The 'what the data does hint at' table, the Step 2 candidates A/B/C and the plan to use ranked-sharp and dull money as V3 inputs rest on tiers that saw their own test games. V3 should not inherit those leads. Their forward counterparts are small (tB n=16) and noisy, so they neither confirm nor kill the idea.

Fix: Mark section 4 of the audit as in-sample/look-ahead. Re-run it with tiers fitted by pm_clv_tiers.fit(obs, asof) at each card cut (the card's stored rk, or Ledger.clv_tiers(cut)), never with data/pm_wallet_rank.json. Treat tA/tB/tC forward rows as the only evidence and keep them as shadows. Add an `asof` field and a timestamped snapshot (not an overwrite) for every table a test reads.

### [high] Evidence tiers: half the graded plays have a tier derived after the results, and the plays whose tier was frozen at lock rank in the wrong order

Evidence: Of 401 graded sf-all plays, 195 carry a v2 block frozen at lock (+11.76u, +6.0%, se 6.9) and 206 are derived afterwards by tier_history.derive (+1.66u, +0.8%, se 6.6). The v2t-1 rule was written Nov 23 after results (docs/sharp-tier-v2-prereg.md line 3). Re-deriving the 195 frozen plays with the same code matches 195 of 195, so the derivation itself is faithful. Frozen-at-lock tiers: clear 3-10, -7.70u, -59.2% (n=13, se 21.9); mixed 12-8, +12.5% (n=20); thin 26-14, +13.79u, +34.5% (n=40, se 15.4); contested 69-53, +2.6% (n=122). Retro-derived: 67 plays have no tier ('not derivable': cbb 43, cfb 13, nba 8, nfl 3) and that bucket is +8.46u, +12.6% (n=67, se 12.0); contested n=106, -0.2%; mixed n=14, -44.8%. Only 'a3' (fade-dull) and 'rk' exist from Nov 18/19, so older cards lack facts.

Impact: The tier is marketed as an ordering by evidence. Forward it is inverted, though on tiny cells (Clear n=13). In-sample retro tiers are 79% contested/none, so they say little. The flagged improving slices are thin +34.5% (n=40) and 'not derivable' +12.6% (n=67). Both are selected after the fact. Neither is a signal.

Fix: Do not build V3 weights from v2t-1 tiers. Report tier records with the frozen-at-lock and retro-derived plays in separate columns (the page already has In-sample/Forward buckets; add `src` to the tier_history output). Pre-register one fresh tier hypothesis before reading more forward rows. Keep the 'no tier, no size' rule.

### [high] Headline universe is chosen after results: CFB dropped and CBB re-added after a hidden 13-3 window

Evidence: sf all by sport (pm_record): NBA n=122 -1.45u; NFL n=54 +11.06u (+20.5%); CBB n=135 +13.49u (+10.0%); CFB n=90 -9.67u (-10.7%). 'Headline' NBA+NFL+CBB = n=311, +23.09u, +7.4%, se 5.5, versus all four sports +13.42u, +3.3%, n=401, se 4.7. CBB by period: before the Nov 18 8:31 AM CT flat change n=30, -4.23u (-14.1%); hidden window Nov 18 8:31 AM to Nov 20 4:47 PM CT n=16, 13-3, +9.10u (+56.9%); after the Nov 20 re-add n=89, +8.61u, +9.7% (se 10.6). CFB before Nov 18: n=42, -8.31u. CLAUDE.md records that CBB was shown again on 2026-11-20 at the user's request against the audit's read of CBB -8.0% forward. docs/sharps-strict-rules-2026-11-30.md section 4 'Hide CFB' (+4.1% to +9.1%) is the only rule with p<0.05 (0.048), and it is not significant after its own 19-rule correction. The headline moved from +9.1% on n=266 (Nov 29) to +7.4% on n=311.

Impact: The headline ROI is a post-hoc universe on hindsight-chosen variants. Excluding CFB removes 9.67u and re-adding CBB after a hot window adds +9.10u in 16 plays. This is a record that improves, flagged with n: CBB since re-add +9.7% on n=89, headline since Nov 23 +6.7% on n=167.

Fix: Show all four sports in one table with sport as a column and never headline a subset chosen after results. Freeze the V3 universe and variant in a dated prereg before the next read. If sizing differs by sport, record it as a size rule, not by deleting rows from the denominator.

### [high] The `all` variant (hindsight wallet books) is the headline; 59% of its plays have no forward counterpart and the forward variant is flat to negative

Evidence: sf all n=401 +13.42u (+3.3%, se 4.7). Of these, 238 (59%) have no matching play in the forward-only variant (+3.3%, se 6.2), 144 have the same side in both (+3.8%, se 7.9) and 19 differ in side. sf fwd (wallet books from src=forward rows only) n=295, +6.56u, +2.2% (se 5.7), but headline fwd NBA+NFL+CBB n=216, -2.52u, -1.2% (se 6.6); NBA fwd n=104, -13.46u, -12.9% (se 9.6) versus NBA all n=122, -1.2%; NFL fwd n=18, +0.1% versus NFL all n=54, +20.5% (all-only NFL n=43, +32.0%). CFB flips the other way: fwd n=79, +11.5% versus all -10.7%. Proven wallets at Nov 12 12:00 AM CT, recomputed with Ledger.stats(w, T0): NBA 218 wallets with record 8447-5351 (61.2%), dollar ROI +21.1%; their forward positions 519-463 (52.9%), dollar ROI -16.5%, flat-at-entry ROI +0.7% (n=982, se 3.4). NFL 159 wallets 62.5%/+23.4%, then 59.9%/-12.7%, flat +26.5% (n=519, se 19.5). CFB 63.0%/+22.9%, then 55.2%/-12.9% (n=417). CBB 66.0%/+26.2%, then 63.9%/+12.0% (flat +4.9%, n=554, se 3.7: flagged improving, t about 1.3).

Impact: Backfill rows are past knowledge at each cut, so there is no leak in time. But the universe was the Nov 11 PnL leaderboards (hindsight, per the Nov 18 audit) and 'proven' (n>=6, win rate >=55%, ROI >3%) is picked on records inflated by that selection. The page shows wallet records of 61 to 66% that regress to 53 to 64% forward. Dollar ROI went negative in NBA, NFL and CFB (big stakes lost), while flat-at-entry ROI stayed near zero.

Fix: Make the forward-only variant (src=forward books, or a book that excludes any row before first_seen) the primary record and the only input for any V3 weight. Label hindsight books as 'past record, picked after the fact' on the card. Never display backfill win/loss as a skill claim. Needs a historical backfill.

### [high] The staking formula is a replica of rules SharpFlow added on 10 dates between Oct 7 and Nov 10, so it was tuned on outcomes before our first play

Evidence: scripts/sf_rungs.py lines 59 to 93 hold 14 dated rule constants: STEAM_S/SOLO_Q/FADE_F/PRESS_M 2026-10-07, TRUST 10-09, TM v3 10-13, PEN 10-25, TOP3 10-29, GAP 10-30, EU5 11-05, EU5_BLEND 11-06, T5 11-08, T5_NO_T5 11-10, PU5 11-10. The first shown play was cut Nov 12, 5:45 PM CT. Vault's own forward test of this exact ladder: n=401, +3.3% (se 4.7); lock variant n=196, -13.91u, -7.1% (se 5.6); solo n=404 +13.42u. AGS cut points are the benchmark's 'fitted on the benchmark's picks' (build_side_cards.py ags_side docstring).

Impact: Every constant was set by someone who had seen weeks of SharpFlow results. Replays on backfill that apply the rules by pick date are not tests. Only post-Nov 12 rows can evaluate them, and the size cannot detect a +3% edge (about 4,300 plays for t=2, per the audit).

Fix: For V3, list every constant, who set it and on what data. Re-fit or discard any constant that was not set from a point-in-time Vault sample. Register one formula with a frozen constant table and a start date, and read CLV first.

### [medium] Wallet 'beats the close' tiers mix two definitions of close and the keyframe wins over the true last quote

Evidence: scripts/build_side_cards.py:131 to 160 load_closes: a Vault T-15 keyframe price is used first, and the Pendulum archive last-quote (data/pm_closes.json) only when the keyframe is missing (line 156 `(cid, 0) in out`). Among ledger (cid, outcome index) pairs with a stored close: NBA 11,471 are T-15 keyframe prices and 10,647 are archive last quotes; NFL 2,409 keyframe versus 6,749 archive. So backfill obs are CLV against the last quote before kickoff, forward obs are CLV against the T-15 price, in the same wallet posterior. The page copy says 'beats the close' (sv2-following.js:861). With the same tiers, forward-only CLV by prior tier (my replication, rows src=forward, daily refit, wallet-clustered SE): NBA sharp +0.00766 (SE 0.0015, 29 wallets, n=2,461 wallet-games), dull -0.00916, mid -0.00273; NFL sharp +0.00671 (SE 0.00188, 22 wallets, n=750), dull -0.00732.

Impact: The CLV skill signal does persist forward (about +0.7 cents, t around 5 NBA, 3.6 NFL), so the idea is sound, but its unit changes between history and forward and the label overstates it. The pm_closes feed now runs through Dec 2026, so the better close exists and is ignored for the forward rows.

Fix: Prefer pm_closes last-quote (or Pinnacle close) over the keyframe, fall back to the keyframe, and store `close_src` per observation. Refit tiers on one definition. Keep the keyframe-based number as 'CLV vs the cut' and rename the page text. Needs a historical backfill.

### [medium] Pinnacle CLV column mixes real closes with the price at the cut, and the close is about 21 minutes before start

Evidence: pm_record pinclose rows (n=401): clv readable for 224 plays. close_after_cut is true on only 79 (mean -0.066 pts) and false on 145 (mean -0.035 pts). For false rows the 'close' is the same Pinnacle row the cut saw (scripts/sharps_v2/pinclose.py docstring). Median close_age_min is 21.0. 109 plays have 'ticket_line_not_main_at_close' and 68 'no_tape_rows_for_game'. tier_history.pin_close_pts (line 107) does not check close_after_cut, so 'Pin CLV' on the strict-rules doc (-0.01 pts, n=141) is mostly price versus fair at the cut.

Impact: Statements such as 'Pinnacle CLV on the headline is -0.01 pts (n=141), so no price edge' are not a measured CLV for about two thirds of the plays. A true read-after-cut needs the tape to poll Pinnacle at T-1.

Fix: Report CLV only where close_after_cut is true (n=79 so far), otherwise label 'price vs Pinnacle fair at the cut'. Poll Pinnacle at T-5 and T-1 for locked plays and store the row time on each play. Needs a historical backfill.

### [medium] Tier facts use a Pinnacle fair with no age limit on frozen cards, and 75 of 195 frozen plays have no Pinnacle row

Evidence: For the 195 frozen plays: 120 have a stored exec.pin.t, 75 have none. Age at the cut of the Pinnacle row: median 7.1 min, p90 38.5 min, max 266.2 min; 27 plays older than 30 min, 11 older than 60 min. flags_v2.py:30,168 applies FLAGS_STALE=1800 only to live builds with a heartbeat; docs/sharp-tier-v2-prereg.md line 171 to 173 says frozen cards have 'no staleness rule'. a4 (price at least 0.3 pt worse than fair) and b2 (at least 0.3 better) feed Contested and Clear from this row.

Impact: A stale fair can mark a play Contested/Clear for market moves that happened after the row. It cannot be seen in the tape, which writes only on change. About 14% of frozen plays carry a read older than 30 minutes.

Fix: Store the Pinnacle row age with each tier and flag; set a registered max age (for example 20 minutes) and treat older rows as unknown, as the live card does. Poll Pinnacle at T-20 and T-15. Needs a historical backfill.

### [medium] Audit citation 'CLV persists (rank file rho 0.95)' is a cross-sport correlation at its ceiling, not time persistence

Evidence: data/pm_wallet_rank.json rho value 0.95, ci90 [0.871, 0.95], pairs 601: rank_pm_wallets.py:10 to 12 defines rho as the correlation between a wallet's skill in DIFFERENT sports, and its docstring line 21 says a within-sport time split is not possible from the scorecards. docs/sharps-audit-2026-11-18.md section 4 cites it as persistence. Real time persistence: pm_clv_tiers backtests in data/pm_clv_tiers_backtest_nba.json (sharp +0.00464, SE 0.00058, n=2,061 over 4 weekly steps) and nfl (sharp +0.00758, n=1,343), measured on the Nov 11 hindsight universe; my forward-only replication (previous finding) gives sharp +0.00766 NBA (29 wallets) and +0.00671 NFL (22 wallets).

Impact: The conclusion (CLV is the skill measure) survives, but on the clustered forward evidence, not on rho 0.95.

Fix: Correct the audit text. Quote the walk-forward and forward-only numbers with wallet-clustered SE and wallet counts, not wallet-game counts.

**Open questions:**
- Does a fully exited position (sold before T-15) change a wallet's tier? The ledger drops them (34,738 'exited_or_no_pretip' conditions on the last run, not split from 'no pre-tip fill'). Should V3 count exits as part of skill?
- Should V3 use Pinnacle's last pre-start row as the CLV close (needs T-5 and T-1 polls) or the Pendulum archive last quote? The current tape can show a true after-cut close on only 79 of 224 readable plays.
- Is the CBB hidden-window 13-3 (n=16, Nov 18 8:31 AM to Nov 20 4:47 PM CT) the reason CBB was re-shown, and should a decision rule for adding or hiding a sport be registered before results are read?
- The benchmark (SharpFlow) rules: which constants were set by a documented method and which by trial on results? A dated changelog of their rule changes would tell V3 what to keep.
- Are the proven-wallet dollar ROIs of -16.5% (NBA) and -12.7% (NFL) forward versus flat-at-entry ROIs near zero a stake-size effect (large positions lose) that a size-aware V3 could use? I did not test it.
- pm_agree derive rebuilds tiers 'as of firstSeen' from today's closes and ledger. Do you want it re-run on a pinned snapshot before any agree total is read?

## wallets

Answer to the headline question: there IS one wallet-level skill measure that is out-of-sample positive, and exactly one: closing-line value (CLV vs the T-15 close) from the ledger tiers (scripts/pm_clv_tiers.py), evaluated point in time on forward-only positions. NBA CLV-sharp wallets next week: +0.69 pts, 95% CI [0.44, 1.00] (2,487 positions, 28 wallets, wallet-clustered bootstrap). NFL: +0.70 pts [0.41, 1.23] (716 positions, 18 wallets). Dull wallets are -0.92 (NBA) and -0.74 (NFL). It persists: split-half correlation of wallet CLV is 0.49 NBA and 0.55 NFL, and 24 of 28 NBA and 17 of 18 NFL sharp wallets are positive forward. It survives removing hedger/churn wallets (NBA +0.72 [0.36, 1.18], 19 wallets; NFL +0.86 [0.32, 1.48], 21 wallets). It does NOT convert to money a follower can get: following sharp-tier positions at the T-15 close returns +2.0% [-1.9, +6.1] NBA and -3.5% [-14.6, +6.3] NFL, no different from mid or dull wallets, and the live tape (data branch pm-holders-data, pm_tape/tape_record.json) shows following at the ask is -0.29 pts (se 0.24, n 903) in NBA while the same wallets' own CLV is +1.28 pts; NFL +0.96 pts (se 0.46, n 88, too few). Every outcome-based measure is noise: split-half correlation of win-minus-price edge is 0.029 NBA, 0.040 NFL, -0.019 CFB, 0.006 CBB, and the card's "proven"/"hot" label (n>=6, win rate>=55%, ROI>3%) is passed by chance by roughly 80-90% of the wallets that pass it (NBA 408 observed vs 341 expected under fair coins) and forward ROI/CLV is no better than not-proven (NBA CLV -0.61 vs -0.40 pts). CFB and CBB have no testable CLV tier at all yet. Sample sizes: CLV tiers rest on 6 weekly folds (NBA, from Oct 24 2026) and 9 (NFL, from Sep 30); all flagged for close monitoring. Scratch scripts and outputs are in /private/tmp/claude-501/s/340578429796/scratchpad/wallet/work/ (load.py, obs.py, wf.py, wf2.py, pers.py, noexcl.py, luck.py, provenfwd.py, rankho.py, sharplist.py, char.py, active.py).

**Sound, keep:**
- CLV-posterior tiering (scripts/pm_clv_tiers.py with shrinkage from rank_pm_wallets.py) is point in time, uses stored closes only, and reproduces: NBA sharp +0.69 pts [0.44, 1.00] and NFL +0.70 [0.41, 1.23] forward-only with wallet-clustered intervals. Keep it as the single skill definition.
- Tier persistence is real: sharp wallets stay sharp (6/6, 13/16, 14/15, 19/21, 21/24 NBA folds; never flip to dull), split-half correlation of wallet CLV 0.49 NBA and 0.55 NFL, versus 0.03 to 0.04 for win-minus-price edge.
- The skill survives removing hedger/churn wallets (NBA +0.72 [0.36, 1.18], NFL +0.86 [0.32, 1.48]) and removing the top 3 wallets (+0.78, +0.85), so it is not a single market maker.
- The point-in-time rule in the tier plays (first_seen before registration, cut-time tiers, excluded wallets dropped, one play per group) and the frozen tier prereg are well designed and honest; the tape recorder (pm_sharp_tape.py) measures what a follower actually gets at the ask, which is the right test.
- Dull wallets are genuinely negative forward (-0.92 NBA, -0.74 NFL) but fading them loses to the spread (tape dull:fade -1.05 and -1.19 pts), correctly reported as not_cleared.
- Min-30-games gate, n>=5 prior, DerSimonian-Laird prior and median pooled variance are sensible and conventional, not tuned.
- Active wallets are enough for context: NBA median 227 wallets per game day (184 with a $250+ position, 11 to 18 CLV-sharp), NFL 142 (108) per game day; no forward day had zero CLV-sharp wallets.

### [critical] The 'proven' / 'hot' wallet label is mostly luck and has no forward signal

Evidence: Rule at scripts/build_side_cards.py:80 and :452 (PROVEN_N, PROVEN_WR, PROVEN_ROI = 6, 0.55, 0.03; proven = n>=6 and win rate>=55% and dollar ROI>3%). Null test (luck.py): shuffle each wallet's outcomes as Bernoulli(entry price), count wallets passing. Observed vs expected by chance: NBA 408 vs 341 (n>=6 wallets 1,519); NFL 261 vs 239 (960); CFB 145 vs 132 (567); CBB 126 vs 116 (503). So 84% (NBA), 92% (NFL), 91% (CFB), 92% (CBB) of the proven count is what luck alone produces. Forward test (provenfwd.py, point-in-time state, forward rows only, game-clustered CI): proven vs not-proven ROI at entry NBA +1.08% [-3.07, 5.69] n 5,513 vs +1.97% n 38,070; NFL +2.98% n 1,008 vs +3.50% n 7,810; CFB -0.18% n 885 vs +0.93%; CBB +3.56% n 1,969 vs +4.19%. CLV forward: NBA proven -0.61 pts vs not-proven -0.40; NFL -0.40 vs -0.26. Split-half correlation of per-wallet win-minus-entry-price edge (wallets with 30+ decided positions): NBA 0.029 (n 902), NFL 0.040 (464), CFB -0.019 (297), CBB 0.006 (255).

Impact: Every surface that says proven/hot/sharp-by-record (side cards, Top-of-card wallet lists, Following, V2 facts a1 and b4 'past-winner', the 'Contested' tier that holds 122 of 195 logged V2 plays) is built on a label with zero measured predictive value. Previous audit (docs/sharps-audit-2026-11-18.md) said the same on backfill; this confirms it on a larger forward window.

Fix: Retire the n>=6 / 55% / 3% definition as a skill claim. Keep it only as a descriptive 'won money so far' badge, rename it, and never use it as a V2 fact (a1, b4). If a record-based label is kept it needs n>=100 decided positions and a luck test (the existing exp_w / luck_p fields already compute this) before any badge. Needs a historical backfill.

### [high] CLV vs the close is a real, persistent wallet skill, but it is entry-price skill, not a copyable edge

Evidence: Walk-forward re-run of scripts/pm_clv_tiers.py on origin/sharp-history ledger plus data/pm_closes.json plus T-15 keyframes (wf.py, wf2.py). Weekly folds, forward-only positions, wallet-clustered bootstrap: NBA sharp +0.69 pts [0.44, 1.00] n 2,487 w 28; mid -0.23; dull -0.92 [-1.15, -0.73] n 9,668 w 122. NFL sharp +0.70 [0.41, 1.23] n 716 w 18; dull -0.74 [-0.98, -0.52]. Matches docs/pm-clv-tiers.md (NBA +0.46/-0.79, NFL +0.76/-0.78 on all rows). Persistence: sharp-to-sharp next week 6/6, 13/16, 14/15, 19/21, 21/24 (NBA); never a sharp flipping to dull in any fold. Economic test: sharp-tier forward positions bought at the close mid return NBA +1.99% [-1.95, 6.10], NFL -3.53% [-14.59, 6.33]; at close+1c NBA -0.35% [-4.08, 3.40], NFL -6.34% [-16.53, 1.99]; dull wallets at close mid are +3.50% NBA, so there is no tier separation in ROI. Tape (pm-holders-data:pm_tape/tape_record.json): sharp:follow at the ask NBA mean -0.287 pts se 0.238 n 903 (wallet_clv +1.28, slip 1.57); NFL +0.955 se 0.457 n 88 read 'too_few'; dull:fade NBA -1.05 pts se 0.08 n 4,282; NFL -1.19 se 0.12 n 712.

Impact: Wallet CLV skill is the only wallet-level measure with out-of-sample positive evidence and it should be the sole basis for any wallet tier. But the evidence says it is a context fact ('this wallet gets better prices than the close'), not a bet. Following it (tA) and fading dull (tB, tC) both lose to the spread at the ask. Flag for close monitoring: NFL sharp follow +0.96 pts is n 88; NBA sharp-tier ROI at own entry is +4.40% [0.20, 9.88] n 2,487 (w 28), not copyable.

Fix: Make CLV posterior (point in time, per sport, min 30 distinct games, forward-evaluated) the single wallet skill table for V3. Publish it as a context line with its sample sizes. Do not score tA/tB/tC as bets until tape CLV at the ask clears 2 se with n>=300. Do not describe any tier as 'proven' unless it is this one.

### [high] Churn exclusion skips every wallet with non-positive PnL, so a 588,000-trade market maker leads the most plays

Evidence: scripts/build_side_cards.py churn(): returns False when realized_pnl <= 0 (`if not pnl or not vol or pnl <= 0: return False`). Wallet 0xdc41c39b95453c943174f369926018f6963bdd7e: all-time realized PnL -$1.51M on $95.1M volume and 588,094 trades (ledger user_stats 2026-12-03), hedged-market share 12.1% NBA, 8.9% NFL, 6.1% CFB, 7.1% CBB (below the 25% hedger line), so it is not excluded. It is lead_w on 43 of the 168 V2 logged plays that have a lead wallet (25.6%), all CBB (pm-holders-data pm_cards/*/v2_tier, 195 plays). 261 of 3,879 wallets with stats have realized PnL <= 0 and volume over $5M and can never be flagged churn.

Impact: The 'lead wallet' shown on CBB plays is largely one high-volume flow trader whose positions are not directional bets. Concentration: top 3 lead wallets drive 38.1% of lead-wallet plays. Any card that counts its money as a sharp/hot side is contaminated.

Fix: Flag churn on volume and trade count regardless of PnL sign (for example volume per position, trades per game, or volume_usdc above a fixed multiple of ledger stake), and cap any one wallet's share of lead_w / agree totals. Rebuild the logged tiers and lead_w for history with the corrected exclusion. Needs a historical backfill.

### [high] Exclusion (hedger/churn) is applied to tier plays but not to the CLV tier counts, V2 facts, or the rank file

Evidence: sf_tiers.tier_plays drops cls=='excluded' wallets, but rk_side() (scripts/build_side_cards.py:959-966) counts every holder over $250 including excluded, and scripts/sharps_v2/plays_v2.py:110-115 builds facts a2 and b1 from rk.sharp_n. Of the 26 NBA CLV-sharp wallets, 6 are hedger-excluded by the system's own rule and 8 are churn-flagged; the 7 largest sharp wallets by observations are mostly excluded ones and supply 58% of sharp-tier observations. NFL: 3 hedger, 7 churn of 29. Of 25 rank-file 'proven' wallets, 12 meet hedger/churn; the 10-wallet holdout is 56% one wallet (0x52685279, 157 of 279 NBA games), a hedger (hedged share 0.69 NBA).

Impact: 'N price-sharp for / against' on cards and V2 tier facts a2/b1 (Contested/Clear) are partly market-maker flow. The sharp tier still has skill after exclusion (+0.72 NBA, +0.86 NFL), but the counts shown to users are not the clean set.

Fix: Drop excluded wallets before pm_clv_tiers.observations() and before rk_side(), or store tier and excluded together and filter in plays_v2. Re-derive logged V2 facts a2/b1 and tier labels for history. Needs a historical backfill.

### [high] Cross-sport rank file depends on a rho estimate pinned at its cap; the holdout is 10 wallets and one wallet dominates

Evidence: data/pm_wallet_rank.json: rho value 0.95, ci90 [0.871, 0.95], 601 pairs; scripts/rank_pm_wallets.py clamps at 0.95 (`min(0.95, ...)`). Re-running the hold-out (rankho.py) with wallet-level bootstrap: rho 0.95 -> proven+ 10 wallets, 279 NBA games, +0.87 pts [0.50, 2.02], probable+ 29 wallets +0.83 [0.35, 1.36], dull 78 wallets -0.44 [-0.79, -0.22]. Same code at rho 0.60 -> NO wallet reaches proven, probable+ is +0.93 [-0.26, 4.57] (7 wallets); at rho 0.30 nothing tiers. One proven+ wallet has 1 game at +36.5 pts. Counts written: 25 proven, 46 probable, 105 watching, 263 dull; 15 of 25 proven have 30+ NBA games, 10 have under 5.

Impact: The file tiers wallets with 0 to 4 NBA games as proven on borrowed NFL/CFB data, and the claim that it holds out of sample rests on an estimator at its boundary. It is also the seed list for the ledger universe (RANK_FILE in scripts/build_pm_ledger.py), so its labels shape who gets tracked.

Fix: Do not publish a pooled-rho tier. Either estimate rho with a proper posterior (profile likelihood, report it as an interval) and propagate the interval into p, or drop cross-sport pooling and tier within sport only (the ledger tiers already do). Report the holdout with wallet-clustered intervals and with the largest wallet removed. Needs a historical backfill.

### [medium] Scorecard 'sharp' (t>=3) and its FDR use a normal p-value on 5 to 15 game samples, so false positives are understated 3x to 4x

Evidence: scripts/build_pm_wallets.py rule: min_games 5, t>=3 per game, q is Benjamini-Hochberg; stored p for a wallet with t=2.08 and 29 games is 0.019, which is the normal tail, not t(28). Monte Carlo (null mean 0, per-wallet df from its game count): expected false t>=3 passes NBA 4.35 (tested 799, observed 15), NFL 3.18 (556, observed 7), CFB 0.39 (61, observed 5), CBB 0.96 (144, observed 9); a normal null says 1.08, 0.75, 0.08, 0.19. 24% to 29% of tested wallets have 10 or fewer games; 9 of the 36 sharp across sports have 9 to 11 games. fdr.pass_fdr_and_t3 equals pass_t3 in all four files, which hides the problem.

Impact: About a third of the NBA scorecard sharp list and nearly half of NFL is expected by chance. These lists feed the Accounts page and wallets universe. Real signal still exceeds chance (15 vs 4.35 NBA, 9 vs 0.96 CBB), so the list is not empty of skill, just overstated.

Fix: Compute p with the t distribution (or permutation), apply BH on those, and require 15 or more games. Show the expected-by-chance count beside the list. Needs a historical backfill.

### [medium] Three different 'sharp' definitions are live and barely overlap

Evidence: Overlap computed today (overlap.py inline): NBA scorecard sharp 14, ledger CLV-sharp 26, rank-file proven 25: scorecard and ledger share 3; rank-proven and ledger share 5; rank-proven and scorecard share 8. NFL: scorecard 7, ledger 29, shared 2; rank-proven and ledger 4. Dull: NBA ledger 145 vs scorecard 33 share 2. Different units too: scorecard is relative CLV, taker-only $1000+ trades vs 10-minute VWAP close; ledger tier is absolute close minus average entry of positions held at T-15; rank file is cross-sport posterior of the scorecard unit. Only 9 of 14 NBA scorecard sharps even appear in the ledger CLV observations (3 sharp, 3 mid, 3 thin).

Impact: A wallet can be 'price-sharp' on the Accounts page, absent from the ledger tier, and 'proven' in the rank file, so the pages contradict each other. None of the definitions has been tested against another.

Fix: One skill table, one unit, one point-in-time definition (the ledger CLV posterior). Keep the scorecard only as a discovery feed for adding wallets to the universe, and label it as such.

### [medium] CFB and CBB have no wallet skill measure at all

Evidence: pm_clv_tiers.fit returns params None for CFB and CBB at any fold (fewer than 30 wallets with 5+ games and a close; closes exist only from Nov 11 for CFB and Nov 15 for CBB in data/pm_closes.json). Scorecards: CFB tested 61, 5 sharp, 2 dull; CBB tested 144, 9 sharp, 5 dull; only 3 of 9 CBB scorecard sharps are in the ledger. Active wallets per game day (forward, ledger): CFB median 68 (46 with a $250+ position) on 3 games a day; CBB median 75 (42 with $250+) over about 50 games a day, roughly one sizeable wallet per game.

Impact: Any college sharp or hot label is unvalidated and the data is too thin to carry one; CBB plays at about one holder per game are single-wallet claims.

Fix: Show no wallet tier on CFB/CBB until 30 or more wallets have 30 graded games with stored closes; keep the context-only money share. Add the CBB close feed (pm_closes covers CBB only from Nov 15).

### [medium] Leaderboard and benchmark seeding makes all backfill wallet records hindsight; only the forward slice can be used

Evidence: origin/sharp-history pm_ledger/first_seen.json: 1,963 wallets entered on 11-11 and 1,011 on 11-12 (PnL leaderboards, the SharpFlow sharp list, scorecard sharp/dull and rank-file tiers per scripts/build_pm_ledger.py:55-75), then 9 to 137 per day from fat-ticket discovery ($2,000 positions). Backfill rows: NBA 410,538 vs forward 66,565; NFL 103,273 vs 12,584. CLV tiers as built fit on both, so a wallet's tier rests mostly on selected-after-the-fact games. Evaluating tiers only on forward rows (src=forward) still gives NBA +0.69 and NFL +0.70, so the CLV result survives, but nothing in a backfill record is a performance claim.

Impact: Any 'since April' wallet record on the Following page or in the wallet sheet looks better than the live forward record can be. The forward window is 21 NBA game days and 11 NFL game days.

Fix: Show forward-only records beside any backfill record, and mark backfill clearly. For tier fitting keep backfill as prior information but report skill only on forward positions.

### [medium] Ledger only records positions still held at T-15, so fully exited positions are invisible to every wallet record

Evidence: scripts/build_pm_ledger.py header: a position fully sold before the cutoff is not a bet and writes no row (counted only in run summary as exited_or_no_pretip: 30,127 vs 1,392 graded in the sampled run, which also includes games the wallet never touched pre-tip). Partial exits are 2.5% of NBA rows (2,503 of 97,211) and have CLV +0.02 pts vs -0.33 for no exit.

Impact: A scalper who stops out losers and holds winners shows higher CLV and win rate than they earned. It cannot be sized from the ledger, so it is an untested upward bias on CLV tiers and every ROI shown.

Fix: Write a row (flagged exited) for fully sold positions with the exit price, and recompute CLV and ROI on entry-to-exit. Until then label CLV 'positions held at the cut'. Needs a historical backfill.

**Open questions:**
- How much of ledger CLV is maker fills (resting orders earning spread) versus information? The ledger has positions, not maker/taker flags. The tape has bid/ask at each detected trade (pm_tape/*.jsonl) and could classify fills; the scorecard (taker-only) shares only 3 of 14 NBA sharps with the ledger tier, which is consistent with a maker component.
- What is the size of the exit-survivorship bias (positions sold before T-15 leave no row)? It needs the exit rows written before it can be measured.
- Does CLV skill pay at speed? Tape sharp:follow NFL is +0.96 pts (se 0.46, n 88): needs 300 or more trades before a read. NBA at the ask is -0.29 (se 0.24, n 903); a faster feed than the 2 to 4 minute data-api lag is the only lever.
- Why do all tiers show +2% to +3.5% ROI at the NBA close in the forward window (dull +3.50% [1.65, 5.52] n 9,668)? The earlier all-holder keyframe test found +0.2%. It may be selection by the wallet-position filter or a short-window season effect; do not read ROI-at-close as an edge until it is explained.
- Should the proven badge be kept at all? User decision on 2026-11-11 (CLAUDE.md) keeps flat 1u on all tiers; this audit says the label itself carries no forward signal, but the size rule is the owner's call.
- Fold dates in the walk-forward use a fixed UTC-6 offset (Central standard time); the October folds fall in daylight time, so labels can be off by an hour. It does not change any result.

## rules

Our play rules are a Nov 11-12 snapshot of SharpFlow's press ladder (scripts/sf_rungs.py, last edited 2026-11-12), and SharpFlow has since retired or replaced most of what we copy, so we are not copying what their site shows today. The rules we do run act only as inclusion filters, because the shown size has been a flat 1u on NBA, NFL and CBB plays since Nov 18. The wallet-quality flags behind 52% of plays ("proven", "trusted") have no forward predictive value in the ledger. Every evidence-stricter variant of our own plays scores below the shown record (sf +3.5%, n=382). The positive slices (CBB, NFL, GAP-LEAD and TOP3-PICK) are small, in-sample, and depend on backfill rows or on games with no Pinnacle tape. All numbers below are flat 1u at the stored Polymarket price on graded sf plays, variant all, Nov 12 to Dec 2 2026 (n=382, 214-168, +13.53u, +3.5%), from origin/pm-holders-data. Scratch scripts are in /private/tmp/claude-501/s/340578429796/scratchpad/playrules/ (a1.py to a9.py, trusted_fwd.py, trusted_fwd2.py, sfpnl.py). Every record named here as improving is flagged for close monitoring with its n.

**Sound, keep:**
- Flat 1u grading is arithmetically right: 0 mismatches between row flat and (1/price - 1 or -1) on all 382 graded sf plays; no duplicate event|market rows (a1.py).
- Point-in-time discipline holds in code: wallet books use rows settled before the cut, first_seen <= cut, market_books and t5 use t < cut and game date < pick date, tape reads stop at the cut.
- The side pick never stakes both sides in the sf block's final output, and the hedge collapse is stated in the card docstring.
- odds_cap and the -425 favorite mute match docs/STAKE_PATHS_AND_SIZING.md (+121 to +150 at 2.5u, +151 to +199 at 1.5u, +200 at 1u, longer 0).
- Gaps are documented and printed on every card (sf_rungs.MISSING, price_src, top3_price_src), and the shadows are derived from frozen fields so they cover all cards.
- The Nov 18 and Nov 30 audits already label the record in-sample and context-only, and the code keeps sharp money out of Top Reads, SM_GATE and agree totals.
- The cleanest evidence we own is CLV against the close and forward-only reads; SharpFlow's own docs moved to line-movement (CLV) standing, which agrees with our Nov 18 plan.

### [critical] Our port is a stale copy of rules SharpFlow has since retired or replaced

Evidence: scripts/sf_rungs.py last changed 2026-11-12 (git log: feaa96d5434, 38cff372011, daadce5b198). The GitHub API for dpk1212/nhl-savant shows about 70 non-auto commits to src/lib and scripts/syncPickStateAuthoritative.js since 2026-11-11. Changes include: 11-15 'Stop the top-3 pick rung from ranking and sizing' (0bdd7cb3); 11-16 'Stop the edge-under-5 mute' (6b992027); 11-20 trusted list, a daily wallet standing built from Pinnacle line movement toward the wallet plus win rate vs own prices, trusted at >=0.80 (d5169e38, 5c47dedb); 11-23 moneyline ladder 4/3/2.5/2/1 where 'TRUST-G and GAP-LEAD no longer keep a moneyline stake' (fadc486a); 11-22/23 trusted spread path and trusted total path that 'own the stake' and replace older rungs (49bab0c5, 3b500492); 12-01 board score, a wallet score from SharpFlow's own stored sides (713c6165, 8ffd1195). docs/STAKE_PATHS_AND_SIZING.md in that repo says of the old kept moneyline rungs: 'TRUST-G 50-48, -10.1u on 234u; GAP-LEAD 3-7, -4.8u'. It also says the moneyline trust score's fitted weight on results 'has been 0 on moneylines every morning checked', that 'past moneyline profit has not predicted the next moneyline bet on this data', and that 'The cuts, groups, and K were set on this same window' (in-sample). Their current record from https://nhlsavant.com/sharp-flow-pnl.json (generated 2026-12-03, staked, not cancelled, not tracked): NBA since 11-12 is 55-29, +29.5u on 201u (+14.7%), n=84, flat 1u +27.1%; NBA since 11-23 is 41-18, n=59. Those are V13-ML 24-5 (n=29), LIST-SPREAD 15-8 (n=23) and BOARD 4-4 (n=8). Ours, same sport: NBA 63-50, +1.0%, n=113 (a1.py). Their older teardown number: NBA all-time -5.71% (docs/sharpflow-teardown.md section 5).

Impact: The owner compares us to a system that no longer runs the formula we ported. Their recent NBA wins come from rules fitted on Oct 6 to Nov 30 data and sized up to 4 to 6u. They are improving records on small n and in-sample; flag for close monitoring (n=84 NBA since 11-12; n=29 V13-ML). No amount of tuning our port toward their Nov 11 rules can reproduce their current results. Their published top-line number is mostly weighted by units and in-sample.

Fix: Stop treating sf_rungs.py as 'SharpFlow's rules'. Rename it as the frozen Nov 11 snapshot. Decide explicitly between (a) tracking v13 (trusted list, ML ladder, spread and total paths, board score), which needs their morningRank/trusted data or a Vault rebuild of it, and (b) dropping replication and building V3 from our own forward evidence. If (a), re-port from the current repo and diff it against sf_rungs.py rule by rule. Pre-register before showing any record, since their cells were chosen on the window they report.

### [high] The wallet-quality flags that drive most plays ('proven' Door-2 and 'trusted' tier>=4 STABLE_ON) have no forward signal

Evidence: Trust rungs (TRUST-G 100, TRUST-S 69, TRUST-T 28) are 197 of 382 plays (52%). 72 plays (19%) have zero proven wallets on the shown side (a5.py). I computed the sf_rungs.trusted() flag and the Door-2 test (n>=6, wr>=55%, dollar ROI>3%) for every position, using only that wallet's bets dated before the position's day, over sharp-history pm_ledger rows where every row is src forward and dated on or after 2026-11-11, and graded flat 1u at the wallet's average entry price (trusted_fwd2.py). ALL four sports: trusted n=2,066, win 49.8%, ROI -0.7% (se 2.5) vs not trusted n=49,589, +3.0%; proven n=5,029, win 53.4%, avg price 0.545, ROI -1.2% (se 1.5) vs not proven n=46,626, avg price 0.496, +3.3%. NBA: trusted +1.2% (n=774) vs +1.9%; NFL: trusted -6.6% (n=402); proven -4.7% (n=828). Caveats: entry price, not follower price; rows in one game are correlated, so real se is larger.

Impact: Door-2 selects favorite buyers: win rate 53% at a 54.5c price. A 55% win-rate cutoff ignores price, so 'proven' means 'bought favorites that won' and pays nothing forward. The trust tier is the same win-minus-price statistic computed on the same history it is selected from. This extends the Nov 18 finding (forward proven -6.4%, docs/sharps-audit-2026-11-18.md) to the trusted flag. It matches SharpFlow's own admission that results-based trust fit weight 0 on moneylines, which is why they moved to line-movement (CLV) standing on Nov 20.

Fix: Remove win rate and dollar ROI as wallet-selection inputs for any rung. Use only a point-in-time CLV standing (scripts/pm_clv_tiers.py, the Step 1 plan in the Nov 18 audit). Judge rungs forward-only. Until then label every TRUST-* and PRESS play 'wallet record, no forward evidence'. Needs a historical backfill.

### [high] The record we show comes from an unregistered rule, and every stricter, more evidence-based variant scores lower

Evidence: a9.py, variant all, counts true: sf n=382 +3.5%; pub n=280 +0.7%; only n=201 +1.2%; two n=74 -3.4%; seas n=194 +1.8%; tA (CLV-sharp follow) n=178 -4.1% (NFL n=44 -32.7%); tB n=15 -31.6%; tC n=6 -61.7%. The pre-registered lock rule: n=187, 118-69, -7.1% (NBA n=62, -16.4%). By proven wallets on the side: 0 for / 0 against n=59 +14.9%; 2 for / 0 against n=43 -8.0%. By AGS score of the shown side (a8.py): <=0 or none n=95 +12.5%; >=0.781 n=206 +1.5%. 25% of plays carry a non-positive AGS score and ride the TRUST bypass, which the benchmark mutes.

Impact: The more a play looks like 'sharp wallets agree', the worse it does, and the best slices are plays with no proven wallet. The headline +3.5% (and CBB +8.8%, NFL +20.5%) is not evidence that the wallet formula works. The one clean pre-registered rule is negative. The in-sample slices that help (no-proven-for, AGS<=0, n=95, n=59) are post-hoc and flagged for close monitoring.

Fix: Show the pre-registered lock record next to sf wherever the headline appears. Do not describe sf or the V2 tiers as sharp evidence. Re-register one V3 rule before the next sample and score only that.

### [high] The best slices depend on backfill (hindsight) wallet books; forward-only books tell a different story

Evidence: a3.py. Variant all (all ledger rows incl. src backfill): NBA n=113 63-50 +1.0%; NFL n=54 36-18 +20.5%; CBB n=125 +8.8%; CFB n=90 -10.7%. Variant fwd (forward rows only): NBA n=96 45-51 -14.3%; NFL n=18 +0.1%; CBB n=77 +9.7%; CFB n=79 +11.5%. Only 149 market groups are shared; 233 plays exist only in all, and 43 of the 54 NFL plays are all-only (31-12, +32.0%). 121 plays exist only in fwd (-0.1%). scripts/build_side_cards.py builds stats() from all rows (the benchmark's way) and variant all is the displayed one.

Impact: NFL +20.5% (n=54, 43 of them all-only) is an improving record that rests on leaderboard-selected history; flag for close monitoring, n=54. NBA flips from +1.0% to -14.3%. The V2 tier record, the shadows (only/two/seas) and the strict-rules doc all inherit variant all.

Fix: Make the fwd variant the primary record and label all as hindsight. Re-derive the tier record and the strict-rules tables on fwd, and change the page headline. Needs a historical backfill.

### [high] Rules fail open when Pinnacle steam is unreadable, so the filter differs by data coverage (CBB mostly)

Evidence: a4.py. Steam is None on 132 of 382 plays (35%): no_tape_rows_for_game 68, ticket_line_not_main_at_cut 56, side_not_mapped 8. CBB: 73 of 125 plays unknown. sf_rungs.apply_t5 returns UNDECIDED_STEAM_UNKNOWN and keeps the stake, and edge-under-5 keeps it too. Chain counts (a2.py): t5_no_t5_st_undecided 64 (n=64, +15.5%), t5_undecided 35 (+12.4%), edge_under_5_undecided 9 (-10.8%). CBB with a steam read n=52 +1.1% vs unknown n=73 +14.3%. NBA steam on n=40 -4.6%, off n=61 +0.7%, unknown n=12.

Impact: Where a tape exists the benchmark's mute rules remove plays, and where it does not they never run, so the unfiltered games enter the record. CBB's +8.8% is mostly n=73 plays with no gate applied. Steam-on plays do not outperform (NBA -4.6% n=40, CBB -3.8% n=25, CFB -25.5% n=29).

Fix: Treat 'steam unknown' as no play (fail closed) or report it as a separate bucket. Do not let a missing data source loosen a rule. Backfill the record split by steam known / unknown. Needs a historical backfill.

### [medium] Which rules drive the shown record: the sizing ladder is irrelevant, inclusion rungs matter, and one rung name hides two rules

Evidence: The shown size is flat 1u (plays_v2.shown_units_at, FLAT_FROM 2026-11-18), so units, bands, price steps, caps, floors and the odds cap change nothing except which side is picked and whether any rung fires. The side pick is max((units, ags, side name)) in build_side_cards.sf_market. By rung family (a2.py, a9.py): TRUST-G/S/T n=197 +3.0%; PRESS family (PRESS, X, N, R6, U) n=118 -1.6%; GAP-LEAD + TOP3-PICK n=51 31-20 +20.3% (CBB n=32 +31.8%; flag for close monitoring, n=51, in-sample); others n=16 -5.3%. Rung 'TRUST-G' mixes two rules: trust_g fallback n=75 39-36 -1.1%, and trust_m_ml (a margin-1 rescue, sf_rungs.py:463) n=25 16-9 +21.8% (n=25). GAP-LEAD has 21 plays with 0 proven wallets, some held only by wallets classed 'loser'. 13 of 18 TOP3-PICK plays used the Polymarket price at the cut as a stand-in for the entry price.

Impact: The 25 or so sizing constants (BAND5/4, DOG_*, TS_*, TT_*, PU5_*, ODDS caps) are dead for the shown record. The record is a union of about 15 inclusion rules, each with a sample too small to read. The two best rungs are exactly the ones SharpFlow stopped using.

Fix: Report by rung family and by market with n, never pooled. Rename trust_m_ml to its own rung. Drop or shadow-mark the sizing logic in the shown path. Register GAP-LEAD / TOP3 as shadows before promoting.

### [medium] TRUST-G uses an invented proxy for 'legacy stake' and is the largest single rung

Evidence: sf_rungs.py:457 fires TRUST-G when the moneyline is at 0u, gate_fail, any trusted FOR wallet, and legacy True; build_side_cards.ags_side / sf_rungs.ladder sets legacy = AGS v12 score > 0 (MISSING list: 'Vault has no legacy chain'). AGS uses the published fallback cut points, not a live calibration. TRUST-G n=100 flat +4.6%; trust_g part n=75 -1.1%. SharpFlow cut it on 2026-11-23 (their replay 50-48, -10.1u).

Impact: The proxy is nearly 'a proven wallet is on the side and none is stronger against'. It is not the benchmark's rule, so even matching their record would be coincidence. The rung is 20% of all plays.

Fix: Remove TRUST-G, or replace it with a CLV-based rule and register it. Needs a historical backfill.

### [medium] Same game, same money, or opposite sides counted multiple times; arbitrary side tie-break

Evidence: a6.py, a7.py. 382 plays are in 327 games; 49 games have 2 to 3 plays (104 plays). ML and spread on the same team: 17 pairs, counted as 34 plays; both win 11, both lose 6, never split. ML and spread on opposite teams in the same game: 12 pairs. 11 market groups had both sides staked; 3 tied on units, and sf_market takes max((units, ags, name)) so a tie goes to the alphabetically later team (all three tied-on-units groups went 1-2, -1.35u). Example nba-phi-orl 2026-11-18: pick 76ers has AGS -0.508. SharpFlow has a split guard and a 6u team cap (board score) that we lack.

Impact: Overstates n and understates variance in every ROI and t-stat. Staking both teams of one game is a self-hedge counted as two independent plays. Ties pick a side by spelling.

Fix: One play per game per team (keep the best market), no opposite-team plays in one game, deterministic tie-break on a stored measure. Recompute the record with game as the unit. Needs a historical backfill.

### [medium] Money, ratio and price definitions deviate silently from the benchmark

Evidence: sf_rungs.py header and build_side_cards.py. Side money is shares x market price at the cut (usd_at_mark), the largest single rung, while the benchmark uses invested = size x avgPrice. 'usual' is stake / len(cash) over the wallet's whole sport book. press ratio = usd_at_mark / usual, so it inflates when the price has moved toward the wallet (steam correlates with 'press'). Thresholds (dog implied<0.50, heavy fav 0.60, TS window 0.50 to 0.70, -425 mute, odds cap) read the Polymarket displayed price, which has no vig, instead of the benchmark's T-15 best US-book price. Plays are graded at displayed price: only 28 of 382 plays have a stored Polymarket ask (pm_ask), mean +0.5 pts over the price; on those 27 graded plays ROI is -3.3% at price and -4.3% at ask (load3.py).

Impact: Press, edge and favorite gates fire at slightly different points than the rules we claim to copy. Returns are overstated by about one cent per bet where the ask is known (n=27, too small to be sure).

Fix: Store cost basis (avg entry) per holder for the ratio, use the ask for entry and grading going forward, and mark pre-ask records 'at displayed price'. Needs a historical backfill.

### [medium] Known unported rules and benchmark behavior that depends on a different wallet universe

Evidence: sf_rungs.MISSING (printed on all 382 cards): ML-DOOR, T5-LEAD +1u winner-align boost, FADE-F per-sport streak, the benchmark's create gate, press-edge-net closers, steam-drop feed. sf_publish.py: CONFIRMED-Q1 and CONFIRMED-UNOPP bypasses not ported. Benchmark universe 1,608 wallets (leaderboard top 1,500 + supplement, docs/sharpflow-teardown.md); ours 2,008 ledger wallets (pm_ledger/summary.json). Trust age is (day - first bet in book); our ledger carries backfill from 2024-04 (NBA), so the 15-day MIN_AGE gate and the 'seasoned' n>=15 test are trivially met by backfilled wallets and do not mean 'observed for 15 days'.

Impact: Even a perfect port of the Nov 11 code could not match the Nov 11 benchmark. Age and season gates test the wrong thing.

Fix: Compute age and n from forward observation (first_seen) not first ledger row. Document each missing rule's expected direction. Needs a historical backfill.

### [medium] Thresholds that were chosen after seeing results, or never measured on our data

Evidence: All SF constants (RATIO_MIN 1.5, MONEY_MIN 0.60, SEASONED_N 15, BAND*, EDGE etc.) are SharpFlow's, built from an MLB/NHL-dominated record (their own NBA -5.71%, n=192 on Nov 11) and never refit on Vault data. Vault-added ones: sf_shadows SEASONED_N=20 and TWO_MIN=2, chosen after the first 100 plays (file docstring says in-sample); sf_solo CAP 1u / LEAD_UNDER 1.0 from one day (Nov 14, Duke); plays_v2 tier rule v2t-1 and shadow sizes 1.5/1/0.5/0.5 (written after results; docs/sharps-strict-rules-2026-11-30.md section 6 says 'a rule written after the results cannot be judged by those results'); EV_ON_PTS 0.3 and limit rise 500 / 1.45 from the benchmark. sf_solo caps at 1u which equals the flat shown size, so its record (n=385, 214-171) equals sf (n=382, 214-168): a no-op since Nov 18.

Impact: Every 'tested' statement about these rules is either borrowed or in-sample. Solo is not an experiment anymore.

Fix: List constants as 'benchmark, unmeasured', 'Vault, in-sample' or 'pre-registered'. Retire solo. Refit only on forward data with an out-of-time holdout.

**Open questions:**
- Do you want V3 to track SharpFlow's current v13 (needs their daily trusted list, which I could not find as a public file) or to build from our own forward CLV evidence?
- The forward test of trusted and proven used wallet entry prices. Should a follower-price version (T-15 price or ask) be run before we rely on the sign?
- Should the fwd variant replace all as the headline record, given NBA flips from +1.0% to -14.3% and NFL from +20.5% to +0.1% (n=18)?
- Can SharpFlow's morningRank/trusted or sharpWalletProfiles be read anywhere public? Without them their wallet scores can only be rebuilt, not verified.
- Is Pages publishing the sharp-money/ ' 2' files?
- Why does the pre-registered lock rule (-7.1%, n=187) not appear beside the sf record on the page?

## sharpflow

The site was reachable with no login. Its page is a SPA, but the full public record is one static file, https://nhlsavant.com/sharp-flow-pnl.json (6.6 MB, generatedAt 2026-12-03 13:30 CT, version 18, 10,717 pick rows). I downloaded it and re-ran the numbers under /private/tmp/claude-501/s/340578429796/scratchpad/sfclaim/ (an.py to an5.py, ours.py; data in dl/). Main conclusions. (1) The "massive unit wins" are mostly a presentation effect. Their staked headline is +158.61u on 7,414u (+2.1%, 1804-1446-28, all sports, since 2026-03-16). NBA across the whole record, excluding cancelled and tracked rows, is 251-201, -7.31u on 887.9u (-0.8%), and the NBA flat 1u ROI there is +0.9% with a 95% bootstrap CI of -8.2% to +10.1% (n=452). The NBA tab number depends on the start date chosen: since 2026-06-01 it is +26.14u (+5.3%, n=222); since 2026-10-20 it is +27.35u (+6.1%, n=198). (2) Like for like, we do not trail them. On the same NBA window, 2026-11-12 to 2026-12-01, their units are +7.41u on 174.5u (+4.2%, 48-25, n=73) and our sf play shown units are +7.50u on 156u (+4.8%, 63-50, n=113). Flat 1u is +1.0% for us (+1.12u) against +17.4% for them (+12.73u at their oddsLock). The ROI gap is a selection and sizing gap, not a pricing gap. (3) On the 28 plays both systems made on the same game, market and side, results are identical: 21-7 each, flat +10.8u (ours) against +9.84u (theirs), and the average price is 59.6c against 60.5c. (4) The 76 plays that were ours only went 39-37 for -7.62u flat. All of those figures come from scripts I ran. The site is not forward-proven: rows carry no timestamp, cancelled picks are dropped from the headline, and since 2026-11-19 they have added new stake rungs (V13-ML, LIST-SPREAD, LIST-TOTAL, BOARD) that explain the recent surge. docs/sharpflow-teardown.md (written 2026-11-11) is stale on that point, and on the current NBA numbers.

**Sound, keep:**
- The whole SharpFlow record is public as one static file (https://nhlsavant.com/sharp-flow-pnl.json). No login, no purchase was needed. It can be re-pulled any time to compare; copying it to a local scratch directory was enough.
- Their past rows are stable: date <= 2026-11-10 reproduces the teardown's 2026-11-11 numbers exactly (192-170-2, -39.03u NBA).
- Their grading arithmetic is plain: profit for WIN rows is within a few percent of units x payout at oddsLock, LOSS rows are exactly -units, and PUSH is 0. No sign of price inflation beyond the +8.19u (about 5%) drift noted above.
- Where our plays and theirs overlap (28 same-side NBA plays) results and prices agree closely (21-7 each; 59.6c against 60.5c). Our T-15 freeze and stored price work like theirs, so our grading is not the problem.
- Our own record is the more auditable one: frozen cards with a cut time, price time, stored price, and every card graded (pm_record/cards/*.jsonl), flat 1u as the lead.
- docs/sharps-audit-2026-11-18.md and docs/sharps-strict-rules-2026-11-30.md conclusions stay consistent with what I found: shown sizing does not matter, and no stricter rule is proven.

### [high] SharpFlow's price and sizing: stored oddsLock (T-15 best American price), units from a rung ladder, not flat

Evidence: Grading price is the stored oddsLock, not a closing price and not Polymarket mid or ask (teardown section 5, gradeSharpActions.js `odds = lock?.odds || peak?.odds`). I recomputed profit from oddsLock x units: on 3,101 headline rows the stored profit is 165.16u against 156.97u recomputed (+8.19u, WIN rows only, 338 rows differ by more than 0.02u, mostly MLB 213 and NBA 50); on the 452 NBA rows it is -7.31u against -8.31u (+1.0u). So the grading price is essentially oddsLock, with a small upward drift on some WIN rows that is unexplained. Units range from 0.08u to 5u. NBA units bucket ROI, from sharp-flow-pnl.json: units 0 to 1u +16.1% (n=206), 1 to 2u +9.5% (n=184), 2 to 3u -3.3% (n=138), 3 to 5u -3.3% (n=43). Larger stakes do worse, which is the opposite of what a working ladder would show.

Impact: A "unit" on their page is not a Vault unit. Their ladder is not what sizes our side cards, and our sizing is flat 1u. Comparing their units to our flat units overstates their edge or ours by up to about 16 points of ROI in some windows (NBA 11-12 to 12-01: their units +4.2%, their flat 1u +17.4%; ours flat +1.0%, ours shown +4.8%). Their oddsLock is the best American price across US books at T-15, and we do not know that we can get it.

Fix: Always compare in flat 1u at a stored price, and say "theirs" or "ours" with the price source. Never import their ladder (already out of the card, per docs/sharps-audit-2026-11-18.md). Report separately the roughly +8u (about 5% of the +166.73u headline profit) that stored profit shows over oddsLock, and ask what grading price is used on those rows.

### [high] Their NBA headline depends on the start date, and the full NBA record is about zero

Evidence: NBA, units>0, not cancelled, not tracked, from sharp-flow-pnl.json (generated 2026-12-03 13:30 CT): all dates 251-201, -7.31u, ROI -0.8%, flat +0.9% CI [-8.2, +10.1] (n=452). Since 2026-06-01: 131-91, +26.14u, +5.3%, flat +8.3% CI [-4.8, +21.0] (n=222). Since 2026-10-20: 120-78, +27.35u, +6.1%, flat +12.4% CI [-1.9, +27.2] (n=198). Date <= 2026-11-10 reproduces the earlier teardown exactly: 192-170-2, -39.03u, -5.71%, so past rows were not rewritten between snapshots. After 2026-11-11 the NBA rows alone are 55-29, +29.48u (+14.7%, n=84). Their own site headline, AGS-U since 2026-06-01, is chosen by a hardcoded start date (teardown: it drops a -71.84u stretch).

Impact: Every CI on every NBA window includes zero. The recent NBA run is 84 plays and all of it came after their rule changes (see the next finding). Treat it as untested.

Fix: In our notes and any comparison, quote NBA as one all-dates line (-0.8% shown, +0.9% flat, n=452) and any post-change window as a flagged shadow with its n. Flag for close monitoring: NBA since 2026-11-12, 48-25 (n=73) and their +17.4% flat, which improves on their earlier record.

### [high] New stake rungs since 2026-11-19 explain the recent surge; teardown is stale on this

Evidence: v8_hcStakeTier first-seen dates in sharp-flow-pnl.json, units>0, not cancelled: V13-ML from 2026-11-19, 214 picks, 141-73, +42.23u, +10.6% (NBA 29: 24-5, +20.60u); LIST-SPREAD from 2026-11-21, 53 picks, 34-19, +28.86u, +21.1%; LIST-TOTAL from 2026-11-23, 24 picks, +10.1%; BOARD from 2026-12-01, 14 picks, 6-8, +9.99u, +37.0% (NBA 8). NBA 2026-12-02 was 11 picks and +22.07u, driven by a Nets +450 moneyline at 2u (+9u) and a 76ers +250 at 2u (+5u). Rungs listed in docs/sharpflow-teardown.md (PRESS, TRUST, STEAM and so on) do not include V13, LIST or BOARD. NBA under the old wallet-based rungs is poor: PRESS 19-14 -10.7% (n=33), TRUST-S -17.3% (n=16), PRESS-U 1-5 -69.0% (n=6).

Impact: The copy target changed after 2026-11-11. They are moving from wallet-press rungs toward list and board rules that may use a model or board money; one-day spikes are longshot moneylines. Our reconstruction of their sharps formula is no longer what generates their best numbers.

Fix: Refresh the teardown (what is V13-ML, LIST-*, BOARD) before copying anything. Do not copy these rungs. Register each as a frozen shadow if we want to test one, and show its n.

### [high] The gap to our plays is selection, not price or backfill, and it is measurable

Evidence: Ours: origin/pm-holders-data pm_record/cards/nba/2026-11.jsonl and 2026-12.jsonl, play sf, variant all, graded, gst in Central dates 2026-11-12 to 2026-12-01: 63-50, flat +1.12u (+1.0%, CI -16.6% to +18.9%, n=113); ml 48-30 +5.70u (n=78), spread 7-11 -3.03u (n=18), total 8-9 -1.54u (n=17). Theirs, same dates, units>0, not cancelled: 48-25, flat +12.73u (+17.4%), ml 31-11 (n=42), spread 14-9 (n=23), total 3-5 (n=8). Matching by game and market with a team-code map (an5.py): 37 shared game and market pairs, 28 on the same side. On those 28, both systems went 21-7 and flat +10.8u (ours) against +9.84u (theirs); prices 59.6c against 60.5c. Our 76 unmatched plays: 39-37, -7.62u. We play 113 NBA plays in the window against their 73; they take fewer.

Impact: Price, timing at T-15 and sizing do not explain the difference. By cause, on this NBA window: selection explains roughly -8.7u of our flat shortfall (76 extra plays), price on shared plays is about +1u in our favor (10.8u against 9.84u), and sizing adds about 3.4 points of their shown ROI against flat (+4.2% against +17.4% is mostly their flat being high, not their ladder helping). Their selection is not cleaner, just narrower: 9 of 37 shared games, they backed the other side. The sample is small (n=73 and 113, CIs of +/-17 points), so this does not prove their rules are better.

Fix: Do not copy more plays. Treat our spread and total NBA plays (n=35, -4.57u) as the shadow-test candidates, per docs/sharps-strict-rules-2026-11-30.md. Run an ongoing same-game comparison with them as a diagnostic only, kept as a context widget, not a bet signal. The rule is that we need 300 or more matched plays before reading anything.

### [high] Their record cannot be shown to be forward-only: no timestamps, cancelled picks dropped

Evidence: Pick rows (10,717) have only date, never a timestamp or lock time, no wallet list and no closing price (confirmed again in the 2026-12-03 file: keys listed in an.py). The earliest dates are NHL 2026-03-16, NBA 2026-03-30, MLB 2026-03-25; 6,417 rows have no v8_systemVersion and 563 have no regime (legacy rows). Cancelled rows: 7,411, of which units>0 and graded are 352, +13.92u on 452.8u (+3.1%, 180-168-4). Among NBA rows, cancelled picks are 71-46, +44.42u (+27.4%, n=117). Teardown notes there is no cancel timestamp. The site's own data comes from a pipeline that writes pre-T-15 pick state to Firestore and freezes at T-15 (teardown section 4), so the record could in principle be forward, but nothing in the public file proves it.

Impact: The record could in principle be rebuilt after the fact, and we cannot check it. Cancelled picks are excluded from the headline, but in NBA they are positive, so exclusion flatters nothing here; the risk is the unknown rule for cancelling. Their record also includes the pre-2026-10-06 and pre-2026-11-19 systems under the same headline.

Fix: Treat their record as unverified forward. Our own record is the verifiable one (frozen cards, graded every card, cancelled rows kept). Keep our rule that every frozen card is graded. Add to our Record page a line that says the comparison to SharpFlow is on their self-reported file.

### [medium] Voids and correlated plays: pushes counted in staked, no dedupe of spread, ML and total on one game

Evidence: Pushes: 28 in the headline (outcome PUSH, profit 0) and their units stay in totalUnits (7,414u), so ROI is diluted slightly. Cancelled rows are dropped, not treated as voids (see the previous finding). Dedupe: NBA 351 games, 573 picks with units>0 (including cancelled); 140 games have more than one pick (2 picks 81, 3 picks 39, 4 picks 17, 5 picks 3). In the Nov 12 to Dec 1 NBA window it is 11 of 62 games. NBA per-game P/L mean +0.106u, SD 2.56u over 351 games. Teardown found 263 of 1,416 headline games have more than one row.

Impact: Their n is inflated against independent bets, so their intervals are narrower than they should be, and a single game can book several rungs. Our own record has the same exposure (ml, spread, total are separate plays) and we report them separately.

Fix: For both systems report game-clustered intervals (bootstrap by game) beside the pick-level one. In our Record, show the count of games alongside plays.

### [medium] CLV does not show a price edge for NBA

Evidence: The clv field in the 2026-12-03 file, units>0, graded: NBA mean 0.00093 (about 0.09 pts), 55.5% positive, n=557. NFL mean 0.01355, 86% positive, n=121; CBB 0.01104, 80%, n=50; CFB 0.00838, 74.5%, n=267. All sports 0.00264, 51.6% positive, n=3,141. The units of the field are not confirmed (probability delta); the close source is Pinnacle history per the teardown.

Impact: NBA positive-CLV share is only 55.5% and average CLV is under 0.1 point, so the +5% to +17% NBA windows are not backed by beating the close. Their college and NFL CLV is larger, but those samples include cancelled and unrelated rungs, and the CLV is measured against Pinnacle history that they pick.

Fix: Keep CLV against the close as our lead metric (per docs/sharps-audit-2026-11-18.md section 5). Never quote their NBA ROI as evidence of skill without CLV beside it. NFL and CBB CLV (n=121 and 50) is a candidate to compare with our own CLV once our closes feed is fixed.

**Open questions:**
- What do V13-ML, LIST-SPREAD, LIST-TOTAL and BOARD use as inputs (model, board money, a fixed list)? The teardown predates them; the bundle needs a fresh read.
- What does cancelled=true mean in their pipeline (pulled before lock, superseded, a user-visible exit)? No cancel timestamp is stored, so we cannot tell if it happened before the game.
- Why do about 338 WIN rows (213 MLB, 50 NBA) pay more than oddsLock x units (+8.19u in total)? Is a different price used when lock odds are missing, as `lock?.odds || peak?.odds` suggests?
- Is the NBA subset of their cancelled rows (71-46, +44.42u) a real pattern or noise (n=117)? If their cancellation rule is outcome-blind it should not matter; we cannot test that.
- The player-level matching used a team-name to code map and date plus or minus one day; 37 of 113 of our plays matched. A closer join (by game id) would give a better overlap read.
- Should the owner pay for a subscription? I found no paywall on the pnl file, so none is needed for the record. Wallet-level data (sharpWalletProfiles) lives in Firestore and I could not read it, so wallet records and the exact rule inputs remain unverifiable.

## market

The Sharp Money record is priced at a displayed mid with no spread and no fee, so it overstates what a player can earn. On the 383 graded shown plays (flat 1u, play=sf, variant=all, from pm_record/cards on origin/pm-holders-data), ROI is +3.6% (SE 4.9, n=383) at the logged price. Adding the measured 0.5c mid-to-ask gap and Polymarket's published sports taker fee (0.05 x p x (1-p), docs.polymarket.com/trading/fees) cuts it to +0.3% (SE 4.7). All four sports together are therefore indistinguishable from zero after costs. The headline subset NBA+NFL+CBB goes from +8.0% (n=293, SE 5.6) to +4.6% (SE 5.4). NBA goes from +1.0% to -2.1%, and CFB from -10.7% to -13.4%. Closing-line value (CLV) is not positive anywhere with an interval that excludes zero, once the spread is paid. CLV measured against the Polymarket close, with the price taken at the mid: NBA -0.10 pts (n=113), NFL +0.19 (n=54), CBB -0.04 (n=101). Following a CLV-tiered sharp wallet at the ask, measured by the live sharp tape: NBA -0.29 pts (n=903), NFL +0.96 (n=88, below the n=100 minimum). Pinnacle-based CLV is thin (n of 10 to 36 per sport). The CLV closes feed flagged in the 11-18 audit is fixed for NBA, NFL and CBB. CFB has no closes at all, and CBB is still excluded from CLV grading by a stale constant. Nothing the repo contains shows a price edge a player can execute today. All times are Central; all figures come from files or scripts run under /private/tmp/claude-501/s/340578429796/scratchpad/exec/.

**Sound, keep:**
- The Polymarket closes feed is fresh and complete for the plays that count: 100% of shown NBA (113) and NFL (54) plays have a stored close, refreshed several times a day, and it includes the v3.1 archive format after Oct 30.
- Close values are stored prices, never estimated. The close rows join cleanly to the plays by market, line and outcome list, and I reproduced the record's CLV from the raw files.
- Shown-play markets are liquid at the close: median spread 1c (ML) and 1 to 2c (spread/total) across NBA, NFL and CBB. A $100 walk costs about 0.1c on NBA and NFL, and 88% (NBA) and 92% (NFL) of asks hold over $100.
- The sharp tape (pm_sharp_tape.py with grade_sharp_tape.py) is the right executability test: ask at detection, latency, markouts, a control group, game clustering, a kill rule, and a 2-SE clear bar. Its numbers reproduce from the raw rows (NBA sharp follow -0.287, NFL +0.955).
- The forward ask capture (best bid and ask from the same Gamma response as the price) is cheap and consistent: 88 of 100 identical to the CLOB book, and a Gamma ask of 1 is stored as no ask.
- The 11-18 audit's own conclusion holds in this dimension: CLV against the close is the metric that can be read this season, and nothing here supports a claim of a positive ROI.
- Pinnacle rows are honestly split into CLV (close after cut) and price against fair at cut, and sparse cells are marked small_sample rather than hidden.

### [critical] Record is graded at a displayed mid; no ask, no spread, no fee anywhere in the money numbers

Evidence: scripts/scan_pm_holders.py:363-367 logs Gamma outcomePrices (a mid, or the last trade when the spread is over 10c) as the price. The card copies it as sf.price. scripts/grade_side_cards.py:57-59 computes flat_profit as 1/price-1. The ask was first stored on 2026-11-30 (docs/sharps-v2-pmask-splits-note.md says no ask was stored before). Only 28 of 383 shown plays have a keyframe ask: mean ask minus price 0.50c, mean spread 1.01c. The sharp tape's ask minus wallet price slip is 0.43c (NBA) and 0.21c (NFL). My re-grade of the 383 sf plays: ROI at mid +3.6% (SE 4.9); with +0.5c ask and the fee 0.05*p*(1-p) it is +0.3% (SE 4.7); with +1c and the fee it is -0.6%. NBA+NFL+CBB goes +8.0% to +4.6% (n=293, SE 5.4). Subsets: NBA +1.0% to -2.1% (n=113); NFL +20.5% to +16.8% (n=54); CBB +8.9% to +5.3% (n=126); CFB -10.7% to -13.4% (n=90). Fee source: https://docs.polymarket.com/trading/fees lists sports taker fee rate 0.05 and maker 0; it names NFL and college football explicitly, and I assumed NBA and college basketball fall under general Sports. The repo's own shadow-limit model uses 0.033 and 0.0695 and calls the coefficient unconfirmed (docs/pm-shadow-limit-prereg.md).

Impact: Every ROI, unit total and record figure on Sharp Money overstates what a follower earns by about 3 to 4 points of ROI. The all-sports record has no demonstrable positive edge after costs, and NBA is negative. Players who see +4% to +9% see a number they cannot get at the mid price.

Fix: Add an executable-price field to each play, equal to the stored ask plus the fee model, and show both 'at displayed price' and 'at the ask plus fee' on the Record page. Until the ask exists, add a conservative 1c plus the 0.05*p*(1-p) fee as a labelled 'cost-adjusted' column. Use the fee from the Polymarket doc; keep the 0.033/0.0695 as sensitivity only. Show it beside the existing number and relabel the current column 'at mid'. Needs a historical backfill.

### [critical] CLV is not positive anywhere once the ask is paid; the live follow test says a follower loses to the spread

Evidence: pm_tape/tape_record.json on origin/pm-holders-data, which I re-ran with scripts/grade_sharp_tape.py. Follow a sharp wallet at the ask seen at detection, CLV = close minus ask: NBA n=903, 97 games, 21 wallets, mean -0.287 pts, SE by game 0.238 (95% CI -0.75 to +0.18); SE clustered by wallet 0.146 (CI -0.57 to 0.00). NFL n=88, 27 games, 13 wallets, +0.955 pts, SE 0.457 (CI +0.06 to +1.85 by game; -0.51 to +2.42 by wallet), below the n=100 minimum, so 'too_few'. Control (mid wallets) NBA -0.343 (SE 0.243), so the sharp is not distinguishable from any wallet. The sharp wallets' own CLV at their price is +1.28 pts (NBA) and +2.16 (NFL), but the ask paid is 1.57 pts (NBA) and 1.21 (NFL) above their price (slip), eating nearly all of it. Fading dull wallets at the ask: NBA -1.05 pts (n=4,282, SE 0.08), NFL -1.19 (n=712, SE 0.12), which is the spread, so the 11-18 audit's +9.3% fade (n=230, mid+1c) does not survive execution. Markouts: the bid 1, 5 and 15 minutes later minus the ask paid is -1.2 pts (NBA n about 21,000).

Impact: The CLV skill is real at the wallet's own price but not copyable from the feed. Median detection latency is 139s (NBA) and 130s (NFL). The NFL +0.96 on 88 observations is the only positive lead. Flag for close monitoring: NFL sharp follow, n=88, 13 wallets, below the n=100 read threshold.

Fix: Keep the sharp tape running and read NFL when n reaches 100, then 300. Do not promote any real-time alert. Report the ask-based CLV, not the wallet-price CLV, as the headline wherever tiers are shown. Faster detection (on-chain fills) is the only lever; the spread paid cannot be recovered.

### [high] Historical plays have no ask; the ask exists for only 28 of 383 and cannot be backfilled from stored data

Evidence: Keyframes with a ba field: NBA 987 of 9,914 markets, CBB 3,675 of 37,281, NFL 56 of 2,408, CFB 0 of 12,739. Joined to shown plays: 28 (cuts 2026-11-30 5:15 PM to 2026-12-02 9:45 AM), 15 CBB, 11 NBA, 2 NFL. Spread at the cut for those 28: mean 1.01c, none over 10c. For all keyframe markets priced .25 to .75, CBB spreads and totals have a median spread of 6c and about 40-43% over 10c (n=724 and n=1,112), but shown plays sit on tight lines: spread at the close of the play's own market was 1 to 2c (CBB spread n=22, total n=18, ML n=61; NBA/NFL 1c).

Impact: The 356 plays before Nov 30 carry an unmeasured cost. Whether any were priced off a stale last trade in a wide book is unknowable for them. CBB spread and total lines can be wide (about 6c median across the ladder), so a play on a thin line could pay 3c or more; none of the 28 measured did.

Fix: Keep the forward ask capture and stop using any past play for execution claims. For history, apply the measured 0.5c average (1c as a bound) with a label that it is an estimate. Never present it as stored. Do not back-infer an ask from older prices. Add an alert when a shown play's spread at the cut exceeds 5c, and show 'last trade, not a quote' on any play whose displayed price comes from a book wider than 10c. Needs a historical backfill.

### [high] Record-level CLV vs the Polymarket close: all intervals contain zero or are negative; one marginal positive

Evidence: Re-computed from pm_record/cards close rows (clv = close - price at the cut, price at the mid) joined to the graded sf plays (variant all). NBA n=113 mean -0.102 pts SE 0.087 (95% CI -0.27 to +0.07); NFL n=54 +0.194 SE 0.099 (-0.00 to +0.39); CBB n=101 -0.042 SE 0.143 (-0.32 to +0.24), computed by me from data/pm_closes.json since the record has no CBB rows; all NBA+NFL n=167 -0.006 SE 0.068. By market: NFL ml n=27 +0.296 (CI +0.02 to +0.57); NFL spread n=19 +0.289; NFL total n=8 -0.375 (CI -0.73 to -0.02); CBB spread n=22 -0.773 (CI -1.37 to -0.18); NBA total n=17 -0.5 (CI -1.24 to +0.24). By V2 tier: NBA contested n=54 -0.213 (SE 0.132); NFL contested n=20 -0.075; plays with no tier label (older) NFL n=33 +0.364 (CI +0.10 to +0.63). About ten cells were cut, so a lone CI that excludes zero is expected by chance. CFB has no close at all.

Impact: There is no evidence of closing-line value at the mid price, and the measure ignores the roughly 0.5 to 1c a follower pays at the ask. Net of that, every sport is at or below zero.

Fix: State the CLV table above on the Record page by sport with n and a 95% interval. Flag NFL (+0.19, n=54) and the NFL ML (+0.30, n=27) for close monitoring only. Do not use CLV-at-mid as evidence of an executable edge. Report CLV at the ask where an ask is stored.

### [high] CBB closes exist now but the grader still refuses to use them; CFB closes are never pulled

Evidence: scripts/grade_side_cards.py:44 has NO_CLOSES = {'cfb','cbb'} with the comment that data/pm_closes.json has none for CBB; line 212 skips CLV for those sports. data/pm_closes.json now holds 707 CBB games (Nov 15 to Dec 1) and 348 NBA, 164 NFL, and no CFB at all. .github/workflows/pm-archive-closes.yml pulls only '--sports nfl,nba' and CBB with '--days 2 --max-secs 1500'. Of 127 graded CBB sf plays, 101 (80%) join a stored close by my replication of close_for; the 26 without are games from Nov 13 to 15 (22), two with a line not on the ladder, and two others. CFB: 0 of 90 plays have a close. The Nov 24 grader note shows CBB 62 and CFB 61 graded plays with no Polymarket close at that time.

Impact: Over half of all shown plays (CBB 127 + CFB 90 of 384) have no CLV on the Record, and the page tells CBB players 'No closing price stored yet' although the close is stored. CBB's -0.77 pts on spreads (n=22) is invisible.

Fix: Remove cbb from NO_CLOSES after a one-time backfill (pm_archive.py closes --sports cbb --days 20) and add cfb to the workflow sports list with a backfill from Aug 22. Then regenerate close rows for CBB (Nov 13 onward) and CFB. Update the stale comment. Re-read the CBB test prereg because it says ROI-only for lack of closes. Needs a historical backfill.

### [high] Pinnacle 'close' is mostly not a close; spread and total CLV against Pinnacle is almost unreadable

Evidence: pm_record/pinclose_record.json (generated 2026-12-02): graded plays with a close after the cut: NBA 42 of 113, NFL 14 of 54, CBB 19 of 127, CFB 36 of 90; 37% to 74% of rows are at or before the cut, up to 35% of NFL rows older than 60 min. CLV vs Pinnacle (clv, n, SE): NBA -0.054 (36, 0.125), NFL +0.168 (10, 0.328), CBB -0.184 (14, 0.306), CFB -0.127 (19, 0.115). Spread and total CLV is nearly all 'ticket_line_not_main_at_close': NBA 28 of 36, NFL 17 of 27, CBB 22 of 43 and CFB 33 of 52 unreadable. No Pinnacle tape for 52 of 127 CBB plays and 16 of 90 CFB plays; the CBB tape starts Nov 19. Pinnacle fair against price at the cut (not CLV): NFL -0.673 pts (n=27, SE 0.164): plays were priced above Pinnacle's fair; NBA +0.377 (49, 0.336); CBB -0.036 (39, 0.195); CFB -0.203 (22, 0.181).

Impact: The independent sharp-book check, the one that cannot be moved by the wallets themselves, rests on tens of plays. The NFL result of +20.5% ROI sits on plays bought at a price worse than the sharp book's fair by 0.67 pts, which is consistent with luck, not price edge.

Fix: Store a Pinnacle snapshot at T-1 minute for each game, not only changes. For spread and total, store the same-line Pinnacle price when available, otherwise report the Polymarket same-line close as the primary and Pinnacle main-line as secondary. Do not claim a price edge from ROI when price against fair is below zero.

### [medium] Closes feed: the 11-18 audit gap is fixed for NBA, NFL and CBB, with remaining holes

Evidence: The audit said data/pm_closes.json had no game after Oct 30. Now generated 2026-12-02 8:10 AM CT; last kickoffs: NFL Nov 30 7:15 PM, NBA Dec 1 10:00 PM, CBB Dec 1 9:00 PM. Commits every few hours (origin/main 101edc7455f, Dec 3). Fix landed in PRs 399 (v3.1 read), 460 (read each archive hour once, 6 runs a day). NBA has no close on Nov 3 and Nov 26 (Nov 26 may be a real off day; Nov 3 unverified). NFL has no games on Oct 11 to 15, a full slate missing between Oct 8 and Oct 18. CBB Nov 13 to 14 missing (22 shown plays) and Nov 30 has 9 games against about 50 on other days. 100% of shown NBA (113) and NFL (54) plays have a close. The closes are mids of the last quote, or the last trade when the spread is over 10c; none of the 1,202 ML closes had a spread over 10c.

Impact: NBA and NFL CLV for the current record is complete. The missing NFL week (Oct 11 to 15) and CBB Nov 13 to 14 distort the wallet CLV tiers and any CLV backtest across those weeks. The cron's CBB cap (1,500s, 2 days) can drop a heavy day.

Fix: Run the closes script with a longer lookback for NFL (Oct 8 to 18) and CBB (Nov 13 to 15), verify Nov 3 against the NBA schedule, and add a nightly check that every game in the cards has a close. Raise the CBB cap or give it its own job. Needs a historical backfill.

### [medium] The price on the card is about 4.6 minutes stale at the cut and the card goes live later, so the graded price is not one a user can take

Evidence: scan_pm_holders.py FREEZE_WIN=20min, FREEZE_AIM=18min; for the 28 plays with an ask, price time to cut median 277s, p90 295s. pm-cards.yml runs every 10 minutes ('*/10 * * * *'), then a force-pushed publish. The price is as of about T-19, the card is built at T-15, a user sees it between T-15 and T-5. Cost of the staleness, measured as drift from the cut to kickoff (CLV at mid): NBA -0.10 pts, NFL +0.19, within noise (n=113, 54).

Impact: The lag is not the leak: CLV from the cut to kickoff is about zero. But the record's entry price is time-stamped before the card exists, so it is a hindsight price, and no player could have acted at it.

Fix: Record both the cut price and the price at first publication (and at T-5). Grade a 'player view' record at the price at publish time plus the ask. Label the existing record 'at the lock'.

### [medium] A sportsbook cannot replicate the Polymarket mid; the record is only reachable on Polymarket, and only at the ask

Evidence: pm_cards v2_tier rows (n=179 frozen cards, Nov 23 to Dec 2) exec block: best US book implied price minus the Polymarket price (pts): NBA +2.04 (SE 0.30, n=43), NFL +1.48 (0.31, n=15), CBB +1.31 (0.18, n=53), CFB +1.80 (0.40, n=16), so books cost 1.3 to 2.0 pts more. Fair minus best US book price: NBA -1.42, NFL -1.97, CBB -1.31, CFB -1.63. Polymarket mid against Pinnacle fair: NBA +0.26 (35, SE 0.35), NFL -0.49 (15, 0.21), CBB -0.27 (44, 0.18), CFB -0.02 (13, 0.29), so the venue price is about fair, with no price edge. 72 of 179 rows have no fair. Old pm_vs_books test (docs/pm-vs-books-results.md, data/pm_vs_books.json, Oct 1 to 3): NFL weeks 1 to 3 only, 28 bets at 3 points, CLV vs Pinnacle +3.10% (SE 2.05), NO-GO; never refreshed for NBA, CBB or CFB.

Impact: Players who bet the card at a sportsbook pay the vig in addition. The page should say the price assumes a Polymarket account and the ask plus fee. The pm-vs-books evidence is stale and tiny (n=28).

Fix: State the venue on every record line. Re-run test_pm_vs_books.py on NBA and CBB for the current season before using it. Do not compare the Polymarket record to sportsbook units.

### [medium] Depth is measured only for NFL moneyline in Sep and not in the sizes the card suggests

Evidence: data/pm_depth_nfl.json generated 2026-10-01: NFL Sunday 1 PM slots of weeks 1 to 3. Moneyline median $518k within 1c at 1h; spreads $782 (46% with $1,000+); totals $424 (31%). No depth for NBA, CBB or CFB, and none for the plays' own sizes. The sharp tape stores a $100 book walk only: on-time rows NBA 21,513, vw minus ask mean 0.11c, p90 0.31c; 12% of NBA and 8% of NFL asks have under $100 at the best level (median NBA ask size $2,756, NFL $10,652). CBB spreads and totals across the whole ladder show 6c median spreads; shown plays 1 to 2c at the close.

Impact: Slippage at a $100 stake is about 0.1c, fine. The side card suggests 1u on CBB (and the record has up to 3u on 'sf'); the units are not tied to a dollar size, so depth at the real stake is untested. The old tests also treat 1u as the same stake in every market.

Fix: Store depth for $100, $500 and $1,000 at the cut for each shown play (extend the keyframe ask capture). Cap or flag any play whose book cannot fill $500 within 1c. Rerun pm_depth_report.py for NBA and CBB.

### [medium] CLV tier evidence uses the wallet's own average entry and naive standard errors

Evidence: docs/pm-clv-tiers.md: sharp wallets next-week CLV NBA +0.46% (SE 0.06, n=2,061) and NFL +0.76% (SE 0.08, n=1,343) over only 15 to 22 (NBA) and 12 to 15 (NFL) sharp wallets per fold, SEs treat observations as independent (the doc says so). scripts/pm_clv_tiers.py:50-53 uses c - avg where avg is the position's average entry, often built well before the T-15 cut; closes are a mix of T-15 keyframes and pre-kickoff quotes. The live tape on the same tier files: sharp wallet_clv +1.28 pts but follow at the ask -0.29 (NBA, n=903).

Impact: The headline 'sharp wallets beat the close' is true at the wallet's price and false at a follower's price. The reported SEs are too small for 15 to 22 wallets. The 11-18 plan ('promote an alert only if CLV at detection ask clears 2 SE') is the right gate, and nothing clears it.

Fix: Report tiers with wallet-clustered intervals and the ask-based follow CLV beside them. Use only pre-kickoff closes so the measure does not mix T-15 keyframes with kickoff closes. Keep 'price-sharp' as 'skilled at own price, not copyable'.

**Open questions:**
- Does Polymarket's sports taker fee of 0.05 apply to NBA and college basketball game markets on the venue the player uses (global versus Polymarket US)? The fee doc names NFL and college football; I assumed the rest fall under general Sports. Confirm with a real fill.
- Is Nov 3 truly an NBA off day, and what happened to the NFL slate of Oct 11 to 15 in pm_closes.json (a lookback or archive gap)?
- Which stake in dollars does 1u mean for a player? Depth is only measured at $100, and the card's ladder reached 3u.
- Is the 'sf' ladder size (1.5u, 3u) what the Record counts as units? My re-grade used flat 1u per play to match the strict-rules doc and the audit.
- Should the tape wallets be refreshed? Only 21 NBA and 13 to 14 NFL sharp wallets drive the follow test, so a few wallets could move the result.
- Can a faster feed (on-chain fills) cut latency below the current median of about 130 to 140s, and would it shrink the 1.2 to 1.6 pt slip enough to matter?

## stats

Recount source: graded `result` rows in `pm_record/cards/<sport>/<month>.jsonl` on origin/pm-holders-data (3,757 result rows, 384 sf/all/counted/graded rows after filtering, cards_record.json generated 2026-12-02 3:05 PM CT, all cuts Nov 12 5:45 PM CT to Dec 2 9:45 AM CT). Scratch: /private/tmp/claude-501/s/340578429796/scratchpad/recount/ (load.py plus inline python3 -I). The plumbing is correct: every stored `flat` equals (1-p)/p, -1 or 0 from the stored price and result (0 mismatches in 3,757 rows), and my recount of the headline equals the Sharps V2 Record page logic (`rec.playRows` + `rec.tally`) and the per-sport/market `flat_roi x n` in cards_record.json to the cent. The headline is NOT proof of anything. Headline (NBA+NFL+CBB, sf, variant all, counted, flat 1u at the displayed price): 168-123-1, +23.205u, +7.9% ROI, n=292, naive SE 5.6 pts, t=1.41 (one-sided p about 0.08). Game-clustered bootstrap 95% CI -4 to +19 pts (G=252 games, effective n 267); day-clustered -3 to +18. By sport: NBA 63-50 +1.125u +1.0% n=113 (CI -18 to +20); NFL 36-18 +11.059u +20.5% n=54 (CI -9 to +46, effective n 42); CBB 69-55-1 +11.021u +8.8% n=125 (CI -8 to +25); CFB 46-44 -9.673u -10.7% n=90 (CI -29 to +8). All four sports: 214-167-1 +13.531u +3.5% n=382. The largest single cell of 38 grader cells with n>=30 has t=1.27, so nothing in the record reaches t=2. What the data can show now: a minimum detectable true edge (80% power) of about 16 pts at n=292, about 25 pts per sport. It cannot distinguish +8% from 0 from -4%. The only evidence that is not backfill-fitted and not chosen after seeing results is small: plays cut on or after the Nov 20 4:47 PM CT rule (NBA+NFL+CBB flat, composition frozen) are 105-80-1, +13.77u, +7.4%, n=186, SE 7.2, t=1.0. Pinnacle closing-line value on the 175 priced headline plays is -0.02 pts (SE 0.12), and NFL is -0.45 pts (n=37, SE 0.16, t -2.8) while its ROI is +20.5%, so no price edge sits behind the results. Recommendation for V3: judge on CLV at the ask plus game-clustered ROI intervals, freeze composition by date, and stop reading slices.

**Sound, keep:**
- Grading arithmetic is correct: all 3,757 result rows' `flat` equal (1-p)/p, -1 or 0 from the stored price and result; no sf play is priced after its cut (price_t is 177 to 1,790 seconds before the cut on every row).
- The Sharps V2 Record page reproduces my recount exactly (n=292, +23.205u, 168-123-1 on NBA+NFL+CBB; CFB n=90 -9.673u shown separately as 'tracked, no size'); cards_record.json `flat_roi x n` per sport/market matches to the cent (NBA 113, NFL 54, CBB 125, CFB 90).
- CFB is not hidden, only excluded from the pooled headline and listed separately in 'By sport' with its own -10.7% record on both pages; NBA numbers (63-50, +1.125u) match across sv2-record.js, cards_record.json and the recount.
- The record is built only from frozen cards cut before game start (all 387 sf rows are under pm_cards/<sport>/frozen/); no backfill row enters the Record; wallet backfill is used only as input to rule gates, and the prereg already says so.
- Docs are honest about the weaknesses I reproduced: the hindsight-universe finding (docs/sharps-audit-2026-11-18.md), 'in-sample, flagged for close monitoring', the 300-play power note, and the Nov 30 strict-rules study (19 rules, none passes) are consistent with my numbers (headline +9.1% at the time vs +7.9% now as n grew from 266 to 292).
- Per-bet outcome correlation is small enough that naive intervals are only slightly too narrow (game-cluster SE 5.9 vs naive 5.6).
- The registered forward tests (300 locks per sport, CLV first, 10,000-resample bootstrap with fixed seed) and the stated kill rules are statistically coherent and underpowered by design, as stated.

### [critical] Headline composition (NBA+NFL+CBB, flat 1u, drop CFB) was chosen after seeing results; the Record's own 'Forward' row predates both choices

Evidence: Docs: side-card-record.md 'Change on 2026-11-18' (headline moved -9.05u to +1.95u 'only because the rule moved the college plays and the ladder out') and 'Change on 2026-11-20' (CBB re-added after a 12-2 stretch; user chose it 'against the audit's read'). sv2-record.js FWD_CUT = 1794808800 = Nov 16 12:00 AM CT, which is before Nov 18 and Nov 20. My recount by cut window (3 sports, flat): before Nov 16 n=59 36-23 +10.1%; Nov 16 to Nov 18 8:31 AM n=18 5-13 -45.8%; Nov 18 8:31 AM to Nov 20 4:47 PM n=29 22-7 +40.4% (CBB 13-3 in that window); on/after Nov 20 4:47 PM n=186 105-80-1 +13.77u +7.4% SE 7.2. Simulation (100k draws, per-sport SE from the data, true ROI 0): dropping the worst of 4 sports lifts the pooled ROI by 3.3 pts on average (p95 6.7) and P(pooled ROI >= +7.9% after dropping the worst sport) = 0.186. Observed lift from dropping CFB was +4.4 pts (P(null lift >= 4.4) = 0.234).

Impact: The page's 'Forward' label (cuts from Nov 16) is not forward for the headline rule: 106 of the 292 headline plays were cut before the rule existed or were the plays that triggered it. A reader sees +7.9% labelled 'forward' while the only true post-rule sample (n=186, +7.4%) has t=1.0. The composition choice alone has a 19% chance of producing a +7.9% headline from a zero-edge system.

Fix: Add a second registered cut on the page: 'Since Nov 20 4:47 PM CT (rule frozen)' with n, ROI, game-clustered 95% interval. Relabel the existing split 'Since Nov 16 (shadow rules registered)' or remove 'Forward' from the headline. Never pool sports or add/drop a sport after reading results; register the composition before the next season. No stored rows change, so no backfill needed, only labels and an added cut.

### [critical] No candidate edge can be established at current n; required sample sizes are far above what the product will see this season

Evidence: Per-bet SD of flat result = 0.963 (n=292). Required n for t=2 at true ROI of 2%/3%/5%/8%/10%/15%: 9,276 / 4,122 / 1,484 / 579 / 371 / 164 bets. For 80% power (two-sided 5%): 18,180 / 8,080 / 2,908 / 1,136 / 727 / 323. The headline logs 292 plays in 21 days = 13.9 per day, so t=2 at a real +5% edge needs about 107 days of all three sports and +3% needs about 297 days; 80% power at +5% needs about 209 days and at +3% about 581 days. Per sport (NBA n=113, NFL n=54, CBB n=125) the 80%-power minimum detectable edge is 25, 37 and 24 pts. cards_record.json lock tests need n=300 per sport; the NFL lock has n=10 ML.

Impact: Any ROI-based pass/fail or any claim about a +3% to +8% edge is unreadable until next season. The registered 300-lock test can only see about an +11% true edge (matches docs/sharps-audit-2026-11-18.md section 5, which I reproduced).

Fix: Make CLV against the close (plus price at the ask) the V3 read metric, because its noise is much smaller (Pinnacle pts SD about 1.6 pts per play, so SE 0.12 at n=175). Publish the table above on the Record page ('n needed per edge size') and state edges below 8% as unreadable at any n under about 600.

### [high] Multiple-comparison burden is large and untracked: at least 200 slices and 50 rules have been tried; the one '+24%' unit-size slice and 'GAP-LEAD' slice are post-hoc (did NOT survive verification)

Evidence: Grader cells in the stored rows: 201 distinct (play, variant, sport, market) cells from 19 (play, variant) combos and 70 (play, variant, sport) cells (10 play types sf/solo/pub/only/two/seas/lock/tA/tB/tC x variants all/fwd/sfx). Docs: 19 strict rules (docs/sharps-strict-rules-2026-11-30.md), shadow rules only/two/seas, tiers v2t-1 (5 tiers x 4 sports), v2s-1, v2f-2 flags, mg-1 move grades, tier-A/B/C, about 126 result rows in side-card-record.md alone, about 8 candidate tests in the Nov 18 audit. Independent-null simulation over the 38 cells with n>=30: median max t 2.09, p95 2.98 (an upper bound because cells overlap). Observed max cell t is only 1.27. Post-hoc slices that look good: shown size 2.0u n=83 55-28 +24.4% (SE 10.2, t=2.4; by sport NBA 20-9 n=29, CBB 26-14 n=40, NFL 9-5 n=14) versus 1.0u n=176 +1.5%; rung GAP-LEAD n=25 17-8 +33.6% (SE 19.2), TRUST-T n=18 13-5 +41.0%, price .40 to .50 n=100 58-41 +25.5% (SE 10.6) versus .50 to .60 n=91 -1.8%; NFL total n=8 7-1 +70.5%. None of these were pre-registered.

Impact: With about 50+ rules the Bonferroni cut for one rule is p<0.001 (t about 3.3); the 2u bucket (t=2.4) and the .40 to .50 bucket (t=2.4) fall well short. Showing them as 'improving' invites hindsight picking.

Fix: Keep a single numbered log of every rule, shadow and slice tested (this doc set gives the count). Report an adjusted threshold beside any slice (p<0.05/N). Flag for close monitoring, with n: 2.0u shown size n=83 +24.4%; GAP-LEAD n=25 +33.6%; price .40 to .50 n=100 +25.5%; NFL total n=8 +70.5% (small sample); NFL ML n=27 +6.2%; CBB total n=20 +25.8% (small sample). None promotable.

### [high] The old size ladder's audit verdict ('neutral, adds only variance') has reversed on the larger sample (did NOT survive verification)

Evidence: docs/sharps-audit-2026-11-18.md section 1: on 119 plays flat 1u -10.58u vs ladder -9.05u, concluded ladder adds no return and set flat 1u. My recount on 292 headline plays: ladder units sum = +45.89u on 407.0u staked (+11.3%) versus flat +23.20u on 292u (+7.9%). All four sports: ladder +31.76u on 527.5u staked (+6.0%) versus flat +13.53u. Size buckets: 1.0u n=176 +1.5%, 1.5u n=22 -3.2%, 2.0u n=83 +24.4%, 2.5u n=4, 3.0u n=6 -8.3%, 4.0u n=1. The bucket ordering is not monotone (1.5u loses).

Impact: The Nov 18 decision removed the ladder using 119 plays; the current data does not support 'ladder adds nothing', but also does not support it adding anything: 1.5u and 3.0u lose, only 2.0u wins, and the ladder is built on the same gates tested above. CLAUDE.md's flat-1u rule and the 'untested' label stay correct either way.

Fix: Do not re-promote the ladder on this evidence. Add the ladder as a labelled shadow (it already is in cards_record.json units_pl) and read its CLV by size bucket. If kept, state its n=292, SE and t=1.4 beside the flat line.

### [high] ROI is measured at Polymarket's displayed price, not at a price a follower could pay; only 28 of 382 plays have an ask stored

Evidence: Row field `price` = Gamma displayed price (card v2.pm.kind 'displayed' on 176 of 382 sf rows; no kind recorded on the other 206). `pm_ask` exists only on recent cards: 28 of 382 headline plays (earliest cut 1796080500 = Dec 1). On those 28: mid ROI -3.2% vs ask ROI -4.2%; mean ask minus mid = 0.50c (NBA 0.55c, CBB 0.47c). Applying 0.5c to all 292 plays costs roughly 1 ROI point at an average price of 0.546 (my estimate, not stored). The prereg (docs/sharp-card-prereg.md 'Bet, price and result') already says price is a mid or last price, not the ask, with a second line at the ask 'when one exists'.

Impact: The +7.9% headline is a mid-price paper return. At the ask it is about +6.9% on the same plays (about 1 pt per bet), before any slippage on size. Smaller than the error bar, but it moves the point estimate for every tier slice and CLV.

Fix: Store the best ask and depth at the cut on every card going forward (already coded for forward cards) and publish ROI at the ask as the headline. Do not back-estimate historical asks; show 'n with ask' beside it.

### [high] No price edge supports the ROI: Pinnacle CLV is zero overall and negative in NFL, the sport with the biggest ROI

Evidence: pinclose rows (kind pinclose, play sf), headline sports, pts = (Pinnacle no-vig close fair - price at the cut) x 100: all n=175 mean -0.02 pts SE 0.12; NBA n=85 +0.19 (SE 0.20); NFL n=37 -0.45 (SE 0.16, t -2.8); CBB n=53 -0.08 (SE 0.16); CFB n=41 -0.17 (SE 0.11). Polymarket close CLV on the sf all rows (close rows): NBA n=113 -0.10 pts (SE 0.09), NFL n=54 +0.19 (SE 0.10); no closes exist for CBB or CFB (167 close rows, all NBA/NFL). Plays that beat Pinnacle's close: n=71 ROI +2.6%; plays that did not: n=104 ROI +4.3%. Price-vs-fair at the cut on the 93 plays that store it: mean -0.105 pts. Matches docs/sharps-strict-rules-2026-11-30.md section 6 (-0.01 pts, n=141).

Impact: A +20.5% NFL ROI on n=54 with negative CLV is the signature of variance, not skill: the market moved away from these plays after the cut. CBB and CFB (53% of the headline plays by count: CBB 125 plus CFB 90) have no Polymarket CLV at all, so a college record can never be validated against the close.

Fix: Make CLV vs Pinnacle (all sports) the lead statistic on the Record page with its SE and n, and show ROI as secondary. Fix the CBB closes feed (data/pm_closes.json) so a CLV exists for CBB. Treat any slice whose CLV is not above 0 as unconfirmed.

### [medium] Variant naming collision: 'fwd' variant (forward wallet books) is read as 'forward in time' on the pages

Evidence: cards_record.json sports.<sport>.sf.fwd.* are variant B 'forward rows' (wallet books built only from games after the wallet was selected, docs/sharp-card-prereg.md Variants), not time-forward. Example NBA ML: variant all n=78 +7.3%; variant fwd n=63 -10.2% (32-31); NBA spread fwd n=15 -18.4%; NBA total fwd n=18 -24.9%. Versus the page's 'Forward' row, which is cut >= Nov 16.

Impact: Two different things are called forward. The pre-registered test is 'A passed while B has n>=100 and ROI <=0' means 'A passed; B does not support it'. Today NBA ML B is already n=63 at -10.2% while A is +7.3%: if this reaches n=100 at <=0 the registered wording says the headline is not supported. That caveat is not visible on the Record page.

Fix: Rename the grader variant to 'wallet books: after selection only' on every page and add the A-vs-B check to the Record page header for NBA and CBB. Keep file keys unchanged to avoid a backfill.

### [medium] Two pages report different headline records: side-cards.js counts non-counted cards, Sharps V2 does not

Evidence: sharp-money/side-cards.js (loaded by sharp-money/index.html and new/index.html, ?v=62) reads `rawg = ...sf.all[g].all_cards`. sharps-v2/sv2-record.js `rec.playRows` requires `r.counts === true`. Recount: all_cards 3-sport headline n=294, 169-124-1, +23.427u, +7.97%; counted (Sharps V2) n=292, 168-123-1, +23.205u, +7.95%. The two extra rows are CBB ML plays flagged why_not 'built after game start' (cbb-hamp-maslow-2026-11-27 loss -1.0 at .475; cbb-verm-merri-2026-11-27 win +1.222 at .45), both with cut before game start. All four sports: 384 vs 382 plays. NBA (n=113) and NFL (n=54) agree on both pages; CFB hiding agrees (CFB excluded from the pooled headline on both, shown in 'By sport' as tracked, n=90, -9.673u).

Impact: Small (0.22u, 2 plays) but two different definitions of 'the Record' are live, and the pre-registered rule says non-counted cards never enter n or ROI.

Fix: Make side-cards.js read `counted` (and flatOf for nonlock rows) or retire it in favor of Sharps V2. If a play was built after game start it should be listed, not counted. No stored row change.

### [medium] Stale tracked duplicates are live-deployable and differ from the originals

Evidence: git ls-files shows tracked: sharp-money/following 2.js (397 diff lines vs following.js), sharp-money/side-cards 2.js (606 diff lines vs side-cards.js), sharp-money/new/index 2.html (884 diff lines vs new/index.html). Not referenced by any html/js/yml/py (grep). scripts/grade_side_cards 2.py (untracked) differs from grade_side_cards.py by 65 diff lines; scripts/sf_shadows 2.py is byte-identical to sf_shadows.py. The untracked workflow copies and docs ' 2' files were not byte-compared here.

Impact: The tracked sharp-money duplicates are served from Pages at a guessable URL with an older record logic, so a visitor or a future edit can pick up a different Record. The grade_side_cards 2.py variant could be executed by mistake and write different rows.

Fix: Delete the tracked ' 2' files from the repo in a PR (they are copies) and do not run grade_side_cards 2.py; confirm with git diff which version of the grader is the one in the workflow.

**Open questions:**
- Should the Record page's 'Forward' definition change to 'since Nov 20 4:47 PM CT' so the headline rule has a clean forward sample (n=186 now)?
- Do you want the sharps record judged on CLV vs Pinnacle at the Polymarket ask (needs the ask stored at every cut) instead of ROI at the displayed price?
- CBB and CFB have no Polymarket closes (167 close rows, all NBA/NFL). Is fixing the CBB closes feed (data/pm_closes.json) in scope for V3, since 53% of the headline plays by count are college?
- Benchmark (SharpFlow) rows in h2h_record.json: NBA ML n=51 +18.6% reports 18 plays 'cancelled later', and the 'after cut' group is +37.6% n=14. Is the benchmark headline graded on the file at our cut including those later cancels? The doc says 'later cancels included', the field is ambiguous. Not verified here (outside the Vault record).
- Why does the builder show a GAP-LEAD play on a side whose reason is 'gap_lead:score_not_positive' and whose press_edge/blend_edge are negative (example cbb-bing-fairdk-2026-11-30, price .565, press_edge -15.8)? GAP-LEAD n=25 is +33.6% in-sample; if it is a rescue rule it needs its own registration.
- Which of the untracked ' 2' workflow, data and docs duplicates are byte-different from the originals? I compared only the tracked sharp-money files and the two scripts.

## ui

The live Sharps and Following tabs are the V2 layer (sharps-v2/embed.js, loaded by both shells, v=31), and V2 is largely clean. Its copy follows CLAUDE.md: flat 1u on NBA, NFL and CBB, none on CFB, every size carries the "untested rule" label, and there are no "hot", "proven" or "agree" words. Its 91 core tests pass. The real problems are elsewhere. (1) The NBA Lines page counts sharp Polymarket accounts inside an "N of M signals" WATCH/LEAN agree count, which CLAUDE.md forbids. (2) The Evidence tier labels rank in the opposite order of the forward results, but sort and pip as if Clear were best. (3) Several untouched legacy surfaces (NBA Sharps tab, game-page section, tracked duplicate files) still use the old "Hot"/"Proven"/ladder wording and are not in sync with V2. (4) A few claims are static strings rather than computed from the data. Data caveat: I did not run git fetch, so branch freshness (pm-cards-live last commit 2026-12-02 4:03 PM CT, pm-holders-data 4:23 PM CT) may just be my local refs. I did not render the pages on mobile or run an accessibility pass.

**Sound, keep:**
- sharps-v2 copy deck is clean: no 'hot', 'proven', 'agree', 'lock' wording in rendered strings; every size goes through ui.playPill, which requires SV2.sizesOk() (the file marked context_only) and always shows 'untested rule' (sv2-core.js:221, 662-666).
- Size rule matches CLAUDE.md in V2 and classic: flat 1u on NBA, NFL and CBB, none on CFB (sv2-core.js PLAY_SPORTS; side-cards.js FLAT_SP and flatRow); the ladder is kept only as units_ladder shadow. live.json confirms stored sf.units is the ladder (1 to 2.5) while shown_units logic ignores it.
- Context-only guard: live.json context_only:true and wallets.json context_only; the Record page labels units as 'flat 1u at the stored price at the cut, not the size the page shows'.
- Record page already flags improving records with n ('Watch closely: n=' and 'small sample, n=') and separates in-sample, forward and since_nov16 buckets with an in-sample label; forward tier log has 178 graded rows (first logged cut 1795454100).
- Accounts table discloses survivorship ('Accounts reach this list after a good run ... read this as context, not a test') and the by-account-tier table ties to the price tier, not the dollar record.
- V2 handles failed fetches (retry button, stale-file banner 'Last refresh failed, showing the earlier file', 'Could not load the data file'). Mobile shell pins dark tokens after the 2026-11-24 contrast audit. node sharps-v2/tests/sv2-core.test.mjs: 91 passed, 0 failed, 4 skipped.
- Classic (index.html) and phone (new/index.html) shells are in sync: same cache versions (side-cards v=62, following v=13, v2-pages rec6, embed v=31); the gates.js header and v2/gates.js do not read wallet money for Top Reads/SM_GATE (its Polymarket mentions are exchange price quotes, not sharps).

### [high] NBA Lines page counts sharp Polymarket accounts in an agree total with WATCH/LEAN labels

Evidence: nba/ui/projections.template.html:8052-8062 lvSignals() pushes {k:'Sharp accts'} (Polymarket sharp-account net dollars, F.sharp/5000) into the same SIG array as Pinnacle, Kalshi, Novig and Money. Line 8174 computes agreeN = max(nA,nH) over SIG; line 8179 renders 'N of M signals point to X' with the label WATCH when agreeN>=3 else LEAN, with the sub-line 'Pinnacle, sharp accounts, big tickets and money, read together. Context only.' Line 8639 builds a 'Strongest sharp lean' KPI from the same signals. Line 9460 defines 'Agreement' over references that include 'sharp Polymarket accounts'. CLAUDE.md: sharp money 'does not count toward an agree total'. The same repo's own copy at sharp-money/v2-pages.js:246 says sharp accounts are 'Shown for context only; never counts toward an agree total' and that held out they went 113-122 (48.1%). File last committed 2026-12-03 9:32 AM CT.

Impact: A WATCH label on an NBA game can be reached partly or wholly by a signal the audit (docs/sharps-audit-2026-11-18.md) showed did not predict results. The Sharp Money pages promise one thing and the NBA page does the opposite. The word 'lean' also reads as a bet signal.

Fix: Remove 'Sharp accts' from lvSignals() (or render it outside SIG and outside agreeN/nA/nH), drop it from the 'References' sentence at 9460, and drop the 'sharp accounts' wording from the 8179 sub-line and the 8639 KPI. Rename 'Strongest sharp lean'. Add a test asserting no wallet-derived signal enters any agree count. No historical rows are affected unless a logged agree count was persisted from this UI (check; if so it needs a backfill).

### [high] Evidence tier labels rank opposite to the forward results, with a 1u pill on the weakest-labelled plays

Evidence: /private/tmp/claude-501/s/340578429796/scratchpad/ui/tier_record.json (git show origin/pm-cards-live:tier_record.json), forward bucket, NBA+NFL+CBB: Clear 2-9, n=11, -7.28u, ROI -66.2%; Mixed 5-7, n=12, -1.68u, -14.0%; Thin 19-7, n=27, +13.59u, +50.3%; Contested 58-41, n=99, +7.81u, +7.9%. Total forward n=149, +12.44u, about +8.3%. sv2-core.js tier copy ranks Clear (3 pips) first through Contested (0 pips); tierOrder drives sort. Today's slate in live.json v2_slate: 13 plays, 10 Contested, 1 Mixed, 2 Thin, 0 Clear, and each carries the 1u pill (sv2-core.js:249 shownUnits ignores tier). The page's own copy says the tier 'has no record yet' (sv2-core.js info.sharps) while 149 graded forward rows exist.

Impact: Pips and sort order imply 'Clear = best, Contested = avoid', yet the only forward data points the other way. Sample sizes are small (n=11 and n=12 for Clear and Mixed), so this is not proof, but the UI asserts an ordering it has not earned and still sizes Contested plays at 1u. 'No record yet' is stale, and the in-record 'Forward, inside the noise' tail is a hardcoded string (see separate finding).

Fix: Keep the tiers but stop presenting them as a quality ranking until the forward test says so: drop pips or neutral-colour them, show the forward W-L and n beside each tier on the Sharps page, replace 'has no record yet' with the live forward line, and consider showing no size on Contested plays (the page itself says stored facts point the other way). Flag Thin (+50.3%, n=27, in the 'Watch closely' sense) for monitoring per CLAUDE.md.

### [medium] Record page 'inside the noise' is a hardcoded phrase, not a computed statement

Evidence: sharps-v2/sv2-record.js:281-285 rec.likeLine always appends 'Forward, inside the noise.' / 'In-sample, inside the noise.' / 'Informational ... inside the noise.' regardless of the numbers. The 'small sample' flag (MG_SMALL=30, line 553) and 'Watch closely' flag (lines 585-588, 784, 1010) key only on n<30 and units>0, and the SE note exists (NEED_N=300, line 18) but no per-row interval is shown (cards_record.json carries flat_ci, for example CBB ml counted flat_ci [-0.2633, 0.0494]).

Impact: A cell such as Clear forward -66% (n=11) or Thin +50% (n=27) is called 'inside the noise' by assertion. If a bucket were ever outside the noise the page would still say it was inside. Rows with n of 30 to 299 and a positive ROI carry only 'Watch closely: n=', which is correct, but nothing tells the reader the interval spans zero.

Fix: Compute the phrase: show 'inside the noise' only when the stored flat_ci or the SE-based interval contains 0, and say 'outside the noise' otherwise. Show the interval or SE in the cell. Keep 'Watch closely: n=' on every improving record.

### [medium] Following/Record 'past record has not held up going forward' sits directly above a table showing wallets at +13.4% forward

Evidence: sv2-record.js:1046 PAST_NOTE = 'These records come from games before we picked the account ... They have not held up going forward.' Computed from /private/tmp/claude-501/s/340578429796/scratchpad/ui/wallets.json (pm-cards-live) with the same fwd fields rec.acctAgg() reads: 296 active wallets, 5,926 forward bets, flat ROI +13.4%, win rate 56.0% (NBA 2,669 bets +10.4%; NFL 1,436 +19.5%; CFB 770 +13.8%; CBB 1,051 +12.7%). 'Beats the close' wallets: 34 wallets, n=1,794, +15.7%, win rate 47.4%. Versus our plays forward about +8.3% (n=149) and plays' own CLV about -0.01 pts (docs/sharps-strict-rules-2026-11-30.md:78).

Impact: The claim in the note is true of our copy-the-wallet rule (audit: card 'proven' rule -6.4% forward, t -3.0) but is read as being about the wallets, and the table above it shows them winning at their own fill prices. This is the SharpFlow-style large unit number the owner wants to explain. The page discloses the survivorship ('Accounts reach this list after a good run') but never states the gap between the wallet's price and the price a follower gets, which is the actual finding.

Fix: Reword the note to say what was tested ('copying them at the price shown did not beat the market in our forward tests') and add a one-line, computed comparison of wallet-price ROI versus the stored copy-price ROI for the same plays. Keep the survivorship disclosure. Flag the +13.4% (n=5,926) as a record to monitor, not a result.

### [medium] Following table ROI column is dollar-weighted and unlabeled next to a flat-ROI 'Since tracked' column

Evidence: sv2-following.js:345 roiCell shows r.roi (dollar ROI), COLS label is just 'ROI' (line 408); 'Since tracked' shows flat_roi with a ' flat' tag (line 323). Example wallet in wallets.json NBA 'Zzzz87': roi +14.4% (dollars, pnl $113,245), flat_roi -1.5%, tier 'loses'. Only the row detail (line 757) says 'by dollars'. Across wallets with n>=30, median dollar ROI vs flat ROI: NBA 12.4% vs 10.5%, CFB 14.4% vs 11.1%, CBB 22.9% vs 15.4% (computed from the same file).

Impact: The headline ROI a reader scans is the more flattering dollar number, dominated by large stakes, and is also the in-sample selection metric ('hot' = roi > 3%). A wallet can show +14% in the list while flat-staked it is slightly negative.

Fix: Label the column 'ROI ($-weighted)' or show flat ROI by default with dollar ROI in the detail. Keep the 'hot' definition off the page (see classic-wording finding).

### [medium] 'Since tracked' includes bets placed before the wallet was added

Evidence: wallets.json v2_fields: 'fwd = rows with src forward, settled at or after the wallet's first_seen (a bet may have been placed before it)'. The Following column is titled 'Since tracked' (sv2-following.js:408) and the Record header says 'settled since the wallet was first tracked'. The Record note admits it ('a bet placed before an account was added can settle after it').

Impact: Wallets are added after a good run, so positions opened during that run and settling after the add date count as forward. The Following page label overstates how clean the window is; the Record page discloses it in a note, the Following table does not.

Fix: Count only bets first filled at or after first_seen (a first_fill field already exists in since.json items), or rename the column 'Settled since tracked' and repeat the caveat on the Following page. Rebuild the forward tallies and the Accounts aggregate from the corrected rule, and republish the history. Needs a historical backfill.

### [medium] Legacy 'Hot' / 'Proven' wording and ladder code remain live outside the V2 tabs

Evidence: The V2 copy deck forbids 'hot', 'proven', 'lock', 'strong' (sv2-core.js:226), yet embed.js replaces only the two tab mounts. side-cards.js (v=62, 1,321 lines) still builds 'Hot wallets on X', 'Hot sharps' and 'hot' counts on the game-page section (mountGame) and in the NBA app's Sharps tab (nba/ui/projections.template.html:3431-3432, 3383, 4128-4131 'Proven-sharps side cards'), which loads side-cards.js and following.js but not embed.js. following.js:534 defines 'Hot' as 6+ bets, 55% win rate, ROI > 3% and the NBA tab shows it. side-cards.js:573 units() falls back to units_clean_ladder when units is null; live.json plays carry units_clean_ladder:5 (NBA Hornets and Nets examples).

Impact: Two vocabularies for the same data; the NBA Sharps tab never got the V2 rewrite or the flat-size copy. The audit found the 'proven' rule did not predict forward results (-6.4%, t -3.0) so 'Hot' and 'Proven' overstate. A ladder size could surface if the flat conversion is skipped.

Fix: Mount V2 on the NBA Sharps tab and the game-page section, or port the V2 wording there. Remove the units_clean_ladder fallback in side-cards.js:573 (return null). Keep a test that fails if any shipped Sharp Money surface renders a number of units other than 1 or none.

**Open questions:**
- Does the NBA Lines page's persisted agree count (8174-8179) feed any logged record or Top Reads/Summary list, or is it display only? If it is logged anywhere, history needs a backfill per CLAUDE.md.
- Is the pm-cards-live cron still running? My local refs end at 2026-12-02 4:03 PM CT and I did not fetch; confirm freshness on origin before concluding staleness.
- Wallet-price ROI is +13.4% forward (n=5,926) while copy-price plays show about +8.3% (n=149, strict rules doc CLV about -0.01 pts). What is the per-play gap between the wallet's fill and the stored copy price? That is the quantity that explains the SharpFlow unit totals and should be a computed line on the page.
- Should Contested plays carry a size at all, given the page itself defines Contested as 'stored facts point the other way' and 10 of today's 13 plays are Contested? This needs the owner's decision, since the 1u-on-all-tiers rule was set deliberately on 2026-11-21.
- Wallet inclusion rule: does the roster filter (build_pm_wallets.py or rank_pm_wallets.py) use a metric that includes the forward bets (current dollar ROI > 3%)? If so the forward tallies carry survivorship that the first_seen date does not remove. I did not read those scripts (outside this dimension).

## registry

I inventoried 18 registered or semi-registered rules and read their current forward numbers from origin/pm-holders-data, origin/pm-cards-live, origin/sharp-history and origin/main (read-only, as of 2026-12-03 about 4:35 PM CT). Scratch scripts are in /private/tmp/claude-501/s/340578429796/scratchpad/forward/ (tier_check.py, shadows_fwd.py, tier_tests.py). Bootstrap intervals are 95% unless stated, 10,000 resamples, seed 20261111.

HEADLINES
1. Nothing has reached a registered final read, so no rule has a verdict yet. Due soon: CFB lock/tier reads on Mon 2026-12-07 (n=18 ML locks vs 300 needed: Underpowered), nba-edge-rules on or after 2026-12-10, NFL Step 3 tape (sharp:follow at n=88, crosses 100 within days).
2. The five Sharps V2 registrations (tier v2t-1, shadow size v2s-1, flags v2f-2, move grade mg-1) cannot be read as written. Their primary metric needs 100 plays per side, and the comparison group is empty (NBA 1 vs 60, NFL 1 vs 19). They will end Underpowered by construction.
3. The three shadow rules registered Nov 16 (only/two/seas), picked because they looked better in-sample, are forward-worse than the plain shown play: headline since Nov 16, shown n=252 +6.8% [-5.4,+18.9]; only n=138 +0.7%; two n=43 -6.5%; seas n=132 -2.2%.
4. The registered pass test (lock, moneyline) is currently negative on ROI in 3 of 4 sports on variant A (NBA -4.2% n=46, CBB -9.9% n=43, CFB -21.4% n=18; NFL +5.4% n=10). The plays shown to users are not the same thing as the locks.
5. Registration hygiene is mostly good (checked), with one real breach: the tier forward record counts 13 plays cut before the registering commit (Nov 23 6:29 PM CT).

REGISTRY TABLE (rule | frozen, Central | read date | kill rule | current forward result | verdict)
1 Lock test NBA/NFL/CFB (docs/sharp-card-prereg.md, commit 93f1de88546) | Nov 11 3:40 PM; earliest card cut Nov 11 6:15 PM (verified, rule first) | NBA mid-April 2027 (first Monday after last regular-season game, calendar date not in repo), NFL Tue Jan 12 2027, CFB Mon Dec 7 2026 | no kill; Fail only at n>=300 | Variant A counted ML locks (cards_record.json): NBA n=46 ROI -4.2% [-24.6,+14.7] CLV -0.09pt [-0.26,+0.07] (clv n=43); NFL n=10 ROI +5.4% [-32.0,+36.2] CLV +0.50pt [+0.10,+0.90]; CFB n=18 ROI -21.4% [-54.8,+12.1]. Variant B forward-only: NBA n=28 -31.1% [-54.9,-7.5]; NFL n=8 +21.7%; CFB n=17 +16.8% | NBA keep (about 300-320 by mid-April at the current 2.1 a day, borderline); NFL underpowered (about 27 by Jan 12); CFB read now (Dec 7), Underpowered
2 Lock test CBB (docs/sharp-card-prereg-cbb.md) | Nov 12 5:58 PM, starts 6:00 PM | Monday after the 2027 men's title game | same | A n=43 ROI -9.9% [-25.6,+4.9]; B n=47 -1.0% [-16.2,+14.2]; CLV not available | keep, borderline for 300 (about 2.2 a day)
3 Shadows only/two/seas (docs/sharp-shadow-rules-nov16.md) | Nov 16 1:29 PM; in-sample boundary Nov 16 12:00 AM; zero plays fall between boundary and commit (checked) | none stated (guide: 300 ML locks per sport) | none | forward since Nov 16, variant all, all markets: only NBA n=44 -18.3%, NFL n=10 +28.5%, CBB n=84 +7.3%; two n=43 headline -6.5% [-34.0,+21.3]; seas n=132 -2.2% [-18.2,+13.5]; shown n=252 +6.8% | kill (fitted in-sample, forward behind shown, no kill rule exists)
4 Tier shadows tA/tB/tC (docs/sharp-tier-prereg.md) | Nov 18 8:47 AM; first card Nov 19 12:00 AM | NFL Jan 12 2027, NBA mid-April; min n 300 with close; pass on 99.17% CLV interval | CLV interval wholly below 0 at n>=300, or ROI interval below 0 at n>=1,000 | NBA tA n=145 plays (134 with close) CLV +0.07pt [99.17%: -0.15,+0.28], ROI +4.8% [-14.3,+24.3]; NFL tA n=44 CLV -0.02pt [-0.38,+0.32], ROI -32.7% [-59.0,-5.5]; NBA tB 0-8, tC 0-3; NFL tB 5-3 n=8, tC n=3 | NBA tA keep (only well-powered test; about 9.6 plays a day, so n=300 near Dec 20, estimate); everything else underpowered
5 Tape Step 3 (docs/sharp-speed-prereg.md) | Nov 18 9:01 AM | cleared at n>=100 | mean-2se below 0 at n>=100 (mis-specified, see finding) | NBA sharp:follow n=903 -0.29pt (se 0.24, wallet CLV +1.28, slip +1.57) not cleared; NBA dull:fade n=4,282 -1.05pt (se 0.08); NFL sharp:follow n=88 +0.96pt (se 0.46) too few; NFL dull:fade n=712 -1.19pt (se 0.12); controls not cleared | kill dull:fade both sports; NBA sharp:follow not cleared (wallet edge eaten by slip); NFL sharp:follow read soon, then re-read on next 100
6 Agree Step 4 (docs/sharp-agree-prereg.md) | Nov 19 12:47 PM; rows from Nov 20 12:00 AM | NFL Jan 12 2027, NBA mid-April; cells need 150 rows with close and 40 games | wrong-side interval at minimums | NBA boost agree n=35 rows/33 games vs none 73/52, diff +0.6pt [98.75%: -3.4,+5.2]; veto 27 vs 73, diff -2.4pt [-6.7,+1.6]; NFL cells 2, 3 vs 7, read share 30.5% | NBA keep, underpowered; NFL underpowered and unreadable by data
7 CBB money vs bets (docs/cbb-split-move-prereg.md) | Nov 19 12:30 PM; counts from Nov 20 12:00 AM | 300 treat games or Selection Sunday Mar 14 2027 | 'not proven' if short | treat 15 logged, 12 graded, 6-6 ROI -4.0% [-52.7,+44.8], line CLV -0.375pt [-0.875,0.0]; split_only 10-4 +36.1% n=14; move_only 76-63 n=140; rlm total 93-97 -6.6% n=190 | underpowered (about 1 treat a day, about 115 by Mar 14, estimate); keep logging
8 Tier v2t-1 and size shadow v2s-1 (docs/sharp-tier-v2-prereg.md) | Nov 23 6:29 PM (d0c2076be5b) | same dates as 1 | final read only; shadow dropped if its ROI interval is below flat at n>=300 | forward groups NBA 1 vs 60, NFL 1 vs 19, CBB 55 vs 6 (min 100 per side); Clear 2-10 n=12; shadow -2.6% vs flat +6.6% on the same 163 sized plays | underpowered by construction, redesign
9 Flags v2f-2 | Nov 23 6:29 PM | same | n 300 and 100 toward and 100 quiet | forward A toward: NBA 5, NFL 7, CBB 11, CFB 4 plays; readable move toward NBA 2, NFL 3, CBB 3 | underpowered by construction
10 Move grade mg-1 (docs/sharp-movegrade-prereg.md) | Nov 24 12:17 PM (REGISTERED_CUT 1795544237 = 12:17:17 PM, matches) | same | final read only | forward letters NBA A2 B7 C5 D26, NFL A1 B6 C2 D5, CBB A5 B11 C3 D24; needs 30 per A/B/C | underpowered by construction
11 nba-edge-rules (docs/nba-edge-rules-prereg.md) | Nov 18 1:34 PM; window Nov 19 to Dec 9 | on or after Dec 10 2026 | none, inconclusive if short | not read here | due in 7 days, not today
12 nba-ast-a (docs/nba-ast-a-prereg.md) | Dec 3 6:14 AM; chosen on 53 in-sample props, 42-11, +33.2% | later of 100 settled or Jan 31 2027 | CONTRADICTS rule | counts only | underpowered, flagged for monitoring (n=53, selected)
13 pm-shadow-limit (docs/pm-shadow-limit-prereg.md) | Dec 3 10:04:17 AM (window set by #628) | later of 60 fills or Feb 1 2027 | CONTRADICTS rule | counts only; daily workflow now runs | underpowered
14 sptot-price-floor | Nov 25 10:28 PM commit | one held-out read | decision rule | backtest, held-out window was partly seen (disclosed 73-row look) | not a clean test, any pass needs a forward re-read
15 stale-number plus priced | Nov 19 8:35 and 8:52 AM | needs 100 treatment games | not proven | replay: NBA T2 57 games line CLV delta +0.87 [+-0.39] but priced realized delta +0.105 [+-0.242]; CBB realized delta -0.057 vs NBA +0.105 breaks the same-sign condition | underpowered
16 solo, pub, sfx, signals (ev_on, limit_rising) | documented in docs/side-cards.md, no prereg | none | none | solo equals sf on ROI (n=252 +6.8%); pub n=194 +3.6% | unregistered: register with a kill rule or retire
17 Strict-rule shadows proposed Nov 30 (headline sports only, spread and total only) | not registered | n/a | n/a | in-sample only | register now, every day of delay shrinks the forward window
Other registrations not read: nba/docs/sharp-follow-prereg.md (Oct 22), nba/docs/steam-chaser-prereg.md (Oct 30).

**Sound, keep:**
- Core registrations came before the data: earliest NBA/NFL/CFB card cut Nov 11 6:15 PM CT vs lock prereg commit Nov 11 3:40 PM CT; CBB registered 5:58 PM CT with counts from 6:00 PM CT (REGISTERED_FROM 1794528000); earliest CBB card cut Nov 13 3:45 PM CT.
- The lock gates in code (build_side_cards.py lock_shadow: 0.60 share, n>=15, 1.5x press, no proven against, proven for) match the registration and are unchanged since 93f1de88546 except a comment edit.
- Frozen universe is enforced in code in three places: sf_tiers.py REGISTERED_AT guard, sharp_agree.py, and pm_sharp_tape.py --first-seen (workflow passes it); ledger has 3,862 wallets, 649 first seen after Nov 19 12:00 AM CT and excluded from tier tests. CBB follow-only wallets are kept out of card tests (build_pm_ledger.py UNIVERSE_SPORTS).
- Thresholds in flags_v2.py (FLAGS_T_A, FLAGS_T_C) and move_grade.py match the spec tables; flags_v2.py and move_grade.py have a single commit each; mg REGISTERED_CUT 1795544237 equals 12:17:17 PM CT, 16 seconds before the registering commit. mf rows: 0 before the flag registration.
- The shadow in-sample boundary is clean: 100 graded shown plays cut before Nov 16 12:00 AM CT and 0 between the boundary and the registering commit. Prereg in-sample numbers reproduce from the stored data (tier Contested 53-32 n=85, none 31-23 n=54).
- sf_shadows.py matches its doc definitions (only, two, seas); the documented gap (a card lists at most 4 proven wallets) is real. Forward v2_tier log is append-only with no duplicate keys, every logged row joins a graded result, 0 stale prices over 30 minutes, price_src all pm.
- tier_plays two-sided requirement is harmless: all 205 NBA/NFL frozen cards have holders on both sides of every market group; tA fire counts on cards (52, 47, 46 NBA) equal the record.
- pinclose treats an unseen Pinnacle re-read as unreadable rather than 'no move', which avoids inventing a zero; byte-identical ' 2' copies of the three core prereg docs mean no divergent registration exists.

### [high] Tier, flag and move-grade primary metrics cannot be read: the comparison groups are structurally empty

Evidence: Forward v2_tier log (pm-holders-data pm_cards/*/v2_tier, 195 rows, scratch tier_check.py): No-wallet-against vs Against-by-wallets is NBA 1 vs 60, NFL 1 vs 19, CBB 55 vs 6 (a1-a3 facts); readable market move NBA 1 vs 24, NFL 0 vs 6, CBB 7 vs 0. Prereg docs/sharp-tier-v2-prereg.md needs 100 per side. Flag A toward forward n: NBA 5, NFL 7, CBB 11; readable toward move NBA 2, NFL 3, CBB 3 (needs 100 toward and 100 quiet). mg-1 forward: NBA A=2, NFL A=1, CBB A=5 (needs 30 per A, B, C). pinclose_record.json: move readable on only 53 of 122 NBA, 13 of 54 NFL, 20 of 135 CBB graded plays (no_pinnacle_tape_after_cut 69, 40, 60).

Impact: Four registrations (v2t-1, v2f-2, mg-1, v2s-1 ordering) are guaranteed to end Underpowered, so the season of forward data they promise will not produce a verdict. The docs concede this ('the honest expectation is Underpowered'), but the page keeps tier and letter labels live meanwhile.

Fix: Stop treating these as tests. Register one replacement per question with a metric that can fill: pooled across sports, price-CLV at the T-15 stored price against Pinnacle close (CLV, not after-cut move), 300 plays, one registration date. Or drop the labels from the page until a read exists. Keep logging (append-only, cheap).

### [high] Shadow rules only/two/seas were fitted in-sample and are forward-worse than the plain shown play, and have no kill rule

Evidence: docs/sharp-shadow-rules-nov16.md registered Nov 16 1:29 PM CT after 100 graded plays; in-sample seas +4.2% vs shown -3.4%. Forward since Nov 16 12:00 AM CT (scratch shadows_fwd.py on pm_record/cards rows, variant all, all markets, flat 1u): headline NBA+NFL+CBB shown n=252 142-109 +6.8% [-5.4,+18.9]; only n=138 74-63 +0.7% [-15.8,+16.7]; two n=43 23-20 -6.5% [-34.0,+21.3]; seas n=132 70-61 -2.2% [-18.2,+13.5]. NBA alone: only n=44 -18.3%, two n=29 -22.4%, seas n=47 -10.3% vs shown n=103 -3.1%. Boundary check: 0 plays cut between Nov 16 12:00 AM and the 1:29 PM commit.

Impact: Confirms the regression to the mean that docs/sharps-strict-rules-2026-11-30.md predicted: filtering to proven wallets 'for and none against' does not improve results. All intervals overlap fully, so it is not proof of harm, but there is no support for any of the three.

Fix: Retire the three shadows from the Record page (or keep as report-only) and add a one-line note in the doc: forward n and ROI as above, killed on the in-sample-selection rule. Do not promote 'seasoned wallets' to the card.

### [high] v2s-1 evidence-tier ordering is inverted so far: Clear 2-10 and the tier-scaled size trails flat

Evidence: tier_record.json forward (headline, n=166): Clear 2-10 n=12 -69.0% units -8.28; Mixed 6-7 n=13 -3.3%; Thin 22-9-1 n=32 +45.9%; Contested 63-46 n=109 +5.6%. v2s-1 sizes Clear 1.5u, Thin 0.5u. Shadow units -12.41 on 18.0 staked for Clear. On the 163 sized plays flat +10.71u (+6.6%) vs shadow -2.64u on 99.5 staked (-2.6%). Kill rule needs n>=300 at the final read. In-sample numbers quoted in the prereg reproduce exactly (Contested 53-32 n=85 +9.1%, none 31-23 n=54 +13.1%).

Impact: The label named 'Clear' is the worst forward bucket so far, and the Thin bucket (n=32, mostly CBB) is the best. Underpowered, so not a verdict, but it should not be presented as 'more evidence'.

Fix: Flag Thin (n=32, +45.9%) and any improving slice for close monitoring with n, never promote. Consider renaming 'Clear' (it implies a conclusion the data does not support) until the forward read; do not size by tier.

### [high] Registered lock test (the only pass test with a defined verdict) is trending negative, and the primary variant is the hindsight-contaminated one

Evidence: cards_record.json (pm-holders-data, generated Dec 3 2:21 AM CT): variant A (all rows incl. backfill, primary) counted ML locks NBA n=46 ROI -4.2% [-24.6,+14.7]; CBB n=43 -9.9% [-25.6,+4.9]; CFB n=18 -21.4%; NFL n=10 +5.4%. Variant B (forward rows only): NBA n=28 -31.1% [-54.9,-7.5]. Since Nov 16 (shadows_fwd.py) lock ML headline n=87 won 62-25 (71%) at ROI -11.0% [-23.9,+1.6], NBA n=38 -12.3%, CBB n=41 -10.7%. Prereg only triggers 'B does not support A' at B n>=100. docs/sharps-audit-2026-11-18.md already found the A-style history is selected on results.

Impact: The test most likely to justify a pick label is measured on the variant the prior audit called contaminated, and the follow-the-money locks win often but at prices that already include it (negative ROI at 71% wins). NFL CLV +0.50pt [+0.10,+0.90] is the one positive interval, n=10: flag for close monitoring, sample 10.

Fix: Keep the registration unchanged but make the final read lead with variant B and report A second (a decision for the owner, as a new dated registration). Stop quoting A ROI beside shown plays. Sizes shown to users should not reference lock results.

### [high] Every registered ROI is at Polymarket's displayed mid or last price, not the price a follower pays

Evidence: Priced at 'displayed price, no ask stored' in docs/sharp-card-prereg.md, sharp-tier-prereg.md, sharp-tier-v2-prereg.md. tape_record.json (n=903 NBA sharp:follow): slip +1.57pt, wallet CLV +1.28pt, net -0.29pt; NFL sharp:follow slip +1.21pt (n=88). Smoke run mean bid-ask spread 2.05pt (docs/sharp-speed-prereg.md). Computed on headline shown plays since Nov 16 (n=252, mean stored price 0.540): ROI +6.8% at stored price, +4.7% at stored plus 1.0pt, +3.6% at stored plus 1.57pt (estimate, my calculation, not stored data). plays_v2.py pm_ask is forward-only since Nov 30 (#595).

Impact: All card and tier ROI is overstated by roughly 2 to 3 points a bet at 20 plays a day, which is as large as the effect being hunted. CBB books are thinner than NBA, so its cost is likely larger (no CBB tape of asks).

Fix: Once pm_ask has enough forward rows, add an ask-priced ROI line beside every stored-price ROI, and make the pass condition use it. Until then label every Record number 'at displayed price, before spread'.

### [medium] Tier forward record includes plays that cannot count under the registration

Evidence: Registering commit d0c2076be5b is Nov 23 6:29:29 PM CT (git log). The tier prereg says the first card that can count is the first cut after it. pcl tier_record.json first_logged_cut=1795454100 (Nov 23 11:15 AM CT), forward_graded=195=logged_rows, and tier_record.py has no registered-cut constant (move_grade_record.py does: REGISTERED_CUT=1795544237). Scratch tier_check.py: 13 logged plays cut before the commit (NBA 6, CBB 7) plus 2 rows with counts=false (built after game start) are in 'forward'. 10 rows pre-commit carry shadow_units, 3 carry none. Headline forward as published n=166 +7.3% flat, shadow -2.6% on 163 sized; registered-only n=151 +9.0% flat, shadow -0.2% on 151.

Impact: Small (13 of 195) but it breaks the 'rule came first' guarantee that all of these records rest on, and v2s-1 shadow vs flat is read from the contaminated set. v2s-1 was also logged from 1:01 PM while the doc still said PROPOSED until 6:29 PM.

Fix: Add REGISTERED_CUT = 1795480169 to tier_record.py and flag_record.py (same pattern as mg), exclude counts=false rows, and move the 13 rows to 'logged_not_counted'. Rebuild tier_record.json and the in-sample/forward split in docs/side-card-record.md. Needs a historical backfill.

### [medium] Step 3 kill rule is mis-specified and not implemented; two clear kills are not acted on

Evidence: docs/sharp-speed-prereg.md: 'Kill: mean CLV minus 2 standard errors below 0 at n >= 100' (literally true of anything not cleared). scripts/grade_sharp_tape.py:103-106 only emits cleared, not_cleared, too_few. tape_record.json: NBA dull:fade n=4,282 mean -1.05pt se 0.08; NFL dull:fade n=712 -1.19pt se 0.12 (any sensible kill reading fires); NBA sharp:follow n=903 -0.29pt se 0.24 (mean+2se=+0.19, not killed); NFL sharp:follow n=88 +0.96pt se 0.46 (cleared threshold mean-2se=+0.04 at n=88, becomes live at n=100). Prereg warns about 0.1 expected false clears from 4 tests at 2se.

Impact: The tape keeps building rows for plays that already failed. NFL sharp:follow is about to cross n=100 with a lower bound barely above zero on 27 games: likely a chance clear.

Fix: Amend by dated registration: kill = mean + 2se < 0 at n>=100, implement the state in grade_sharp_tape.py, stop building dull:fade. Require the same-sign halves and the control check (already in the rule) before any NFL sharp:follow 'cleared' is believed; the doc already says re-read on the next 100.

### [medium] NFL agree test is unreadable by data and the data-quality clause covers NBA only

Evidence: pm_agree/sharp_agree_record.json (Dec 2 10:17 PM CT): NFL derived=141, read_share 0.305, no_read_why read_too_old 66, no_market_at_line 32; cells agree 10, against 8, mixed 7, none 18 rows; rows with close 2, 3, 1, 7. NBA read_share 0.937, cells agree 58, against 39, none 227 but with close 35, 27, 73. The prereg's 'no verdict, data' rule at 30% unreproducible applies to NBA rows only.

Impact: NFL boost/veto will sit at Underpowered without ever being declared a data failure; NBA reaches the 150-row-with-close minimum in the agree cell only around mid-January at about 2.5 a day (estimate).

Fix: Declare NFL 'no verdict, data' now by dated amendment (read_too_old 47%), and fix the holders-age window or retire NFL from this test. NBA keep.

### [medium] Improving forward slices to flag for close monitoring (house rule), all small

Evidence: flag_record.json forward: A away 15-6 +25.6% n=21; C away 23-11 +19.5% n=34; A toward 11-12 -9.4% n=23. move_grade_record.json forward: moved against 25-13 +18.2% n=38, D 31-24 +9.2% n=55, A 4-4 -0.6% n=8, B 12-12 -8.1% n=24. tier_record forward Thin 22-9-1 +45.9% n=32. cbb split_only 10-4 +36.1% n=14. NBA tA flat ROI +4.8% n=145 [-14.3,+24.3]. In-sample prereg text reports no separation.

Impact: If the page words 'moved toward your side' as supportive, the forward record points the other way. None of this is evidence at these n.

Fix: Add each with its n to the Record page's monitoring list and the next interim note. Do not edit page wording on this data; re-read at the registered final dates.

### [medium] Registered shadows suggested on Nov 30 are still unregistered, and several live shadows have no kill rule

Evidence: docs/sharps-strict-rules-2026-11-30.md section 6 recommends registering 'headline sports only, drop CFB' and 'spread and total only' as shadows 'with a date and a frozen definition'. No later doc or commit registers them (git log docs/). solo (sf_solo.py), pub (sf_publish.py), sfx (benchmark exclusion list) and signals ev_on and limit_rising are described only in docs/side-cards.md with no read date or kill rule. Strict rules doc: Pinnacle CLV on headline -0.01pt (n=141).

Impact: The forward window for any rule derived after the results opens only on its registration date, so each day of delay loses forward data. Unregistered shadows accumulate in-sample records the owner may quote.

Fix: Register both strict shadows with REGISTERED_T = the registration time and a kill rule (kill if interval is below shown at n>=300). Add read dates and kill rules to solo, pub, sfx and signals or remove them from the Record page.

**Open questions:**
- Final read date for NBA: the repo says only 'first Monday after the last scheduled game'. Which 2026-27 date is the owner using (I assumed mid-April 2027)?
- Should the lock test lead with variant B? A and B diverge by 27 points of ROI on NBA (n=46 vs n=28) and A contains backfill history.
- Is a dated amendment acceptable to re-register the V2 tier/flag/move-grade tests on a readable metric, or must the old registrations run to their dates even though they are structurally Underpowered?
- Is pm_ask coverage planned for CBB? There is no CBB ask tape, so CBB follower cost is unmeasured.
- Does the Sharps page word flags 'toward' or evidence tiers 'Clear' as supportive? Forward data (A toward -9.4% n=23, Clear 2-10 n=12) points the other way.
- The NBA-side registrations nba/docs/sharp-follow-prereg.md (Oct 22) and steam-chaser-prereg.md (Oct 30) and the nba-aplus, nba-sig5, nba-reb-a untested rules were not audited here; who owns their read dates?
- sharp_agree record last committed Dec 2 10:17 PM CT despite a :07/:37 cron; confirm it writes only when rows change and is not failing silently.

## alternatives

I tested six candidate approaches on forward-collected rows only: 1,643 frozen T-15 holder keyframes, Nov 11 6:00 PM CT to Dec 2 9:30 PM CT, plus the 401 graded SharpFlow-port (sf) plays. Wallet tiers come from data/pm_wallet_rank.json, generated Nov 10 before the first test game. Prices are Polymarket mid at the cut plus 1c as the ask. CLV is the Polymarket close (data/pm_closes.json) minus the entry mid. Intervals are 95%, clustered by game. No candidate shows a price edge. CLV vs the close is 0 within about 0.2 pt for follow-ranked, fade-dull and consensus. The ask spread alone costs 1 pt, so a candidate needs more than +1 pt CLV to profit. Every positive ROI is variance, and the largest are on 50 to 130 plays. The current sf record has the same property: 224-176, +3.4% at stored price, +1.4% at the ask [-8.0, +10.8], CLV -0.02 pt (n=267). The NBA ranked-follow signal is really 3 wallets. I recommend freezing one candidate (dull-fade) and one control (ranked consensus). Neither can be read on ROI this season. Both are CLV-first with kill rules. Scripts are in /private/tmp/claude-501/s/340578429796/scratchpad/v3/code/ (build.py, sides.py, cands.py, sfplays.py, trade.py, final.py). Raw output is in out_cands.txt in the parent folder.

**Sound, keep:**
- Forward-only discipline holds. The ledger tags src=forward vs backfill. The T-15 holder keyframes are written at the cut (frozen, with ledger_run_at), and my rank tiers predate every test game, so there is no look-ahead in this walk-forward.
- The T-15 lock itself is not a leak: ranked wallets' average entry is within 0.5 pt of the T-15 mid (NBA -0.10 pt, NFL -0.20 pt), and the market sides at mid are near 0 ROI (NBA +2.1% [-0.9,+5.1] n=972, CBB +0.5% n=5,210). The market is calibrated.
- The pre-registered Sharp Agree test (pm_agree) is the right design for the 'combine with model' question: rows frozen at first sight, tiers rebuilt point in time, CLV primary, verdict 'underpowered' stated honestly.
- docs/sharps-strict-rules-2026-11-30.md correctly refuses to tighten live rules. Its standard-error and permutation approach, and its 19-rule correction, match my findings that no rule clears p under 0.003.
- CLV (rank file rho 0.95 across 398 wallet pairs) is the metric to read; my CLV standard error is about 0.1 pt on n of 100 or more, versus 5 to 10 pt for ROI.

### [critical] No candidate formula has a price edge: CLV vs the close is about 0 for follow-ranked, fade-dull and consensus

Evidence: Candidates run on headline sports (NBA+NFL+CBB) at the ask. Source: code/final.py and code/cands.py, output in out_cands.txt. (a) Follow proven/probable wallets, none ranked against: n=796, ROI -1.2% [-8.4,+6.0], CLV -0.03 pt (95% CI -0.12 to +0.07, n=609). NBA alone n=130, +0.3%, CLV -0.05 pt (se 0.11). (b) Fade dull money: n=286, -1.0% [-14.7,+12.7], CLV +0.00 pt (CI -0.12 to +0.12). (c) At least 2 distinct ranked wallets, none against, no dull for: n=130, +7.8% [-9.0,+24.6], CLV -0.14 pt (CI -0.32 to +0.03, n=115). The all-sides baseline ROI at ask is NBA -0.1%, NFL -3.1%, CFB -2.4%, CBB -1.7% [-3.0,-0.5] (n=5,210), and about 0 at mid.

Impact: Sharp Money V3 cannot be sold or sized on following wallets at T-15. The ROI figures are flat 1u noise on small n. A rule needs CLV above about +1 pt vs the close to beat the ask. Every tested rule sits within 0.2 pt of zero, which rules out an edge of that size.

Fix: Make CLV vs the close the primary metric on every V3 line and on the Record page. Keep sharp money context-only (CLAUDE.md). Do not add a size or a 'proven' style label to any rule until its CLV 95% lower bound is above +1 pt at n_clv of 150 or more. Add a CLV column with an interval next to every ROI on the Record and Track pages.

### [high] The NBA 'ranked wallets' signal is 3 wallets, not independent consensus

Evidence: code/final.py. NBA rule (a) has 130 qualifying sides built from 11 distinct proven/probable wallets. One wallet (0x5268527977f7...) is on 108 of the 130 sides, 0x84cf... on 83, 0x6d3c... on 57. Dropping the top wallet leaves n=22, 10-12, ROI -11.4% [-53.1,+30.4]. The rank file has only 7 proven and 43 probable wallets in total (data/pm_wallet_rank.json counts).

Impact: 'Agree' and 'consensus' counts overstate independence. A plays-per-day figure or a hot streak for one or two accounts can look like a sharp signal. SharpFlow-style multi-wallet rungs inherit this. The effective sample is wallets times days, not sides.

Fix: Report distinct wallets and a top-wallet share beside every wallet-based record. Cap any wallet at 25% of counted plays, or cluster standard errors by wallet. Require at least 2 independent wallets that did not trade together (different first-trade times, not hedged against each other). Needs a historical backfill.

### [high] A ranked-wallet veto on SF plays would have removed winners; agreement does not rank them

Evidence: code/sfplays.py. 400 of 401 graded sf plays joined to the holder keyframes. Headline sports, sf plays by ranked-wallet state at the cut, ROI at ask: ranked FOR and none against 20-25, -17.2% [-45.2,+10.7] (n=45). Ranked AGAINST and none for 38-19, +26.7% [+1.4,+51.9] (n=57). Ranked both sides 97-62, +9.7% (n=159). No ranked either side 23-26, -12.5% (n=49). This is a post-hoc slice among 7, so it is in-sample and exploratory. The live pre-registered check, pm_agree/sharp_agree_record.json (generated Dec 2 4:17 PM CT), reads NBA agree +4.6% (n=57 rows) vs none -8.5% (n=218). The boost contrast is +0.6 pt CI [-3.4,+5.2], verdict 'underpowered'. NFL read share is 30.5% and the cells hold 2 to 7 CLV rows.

Impact: The idea of combining ranked agreement with the model as a veto has no support. n=57 flagged for close monitoring, in-sample. Building the veto would have cost +26.7% on those plays, though that is probably noise.

Fix: Do not ship a veto. Leave the pre-registered Sharp Agree test (docs/sharp-agree-prereg.md) running as the only check of (e). Revisit at n of 300 or more per cell, or when its CI half-width is under 3 pts.

### [high] Current SF play record has no CLV behind it; the NBA figure has deteriorated since the Nov 30 doc

Evidence: code/sfplays.py on pm_record/cards result rows (play=sf, variant=all, graded, n=401), against docs/sharps-strict-rules-2026-11-30.md. NBA 67-55, -1.2% at stored price (n=122, CI at ask [-20.9,+14.8], CLV -0.10 pt se 0.09, n=113); the Nov 30 doc had NBA 57-45, +0.9% on n=102. NFL 36-18, +20.5% (n=54, CLV +0.19 pt se 0.11). CBB 75-59, +10.1% (n=134, CLV -0.05 pt se 0.15, n=100). CFB 46-44, -10.7% (n=90, no CLV source). All four: 224-176, +3.4% at stored price, +1.4% at ask [-8.0,+10.8], CLV -0.02 pt se 0.07 (n=267). Win rate is 56.0%.

Impact: The +10% CBB and +20% NFL figures are positive on 54 to 134 plays with CLV at 0, the profile of luck. Any record that improves needs its n quoted. CBB +10.1% (n=134) and NFL +20.5% (n=54) are flagged for close monitoring. Judging V3 against this baseline needs about 1,700 to 4,700 plays for a 5% or 3% edge.

Fix: Show the ROI at the ask beside the stored-price ROI, with its interval and CLV. Label CBB and NFL records 'n=134 / n=54, CLV 0'.

### [medium] Trade-time following gives up nothing; entry timing is not the leak

Evidence: code/trade.py joins forward ledger positions (src=forward, unhedged, settled) to the T-15 mid: 79,465 positions. Ranked p>=0.8 wallets, wallet average price vs T-15 mid (positive = wallet bought cheaper): NBA -0.10 pt, NFL -0.20, CBB +0.44, CFB -0.40. ROI at the wallet's own price vs at the T-15 ask: NBA +3.1% vs +1.0% (n=3,905, only 17 wallets); NFL -1.1% vs -2.9% (n=1,273); CBB +2.2% vs -1.1% (n=3,898, 10 wallets); CFB -0.2% vs -1.1%. By lead time: under 3h +1.3%/-0.6%, 3 to 12h +2.6%/-0.1%, 12 to 48h +1.9%/-0.3%, over 48h -3.8%/-4.4%.

Impact: This confirms the Nov 18 audit forward. The gap is mostly the 1c ask, and the ROI standard errors (1.6 to 4.2 pts) clustered by game overstate precision because there are only 10 to 20 wallets. Only the rule 'wallet price' is unattainable. Nothing supports building a faster follow engine.

Fix: Drop the trade-time candidate. Keep the T-15 lock. Report positions by distinct wallets.

### [medium] Polymarket close data is thin: our own holder log has one price tick per market, and CFB has no CLV source (did NOT survive verification)

Evidence: The holder logs (pm_holders/<sport>/log/, 166k files read by code/build.py) hold exactly one 'p' tick per market, at the cut, so close equals entry. The only close source is data/pm_closes.json (Pendulum Flow archive, 1,219 games: 707 CBB, 348 NBA, 164 NFL, none CFB). My CLV coverage by game: NBA/NFL/CBB yes, CFB 0 of 1,562 sides. A spread-close join that ignored outcome-order flips produced 114 false moves over 15 pt until the line sign was handled.

Impact: CLV, the one metric readable this season (docs/sharps-audit-2026-11-18.md section 5), has no coverage for CFB and depends on an external archive that lags a day or more. Any CLV code that matches spread or total lines can silently mismatch.

Fix: Record a Polymarket price tick every 5 minutes for the last 30 minutes before start for every keyframed market, and store the last tick as 'close'. In close joins, test outcome order and negate the spread line when order flips; check that the mean absolute move is under 1 pt. Needs a historical backfill.

### [medium] Wallet rank file is stale and there are two tier systems (did NOT survive verification)

Evidence: data/pm_wallet_rank.json on origin/pm-holders and origin/sharps-position-history: generated 2026-11-10 19:02 UTC (1:02 PM CT); last commit touching it 2026-11-10; the target is NBA CLV. Tiers: 185 dull, 60 watching, 43 probable, 7 proven. It has no CBB wallets (CBB 'ranked' sides inherit NBA/NFL/CFB wallets). scripts/build_pm_ledger.py, rank_pm_wallets.py and .github/workflows/update-pm-wallets.yml reference it. docs/sharp-agree-prereg.md uses a different tier (scripts/pm_clv_tiers.py, MIN_N 30, p>=0.95).

Impact: Wallets that started after Nov 10 are never ranked. A candidate that says 'ranked' means a different set depending on the file. My walk-forward is valid (rank fixed before the first test game, Nov 11 6:00 PM CT), but a live V3 would drift out of date.

Fix: Choose one tier source (point-in-time pm_clv_tiers). Recompute daily from games that started before the day, with the date stored on every flag. Refresh the rank file or delete it. Add a CBB rank or exclude CBB wallets from consensus rules. Needs a historical backfill.

### [medium] Dull-fade with none ranked against is the only positive point estimate, and it is thin and multiply tested

Evidence: code/cands.py (b2). Headline sports n=65, 35-30, ROI +21.1% [-9.6,+51.8], CLV +0.16 pt se 0.13 (n=56). Nov 18 or later only (clean): n=52, 30-22, +31.9% [-3.2,+67.0], CLV +0.12 pt se 0.16 (n=44). Nov 11 to 17 (audited window): n=18, 8-10, -17.9%. By sport: NBA n=29 +30.2%, CBB n=32 +14.9%, NFL n=4, CFB n=18 +29.3%. The looser version (b: dull on opposite side, none on mine) is n=286, -1.0%. About 6 rule variants were tested, so a nominal t of 2.0 is not significant after correction. The audit's Nov 11-17 +9.3% fade-dull result (docs/sharps-audit-2026-11-18.md section 4) did not reproduce: -6.8% (n=101) in that window by this code.

Impact: The mechanism (negative-CLV wallets are measurably wrong at the close) is the only one in the data that does not depend on picking winners. Flagged for close monitoring with n=52 clean, n=65 total. It cannot be read on ROI this season: 3.1 qualifying sides per day means about 2,500 sides for +5% at t=2.

Fix: Freeze it as a prereg with CLV as primary (see recommendations in the openQuestions) and do not show it as a play. Define 'dull' point-in-time, not from the Nov 10 file.

**Open questions:**
- RECOMMENDED FREEZE 1, 'V3-DF dull-fade'. Universe: NBA, NFL and CBB; moneyline plus the spread and total nearest 50% per game (CFB excluded, no CLV source). Lock: the T-15 frozen holders keyframe (cut); price is Polymarket mid at the cut plus 1c; flat 1u; one bet per market. A side S qualifies when at least 1 wallet tiered dull holds $100 or more on the other side, no dull wallet holds S, and no watching-or-better wallet (p of 0.6 or more) holds the other side. Tiers are recomputed point in time from games that started before the lock day (MIN_N 30, dull p of 0.05 or less). Primary metric: CLV vs the Polymarket close (mid). Secondary: ROI at the ask, clustered by game. Evidence so far, all in-sample: n=65, +21.1%, CLV +0.16 pt (n=56). Rate about 3.1 sides per day, so about 100 CLV rows in 40 days. Kill rule: at 100 CLV rows, if the CLV 95% upper bound is below +0.5 pt, retire it. At 300 bets, if ROI at ask is below 0, retire it. ROI is only read at 1,000 or more bets, which this season cannot reach (about 320 days); do not promote on ROI.
- RECOMMENDED FREEZE 2, 'V3-RC ranked consensus' (a control, not a hope). At least 2 distinct watching-or-better wallets hold S, none ranked against, no dull wallet holds S, no single wallet in more than 25% of the trailing 14-day qualifying sides, same universe, lock and pricing. In-sample so far: n=130, +7.8% [-9.0,+24.6], CLV -0.14 pt [-0.32,+0.03]. Rate 6.1 per day. Kill rule: at 150 CLV rows, if the CLV upper bound is below +0.3 pt, retire the 'follow ranked wallets' idea for good. A clean null is the deliverable, and it should be reached in about 25 days.
- Decision for the owner: SharpFlow's published unit wins use a different ladder and a different universe (docs/sharpflow-teardown.md). Do you want V3 to stay measurement-only until a candidate has a CLV lower bound above +1 pt, rather than trying to copy their ladder?
- Is a sub-agent worth it? Two items need hands: (1) a 5-minute Polymarket price recorder for the last 30 minutes of each game (finding 6), and (2) point-in-time daily CLV tiers (finding 7). Neither needs more analysis, only engineering.
- The ask spread assumption is mid plus 1c. Real ask depth on Polymarket was not measured here; docs/pm-depth-nfl.md covers NFL only. Following at size on thin college markets would cost more than the 1c used here, so the CBB figures are optimistic.

## bugs

The Sharp Money code is generally careful: Central time is used for the nightly cap, month files and user-visible times, constants carry dated Central epochs (all five I converted are correct), and tests are extensive and green (JS 10 files, 0 failures; Python 572 tests, OK). The real defects are in the plumbing around the record rather than in the formula math. The largest is that the append-only ledger snapshot silently failed for 27 days (Nov 4 to Nov 30) and the root cause is only half fixed: publish_sharp_data.py still overwrites v2_watch.json and v2_passed.json wholesale, so rows written by the NBA lock job are erased. Separately, the prop ledger and state loaders turn a failed git read into an empty ledger. A few smaller null-as-0 and push/tz issues exist. None of these is why the formula lacks an edge (see the other audit dimensions); they are integrity risks to the record.

**Sound, keep:**
- All JS tests pass: 10 files under sharp-money/sharps-v2/tests (card 84, core 91, following 43, movegrade 78, novig 80, pmask 24, record-delayed 45, record 259, share 206, sharps 157; 0 failures, 12 skips). Python tests for side cards, sf_rungs, sf_tiers, sharps_v2, publish, pm_ledger, clv tiers, snapshot, rank, grade_sharp_tape, pm_holders, sharp_agree: 572 tests OK.
- Dated rule constants are correct Central epochs: REGISTERED_AT 2026-11-19 00:00, REGISTERED_T 2026-11-16 00:00, FLAT_FROM 2026-11-18 08:31:01, CBB_FROM 2026-11-20 16:47:34, NBA_T15_SINCE 2026-12-01 07:20, NBA_CAP_SINCE 2026-11-04 06:30:08, NBA_FAIR_SINCE 2026-11-03 18:00 (all verified with zoneinfo).
- Point-in-time discipline: pm_clv_tiers.fit() only reads games that started before asof, trust_state only reads bets settled before the cut, first_seen is stored as epoch and compared to the cut, and tier plays are written only for cards cut after REGISTERED_AT. I found no look-ahead in these paths.
- The nightly cap and page times use America/Chicago consistently (gates.js nightOf, sv2-core Intl formatters, plays_v2.month_of).
- Fail-safe design on the V2 ledger (track-v2-plays loadLedger throws, lock-log re-assert, tombstones in absorb_plays) and the append-only guards in snapshot_sharp_ledgers; check-sharp-freshness.yml now alerts if the snapshot goes stale (it was added after the 27-day failure).
- Freshness today: cards_record.json generated 2026-12-03 4:00 PM CT, sharp-data and pm-holders-data pushed within the hour, sharp-history updated Dec 3.
- Money-flow and context rules: gates.js states nothing in it reads sharp-account money; data fetch paths raise PMDataError rather than reading a failed call as 'no trades'.

### [high] Append-only ledger snapshot failed 27 straight days; no sharp-history copy of any ledger between Nov 12 and Dec 2

Evidence: gh run list --workflow=snapshot-sharp-ledgers.yml: failure every day 2026-11-04 to 2026-11-30, success only 2026-12-02 and 12-03. gh run view 46528983524 --log-failed: 'v2_plays.json: 135 plays changed their first-sight record ... v2_watch.json: 1056 ... v2_passed.json: 820'. The same 135/1056/820 counts appear in the Nov 8, Nov 13 and Nov 19 runs. git log origin/sharp-history -- v2_plays.json (and prop_plays, picks_ledger, ev_alert_history, prop_close_tape): commits 2026-12-03, 2026-12-02, then 2026-11-12. scripts/snapshot_sharp_ledgers.py check() is all-or-nothing: one ledger tripping the guard (exit 2) blocks every ledger. first_moved() docstring says the block began 2026-11-19, but the logs show it began Nov 4/8.

Impact: sharp-data is force-pushed as one commit, so for 20 days the only copy of prop_plays, picks_ledger, +EV history, the close tape and the V2 play/watch/pass ledgers had no append-only backup. Any bad publish in that window was unrecoverable. The freshness watcher (check-sharp-freshness.yml) only exists because of this and was added after the fact.

Fix: Make the guard per-ledger (write the ledgers that pass, refuse only the failing one) so one rejection cannot freeze the other four. Keep the freshness alert. Correct the docstring's date. Confirm the Dec 2 first_moved fix did not mask a real first-sight rewrite by diffing the 135 ids against the pre-shop values.

### [high] publish_sharp_data.py overwrites v2_watch.json and v2_passed.json from the run's copy; rows written by the NBA lock job are erased (race)

Evidence: scripts/publish_sharp_data.py prepare_dest(): absorb_plays() merges tip rows only for v2_plays.json; for v2_watch/v2_passed it does shutil.copy2(src, dest) unconditionally. nba/scripts/lock_v2_plays.py also writes all three LEDGERS to sharp-data between polls. Repro (scratchpad/codebug/r2.py): tip dest v2_plays has row LOCKED_BY_NBA_JOB and dest v2_watch has row W_TIP; run src has neither; after prepare_dest -> plays: ['A','LOCKED_BY_NBA_JOB'] but watch: [] (W_TIP lost).

Impact: Watch and Passed first-sight rows (the 'what we declined' evidence used to judge the gates) can silently vanish when the 15-minute job's input predates a lock push. It also makes snapshot_sharp_ledgers.py see 'ids missing' and refuse the whole snapshot, a likely contributor to finding 1. The Watch/Passed records can drift from the truth without any error.

Fix: Run the same id-union/absorb merge (first-sight and settled fields from tip, tombstones respected) for v2_watch.json and v2_passed.json, not just v2_plays.json, in both publish_sharp_data.py and lock_v2_plays._publish. Add a unit test mirroring the repro. Needs a historical backfill.

### [high] Failed git read of the prop ledger or state becomes an empty file, and the loaders swallow the parse error and start fresh

Evidence: .github/workflows/update-sharp-money.yml 'Load previous state': 'git show FETCH_HEAD:prop_plays.json > sharp-out/prop_plays.json || true' (same for state.json, novig_props.json). Repro: 'git show HEAD:missing.json > out.json || true' leaves a 0-byte out.json. scripts/track-prop-plays.mjs:197 loadLedger() has 'catch { return { plays: {} } }' (node repro returned {"plays":{}}), and scripts/fetch-sharp-money.mjs:183 loadState() does the same ({games:{},alerts:[],cursors:{}}). By contrast track-v2-plays.mjs loadLedger throws and the workflow comment says the tape and V2 ledger 'must load'.

Impact: One transient git failure (or a truncated blob) makes the poll rebuild prop_plays.json and state.json (which holds the bet-signal picks ledger) from nothing, then publish and force-push them over the history. The nightly snapshot guard can refuse the copy, but the live record is already overwritten. The V2 ledger has the safeguard, the prop ledger and picks ledger do not.

Fix: Treat prop_plays.json, state.json and novig_props.json like the tape: if the tree lists the file, a failed show must fail the job, and delete (not truncate) the file when the read fails. Make loadLedger/loadState throw on a file that exists but does not parse, as track-v2-plays does.

### [medium] SOLO-Q 'dust' rung fires for wallets whose usual-stake ratio is unknown (null treated as 0)

Evidence: scripts/sf_rungs.py core(): for_max = max((r['ratio'] or 0) for r in fo); dust = for_max is not None and for_max < SOLO_Q_DUST (0.75). Repro (scratchpad/codebug/r1.py): one FOR wallet with ratio=None, n=3, no AG, implied 0.55 returns rung 'SOLO-Q', units 1.0, reason 'solo_q_dust'; the same wallet with ratio=0.9 returns no rung. ag_max has the same 'or 0' (it cannot fire STEAM-S because 0 < 1.0, so only SOLO-Q is affected). CLAUDE.md: never treat an unstored value as 0.

Impact: A play resting on a wallet with no usual-stake history is staked as 'small bet, dust' SOLO-Q 1u in the sf ladder and everything derived from it (pub, solo, shadow rows, tier facts). The shown size is flat 1u so the page does not change, but the sf shadow records and the rung attribution are polluted by an unknown-as-zero. I did not measure how many frozen cards hit this (ratio null frequency was not counted).

Fix: Compute for_max over rows with a non-null ratio only and return None when none exist, so dust requires a stored ratio. Re-derive sf/pub/solo rows for frozen cards from stored fields (the grader already derives them), then publish old vs new rung counts. Needs a historical backfill.

**Open questions:**
- How often is a FOR wallet's usual-stake ratio null on frozen cards? The SOLO-Q dust bug (finding 4) was reproduced on a synthetic row; I did not count real cards.
- Does the pm-ledger vs snapshot concurrency group (sharp-history, cancel-in-progress false) ever drop a queued snapshot? GitHub keeps one pending run per group and replaces older pending runs; the recent snapshot runs took 28 to 36 minutes, so they are waiting behind pm-ledger. I saw no cancelled snapshot runs in the last 30, but the exposure exists.
- Do the 135/1056/820 'first-sight changed' plays from Nov 8 to Nov 30 differ only by the price.shop label that first_moved() now ignores, or did something else change? I did not diff the stored values.
- Is polymarket closedTime always at or after the true resolution time? settled_at uses it for trust_state, tier cutoffs and the 'strictly before asof' book; if it can precede the result there is a look-ahead path I could not verify from the code alone.
- Are the saved sharp-money state.json picks (60 day prune) the only copy of the bet-signal pick history? If so finding 3 also threatens that record.

## Completeness critic

Biggest gap vs SharpFlow: Selection and presentation, not price or data. On the same NBA window (Nov 12 to Dec 1) our shown units are +7.50u on 156u staked (+4.8%) against their +7.41u on 174.5u (+4.2%), so the staked results are alike. The ROI gap on flat 1u is +1.0% for us vs +17.4% for them, and on the 28 plays both made on the same game, market and side the results are identical (21-7 each). Their edge in that window comes from which plays they include and how they size them, with rungs they added after the fact (V13-ML, LIST-SPREAD, LIST-TOTAL, BOARD since Nov 19), a headline that depends on the chosen start date, and cancelled picks dropped. Over their full NBA record the flat ROI is +0.9% with a CI of -8.2% to +10.1% (n=452), which is about zero. Our own plays that they did not make went 39-37 for -7.62u. The audit finds no price edge anywhere (CLV is about 0 at the ask), so the difference is a mix of window luck and post-hoc inclusion rules, not something our formula missed. Caveat: the mechanism behind their recent selection has not been replayed on our data (follow-up 3), and these figures come from single-dimension scripts, not a shared snapshot.

Missing:
- Reconciliation of headline numbers: the dimensions quote different n, ROI and headline figures for the same record (n=382, 383, 384, 401; sf all +3.3%, +3.4%, +3.5%, +3.6%; NBA+NFL+CBB +7.4%, +7.9%, +8.0%). Different read times and filters likely explain it, but nobody pinned one frozen snapshot (commit hash plus filter) that all audit numbers share. Until that exists, no figure can be cited as the baseline.
- Props are almost uncovered. Sharp plays on NBA props (nbaPropCands, PR 186), the NFL prop unders lead, and Props pages were not audited for sharp-money logic. The audit was game-level (ML, spread, total) only.
- Wallet-level conflict is unresolved. The wallets dimension finds CLV-sharp wallets at +0.69 pts [0.44, 1.00] forward, while market and alternatives find CLV about 0 or negative at the ask and follow-ranked about 0. Nobody ran one test that reconciles the two (wallet CLV on own entries vs CLV of our shown plays vs follower fill at the ask) on the same positions.
- No replay of SharpFlow's current rule set (V13-ML, LIST-SPREAD, LIST-TOTAL, BOARD, retired rungs) on our wallet universe. The rules dimension says our port is stale and the sharpflow dimension says their recent surge comes from new rungs, but no one ported the new rungs, ran them on our data, and checked whether they produce their selection. So the claim that the gap is selection is measured, but the mechanism behind that selection is not.
- No independent view of SharpFlow's wallet universe or timing. Their pick rows have no timestamps, cancelled picks are dropped, and we cannot tell whether their rungs were fit after the fact. Nobody estimated how much of their +17.4% flat NBA window ROI is expected from post-hoc rung additions (a dated before/after split of the rung list against the rung add dates would help).
- Execution realism beyond the Polymarket ask is untested: depth and slippage at suggested 1u sizes (depth measured only for NFL moneyline in September), US sportsbook replication, Polymarket fee and resolution risk, and card latency (card goes live after the T-15 cut). Only 28 of 383 plays have a stored ask.
- Files and surfaces not read or only skimmed: nba/docs/sharp-follow-prereg.md, nba/docs/steam-chaser-prereg.md, docs/sharps-v2-*.md and sharp-money-v2-guide.md coverage is unconfirmed, origin/sharps-position-history and origin/pm-holders are not cited by any dimension, and docs/sharpflow-teardown.md was skimmed by headings only. The ' 2' duplicate files were flagged as byte-different in ingest and stats but no one produced a list of which differ and which are wired to workflows or served.
- UI was not rendered on mobile, no accessibility pass, and branch freshness was not verified because no fetch was allowed (refs may lag by hours; data read on Dec 3 to 4).
- Two dimension findings were marked as not surviving verification (multiple-comparison burden, size ladder reversal) and the stats dimension's claim that the ladder verdict reversed conflicts with the rules dimension's claim that the ladder is irrelevant. The disagreement was not adjudicated.
- CFB and CBB have no CLV source or wallet skill measure, so half of the sports scope is untestable. There is no plan to pull CFB closes. CBB is excluded from CLV grading by a stale constant, and no one tested whether that fix changes any CBB verdict.
- No time-series stability view. We have no rolling forward ROI/CLV curve by week, so we cannot tell whether the +3.5% to +7.9% record is trending toward zero. Several records (sf all +13.42u, up from -9.05u at the Nov 18 audit) have moved sharply, and none show a drift or regime analysis.
- Pre-existing unrecoverable data gaps (20-day sharp-history hole, 27-day ledger snapshot failure, no ask on historical plays, exited positions invisible) are listed per dimension but not combined into a list of what V3 can never be validated on, so V3 may over-claim backtest coverage.

Follow-ups:
- 1. Freeze one audit snapshot and recompute the headline on it. Pin pm-holders-data commit cf2a6db4c2b3 (or newer), define the filter (sf, variant all, counted, graded), and report n, flat ROI at stored price, at ask (+0.5c plus fee), and game-clustered CI, split into forward-only vs backfill. Everything else in V3 is judged against this number. Expect roughly +0.3% to +3.5% with a CI containing zero.
- 2. Resolve the CLV contradiction with one paired test on the same forward positions. For each forward NBA/NFL position held by CLV-sharp tier wallets, compute (a) wallet entry CLV, (b) CLV of our shown play at cut mid, (c) CLV at the ask a follower pays, clustered by wallet and game. If (a) is +0.69 but (c) is about 0 or negative, the V3 formula is an entry-timing or latency problem, not a selection problem. Decide whether V3 is a CLV-first context signal or not a bet signal at all.
- 3. Replay SharpFlow's current rung set (V13-ML, LIST-SPREAD, LIST-TOTAL, BOARD, with retired rungs removed) on our ledger, using only rules whose add dates precede each play's cut. Compare against their actual picks for the 28 overlapping plays and the 76 ours-only plays. This checks whether their post-Nov 19 surge is a fit to outcomes and whether any rung is worth carrying into V3 under our forward-only discipline.
- 4. Register V3 prospectively before reading anything. Pre-commit composition (sports, markets, wallet tiers by lock-time-only rank), flat 1u at ask, CLV-first pass rule at the ask, game-clustered intervals, and a kill rule that is actually implementable. Include one frozen candidate (dull-fade) and one control (ranked consensus) as the alternatives dimension suggests. Compute the power calculation up front: a minimum detectable edge of about 16 pts at n=292 means ROI cannot be read this season, so the pass test must be CLV.
- 5. Fix the integrity plumbing and rebuild history before V3 uses it: ledger snapshot and publish_sharp_data.py overwrite race, thin-read-to-empty-ledger loaders, Gamma gameStartTime sanity check (62 events, 1,866 rows), CBB CLV grading with stored closes, void/push handling, and per-game dedupe of wallet x condition rows. These change historical rows, so per CLAUDE.md the records and the PR description must carry old and new numbers. Then audit props and the stale ' 2' duplicates (byte-diff list, delete or wire) in the same pass.

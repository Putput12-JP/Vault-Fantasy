# Sharp Money audit and V3 plan, 2026-12-04

Scope: top to bottom, read only. Twelve audit dimensions (ingest, grading, look-ahead, wallet skill, play rules, SharpFlow claim check,
executability and price, statistical recount, UI claims, forward-test registry, candidate V3 formulas, code bugs), each finding re-checked by two
skeptics told to refute it. Nothing live was changed, so no record or historical row moved. Full findings: `docs/sharps-audit-2026-12-04-findings.md`.
Data: `origin/pm-holders-data`, `origin/sharp-history`, SharpFlow's public file `sharp-flow-pnl.json` (generated 2026-12-03 1:30 PM CT).
Everything below is in sample unless it says forward, and every record that improves is flagged with its n.

## 1. The short answer

**We are not missing a formula. SharpFlow's big unit wins are selection, sizing and window, not a price edge, and nothing in either system shows an edge a
player can execute today.** Fixing our formula to match their number would mean copying their post-hoc inclusion rules, which is the thing that makes their number look big.
What we can do is make ours the one record that is verifiable, and test the few ideas that have a real chance.

| Check | Result |
|---|---|
| SharpFlow NBA, whole record, flat 1u (n=452) | +0.9%, 95% CI -8.2% to +10.1%. Staked: 251-201, -7.31u on 887.9u (-0.8%) |
| SharpFlow NBA, since 2026-06-01 / since 2026-10-20 | +26.14u (n=222) / +27.35u (n=198). The headline depends on the start date |
| Same NBA window, Nov 12 to Dec 1, staked units | Ours +7.50u on 156u (+4.8%, n=113). Theirs +7.41u on 174.5u (+4.2%, n=73) |
| Same window, flat 1u | Ours +1.0%. Theirs +17.4%. Selection and sizing, not price |
| 28 plays both made, same game, market and side | Both 21-7. Prices 59.6c vs 60.5c. Identical |
| Our 76 plays they did not make | 39-37, -7.62u |
| Their surge | Rungs added after the fact: V13-ML from Nov 19, LIST-SPREAD Nov 21, LIST-TOTAL Nov 23, BOARD Dec 1. Our teardown (Nov 11) predates all of them |
| Their record forward-proven? | No. Rows carry a date, no timestamp. Cancelled picks are dropped (NBA cancelled: 71-46, +44.4u, n=117) |
| Their CLV, NBA (n=557) | +0.09 pts. No price edge |

## 2. Our own record, on one frozen read

Graded `sf` plays, variant `all`, flat 1u at the stored Polymarket price, Nov 12 to Dec 2. Counts differ by 1 or 2 plays between dimensions (read at different
times); no dimension disagreed by more than 0.1 point of ROI.

| Slice | Record | ROI at stored price | n |
|---|---|---|---|
| All four sports | 214-167-1 | +3.5% | 382 |
| NBA + NFL + CBB (headline) | 168-123-1 | +7.9% (game-clustered CI -4 to +19) | 292 |
| NBA | 63-50 | +1.0% (CI -18 to +20) | 113 |
| NFL | 36-18 | +20.5% (CI -9 to +46) | 54 |
| CBB | 69-55-1 | +8.8% (CI -8 to +25) | 125 |
| CFB | 46-44 | -10.7% (CI -29 to +8) | 90 |
| Plays cut on or after the Nov 20 4:47 PM CT rule, frozen composition | 105-80-1 | +7.4%, t 1.0 | 186 |

Flag for close monitoring: NFL +20.5% (n=54), CBB +8.8% (n=125) and the post-Nov 20 headline +7.4% (n=186) improve on the all-sports number. None reaches t 2.
The smallest edge this sample can detect at 80% power is about 16 points at n=292 and 25 points per sport.

### What the record is worth after costs

Plumbing is correct: every stored `flat` equals (1-p)/p, -1 or 0 from the stored price and result (0 mismatches in 3,757 rows), and grading matched ESPN and nflverse on all
3,761 joinable rows (0 wrong results).
But the record is graded at a displayed mid with no spread and no fee, and a follower pays the ask plus Polymarket's sports taker fee (0.05 x p x (1-p)).

| | Stored price | Ask (+0.5c) plus fee |
|---|---|---|
| All four sports | +3.6% (n=383) | +0.3% (SE 4.7) |
| NBA + NFL + CBB | +8.0% (n=293) | +4.6% (SE 5.4) |
| NBA | +1.0% | -2.1% |
| CFB | -10.7% | -13.4% |

Only 28 of 383 plays have a stored ask, and it cannot be rebuilt from stored data. CLV against the Polymarket close, mid entry: NBA -0.10 pts (n=113), NFL +0.19 (n=54),
CBB -0.04 (n=101). Pinnacle CLV on the 175 priced headline plays is -0.02 pts, and NFL is -0.45 pts (t -2.8) while NFL ROI is +20.5%. **There is no price edge behind the ROI.**

## 3. Findings that change what we do (critical and high, all survived verification)

**Selection and hindsight**
1. **The wallet universe is seeded from today's leaderboards.** 77% of 3,862 wallets were first seen Nov 11 to 12. All backfill rows are survivors. Same wallets, backfill vs forward ROI:
   NBA +2.38% (n=346,320) vs -3.30% (n=59,103); NFL +4.19% vs +0.12%; CFB +1.17% vs -1.59%; CBB -0.23% vs about -0.5%. Forward window is 23 days. (A verifier corrected the CBB forward figure: the
   +0.62% in the first read included 186 push rows with $1.63M of stake and +$62k profit, which looks like a data problem of its own.)
2. **"Proven", "hot" and "trusted" carry no forward signal**, and they drive 52% of plays. The Nov 18 audit's own section 4 leads used the current rank file on the games it then tested (look-ahead);
   the forward shadows contradict them.
3. **The headline composition (drop CFB, keep CBB) was chosen after seeing a 13-3 window.** The `all` variant (hindsight wallet books) is the headline and 59% of its plays have no forward counterpart.
4. **Our rule port is a Nov 11 to 12 snapshot of SharpFlow's ladder**, which they have since retired or replaced, and the staking formula was tuned on their outcomes before our first play.
5. Evidence tiers rank in the opposite order of the forward results (Clear is 2-10, n=12) yet still carry a pill and a 1u size.
6. A churn exclusion skips wallets with non-positive PnL, so a 588,000-trade market maker leads the most plays. Hedger and churn exclusion is not applied to CLV tier counts, V2 facts or the rank file.

**Price and execution**
7. No ask, spread or fee anywhere in the money numbers (section 2). Historical asks cannot be backfilled.
8. The card price is about 4.6 minutes stale at the cut, and the card goes live later, so the graded price is not one a user can take.
9. CBB closes exist for 1,098 of 1,237 graded rows but the grader still refuses to use them (stale constant). CFB closes are never pulled.
10. Pinnacle "close" is mostly the price at the cut, about 21 minutes before start. Spread and total CLV against it is almost unreadable.

**Wallets**
11. One wallet-level measure holds out of sample: CLV against the T-15 close, forward only. NBA CLV-sharp wallets +0.69 pts, CI [0.44, 1.00] (2,487 positions, 28 wallets); NFL +0.70 [0.41, 1.23]
    (716 positions, 18 wallets); split-half correlation 0.49 NBA, 0.55 NFL. **It is entry-price skill, not a copyable edge**: live tape following at the ask is -0.29 pts (NBA, n=903), +0.96 (NFL, n=88, below the 100 minimum).
12. The NBA "ranked wallets" signal is 3 wallets, not independent consensus. CFB and CBB have no wallet skill measure at all.

**Statistics and registry**
13. No candidate edge can be established at current n. ROI cannot be read this season; CLV can.
14. The five Sharps V2 registrations (tiers, size shadow, flags, move grade) cannot be read as written: the comparison groups are structurally empty (NBA 1 vs 60, NFL 1 vs 19). They end Underpowered by design.
15. Shadows `only`, `two`, `seas` were picked in sample and are forward-worse than the plain play: shown n=252 +6.8%; only n=138 +0.7%; two n=43 -6.5%; seas n=132 -2.2%. No kill rule exists.
16. The registered lock test is negative on ROI in 3 of 4 sports on variant A (NBA -4.2% n=46, CBB -9.9% n=43, CFB -21.4% n=18; NFL +5.4% n=10). Step 3 kill rule is mis-specified; dull-fade (NBA n=4,282 -1.05 pts, NFL n=712 -1.19 pts) is a clear kill.

**Plumbing**
17. The append-only ledger snapshot failed silently for 27 days (Nov 4 to Nov 30). `publish_sharp_data.py` still overwrites `v2_watch.json` and `v2_passed.json` wholesale, so rows written by the NBA lock job can be erased.
18. A failed git read of the prop ledger becomes an empty file, and the loaders swallow the parse error and start fresh.
19. Gamma `gameStartTime` is later than the real tip for 62 events (1,866 rows), so the T-15 cutoff can land after tip and in-play fills count as pre-game.
20. n is wallet x condition, inflated by laddered and correlated bets. Preseason and summer league games are in the ledger and the NBA CLV scorecard.

**UI against CLAUDE.md**
21. **The NBA Lines page counts sharp Polymarket accounts in an "N of M signals" WATCH/LEAN agree total. CLAUDE.md forbids this.** Highest priority fix.
22. Record page copy "inside the noise" is a hardcoded phrase, and "past record has not held up" sits above a table showing wallets at +13.4% forward. Legacy "Hot" and "Proven" wording and the old ladder code remain live outside the V2 tabs.
23. Side-cards.js counts non-counted cards; Sharps V2 does not, so two pages show different headline records. The `fwd` variant name reads as "forward in time" but means "forward wallet books".

## 4. What is sound, keep it

Game-level ingest (every November NBA and NFL game has ledger rows; 99.9% of CBB and CFB volume), freeze timing (median lag 266 to 283 s, 0 NBA/NFL/CFB reads over 300 s),
zero duplicate ledger keys across 868,303 rows, immutable forward vs backfill separation (`first_seen.json`), point-in-time frozen cards (0 of 13,299 NBA/NFL keyframe reads after the cut; tier re-derives for 195 of 195),
settlement accuracy, Central time handling, 91 V2 core tests and 572 Python tests green, and V2 copy that follows CLAUDE.md (flat 1u, "untested rule" label, no "proven" or "agree" words).
Our record is the verifiable one: every frozen card is graded and cancelled rows are kept.

## 5. Sharp Money V3 plan

V3 is a change of purpose before it is a change of formula: **Sharp Money stays context, and the page leads with what can be proven (CLV at the ask, forward only), not ROI.**

**Step 0, owner decisions (CLAUDE.md exceptions):**
- (a) Re-baseline the headline: forward wallet books only (`fwd`), all four sports shown, ROI at the ask plus fee beside the stored price, game-clustered interval and n on every number. Today's headline is a composition chosen after results.
- (b) Retire the labels "Proven", "Hot", "Trusted", and the Evidence-tier pill on plays. Keep the 1u only where the forward test supports showing it (currently nothing supports it beyond the Nov 18 decision).
- (c) Fix the NBA Lines agree-total violation.

**Step 1, plumbing, with history rebuilt (CLAUDE.md requires the historical fix):** ledger snapshot and the publish overwrite race; empty-on-failure loaders; Gamma start-time sanity check; game-level dedupe of wallet x condition rows;
CBB CLV grading with the stored closes and a CFB close source; store the ask and fee at every cut from now on. Old and new numbers go in the PR.

**Step 2, one frozen snapshot.** Pin a `pm-holders-data` commit and filter (`sf`, variant all, counted, graded). Every later number is judged against it.

**Step 3, two prospective tests, registered before anything is read, CLV first at the ask (ROI is unreadable this season):**
- Candidate: CLV-ranked wallets, entry at the ask at detection (not the T-15 cut), NBA and NFL moneyline, lock-time-only wallet tiers, with hedger and churn exclusion applied everywhere. This reconciles the wallet CLV (+0.69) with the follower result (-0.29): the question is latency and spread, not selection.
- Control: ranked consensus, requiring at least 3 independent wallets. Dull-fade is retired (kill rule already tripped). Pass: 95% game-clustered lower bound above +1 pt CLV at n >= 300. Kill: upper bound below 0 at n >= 300.

**Step 4, do not copy SharpFlow's new rungs.** If we want to know, replay V13-ML, LIST-SPREAD, LIST-TOTAL and BOARD on our ledger using only rules dated before each play's cut and register each as a shadow. Keep a standing same-game comparison as a diagnostic widget.

**Step 5, registry cleanup.** Retire or redesign the five V2 registrations; kill `only`, `two`, `seas`; register the Nov 30 strict-rule shadows (headline sports only, spread and total only) now; read the CFB lock test on Mon Dec 7 (n=18, will be Underpowered) and `nba-edge-rules` on or after Dec 10.

## 6. What I would tell a player today

Following Polymarket wallets, ours or SharpFlow's, has not shown a profit after the ask and fee on any sample we can read. The NBA record is about zero for both of us. The honest product is "where the money is and how it
moves", with a record that is forward only, priced where you could actually buy, and never a bet signal.

## 7. Limits of this audit

- Figures were read at slightly different times by different agents (n=382, 383, 384 and 401 appear). A single pinned snapshot is Step 2.
- Props (NBA prop candidates, NFL prop unders) were not audited for sharp logic. Mobile rendering and accessibility were not tested. Branch refs were not fetched during the audit, so they may lag by hours.
- SharpFlow's current rules were not replayed on our data (Step 4), so the claim that their gap is selection is measured but its mechanism is not.
- Stray " 2" duplicate files are tracked or untracked and some differ from the originals. They were not individually diffed. Delete or wire them in the cleanup pass.
- Two stats findings (multiple-comparison burden, size ladder reversal) did not survive verification and are marked as such in the appendix; the ladder is treated as irrelevant to the record.

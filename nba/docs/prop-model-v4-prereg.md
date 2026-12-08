# Prop model V4: pre-registration

Written 2026-12-08, before any V4 feature is built or scored. Supersedes the unshipped v3 plan
([v3-plan.md](v3-plan.md)); v3 stays a shadow candidate and is the second comparison arm.

## Goal

The most precise player projections for pts, reb, ast and 3pm, by adding player and team data we do not use today.
Precision is judged by held-out accuracy and by price (close log loss), never by in-sample fit.

## Sources

databallr is not used: its terms bar scraping, bulk download and commercial use, and its API is a keyed private
preview. Its raw feed is the NBA live-data feed; its metrics (DPM, RAPM, WOWY) are its own. We build our own features
from lawful sources chosen in Phase 1 (source inventory appended below before any runner exists). databallr values may
be read by hand as a sanity check only. Raw files stay in `nba/raw` (local); small summaries go to `nba/data`.

## Arms (same rows for all)

- **Incumbent:** live v2 + GP minutes + cap 3.0 and stretch (PR 653) + shot matchup term.
- **V3 shadow:** `v3m_shape_linecal` from prop-model-v3-full.md.
- **V4:** incumbent plus one feature family at a time, then the survivors together.

## Design

- Fit 2024-25, test 2025-26, no refit on the test season. Every feature is state before the game (no box score, line or
  report stamped after the pre-tip snapshot). Each family passes the `leakage-audit` skill and a reviewer who reads the
  code, not this doc, before its result is read.
- 2025-26 has been looked at many times (experiment-log.md). Every V4 look is logged there with a running count, and the
  bar rises with the count. The **real holdout is 2026-27 forward**: V4 is frozen before it is read, and runs as a
  shadow from the next game day.
- Feature families are added behind env flags, off by default, so live pricing is unchanged until a ship decision.

## Metrics (per stat, on identical rows)

1. Projection MAE, RMSE and bias vs the box score.
2. Log loss and Brier of the blended P(over) vs the ESPN pre-tip close and the Kalshi ladder, and the model alone.
3. Calibration deciles.
4. Gated Kalshi ROI after fees with game-clustered z, and the number of GO cells kept.
5. Forward only: CLV on the recorder's stored closes (2026-09-30 on).

## Bars (written now, fixed)

A family **passes** the backtest if, for at least one of the four stats, on both halves of 2025-26:
- RMSE improves at least 0.5% with game-clustered t at least 2.5, AND
- blended log loss vs close does not worsen (change under +0.0005), AND
- no other stat's RMSE worsens by more than 0.3%.

A family **fails** otherwise; fails are reported in full. Accuracy alone never ships a feature: prior rounds (v3,
starters feed, Kalman rates) were more accurate and did not move the price.

## Ship gate (V4 replaces v2 only if all hold)

1. Every incumbent GO cell is still GO and gated ROI is not lower.
2. Pooled blended log loss vs close better by at least 0.0010, clustered t at least 2.5.
3. The 2026-27 forward shadow, read at 30 days and at least 100 graded props per stat, agrees in direction on RMSE
   and log loss. No number is quoted under 100 rows.
4. If it ships: Track Record restated on V4 per the project rule, PR split Model/data and UI with old and new numbers,
   improving records flagged with sample size.

## Phases and status

- Phase 0 pre-registration: this doc.
- Phase 1 source inventory: done 2026-12-08 (below). The candidate feature list is frozen here before any runner is written.
- Phase 2 feature build, Phase 3 backtest, Phase 4 forward shadow: not started.

## Look log

Look 0: none run. Add a row to experiment-log.md for each look.

Highest look number found in nba/docs is 27 (prop-calibration-results.md); later rounds may not number theirs, so the
real count is at least 27. V4 numbers its looks from 28.

- Look 28: F1 schedule load, 2025-26, written before the run (2026-12-08).
- Look 29: F2 lineups and on/off, 2025-26, written before the run (2026-12-08).

Both run once, on the incumbent walk rows (`nba/raw/v4/walk_rows_incumbent.json`, cap 3.0, no shot-matchup term and no
stretch term, gap documented in prop-model-v4-eval-infra.md), after the independent leak review and the F2 same-tip fix.
Every outcome is reported, pass or fail.

## Source inventory (2026-12-08)

Two read-only scans. Not legal advice. Items marked unverified were not confirmed.

| Source | Finding | Use in V4 |
|---|---|---|
| databallr | Terms bar scraping, bulk download, commercial use; keyed private-preview API | No. Manual sanity check only |
| cdn.nba.com live feed | 403 from this environment; field list and history unverified | No (needs a local pull and a terms read) |
| nba_api, pbpstats, NBA.com tracking, play types | NBA.com terms (section 9, per the scan) bar gambling and commercial-product use without consent | No, without written NBA consent |
| Basketball-Reference | robots.txt and data-use page bar the useful paths and automated access | No |
| Dunks and Threes, DARKO | D&T terms bar betting-model use; DARKO terms unverified | No |
| Cleaning the Glass, Second Spectrum, Synergy | Paid or licensed, terms unread | Deferred (licence route, see below) |
| hoopR ESPN box and play-by-play 2022-27 (held) | Already used; same posture as today. Per-game releases reported stalled since 2026-12-02 (unverified) | Yes, main source |
| Schedule held locally | Facts we already hold | Yes |
| NBA injury reports and lineups (held) | Already stored; no new bulk pulls | Yes, stored copies only |
| Referee assignments | Daily page, no history, NBA.com footer limits redistribution | Deferred, forward-only shadow |
| shufinskiy/nba_data (packaged NBA.com and pbpstats play-by-play, shot details, matchups) | Apache-2.0 code, but the data is NBA.com and pbpstats data, so the NBA.com terms concern applies. Repo updated through 2025-26 playoffs; 2026-27 regular season not checked | No, without written NBA consent |
| shufinskiy/sport_analytics_tools | Code only (ID mapping, soccer, FIFA PDFs), no NBA game data | No |
| jerryengelmann/NBA_metric | MIT code for RAPM from lineup possessions; pulls from the NBA API, ships no data. RAPM was NO-GO in reverse-engineering-targets.md | Method reference only: per-possession lineup rows and a no-look-ahead daily RAPM setup, for a possible F2 follow-up. No downloads run |

Flag for the owner, outside this test: the scan reads NBA.com terms as barring use of NBA statistics in commercial or
gambling-related products. We already store NBA.com injury reports and lineups files. That is existing exposure, not
added by V4, and is not resolved here.

## Frozen candidate feature families (V4 tests only these)

- **F1 Schedule load:** rest days, back-to-back, 3 in 4, 4 in 6, road-trip length, home-stand, time-zone shift, travel
  distance from arena coordinates, altitude. Mostly acts through minutes.
- **F2 Lineup and on/off from ESPN play-by-play:** lineups rebuilt from substitution events, stint minutes, usage
  redistribution when a named teammate is out, starter and bench minute shape.
- **F3 Injury-status history:** per-player and per-team rate of playing given Questionable or Doubtful, from stored
  reports only.
- **F4 Play-by-play shot and game-state proxies:** cleaned shot location and zone (the sentinel -214748340 is dropped),
  garbage-time share, assisted share, second-chance and fast-break text tags where present.
- **Deferred, not tested now:** F5 referee crew (forward-only shadow, needs a terms decision), F6 tracking and play types
  (needs a licence), any NBA.com or CDN pull.

Prior rounds: RAPM and garbage-time features were NO-GO (reverse-engineering-targets.md). F4's garbage-time part is
therefore tested only as a minutes input, and counts as a repeat look in the log.

## Looks 30 and 31 (registered 2026-12-08, before the runs)

- Look 30: F3 injury-status history, 2025-26.
- Look 31: F4 shot and game-state proxies, 2025-26. Garbage time was NO-GO before, so that part is a repeat look.

Independent leak review of F3 and F4 (code-only read plus its own perturbation and power tests): CLEAN. Each family runs
once on the incumbent walk rows; every outcome is reported.

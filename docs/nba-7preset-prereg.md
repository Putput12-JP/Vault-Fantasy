# NBA 7 Presets (`nba-7preset`): a registered "untested rule". Registered 2026-12-18 (Central)

Requested by Jacob after PR #748 merged the 7-preset suite on the Props board. This registration puts the presets into the Sharp Money V2 NBA Plays ledger as one forward-only tagged rule, and fixes the Polymarket US bot so it trades only what the Plays page shows. Nothing here is pushed or traded by the registration itself.

## Definition (frozen)

An NBA player prop side is an `nba-7preset` Play when it meets **at least one** of the seven presets in `PRESET_DEFS` (`nba/scripts/build_prop_grades.py`, mirrored by `MPRESETS` in `nba/ui/props_board.js`; a test checks parity):
`ctx_am_l1`, `line_val_bp`, `pts_am_lean_even`, `reb_un_am_strong`, `3pm_un_a_soft`, `pra_3ag_even`, `ra_un_am_pace`.

- **Evaluated with the board's own code.** `nba/scripts/prop_rules.py` calls `build_prop_grades.grade_eval`, `side_metrics` and `preset_fail` on each lean. Same parameters, no copy.
  - Edge and odds gates read the **stored sportsbook price** on the lean row (`Polymarket` quotes never meet an edge or odds gate).
  - `ra_un_am_pace` reads the opponent's **live L10 pace rank** from `nba/data/team_ranks.json` (the file the board reads).
  - `line_val_bp` uses the **first lean line** of the day (`leans.jsonl`, the same `fl` the board shows) to decide whether the line moved toward the side.
  - Held leans (injury or role check) are skipped, as the preset record skips them.
- **Stored on the row:** `presets` (ids matched), `presetCount`, and in `first`: `p7Agree` (signals agreeing), `p7Pts` (Grade v2 points on the side) and `p7Edge` (blended edge at the stored price). Multi (2+ presets) and single plays can be split later from `presetCount`.
- **Board contract:** `board.rules.rows[key][10]` = `{ "o" | "u": { ids, pts, agree, edge } }`. Indices 0 to 9 are unchanged. Rows are written when a preset matches even if no older rule does.

## Forward-only

- `GATES.NBA_7PRESET_SINCE` (`sharp-money/v2/gates.js`) is the start. It is set to 2026-12-19 12:00 AM CT, so the rule starts with the Dec 19 slate and no play through Dec 18 is altered.
- Only candidates judged live after it can carry the tag. No backfill into history, and no existing ledger row is edited, deleted, regraded or re-scored. `ruleHeld` holds out any `nba-7preset` row older than the start, so nothing older can be tagged by accident.
- Older rules keep separate records: Rule C, `nba-m6-edge` and `nba-reb-a` are unchanged. Retired rules stay retired.

## Dedupe and overlap

- Same conventions as the other rule plays: one side per market (player and stat), a play needs a live pregame US-book price inside the 48h window, and the ledger keeps one row per pick.
- `nba-7preset` is evaluated **last**. A prop that is also Rule C, `nba-reb-a` or `nba-m6-edge` keeps that rule as `rule` (Rule C stays untagged) and lists `nba-7preset` in `rules`, as `nba-m6-edge` did with Rule C. Those plays do not take an `nba-7preset` cap slot and the "7 Presets" By-rule row counts them through `rules`, so the By-rule row is the full preset record and the `rule === 'nba-7preset'` filter on the Plays tab is the preset-only part. In a contested market a preset-only side yields to any other rule's side.
- A prop already demoted by the `nba-reb-a` or `nba-m6-edge` cap is not reconsidered as a preset play (open question below).

## Lock timing

T-15 before each game's tip (`GATES.NBA_LOCK_MIN`), like every other NBA rule: the play shows as pending until then and is written once, at the lock.
The preset record (`build_prop_grades.py`) uses the **Hybrid T-15 to T-10** lock (T-15 when both starting fives are confirmed, else the first poll once both confirm, floor T-10). The Plays ledger does not have that wait, so a preset that only turns on at T-10 (after a late lineup) is in the preset record and not in the Plays ledger. Chosen to stay consistent with the other rules and the T-15 record; the difference is listed as an open question.

## Volume controls and price cap (chosen by Jacob, 2026-12-18)

Picked from the nightly-cap backtest: **top 8 a night, 1 per player, -233 price cap.** The backtest numbers behind that choice are **largely in-sample** (the presets were themselves picked on the same season, and the cap was picked on top of that), so the live record from `NBA_7PRESET_SINCE` is the only test. One place per language:

| Constant | Value | JS | Python |
|---|---|---|---|
| `PRESET7_NIGHTLY_CAP` | 8 (most plays in one night, CT date of the tip) | `GATES.PRESET7_NIGHTLY_CAP` in `sharp-money/v2/gates.js` | `nba/scripts/preset7_config.py` |
| `PRESET7_MAX_PER_PLAYER` | 1 (one play per player per night, any stat or side) | `GATES.PRESET7_MAX_PER_PLAYER` | same file |
| `PRESET7_MAX_PRICE_P` | 0.70 (implied probability of the stored sportsbook price) | `GATES.PRESET7_MAX_PRICE_P` | same file |

- **Price cap.** A play whose stored sportsbook price has implied probability above 0.70 (worse than -233) does not play. **0.70 itself passes (`<= 0.70`).** The test is on the implied probability as logged (4 decimals) with a 1e-9 tolerance: -233 (0.6997) and 0.7000 pass, -234 (0.7006) does not. A play with no stored price does not play. It is applied in the rule (`gates.js` `rulesOf`, on the price the row logs at, and `prop_rules.preset_sides` on the board's stored American price), so the Plays page, the ledger and both bots agree. `pod-prop-3` is not in this repository, so its comparison (American odds `<= -233` vs probability `<= 0.70`) could not be checked; this follows the spec's `<= 0.70`.
- **Ranking that fills the cap** (sort key `(-preset_count, -agree, -grade_pts, -blended_edge, better_price, id)`): presets matched (Multi first), then **Agree** (signals agreeing with the side, the board's `kf`, 0 to 4; 0 when the side is not the model's side; a row with no stored `p7Agree` counts as 0), then Grade v2 points, then blended edge at the stored price (no edge last), then the better (lower) price, then id.
- **Fill order.** Per-player limit first (best-ranked play per player kept), then slots fill as each game locks (T-15, earlier tips first, ranking inside a lock group). The backtest measured the cap at the T-15 lock filled in rolling tip order, which is how this fills.
- **Stored:** new rows carry `first.p7Agree` next to `p7Pts` and `p7Edge`; board contract index 10 gains `agree`. Rows already in the ledger are not touched (no `p7Agree`, ranked as 0).
- `tests/test_nba_7preset.py` fails if the JS and Python values differ. Both bots read the Python copy (`polymarket-bot/config.json` may override under `preset7_caps`, which a test forbids in the committed file), so Polymarket and Novig get the same Top 8, 1 per player, -233 cap and ranking.

## What the presets' records mean

The presets were found and filtered on the 2026-27 season's lean ledger (65%+ season win rate, positive ROI vs the no-vig market across halves and thirds). **Their season records are largely in-sample.** Forward tests froze 2026-12-13 to 2026-12-17 (`PRESET_FWD_BY`, `_mkt65` union 12/17), so only the days after those dates are out of sample, and those are few. The live Plays record from `NBA_7PRESET_SINCE` is the test. Read gate: 100 settled `nba-7preset` plays or 2027-02-01, whichever is later; report counts only before that. If ROI is negative after 100 plays, retire it forward-only.

## Polymarket bot (same change)

- Trades only ids in the official Plays set, computed by the page's own `heldBack` and `capOut` (`scripts/polymarket_bot/official_set.mjs`, run under node; if it cannot run, the bot trades nothing).
- Triggers: `rule_c` (markets configurable, `pts` and `pra` by default), `m6_edge`, `reb_a`, `preset7`. Retired `aplus`, `ast_a`, and `sig5` are gone. Dry run is the default and `live_allowed` stays `false`.
- One order per (player, stat, line, side); if a prop appears under two triggers the order is `rule_c`, `m6_edge`, `reb_a`, `preset7`. Never double-staked.
- Polymarket lists only some stats (`pts`, `pra`, `ast` are the verified market types). Plays on other stats are skipped with "no Polymarket market type"; add a type under `sports_market_types` once verified.

## Addendum 2027-01-02: preset review on Grade v3 / 5-check Signals

The suite is now nine presets and the name `nba-7preset` is kept for continuity. Per the rule above (a changed preset is a new preset with a new start date) nothing was edited in place.

- **Retired:** `3pm_un_a_soft` (all -6.7% ROI, H2 -12.6%, forward n=84 -14.5%, market 62.8% so no edge) and `line_val_bp` (H2 -3.8%, forward n=57 -16.8%). Their old records leave the board; history is in git.
- **Added** (forward start 2027-01-02, all in-sample before that): `ra_un_am_strong`, `pts_am_soft_even`, `pra_un_am_lean`, `all_ap_un_val`. Chosen from a scan that required positive H1, H2, all thirds and the forward window since 2026-12-17 on the rebuilt v3 data. The scan tried many filters, so expect the in-sample numbers to overstate.
- **Kept frozen** (forward dates unchanged): `ctx_am_l1`, `pts_am_lean_even`, `reb_un_am_strong` (forward about 0% ROI, watch), `pra_3ag_even`, `ra_un_am_pace`.
- `_mkt65` union changed membership, so its forward start moves to 2027-01-02.
- Read gate and retire rule above are unchanged; each new preset is judged on its own forward plays from 2027-01-02.

## Addendum 2027-01-02 (second): three presets replaced

Jacob picked three of the suggestions in `docs/nba-preset-suggestions-2027-01-01.md`. Each is a new preset with a new id, starting at 0-0 on 2027-01-02. The ones they replace are retired and leave the board; their history is in git.

| Retired | Replaced by | Definition (frozen) | Season before the start, in-sample |
|---|---|---|---|
| `ctx_am_l1` | `ctx_un_am_l1` | All markets, Under, A- or better, Lean or Strong, Props Sim L1, -160 to +115 | 175-96, +21.0% |
| `ra_un_am_pace` | `ra_a_pace` | R+A either side, A or better, opponent L10 pace top 10 for the side, -160 to +115 | 54-17, +37.3% |
| `ra_un_bp_ast` (trial) | `ra_bp_ast_l3` (trial) | R+A either side, B+ or better, Props Sim L3+, opponent assists allowed top 6 for the side, -125 to +125 | 83-47, +21.6% |

- Chosen from a 17,226-filter search and after seeing every night through Dec 31, so the season numbers overstate. Only plays from 2027-01-02 count.
- The first two join the nine-preset suite, so `nba-7preset` Plays and the bots' `preset7` trigger follow them. The third stays on trial and feeds neither.
- The combined `_mkt65` record changes membership (in-sample 839-545, +11.3% to 801-502, +12.7%). Its start was already 2027-01-02, with no forward plays yet.
- When they were retired, the old ones' forward records were `ctx_am_l1` 66-54 (+2.7%), `ra_un_am_pace` 18-13 (+5.9%) and `ra_un_bp_ast` 23-25 (-11.2%).
- Read gate and retire rule are unchanged.

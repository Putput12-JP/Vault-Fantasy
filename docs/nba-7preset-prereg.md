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
- **Stored on the row:** `presets` (ids matched), `presetCount`, and in `first`: `p7Pts` (Grade v2 points on the side) and `p7Edge` (blended edge at the stored price). Multi (2+ presets) and single plays can be split later from `presetCount`.
- **Board contract:** `board.rules.rows[key][10]` = `{ "o" | "u": { ids, pts, edge } }`. Indices 0 to 9 are unchanged. Rows are written when a preset matches even if no older rule does.

## Forward-only

- `GATES.NBA_7PRESET_SINCE` (`sharp-money/v2/gates.js`) is the start. It is a placeholder (2026-12-18 12:00 CT): **bump it to the merge time before shipping.**
- Only candidates judged live after it can carry the tag. No backfill into history, and no existing ledger row is edited, deleted, regraded or re-scored. `ruleHeld` holds out any `nba-7preset` row older than the start, so nothing older can be tagged by accident.
- Older rules keep separate records: Rule C, `nba-m6-edge` and `nba-reb-a` are unchanged. Retired rules stay retired.

## Dedupe and overlap

- Same conventions as the other rule plays: one side per market (player and stat), a play needs a live pregame US-book price inside the 48h window, and the ledger keeps one row per pick.
- `nba-7preset` is evaluated **last**. A prop that is also Rule C, `nba-reb-a` or `nba-m6-edge` keeps that rule as `rule` (Rule C stays untagged) and lists `nba-7preset` in `rules`, as `nba-m6-edge` did with Rule C. Those plays do not take an `nba-7preset` cap slot and the "7 Presets" By-rule row counts them through `rules`, so the By-rule row is the full preset record and the `rule === 'nba-7preset'` filter on the Plays tab is the preset-only part. In a contested market a preset-only side yields to any other rule's side.
- A prop already demoted by the `nba-reb-a` or `nba-m6-edge` cap is not reconsidered as a preset play (open question below).

## Lock timing

T-15 before each game's tip (`GATES.NBA_LOCK_MIN`), like every other NBA rule: the play shows as pending until then and is written once, at the lock.
The preset record (`build_prop_grades.py`) uses the **Hybrid T-15 to T-10** lock (T-15 when both starting fives are confirmed, else the first poll once both confirm, floor T-10). The Plays ledger does not have that wait, so a preset that only turns on at T-10 (after a late lineup) is in the preset record and not in the Plays ledger. Chosen to stay consistent with the other rules and the T-15 record; the difference is listed as an open question.

## Volume controls: configurable, pending

Jacob picks the caps from a parallel backtest (28 plays in a night is too many). **Both ship uncapped (`null`).** One place per language:

| Constant | Meaning | JS | Python |
|---|---|---|---|
| `PRESET7_NIGHTLY_CAP` | most plays in one night (CT date of the tip), `null` = no limit | `GATES.PRESET7_NIGHTLY_CAP` in `sharp-money/v2/gates.js` | `nba/scripts/preset7_config.py` |
| `PRESET7_MAX_PER_PLAYER` | most plays on one player in one night, any stat or side, `null` = no limit | `GATES.PRESET7_MAX_PER_PLAYER` | same file |

Ranking that fills the cap: **presets matched (most first), then Grade v2 points on the side, then blended edge at the stored price, then the better (lower) price, then id.** Per-player limit is applied first (best-ranked kept), then slots fill as each game locks (earlier tips first, ranking inside a lock group), as `nba-m6-edge` does. `tests/test_nba_7preset.py` fails if the JS and Python values differ. The bot reads the Python copy (`polymarket-bot/config.json` may override under `preset7_caps`, which a test forbids in the committed file).

## What the presets' records mean

The presets were found and filtered on the 2026-27 season's lean ledger (65%+ season win rate, positive ROI vs the no-vig market across halves and thirds). **Their season records are largely in-sample.** Forward tests froze 2026-12-13 to 2026-12-17 (`PRESET_FWD_BY`, `_mkt65` union 12/17), so only the days after those dates are out of sample, and those are few. The live Plays record from `NBA_7PRESET_SINCE` is the test. Read gate: 100 settled `nba-7preset` plays or 2027-02-01, whichever is later; report counts only before that. If ROI is negative after 100 plays, retire it forward-only.

## Polymarket bot (same change)

- Trades only ids in the official Plays set, computed by the page's own `heldBack` and `capOut` (`scripts/polymarket_bot/official_set.mjs`, run under node; if it cannot run, the bot trades nothing).
- Triggers: `rule_c` (markets configurable, `pts` and `pra` by default), `m6_edge`, `reb_a`, `preset7`. Retired `aplus`, `ast_a`, and `sig5` are gone. Dry run is the default and `live_allowed` stays `false`.
- One order per (player, stat, line, side); if a prop appears under two triggers the order is `rule_c`, `m6_edge`, `reb_a`, `preset7`. Never double-staked.
- Polymarket lists only some stats (`pts`, `pra`, `ast` are the verified market types). Plays on other stats are skipped with "no Polymarket market type"; add a type under `sports_market_types` once verified.

# NBA Plays rules cleanup, 2026-12-19

Jacob's decision: the official NBA Plays rules going forward are **M6 Edge** (`nba-m6-edge`) and **7 Presets** (`nba-7preset`: top 8 a night, rolling lock 15 minutes before each tip, 1 per player, -233 max price).
Rule C and Rebounds A (`nba-reb-a`) are retired **forward-only**. A+ (`nba-aplus`), 5/5 signal (`nba-sig5`), Assists A- over (`nba-ast-a`) and Before rule C were already retired or are history, and now sit with them in the archive.

## What changed

- `sharp-money/v2/gates.js`: `GATES.NBA_RULEC_RETIRED_SINCE = 1797660000` (Dec 19, 2026 12:00 AM Central, the same instant as `NBA_7PRESET_SINCE`). From that time on a live build:
  - turns a gate play (the untagged NBA prop Play, Rule C) into a Pass (`retireRuleC`, reason "Rule C is retired"), so it takes no Rule C cap slot and no side-check slot;
  - lets `applyRules` tag that side with M6 Edge, else 7 Presets (priority M6 Edge, then 7 Presets), and it then counts toward that rule's caps (M6: 1 per player and 5 a night; 7 Presets: 1 per player, 8 a night, -233 max price);
  - no longer emits `nba-reb-a`.
- Stored rows are not re-tagged. `heldBack` and `capOut` read stored fields only, so every row first seen before the cut keeps its rule and its record. A row of either retired kind first seen on or after the cut (an older-code log landing late) is held back as `retired`, the same way `nba-aplus` is.
- Nothing is deleted. `v2_plays.json` and `v2_passed.json` are untouched; the retired rows stay graded and are only hidden from the main By rule table (they are in the Archived rules drawer).
- Bots (`scripts/polymarket_bot`, `scripts/novig_bot`, both `config.json`): only `m6_edge` and `preset7` trade. `rule_c` and `reb_a` keep their config keys so an old config loads, but `feed.RETIRED_TRIGGERS` keeps them off even if a file says `enabled: true`.
- NBA page (`nba/ui/projections.template.html`): the By rule table, the rule tabs, the All row, the open plays list, By day, the settled list and the Summary "Sharp Plays" record follow the active set. Archived rules are in a collapsed "Archived rules" drawer under By rule, and never count in All. The Track page's Nov 3 split card keeps the whole ledger and says so.

## Numbers (live ledgers, Dec 19, 2026)

| | Old (main table) | New (main table) |
|---|---|---|
| Rule C | 34-33, +1.60u, +2.4% | archived |
| A+ | 0-0 | archived |
| Rebounds A | 32-23, +4.56u, +8.3% | archived |
| 5/5 signal | 9-7, -1.76u, -11.0% | archived |
| Assists A- over | 0-2, -2.00u | archived |
| M6 Edge | 22-15, +3.69u, +10.0% | 22-15, +3.69u, +10.0% (37 plays) |
| 7 Presets | 0-0 | 0-0 (starts Dec 19) |
| Before rule C | 8-2, +6.48u, +64.8% | archived |
| **All** | **105-82, +12.57u, +6.7%, CLV +2.3% (187 plays)** | **22-15, +3.69u, +10.0%, CLV +7.0% on 14 with a close (37 plays)** |

The new All looks better (ROI +6.7% to +10.0%, CLV +2.3% to +7.0%) only because the weaker rules moved to the archive. It is a selection effect, not an improvement in any rule. M6 Edge's own record did not change. The sample is small (37 settled, 14 with a close), so it stays on close monitoring.

## Retiring a rule later

Add a cut time to `GATES`, stop emitting the rule in `rulesOf`, hold post-cut rows in `ruleHeld`, add its id to the archive list and remove it from `NPL_ACTIVE` in the template. Do not delete rows.

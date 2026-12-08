# Prop minutes: no pool stretch (build, not yet backtested)

Written 2026-12-07 (Central). Branch `nba-prop-minutes-fix`.

## Problem
Props were priced on GP minutes: raw GBM minutes with the pool rescaled so P(plays) x minutes sums to 239.7. Low-P(plays) players (Questionable, rotation-model doubt) shrink the pool's expected total, so everyone else is stretched at once. 2026-12-07 GS: Podziemski raw GBM 32.1, v2 32.7, average 33.9, priced 38.6 (x1.2).

## Change (Model/data)
- `Pricer.prop_minutes` (and the page's matching block in `ui/projections.template.html`): raw GBM minutes if he plays, plus (1 - q) x the change in his minutes when each Questionable teammate (q = frozen role rate, `minutes_gp2.Q_RATE`) is out. Up to 4 Questionable teammates by minutes; first order, no interactions. No team-total rescale.
- `game_minutes` returns the new number as `min` (what props read) and the old GP/v2/blend number as `min_pool` (the pool view). `PROP_MIN_MODE = 'gp'` restores the old behaviour.
- `prop_board.py`: a G League assignment or two-way reason puts the player in `outs` even when the status column says Available (Nique Clifford, 2026-12-06: projected 14.8, did not play).
- `ledger.py`: slot 10 now logs the pool's GP number (`min_pool`), new slot 14 logs the prop minutes when they differ.

## Numbers (live board 2026-12-07, GS vs NO)
| Player | Old priced | New | Raw GBM | Average |
|---|---|---|---|---|
| Podziemski | 38.6 | 32.1 | 32.1 | 33.9 |
| Lendeborg | 37.8 | 31.5 | 31.5 | 33.2 |
| Green | 30.6 | 25.4 | n/a | 25.2 |

Finding: Curry is not in the GBM's rotation (long absence), so the GBM already assumes him out and the Questionable weighting adds nothing for GS. The returning player's effect (teammates fall when he returns) is not modelled; `returning_hold` covers the props.

## Checks
`scripts/check_prop_minutes.py`: no stretch with no Questionable player, the weighting formula, largest move 2.05 min.

## Not done
- Backtest against v2, raw GBM and current GP (next step, pre-register the rule first).
- JS port is the same formula but not machine-proven against Python; the existing GBM JS parity check covers the GBM it calls.
- Historical prop records are not restated yet; the Lab record's priced column changes meaning from this version on (old rows keep the GP number in slot 10).
- A Questionable player whose injury row vanishes (McDaniels) is unchanged.

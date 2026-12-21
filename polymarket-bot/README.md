# Polymarket US bot

Trades Vault's NBA prop plays on Polymarket US. **Dry run by default.** It never places an order unless all three of these are true: `--live` is on the command line, `live_allowed` is `true` in `polymarket-bot/config.json`, and `POLYMARKET_KEY_ID` / `POLYMARKET_SECRET_KEY` are set in your environment. Keys are never stored in the repo. The kill switch (`kill_switch` in the config or `POLYMARKET_BOT_KILL=1`) stops new orders in either mode.

```bash
python3 -m scripts.polymarket_bot            # dry run: public data only, logs what it would buy
python3 -m scripts.polymarket_bot report     # record so far, settled from the Play ledger
pip install polymarket-us                    # only needed for --live
python3 -m scripts.polymarket_bot --live
```

## What it trades

Plays come from `sharp-data/v2_plays.json`, the ledger behind the Sharp Money Plays page. **Only plays in the official NBA Plays set trade**: the bot runs the page's own `heldBack` and `capOut` (`sharp-money/v2/gates.js`, through `scripts/polymarket_bot/official_set.mjs` under node), so a retired rule, a held Rule C under, or a row past a nightly cap is never bought. If node cannot compute the set, the bot trades nothing.

| Trigger | Plays | Polymarket market |
|---|---|---|
| `m6_edge` | `nba-m6-edge` (`docs/nba-m6-edge-prereg.md`), max 1 per player and 5 a night, from the page's caps | any stat with a verified market type |
| `preset7` | `nba-7preset` (`docs/nba-7preset-prereg.md`), forward-only | any stat with a verified market type |

Retired 2026-12-19 and never trade, whatever the config says: `rule_c` (untagged gate plays) and `reb_a` (`nba-reb-a`). Their config keys stay (disabled) so an old config still loads; their old rows stay in the Plays record. A prop that would have been one of them now trades only if it is an `m6_edge` or `preset7` play.

Retired and removed: `aplus` (retired 2026-12-08), `ast_a` and `nba-sig5` (retired 2026-12-10). Their old rows stay in the Plays record and the bot never buys them.

Only `pts`, `pra` and `ast` market types are verified against the gateway (`match.SPORT_TYPE`). A play on another stat is skipped with "no Polymarket market type"; to trade it, add the stat to `sports_market_types` in the config once the type is checked.

**One prop, one order.** A prop that matches several rules is one ledger row, tagged with its first rule. The bot also keeps one order per (player, stat, line, side), and if two rows ever share it, `m6_edge`, then `preset7` wins. It is never staked twice.

**`nba-7preset` caps.** The nightly cap and the per-player cap come from `nba/scripts/preset7_config.py` (the page's copy is `GATES.PRESET7_NIGHTLY_CAP` and `GATES.PRESET7_MAX_PER_PLAYER` in `gates.js`; a test checks they match). Chosen 2026-12-18: top 8 a night, 1 per player, and a -233 price cap (`PRESET7_MAX_PRICE_P` 0.70, `<=` passes; the bot re-checks the stored price). The bot ranks by presets matched, agree, grade points, edge, then price (missing agree = 0), and settled plays hold their slots. `preset7_caps` in the config can override, but the committed config must not.

## How a play becomes an order

1. Polymarket lists "N or more" ladders. Over 16.5 is **Yes on 17+**; under 16.5 is **No on 17+**. Whole-number lines are skipped (a push cannot be expressed).
2. The market is found by game start time and normalised player name, not by parsing slugs. Zero or more than one match: skip.
3. **The price rule.** The play was logged at a price (for example bet365 -112 = 52.8%). The bot buys only while `ask + modelled fee` is at or under that logged probability, so the economics stay at or better than the record. No new threshold.
4. Flat staking: **1u = bankroll x 1%**. With the $1,000 bankroll in the config that is **$10**, held fixed as dollars and re-based by hand (monthly), so a losing streak does not shrink the unit mid-night. Every trigger is 1u (`weight` in the config). No ladder and no Kelly: the records are flat 1u, and the old 1u to 5u ladder did not predict results forward. Whole contracts, walking the book as deep as the price rule allows. The order is a limit at the deepest acceptable level, **immediate-or-cancel**, so nothing rests.
5. Caps, in units (converted to dollars from the unit): 1u per play, 1u per market, 10u per night and 10u open (every official play: 10 a night across M6 Edge and 7 Presets), and a 3u loss stop over 24 hours. Configuration, not fitted.

## Keys and the Plays page

Keys live on your machine only, in environment variables you set in your own shell. Do not put them in a file in the repo.

```bash
export POLYMARKET_KEY_ID=...        # from polymarket.us/developer; the secret is shown once
export POLYMARKET_SECRET_KEY=...
python3 -m scripts.polymarket_bot serve     # read-only status on 127.0.0.1:8765
```

`serve` returns the bot's state (unit, caps, last run, plays it bought or would buy, results) and nothing else: no keys, no raw orders or responses, no way to place or cancel. It binds to 127.0.0.1 and only vaultfantasy.com and local dev origins may read it from a browser (`--origin` adds one). The Plays page reads it to show bot status and "Your fills". Fills are not published to the repo: it is public, and your trades are yours. Safari blocks a secure page from reading localhost, so use Chrome or Firefox for that view.

## Fees: read this

The quickstart says taker fee is `0.0695 x contracts x p x (1-p)` with a 70% API rebate through Dec 31 2026. The market objects carry `feeCoefficient` 0.11. The bot models `0.11 x p x (1-p) x 0.30` (the harsher coefficient, the rebate applied). At 50c that is about 0.8c a contract. **Check the commission on your first real fills before trusting either number.** Fills log the order and the raw response.

## Known limits

- The live path (`exec_live.py`) has not been run against the exchange. The order body follows the docs. If a response does not clearly list fills, the row is marked `unconfirmed` and the bot will not re-order that play until you look.
- The bot reads published plays, so a play appears only after the ledger job writes it. Rule C plays lock about an hour before tip.
- Polymarket prices are not the sportsbook prices the record was graded at. The price rule above is what protects against that, and it will skip many plays. A dry run shows how many.
- Sharp money stays context only. This bot trades the rules above, never a wallet or line move.

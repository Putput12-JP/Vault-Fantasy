# Polymarket US bot

Trades Vault's NBA prop plays on Polymarket US. **Dry run by default.** It never places an order unless all three of these are true: `--live` is on the command line, `live_allowed` is `true` in `polymarket-bot/config.json`, and `POLYMARKET_KEY_ID` / `POLYMARKET_SECRET_KEY` are set in your environment. Keys are never stored in the repo. The kill switch (`kill_switch` in the config or `POLYMARKET_BOT_KILL=1`) stops new orders in either mode.

```bash
python3 -m scripts.polymarket_bot            # dry run: public data only, logs what it would buy
python3 -m scripts.polymarket_bot report     # record so far, settled from the Play ledger
pip install polymarket-us                    # only needed for --live
python3 -m scripts.polymarket_bot --live
```

## What it trades

Plays come from `sharp-data/v2_plays.json`, the ledger behind the Sharp Money Plays page.

| Trigger | Plays | Polymarket market | Record when wired (Nov 30 2026) |
|---|---|---|---|
| `rule_c` | untagged NBA prop Plays (stats in config `markets`, pts and pra by default) first seen from Nov 3 6 PM CT, minus rows the nightly top-5 lock passed over (`capOut`) | points, PRA (the two prop types the exchange lists that Vault grades; others are skipped) | Play set (what the Summary and Plays page count): 51-48, +1.4u, +1.5% on 99 settled, CLV +4.9%. In-sample rebuild was 29-12, +34.9% on 41. The raw ledger rows including capOut read 56-49, +5.2% on 105, which overstates it |
| `aplus` | `nba-aplus` rule, stats `pts` and `pra` only | points, PRA | all stats 30-20, +11.7% on 50, CLV -5.6%; PRA 10-4 on 14; Pts none yet. PA and RA have no Polymarket market |
| `ast_a` | `nba-ast-a` rule (Assists A- over, 3 or 4 signals agreeing), registered 2026-12-03 in `docs/nba-ast-a-prereg.md` | assists (`basketball_player_assists`, e.g. "Josh Giddey 4+ assists") | in-sample 42-11 on 53, +33.2%; 32-8 on 40 since Nov 8. Picked on those rows, so expect shrinkage. No forward plays yet |

Not wired: the 5/5 signal rule (`nba-sig5`), 3-4 on 7 settled. The A+ and signal rules sit on the minutes model refit on Nov 30; their registered forward read is Dec 22 (`nba/docs/signals-grades-forward-read.md`).

## How a play becomes an order

1. Polymarket lists "N or more" ladders. Over 16.5 is **Yes on 17+**; under 16.5 is **No on 17+**. Whole-number lines are skipped (a push cannot be expressed).
2. The market is found by game start time and normalised player name, not by parsing slugs. Zero or more than one match: skip.
3. **The price rule.** The play was logged at a price (for example bet365 -112 = 52.8%). The bot buys only while `ask + modelled fee` is at or under that logged probability, so the economics stay at or better than the record. No new threshold.
4. Flat staking: **1u = bankroll x 1%**. With the $1,000 bankroll in the config that is **$10**, held fixed as dollars and re-based by hand (monthly), so a losing streak does not shrink the unit mid-night. Rule C and A+ are both 1u (`weight` in the config). No ladder and no Kelly: the records are flat 1u, and the old 1u to 5u ladder did not predict results forward. Whole contracts, walking the book as deep as the price rule allows. The order is a limit at the deepest acceptable level, **immediate-or-cancel**, so nothing rests.
5. Caps, in units (converted to dollars from the unit): 1u per play, 1u per market, 5u per night (the nightly top 5), 10u open, and a 3u loss stop over 24 hours. Configuration, not fitted.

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

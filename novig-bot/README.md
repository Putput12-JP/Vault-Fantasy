# Novig NBA props bot

Trades Vault's NBA prop plays on the Novig exchange. **Dry run by default, and it points at the Novig practice exchange (Paper, play money) unless you say otherwise.** It places an order only when every one of these is true: `--live` is on the command line, `live_allowed` is `true` in `novig-bot/config.json`, and `NOVIG_KEY_ID` and `NOVIG_KEY_PATH` are set. Real money (`NOVIG_HOST=https://api.novig.com`) needs one more yes, `NOVIG_ALLOW_PRODUCTION=1`, and is off unless you set it. The kill switch (`kill_switch` in the config, or `NOVIG_BOT_KILL=1`) stops new orders in either mode.

```bash
python3 -m scripts.novig_bot            # dry run: public data only, no keys, logs what it would buy
python3 -m scripts.novig_bot report     # record so far, settled from the Play ledger
python3 -m scripts.novig_bot --live     # orders: needs the gates above
python3 -m scripts.novig_bot check      # or --check-auth: settings, signature (POST /v3/echo), then read-only balance, positions, open orders, fills
python3 -m scripts.novig_bot serve      # read-only status on 127.0.0.1:8766 for the NBA Plays tab
```

## Set up the practice account and keys

Keys live on your machine, never in the repo. The repo does not use a `NOVIG_API_KEY` variable: Novig signs each request (NOVIG-V3), so the bot reads a key id and a private key file.

1. Sign up at <https://paper.novig.com> and press "Fill in KYC Data, Accept all Terms, and Start with $10,000". (Production is <https://novig.com>, with an identity and location check. Leave it alone until the practice run has a record.)
2. Create the **management key**: Profile, Settings, Novig API on paper.novig.com. Save the key id and the private key PEM.
3. Use it to open a subaccount and a **trading key** for `api.paper.novig.com`:
   ```bash
   export NOVIG_HOST=https://api.paper.novig.com
   export NOVIG_KEY_ID=<management key id>
   export NOVIG_KEY_PATH=<path to the management key PEM>
   mkdir -p ~/.novig && python3 scripts/novig_setup.py      # writes ~/.novig/desk.pem (trading) and reader.pem (read only)
   ```
   `novig_setup.py` prints the subaccount key id. Fund the subaccount from the management account (docs.novig.com/api/subaccounts/funding).
4. Point the bot at the trading key, not the management key:
   ```bash
   export NOVIG_KEY_ID=<trading key id from step 3>
   export NOVIG_KEY_PATH=~/.novig/desk.pem
   ```

Environment the bot reads: `NOVIG_HOST` (default `https://api.paper.novig.com`), `NOVIG_KEY_ID`, `NOVIG_KEY_PATH`, `NOVIG_BOT_KILL`, `NOVIG_ALLOW_PRODUCTION`. A key works only in the environment where it was created.

## What it trades

Same plays as the Polymarket bot, from the same code (`scripts/polymarket_bot`: `play_set`, `feed`, `preset7`; nothing is copied). Only plays in the **official NBA Plays set** trade (the page's own `heldBack` and `capOut`, through node and `sharp-money/v2/gates.js`; if node cannot compute the set, nothing trades). Triggers: `rule_c` (pts and pra by default), `m6_edge`, `reb_a`, `preset7` with the `nba/scripts/preset7_config.py` caps and ranking. Retired rules never trade.

Novig lists every NBA prop stat Vault has a play for: pts, reb, ast, 3pm, pra, pr, pa, ra, stl, blk (`POINTS`, `REBOUNDS`, `ASSISTS`, `THREE_POINTERS_MADE`, `POINTS_REBOUNDS_ASSISTS`, `POINTS_REBOUNDS`, `POINTS_ASSISTS`, `REBOUNDS_ASSISTS`, `STEALS`, `BLOCKS`). Over at line L buys the OVER outcome of the strike-L market, Under buys UNDER. The market is found by game start time, normalised player name, stat and strike equal to the play's line. Zero or more than one match: skip. An empty or one-sided book: skip.

## The price rule

Same as the Polymarket bot, so the economics stay at or better than the record: buy only while **best ask + modelled fee is at or under the probability the play was logged at**. The ask on an outcome is 1 minus the best bid on the other outcome. No new threshold.

- **Fee.** Read per market from `market.fee.preGame.coefficient`; `null` means pre-game fills are not charged. The fee is `coefficient x p x (1 - p)`. Only if a market has no fee object at all does the bot use 0.03, the documented pre-game game-line coefficient. No taker rebate is assumed (the program is tiered by 30-day volume). Orders are placed before the game, so the live coefficient does not apply; the bot refuses to start within 10 minutes of the tip.
- **Units.** A contract pays **1 cent**, so a $10 unit at 0.50 is 2,000 contracts, and dollars = price x contracts / 100. The Polymarket bot's contracts pay $1; the sizing here is rescaled, not copied.
- **Order.** `POST /v3/orders` with `{outcomeId, price, qty, tif: "IOC", clientId}`. The price is snapped down to Novig's grid (0.001 steps to 0.050, 0.005 to 0.945, 0.001 above), so it never pays more than the rule allows. IOC: it takes what is there at or under the limit and cancels the rest, so nothing rests on the book.
- **Why not rest an order (GTC) below the ask.** Different from the Polymarket bot only in venue mechanics, not in rule. A resting order can fill after the book moves and after the play's window; the bot reads no fills (see below), so it would not know. IOC keeps one pass, one answer.
- **Public reads go to the same host as the orders.** Paper and Production have different event and outcome ids.

## Sizing and caps

Flat 1u = bankroll x 1% (`$1,000 x 1% = $10`, held fixed in dollars). Caps in units, as the Polymarket bot: 1u per play, 1u per market, 5u per night, 10u open, 3u daily loss stop (24 hours). Configuration, not fitted.

## Safety rails

- **One order per (player, stat, line, side), across runs.** Novig's `clientId` is **not** an idempotency key (the exchange never checks it for uniqueness, so a replay places a second order). The ledger (`novig-bot/state/ledger.json`, local and git-ignored) is the only guard: a row for that prop blocks another order in that mode, even under a new play id. A definite refusal (4xx) is retried up to `max_attempts_per_play` times; anything unclear (a timeout, a 5xx, a 201) blocks the prop until a person looks.
- Dry rows never block or count against live rows.
- The kill switch is read again before every order.
- A 201 from `/v3/orders` means **queued, not filled**. This bot does not read the private stream, so a placed order is stored as `unconfirmed` and counted as fully filled for the caps and the loss stop, and settled at its limit price. That overstates cost and loss, never understates it. Check your real fills on Novig.

## Known limits

- The live path has not been run against the exchange (no keys here). The body and signing follow docs.novig.com and are covered by tests with the network mocked.
- Fills are not reconciled (above). A later step could read `GET /v3/orders` or the private stream.
- Prices are not the sportsbook prices the record was graded at; the price rule protects against that and will skip plays. A dry run shows how many.
- Sharp money stays context only. This bot trades the rules above, never a wallet or a line move.

## Show it on the Plays tab

`serve` is the Novig twin of the Polymarket bot's: read only, binds 127.0.0.1:8766, readable from vaultfantasy.com and local dev sites only (`--origin` adds one). `/state` returns the mode (dry-run, paper, live), whether keys are set (a yes or no, never the id or path), the kill switch, last run, balances, the bot's plays and skips. Balances are dollars read with read-only calls (`GET /v3/account/subaccounts/{keyId}/balance`, falling back to `/v3/account/balance` for a management key, `/v3/account/positions`, `/v3/orders?status=OPEN`, `/v3/portfolio/fills`), cached 30 s. Without keys, or if a read fails, balances say "not connected". Equity is cash plus positions marked at the last trade price. Daily P&L is the bot's own settled plays in the last 24 h. The production host is not read unless `NOVIG_ALLOW_PRODUCTION=1`. Nothing is published to the repo, and the page never takes a key.

# Novig NBA props bot

Trades Vault's NBA prop plays on the Novig exchange. **Dry run by default, and it points at the Novig practice exchange (Paper, play money) unless you say otherwise.** It places an order only when every one of these is true: `--live` is on the command line, `live_allowed` is `true` in `novig-bot/config.json`, and `NOVIG_KEY_ID` and `NOVIG_KEY_PATH` are set. Real money (`NOVIG_HOST=https://api.novig.com`) needs one more yes, `NOVIG_ALLOW_PRODUCTION=1`, and is off unless you set it. The kill switch (`kill_switch` in the config, or `NOVIG_BOT_KILL=1`) stops new orders in either mode.

```bash
python3 -m scripts.novig_bot            # dry run: public data only, no keys, logs what it would buy
python3 -m scripts.novig_bot report     # record so far, settled from the Play ledger
python3 -m scripts.novig_bot --live     # orders: needs the gates above
python3 -m scripts.novig_bot check      # or --check-auth: settings, signature (POST /v3/echo), then read-only balance, positions, open orders, fills
bash novig-bot/serve.sh                 # local bot (builds its Python with cryptography once) on 127.0.0.1:8766 for the NBA Plays tab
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

## Connect from the Plays tab (Connect Novig)

With `bash novig-bot/serve.sh` running, the Novig bot panel on the NBA Plays tab has a **Connect Novig** button. Paste a key id and its private key PEM (or pick the `.pem` file), choose Paper (default, `api.paper.novig.com`) or Live read-only (`api.novig.com`), and press Connect. The page sends them only to `http://127.0.0.1:8766/connect` on your own computer; they are never kept in browser storage, a cookie or a URL and never go to Vault.

- The server checks the key first with the read-only `POST /v3/echo` signature check. A bad key, a malformed PEM or an unreachable exchange saves nothing and answers with a short code (`invalid_pem`, `invalid_key_id`, `invalid_host`, `key_rejected`, `network`).
- It then saves `novig-bot/state/novig_key.pem` and `novig-bot/state/novig_connection.json` (key id and host) at mode 0600 in a 0700 folder. `novig-bot/state/` is git-ignored. Nothing ever returns or logs the key or the key id; `GET /state` shows only `key_configured`, `host_kind`, `connection_source` ("saved" or "env") and the balances.
- `GET /state` reads the new account at once: balance, open exposure, positions, open orders and fills.
- **Disconnect** (`POST /disconnect`) deletes both files.
- Only an allowed Origin (vaultfantasy.com and the local dev sites) may call these routes, the body must be `Content-Type: application/json` and under 8 KB, and the server still binds 127.0.0.1 only. Any other path or method is 404 or 501.

**Precedence.** A saved connection wins over `NOVIG_KEY_ID`, `NOVIG_KEY_PATH` and `NOVIG_HOST` in the environment, because it is the newer, explicit choice. After Disconnect the environment values apply again. A saved connection is used only for read-only account reads in the status server. It does **not** enable trading: `python3 -m scripts.novig_bot --live` still needs the key pair in the real environment, `live_allowed: true` in the config and, for api.novig.com, `NOVIG_ALLOW_PRODUCTION=1`. `live_allowed` stays false.

## What it trades

**In the recorder (the T-15 lock), since 2026-12-22: either rule, best Novig price first** (`pool.py`, owner's decision). The lock's tracker lists every prop that qualifies under M6 Edge or 7 Presets before the page's nightly cap cuts any, each with one fair price (0.75 market, 0.25 model). The list is frozen per game at that game's first poll inside T-15 and kept in `novig/qualifiers.jsonl` on nba-data, bought or not. The bot prices all of them on Novig, then buys in tip order, the largest fair minus price minus fee first: 10 a night, 2 a game, 1 per player, never more than `fair_buffer` above fair. Each play is priced again right before its order. The picks are logged as the page's Plays, at Novig's price plus fee (`at_lock.pick`, then `track-v2-plays.mjs --novig-picks`), and the live bot buys from those same Plays when Novig is still inside that limit. The picks live in `novig/bot_dry_ledger.json`, so a slot stays taken across polls; the bot's loss stop and kill switch stop bets, not picks. Untested rule: 75-43, +18.0% ROI on stored Novig prices Oct 30 to Dec 21 (95% range -5% to +39%), 76-53 and +9.0% with the current model's numbers. The page's rule starts at `NBA_BEST_PRICE_SINCE` in `sharp-money/v2/gates.js`.

Everywhere else (a run on your own computer), and with `"pick": "page"`:

Same plays as the Polymarket bot, from the same code (`scripts/polymarket_bot`: `play_set`, `feed`, `preset7`; nothing is copied). Only plays in the **official NBA Plays set** trade (the page's own `heldBack` and `capOut`, through node and `sharp-money/v2/gates.js`; if node cannot compute the set, nothing trades). Triggers: `m6_edge` and `preset7` only, with the `nba/scripts/preset7_config.py` caps and ranking. `rule_c` and `reb_a` were retired 2026-12-19: their config keys stay but are disabled and never trade, even if a file enables them. Retired rules never trade.

Novig lists every NBA prop stat Vault has a play for: pts, reb, ast, 3pm, pra, pr, pa, ra, stl, blk (`POINTS`, `REBOUNDS`, `ASSISTS`, `THREE_POINTERS_MADE`, `POINTS_REBOUNDS_ASSISTS`, `POINTS_REBOUNDS`, `POINTS_ASSISTS`, `REBOUNDS_ASSISTS`, `STEALS`, `BLOCKS`). Over at line L buys the OVER outcome of the strike-L market, Under buys UNDER. The market is found by game start time, normalised player name, stat and strike equal to the play's line. Zero or more than one match: skip. An empty or one-sided book: skip.

## The price rule

**Dec 22, 2026 only.** If a pick pass finds nothing inside the limit, the qualifier closest to fair is picked, up to 10 points over fair (`FIRST_ORDER_NIGHTS` in `engine.py`), one at a time, until a live bet fills that night. It proves live orders work; it is not a rule with an edge.

**Buffer.** `fair_buffer` is 0.01: the bot may pay up to 1 point over fair, fee included (owner's request, 2026-12-22). Games go in tip order, closest to fair first within a poll. A play over fair uses a slot, so it can shut out a better price that shows up at a later poll or in a later game. Set it to 0 for the strict rule; 0.05 is the most it accepts, and a bad value means 0. The test behind the size is in `docs/novig-fair-buffer-2026-12-22.md`.

Buy only while **best ask + modelled fee is at or under the play's stored model fair plus `fair_buffer`** (`first.fair` on the recorder's list, for both rules; else `first.m6Fair`), by the owner's decision on 2026-12-21: on the first live night Novig was above the logged sportsbook price on every play, so the old rule bought nothing. A play with no stored fair keeps the old ceiling, the probability it was logged at. Each row records `p_ceiling` and `ceiling_src` (`fair` or `logged`). This rule is untested: a fill above the logged price does worse than the record. The ask on an outcome is 1 minus the best bid on the other outcome. No new threshold.

- **Fee.** Read per market from `market.fee.preGame.coefficient`; `null` means pre-game fills are not charged. The fee is `coefficient x p x (1 - p)`. Only if a market has no fee object at all does the bot use 0.03, the documented pre-game game-line coefficient. No taker rebate is assumed (the program is tiered by 30-day volume). Orders are placed before the game, so the live coefficient does not apply; the bot places nothing within 2 minutes of the tip (plays lock from about T-15 to T-5).
- **Units.** A contract pays **1 cent**, so a $10 unit at 0.50 is 2,000 contracts, and dollars = price x contracts / 100. The Polymarket bot's contracts pay $1; the sizing here is rescaled, not copied.
- **Order.** `POST /v3/orders` with `{outcomeId, price, qty, tif: "IOC", clientId}`. The price is snapped down to Novig's grid (0.001 steps to 0.050, 0.005 to 0.945, 0.001 above), so it never pays more than the rule allows. IOC: it takes what is there at or under the limit and cancels the rest, so nothing rests on the book.
- **Why not rest an order (GTC) below the ask.** Different from the Polymarket bot only in venue mechanics, not in rule. A resting order can fill after the book moves and after the play's window; the bot confirms an order once, right after it is sent (see below), so a later fill could be missed. IOC keeps one pass, one answer.
- **Public reads go to the same host as the orders.** Paper and Production have different event and outcome ids.

## Sizing and caps

Flat 1u = bankroll x 1% (`$1,000 x 1% = $10`, held fixed in dollars). Caps in units, as the Polymarket bot: 1u per play, 1u per market, 10u per night and 10u open (every official play: 10 a night across M6 Edge and 7 Presets), 3u daily loss stop (24 hours). Configuration, not fitted.

## Safety rails

- **One order per (player, stat, line, side), across runs.** Novig's `clientId` is **not** an idempotency key (the exchange never checks it for uniqueness, so a replay places a second order). The ledger (`novig-bot/state/ledger.json`, local and git-ignored) is the only guard: a row for that prop blocks another order in that mode, even under a new play id. A definite refusal (4xx) is retried up to `max_attempts_per_play` times; anything unclear (a timeout, a 5xx, or a 201 that could not be confirmed) blocks the prop until it is confirmed or a person looks. A confirmed order that filled nothing (Novig rejects an IOC that matches nothing) frees the prop, so a later run may try again, up to the same `max_attempts_per_play`.
- Dry rows never block or count against live rows.
- **Before every live order the bot asks Novig** whether this outcome already has fills on the account (`GET /v3/portfolio/fills?outcome=`). Fills the ledger does not know about (a lost commit on the recorder) are recorded as an unconfirmed row and nothing is placed. If that read fails, nothing is placed.
- **Novig's location check is read every live pass** (`GET /v3/account/geolocation`). If a placement would answer 451 (`GEOLOCATION_EXPIRED` and the like), no order goes out that pass. A key has no location of its own: it uses the account's newest device check, so open the Novig app in a permitted state (not Arizona, Michigan or Nevada, no VPN) at least every 3 days. The run log warns when the pass has under 24 hours left.
- The kill switch is read again before every order.
- A 201 from `/v3/orders` means **queued, not filled**, so the bot then **confirms** the order with two signed reads (GETs only, nothing can be placed or cancelled by them):
  1. `GET /v3/orders/{id}` until the status is final: `FILLED`, `CANCELED` (an IOC that filled part and cancelled the rest) or `REJECTED` (filled nothing). It looks up to 8 times, half a second apart.
  2. `GET /v3/portfolio/fills?order={id}`, read twice, which must agree, since the fills list can trail the status. Contracts filled, price paid (`100 x cost / qty`) and the fee charged come from these rows, so the ledger holds the real fill, not the planned one.
  A `FILLED` order must show its whole size in fills, and no order may show more than it asked for. If anything is unclear (a read fails, the status is not final yet, the two reads disagree), the row stays `unconfirmed`: counted as fully filled at its limit price for the caps, the loss stop and settlement. That overstates cost and loss, never understates it. **Every later run (and `report`, when keys are set) looks at unconfirmed orders again** with one status read each, before it settles anything or checks a cap. The Plays tab shows a confirmed row as filled or no fill, and an unconfirmed one as order sent.

## Live from the NBA recorder (no computer needed)

**One step, from the Plays tab:** start the local bot (`bash novig-bot/serve.sh`), open Connect Novig, pick **Live trading (api.novig.com)**, paste the key, tick the box and press Connect and go live. The local bot checks the key with Novig, then sets everything below through the GitHub CLI signed in on this computer (`scripts/novig_bot/arm.py`: secrets on stdin, `NOVIG_LIVE=1` last). **Turn off live** sets `NOVIG_LIVE=0` and deletes both secrets; **Disconnect** does that and also removes the key from this computer. Your computer only needs to be on for that click.

The recorder (`.github/workflows/nba-snapshots.yml`) runs the bot seconds after each T-15 lock poll (`scripts/novig_bot/at_lock.py`). It stays dry unless **all** of these are set (the modal sets them; `NOVIG_LIVE=1` stands in for `live_allowed` on the recorder):

1. Repository secrets `NOVIG_KEY_ID` (the trading key's id) and `NOVIG_KEY_PEM` (its private key, the whole PEM text). Use a trading-only subaccount key with a small funded balance: the repo is public, so anyone who can change a workflow on `main` could read a secret.
2. Repository variable `NOVIG_ALLOW_PRODUCTION` = `1` (real money).
3. Repository variable `NOVIG_LIVE` = `1` (the on switch; set it back to anything else to go dry again).

**On/off and 1u, read every lock poll:** the switches above are read once, when a recorder run starts (up to about 5.5 hours earlier). So the recorder also reads `novig/settings.json` on `nba-data` (`{"live": true, "unit_usd": 5}`) before every pass, and places no live order unless it says `live: true`; a missing or unreadable file also means no live orders. The local bot writes it through `gh`: Connect (live on, with the page's 1u), the page's **1u = $** box (`POST /unit`, 1 to 100 dollars; every cap scales with it), and Turn off live / Disconnect (live off, written before the variables and secrets are removed).

**1u from any device:** signed in to Vault with the owner's Google account, the 1u box also saves `{unit_usd, t}` to Firestore `botSettings/novig` (write: owner only, 1 to 100 dollars; read: public, see `firestore.rules`). The recorder reads it over Firestore REST before every pass, and whichever of it and `novig/settings.json` was saved last sets the unit. On/off stays in the settings file.

To stop a running recorder, press Turn off live (`novig/settings.json`, read before every pass and again before every order). Repository variable `NOVIG_BOT_KILL` = `1` is read once, when a recorder run starts, so it only stops the next run.

Any 451, or a 423 on the account, stops every signed call for the rest of that recorder run (`blocked` in the live ledger): Novig locks accounts whose client keeps retrying a 451. It resumes in the next run, or after live is turned off and on. Novig's docs also say not to trade from a hosted runner's rotating addresses: some GitHub runners are in Arizona, a restricted state. The lasting fix is a fixed US address. Live rows go to `novig/bot_live_ledger.json` on `nba-data`, dry rows to `novig/bot_dry_ledger.json`. The run log prints `novig LIVE: N orders, M skips` or `novig dry: ...` after each lock poll.

## Known limits

- The live path has not been run against the exchange (no keys here). The body and signing follow docs.novig.com and are covered by tests with the network mocked.
- Confirmation polls the REST routes, not the private stream. An order that never reaches a final status within a few seconds is looked at again on the next run, not sooner. The order and fills response shapes follow docs.novig.com and are covered by tests with the network mocked; they have not been checked against a real fill.
- Prices are not the sportsbook prices the record was graded at; the price rule protects against that and will skip plays. A dry run shows how many.
- Sharp money stays context only. This bot trades the rules above, never a wallet or a line move.

## Show it on the Plays tab

`serve` is the Novig twin of the Polymarket bot's: read only, binds 127.0.0.1:8766, readable from vaultfantasy.com and local dev sites only (`--origin` adds one). `/state` returns the mode (dry-run, paper, live), whether keys are set (a yes or no, never the id or path), the kill switch, last run, balances, the bot's plays and skips. Balances are dollars read with read-only calls (`GET /v3/account/subaccounts/{keyId}/balance`, falling back to `/v3/account/balance` for a management key, `/v3/account/positions`, `/v3/orders?status=OPEN`, `/v3/portfolio/fills`), cached 30 s. Without keys, or if a read fails, balances say "not connected". Equity is cash plus positions marked at the last trade price. Daily P&L is the bot's own settled plays in the last 24 h. The production host is not read unless `NOVIG_ALLOW_PRODUCTION=1`. Nothing is published to the repo, and the page never takes a key.

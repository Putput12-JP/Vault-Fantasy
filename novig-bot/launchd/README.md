# Novig bot dry-run schedule (launchd)

Runs `python3 -m scripts.novig_bot` in **dry run** every 2 minutes from 11 AM to midnight Central, so the bot sees each NBA play in the few minutes between its lock and the tip. Your Mac only, your user only, with no GitHub workflow: a scheduled job in GitHub would need your Novig key there one day, and this one never will.

```bash
novig-bot/launchd/install.sh              # install, or update the bot code to origin/main and restart
novig-bot/launchd/install.sh uninstall    # stop and remove the job (the ledger is kept)
tail -f ~/Library/Logs/novig-bot-dry.log  # what each run did
python3 -m scripts.novig_bot report --state ~/.config/vault-novig-bot/state/ledger.json
```

## It cannot place an order

`run-dry.sh` never passes `--live` and clears `NOVIG_KEY_ID`, `NOVIG_KEY_PATH` and `NOVIG_ALLOW_PRODUCTION` before it starts, so no order can go out, whatever `novig-bot/config.json` or your shell says. A live schedule would be a separate job, after the dry log has been read.

## What it reads

- **Prices:** Novig's public **production** books (`NOVIG_HOST=https://api.novig.com`), keyless. The bot's default host is the paper exchange, whose books are empty, so a paper dry run would skip every play with "no ask". Every row in this ledger is "would have bought at this real price".
- **Plays:** the published `sharp-data/v2_plays.json` (about 870 KB a run, about 330 MB a day at 2 minutes over 13 hours). Outside 11 AM to midnight Central the script exits before downloading.

## Why every 2 minutes

The NBA recorder locks a play when its tip is inside 25 minutes (`nba/scripts/lock_v2_plays.py`, `WINDOW_MIN`) on its 5-minute polls, and the published file updates after that. The bot refuses anything within 10 minutes of tip (`min_minutes_before_start`). That leaves a few minutes per game. `NOVIG_BOT_INTERVAL=180 install.sh` sets a different interval in seconds. launchd never starts a run while the last one is still going.

## Where things live

| What | Where |
|---|---|
| Bot code | `~/.config/vault-novig-bot/repo`, a git worktree of this repo on `origin/main`. Switching branches in your working copy never changes it; only `install.sh` does. launchd jobs also cannot read `~/Desktop` without a privacy grant. |
| Dry-run ledger | `~/.config/vault-novig-bot/state/ledger.json` (one row per player, stat, line and side, logged once) |
| Log | `~/Library/Logs/novig-bot-dry.log` |
| Job | `~/Library/LaunchAgents/com.vault.novig-bot-dry.plist` |

To show these rows on the NBA Plays tab, start the status server on the same ledger: `python3 -m scripts.novig_bot serve --state ~/.config/vault-novig-bot/state/ledger.json`.

## Limits

- Dry rows are never settled (nothing filled), so this measures how often a play finds a Novig price at or under its logged price, and at what size, not profit. Results come from the play's own record.
- The Mac has to be awake. A sleeping Mac skips runs; launchd runs once when it wakes, which may be after the window.

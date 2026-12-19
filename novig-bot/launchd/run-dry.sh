#!/bin/bash
# One dry run of the Novig bot, started by launchd every 2 minutes (com.vault.novig-bot-dry, see README.md here).
#
# DRY RUN ONLY. This script never passes --live and clears every Novig key variable first, so no order can be placed
# whatever the config or your shell says. It reads Novig's public production books (keyless), so the would-buy
# rows use real prices; the bot's default host, the paper exchange, has empty books.
set -u
APP="${NOVIG_BOT_HOME:-$HOME/.config/vault-novig-bot}"

# NBA tips run from about noon to 10 PM Central. Outside 11 AM to midnight there is nothing to lock, so skip the
# 870 KB plays download.
hour=$(TZ=America/Chicago date +%H)
[ "$((10#$hour))" -lt 11 ] && exit 0

export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin       # launchd's PATH has no node; without it the bot trades nothing
unset NOVIG_KEY_ID NOVIG_KEY_PATH NOVIG_ALLOW_PRODUCTION NOVIG_KEY
export NOVIG_HOST=https://api.novig.com                           # public reads only: no key and no --live

cd "$APP/repo" || { echo "no bot checkout at $APP/repo: run novig-bot/launchd/install.sh"; exit 1; }
echo "--- $(TZ=America/Chicago date '+%Y-%m-%d %H:%M:%S %Z') code $(cat "$APP/version" 2>/dev/null)"   # no git here: the git dir is on ~/Desktop
exec python3 -m scripts.novig_bot run --config novig-bot/config.json --state "$APP/state/ledger.json"

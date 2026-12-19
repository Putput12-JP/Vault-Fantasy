#!/bin/bash
# Install, update or remove the Novig bot's dry-run schedule on this Mac (launchd, your user only).
#
#   novig-bot/launchd/install.sh             install, or update the bot code to origin/main and restart the job
#   novig-bot/launchd/install.sh uninstall   stop the job and remove it (the dry-run ledger is kept)
#
# The job runs from its own checkout at ~/.config/vault-novig-bot/repo (a git worktree of this repo on origin/main),
# not from your working copy, so switching branches here never changes what runs. launchd jobs also cannot read
# ~/Desktop without a privacy grant, which is the other reason the code lives under ~/.config. The code only changes
# when you run this script again.
set -euo pipefail
LABEL=com.vault.novig-bot-dry
APP="$HOME/.config/vault-novig-bot"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/novig-bot-dry.log"
INTERVAL="${NOVIG_BOT_INTERVAL:-120}"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(git -C "$HERE" rev-parse --show-toplevel)"
DOMAIN="gui/$(id -u)"

if [ "${1:-}" = "uninstall" ]; then
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "removed $LABEL. The dry-run ledger stays at $APP/state/ledger.json; the checkout at $APP/repo"
  echo "can be removed with: git -C \"$REPO\" worktree remove --force \"$APP/repo\""
  exit 0
fi

mkdir -p "$APP/state" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
chmod 700 "$APP" "$APP/state"
git -C "$REPO" fetch -q origin main
if [ -e "$APP/repo/.git" ]; then
  git -C "$APP/repo" checkout -q --detach origin/main
else
  git -C "$REPO" worktree add -q --detach "$APP/repo" origin/main
fi
install -m 755 "$HERE/run-dry.sh" "$APP/run-dry.sh"
git -C "$APP/repo" rev-parse --short HEAD > "$APP/version"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$APP/run-dry.sh</string></array>
<key>WorkingDirectory</key><string>$APP</string>
<key>StartInterval</key><integer>$INTERVAL</integer>
<key>RunAtLoad</key><true/>
<key>ProcessType</key><string>Background</string>
<key>StandardOutPath</key><string>$LOG</string>
<key>StandardErrorPath</key><string>$LOG</string>
</dict></plist>
EOF
plutil -lint -s "$PLIST"
launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
launchctl bootstrap "$DOMAIN" "$PLIST"
echo "installed $LABEL: dry run every ${INTERVAL}s, 11 AM to midnight Central"
echo "  code   $APP/repo at $(git -C "$APP/repo" rev-parse --short HEAD)"
echo "  ledger $APP/state/ledger.json"
echo "  log    $LOG"

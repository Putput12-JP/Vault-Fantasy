#!/bin/bash
# Start the local Novig bot (the Connect Novig modal talks to it) with a Python that has
# the "cryptography" package. Builds that Python once in ~/.config/vault-novig-bot/venv.
set -euo pipefail
cd "$(dirname "$0")/.."
V="$HOME/.config/vault-novig-bot/venv"
if ! "$V/bin/python" -c 'import cryptography, requests' 2>/dev/null; then
  echo "Setting up the bot's Python (one time)..."
  python3 -m venv "$V"
  "$V/bin/python" -m pip install -q --disable-pip-version-check cryptography requests
fi
exec "$V/bin/python" -m scripts.novig_bot serve "$@"

#!/bin/sh
# Orange Dots - macOS. Double-click this file in Finder.
# Connects to mempool.space by default; switch to "My node" in the page.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required: https://www.python.org/downloads/macos/"
  echo "Or download the standalone macOS app from the GitHub Releases page."
  read -r _
  exit 1
fi
exec python3 server.py --node "${NODE_URL:-http://umbrel.local:3006}"

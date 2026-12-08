#!/bin/sh
# Orange Dots - Linux (and macOS from a terminal).
# Usage: ./start.sh [node-url]   (default http://umbrel.local:3006)
# Connects to mempool.space by default; switch to "My node" in the page.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required (e.g. sudo apt install python3), or use the standalone binary from GitHub Releases."
  exit 1
fi
exec python3 server.py --node "${1:-${NODE_URL:-http://umbrel.local:3006}}"

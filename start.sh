#!/bin/sh
# Orange Dots - desktop. Usage: ./start.sh [node-url]   (default http://umbrel.local:3006)
# Connects to mempool.space by default; switch to "My node" in the page.
cd "$(dirname "$0")"
exec python3 server.py --node "${1:-${NODE_URL:-http://umbrel.local:3006}}"

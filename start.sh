#!/bin/sh
# Usage: ./start.sh [mempool-url]   (default http://umbrel.local:3006)
cd "$(dirname "$0")"
exec python3 server.py --mempool "${1:-${MEMPOOL_URL:-http://umbrel.local:3006}}"

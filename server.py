"""Orange Dots - local server.

Serves the web app from ./app and forwards a small allow-list of read-only
mempool API calls, so the browser avoids CORS. Python standard library only.

Data sources for mainnet:
  public  a public mempool instance (default https://mempool.space). Easiest, but that
          service sees the addresses you look up.
  node    your own mempool (e.g. the Umbrel app). Nothing leaves your network.
Test networks (testnet4, signet, testnet3) always use public instances: test coins are worthless.

Configuration (flags or environment variables):
  --sources         / SOURCES            "public,node" (desktop) or "node" (Umbrel)   default public,node
  --default-source  / DEFAULT_SOURCE     source selected on first visit               default: first in SOURCES
  --node            / NODE_URL           your mempool                                  default http://umbrel.local:3006
  --node-explorer   / NODE_EXPLORER_URL  base URL for tx links on your node ("auto" = same host, port 3006)
  --public          / PUBLIC_URL         public mempool                                default https://mempool.space
  --testnets        / TESTNETS           "true" or "false"                             default true
  --host            / HOST               bind address                                  default 127.0.0.1
  --port            / PORT               port                                          default 8735
"""
import argparse
import http.server
import json
import os
import re
import socketserver
import sys
import urllib.error
import urllib.request
import webbrowser

# When packaged as a standalone executable (PyInstaller), the app files live in a temp dir.
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(BASE_DIR, "app")

ADDRESS = r"address/[a-zA-Z0-9]{14,90}/txs(/chain/[0-9a-f]{64})?"
PRICES = r"v1/prices|v1/historical-price\?currency=[A-Z]{3}(&timestamp=\d{1,12})?"
ROUTE = re.compile(r"^/api/(?P<src>[a-z0-9]+)/(?P<rest>.+)$")

# Content-Security-Policy: the page may only connect to this server (connect-src 'self'), so
# neither the descriptor nor any address can be sent anywhere else from the browser.
# With the vendored build (Docker image, desktop executables) nothing at all is loaded from
# the internet. Running from source without `npm run build`, jsDelivr is allowed only to load
# the pinned JS libraries (scripts, never data).
VENDORED = os.path.isfile(os.path.join(APP_DIR, "vendor", "bip32.js"))
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'" + ("" if VENDORED else " https://cdn.jsdelivr.net"),
    "style-src 'self' 'unsafe-inline'",
    "font-src 'self'",
    "img-src 'self' data:",
    "connect-src 'self'",
    "form-action 'none'",
    "frame-ancestors 'self'",
    "object-src 'none'",
    "base-uri 'none'",
])


def make_handler(bases, explorers, client_config):
    """bases: source -> mempool base URL. Only these sources are reachable."""

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=APP_DIR, **kw)

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            if not self.path.startswith("/api/") and self.path != "/config.json":
                self.send_header("Cache-Control", "no-cache")  # always revalidate after an update
            super().end_headers()

        def do_GET(self):
            if self.path == "/config.json":
                return self.reply(200, json.dumps(client_config).encode(), "application/json")
            m = ROUTE.match(self.path)
            if self.path.startswith("/api/"):
                if not m or m["src"] not in bases:
                    return self.reply(403, b"Source not allowed", "text/plain")
                allowed = ADDRESS if m["src"] not in ("public", "node") else f"{ADDRESS}|{PRICES}"
                if not re.fullmatch(allowed, m["rest"]):
                    return self.reply(403, b"Endpoint not allowed", "text/plain")
                return self.forward(bases[m["src"]], "/api/" + m["rest"])
            return super().do_GET()

        def reply(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def forward(self, base, path):
            req = urllib.request.Request(base.rstrip("/") + path, headers={"User-Agent": "orange-dots"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    self.reply(r.status, r.read(), r.headers.get("Content-Type", "application/json"))
            except urllib.error.HTTPError as e:
                self.reply(e.code, e.read(), "text/plain")
            except Exception as e:  # node down, name not resolving, ...
                self.reply(502, f"Cannot reach {base}: {e}".encode(), "text/plain; charset=utf-8")

        def log_message(self, fmt, *args):
            pass  # never print addresses to the console

    return Handler


def main():
    env = os.environ.get
    p = argparse.ArgumentParser(description="Orange Dots local server")
    p.add_argument("--sources", default=env("SOURCES", "public,node"))
    p.add_argument("--default-source", default=env("DEFAULT_SOURCE"))
    p.add_argument("--node", default=env("NODE_URL") or env("MEMPOOL_URL") or "http://umbrel.local:3006")
    p.add_argument("--node-explorer", default=env("NODE_EXPLORER_URL"))
    p.add_argument("--public", default=env("PUBLIC_URL", "https://mempool.space"))
    p.add_argument("--testnets", default=env("TESTNETS", "true"))
    p.add_argument("--host", default=env("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(env("PORT", "8735")))
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()

    sources = [s.strip() for s in a.sources.split(",") if s.strip() in ("public", "node")]
    if not sources:
        p.error("--sources must contain 'public' and/or 'node'")
    default = a.default_source if a.default_source in sources else sources[0]
    public = a.public.rstrip("/")

    bases, explorers = {}, {}
    if "public" in sources:
        bases["public"], explorers["public"] = public, public
    if "node" in sources:
        bases["node"], explorers["node"] = a.node, a.node_explorer or a.node
    nets = []
    if a.testnets.lower() in ("1", "true", "yes", "on"):
        for net in ("testnet4", "signet", "testnet"):
            url = env(f"{net.upper()}_URL" if net != "testnet" else "TESTNET3_URL", f"https://mempool.space/{net}")
            bases[net] = explorers[net] = url
            nets.append(net)

    client_config = {
        "sources": sources,
        "defaultSource": default,
        "testnets": nets,
        "explorers": explorers,
        "nodeUrl": a.node if "node" in sources else None,
        "publicUrl": public if "public" in sources else None,
    }

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    with socketserver.ThreadingTCPServer((a.host, a.port), make_handler(bases, explorers, client_config)) as srv:
        url = f"http://{'127.0.0.1' if a.host in ('0.0.0.0', '') else a.host}:{a.port}/"
        print(f"Orange Dots on {url}")
        print(f"  sources: {', '.join(sources)} (default {default})")
        if "node" in sources:
            print(f"  node:    {a.node}")
        print("Ctrl+C to stop.")
        if not a.no_browser:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

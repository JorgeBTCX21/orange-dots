"""Entry Points - local server.

Serves the web app from ./app and forwards a small allow-list of read-only
mempool API calls to your own node, so the browser avoids CORS and your
descriptor never leaves your network. Python standard library only.

Configuration (flags or environment variables):
    --mempool  / MEMPOOL_URL   your mempool instance   (default http://umbrel.local:3006)
    --explorer / EXPLORER_URL  base URL for tx links    (default: same as MEMPOOL_URL)
    --host     / HOST          bind address             (default 127.0.0.1)
    --port     / PORT          port                     (default 8735)
"""
import argparse
import http.server
import json
import os
import re
import socketserver
import urllib.error
import urllib.request
import webbrowser

APP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app")

# Only these read-only endpoints are forwarded: the server is not an open proxy.
# Mainnet goes to your node; test networks (worthless coins, for practice) to public instances.
ADDRESS = r"/address/[a-zA-Z0-9]{14,90}/txs(/chain/[0-9a-f]{64})?$"
ALLOWED = [
    re.compile(r"^/api" + ADDRESS),
    re.compile(r"^/(testnet4|signet|testnet)/api" + ADDRESS),
    re.compile(r"^/api/v1/prices$"),
    re.compile(r"^/api/v1/historical-price\?currency=[A-Z]{3}(&timestamp=\d{1,12})?$"),
]
TEST_NETWORKS = {
    "testnet4": os.environ.get("TESTNET4_URL", "https://mempool.space/testnet4"),
    "signet": os.environ.get("SIGNET_URL", "https://mempool.space/signet"),
    "testnet": os.environ.get("TESTNET3_URL", "https://mempool.space/testnet"),
}


# The page may only talk to this server. jsDelivr is allowed solely as a fallback when the
# vendored libraries are missing (running from source without `npm run build`).
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://cdn.jsdelivr.net",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data:",
    "connect-src 'self' https://cdn.jsdelivr.net",
    "object-src 'none'",
    "base-uri 'none'",
])


def make_handler(mempool, explorer):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=APP_DIR, **kw)

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            super().end_headers()

        def do_GET(self):
            if self.path == "/config.json":
                cfg = {"explorer": explorer, "networks": TEST_NETWORKS}
                return self.reply(200, json.dumps(cfg).encode(), "application/json")
            net = self.path.split("/")[1]
            if self.path.startswith("/api/") or (net in TEST_NETWORKS and self.path.startswith(f"/{net}/api/")):
                if not any(p.match(self.path) for p in ALLOWED):
                    return self.reply(403, b"Endpoint not allowed", "text/plain")
                if net in TEST_NETWORKS:
                    return self.forward(TEST_NETWORKS[net], self.path[len(net) + 1:])
                return self.forward(mempool, self.path)
            return super().do_GET()

        def reply(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def forward(self, base, path):
            req = urllib.request.Request(base.rstrip("/") + path, headers={"User-Agent": "entry-points"})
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
    p = argparse.ArgumentParser(description="Entry Points local server")
    p.add_argument("--mempool", default=env("MEMPOOL_URL", "http://umbrel.local:3006"))
    p.add_argument("--explorer", default=env("EXPLORER_URL"))
    p.add_argument("--host", default=env("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(env("PORT", "8735")))
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    with socketserver.ThreadingTCPServer((a.host, a.port), make_handler(a.mempool, a.explorer or a.mempool)) as srv:
        url = f"http://{'127.0.0.1' if a.host in ('0.0.0.0', '') else a.host}:{a.port}/"
        print(f"Entry Points on {url}  ->  mempool: {a.mempool}")
        print("Ctrl+C to stop.")
        if not a.no_browser:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

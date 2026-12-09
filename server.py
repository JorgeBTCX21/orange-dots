"""Orange Dots - local server.

Serves the web app from ./app and forwards a small allow-list of read-only
mempool API calls, so the browser avoids CORS. Python standard library only.

Data sources for mainnet:
  public  a public mempool instance (default https://mempool.space). Easiest, but that
          service sees the addresses you look up.
  node    your own mempool (e.g. the Umbrel app). Nothing leaves your network.
  electrum  your own Electrum server (Fulcrum, Electrs). Addresses are looked up there; prices
          and transaction links still come from a mempool (yours or the public one), and
          those requests carry no address.
Test networks (testnet4, signet, testnet3) always use public instances: test coins are worthless.

Configuration (flags or environment variables):
  --sources         / SOURCES            "public,node,electrum" (desktop) or "node"   default public,node,electrum
  --default-source  / DEFAULT_SOURCE     source selected on first visit               default: first in SOURCES
  --node            / NODE_URL           your mempool                                  default http://umbrel.local:3006
  --node-fixed      / NODE_FIXED         "true": the page cannot change your mempool   default false
  --node-explorer   / NODE_EXPLORER_URL  base URL for tx links on your node ("auto" = same host, port 3006)
  --public          / PUBLIC_URL         public mempool                                default https://mempool.space
  --electrum        / ELECTRUM_URL       Electrum server, tcp://host:port or ssl://...  default tcp://umbrel.local:50001
  --electrum-fixed  / ELECTRUM_FIXED     "true": the page cannot change the server      default false
  --testnets        / TESTNETS           "true" or "false"                             default true
  --host            / HOST               bind address                                  default 127.0.0.1
  --port            / PORT               port                                          default 8735
"""
import argparse
import urllib.parse
import http.server
import json
import os
import re
import socketserver
import sys
import urllib.error
import urllib.request
import webbrowser

import electrum

# When packaged as a standalone executable (PyInstaller), the app files live in a temp dir.
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(BASE_DIR, "app")

ADDRESS = r"address/[a-zA-Z0-9]{14,90}/txs(/chain/[0-9a-f]{64})?"
PRICES = r"v1/prices|v1/historical-price\?currency=[A-Z]{3}(&timestamp=\d{1,12})?"
ROUTE = re.compile(r"^/api/(?P<src>[a-z0-9]+)/(?P<rest>.+)$")
# Your mempool as typed in the page: http(s)://host-or-IP[:port], nothing else.
NODE_URL = re.compile(r"^https?://([A-Za-z0-9.\-]{1,253}|\[[0-9A-Fa-f:]{2,45}\])(:\d{1,5})?/?$")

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


def make_handler(bases, explorers, client_config, electrum_cfg=None, node_editable=False):
    """bases: source -> mempool base URL. Only these sources are reachable.
    electrum_cfg: {"url": default server, "fixed": bool} when the Electrum source is enabled.
    node_editable: the page may point the "node" source at another mempool (desktop)."""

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
            if m and m["src"] == "electrum":
                return self.electrum(m["rest"])
            if self.path.startswith("/api/"):
                if not m or m["src"] not in bases:
                    return self.reply(403, b"Source not allowed", "text/plain")
                allowed = ADDRESS if m["src"] not in ("public", "node") else f"{ADDRESS}|{PRICES}"
                if not re.fullmatch(allowed, m["rest"]):
                    return self.reply(403, b"Endpoint not allowed", "text/plain")
                base = bases[m["src"]]
                # The page can send the address of your mempool (e.g. its Tailscale IP). It
                # travels in a custom header, which other websites cannot add (no CORS).
                typed = self.headers.get("X-Node-Url")
                if m["src"] == "node" and typed and node_editable:
                    if not NODE_URL.match(typed):
                        return self.reply(400, b"Your mempool must look like http://host:port", "text/plain")
                    base = typed.rstrip("/")
                return self.forward(base, "/api/" + m["rest"])
            return super().do_GET()

        def electrum(self, rest):
            if not electrum_cfg:
                return self.reply(403, b"Source not allowed", "text/plain")
            # A custom header cannot be sent cross-site without a CORS preflight, which this
            # server never grants: other web pages cannot make it connect anywhere.
            if self.headers.get("X-Orange-Dots") != "1":
                return self.reply(403, b"Missing header", "text/plain")
            path, _, query = rest.partition("?")
            am = re.fullmatch(ADDRESS, path)
            if not am:
                return self.reply(403, b"Endpoint not allowed", "text/plain")
            if am.group(1):  # "next page": the Electrum answer already holds the whole history
                return self.reply(200, b"[]", "application/json")
            url = electrum_cfg["url"]
            srv = urllib.parse.parse_qs(query).get("srv", [None])[0]
            if srv and not electrum_cfg["fixed"]:
                url = srv
            if not url or not electrum.URL.match(url):
                return self.reply(400, b"Set your Electrum server as tcp://host:port or ssl://host:port", "text/plain")
            addr = path.split("/")[1]
            try:
                body = json.dumps(electrum.address_txs(url, addr)).encode()
            except ValueError as e:
                return self.reply(400, str(e).encode(), "text/plain; charset=utf-8")
            except Exception as e:  # server down, wrong port, TLS on a plain port, ...
                msg = f"Cannot use the Electrum server {url}: {e or type(e).__name__}"
                if "WRONG_VERSION_NUMBER" in str(e):
                    msg += " (this port does not use SSL: choose TCP)"
                return self.reply(502, msg.encode(), "text/plain; charset=utf-8")
            return self.reply(200, body, "application/json")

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
    p.add_argument("--sources", default=env("SOURCES", "public,node,electrum"))
    p.add_argument("--default-source", default=env("DEFAULT_SOURCE"))
    p.add_argument("--node", default=env("NODE_URL") or env("MEMPOOL_URL") or "http://umbrel.local:3006")
    p.add_argument("--node-explorer", default=env("NODE_EXPLORER_URL"))
    p.add_argument("--node-fixed", default=env("NODE_FIXED", "false"))
    p.add_argument("--public", default=env("PUBLIC_URL", "https://mempool.space"))
    p.add_argument("--electrum", default=env("ELECTRUM_URL", "tcp://umbrel.local:50001"))
    p.add_argument("--electrum-fixed", default=env("ELECTRUM_FIXED", "false"))
    p.add_argument("--testnets", default=env("TESTNETS", "true"))
    p.add_argument("--host", default=env("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(env("PORT", "8735")))
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()

    sources = [s.strip() for s in a.sources.split(",") if s.strip() in ("public", "node", "electrum")]
    if not any(s in sources for s in ("public", "node")):
        p.error("--sources must contain 'public' and/or 'node' (prices always come from a mempool)")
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

    node_fixed = a.node_fixed.lower() in ("1", "true", "yes", "on")
    electrum_cfg = None
    if "electrum" in sources:
        if a.electrum and not electrum.URL.match(a.electrum):
            p.error("--electrum must look like tcp://host:port or ssl://host:port")
        electrum_cfg = {"url": a.electrum, "fixed": a.electrum_fixed.lower() in ("1", "true", "yes", "on")}

    client_config = {
        "sources": sources,
        "defaultSource": default,
        "testnets": nets,
        "explorers": explorers,
        "nodeUrl": a.node if "node" in sources else None,
        "nodeFixed": node_fixed,
        "publicUrl": public if "public" in sources else None,
        "electrum": electrum_cfg,
    }

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    with socketserver.ThreadingTCPServer((a.host, a.port), make_handler(bases, explorers, client_config, electrum_cfg, not node_fixed)) as srv:
        url = f"http://{'127.0.0.1' if a.host in ('0.0.0.0', '') else a.host}:{a.port}/"
        print(f"Orange Dots on {url}")
        print(f"  sources: {', '.join(sources)} (default {default})")
        if "node" in sources:
            print(f"  node:    {a.node}")
        if electrum_cfg:
            print(f"  electrum: {a.electrum}" + (" (fixed)" if electrum_cfg["fixed"] else ""))
        print("Ctrl+C to stop.")
        if not a.no_browser:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

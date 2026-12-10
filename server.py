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
                                         (an incomplete URL such as "tcp://:" turns the source off: on
                                         Umbrel, when neither Fulcrum nor Electrs is installed)
  --electrum-fixed  / ELECTRUM_FIXED     "true": the page cannot change the server      default false
  --testnets        / TESTNETS           "true" or "false"                             default true
  --tor             / TOR                "auto" (offer it in the page), "always", "false" default auto
                                         "always": every request to mempool.space (public source and
                                         test networks) goes through Tor, never directly (Umbrel)
  --tor-proxy       / TOR_PROXY          Tor SOCKS proxy, host:port                     default: finds 9150 or 9050
  --allowed-hosts   / ALLOWED_HOSTS      extra Host names accepted ("*" = any)           default: only local names
  --password        / APP_PASSWORD       password to open the app (fixed: the page cannot change it)
  --auth-file       / AUTH_FILE          where a password set in the page is kept (as a hash)
                                         default: your settings folder (Docker: /data/auth.json)
  --host            / HOST               bind address                                  default 127.0.0.1
  --port            / PORT               port                                          default 8735
"""
import argparse
import urllib.parse
import http.server
import json
import os
import re
import select
import socket
import socketserver
import sys
import webbrowser

import auth
import direct
import electrum
import tor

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
# Nothing at all is loaded from the internet: the libraries and fonts are in app/vendor.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "font-src 'self'",
    "img-src 'self' data:",
    "connect-src 'self'",
    "form-action 'none'",
    "frame-ancestors 'self'",
    "object-src 'none'",
    "base-uri 'none'",
])


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Files the login page needs before you are logged in. Nothing here reveals your setup.
LOGIN_FONT = re.compile(r"/vendor/fonts/[A-Za-z0-9-]+\.woff2")
LOGIN_FILES = {"/login.html", "/login.js", "/styles.css", "/theme.js", "/icon.svg", "/vendor/fonts.css"}
TEST_ONION_PATHS = {"testnet4": "/testnet4", "signet": "/signet", "testnet": "/testnet"}


def host_name(header):
    """Host header without the port: "localhost:8735" -> "localhost", "[::1]:8735" -> "::1"."""
    h = (header or "").strip().lower()
    if h.startswith("["):
        return h[1:h.find("]")] if "]" in h else ""
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def make_handler(bases, explorers, client_config, electrum_cfg=None, node_editable=False,
                 allowed_hosts=None, tor_cfg=None, gate=None):
    """bases: source -> mempool base URL. Only these sources are reachable.
    electrum_cfg: {"url": default server, "fixed": bool} when the Electrum source is enabled.
    node_editable: the page may point the "node" source at another mempool (desktop).
    allowed_hosts: Host names accepted besides the local ones; {"*"} accepts any.
    tor_cfg: {"proxy": "host:port" or None, "always": bool} when requests may go through Tor;
             "always" sends every mempool.space request through it, whatever the page asks.
    gate: an auth.Auth; when it holds a password, everything but the login page needs a session."""
    hosts = LOCAL_HOSTS | {h.lower() for h in (allowed_hosts or ())}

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
            # DNS rebinding: a website that points its own name at 127.0.0.1 would reach this
            # server with its name in the Host header. Only local names (or the ones set in
            # ALLOWED_HOSTS) are served.
            if "*" not in hosts and host_name(self.headers.get("Host")) not in hosts:
                return self.reply(421, b"Unknown host", "text/plain")
            path = urllib.parse.urlsplit(self.path).path
            logged_in = self.logged_in()
            if not logged_in and path not in LOGIN_FILES and not LOGIN_FONT.fullmatch(path):
                if path.startswith(("/api/", "/auth/")) or path in ("/config.json", "/tor-status"):
                    return self.reply(401, b"Login required", "text/plain")
                return self.redirect("/login.html")
            if path == "/login.html" and logged_in:
                return self.redirect("/")
            if path == "/auth/status":
                if self.headers.get("X-Orange-Dots") != "1":
                    return self.reply(403, b"Missing header", "text/plain")
                return self.json(200, self.auth_status())
            if self.path == "/config.json":
                return self.reply(200, json.dumps(client_config).encode(), "application/json")
            if self.path.startswith("/api/") or self.path == "/tor-status":
                # A custom header cannot be sent cross-site without a CORS preflight, which
                # this server never grants: other web pages cannot use it to fetch anything.
                if self.headers.get("X-Orange-Dots") != "1":
                    return self.reply(403, b"Missing header", "text/plain")
            if self.path == "/tor-status":
                return self.tor_status()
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
                via_tor = tor_cfg is not None and (tor_cfg.get("always") or self.headers.get("X-Tor") == "1")
                if tor_cfg is None and self.headers.get("X-Tor") == "1" and m["src"] != "node":
                    # A page opened before the server was restarted without Tor: never go direct.
                    return self.reply(502, b"Tor is disabled on this server, so nothing was sent. Reload the page",
                                      "text/plain")
                if via_tor and m["src"] in TEST_ONION_PATHS and base.startswith("https://mempool.space"):
                    base = tor.MEMPOOL_ONION + TEST_ONION_PATHS[m["src"]]
                elif via_tor and m["src"] == "public" and base == "https://mempool.space":
                    base = tor.MEMPOOL_ONION
                elif via_tor and m["src"] == "node":
                    via_tor = False  # your own mempool is on your network (or a .onion, below)
                if tor.is_onion(urllib.parse.urlsplit(base).hostname):
                    via_tor = True
                # One circuit per address (the "next page" of the same address reuses it).
                am = re.match(r"address/([a-zA-Z0-9]+)/", m["rest"])
                return self.forward(base, "/api/" + m["rest"], via_tor, am.group(1) if am else None,
                                    keep=m["src"] != "node")
            return super().do_GET()

        def do_HEAD(self):
            # Same rules as GET; only the page's own files answer HEAD.
            if "*" not in hosts and host_name(self.headers.get("Host")) not in hosts:
                return self.reply(421, b"", "text/plain")
            path = urllib.parse.urlsplit(self.path).path
            if not self.logged_in() and path not in LOGIN_FILES:
                return self.redirect("/login.html")
            return super().do_HEAD()

        def tor_proxy(self):
            if tor_cfg is None:
                raise tor.TorError("Tor is disabled on this server")
            configured = tor_cfg.get("proxy")
            # The page may pick the local port of your Tor proxy (always on 127.0.0.1),
            # unless TOR_PROXY was set when the server started.
            port = self.headers.get("X-Tor-Port", "")
            if not configured and port:
                if not port.isdigit() or not 0 < int(port) < 65536:
                    raise tor.TorError("the Tor port must be a number between 1 and 65535")
                configured = f"127.0.0.1:{int(port)}"
            proxy = tor.find_proxy(configured)
            if not proxy:
                raise tor.TorError("Tor is not running: open Tor Browser (port 9150) or start the Tor service (9050)")
            return proxy

        def tor_status(self):
            try:
                host, port = self.tor_proxy()
                body = {"ok": True, "proxy": f"{host}:{port}"}
            except tor.TorError as e:
                body = {"ok": False, "error": str(e)}
            return self.reply(200, json.dumps(body).encode(), "application/json")

        def electrum(self, rest):
            if not electrum_cfg:
                return self.reply(403, b"Source not allowed", "text/plain")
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
                if tor.is_onion(electrum.URL.match(url)[2]):  # an onion server: through Tor
                    proxy = self.tor_proxy()
                    txs = tor.retrying(lambda key, wait: electrum.address_txs(
                        url, addr, lambda h, p: tor.connect(proxy, h, p, key, wait)), addr, self.wanted)
                else:
                    txs = electrum.address_txs(url, addr, outside=self.outside())
                body = json.dumps(txs).encode()
            except ValueError as e:
                return self.reply(400, str(e).encode(), "text/plain; charset=utf-8")
            except Exception as e:  # server down, wrong port, TLS on a plain port, ...
                msg = f"Cannot use the Electrum server {url}: {e or type(e).__name__}"
                if "WRONG_VERSION_NUMBER" in str(e):
                    msg += " (this port does not use SSL: choose TCP)"
                return self.reply(502, msg.encode(), "text/plain; charset=utf-8")
            return self.reply(200, body, "application/json")

        def wanted(self):
            """False once the page has closed this request (search cancelled)."""
            try:
                ready, _, _ = select.select([self.connection], [], [], 0)
                return not ready or self.connection.recv(1, socket.MSG_PEEK) != b""
            except (OSError, ValueError):
                return False

        def outside(self):
            """The page has warned that this server is not on your network, so it may be reached
            there. Otherwise only addresses of your own network are (see home.py)."""
            return self.headers.get("X-Outside") == "1"

        # ----- password -----
        def client(self):
            return self.client_address[0]

        def logged_in(self):
            return gate is None or not gate.enabled() or gate.valid(auth.token_from(self.headers.get("Cookie")))

        def auth_status(self):
            return {"enabled": bool(gate and gate.enabled()), "canChange": bool(gate and gate.can_change()),
                    "fixed": bool(gate and gate.fixed), "minLength": auth.MIN_LENGTH}

        def redirect(self, where):
            self.send_response(302)
            self.send_header("Location", where)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def json(self, code, obj, cookie=None):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            # Read the (small) body first, even to refuse it: closing a connection with unread
            # data resets it, and the browser would never see the answer.
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                size = -1
            body = self.rfile.read(size) if 0 <= size <= 4096 else None
            if "*" not in hosts and host_name(self.headers.get("Host")) not in hosts:
                return self.reply(421, b"Unknown host", "text/plain")
            # The custom header keeps other websites from posting here (no CORS preflight is
            # ever granted), so a page you visit cannot log you in or change the password.
            if self.headers.get("X-Orange-Dots") != "1":
                return self.reply(403, b"Missing header", "text/plain")
            if self.path == "/forget":  # "Erase everything saved": what the server keeps in memory too
                if not self.logged_in():
                    return self.json(401, {"ok": False, "error": "login"})
                electrum.forget()
                tor.forget()
                return self.json(200, {"ok": True})
            if gate is None:
                return self.reply(404, b"Not found", "text/plain")
            try:
                if body is None:
                    raise ValueError
                data = json.loads(body or b"{}")
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                return self.reply(400, b"Bad request", "text/plain")
            token = auth.token_from(self.headers.get("Cookie"))
            try:
                if self.path == "/auth/login":
                    if not gate.enabled():
                        return self.json(200, {"ok": True})
                    if gate.check(str(data.get("password", "")), self.client()):
                        return self.json(200, {"ok": True}, auth.cookie(gate.new_session()))
                    return self.json(401, {"ok": False, "error": "wrong"})
                if self.path == "/auth/logout":
                    gate.drop(token)
                    return self.json(200, {"ok": True}, auth.cookie("", 0))
                if self.path == "/auth/password":
                    if not self.logged_in():
                        return self.json(401, {"ok": False, "error": "login"})
                    # Changing or removing a password asks for the current one again.
                    if gate.enabled() and not gate.check(str(data.get("current", "")), self.client()):
                        return self.json(401, {"ok": False, "error": "wrong"})
                    gate.set_password(str(data.get("new", "")))
                    cookie = auth.cookie(gate.new_session()) if gate.enabled() else auth.cookie("", 0)
                    return self.json(200, {"ok": True, **self.auth_status()}, cookie)
            except auth.AuthError as e:
                msg = str(e)
                if msg.startswith("locked:"):
                    return self.json(429, {"ok": False, "error": "locked", "wait": int(msg.split(":")[1])})
                return self.json(400, {"ok": False, "error": msg})
            except OSError as e:  # settings folder not writable
                return self.json(500, {"ok": False, "error": "write", "detail": str(e)})
            return self.reply(404, b"Not found", "text/plain")

        def reply(self, code, body, ctype):
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:
                self.close_connection = True  # the page did not wait for the answer

        def forward(self, base, path, via_tor=False, isolation=None, keep=False):
            url = base.rstrip("/") + path
            if via_tor:
                try:
                    status, body, ctype = tor.get(url, self.tor_proxy(), isolation, self.wanted)
                    return self.reply(status, body, ctype if status < 400 else "text/plain; charset=utf-8")
                except Exception as e:  # never fall back to a direct connection
                    return self.reply(502, f"Tor: {e or type(e).__name__}".encode(), "text/plain; charset=utf-8")
            try:
                # mempool.space: paced and over kept connections. Your node: straight to it.
                if keep:
                    status, body, ctype = direct.get(url, self.wanted)
                else:
                    status, body, ctype = direct.get_node(url, self.outside())
            except direct.Gone:
                self.close_connection = True
                return None
            except Exception as e:  # no network, node down, name not resolving, ...
                return self.reply(502, f"Cannot reach {base}: {e or type(e).__name__}".encode(),
                                  "text/plain; charset=utf-8")
            return self.reply(status, body, ctype if status < 400 else "text/plain; charset=utf-8")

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
    p.add_argument("--tor", default=env("TOR", "auto"))
    p.add_argument("--tor-proxy", default=env("TOR_PROXY"))
    p.add_argument("--allowed-hosts", default=env("ALLOWED_HOSTS", ""))
    p.add_argument("--password", default=env("APP_PASSWORD"))
    p.add_argument("--auth-file", default=env("AUTH_FILE") or auth.default_file())
    p.add_argument("--host", default=env("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(env("PORT", "8735")))
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()

    sources = [s.strip() for s in a.sources.split(",") if s.strip() in ("public", "node", "electrum")]
    if not any(s in sources for s in ("public", "node")):
        p.error("--sources must contain 'public' and/or 'node' (prices always come from a mempool)")
    if "electrum" in sources and a.electrum and not electrum.URL.match(a.electrum):
        if re.fullmatch(r"(tcp|ssl)://:?\d*", a.electrum):  # empty host: no Electrum server on this machine
            print("  electrum: no server configured, source turned off")
            sources.remove("electrum")
        else:
            p.error("--electrum must look like tcp://host:port or ssl://host:port")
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
        electrum_cfg = {"url": a.electrum, "fixed": a.electrum_fixed.lower() in ("1", "true", "yes", "on")}

    tor_mode = a.tor.lower()
    tor_cfg = None if tor_mode in ("0", "false", "no", "off") else {"proxy": a.tor_proxy, "always": tor_mode == "always"}
    allowed = {h.strip() for h in a.allowed_hosts.split(",") if h.strip()}
    gate = auth.Auth(a.auth_file, a.password)

    client_config = {
        "sources": sources,
        "defaultSource": default,
        "testnets": nets,
        "explorers": explorers,
        # The same pages on mempool.space's .onion, for links when Tor is in use.
        "onionExplorers": {k: tor.MEMPOOL_ONION + TEST_ONION_PATHS.get(k, "") for k, u in explorers.items()
                           if u.startswith("https://mempool.space")},
        "nodeUrl": a.node if "node" in sources else None,
        "nodeFixed": node_fixed,
        "publicUrl": public if "public" in sources else None,
        "electrum": electrum_cfg,
        "tor": tor_cfg is not None,
        "torAlways": bool(tor_cfg and tor_cfg["always"]),
    }

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    with socketserver.ThreadingTCPServer((a.host, a.port), make_handler(bases, explorers, client_config, electrum_cfg, not node_fixed, allowed, tor_cfg, gate)) as srv:
        url = f"http://{'127.0.0.1' if a.host in ('0.0.0.0', '') else a.host}:{a.port}/"
        print(f"Orange Dots on {url}")
        print(f"  sources: {', '.join(sources)} (default {default})")
        if gate.enabled():
            print("  password: required" + (" (APP_PASSWORD)" if gate.fixed else ""))
        if gate.damaged:
            print(f"  password: the file {a.auth_file} is damaged, so the app stays locked.")
            print("            Delete that file and start again to remove the password.")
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

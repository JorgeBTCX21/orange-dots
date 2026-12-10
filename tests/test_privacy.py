"""Privacy tests: nothing about the wallet may leave the machine except to the source the user chose.

Run: python -m unittest discover -s tests
"""
import http.server
import os
import re
import socketserver
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402

ADDR = "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu"


class Upstream(http.server.BaseHTTPRequestHandler):
    """Fake mempool that records every request it receives."""
    hits = []

    def do_GET(self):
        Upstream.hits.append((self.server.label, self.path))
        body = b"[]"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve(handler, label=None):
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.label = label
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def get(url, headers=None):
    """GET as the page does it (with the X-Orange-Dots header) unless headers say otherwise."""
    req = urllib.request.Request(url, headers={"X-Orange-Dots": "1"} if headers is None else headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


class NodeOnlyMode(unittest.TestCase):
    """Umbrel configuration: SOURCES=node. The public mempool must be unreachable."""

    @classmethod
    def setUpClass(cls):
        cls.node, node_url = serve(Upstream, "node")
        cls.public, public_url = serve(Upstream, "public")
        bases = {"node": node_url}  # "public" deliberately absent
        cfg = {"sources": ["node"], "defaultSource": "node", "testnets": [], "explorers": {"node": "auto"}}
        cls.app, cls.url = serve(server.make_handler(bases, {}, cfg))

    def setUp(self):
        Upstream.hits.clear()

    def test_address_goes_to_node_only(self):
        code, _, _ = get(f"{self.url}/api/node/address/{ADDR}/txs")
        self.assertEqual(code, 200)
        self.assertEqual(Upstream.hits, [("node", f"/api/address/{ADDR}/txs")])

    def test_public_source_is_refused(self):
        for path in (f"/api/public/address/{ADDR}/txs", "/api/public/v1/prices"):
            code, _, _ = get(self.url + path)
            self.assertEqual(code, 403, path)
        self.assertEqual(Upstream.hits, [])

    def test_test_networks_refused_when_disabled(self):
        code, _, _ = get(f"{self.url}/api/testnet4/address/tb1qzva4erlxzvafm2n3fa64ffg5j6t6ttxvct6kvp/txs")
        self.assertEqual(code, 403)
        self.assertEqual(Upstream.hits, [])

    def test_unknown_endpoints_refused(self):
        for path in ("/api/node/v1/fees/recommended", "/api/node/address/../../etc/txs",
                     f"/api/node/address/{ADDR}/utxo", "/api/node/tx/abc", "/api/http://evil/x"):
            code, _, _ = get(self.url + path)
            self.assertEqual(code, 403, path)
        self.assertEqual(Upstream.hits, [])

    def test_prices_go_to_node(self):
        get(f"{self.url}/api/node/v1/historical-price?currency=EUR&timestamp=1704067200")
        self.assertEqual(Upstream.hits, [("node", "/api/v1/historical-price?currency=EUR&timestamp=1704067200")])

    def test_csp_blocks_other_connections(self):
        _, headers, _ = get(self.url + "/")
        csp = headers.get("Content-Security-Policy", "")
        self.assertIn("connect-src 'self'", csp)
        self.assertIn("form-action 'none'", csp)
        self.assertNotIn("http", csp)
        self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")


class TypedNode(unittest.TestCase):
    """Desktop: the page may point "My node" at another mempool (e.g. a Tailscale IP)."""

    @classmethod
    def setUpClass(cls):
        cls.home, home_url = serve(Upstream, "home")
        cls.away, cls.away_url = serve(Upstream, "away")
        cfg = {"sources": ["public", "node"], "defaultSource": "node", "testnets": [], "explorers": {}}
        cls.app, cls.url = serve(server.make_handler({"node": home_url}, {}, cfg, None, True))
        cls.pinned, cls.pinned_url = serve(server.make_handler({"node": home_url}, {}, cfg, None, False))

    def setUp(self):
        Upstream.hits.clear()

    def fetch(self, base, header):
        req = urllib.request.Request(f"{base}/api/node/address/{ADDR}/txs", headers={"X-Node-Url": header, "X-Orange-Dots": "1"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_typed_mempool_is_used(self):
        self.assertEqual(self.fetch(self.url, self.away_url), 200)
        self.assertEqual(Upstream.hits, [("away", f"/api/address/{ADDR}/txs")])

    def test_pinned_server_ignores_page(self):
        self.assertEqual(self.fetch(self.pinned_url, self.away_url), 200)
        self.assertEqual([h[0] for h in Upstream.hits], ["home"])

    def test_only_plain_mempool_urls(self):
        for bad in ("file:///etc/passwd", "http://user:pw@host:1", "http://host:1/api/../x", "gopher://x:1"):
            self.assertEqual(self.fetch(self.url, bad), 400, bad)
        self.assertEqual(Upstream.hits, [])


class Redirecting(http.server.BaseHTTPRequestHandler):
    target = None

    def do_GET(self):
        self.send_response(302)
        self.send_header("Location", Redirecting.target + self.path)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


class StraightToNode(unittest.TestCase):
    """Requests to your node reach your node and nobody else."""

    @classmethod
    def setUpClass(cls):
        cls.node, cls.node_url = serve(Upstream, "node")
        cls.redirecting, cls.redirecting_url = serve(Redirecting)
        cfg = {"sources": ["node"], "defaultSource": "node", "testnets": [], "explorers": {}}
        cls.app, cls.url = serve(server.make_handler({"node": cls.node_url}, {}, cfg, None, True))

    def setUp(self):
        Upstream.hits.clear()

    def ask(self, node):
        return get(f"{self.url}/api/node/address/{ADDR}/txs", {"X-Orange-Dots": "1", "X-Node-Url": node})

    def test_redirect_to_another_server_refused(self):
        Redirecting.target = self.node_url.replace("127.0.0.1", "localhost")  # another name, another server
        code, _, body = self.ask(self.redirecting_url)
        self.assertEqual(code, 502)
        self.assertIn(b"redirects to another server", body)
        self.assertEqual(Upstream.hits, [])

    def test_redirect_within_the_node_followed(self):
        Redirecting.target = self.node_url
        code, _, _ = self.ask(self.redirecting_url)
        self.assertEqual(code, 200)
        self.assertEqual(Upstream.hits, [("node", f"/api/address/{ADDR}/txs")])

    def test_system_proxy_never_sees_addresses(self):
        # In a new process: urllib reads the proxy settings only once.
        proxy, proxy_url = serve(Upstream, "proxy")
        self.addCleanup(proxy.server_close)
        self.addCleanup(proxy.shutdown)
        env = {**os.environ, "http_proxy": proxy_url, "HTTP_PROXY": proxy_url, "no_proxy": "", "NO_PROXY": ""}
        code = f"import sys; sys.path.insert(0, {ROOT!r}); import direct; print(direct.get_node({self.node_url + '/api/v1/prices'!r})[0])"
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(out.stdout.strip(), "200", out.stderr)
        self.assertEqual([h[0] for h in Upstream.hits], ["node"])


class LocalOnly(unittest.TestCase):
    """DNS rebinding and cross-site requests: only the page itself may use the server."""

    @classmethod
    def setUpClass(cls):
        cls.node, node_url = serve(Upstream, "node")
        cfg = {"sources": ["node"], "defaultSource": "node", "testnets": [], "explorers": {}}
        cls.app, cls.url = serve(server.make_handler({"node": node_url}, {}, cfg))
        cls.open_app, cls.open_url = serve(server.make_handler({"node": node_url}, {}, cfg, allowed_hosts={"*"}))

    def setUp(self):
        Upstream.hits.clear()

    def test_foreign_host_refused(self):
        for path in ("/config.json", f"/api/node/address/{ADDR}/txs", "/"):
            code, _, _ = get(self.url + path, {"X-Orange-Dots": "1", "Host": "attacker.example:8735"})
            self.assertEqual(code, 421, path)
        self.assertEqual(Upstream.hits, [])

    def test_local_names_accepted(self):
        for host in ("127.0.0.1:8735", "localhost:8735", "[::1]:8735", "LOCALHOST"):
            code, _, _ = get(self.url + "/config.json", {"Host": host})
            self.assertEqual(code, 200, host)

    def test_any_host_when_allowed(self):
        code, _, _ = get(self.open_url + "/config.json", {"Host": "umbrel.local:3000"})
        self.assertEqual(code, 200)

    def test_header_required_for_data(self):
        for path in (f"/api/node/address/{ADDR}/txs", "/api/node/v1/prices", "/tor-status"):
            code, _, _ = get(self.url + path, {})
            self.assertEqual(code, 403, path)
        self.assertEqual(Upstream.hits, [])


class StaticFiles(unittest.TestCase):
    """The page itself must not reference outside hosts: no CDN, no fonts, no images."""

    ALLOWED = {
        "http://www.w3.org/2000/svg",
        "http://127.0.0.1:8735",
    }

    def test_no_external_urls(self):
        app = os.path.join(ROOT, "app")
        for name in os.listdir(app):
            path = os.path.join(app, name)
            if not os.path.isfile(path) or not name.endswith((".js", ".html", ".css", ".svg")):
                continue
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for url in re.findall(r"https?://[^\s'\"`)<>]+", text):
                url = url.rstrip(".,;")
                self.assertIn(url, self.ALLOWED, f"{name}: unexpected external URL {url}")

    def test_libraries_in_the_repository(self):
        for name in ("bip32.js", "btc-signer.js", "chart.umd.js", "fonts.css"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "app", "vendor", name)), name)

    def test_descriptor_never_stored(self):
        with open(os.path.join(ROOT, "app", "app.js"), encoding="utf-8") as f:
            js = f.read()
        # Only preferences and edited prices are persisted, never the textarea content.
        self.assertNotRegex(js, r"localStorage\.setItem\([^)]*desc")
        self.assertNotRegex(js, r"store\.set\([^)]*desc")


if __name__ == "__main__":
    unittest.main()

"""Direct requests to a public mempool: connections are reused and dead IPs are skipped.

Run: python -m unittest discover -s tests
"""
import http.server
import os
import socket
import socketserver
import ssl
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import direct  # noqa: E402
import server  # noqa: E402
from test_privacy import ADDR, get  # noqa: E402


class Upstream(http.server.BaseHTTPRequestHandler):
    """Fake mempool with kept connections. Records the connection of every request."""
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        srv = self.server
        srv.hits.append((self.client_address[1], self.path, self.headers.get("Host")))
        if srv.redirect and self.path != srv.redirect:
            self.send_response(302)
            self.send_header("Location", srv.redirect)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        body = b"[]"
        self.send_response(srv.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if srv.hang_up:  # drop the connection without announcing it, as an idle timeout does
            self.close_connection = True

    def log_message(self, *a):
        pass


class Direct(unittest.TestCase):
    def setUp(self):
        direct.reset()
        self.up = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Upstream)
        self.up.daemon_threads = True
        self.up.hits, self.up.status, self.up.hang_up, self.up.redirect = [], 200, False, None
        self.port = self.up.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.up.serve_forever, daemon=True).start()
        # A proxy configured on the machine running the tests must not get in the way.
        p = mock.patch("urllib.request.getproxies", return_value={})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(direct.reset)
        self.addCleanup(self.up.server_close)
        self.addCleanup(self.up.shutdown)

    def connections(self):
        return len({h[0] for h in self.up.hits})

    def ips(self, *ips):
        """Make the name mempool.test resolve to these IPs, with the fake server's port."""
        info = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, self.port)) for ip in ips]
        return mock.patch("direct.socket.getaddrinfo", return_value=info)

    def dialer(self, dead):
        """create_connection that fails for the dead IPs and sends the rest to the fake server."""
        self.dialed = []

        def dial(addr, timeout=None):
            self.dialed.append(addr[0])
            if addr[0] in dead:
                raise TimeoutError("timed out")
            s = socket.socket()
            s.settimeout(timeout)
            s.connect(("127.0.0.1", self.port))
            return s
        return mock.patch("direct.socket.create_connection", dial)

    def test_one_connection_for_many_requests(self):
        for i in range(40):
            self.assertEqual(direct.get(f"{self.url}/api/x?n={i}")[0], 200)
        self.assertEqual(len(self.up.hits), 40)
        self.assertEqual(self.up.hits[7][1], "/api/x?n=7")
        self.assertEqual(self.connections(), 1)

    def test_errors_are_relayed_and_keep_the_connection(self):
        self.up.status = 429
        self.assertEqual(direct.get(self.url + "/a")[0], 429)
        self.up.status = 200
        self.assertEqual(direct.get(self.url + "/a")[0], 200)
        self.assertEqual(self.connections(), 1)

    def test_stale_connection_is_replaced(self):
        self.up.hang_up = True
        for _ in range(3):
            self.assertEqual(direct.get(self.url + "/a"), (200, b"[]", "application/json"))
            time.sleep(0.05)
        self.assertEqual(self.connections(), 3)

    def test_redirects_are_followed(self):
        self.up.redirect = "/moved"
        self.assertEqual(direct.get(self.url + "/a")[0], 200)
        self.assertEqual(self.up.hits[-1][1], "/moved")

    def test_dead_ip_is_skipped_and_remembered(self):
        with self.ips("10.0.0.1", "10.0.0.2"), self.dialer({"10.0.0.1"}):
            url = f"http://mempool.test:{self.port}/a"
            self.assertEqual(direct.get(url)[0], 200)
            self.assertEqual(self.dialed, ["10.0.0.1", "10.0.0.2"])
            direct._acquire(("http", "mempool.test", self.port)).close()  # force a new connection
            self.assertEqual(direct.get(url)[0], 200)
            self.assertEqual(self.dialed[2:], ["10.0.0.2"])  # straight to the one that works
        self.assertEqual(self.up.hits[0][2], f"mempool.test:{self.port}")

    def test_every_ip_down(self):
        with self.ips("10.0.0.1", "10.0.0.2"), self.dialer({"10.0.0.1", "10.0.0.2"}):
            with self.assertRaises(OSError):
                direct.get(f"http://mempool.test:{self.port}/a")
            self.assertEqual(self.dialed, ["10.0.0.1", "10.0.0.2"])

    def test_certificate_is_checked_against_the_name(self):
        seen = []

        class Ctx:
            def wrap_socket(self, sock, server_hostname=None):
                seen.append(server_hostname)
                raise ssl.SSLCertVerificationError("bad certificate")
        with self.ips("10.0.0.1"), self.dialer(set()), \
                mock.patch("direct.ssl.create_default_context", return_value=Ctx()):
            with self.assertRaises(ssl.SSLError):
                direct.get(f"https://mempool.test:{self.port}/a")
        self.assertEqual(seen, ["mempool.test"])
        self.assertEqual(self.up.hits, [])  # nothing was asked on an unverified connection

    def test_app_uses_it_for_the_public_source_only(self):
        app = socketserver.ThreadingTCPServer(
            ("127.0.0.1", 0), server.make_handler({"public": self.url, "node": self.url}, {}, {}))
        app.daemon_threads = True
        threading.Thread(target=app.serve_forever, daemon=True).start()
        self.addCleanup(app.server_close)
        self.addCleanup(app.shutdown)
        base = f"http://127.0.0.1:{app.server_address[1]}/api/"
        for _ in range(5):
            self.assertEqual(get(f"{base}public/address/{ADDR}/txs")[0], 200)
        self.assertEqual(self.connections(), 1)
        self.up.hits.clear()
        for _ in range(2):
            self.assertEqual(get(f"{base}node/address/{ADDR}/txs")[0], 200)
        self.assertEqual(self.connections(), 2)


class Pacing(unittest.TestCase):
    """Address lookups stay under mempool.space's limit."""

    def setUp(self):
        self.now, self.waits = 0.0, []

        def sleep(s):
            self.waits.append(round(s, 2))
            self.now += s
        self.pace = direct.Pace(5, 3.0, clock=lambda: self.now, sleep=sleep)

    def test_burst_then_steady(self):
        for _ in range(5):
            self.pace.wait()
        self.assertEqual(self.waits, [])
        for _ in range(3):
            self.pace.wait()
        self.assertEqual(self.waits, [3.0, 3.0, 3.0])

    def test_burst_comes_back_but_never_grows(self):
        for _ in range(5):
            self.pace.wait()
        self.now += 3600
        for _ in range(5):
            self.pace.wait()
        self.assertEqual(self.waits, [])
        self.pace.wait()
        self.assertEqual(self.waits, [3.0])

    def test_too_many_requests_slows_down(self):
        self.pace.slow_down()
        self.pace.wait()
        self.assertEqual(self.waits, [3.0 * (direct.PENALTY + 1)])

    def test_only_address_lookups_to_mempool_space(self):
        pace, conn = mock.Mock(), mock.Mock()
        with mock.patch("urllib.request.getproxies", return_value={}), mock.patch("direct.PACE", pace),                 mock.patch("direct._acquire", return_value=conn), mock.patch("direct._release"),                 mock.patch("direct._ask", return_value=(429, b"", "text/html", False)):
            direct.get("https://mempool.space/api/v1/prices")
            direct.get(f"https://my.mempool.example/api/address/{ADDR}/txs")
            pace.wait.assert_not_called()
            pace.slow_down.assert_not_called()
            direct.get(f"https://mempool.space/testnet4/api/address/{ADDR}/txs")
            pace.wait.assert_called_once()
            pace.slow_down.assert_called_once()


if __name__ == "__main__":
    unittest.main()

"""Nothing may reach another server by accident: names that lead to the internet, redirects,
a disabled Tor or a cancelled search. Every "outside" server here is a local fake.

Run: python -m unittest discover -s tests
"""
import os
import socket
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import direct  # noqa: E402
import electrum  # noqa: E402
import home  # noqa: E402
import server  # noqa: E402
import tor  # noqa: E402
from test_privacy import ADDR, Redirecting, Upstream, get, serve  # noqa: E402

PAGE = {"X-Orange-Dots": "1"}
CFG = {}
real_getaddrinfo = socket.getaddrinfo


def dns(answers):
    """A DNS that answers these names with these IPs."""
    def fake(host, port, *a, **k):
        if host in answers:
            return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in answers[host]]
        return real_getaddrinfo(host, port, *a, **k)
    return mock.patch("socket.getaddrinfo", fake)


class Home(unittest.TestCase):
    def test_which_ips_are_home(self):
        for ip in ("127.0.0.1", "10.21.21.8", "172.31.0.1", "192.168.1.5", "100.101.102.103", "::1",
                   "fd7a:115c:a1e0::1", "fe80::1%3", "::ffff:192.168.1.5"):
            self.assertTrue(home.is_home(ip), ip)
        with mock.patch.object(home, "_own_ip", return_value="2a02:1:2:3::99"):
            self.assertTrue(home.is_home("2a02:1:2:3::10"))  # same home network, public IPv6
            for ip in ("8.8.8.8", "172.32.0.1", "100.128.0.1", "2a02:1:2:4::10", "2606:4700::1111", "::ffff:8.8.8.8"):
                self.assertFalse(home.is_home(ip), ip)

    def test_never_connects_outside(self):
        with dns({"node.lan": ["8.8.8.8"]}), mock.patch("socket.socket.connect") as connect:
            with self.assertRaises(home.NotHome):
                home.connect(("node.lan", 3006), 1)
            connect.assert_not_called()

    def test_home_ip_preferred_when_both(self):
        srv, url = serve(Upstream, "home")
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with dns({"node.lan": ["8.8.8.8", "127.0.0.1"]}):
            with home.connect(("node.lan", srv.server_address[1]), 5) as s:
                self.assertEqual(s.getpeername()[0], "127.0.0.1")


class ThroughTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream, cls.up = serve(Upstream, "up")
        cls.redirecting, cls.redirecting_url = serve(Redirecting)

    def setUp(self):
        Upstream.hits.clear()

    def app(self, bases, *a, **k):
        srv, url = serve(server.make_handler(bases, {}, CFG, *a, **k))
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return url

    def test_node_name_that_leads_to_the_internet(self):
        url = self.app({"node": "http://node.lan:3006"})
        with dns({"node.lan": ["8.8.8.8"]}):
            code, _, body = get(f"{url}/api/node/address/{ADDR}/txs", PAGE)
        self.assertEqual(code, 502)
        self.assertIn(b"not on your network", body)

    def test_outside_node_only_when_the_page_warned(self):
        url = self.app({"node": self.up})
        with mock.patch.object(home, "is_home", return_value=False):
            self.assertEqual(get(f"{url}/api/node/address/{ADDR}/txs", PAGE)[0], 502)
            self.assertEqual(Upstream.hits, [])
            self.assertEqual(get(f"{url}/api/node/address/{ADDR}/txs", {**PAGE, "X-Outside": "1"})[0], 200)

    def test_electrum_name_that_leads_to_the_internet(self):
        url = self.app({}, {"url": "tcp://node.lan:50001", "fixed": True})
        with dns({"node.lan": ["8.8.8.8"]}):
            code, _, body = get(f"{url}/api/electrum/address/{ADDR}/txs", PAGE)
        self.assertEqual(code, 502)
        self.assertIn(b"not on your network", body)

    def test_public_mempool_cannot_redirect_elsewhere(self):
        Redirecting.target = self.up.replace("127.0.0.1", "localhost")
        url = self.app({"public": self.redirecting_url})
        self.assertEqual(get(f"{url}/api/public/address/{ADDR}/txs", PAGE)[0], 502)
        self.assertEqual(Upstream.hits, [])

    def test_tor_asked_but_disabled(self):
        url = self.app({"public": self.up, "testnet4": self.up}, tor_cfg=None)
        for src in ("public", "testnet4"):
            code, _, body = get(f"{url}/api/{src}/address/{ADDR}/txs", {**PAGE, "X-Tor": "1"})
            self.assertEqual(code, 502)
            self.assertIn(b"nothing was sent", body)
        self.assertEqual(Upstream.hits, [])

    def test_cancelled_lookups_do_not_go_out(self):
        url = self.app({"public": self.up})
        pace = direct.Pace(1, 0.6)
        pace.tokens = 0
        with mock.patch.object(direct, "PACE", pace), mock.patch.object(direct, "PACED_HOSTS", {"127.0.0.1"}):
            s = socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1])))
            s.sendall(f"GET /api/public/address/{ADDR}/txs HTTP/1.1\r\nHost: localhost\r\nX-Orange-Dots: 1\r\n\r\n".encode())
            time.sleep(0.1)
            s.close()
            time.sleep(1.2)
            self.assertEqual(Upstream.hits, [])
            # Not cancelled: it waits for its turn and goes out.
            self.assertEqual(get(f"{url}/api/public/address/{ADDR}/txs", PAGE)[0], 200)

    def test_no_new_circuit_after_cancelling(self):
        tries = []

        def attempt(key, wait):
            tries.append(key)
            raise OSError("cut")
        with self.assertRaises(OSError):
            tor.retrying(attempt, "a", lambda: False)
        self.assertEqual(len(tries), 1)

    def test_forget_clears_the_memory(self):
        url = self.app({"node": self.up})
        electrum.TXS.put("a", {"vin": [], "vout": []})
        electrum.TIMES.put(1, 2)
        tor._moved["addr"] = 1
        import urllib.error
        import urllib.request
        with self.assertRaises(urllib.error.HTTPError) as e:  # another website: no header
            urllib.request.urlopen(urllib.request.Request(f"{url}/forget", data=b"{}"))
        self.assertEqual(e.exception.code, 403)
        e.exception.close()
        self.assertIsNotNone(electrum.TXS.get("a"))
        with urllib.request.urlopen(urllib.request.Request(f"{url}/forget", data=b"{}", headers=PAGE)) as r:
            self.assertEqual(r.status, 200)
        self.assertEqual((electrum.TXS.get("a"), electrum.TIMES.get(1), tor._moved), (None, None, {}))

    def test_page_asks_not_to_be_translated(self):
        _, _, body = get(self.app({"node": self.up}) + "/")
        self.assertIn(b'translate="no"', body)


if __name__ == "__main__":
    unittest.main()

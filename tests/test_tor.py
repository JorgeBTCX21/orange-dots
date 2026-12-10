"""Tor tests: requests to mempool.space go through the SOCKS proxy, to its .onion address,
one circuit per address, and never directly when Tor is missing.

Run: python -m unittest discover -s tests
"""
import os
import socket
import socketserver
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
import tor  # noqa: E402
from test_privacy import ADDR, Upstream, get, serve  # noqa: E402

ADDR2 = "bc1qllffgaegu4wdw9gsxaw5q68vmmplkcm5p67e26"


class FakeSocks(socketserver.BaseRequestHandler):
    """SOCKS5 proxy that records (username, host, port) and sends every connection to
    the fake mempool, whatever host was asked for."""
    seen = []
    target = None
    broken = []  # what the next connections do instead: "hang", "cut" or "refuse"

    def handle(self):
        s = self.request
        s.recv(3)
        s.sendall(b"\x05\x02")
        head = s.recv(2)
        if len(head) < 2:  # only a "is Tor there?" probe
            return
        user = s.recv(head[1]).decode()
        plen = s.recv(1)[0]
        s.recv(plen)
        s.sendall(b"\x01\x00")
        s.recv(4)
        host = s.recv(s.recv(1)[0]).decode()
        port = int.from_bytes(s.recv(2), "big")
        FakeSocks.seen.append((user, host, port))
        fault = FakeSocks.broken.pop(0) if FakeSocks.broken else None
        if fault == "refuse":  # Tor: host unreachable
            return s.sendall(b"\x05\x04\x00\x01\x00\x00\x00\x00\x00\x00")
        if fault:
            s.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
            s.recv(65536)  # the request gets in, the answer never (fully) comes out
            if fault == "cut":
                s.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n[")
            else:
                time.sleep(1.5)
            return None
        s.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
        up = socket.create_connection(FakeSocks.target)
        s.settimeout(5)
        up.settimeout(5)

        def pipe(a, b):
            try:
                while True:
                    d = a.recv(65536)
                    if not d:
                        break
                    b.sendall(d)
            except OSError:
                pass
            finally:
                try:
                    b.shutdown(socket.SHUT_WR)
                except OSError:
                    pass

        t = threading.Thread(target=pipe, args=(up, s), daemon=True)
        t.start()
        pipe(s, up)
        t.join(5)
        up.close()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ThroughTor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mempool, url = serve(Upstream, "mempool")
        FakeSocks.target = ("127.0.0.1", int(url.rsplit(":", 1)[1]))
        cls.socks = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeSocks)
        cls.socks.daemon_threads = True
        threading.Thread(target=cls.socks.serve_forever, daemon=True).start()
        cls.socks_port = cls.socks.server_address[1]
        # The public source is the real mempool.space URL: with Tor it must become the
        # .onion address, and nothing may ever connect to it directly.
        bases = {"public": "https://mempool.space"}
        cfg = {"sources": ["public"], "defaultSource": "public", "testnets": [], "explorers": {}}
        cls.app, cls.url = serve(server.make_handler(bases, {}, cfg, tor_cfg={"proxy": None}))

    def setUp(self):
        Upstream.hits.clear()
        FakeSocks.seen.clear()

    def hdr(self, port):
        return {"X-Orange-Dots": "1", "X-Tor": "1", "X-Tor-Port": str(port)}

    def test_onion_and_one_circuit_per_address(self):
        for a in (ADDR, ADDR2, ADDR):
            code, _, _ = get(f"{self.url}/api/public/address/{a}/txs", self.hdr(self.socks_port))
            self.assertEqual(code, 200)
        onion = tor.MEMPOOL_ONION.split("//")[1]
        self.assertEqual([(h, p) for _, h, p in FakeSocks.seen], [(onion, 80)] * 3)
        users = [u for u, _, _ in FakeSocks.seen]
        self.assertEqual(users[0], users[2])  # same address, same circuit
        self.assertNotEqual(users[0], users[1])  # another address, another circuit
        self.assertEqual(len(Upstream.hits), 3)

    def test_prices_through_tor(self):
        code, _, _ = get(f"{self.url}/api/public/v1/prices", self.hdr(self.socks_port))
        self.assertEqual(code, 200)
        self.assertEqual(len(FakeSocks.seen), 1)

    def test_no_direct_fallback_when_tor_missing(self):
        code, _, body = get(f"{self.url}/api/public/address/{ADDR}/txs", self.hdr(free_port()))
        self.assertEqual(code, 502)
        self.assertIn(b"Tor", body)
        self.assertEqual(FakeSocks.seen, [])

    def test_onion_servers_in_any_spelling(self):
        # Missing one would hand the name to the normal DNS, outside Tor.
        cfg = {"sources": ["node", "electrum"], "defaultSource": "node", "testnets": [], "explorers": {}}
        app, url = serve(server.make_handler({"node": "http://umbrel.local"}, {}, cfg, {"url": "", "fixed": False},
                                             True, tor_cfg={"proxy": None}))
        self.addCleanup(app.server_close)
        self.addCleanup(app.shutdown)
        with mock.patch.object(server.direct, "get_node") as direct_node,                 mock.patch.object(server.electrum, "address_txs", wraps=server.electrum.address_txs) as el,                 mock.patch.object(tor, "WAITS", (1,)):
            for host in ("abcd.onion", "ABCD.ONION", "abcd.onion.", "Abcd.Onion."):
                FakeSocks.seen.clear()
                code, _, _ = get(f"{url}/api/node/address/{ADDR}/txs",
                                 {**self.hdr(self.socks_port), "X-Node-Url": f"http://{host}:80"})
                self.assertEqual((code, FakeSocks.seen[0][1:]), (200, ("abcd.onion", 80)), host)
                FakeSocks.seen.clear()
                get(f"{url}/api/electrum/address/{ADDR}/txs?srv=tcp://{host}:50001", self.hdr(self.socks_port))
                self.assertEqual(FakeSocks.seen[0][1:], ("abcd.onion", 50001), host)
                self.assertEqual(len(el.call_args.args), 3, host)  # with a connect through Tor
            direct_node.assert_not_called()

    def test_status(self):
        code, _, body = get(f"{self.url}/tor-status", self.hdr(self.socks_port))
        self.assertEqual(code, 200)
        self.assertIn(b'"ok": true', body)
        code, _, body = get(f"{self.url}/tor-status", self.hdr(free_port()))
        self.assertIn(b'"ok": false', body)

    def scan(self, addr, *broken):
        """(code, body, circuits used) of one lookup while Tor misbehaves as told."""
        tor._moved.clear()
        FakeSocks.broken[:] = broken
        with mock.patch.object(tor, "WAITS", (0.4, 0.4, 0.4)):
            code, _, body = get(f"{self.url}/api/public/address/{addr}/txs", self.hdr(self.socks_port))
        return code, body, [u for u, _, _ in FakeSocks.seen]

    def test_retries_on_a_new_circuit(self):
        for fault in ("hang", "cut", "refuse"):
            with self.subTest(fault):
                FakeSocks.seen.clear()
                code, _, users = self.scan(ADDR, fault)
                self.assertEqual(code, 200)
                self.assertEqual(len(set(users)), 2)
                self.assertEqual({h for _, h, _ in FakeSocks.seen}, {tor.MEMPOOL_ONION.split("//")[1]})

    def test_stays_on_the_circuit_that_worked(self):
        _, _, users = self.scan(ADDR, "hang")
        get(f"{self.url}/api/public/address/{ADDR}/txs", self.hdr(self.socks_port))
        get(f"{self.url}/api/public/address/{ADDR2}/txs", self.hdr(self.socks_port))
        again, other = (u for u, _, _ in FakeSocks.seen[2:])
        self.assertEqual(again, users[1])
        self.assertNotIn(other, users)  # still one circuit per address

    def test_gives_up_after_three_circuits(self):
        code, body, users = self.scan(ADDR, "hang", "cut", "hang", "hang")
        self.assertEqual(code, 502)
        self.assertIn(b"Tor", body)
        self.assertEqual(len(set(users)), 3)
        self.assertEqual(len(users), 3)
        self.assertEqual(Upstream.hits, [])  # nothing reached it any other way
        FakeSocks.broken.clear()

    def test_no_retry_when_tor_is_gone(self):
        calls = []

        def attempt(key, wait):
            calls.append(key)
            return tor.connect(("127.0.0.1", free_port()), "example.onion", 80, key, 3)

        with self.assertRaises(tor.ProxyDown):
            tor.retrying(attempt, ADDR)
        self.assertEqual(len(calls), 1)

    def test_bad_port(self):
        code, _, _ = get(f"{self.url}/api/public/v1/prices", self.hdr("99999"))
        self.assertEqual(code, 502)
        self.assertEqual(FakeSocks.seen, [])


class AlwaysTor(unittest.TestCase):
    """TOR=always (Umbrel): test networks go through Tor without the page asking."""

    @classmethod
    def setUpClass(cls):
        cls.mempool, url = serve(Upstream, "mempool")
        FakeSocks.target = ("127.0.0.1", int(url.rsplit(":", 1)[1]))
        cls.socks = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeSocks)
        cls.socks.daemon_threads = True
        threading.Thread(target=cls.socks.serve_forever, daemon=True).start()
        bases = {"node": url, "testnet4": "https://mempool.space/testnet4"}
        cfg = {"sources": ["node"], "defaultSource": "node", "testnets": ["testnet4"], "explorers": {}}
        proxy = f"127.0.0.1:{cls.socks.server_address[1]}"
        cls.app, cls.url = serve(server.make_handler(bases, {}, cfg, tor_cfg={"proxy": proxy, "always": True}))
        cls.dead, cls.dead_url = serve(server.make_handler(
            bases, {}, cfg, tor_cfg={"proxy": f"127.0.0.1:{free_port()}", "always": True}))

    def setUp(self):
        Upstream.hits.clear()
        FakeSocks.seen.clear()

    def test_testnet_through_tor_without_asking(self):
        code, _, _ = get(f"{self.url}/api/testnet4/address/{ADDR}/txs")
        self.assertEqual(code, 200)
        self.assertEqual([(h, p) for _, h, p in FakeSocks.seen], [(tor.MEMPOOL_ONION.split("//")[1], 80)])
        self.assertEqual(Upstream.hits, [("mempool", f"/testnet4/api/address/{ADDR}/txs")])

    def test_node_stays_direct(self):
        code, _, _ = get(f"{self.url}/api/node/address/{ADDR}/txs")
        self.assertEqual(code, 200)
        self.assertEqual(FakeSocks.seen, [])

    def test_no_direct_fallback(self):
        code, _, body = get(f"{self.dead_url}/api/testnet4/address/{ADDR}/txs")
        self.assertEqual(code, 502)
        self.assertEqual(Upstream.hits, [])


if __name__ == "__main__":
    unittest.main()

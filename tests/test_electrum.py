"""Electrum source (Fulcrum, Electrs): answers in the mempool format, and only to the chosen server.

Run: python -m unittest discover -s tests
"""
import hashlib
import json
import atexit
import os
import socketserver
import sys
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import electrum  # noqa: E402
import server  # noqa: E402
from test_privacy import Upstream, serve  # noqa: E402

atexit.register(electrum.close_idle)  # kept connections to the fake server

ADDR = "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu"
FROM = "1BvBMSEYstWetqTFn5Au4m4GFg7xJaNVN2"


def raw_tx(inputs, outputs):
    """Legacy-format transaction: inputs (txid hex, index), outputs (sats, scriptPubKey)."""
    b = (2).to_bytes(4, "little") + bytes([len(inputs)])
    for txid, idx in inputs:
        b += bytes.fromhex(txid)[::-1] + idx.to_bytes(4, "little") + b"\x00" + b"\xff" * 4
    b += bytes([len(outputs)])
    for value, spk in outputs:
        b += value.to_bytes(8, "little") + bytes([len(spk)]) + spk
    return b + b"\x00" * 4


def txid(raw):
    return hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex()


PREV = raw_tx([("00" * 32, 0xFFFFFFFF)], [(60000, electrum.address_to_script(FROM))])
TX = raw_tx([(txid(PREV), 0)], [(50000, electrum.address_to_script(ADDR)), (9000, b"\x6a\x02hi")])
HEADER = b"\x00" * 68 + (1700000000).to_bytes(4, "little") + b"\x00" * 8


class FakeElectrum(socketserver.StreamRequestHandler):
    calls = []

    def handle(self):
        for line in self.rfile:
            msg = json.loads(line)
            FakeElectrum.calls.append((msg["method"], msg["params"]))
            result = {
                "server.version": lambda p: ["Fake 1.0", "1.4"],
                "blockchain.scripthash.get_history": lambda p: [{"tx_hash": txid(TX), "height": 800000}],
                "blockchain.transaction.get": lambda p: {txid(TX): TX, txid(PREV): PREV}[p[0]].hex(),
                "blockchain.block.header": lambda p: HEADER.hex(),
            }[msg["method"]](msg["params"])
            self.wfile.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}).encode() + b"\n")


def get(url, header=True):
    req = urllib.request.Request(url, headers={"X-Orange-Dots": "1"} if header else {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Addresses(unittest.TestCase):
    def test_round_trip_every_type(self):
        for a in (ADDR, FROM, "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy",
                  "bc1qrp33g0q5c5txsp9arysrx4k6zdkfs4nce4xj0gdcccefvpysxf3qccfmv3",
                  "bc1p5d7rjq7g6rdk2yhzks9smlaqtedr4dekq08ge8ztwac72sfr9rusxg3297"):
            self.assertEqual(electrum.script_to_address(electrum.address_to_script(a)), a)

    def test_rejects_testnet_and_garbage(self):
        for a in ("tb1qzva4erlxzvafm2n3fa64ffg5j6t6ttxvct6kvp", "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyv", "hello"):
            with self.assertRaises(ValueError):
                electrum.address_to_script(a)


class ElectrumSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeElectrum)
        cls.fake.daemon_threads = True  # kept Electrum connections must not block the exit
        threading.Thread(target=cls.fake.serve_forever, daemon=True).start()
        cls.el = f"tcp://127.0.0.1:{cls.fake.server_address[1]}"
        cls.node, node_url = serve(Upstream, "node")
        cfg = {"sources": ["node", "electrum"], "defaultSource": "node", "testnets": [], "explorers": {}}
        cls.app, cls.url = serve(server.make_handler({"node": node_url}, {}, cfg, {"url": cls.el, "fixed": False}))
        cls.pinned, cls.pinned_url = serve(server.make_handler({"node": node_url}, {}, cfg, {"url": cls.el, "fixed": True}))

    def setUp(self):
        Upstream.hits.clear()
        FakeElectrum.calls.clear()
        electrum.TXS.d.clear()
        electrum.TIMES.d.clear()

    def test_mempool_format(self):
        code, body = get(f"{self.url}/api/electrum/address/{ADDR}/txs")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body), [{
            "txid": txid(TX),
            "status": {"confirmed": True, "block_height": 800000, "block_time": 1700000000},
            "vin": [{"prevout": {"scriptpubkey_address": FROM, "value": 60000}}],
            "vout": [{"scriptpubkey_address": ADDR, "value": 50000}, {"scriptpubkey_address": None, "value": 9000}],
        }])

    def test_address_goes_to_electrum_only(self):
        get(f"{self.url}/api/electrum/address/{ADDR}/txs")
        scripthash = hashlib.sha256(electrum.address_to_script(ADDR)).digest()[::-1].hex()
        self.assertIn(("blockchain.scripthash.get_history", [scripthash]), FakeElectrum.calls)
        self.assertEqual(Upstream.hits, [])  # no mempool saw the address

    def test_next_page_is_empty(self):
        code, body = get(f"{self.url}/api/electrum/address/{ADDR}/txs/chain/{'a' * 64}")
        self.assertEqual((code, body), (200, b"[]"))
        self.assertEqual(FakeElectrum.calls, [])

    def test_header_required(self):
        code, _ = get(f"{self.url}/api/electrum/address/{ADDR}/txs", header=False)
        self.assertEqual(code, 403)
        self.assertEqual(FakeElectrum.calls, [])

    def test_bad_server_refused(self):
        for srv in ("http://evil.example/x", "tcp://host", "tcp://a b:1"):
            code, _ = get(f"{self.url}/api/electrum/address/{ADDR}/txs?srv={urllib.request.quote(srv, safe='')}")
            self.assertEqual(code, 400, srv)

    def test_pinned_server_ignores_page(self):
        closed = "tcp%3A%2F%2F127.0.0.1%3A9"
        code, _ = get(f"{self.pinned_url}/api/electrum/address/{ADDR}/txs?srv={closed}")
        self.assertEqual(code, 200)

    def test_disabled_without_config(self):
        cfg = {"sources": ["node"], "defaultSource": "node", "testnets": [], "explorers": {}}
        _, url = serve(server.make_handler({"node": "http://127.0.0.1:9"}, {}, cfg))
        code, _ = get(f"{url}/api/electrum/address/{ADDR}/txs")
        self.assertEqual(code, 403)


if __name__ == "__main__":
    unittest.main()

"""Minimal Electrum protocol client (Fulcrum, Electrs, ElectrumX) for Orange Dots.

It answers the same question the app asks a mempool, "the transactions of this address",
and returns them in the mempool/Esplora JSON shape, so the web app does not need to know
which backend it is talking to. Python standard library only. Mainnet only.

Per address it asks the server for the history of the script hash, downloads the raw
transactions (and the ones they spend from, to know each input's address and amount)
and reads each block's time from its header.
"""
import hashlib
import json
import re
import socket
import ssl
import threading
import time
from collections import OrderedDict

import home

URL = re.compile(r"^(tcp|ssl)://([A-Za-z0-9.\-]{1,253}|\[[0-9A-Fa-f:]{2,45}\]):(\d{1,5})$")
BATCH = 50  # requests sent at once before reading the answers


class ElectrumError(Exception):
    pass


# ---------- Addresses (mainnet) ----------
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
HRP, P2PKH, P2SH = "bc", 0x00, 0x05


def _polymod(values):
    gen = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i in range(5):
            chk ^= gen[i] if (top >> i) & 1 else 0
    return chk


def _hrp_expand(hrp):
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def _convertbits(data, frm, to, pad):
    acc = bits = 0
    out = []
    maxv = (1 << to) - 1
    for v in data:
        acc = (acc << frm) | v
        bits += frm
        while bits >= to:
            bits -= to
            out.append((acc >> bits) & maxv)
    if pad and bits:
        out.append((acc << (to - bits)) & maxv)
    elif not pad and (bits >= frm or (acc << (to - bits)) & maxv):
        return None
    return out


def _segwit_decode(addr):
    a = addr.lower()
    if addr != a and addr != addr.upper():
        return None
    pos = a.rfind("1")
    if a[:pos] != HRP or len(a) - pos < 7:
        return None
    try:
        data = [CHARSET.index(c) for c in a[pos + 1:]]
    except ValueError:
        return None
    const = _polymod(_hrp_expand(HRP) + data)
    ver = data[0]
    if const != (1 if ver == 0 else 0x2BC830A3):
        return None
    prog = _convertbits(data[1:-6], 5, 8, False)
    if prog is None or not 2 <= len(prog) <= 40 or ver > 16 or (ver == 0 and len(prog) not in (20, 32)):
        return None
    return ver, bytes(prog)


def _segwit_encode(ver, prog):
    data = [ver] + _convertbits(prog, 8, 5, True)
    const = 1 if ver == 0 else 0x2BC830A3
    mod = _polymod(_hrp_expand(HRP) + data + [0] * 6) ^ const
    data += [(mod >> 5 * (5 - i)) & 31 for i in range(6)]
    return HRP + "1" + "".join(CHARSET[d] for d in data)


def _b58check_decode(s):
    n = 0
    for c in s:
        i = B58.find(c)
        if i < 0:
            return None
        n = n * 58 + i
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    raw = b"\0" * (len(s) - len(s.lstrip("1"))) + raw
    body, chk = raw[:-4], raw[-4:]
    if len(raw) < 5 or hashlib.sha256(hashlib.sha256(body).digest()).digest()[:4] != chk:
        return None
    return body


def _b58check_encode(body):
    raw = body + hashlib.sha256(hashlib.sha256(body).digest()).digest()[:4]
    n = int.from_bytes(raw, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = B58[r] + s
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + s


def address_to_script(addr):
    """scriptPubKey of a mainnet address, or ValueError."""
    sw = _segwit_decode(addr)
    if sw:
        ver, prog = sw
        return bytes([ver + 0x50 if ver else 0, len(prog)]) + prog
    body = _b58check_decode(addr)
    if body and len(body) == 21:
        if body[0] == P2PKH:
            return b"\x76\xa9\x14" + body[1:] + b"\x88\xac"
        if body[0] == P2SH:
            return b"\xa9\x14" + body[1:] + b"\x87"
    raise ValueError("Not a mainnet Bitcoin address")


def script_to_address(spk):
    """Mainnet address of a scriptPubKey, or None (OP_RETURN, bare multisig, ...)."""
    n = len(spk)
    if n == 25 and spk[:3] == b"\x76\xa9\x14" and spk[23:] == b"\x88\xac":
        return _b58check_encode(bytes([P2PKH]) + spk[3:23])
    if n == 23 and spk[:2] == b"\xa9\x14" and spk[22] == 0x87:
        return _b58check_encode(bytes([P2SH]) + spk[2:22])
    if 4 <= n <= 42 and (spk[0] == 0 or 0x51 <= spk[0] <= 0x60) and spk[1] == n - 2:
        ver = spk[0] - 0x50 if spk[0] else 0
        if ver == 0 and n - 2 not in (20, 32):
            return None
        return _segwit_encode(ver, spk[2:])
    return None


# ---------- Transactions ----------
def _varint(b, i):
    v = b[i]
    if v < 0xFD:
        return v, i + 1
    size = {0xFD: 2, 0xFE: 4, 0xFF: 8}[v]
    return int.from_bytes(b[i + 1:i + 1 + size], "little"), i + 1 + size


def parse_tx(raw):
    """Inputs as (spent txid or None for coinbase, output index) and outputs as (sats, address)."""
    i = 4
    segwit = raw[4] == 0 and raw[5] == 1
    if segwit:
        i = 6
    n, i = _varint(raw, i)
    vin = []
    for _ in range(n):
        prev, idx = raw[i:i + 32][::-1].hex(), int.from_bytes(raw[i + 32:i + 36], "little")
        ln, i = _varint(raw, i + 36)
        i += ln + 4
        vin.append((None, 0) if prev == "0" * 64 and idx == 0xFFFFFFFF else (prev, idx))
    n, i = _varint(raw, i)
    vout = []
    for _ in range(n):
        value = int.from_bytes(raw[i:i + 8], "little")
        ln, i = _varint(raw, i + 8)
        vout.append((value, script_to_address(raw[i:i + ln])))
        i += ln
    return {"vin": vin, "vout": vout}


class _LRU:
    def __init__(self, size):
        self.size, self.d, self.lock = size, OrderedDict(), threading.Lock()

    def clear(self):
        with self.lock:
            self.d.clear()

    def get(self, k):
        with self.lock:
            v = self.d.get(k)
            if v is not None:
                self.d.move_to_end(k)
            return v

    def put(self, k, v):
        with self.lock:
            self.d[k] = v
            self.d.move_to_end(k)
            while len(self.d) > self.size:
                self.d.popitem(last=False)


# Parsed transactions and block times never change once confirmed, so they are kept in
# memory (not on disk) to make the next scan much faster.
TXS = _LRU(50000)
TIMES = _LRU(200000)


# ---------- Protocol ----------
class Client:
    def __init__(self, url, timeout=60, connect=None, outside=False):
        """connect(host, port) -> socket, to go through Tor; plain TCP otherwise, and only to your
        own network unless outside (the page warned about that server)."""
        m = URL.match(url)
        if not m:
            raise ElectrumError("Electrum server must look like tcp://host:port or ssl://host:port")
        scheme, host, port = m[1], m[2].strip("[]"), int(m[3])
        if connect:
            sock = connect(host, port)
        else:
            sock = (socket.create_connection if outside else home.connect)((host, port), timeout=timeout)
        if scheme == "ssl":
            # Personal servers (Fulcrum, Electrs behind a proxy) use self-signed certificates.
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(sock, server_hostname=host)
        self.sock = sock
        self.f = sock.makefile("rwb")
        self.next_id = 0
        self.call("server.version", ["orange-dots", "1.4"])

    def close(self):
        try:
            self.f.close()
            self.sock.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def call(self, method, params):
        return self.call_many([(method, params)])[0]

    def call_many(self, calls):
        out = []
        for k in range(0, len(calls), BATCH):
            chunk = calls[k:k + BATCH]
            ids = []
            for method, params in chunk:
                self.next_id += 1
                ids.append(self.next_id)
                msg = {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params}
                self.f.write(json.dumps(msg).encode() + b"\n")
            self.f.flush()
            got = {}
            while len(got) < len(ids):
                line = self.f.readline()
                if not line:
                    raise ElectrumError("The Electrum server closed the connection")
                msg = json.loads(line)
                if msg.get("id") is None:
                    continue  # subscription notifications
                if msg.get("error"):
                    err = msg["error"]
                    raise ElectrumError(err.get("message", str(err)) if isinstance(err, dict) else str(err))
                got[msg["id"]] = msg.get("result")
            out += [got[i] for i in ids]
        return out


def _load_txs(c, txids):
    missing = [t for t in dict.fromkeys(txids) if TXS.get(t) is None]
    raws = c.call_many([("blockchain.transaction.get", [t]) for t in missing])
    for t, raw in zip(missing, raws):
        TXS.put(t, parse_tx(bytes.fromhex(raw)))


def _load_times(c, heights):
    missing = [h for h in set(heights) if TIMES.get(h) is None]
    headers = c.call_many([("blockchain.block.header", [h]) for h in missing])
    for h, hdr in zip(missing, headers):
        TIMES.put(h, int.from_bytes(bytes.fromhex(hdr)[68:72], "little"))


# Idle connections kept open per server, so a wallet scan does not open (and handshake)
# one connection per address. Not used through Tor, where each address gets its own
# connection and circuit on purpose.
_IDLE = {}
_IDLE_LOCK = threading.Lock()
IDLE_MAX = 4        # per server: the page sends at most 4 addresses at a time
IDLE_SECONDS = 60   # servers may drop quiet connections; older ones are not reused


def _acquire(url, outside=False):
    """(client, reused) for url: an idle connection if a recent one is open, else a new one."""
    now = time.monotonic()
    with _IDLE_LOCK:
        pool = _IDLE.get((url, outside), [])
        while pool:
            c, since = pool.pop()
            if now - since < IDLE_SECONDS:
                return c, True
            c.close()
    return Client(url, outside=outside), False


def _release(url, c, outside=False):
    with _IDLE_LOCK:
        pool = _IDLE.setdefault((url, outside), [])
        if len(pool) < IDLE_MAX:
            pool.append((c, time.monotonic()))
            return
    c.close()


def close_idle():
    """Close every kept connection (tests, shutdown)."""
    with _IDLE_LOCK:
        pools = list(_IDLE.values())
        _IDLE.clear()
    for pool in pools:
        for c, _ in pool:
            c.close()


def forget():
    """Drop the transactions and block times kept in memory."""
    TXS.clear()
    TIMES.clear()


def _history(c, scripthash):
    hist = c.call("blockchain.scripthash.get_history", [scripthash]) or []
    txids = [h["tx_hash"] for h in hist]
    _load_txs(c, txids)
    _load_txs(c, [p for t in txids for p, _ in TXS.get(t)["vin"] if p])
    _load_times(c, [h["height"] for h in hist if h["height"] > 0])
    return hist


def address_txs(url, addr, connect=None, outside=False):
    """Transactions of a mainnet address, in the mempool/Esplora format the app reads."""
    spk = address_to_script(addr)
    scripthash = hashlib.sha256(spk).digest()[::-1].hex()
    if connect:  # through Tor: a fresh connection (and circuit) for this address
        with Client(url, connect=connect) as c:
            hist = _history(c, scripthash)
    else:
        for attempt in (1, 2):
            c, reused = _acquire(url, outside)
            try:
                hist = _history(c, scripthash)
            except (OSError, ElectrumError, ValueError):
                c.close()
                if reused and attempt == 1:
                    continue  # the kept connection had gone stale: retry once on a new one
                raise
            _release(url, c, outside)
            break
    out = []
    for h in hist:
        tx = TXS.get(h["tx_hash"])
        vin = []
        for prev, n in tx["vin"]:
            if prev is None:
                vin.append({"is_coinbase": True, "prevout": None})
            else:
                value, address = TXS.get(prev)["vout"][n]
                vin.append({"prevout": {"scriptpubkey_address": address, "value": value}})
        status = {"confirmed": h["height"] > 0}
        if status["confirmed"]:
            status.update(block_height=h["height"], block_time=TIMES.get(h["height"]))
        out.append({
            "txid": h["tx_hash"],
            "status": status,
            "vin": vin,
            "vout": [{"scriptpubkey_address": a, "value": v} for v, a in tx["vout"]],
        })
    out.sort(key=lambda x: (x["status"]["confirmed"], x["status"].get("block_height", 0)), reverse=True)
    return out

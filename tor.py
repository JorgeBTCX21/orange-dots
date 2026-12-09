"""Tor support for Orange Dots: a small SOCKS5 client (Python standard library only).

Requests go through the Tor SOCKS port of Tor Browser (9150) or of the Tor service (9050).
Names are resolved by Tor, never by this computer's DNS. Each request carries a SOCKS
username: Tor puts different usernames on different circuits (IsolateSOCKSAuth, on by
default), so each address can travel on its own circuit and exit.
"""
import http.client
import secrets
import socket
import ssl
import urllib.parse

# Published by mempool.space itself in its Onion-Location header.
MEMPOOL_ONION = "http://mempoolhqx4isw62xs7abwphsq7ldayuidyx2v2oethdhhj6mlo2r6ad.onion"
PORTS = (9150, 9050)  # Tor Browser, Tor service
SESSION = secrets.token_hex(8)  # new circuits after every restart of the app

SOCKS_ERRORS = {
    1: "general failure", 2: "not allowed", 3: "network unreachable", 4: "host unreachable",
    5: "connection refused", 6: "TTL expired", 7: "command not supported", 8: "address type not supported",
}


class TorError(Exception):
    pass


def _recv(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise TorError("the Tor proxy closed the connection")
        data += chunk
    return data


def _is_socks(host, port, timeout=1):
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.sendall(b"\x05\x01\x02")
            return _recv(s, 2) == b"\x05\x02"
    except OSError:
        return False
    except TorError:
        return False


def find_proxy(configured=None):
    """(host, port) of a working Tor SOCKS proxy, or None."""
    if configured:
        host, _, port = configured.rpartition(":")
        if not port.isdigit():  # e.g. ":" when Umbrel's Tor variables are empty
            return None
        candidates = [(host or "127.0.0.1", int(port))]
    else:
        candidates = [("127.0.0.1", p) for p in PORTS]
    for host, port in candidates:
        if _is_socks(host, port):
            return host, port
    return None


def connect(proxy, host, port, isolation=None, timeout=90):
    """A socket to host:port through Tor. Same isolation key, same circuit."""
    s = socket.create_connection(proxy, timeout=timeout)
    try:
        s.sendall(b"\x05\x01\x02")  # SOCKS5, username/password authentication
        if _recv(s, 2) != b"\x05\x02":
            raise TorError("this port is not a Tor SOCKS proxy")
        user = f"orange-dots-{SESSION}-{isolation or secrets.token_hex(8)}".encode()[:255]
        s.sendall(b"\x01" + bytes([len(user)]) + user + b"\x01x")
        if _recv(s, 2)[1] != 0:
            raise TorError("the Tor proxy refused the authentication")
        name = host.encode("idna")
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(name)]) + name + port.to_bytes(2, "big"))
        head = _recv(s, 4)
        if head[1] != 0:
            raise TorError(f"Tor could not reach {host}: {SOCKS_ERRORS.get(head[1], head[1])}")
        atyp = head[3]
        size = 4 if atyp == 1 else 16 if atyp == 4 else _recv(s, 1)[0]
        _recv(s, size + 2)  # bound address and port, unused
        return s
    except Exception:
        s.close()
        raise


def get(url, proxy, isolation=None, timeout=90):
    """HTTP(S) GET through Tor: (status, body, content type)."""
    u = urllib.parse.urlsplit(url)
    https = u.scheme == "https"
    port = u.port or (443 if https else 80)
    sock = connect(proxy, u.hostname, port, isolation, timeout)
    if https:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
    conn = http.client.HTTPConnection(u.hostname, port, timeout=timeout)
    conn.sock = sock
    try:
        conn.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""),
                     headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        r = conn.getresponse()
        return r.status, r.read(), r.getheader("Content-Type", "application/json")
    finally:
        conn.close()

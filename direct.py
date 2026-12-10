"""Direct (not Tor) requests to a public mempool: paced, over a few kept connections.

mempool.space limits address lookups. Measured in December 2026: about 20 in a burst, then one
every 3 seconds. Going faster gets "429 Too Many Requests", and insisting gets this computer
blocked for a while: connections, even open ones, just hang. So lookups wait here for their
turn, and the limit is respected rather than dodged by moving to another of its IPs.

Connections are reused, and an IP that cannot be reached within a few seconds is skipped for
a while in favour of the next one. Python standard library only.
"""
import http.client
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import home

USER_AGENT = "orange-dots"
CONNECT_SECONDS = 5  # per IP, TCP and TLS each
READ_SECONDS = 60
SKIP_SECONDS = 120   # an IP that failed is tried last during this time
IDLE_MAX = 4         # per server: the page sends at most 4 requests at a time
IDLE_SECONDS = 30    # servers drop quiet connections; older ones are not reused

# Address lookups, a little under what mempool.space allows. Other servers (PUBLIC_URL) set
# their own rules and are not paced.
PACED_HOSTS = {"mempool.space"}
BURST = 18
EVERY_SECONDS = 3.4
PENALTY = 3          # lookups' worth of extra wait after a 429


class Gone(Exception):
    """The page closed the request (search cancelled): nothing more is sent."""


class Pace:
    """Token bucket: `burst` at once, then one every `every` seconds."""

    def __init__(self, burst, every, clock=time.monotonic, sleep=time.sleep):
        self.burst, self.every, self.clock, self.sleep = burst, every, clock, sleep
        self.tokens, self.at, self.lock = float(burst), clock(), threading.Lock()

    def _refill(self):
        now = self.clock()
        self.tokens = min(self.burst, self.tokens + (now - self.at) / self.every)
        self.at = now

    def wait(self, alive=None):
        """Wait for a turn. alive() says whether the page still wants the answer: if it gave up
        meanwhile, the turn is returned and Gone raised."""
        with self.lock:
            self._refill()
            self.tokens -= 1  # below zero: the turns already given to others come first
            delay = -self.tokens * self.every
        while alive and delay > 0:
            if not alive():
                with self.lock:
                    self.tokens += 1
                raise Gone
            step = min(delay, 0.25)
            self.sleep(step)
            delay -= step
        if delay > 0:
            self.sleep(delay)

    def slow_down(self):
        """The server said 429 (another program on this network, a restart of the app...)."""
        with self.lock:
            self._refill()
            self.tokens = min(self.tokens, 0) - PENALTY


PACE = Pace(BURST, EVERY_SECONDS)

_LOCK = threading.Lock()
_IDLE = {}     # (scheme, host, port) -> [(connection, since)]
_SKIP = {}     # (ip, port) -> time until which it is tried last
_LAST_OK = {}  # (scheme, host, port) -> IP that answered last


def _candidates(key):
    """The server's IPs: the one that answered last first, those that failed recently last."""
    _, host, port = key
    ips = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    now = time.monotonic()
    with _LOCK:
        last = _LAST_OK.get(key)
        return sorted(ips, key=lambda ip: (_SKIP.get((ip, port), 0) > now, ip != last))


def _open(key):
    """A new connection to the first IP that answers. The certificate is always checked
    against the server's name, whatever the IP."""
    scheme, host, port = key
    error = None
    for ip in _candidates(key):
        sock = None
        try:
            sock = socket.create_connection((ip, port), timeout=CONNECT_SECONDS)
            if scheme == "https":
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            sock.settimeout(READ_SECONDS)
        except OSError as e:  # includes timeouts and TLS errors
            error = e
            if sock:
                sock.close()
            with _LOCK:
                _SKIP[(ip, port)] = time.monotonic() + SKIP_SECONDS
            continue
        with _LOCK:
            _SKIP.pop((ip, port), None)
            _LAST_OK[key] = ip
        cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        conn = cls(host, port, timeout=READ_SECONDS)
        conn.sock = sock
        return conn
    raise error or OSError("no address found")


def _acquire(key):
    """An idle connection if a recent one is open, else None."""
    now = time.monotonic()
    with _LOCK:
        pool = _IDLE.get(key, [])
        while pool:
            conn, since = pool.pop()
            if now - since < IDLE_SECONDS:
                return conn
            conn.close()
    return None


def _release(key, conn):
    with _LOCK:
        pool = _IDLE.setdefault(key, [])
        if len(pool) < IDLE_MAX:
            pool.append((conn, time.monotonic()))
            return
    conn.close()


def reset():
    """Close every kept connection and forget which IPs failed (tests)."""
    with _LOCK:
        conns = [c for pool in _IDLE.values() for c, _ in pool]
        _IDLE.clear()
        _SKIP.clear()
        _LAST_OK.clear()
    for c in conns:
        c.close()


def _ask(conn, target):
    conn.request("GET", target, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    r = conn.getresponse()
    return r.status, r.read(), r.getheader("Content-Type", "application/json"), r.will_close


def _urllib(url):
    """One connection per request, with the system's proxy settings. Redirects are followed only
    within the same host: the server you chose, and nobody else, gets the address."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.build_opener(_SameHost).open(req, timeout=READ_SECONDS) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "application/json")
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.read(), e.headers.get("Content-Type", "text/plain")


class _SameHost(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to the same host name (http to https, a missing slash...)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = (urllib.parse.urlsplit(u).hostname for u in (req.full_url, newurl))
        if old != new:
            raise OSError(f"it redirects to another server ({new}), so nothing was sent there")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _HomeHTTP(http.client.HTTPConnection):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._create_connection = home.connect


class _HomeHTTPS(http.client.HTTPSConnection):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._create_connection = home.connect


class _HomeHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HomeHTTP, req)


class _HomeHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HomeHTTPS, req)


# Your own mempool. The system's proxy settings are ignored on purpose (a proxy would read every
# address), and so are redirects to other servers.
_STRAIGHT = (urllib.request.ProxyHandler({}), _SameHost)
_OUTSIDE = urllib.request.build_opener(*_STRAIGHT)
_HOME = urllib.request.build_opener(*_STRAIGHT, _HomeHTTPHandler, _HomeHTTPSHandler)


def get_node(url, outside=False):
    """HTTP(S) GET to your own mempool, straight to it: (status, body, content type).
    outside: it may be on the internet (the page warned about it)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with (_OUTSIDE if outside else _HOME).open(req, timeout=READ_SECONDS) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "application/json")
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.read(), "text/plain; charset=utf-8"
    except urllib.error.URLError as e:
        raise e.reason if isinstance(e.reason, home.NotHome) else e


def get(url, alive=None):
    """HTTP(S) GET: (status, body, content type). Raises OSError, HTTPException or Gone."""
    u = urllib.parse.urlsplit(url)
    if urllib.request.getproxies().get(u.scheme) and not urllib.request.proxy_bypass(u.hostname):
        return _urllib(url)  # this computer reaches the internet through a proxy: respect it
    key = (u.scheme, u.hostname, u.port or (443 if u.scheme == "https" else 80))
    target = (u.path or "/") + (f"?{u.query}" if u.query else "")
    paced = u.hostname in PACED_HOSTS and "/address/" in u.path
    if paced:
        PACE.wait(alive)
    while True:
        conn = _acquire(key)
        reused = conn is not None
        conn = conn or _open(key)
        try:
            status, body, ctype, closing = _ask(conn, target)
        except (OSError, http.client.HTTPException) as e:
            conn.close()
            if reused and not isinstance(e, socket.timeout):
                continue  # the kept connection had gone stale: try the next one, or a new one
            raise
        if closing:
            conn.close()
        else:
            _release(key, conn)
        if paced and status == 429:
            PACE.slow_down()
        if status in (301, 302, 303, 307, 308):
            return _urllib(url)
        return status, body, ctype

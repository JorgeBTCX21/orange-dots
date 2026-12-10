"""Connections that must stay on your own network (your mempool, your Electrum server).

A name such as "umbrel.local" or "node.lan" looks local, but whoever answers the DNS decides
where it leads: some providers send unknown names to their own servers. So the real IP is
checked before connecting, and nothing is sent when it is on the internet. The page may lift
this only for a server it has already warned about. Python standard library only.
"""
import ipaddress
import socket

NETS = [ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
    "100.64.0.0/10",  # Tailscale
    "::1/128", "fc00::/7", "fe80::/10")]


class NotHome(OSError):
    pass


def _own_ip(ip):
    """This computer's address when talking to ip (a UDP connect sends nothing)."""
    with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as s:
        s.connect((ip, 9))
        return s.getsockname()[0]


def is_home(ip):
    """A private or Tailscale IP, or an IPv6 of the same home network (same /64 as this computer)."""
    addr = ipaddress.ip_address(ip.partition("%")[0])
    addr = getattr(addr, "ipv4_mapped", None) or addr
    if any(addr.version == n.version and addr in n for n in NETS):
        return True
    if addr.version == 6:
        try:
            return ipaddress.ip_address(_own_ip(ip)) in ipaddress.ip_network(f"{addr}/64", strict=False)
        except (OSError, ValueError):
            return False
    return False


def connect(address, timeout=60, source_address=None):
    """Like socket.create_connection, but only to your own network."""
    host, port = address
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    mine = [a for a in found if is_home(a[4][0])]
    if not mine:
        raise NotHome(f"{host} leads to {found[0][4][0]}, which is on the internet and not on your network. "
                      "Nothing was sent. If that server is right, type its IP")
    error = None
    for family, kind, proto, _, where in mine:
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout)
            sock.connect(where)
            return sock
        except OSError as e:
            sock.close()
            error = e
    raise error

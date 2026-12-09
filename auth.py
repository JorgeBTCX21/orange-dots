"""Optional password to open Orange Dots (Python standard library only).

The password is never stored: only a PBKDF2-SHA256 hash with a random salt, in a small
JSON file (desktop: the user's settings folder; Docker/Umbrel: /data). APP_PASSWORD, set
when the server starts, takes precedence and cannot be changed from the page.

Sessions live in memory: an HttpOnly, SameSite=Strict cookie holding a random token,
valid for 12 hours or until the server restarts. Wrong passwords are slowed down and,
after several in a row from the same address, refused for a while.
"""
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time

ITERATIONS = 600_000
SESSION_SECONDS = 12 * 3600
MIN_LENGTH = 8
MAX_FAILS = 5        # wrong passwords in a row from one address...
LOCK_SECONDS = 60    # ...lock it out for this long
COOKIE = "orange_dots_session"


def default_file():
    """Where the desktop app keeps its password hash."""
    if os.name == "nt":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(root, "OrangeDots", "auth.json")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/OrangeDots/auth.json")
    root = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(root, "orange-dots", "auth.json")


def _hash(password, salt, iterations):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


class AuthError(Exception):
    pass


class Auth:
    def __init__(self, path=None, fixed_password=None):
        self.path = path
        self.fixed = bool(fixed_password)
        self.lock = threading.Lock()
        self.sessions = {}   # token -> expiry
        self.fails = {}      # client address -> (count, locked until)
        self.record = None   # {"salt", "hash", "iterations"}
        if fixed_password:
            salt = secrets.token_bytes(16)
            self.record = {"salt": salt.hex(), "hash": _hash(fixed_password, salt, ITERATIONS).hex(), "iterations": ITERATIONS}
        elif path and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    rec = json.load(f)
                if {"salt", "hash", "iterations"} <= set(rec):
                    self.record = rec
            except (OSError, ValueError):
                pass

    # ----- password -----
    def enabled(self):
        return self.record is not None

    def can_change(self):
        return not self.fixed and bool(self.path)

    def _matches(self, password):
        rec = self.record
        got = _hash(password or "", bytes.fromhex(rec["salt"]), int(rec["iterations"]))
        return hmac.compare_digest(got, bytes.fromhex(rec["hash"]))

    def locked_for(self, client):
        count, until = self.fails.get(client, (0, 0))
        return max(0, int(until - time.time()))

    def check(self, password, client):
        """True if the password is right. Raises AuthError while the client is locked out."""
        wait = self.locked_for(client)
        if wait:
            raise AuthError(f"locked:{wait}")
        if self.enabled() and self._matches(password):
            self.fails.pop(client, None)
            return True
        count = self.fails.get(client, (0, 0))[0] + 1
        self.fails[client] = (0, time.time() + LOCK_SECONDS) if count >= MAX_FAILS else (count, 0)
        time.sleep(1)  # slows down guessing even before the lockout
        return False

    def set_password(self, new):
        """New password ('' removes it). Logs every other session out."""
        if not self.can_change():
            raise AuthError("fixed")
        if new and len(new) < MIN_LENGTH:
            raise AuthError("short")
        if new:
            salt = secrets.token_bytes(16)
            rec = {"salt": salt.hex(), "hash": _hash(new, salt, ITERATIONS).hex(), "iterations": ITERATIONS}
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(rec, f)
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, self.path)
            self.record = rec
        else:
            if os.path.isfile(self.path):
                os.remove(self.path)
            self.record = None
        with self.lock:
            self.sessions.clear()

    # ----- sessions -----
    def new_session(self):
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            self.sessions = {t: e for t, e in self.sessions.items() if e > now}
            self.sessions[token] = now + SESSION_SECONDS
        return token

    def valid(self, token):
        if not token:
            return False
        with self.lock:
            exp = self.sessions.get(token)
            if exp and exp > time.time():
                return True
            self.sessions.pop(token, None)
        return False

    def drop(self, token):
        with self.lock:
            self.sessions.pop(token, None)


def token_from(cookie_header):
    for part in (cookie_header or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return value
    return None


def cookie(token, max_age=SESSION_SECONDS):
    return f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}"

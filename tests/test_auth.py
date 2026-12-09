"""Password tests: with a password, nothing but the login page is served without a session.

Run: python -m unittest discover -s tests
"""
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import auth  # noqa: E402
import server  # noqa: E402
from test_privacy import ADDR, Upstream, serve  # noqa: E402

auth.ITERATIONS = 1000  # fast hashing for the tests


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def call(url, method="GET", body=None, cookie=None, header=True):
    headers = {"X-Orange-Dots": "1"} if header else {}
    if cookie:
        headers["Cookie"] = cookie
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def session_of(headers):
    raw = headers.get("Set-Cookie", "")
    return raw.split(";")[0] if raw.startswith(auth.COOKIE + "=") else None


class Password(unittest.TestCase):
    def setUp(self):
        auth.time.sleep = lambda s: None  # skip the slow-down on wrong passwords
        self.dir = tempfile.mkdtemp()
        self.file = os.path.join(self.dir, "sub", "auth.json")
        self.gate = auth.Auth(self.file)
        self.node, node_url = serve(Upstream, "node")
        cfg = {"sources": ["node"], "defaultSource": "node", "testnets": [], "explorers": {}}
        self.app, self.url = serve(server.make_handler({"node": node_url}, {}, cfg, gate=self.gate))
        Upstream.hits.clear()

    def set_password(self, pw, cookie=None, current=""):
        return call(self.url + "/auth/password", "POST", {"current": current, "new": pw}, cookie)

    def test_open_without_password(self):
        self.assertEqual(call(self.url + "/config.json")[0], 200)
        code, _, body = call(self.url + "/auth/status")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["enabled"], False)

    def test_everything_locked_after_setting_one(self):
        code, headers, _ = self.set_password("correct horse")
        self.assertEqual(code, 200)
        self.assertTrue(os.path.isfile(self.file))
        with open(self.file) as f:
            self.assertNotIn("correct horse", f.read())  # only a salted hash is kept
        self.assertIsNotNone(session_of(headers))  # whoever set it stays logged in
        for path in ("/config.json", f"/api/node/address/{ADDR}/txs", "/tor-status", "/auth/status"):
            self.assertEqual(call(self.url + path)[0], 401, path)
        for path in ("/", "/index.html", "/app.js"):
            code, h, _ = call(self.url + path)
            self.assertEqual((code, h.get("Location")), (302, "/login.html"), path)
        for path in ("/login.html", "/login.js", "/styles.css"):
            self.assertEqual(call(self.url + path)[0], 200, path)
        self.assertEqual(Upstream.hits, [])

    def test_login_logout(self):
        self.set_password("correct horse")
        code, _, _ = call(self.url + "/auth/login", "POST", {"password": "wrong one"})
        self.assertEqual(code, 401)
        code, headers, _ = call(self.url + "/auth/login", "POST", {"password": "correct horse"})
        self.assertEqual(code, 200)
        cookie = session_of(headers)
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertEqual(call(self.url + "/config.json", cookie=cookie)[0], 200)
        self.assertEqual(call(self.url + f"/api/node/address/{ADDR}/txs", cookie=cookie)[0], 200)
        call(self.url + "/auth/logout", "POST", {}, cookie)
        self.assertEqual(call(self.url + "/config.json", cookie=cookie)[0], 401)

    def test_lockout(self):
        self.set_password("correct horse")
        for _ in range(auth.MAX_FAILS):
            call(self.url + "/auth/login", "POST", {"password": "nope"})
        code, _, body = call(self.url + "/auth/login", "POST", {"password": "correct horse"})
        self.assertEqual(code, 429)  # even the right password waits out the lockout
        self.assertEqual(json.loads(body)["error"], "locked")

    def test_change_needs_current_password(self):
        _, headers, _ = self.set_password("correct horse")
        cookie = session_of(headers)
        self.assertEqual(self.set_password("another pass", cookie, current="bad guess")[0], 401)
        code, headers, _ = self.set_password("another pass", cookie, current="correct horse")
        self.assertEqual(code, 200)
        self.assertEqual(call(self.url + "/config.json", cookie=cookie)[0], 401)  # old sessions are logged out
        code, _, _ = call(self.url + "/auth/login", "POST", {"password": "another pass"})
        self.assertEqual(code, 200)

    def test_remove(self):
        _, headers, _ = self.set_password("correct horse")
        code, _, _ = self.set_password("", session_of(headers), current="correct horse")
        self.assertEqual(code, 200)
        self.assertFalse(os.path.isfile(self.file))
        self.assertEqual(call(self.url + "/config.json")[0], 200)

    def test_change_needs_login(self):
        self.set_password("correct horse")
        self.assertEqual(self.set_password("hijacked!!", None, current="correct horse")[0], 401)

    def test_short_password(self):
        code, _, body = self.set_password("short")
        self.assertEqual(code, 400)
        self.assertFalse(os.path.isfile(self.file))

    def test_header_required(self):
        code, _, _ = call(self.url + "/auth/password", "POST", {"new": "correct horse"}, header=False)
        self.assertEqual(code, 403)
        self.assertFalse(os.path.isfile(self.file))

    def test_survives_restart(self):
        self.set_password("correct horse")
        again = auth.Auth(self.file)
        self.assertTrue(again.enabled())
        self.assertTrue(again.check("correct horse", "x"))

    def test_fixed_password(self):
        gate = auth.Auth(self.file, "from the env")
        self.assertTrue(gate.enabled())
        self.assertFalse(gate.can_change())
        with self.assertRaises(auth.AuthError):
            gate.set_password("something else")


if __name__ == "__main__":
    unittest.main()

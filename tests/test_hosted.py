"""End-to-end tests of the hosted server's sign-in and tool call.

Run from the repository root:  python -m unittest tests.test_hosted
Needs data/ste-dict.json.
"""

import base64
import hashlib
import re
import secrets
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hosted"))

import server  # noqa: E402
import totp  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

BASE = "https://ste.example"
REDIRECT = "https://claude.ai/api/mcp/auth_callback"
EMAIL = "person@example.com"
PASSWORD = "correct horse battery"


class HostedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        folder = Path(self.tmp.name)
        self.allow = folder / "allow.txt"
        self.allow.write_text(f"# people\n{EMAIL.upper()}\n", encoding="utf-8")
        app, self.store = server.build(BASE, folder / "db.sqlite", self.allow, {"claude.ai"})
        self.context = TestClient(app, base_url=BASE, follow_redirects=False)
        self.client = self.context.__enter__()

    def tearDown(self):
        self.context.__exit__(None, None, None)
        self.store.db.close()
        self.tmp.cleanup()

    def register(self, redirect=REDIRECT):
        return self.client.post("/register", json={
            "redirect_uris": [redirect],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        })

    def begin(self):
        client_id = self.register().json()["client_id"]
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        response = self.client.get("/authorize", params={
            "client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code",
            "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz",
            "resource": f"{BASE}/mcp",
        })
        self.assertEqual(response.status_code, 302, response.text)
        rid = parse_qs(urlparse(response.headers["location"]).query)["rid"][0]
        return client_id, verifier, rid

    def login(self, rid, email=EMAIL, password=PASSWORD, confirm=PASSWORD):
        return self.client.post("/login", data={
            "rid": rid, "email": email, "password": password, "confirm": confirm})

    def tokens(self):
        client_id, verifier, rid = self.begin()
        response = self.login(rid)
        self.assertEqual(response.status_code, 303, response.text)
        query = parse_qs(urlparse(response.headers["location"]).query)
        self.assertEqual(query["state"], ["xyz"])
        form = {"grant_type": "authorization_code", "code": query["code"][0], "client_id": client_id,
                "redirect_uri": REDIRECT, "code_verifier": verifier}
        issued = self.client.post("/token", data=form)
        self.assertEqual(issued.status_code, 200, issued.text)
        self.assertEqual(self.client.post("/token", data=form).status_code, 400, "code is single use")
        return client_id, issued.json()

    def call(self, token, text="Click Save.\n"):
        headers = {"Accept": "application/json, text/event-stream"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return self.client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "validate_ste_text", "arguments": {"text": text}}})

    def test_no_token_points_to_metadata(self):
        response = self.call(None)
        self.assertEqual(response.status_code, 401)
        self.assertIn("oauth-protected-resource", response.headers["www-authenticate"])
        self.assertEqual(self.client.get("/.well-known/oauth-protected-resource/mcp").status_code, 200)
        self.assertEqual(self.client.get("/.well-known/oauth-authorization-server").status_code, 200)

    def test_sign_in_and_validate(self):
        _, issued = self.tokens()
        response = self.call(issued["access_token"])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("violations", response.text)

    def test_only_validate_text_is_offered(self):
        _, issued = self.tokens()
        response = self.client.post("/mcp", headers={
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {issued['access_token']}",
        }, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        self.assertEqual([t["name"] for t in response.json()["result"]["tools"]], ["validate_ste_text"])

    def test_unlisted_address_is_refused(self):
        _, _, rid = self.begin()
        response = self.login(rid, email="stranger@example.com")
        self.assertEqual(response.status_code, 401)

    def test_first_password_needs_confirmation_and_then_sticks(self):
        _, _, rid = self.begin()
        self.assertEqual(self.login(rid, confirm="different password").status_code, 401)
        self.assertEqual(self.login(rid, password="short", confirm="short").status_code, 401)
        self.assertEqual(self.login(rid).status_code, 303)
        _, _, rid = self.begin()
        self.assertEqual(self.login(rid, password="another password", confirm="another password").status_code, 401)
        self.assertEqual(self.login(rid, confirm="").status_code, 303)

    def test_lockout_after_failures(self):
        _, _, rid = self.begin()
        self.assertEqual(self.login(rid).status_code, 303)
        _, _, rid = self.begin()
        for _ in range(5):
            self.login(rid, password="wrong password!")
        self.assertEqual(self.login(rid).status_code, 401)

    def test_stranger_cannot_lock_out_the_owner(self):
        _, _, rid = self.begin()
        self.assertEqual(self.login(rid).status_code, 303)
        for _ in range(6):
            self.assertFalse(self.store.check_password(EMAIL, "wrong password!", "", "203.0.113.9"))
        self.assertTrue(self.store.check_password(EMAIL, PASSWORD, "", "198.51.100.7"))

    def test_full_registration_table_drops_the_oldest_unused_app(self):
        first = self.register().json()["client_id"]
        self.store.db.execute("UPDATE clients SET created=created-3600")
        import auth
        limit, auth.MAX_CLIENTS = auth.MAX_CLIENTS, 1
        try:
            self.assertEqual(self.register().status_code, 201)
        finally:
            auth.MAX_CLIENTS = limit
        self.assertIsNone(self.store.db.execute("SELECT 1 FROM clients WHERE client_id=?", (first,)).fetchone())

    def test_oversized_input_is_refused(self):
        _, issued = self.tokens()
        for text in ("`" * 5000, "a\n" * 40000):
            self.assertIn("payload_too_large", self.call(issued["access_token"], text).text)
        self.assertNotIn("project-terms", self.call(issued["access_token"]).text)

    def test_removing_the_address_cuts_access(self):
        client_id, issued = self.tokens()
        self.allow.write_text("", encoding="utf-8")
        self.assertEqual(self.call(issued["access_token"]).status_code, 401)
        refreshed = self.client.post("/token", data={
            "grant_type": "refresh_token", "refresh_token": issued["refresh_token"], "client_id": client_id})
        self.assertEqual(refreshed.status_code, 400)

    def test_refresh_rotates(self):
        client_id, issued = self.tokens()
        form = {"grant_type": "refresh_token", "refresh_token": issued["refresh_token"], "client_id": client_id}
        new = self.client.post("/token", data=form)
        self.assertEqual(new.status_code, 200, new.text)
        self.assertEqual(self.client.post("/token", data=form).status_code, 400)
        self.assertEqual(self.call(issued["access_token"]).status_code, 401)
        self.assertEqual(self.call(new.json()["access_token"]).status_code, 200)

    def test_reset_cancels_an_unused_code(self):
        client_id, verifier, rid = self.begin()
        code = parse_qs(urlparse(self.login(rid).headers["location"]).query)["code"][0]
        self.store.reset_user(EMAIL)
        response = self.client.post("/token", data={
            "grant_type": "authorization_code", "code": code, "client_id": client_id,
            "redirect_uri": REDIRECT, "code_verifier": verifier})
        self.assertEqual(response.status_code, 400)

    def test_foreign_redirect_is_refused(self):
        for bad in ("https://evil.example/cb", "http://evil.example/cb", "https://claude.ai.evil.example/cb",
                    "javascript:alert(1)"):
            self.assertEqual(self.register(bad).status_code, 400, bad)
        self.assertEqual(self.register("http://127.0.0.1:5555/cb").status_code, 201)

    def test_login_page_shows_destination(self):
        _, _, rid = self.begin()
        response = self.client.get("/login", params={"rid": rid})
        self.assertIn("claude.ai", response.text)
        self.assertEqual(self.client.get("/login", params={"rid": "nope"}).status_code, 400)
        sheet = self.client.get("/static/tabler.min.css")
        self.assertEqual(sheet.status_code, 200)
        self.assertIn("Tabler", sheet.text[:200])


class AdminTest(unittest.TestCase):
    setUp = HostedTest.setUp
    tearDown = HostedTest.tearDown
    ADMIN = "boss@example.com"
    ADMIN_PASSWORD = "a long admin password"

    def make_admin(self):
        self.secret = totp.new_secret()
        self.store.set_admin(self.ADMIN, self.ADMIN_PASSWORD, self.secret)

    def sign_in(self, password=ADMIN_PASSWORD, code=None, origin=BASE):
        code = code or totp.code_at(self.secret, int(time.time() // 30))
        return self.client.post("/admin/login", headers={"Origin": origin},
                                data={"email": self.ADMIN, "password": password, "code": code})

    def act(self, action, email, csrf=None, origin=BASE):
        csrf = csrf or re.search(r'name="csrf" value="([^"]+)"', self.client.get("/admin").text).group(1)
        return self.client.post("/admin/people", headers={"Origin": origin},
                                data={"csrf": csrf, "action": action, "email": email})

    def test_totp_matches_the_standard_vector(self):
        secret = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(totp.code_at(secret, 59 // 30), "287082")

    def test_both_factors_are_needed_and_a_code_works_once(self):
        self.make_admin()
        self.assertEqual(self.sign_in(password="wrong password here").status_code, 401)
        self.assertEqual(self.sign_in(code="000000x").status_code, 401)
        code = totp.code_at(self.secret, int(time.time() // 30))
        first = self.sign_in(code=code)
        self.assertEqual(first.status_code, 303, first.text)
        cookie = first.headers["set-cookie"].lower()
        for flag in ("__host-ste_admin=", "secure", "httponly", "samesite=strict"):
            self.assertIn(flag, cookie)
        self.client.cookies.clear()
        self.assertEqual(self.sign_in(code=code).status_code, 401, "a used code")

    def test_a_non_ascii_code_fails_like_any_other(self):
        self.make_admin()
        self.assertEqual(self.sign_in(code="\u00e9").status_code, 401)

    def test_no_session_means_no_list(self):
        self.make_admin()
        self.assertNotIn(EMAIL, self.client.get("/admin").text)
        self.assertEqual(self.act("add", "x@example.com", csrf="guess").status_code, 403)
        self.assertNotIn("x@example.com", self.store.allowlist)

    def test_add_reset_remove(self):
        self.make_admin()
        self.sign_in()
        self.assertEqual(self.act("add", "New@Example.com").status_code, 200)
        self.assertIn("new@example.com", self.store.allowlist)
        self.assertEqual(self.act("add", "a@b.com\nevil@example.com").status_code, 400)
        self.assertNotIn("evil@example.com", self.store.allowlist)
        self.assertEqual(self.act("remove", "new@example.com").status_code, 200)
        self.assertNotIn("new@example.com", self.store.allowlist)

    def test_forged_requests_are_refused(self):
        self.make_admin()
        self.sign_in()
        good = re.search(r'name="csrf" value="([^"]+)"', self.client.get("/admin").text).group(1)
        self.assertEqual(self.act("add", "x@example.com", csrf="wrong").status_code, 403)
        self.assertEqual(self.act("add", "x@example.com", csrf=good, origin="https://evil.example").status_code, 403)
        self.assertNotIn("x@example.com", self.store.allowlist)

    def test_sign_out_and_idle_time_end_the_session(self):
        self.make_admin()
        self.sign_in()
        self.store.db.execute("UPDATE admin_sessions SET seen=seen-3600")
        self.assertIn("Administrator sign-in", self.client.get("/admin").text)

    def test_guessing_is_locked_out(self):
        self.make_admin()
        for _ in range(5):
            self.sign_in(password="wrong password here")
        self.assertEqual(self.sign_in().status_code, 401)


if __name__ == "__main__":
    unittest.main()

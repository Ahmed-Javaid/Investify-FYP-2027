"""The browser sign-in page, its session cookie and HSTS at the research-service boundary.
Skips cleanly when FastAPI and httpx2 are not installed.
"""
import base64
import contextlib
import hashlib
import logging
import re
import secrets
import sys
import unittest
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

try:
    from starlette.testclient import TestClient
except (ModuleNotFoundError, RuntimeError):  # the standard-library CI job has no FastAPI
    TestClient = None

from investify.service.credentials import CredentialStore, hash_api_key, hash_password  # noqa: E402
from investify.service.session import (  # noqa: E402
    SESSION_COOKIE,
    SESSION_SECONDS,
    SessionSigner,
    parse_login_form,
    session_token,
)

PASSWORD = secrets.token_urlsafe(18)
API_KEY = secrets.token_urlsafe(32)
SKIP = unittest.skipIf(TestClient is None, "FastAPI and httpx2 are not installed (requirements-service.txt)")
FORM = {"Content-Type": "application/x-www-form-urlencoded"}
SAME = {"Sec-Fetch-Site": "same-origin"}
HTML = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
_SHARED = {}


def shared(name):
    if not _SHARED:
        from investify.demo_server import DemoCatalog
        _SHARED["catalog"] = DemoCatalog()
        _SHARED["store"] = CredentialStore.from_environment({
            "INVESTIFY_BASIC_AUTH_USERS": "rafay:" + hash_password(PASSWORD),
            "INVESTIFY_API_KEYS": "ci:" + hash_api_key(API_KEY)})
    return _SHARED[name]


def make_client(**overrides):
    from investify.service.app import create_app
    from investify.service.settings import ServiceSettings
    values = dict(environment="development", credentials=shared("store"), rate_limit_per_minute=6000,
                  rate_limit_burst=1000, auth_failures_per_minute=600)
    values.update(overrides)
    app = create_app(ServiceSettings(**values), catalog=shared("catalog"))
    return TestClient(app, follow_redirects=False)


def sign_in(client, password=PASSWORD, user="rafay", headers=SAME):
    response = client.post("/login", content=urlencode({"username": user, "password": password}),
                           headers={**FORM, **headers})
    client.cookies.clear()  # every test sends the cookie it means to send
    return response


def token_of(response):
    match = re.search(rf"{SESSION_COOKIE}=([^;]*)", response.headers.get("set-cookie", ""))
    return match.group(1) if match else None


def cookie(token):
    return {"Cookie": f"{SESSION_COOKIE}={token}"}


@contextlib.contextmanager
def captured_logs():
    records = []

    class Collect(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    logger = logging.getLogger("investify.service")
    handler, level = Collect(), logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        yield records
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)


class SessionTokenTests(unittest.TestCase):
    def test_a_token_names_its_user_until_it_expires(self):
        now = [1_000_000.0]
        signer = SessionSigner(clock=lambda: now[0])
        token = signer.issue("rafay")
        self.assertEqual(signer.verify(token), "rafay")
        now[0] += SESSION_SECONDS - 1
        self.assertEqual(signer.verify(token), "rafay")
        now[0] += 2
        self.assertIsNone(signer.verify(token))

    def test_altered_foreign_and_malformed_tokens_are_refused(self):
        signer = SessionSigner()
        token = signer.issue("rafay")
        user, expiry, tag = token.split(".")
        longer = f"{user}.{int(expiry) + 3600}.{tag}"
        other = base64.urlsafe_b64encode(b"soban").rstrip(b"=").decode("ascii")
        flipped = tag[:-1] + ("B" if tag.endswith("A") else "A")
        for bad in (f"{user}.{expiry}.{flipped}", longer, f"{other}.{expiry}.{tag}", SessionSigner().issue("rafay"),
                    "", "a.b", "a.12.!!!", "x" * 500, f"{user}.{expiry}", token + ".x"):
            with self.subTest(token=bad[:40]):
                self.assertIsNone(signer.verify(bad))

    def test_cookie_and_form_parsing(self):
        self.assertEqual(session_token([f"a=1; {SESSION_COOKIE}=abc; b=2"]), "abc")
        self.assertIsNone(session_token(["a=1; b=2"]))
        self.assertIsNone(session_token([]))
        self.assertEqual(parse_login_form(b"username=rafay&password=p%40ss+word"), ("rafay", "p@ss word"))
        for bad in (b"", b"username=rafay", b"password=x", b"username=&password=x", b"username=a&username=b&password=x",
                    b"username=a%0Ab&password=x", b"username=" + b"a" * 65 + b"&password=x", b"\xff=1",
                    b"username=a&password=" + b"p" * 257):
            with self.subTest(body=bad[:30]):
                self.assertIsNone(parse_login_form(bad))


@SKIP
class SignInPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = make_client()

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_the_sign_in_page_is_open_scriptless_and_allowed_by_its_own_policy(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        page = response.text
        self.assertIn('<form method="post" action="/login">', page)
        self.assertIn('autocomplete="current-password"', page)
        self.assertNotIn("<script", page)
        policy = response.headers["content-security-policy"]
        style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(style.encode("utf-8")).digest()).decode("ascii")
        self.assertIn(f"style-src 'sha256-{digest}'", policy)
        self.assertIn("default-src 'none'", policy)
        self.assertIn("form-action 'self'", policy)
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("strict-transport-security", response.headers)  # development

    def test_a_browser_opening_a_page_goes_to_the_sign_in_page_and_scripts_still_get_401(self):
        for path in ("/", "/api/catalog", "/no-such-page"):
            with self.subTest(path=path):
                response = self.client.get(path, headers=HTML)
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers["location"], "/login")
                self.assertNotIn("www-authenticate", response.headers)
        response = self.client.get("/api/catalog")
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.headers["www-authenticate"].startswith('Basic realm="Investify'))

    def test_the_right_password_sets_a_strict_cookie_that_opens_the_page_and_api(self):
        response = sign_in(self.client)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/")
        flags = response.headers["set-cookie"]
        for flag in ("HttpOnly", "SameSite=Strict", "Path=/", f"Max-Age={SESSION_SECONDS}"):
            self.assertIn(flag, flags)
        self.assertNotIn("Secure", flags)  # development runs over plain HTTP
        token = token_of(response)
        page = self.client.get("/", headers={**cookie(token), **HTML})
        self.assertEqual(page.status_code, 200)
        self.assertIn("<html", page.text.lower())
        self.assertEqual(self.client.get("/static/demo_state.js", headers=cookie(token)).status_code, 200)
        self.assertEqual(self.client.get("/api/catalog", headers=cookie(token)).status_code, 200)

    def test_altered_or_stale_cookies_send_browsers_to_sign_in_and_give_scripts_401_without_a_prompt(self):
        stale = SessionSigner().issue("rafay")  # signed by another process, as after a restart
        response = self.client.get("/api/catalog", headers=cookie(stale))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"error": "Your session has ended; sign in again"})
        self.assertNotIn("www-authenticate", response.headers)
        response = self.client.get("/", headers={**cookie(stale), **HTML})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")
        self.assertIn("Max-Age=0", response.headers["set-cookie"])

    def test_cookie_requests_that_change_state_must_come_from_the_service_pages(self):
        token = token_of(sign_in(self.client))
        body = {**cookie(token), "Content-Type": "application/json"}
        for marks in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"},
                      {"Origin": "https://attacker.example"}, {}):
            with self.subTest(marks=marks):
                response = self.client.post("/api/verify", content=b"{}", headers={**body, **marks})
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json(), {"error": "Cross-site request refused"})
        for marks in (SAME, {"Origin": "http://testserver"}):
            with self.subTest(marks=marks):
                response = self.client.post("/api/verify", content=b"{}", headers={**body, **marks})
                self.assertNotIn(response.status_code, (401, 403))
        # Scripts with an API key are not browsers and need no origin marks.
        response = self.client.post("/api/verify", content=b"{}",
                                    headers={"X-API-Key": API_KEY, "Content-Type": "application/json"})
        self.assertNotIn(response.status_code, (401, 403))

    def test_a_sign_in_posted_from_another_site_is_refused(self):
        for marks in ({"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://attacker.example"}):
            with self.subTest(marks=marks):
                response = sign_in(self.client, headers=marks)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(sign_in(self.client, headers={}).status_code, 303)  # a script, not a browser

    def test_malformed_sign_in_forms_are_refused_without_a_cookie(self):
        cases = ((b'{"username": "rafay"}', {"Content-Type": "application/json", **SAME}),
                 (b"username=rafay", {**FORM, **SAME}),
                 (b"username=rafay&username=x&password=y", {**FORM, **SAME}),
                 (b"username=rafay&password=" + b"p" * 3000, {**FORM, **SAME}))
        for content, headers in cases:
            with self.subTest(body=content[:30]):
                response = self.client.post("/login", content=content, headers=headers)
                self.assertEqual(response.status_code, 400)
                self.assertIn("Enter a username and a password.", response.text)
                self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.client.put("/login").status_code, 405)

    def test_sign_out_clears_the_cookie(self):
        response = self.client.post("/logout")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")
        self.assertIn("Max-Age=0", response.headers["set-cookie"])

    def test_logs_name_the_user_but_never_the_password(self):
        with captured_logs() as records:
            self.assertEqual(sign_in(self.client).status_code, 303)
            self.assertEqual(sign_in(self.client, password=PASSWORD + "x").status_code, 401)
        self.assertTrue(any("POST /login 303" in line and "principal=rafay" in line for line in records))
        self.assertTrue(any("authentication failed" in line for line in records))
        self.assertFalse(any(PASSWORD in line for line in records))


@SKIP
class SignInLockoutTests(unittest.TestCase):
    def test_wrong_passwords_count_towards_the_lockout_and_the_page_says_so(self):
        with make_client(auth_failures_per_minute=2) as client:
            for _ in range(2):
                response = sign_in(client, password=PASSWORD + "x")
                self.assertEqual(response.status_code, 401)
                self.assertIn("That username and password do not match.", response.text)
                self.assertNotIn("set-cookie", response.headers)
            response = sign_in(client)  # even the right password waits out the lockout
            self.assertEqual(response.status_code, 429)
            self.assertIn("Too many failed sign-in attempts", response.text)
            self.assertIn("retry-after", response.headers)
            self.assertNotIn("set-cookie", response.headers)

    def test_stale_cookies_left_open_across_a_restart_lock_no_one_out(self):
        with make_client(auth_failures_per_minute=1) as client:
            stale = SessionSigner().issue("rafay")
            for _ in range(5):
                self.assertEqual(client.get("/api/catalog", headers=cookie(stale)).status_code, 401)
            self.assertEqual(sign_in(client).status_code, 303)


@SKIP
class ProductionSignInTests(unittest.TestCase):
    def test_production_sets_a_secure_cookie_and_hsts_on_every_response(self):
        with make_client(environment="production") as client:
            for response in (client.get("/health"), client.get("/login"), client.get("/api/catalog")):
                self.assertEqual(response.headers["strict-transport-security"], "max-age=31536000")
            response = sign_in(client)
            self.assertEqual(response.status_code, 303)
            self.assertIn("Secure", response.headers["set-cookie"])
            self.assertEqual(response.headers["strict-transport-security"], "max-age=31536000")


if __name__ == "__main__":
    unittest.main()

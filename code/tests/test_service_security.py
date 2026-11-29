"""Access control, limits, headers and logging at the research-service boundary.

Skips cleanly when FastAPI and httpx2 are not installed.
"""
import base64
import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

try:
    from starlette.testclient import TestClient
except (ModuleNotFoundError, RuntimeError):  # the standard-library CI job has no FastAPI
    TestClient = None

from investify.demo_server import DemoCatalog  # noqa: E402
from investify.explain.local_llm import LocalExplainer  # noqa: E402
from investify.explain.verifier import NON_FINITE_CLAIM, NON_FINITE_REASON  # noqa: E402
from investify.service.credentials import CredentialStore, hash_api_key, hash_password  # noqa: E402
from investify.service.settings import ConfigurationError, ServiceSettings  # noqa: E402

PASSWORD = secrets.token_urlsafe(18)
API_KEY = secrets.token_urlsafe(32)
SKIP = unittest.skipIf(TestClient is None, "FastAPI and httpx2 are not installed (requirements-service.txt)")
_SHARED = {}
CAPACITY = {"horizon": "1-3 years", "buffer": "1-3 months", "stability": "Contract or somewhat variable",
            "dependants": "2", "age": "46-55"}


def shared(name):
    if not _SHARED:
        _SHARED["catalog"] = DemoCatalog()
        _SHARED["store"] = CredentialStore.from_environment({
            "INVESTIFY_BASIC_AUTH_USERS": "soban:" + hash_password(PASSWORD),
            "INVESTIFY_API_KEYS": "ci:" + hash_api_key(API_KEY)})
    return _SHARED[name]


def make_client(*, catalog=None, explainer=None, **overrides):
    from investify.service.app import create_app

    values = dict(environment="development", credentials=shared("store"), rate_limit_per_minute=6000,
                  rate_limit_burst=1000, auth_failures_per_minute=600)
    values.update(overrides)
    app = create_app(ServiceSettings(**values), catalog=catalog or shared("catalog"), explainer=explainer)
    return TestClient(app)


def basic(user, password):
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode("ascii")}


KEY = {"X-API-Key": API_KEY}
PROTECTED = [("GET", "/"), ("GET", "/static/demo_state.js"), ("GET", "/api/catalog"),
             ("GET", "/api/profile-contract"), ("GET", "/api/explainer-status"),
             ("GET", "/api/record?corpus=alpaca&session=2023-12-21"), ("GET", "/docs"), ("GET", "/openapi.json"),
             ("GET", "/no-such-page"), ("POST", "/api/verify"), ("POST", "/api/explain"),
             ("POST", "/api/risk-comparator"), ("POST", "/api/no-such-route"), ("OPTIONS", "/api/verify")]


@contextlib.contextmanager
def captured_logs():
    """Collect every log record except the test client's own request logging."""
    records = []

    class Collector(logging.Handler):
        def emit(self, record):
            if not record.name.startswith(("httpx", "httpcore")):
                records.append(record)

    handler, root, service = Collector(level=logging.DEBUG), logging.getLogger(), logging.getLogger("investify.service")
    previous = root.level, service.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    service.setLevel(logging.DEBUG)
    try:
        yield records
    finally:
        root.removeHandler(handler)
        root.setLevel(previous[0])
        service.setLevel(previous[1])


def log_text(records):
    lines = []
    for record in records:
        lines.append(record.getMessage())
        if record.exc_info:
            lines.append(logging.Formatter().formatException(record.exc_info))
    return "\n".join(lines)


@SKIP
class AccessControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = make_client()
        cls.session = shared("catalog").summary()["corpora"]["alpaca"]["sessions"][-1]

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_health_is_open_and_every_other_route_needs_credentials(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ready"])
        for method, path in PROTECTED:
            with self.subTest(method=method, path=path):
                response = self.client.request(method, path, headers={"Content-Type": "application/json"},
                                               content=b"{}" if method == "POST" else None)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json(), {"error": "Authentication required"})
                self.assertTrue(response.headers["www-authenticate"].startswith('Basic realm="Investify'))

    def test_wrong_or_malformed_credentials_are_refused(self):
        # Change the key's last character; "A" alone would equal the key whenever it already ends in "A".
        wrong_key = API_KEY[:-1] + ("B" if API_KEY.endswith("A") else "A")
        for headers in (basic("soban", PASSWORD + "x"), basic("nobody", PASSWORD), {"X-API-Key": wrong_key},
                        {"X-API-Key": "short"}, {"Authorization": "Basic !!!"}, {"Authorization": "Bearer " + API_KEY},
                        {**basic("soban", PASSWORD), **KEY}):
            with self.subTest(headers=sorted(headers)):
                response = self.client.get("/api/catalog", headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertIn("www-authenticate", response.headers)

    def test_basic_credentials_open_the_page_and_api_and_keys_open_the_api(self):
        for headers in (basic("soban", PASSWORD), KEY):
            with self.subTest(kind=sorted(headers)[0]):
                self.assertEqual(self.client.get("/", headers=headers).status_code, 200)
                self.assertEqual(self.client.get("/api/catalog", headers=headers).status_code, 200)
                response = self.client.post("/api/explain", headers=headers,
                                            json={"corpus": "alpaca", "session": self.session})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["status"], "template_unconfigured")

    def test_security_headers_are_on_every_response(self):
        responses = {
            "api": self.client.get("/api/catalog", headers=KEY),
            "page": self.client.get("/", headers=KEY),
            "unauthenticated": self.client.get("/api/catalog"),
            "missing": self.client.get("/no-such-page", headers=KEY),
            "too large": self.client.post("/api/verify", headers={**KEY, "Content-Type": "application/json"},
                                          content=b" " * (64 * 1024 + 1)),
            "health": self.client.get("/health"),
        }
        for name, response in responses.items():
            with self.subTest(response=name):
                headers = response.headers
                self.assertEqual(headers["cache-control"], "no-store")
                self.assertEqual(headers["x-content-type-options"], "nosniff")
                self.assertEqual(headers["x-frame-options"], "DENY")
                self.assertEqual(headers["referrer-policy"], "no-referrer")
                self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])
                self.assertNotIn("server", headers)
        self.assertEqual(responses["api"].headers["content-security-policy"].split(";")[0], "default-src 'none'")

    def test_page_policy_allows_exactly_the_page_scripts(self):
        response = self.client.get("/", headers=KEY)
        html = response.content
        policy = response.headers["content-security-policy"]
        inline = re.findall(rb"<script>(.*?)</script>", html, re.S)
        self.assertGreaterEqual(len(inline), 1)
        for script in inline:
            # A browser hashes the parsed text, where CRLF and lone CR have become LF;
            # headless Edge refused the page when the raw CRLF bytes were hashed instead.
            parsed = script.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            digest = base64.b64encode(hashlib.sha256(parsed).digest()).decode("ascii")
            self.assertIn(f"'sha256-{digest}'", policy)
            if b"\r" in script:
                raw = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
                self.assertNotIn(raw, policy)
        self.assertIn("script-src 'self' 'sha256-", policy)
        self.assertIn(b'<script src="/static/demo_state.js"></script>', html)
        self.assertIsNone(re.search(rb"\son[a-z]+\s*=", html), "an inline event handler would be blocked")
        self.assertNotIn(b"javascript:", html.lower())

    def test_body_size_and_content_type_limits(self):
        headers = {**KEY, "Content-Type": "application/json"}
        too_large = self.client.post("/api/verify", headers=headers, content=b"x" * (64 * 1024 + 1))
        self.assertEqual((too_large.status_code, too_large.json()),
                         (413, {"error": "Explanation request is empty or too large"}))

        def chunks():
            for _ in range(65):
                yield b" " * 1024

        streamed = self.client.post("/api/verify", headers=headers, content=chunks())
        self.assertEqual(streamed.status_code, 413)
        self.assertEqual(self.client.post("/api/verify", headers=headers, content=b"").status_code, 413)
        wrong_type = self.client.post("/api/verify", headers={**KEY, "Content-Type": "text/plain"}, content=b"{}")
        self.assertEqual(wrong_type.status_code, 415)
        body = {"corpus": "alpaca", "session": self.session, "text": ""}
        padding = 64 * 1024 - len(json.dumps(body))
        exact = json.dumps({**body, "text": "x" * padding}).encode()
        self.assertEqual(len(exact), 64 * 1024)
        response = self.client.post("/api/verify", headers={**KEY, "Content-Type": "application/json; charset=utf-8"},
                                    content=exact)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["replaced_by_template"])

    def test_deeply_nested_json_is_refused_instead_of_failing(self):
        nested = b'{"corpus": "alpaca", "session": "x", "text": "x", "payload": ' + b"[" * 30000 + b"]" * 30000 + b"}"
        response = self.client.post("/api/verify", headers={**KEY, "Content-Type": "application/json"}, content=nested)
        self.assertEqual((response.status_code, response.json()),
                         (400, {"error": "The JSON request is nested too deeply"}))

    def test_cors_is_off_by_default(self):
        origin = {"Origin": "https://attacker.example"}
        response = self.client.get("/api/catalog", headers={**KEY, **origin})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("access-control-allow-origin", response.headers)
        preflight = self.client.options("/api/verify", headers={**origin, "Access-Control-Request-Method": "POST"})
        self.assertEqual(preflight.status_code, 401)
        self.assertNotIn("access-control-allow-origin", preflight.headers)

    def test_unknown_fields_are_refused_with_the_field_named(self):
        response = self.client.post("/api/explain", headers=KEY,
                                    json={"corpus": "alpaca", "session": self.session, "model": "x"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": "Invalid request field model: Extra inputs are not permitted"})

    def test_development_serves_openapi_behind_credentials(self):
        self.assertEqual(self.client.get("/openapi.json").status_code, 401)
        schema = self.client.get("/openapi.json", headers=KEY).json()
        body = schema["paths"]["/api/verify"]["post"]["requestBody"]["content"]["application/json"]["schema"]
        self.assertEqual(set(body["properties"]), {"corpus", "session", "text", "payload", "strict_prose"})
        docs = self.client.get("/docs", headers=KEY)
        self.assertEqual(docs.status_code, 200)
        self.assertIn("cdn.jsdelivr.net", docs.headers["content-security-policy"])
        self.assertEqual(self.client.get("/redoc", headers=KEY).status_code, 404)


@SKIP
class LimitTests(unittest.TestCase):
    def test_requests_past_the_rate_limit_get_429_with_retry_after(self):
        with make_client(rate_limit_per_minute=1, rate_limit_burst=3, trust_proxy_headers=True) as client:
            other = {"X-Forwarded-For": "198.51.100.20"}
            statuses = [client.get("/health").status_code for _ in range(3)]
            limited = client.get("/api/catalog", headers=KEY)
            self.assertEqual(statuses, [200, 200, 200])
            self.assertEqual(limited.status_code, 429)
            self.assertTrue(1 <= int(limited.headers["retry-after"]) <= 60)
            self.assertIn("Too many requests", limited.json()["error"])
            self.assertEqual(limited.headers["cache-control"], "no-store")
            self.assertEqual(client.get("/api/catalog", headers={**KEY, **other}).status_code, 200)
            self.assertEqual(client.get("/health").status_code, 429)

    def test_failed_sign_ins_lock_out_only_the_failing_client(self):
        with make_client(auth_failures_per_minute=3, trust_proxy_headers=True) as client:
            wrong = {"X-API-Key": API_KEY[::-1]}
            self.assertEqual([client.get("/api/catalog", headers=wrong).status_code for _ in range(3)], [401] * 3)
            locked = client.get("/api/catalog", headers=KEY)
            self.assertEqual(locked.status_code, 429)
            self.assertTrue(1 <= int(locked.headers["retry-after"]) <= 20)
            self.assertIn("failed sign-in", locked.json()["error"])
            self.assertEqual(client.get("/api/catalog", headers={**KEY, "X-Forwarded-For": "203.0.113.7"}).status_code,
                             200)
            self.assertEqual(client.get("/api/catalog").status_code, 401)  # no attempt, no lockout answer

    def test_forwarded_addresses_are_ignored_unless_trusted(self):
        with make_client(rate_limit_per_minute=1, rate_limit_burst=1) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            spoofed = client.get("/health", headers={"X-Forwarded-For": "192.0.2.99"})
            self.assertEqual(spoofed.status_code, 429)


@SKIP
class LoggingAndFailureTests(unittest.TestCase):
    def test_logs_hold_no_bodies_query_values_or_credentials(self):
        marker = "BODY-" + secrets.token_hex(8)
        query_marker = "QUERY-" + secrets.token_hex(8)
        username_marker = "USER-" + secrets.token_hex(8)
        session = shared("catalog").comparators["alpaca"].manifest["heldout_sessions"][-1]
        with captured_logs() as records, make_client() as client:
            client.post("/api/verify", headers=KEY, json={"corpus": "alpaca", "session": session, "text": marker})
            client.post("/api/risk-comparator", headers=basic("soban", PASSWORD),
                        json={"corpus": "alpaca", "session": session, "capacity": CAPACITY, "tolerance": [2, 1, 0]})
            client.get(f"/api/record?corpus=alpaca&session={query_marker}", headers=KEY)
            client.get("/api/catalog", headers=basic(username_marker, PASSWORD))
            client.get("/api/catalog", headers={"X-API-Key": API_KEY + "wrong"})
        text = log_text(records)
        self.assertIn("POST /api/risk-comparator 200", text)
        self.assertIn("principal=soban", text)
        self.assertIn("authentication failed", text)
        credentials = base64.b64encode(f"soban:{PASSWORD}".encode()).decode("ascii")
        for secret in (marker, query_marker, username_marker, PASSWORD, API_KEY, credentials,
                       "Contract or somewhat variable", "46-55"):
            self.assertNotIn(secret, text)

    def test_unexpected_errors_answer_500_without_details(self):
        class FailingExplainer:
            config = LocalExplainer().config

            def explain(self, record, *, corpus):
                raise RuntimeError("DETAIL-MARKER from inside the explainer")

        session = shared("catalog").summary()["corpora"]["alpaca"]["sessions"][-1]
        with captured_logs() as records, make_client(explainer=FailingExplainer()) as client:
            response = client.post("/api/explain", headers=KEY, json={"corpus": "alpaca", "session": session})
        self.assertEqual((response.status_code, response.json()), (500, {"error": "Internal server error"}))
        self.assertEqual(response.headers["cache-control"], "no-store")
        text = log_text(records)
        self.assertIn("unhandled RuntimeError", text)
        self.assertNotIn("DETAIL-MARKER", text)

    def test_a_percentage_beyond_the_float_range_is_a_normal_rejection(self):
        # Defect D7, fixed in the verifier: a 400-digit percentage parsed as infinity,
        # which json.dumps(allow_nan=False) could not encode, so this route answered 500
        # and the standard-library server dropped the connection. It is now an incorrect
        # claim, and the verified template is shown instead.
        session = shared("catalog").summary()["corpora"]["alpaca"]["sessions"][-1]
        text = "Calibrated confidence in this decision: " + "9" * 400 + ".0%."
        with captured_logs() as records, make_client() as client:
            response = client.post("/api/verify", headers=KEY,
                                   json={"corpus": "alpaca", "session": session, "text": text})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["replaced_by_template"])
        self.assertFalse(body["candidate"]["passed"])
        self.assertTrue(body["emitted"]["passed"])
        rejected = [claim for claim in body["candidate"]["claims"] if claim["reason"] == NON_FINITE_REASON]
        self.assertEqual([(claim["kind"], claim["claimed"]) for claim in rejected], [("confidence", NON_FINITE_CLAIM)])
        self.assertNotIn("unhandled", log_text(records))


@SKIP
class StartupTests(unittest.TestCase):
    def test_create_app_refuses_production_without_credentials(self):
        from investify.service.app import create_app

        for environ in ({}, {"INVESTIFY_ENV": "production"}):
            with self.subTest(environ=environ), patch.dict(os.environ, environ, clear=True), \
                    self.assertRaises(ConfigurationError):
                create_app()

    def test_production_disables_documentation_routes(self):
        with make_client(environment="production") as client:
            for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
                with self.subTest(path=path):
                    self.assertEqual(client.get(path, headers=KEY).status_code, 404)
            self.assertEqual(client.get("/api/catalog", headers=KEY).status_code, 200)

    def test_development_without_credentials_answers_401_everywhere_but_health(self):
        with make_client(credentials=CredentialStore()) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/api/catalog", headers=KEY).status_code, 401)
            self.assertEqual(client.get("/", headers=basic("soban", PASSWORD)).status_code, 401)

    def test_configured_cors_allows_only_listed_origins_and_still_needs_credentials(self):
        allowed = "https://demo.example.edu"
        with make_client(cors_origins=(allowed,)) as client:
            preflight = client.options("/api/verify", headers={
                "Origin": allowed, "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-api-key"})
            self.assertEqual(preflight.status_code, 200)
            self.assertEqual(preflight.headers["access-control-allow-origin"], allowed)
            refused = client.options("/api/verify", headers={"Origin": "https://other.example",
                                                             "Access-Control-Request-Method": "POST"})
            self.assertEqual(refused.status_code, 400)
            self.assertNotEqual(refused.headers.get("access-control-allow-origin"), "https://other.example")
            self.assertEqual(client.get("/api/catalog", headers={"Origin": allowed}).status_code, 401)
            response = client.get("/api/catalog", headers={"Origin": allowed, **KEY})
            self.assertEqual(response.headers["access-control-allow-origin"], allowed)

    def environment(self, **extra):
        env = {key: value for key, value in os.environ.items() if not key.startswith("INVESTIFY_")}
        env.update(PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1", **extra)
        return env

    def test_entry_point_exits_before_binding_without_credentials(self):
        result = subprocess.run([sys.executable, "-m", "investify.service", "--port", "0"], cwd=ROOT,
                                env=self.environment(), capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Refusing to start: production needs INVESTIFY_BASIC_AUTH_USERS or INVESTIFY_API_KEYS",
                      result.stderr)
        self.assertNotIn("Uvicorn running", result.stdout + result.stderr)

    def test_entry_point_serves_with_uvicorn_when_configured(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = self.environment(INVESTIFY_ENV="production", INVESTIFY_API_KEYS="ci:" + hash_api_key(API_KEY))
        process = subprocess.Popen([sys.executable, "-m", "investify.service", "--port", str(port)], cwd=ROOT,
                                   env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        base = f"http://127.0.0.1:{port}"
        try:
            health = None
            for _ in range(120):
                try:
                    with urllib.request.urlopen(base + "/health", timeout=2) as response:
                        health = response.status, json.load(response), response.headers
                    break
                except (urllib.error.URLError, ConnectionError):
                    if process.poll() is not None:
                        break
                    time.sleep(0.25)
            self.assertIsNotNone(health, "the service did not answer /health")
            self.assertEqual(health[0], 200)
            self.assertTrue(health[1]["ready"])
            self.assertIsNone(health[2].get("server"))
            with self.assertRaises(urllib.error.HTTPError) as refused:
                urllib.request.urlopen(base + "/api/catalog", timeout=5)
            self.assertEqual(refused.exception.code, 401)
            request = urllib.request.Request(base + "/api/catalog", headers=KEY)
            with urllib.request.urlopen(request, timeout=5) as response:
                self.assertEqual(response.status, 200)
            with self.assertRaises(urllib.error.HTTPError) as missing:
                urllib.request.urlopen(urllib.request.Request(base + "/docs", headers=KEY), timeout=5)
            self.assertEqual(missing.exception.code, 404)
        finally:
            process.terminate()
            _, stderr = process.communicate(timeout=30)
        self.assertIn("service ready: environment=production records=744", stderr)
        self.assertIn("GET /api/catalog 200", stderr)
        self.assertNotIn(API_KEY, stderr)


if __name__ == "__main__":
    unittest.main()

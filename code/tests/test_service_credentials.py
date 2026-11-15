"""Credential hashing, rate limiting and settings for the research service.

These modules use only the standard library, so this file runs without FastAPI.
"""
import base64
import contextlib
import hashlib
import io
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investify.service import credentials  # noqa: E402
from investify.service.credentials import (  # noqa: E402
    ApiKeyHash,
    Authenticator,
    CredentialError,
    CredentialStore,
    PasswordHash,
    hash_api_key,
    hash_password,
    parse_basic_authorization,
    parse_entries,
)
from investify.service.ratelimit import TokenBucketLimiter, client_key, retry_after_seconds  # noqa: E402
from investify.service.settings import ConfigurationError, ServiceSettings  # noqa: E402

PASSWORD = "Correct-horse-battery-7"
API_KEY = "k3y-" + "A1b2C3d4" * 5
_HASHES = {}


def password_entry(password=PASSWORD):
    # PBKDF2 at 600,000 iterations takes a fraction of a second; hash once per password.
    if password not in _HASHES:
        _HASHES[password] = hash_password(password)
    return _HASHES[password]


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class PasswordHashTests(unittest.TestCase):
    def test_hash_round_trip_uses_a_fresh_salt_and_the_owasp_iteration_count(self):
        encoded = password_entry()
        self.assertRegex(encoded, r"^pbkdf2-sha256\.600000\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}$")
        parsed = PasswordHash.parse(encoded, "test")
        self.assertTrue(parsed.matches(PASSWORD))
        self.assertFalse(parsed.matches(PASSWORD + "x"))
        self.assertNotEqual(encoded.split(".")[2], hash_password(PASSWORD).split(".")[2])
        self.assertNotIn("$", encoded)

    def test_weak_or_malformed_hashes_and_passwords_are_refused(self):
        salt, digest = "A" * 22, "B" * 43
        for text in (f"pbkdf2-sha256.1000.{salt}.{digest}", f"md5.600000.{salt}.{digest}",
                     f"pbkdf2-sha256.600000.{salt}", f"pbkdf2-sha256.600000.{salt}.{digest}=",
                     f"pbkdf2-sha256.600000.{salt[:-2]}.{digest}", "pbkdf2-sha256.².a.b"):
            with self.subTest(text=text), self.assertRaises(CredentialError):
                PasswordHash.parse(text, "test")
        for password in ("short", "x" * 300, "has\ncontrol-chars"):
            with self.subTest(password=password), self.assertRaises(CredentialError):
                hash_password(password)

    def test_repr_never_shows_salt_or_digest(self):
        parsed = PasswordHash.parse(password_entry(), "test")
        self.assertNotIn(password_entry().split(".")[2], repr(parsed))
        self.assertNotIn(password_entry().split(".")[3], repr(parsed))


class ApiKeyHashTests(unittest.TestCase):
    def test_round_trip_and_length_rules(self):
        encoded = hash_api_key(API_KEY)
        self.assertRegex(encoded, r"^hmac-sha256\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}$")
        parsed = ApiKeyHash.parse(encoded, "test")
        self.assertTrue(parsed.matches(API_KEY))
        self.assertFalse(parsed.matches(API_KEY[:-1]))
        for key in ("too-short", "has space " + "x" * 40):
            with self.subTest(key=key), self.assertRaises(CredentialError):
                hash_api_key(key)


class CredentialStoreTests(unittest.TestCase):
    def test_entries_parse_from_the_environment_variables(self):
        store = CredentialStore.from_environment({
            "INVESTIFY_BASIC_AUTH_USERS": f" ahmed:{password_entry()} ",
            "INVESTIFY_API_KEYS": f"ci-smoke:{hash_api_key(API_KEY)},other:{hash_api_key(API_KEY + 'x')}"})
        self.assertEqual((store.user_count, store.api_key_count), (1, 2))
        self.assertEqual(store.verify_password("ahmed", PASSWORD), "ahmed")
        self.assertIsNone(store.verify_password("ahmed", "wrong-password-123"))
        self.assertIsNone(store.verify_password("nobody", PASSWORD))
        self.assertEqual(store.verify_api_key(API_KEY), "ci-smoke")
        self.assertIsNone(store.verify_api_key("x" * 40))
        self.assertEqual(repr(store), "CredentialStore(users=1, api_keys=2)")
        self.assertTrue(CredentialStore.from_environment({}).empty)

    def test_malformed_entries_are_refused_without_echoing_them(self):
        secret = "plaintext-password-in-the-wrong-place"
        for value in (secret, f"alice:{secret}", f"bad name:{password_entry()}",
                      f"alice:{password_entry()},alice:{password_entry()}"):
            with self.subTest(value=value[:12]), self.assertRaises(CredentialError) as raised:
                parse_entries(value, variable="INVESTIFY_BASIC_AUTH_USERS", parser=PasswordHash.parse)
            self.assertNotIn(secret, str(raised.exception))
            self.assertNotIn(password_entry().split(".")[3], str(raised.exception))
            self.assertIn("INVESTIFY_BASIC_AUTH_USERS entry", str(raised.exception))

    def test_unknown_users_cost_one_key_derivation_like_known_users(self):
        store = CredentialStore({"ahmed": PasswordHash.parse(password_entry(), "test")})
        real = hashlib.pbkdf2_hmac
        with patch.object(credentials.hashlib, "pbkdf2_hmac", side_effect=real) as derive:
            store.verify_password("ahmed", "wrong-password-123")
            store.verify_password("nobody", "wrong-password-123")
        self.assertEqual(derive.call_count, 2)
        self.assertEqual({call.args[3] for call in derive.call_args_list}, {600_000})

    def test_api_keys_compare_every_entry_in_constant_time(self):
        store = CredentialStore(api_keys={name: ApiKeyHash.parse(hash_api_key(API_KEY + name), "t")
                                          for name in ("a", "b", "c")})
        with patch.object(credentials.hmac, "compare_digest", wraps=credentials.hmac.compare_digest) as compare:
            self.assertEqual(store.verify_api_key(API_KEY + "a"), "a")
        self.assertEqual(compare.call_count, 3)


class AuthenticatorTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        store = CredentialStore({"ahmed": PasswordHash.parse(password_entry(), "test")})
        self.auth = Authenticator(store, cache_seconds=60, cache_size=2, clock=self.clock)

    def test_successful_logins_are_cached_briefly_and_failures_never(self):
        self.assertIsNone(self.auth.cached_basic("ahmed", PASSWORD))
        self.assertEqual(self.auth.verify_basic("ahmed", PASSWORD), "ahmed")
        with patch.object(credentials.hashlib, "pbkdf2_hmac") as derive:
            self.assertEqual(self.auth.cached_basic("ahmed", PASSWORD), "ahmed")
            self.assertIsNone(self.auth.cached_basic("ahmed", PASSWORD + "x"))
        derive.assert_not_called()
        self.assertIsNone(self.auth.verify_basic("ahmed", "wrong-password-123"))
        self.assertIsNone(self.auth.cached_basic("ahmed", "wrong-password-123"))
        self.clock.now += 61
        self.assertIsNone(self.auth.cached_basic("ahmed", PASSWORD))

    def test_short_or_spaced_api_keys_are_refused_before_hashing(self):
        with patch.object(credentials.hmac, "new") as mac:
            self.assertIsNone(self.auth.verify_api_key("short"))
            self.assertIsNone(self.auth.verify_api_key("with space " + "x" * 40))
        mac.assert_not_called()


class BasicHeaderTests(unittest.TestCase):
    def test_only_well_formed_basic_credentials_are_decoded(self):
        def header(text):
            return "Basic " + base64.b64encode(text.encode("utf-8")).decode("ascii")

        self.assertEqual(parse_basic_authorization(header("ahmed:" + PASSWORD)), ("ahmed", PASSWORD))
        self.assertEqual(parse_basic_authorization("basic " + header("a:b:c").split()[1]), ("a", "b:c"))
        for value in ("Bearer abc", "Basic", "Basic not-base64!", header("no-colon"), header(":nouser"),
                      header("user:"), header("user:pass\nword"), header("u" * 65 + ":p"),
                      "Basic " + base64.b64encode(b"\xff\xfe:x").decode()):
            with self.subTest(value=value[:20]):
                self.assertIsNone(parse_basic_authorization(value))


class RateLimiterTests(unittest.TestCase):
    def test_burst_then_refill_at_the_configured_rate(self):
        clock = FakeClock()
        limiter = TokenBucketLimiter(per_minute=60, burst=3, clock=clock)
        self.assertEqual([limiter.acquire("a") for _ in range(3)], [0.0, 0.0, 0.0])
        self.assertAlmostEqual(limiter.acquire("a"), 1.0)
        self.assertEqual(limiter.acquire("b"), 0.0)
        clock.now += 1.0
        self.assertEqual(limiter.acquire("a"), 0.0)
        clock.now += 100  # refills to the burst, never beyond it
        self.assertEqual([limiter.acquire("a") > 0 for _ in range(4)], [False, False, False, True])

    def test_wait_time_neither_consumes_nor_adds_clients(self):
        limiter = TokenBucketLimiter(per_minute=6, burst=1, clock=FakeClock())
        self.assertEqual(limiter.wait_time("new"), 0.0)
        self.assertEqual(len(limiter), 0)
        limiter.acquire("a")
        self.assertAlmostEqual(limiter.wait_time("a"), 10.0)
        self.assertAlmostEqual(limiter.wait_time("a"), 10.0)

    def test_the_client_table_is_bounded(self):
        limiter = TokenBucketLimiter(per_minute=60, burst=1, max_keys=3, clock=FakeClock())
        for key in "abcde":
            limiter.acquire(key)
        self.assertEqual(len(limiter), 3)
        self.assertEqual(limiter.acquire("a"), 0.0)  # forgotten first, so it starts full again

    def test_retry_after_is_a_whole_positive_number_of_seconds(self):
        self.assertEqual([retry_after_seconds(w) for w in (0.01, 1.0, 1.2, 59.5)], [1, 1, 2, 60])
        with self.assertRaises(ValueError):
            TokenBucketLimiter(per_minute=0, burst=1)


class ClientKeyTests(unittest.TestCase):
    def scope(self, client, forwarded=None):
        headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
        return {"client": (client, 5000), "headers": headers}

    def test_addresses_and_ipv6_networks(self):
        self.assertEqual(client_key(self.scope("203.0.113.9"), False), "203.0.113.9")
        self.assertEqual(client_key(self.scope("2001:db8:1:2:3:4:5:6"), False), "2001:db8:1:2::/64")
        self.assertEqual(client_key(self.scope("2001:db8:1:2:ffff::1"), False), "2001:db8:1:2::/64")
        self.assertEqual(client_key(self.scope("::ffff:198.51.100.7"), False), "198.51.100.7")
        self.assertEqual(client_key(self.scope("testclient"), False), "testclient")
        self.assertEqual(client_key({"headers": []}, False), "unknown")

    def test_forwarded_header_is_used_only_when_trusted_and_only_its_last_hop(self):
        scope = self.scope("172.18.0.3", "198.51.100.1, 203.0.113.50")
        self.assertEqual(client_key(scope, False), "172.18.0.3")
        self.assertEqual(client_key(scope, True), "203.0.113.50")
        self.assertEqual(client_key(self.scope("172.18.0.3"), True), "172.18.0.3")


class SettingsTests(unittest.TestCase):
    def test_production_is_the_default_and_refuses_to_start_without_credentials(self):
        for environ in ({}, {"INVESTIFY_ENV": "production"}, {"INVESTIFY_ENV": " Production "}):
            with self.subTest(environ=environ), self.assertRaises(ConfigurationError) as raised:
                ServiceSettings.from_environ(environ)
            self.assertIn("no default credentials", str(raised.exception))
        with self.assertRaises(ConfigurationError):
            ServiceSettings()

    def test_production_starts_with_either_kind_of_credential(self):
        for name, value in (("INVESTIFY_BASIC_AUTH_USERS", "ahmed:" + password_entry()),
                            ("INVESTIFY_API_KEYS", "ci:" + hash_api_key(API_KEY))):
            settings = ServiceSettings.from_environ({"INVESTIFY_ENV": "production", name: value})
            self.assertTrue(settings.production)
            self.assertFalse(settings.credentials.empty)
            self.assertEqual((settings.rate_limit_per_minute, settings.rate_limit_burst,
                              settings.max_body_bytes, settings.trust_proxy_headers, settings.cors_origins),
                             (120.0, 60, 65536, False, ()))

    def test_development_may_start_without_credentials(self):
        settings = ServiceSettings.from_environ({"INVESTIFY_ENV": "development"})
        self.assertTrue(settings.credentials.empty)
        self.assertFalse(settings.production)

    def test_invalid_values_are_refused(self):
        base = {"INVESTIFY_ENV": "development"}
        for extra in ({"INVESTIFY_ENV": "staging"}, {"INVESTIFY_RATE_LIMIT_BURST": "0"},
                      {"INVESTIFY_RATE_LIMIT_BURST": "1.5"}, {"INVESTIFY_RATE_LIMIT_PER_MINUTE": "nan"},
                      {"INVESTIFY_MAX_BODY_BYTES": str(10 ** 6)}, {"INVESTIFY_TRUST_PROXY_HEADERS": "maybe"},
                      {"INVESTIFY_CORS_ORIGINS": "*"}, {"INVESTIFY_CORS_ORIGINS": "http://example.org"},
                      {"INVESTIFY_BASIC_AUTH_USERS": "alice:hunter2-plaintext"}):
            with self.subTest(extra=extra), self.assertRaises(ConfigurationError) as raised:
                ServiceSettings.from_environ({**base, **extra})
            self.assertNotIn("hunter2", str(raised.exception))

    def test_cors_origins_are_exact_and_https_in_production(self):
        settings = ServiceSettings.from_environ({"INVESTIFY_ENV": "development",
                                                 "INVESTIFY_CORS_ORIGINS": "https://Demo.Example.edu, http://localhost:5173"})
        self.assertEqual(settings.cors_origins, ("https://demo.example.edu", "http://localhost:5173"))
        with self.assertRaises(ConfigurationError):
            ServiceSettings.from_environ({"INVESTIFY_API_KEYS": "ci:" + hash_api_key(API_KEY),
                                          "INVESTIFY_CORS_ORIGINS": "http://localhost:5173"})


class CredentialToolTests(unittest.TestCase):
    def run_tool(self, *args, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "stdin", io.StringIO(stdin)), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            try:
                status = credentials.main(list(args))
            except SystemExit as exit_:
                status = exit_.code
        return status, out.getvalue(), err.getvalue()

    def test_new_user_prints_a_password_and_a_matching_entry(self):
        status, out, _ = self.run_tool("new-user", "rafay")
        self.assertEqual(status, 0)
        password = re.search(r"\(shown once, not stored\): (\S+)", out).group(1)
        entry = re.search(r"INVESTIFY_BASIC_AUTH_USERS: (\S+)", out).group(1)
        store = CredentialStore.from_environment({"INVESTIFY_BASIC_AUTH_USERS": entry})
        self.assertEqual(store.verify_password("rafay", password), "rafay")
        self.assertGreaterEqual(len(password), 24)

    def test_hash_commands_read_standard_input_and_print_only_the_entry(self):
        status, out, _ = self.run_tool("hash-api-key", "ci", stdin=API_KEY + "\n")
        self.assertEqual(status, 0)
        self.assertNotIn(API_KEY, out)
        store = CredentialStore.from_environment({"INVESTIFY_API_KEYS": out.strip()})
        self.assertEqual(store.verify_api_key(API_KEY), "ci")
        status, out, err = self.run_tool("hash-password", "ci", stdin="short\n")
        self.assertEqual((status, out), (2, ""))
        self.assertIn("password needs", err)
        status, _, _ = self.run_tool("new-api-key", "bad name")
        self.assertEqual(status, 2)


if __name__ == "__main__":
    unittest.main()

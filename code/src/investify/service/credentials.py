"""Salted credential hashes for the research service; standard library only.

The service reads credentials only from environment variables, and those
variables hold salted hashes, never the passwords or keys themselves:

``INVESTIFY_BASIC_AUTH_USERS``
    Comma-separated ``name:pbkdf2-sha256.<iterations>.<salt>.<hash>`` entries
    for HTTP Basic users (the browser demo uses the browser's own prompt).
``INVESTIFY_API_KEYS``
    Comma-separated ``name:hmac-sha256.<salt>.<hash>`` entries for programmatic
    clients, which send the key in an ``X-API-Key`` header.

Salts and hashes are unpadded URL-safe base64, so an entry contains no ``$``
for Docker Compose to interpolate. Passwords use PBKDF2-HMAC-SHA256 with at
least 600,000 iterations. API keys are 256-bit random tokens, so a salted
HMAC-SHA256 is enough. Every comparison uses ``hmac.compare_digest``. There
are no default credentials.

Generate entries with ``python -m investify.service.credentials``. It prints a
new random password or key once, beside the entry to put in the environment.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import getpass
import hashlib
import hmac
import re
import secrets
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass, field

USERS_VARIABLE = "INVESTIFY_BASIC_AUTH_USERS"
API_KEYS_VARIABLE = "INVESTIFY_API_KEYS"
PASSWORD_SCHEME = "pbkdf2-sha256"
API_KEY_SCHEME = "hmac-sha256"
DEFAULT_ITERATIONS = 600_000
MIN_ITERATIONS = 600_000
MAX_ITERATIONS = 2_000_000
SALT_BYTES = 16
DIGEST_BYTES = 32
MIN_PASSWORD_LENGTH = 12
MIN_API_KEY_LENGTH = 32
MAX_USERNAME_LENGTH = 64
MAX_SECRET_LENGTH = 256
NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}")
_BASE64URL = re.compile(r"[A-Za-z0-9_-]+")
_API_KEY_SHAPE = re.compile(r"[!-~]+")  # printable ASCII without spaces


class CredentialError(ValueError):
    """A configured or generated credential is unusable.

    Messages name the variable and the entry number, never secret material.
    """


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode(text: str, length: int, where: str) -> bytes:
    if not _BASE64URL.fullmatch(text):
        raise CredentialError(f"{where}: salt and hash must be unpadded URL-safe base64")
    try:
        raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise CredentialError(f"{where}: salt or hash is not valid base64") from None
    if len(raw) != length:
        raise CredentialError(f"{where}: salt or hash has the wrong length")
    return raw


def _has_control_characters(value: str) -> bool:
    return any(ord(character) < 32 or ord(character) == 127 for character in value)


@dataclass(frozen=True)
class PasswordHash:
    """A PBKDF2-HMAC-SHA256 password hash; its repr never shows the salt or hash."""

    iterations: int
    salt: bytes = field(repr=False)
    digest: bytes = field(repr=False)

    def matches(self, password: str) -> bool:
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), self.salt,
                                        self.iterations, DIGEST_BYTES)
        return hmac.compare_digest(candidate, self.digest)

    def encode(self) -> str:
        return f"{PASSWORD_SCHEME}.{self.iterations}.{_encode(self.salt)}.{_encode(self.digest)}"

    @classmethod
    def parse(cls, text: str, where: str) -> PasswordHash:
        parts = text.split(".")
        if len(parts) != 4 or parts[0] != PASSWORD_SCHEME:
            raise CredentialError(f"{where}: expected {PASSWORD_SCHEME}.<iterations>.<salt>.<hash>")
        if not re.fullmatch(r"[0-9]{1,8}", parts[1]) or not MIN_ITERATIONS <= int(parts[1]) <= MAX_ITERATIONS:
            raise CredentialError(
                f"{where}: iterations must be between {MIN_ITERATIONS} and {MAX_ITERATIONS}")
        return cls(int(parts[1]), _decode(parts[2], SALT_BYTES, where),
                   _decode(parts[3], DIGEST_BYTES, where))


@dataclass(frozen=True)
class ApiKeyHash:
    """A salted HMAC-SHA256 of a random API key; its repr never shows the salt or hash."""

    salt: bytes = field(repr=False)
    digest: bytes = field(repr=False)

    def matches(self, key: str) -> bool:
        candidate = hmac.new(self.salt, key.encode("utf-8"), hashlib.sha256).digest()
        return hmac.compare_digest(candidate, self.digest)

    def encode(self) -> str:
        return f"{API_KEY_SCHEME}.{_encode(self.salt)}.{_encode(self.digest)}"

    @classmethod
    def parse(cls, text: str, where: str) -> ApiKeyHash:
        parts = text.split(".")
        if len(parts) != 3 or parts[0] != API_KEY_SCHEME:
            raise CredentialError(f"{where}: expected {API_KEY_SCHEME}.<salt>.<hash>")
        return cls(_decode(parts[1], SALT_BYTES, where), _decode(parts[2], DIGEST_BYTES, where))


def _check_password(password: str) -> None:
    if (not isinstance(password, str) or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_SECRET_LENGTH
            or _has_control_characters(password)):
        raise CredentialError(f"A password needs {MIN_PASSWORD_LENGTH} to {MAX_SECRET_LENGTH} "
                              "characters and no control characters")


def _check_api_key(key: str) -> None:
    if (not isinstance(key, str) or not MIN_API_KEY_LENGTH <= len(key) <= MAX_SECRET_LENGTH
            or not _API_KEY_SHAPE.fullmatch(key)):
        raise CredentialError(f"An API key needs {MIN_API_KEY_LENGTH} to {MAX_SECRET_LENGTH} "
                              "printable ASCII characters without spaces")


def hash_password(password: str, *, iterations: int = DEFAULT_ITERATIONS) -> str:
    """Return the encoded salted hash for a Basic-auth password."""
    _check_password(password)
    if not MIN_ITERATIONS <= iterations <= MAX_ITERATIONS:
        raise CredentialError(f"iterations must be between {MIN_ITERATIONS} and {MAX_ITERATIONS}")
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, DIGEST_BYTES)
    return PasswordHash(iterations, salt, digest).encode()


def hash_api_key(key: str) -> str:
    """Return the encoded salted HMAC for an API key."""
    _check_api_key(key)
    salt = secrets.token_bytes(SALT_BYTES)
    return ApiKeyHash(salt, hmac.new(salt, key.encode("utf-8"), hashlib.sha256).digest()).encode()


def parse_entries(value: str, *, variable: str, parser) -> dict:
    """Parse ``name:hash`` entries separated by commas; an empty value gives no entries."""
    entries = {}
    items = [item.strip() for item in (value or "").split(",")]
    for index, item in enumerate((item for item in items if item), start=1):
        where = f"{variable} entry {index}"
        name, separator, encoded = item.partition(":")
        if not separator or not NAME_PATTERN.fullmatch(name):
            raise CredentialError(f"{where}: use name:hash, where the name has letters, digits "
                                  "or . _ @ - and at most 64 characters")
        if name in entries:
            raise CredentialError(f"{where}: the name is already used by an earlier entry")
        entries[name] = parser(encoded.strip(), where)
    return entries


class CredentialStore:
    """Configured principals; verification never exits early on the first mismatch."""

    def __init__(self, users: Mapping[str, PasswordHash] | None = None,
                 api_keys: Mapping[str, ApiKeyHash] | None = None):
        self._users = dict(users or {})
        self._api_keys = tuple((api_keys or {}).items())
        iterations = max((item.iterations for item in self._users.values()), default=DEFAULT_ITERATIONS)
        # Unknown usernames are checked against this random hash, so they cost
        # the same key-derivation time as a known user with a wrong password.
        self._decoy = PasswordHash(iterations, secrets.token_bytes(SALT_BYTES),
                                   secrets.token_bytes(DIGEST_BYTES))

    @classmethod
    def from_environment(cls, environ: Mapping[str, str]) -> CredentialStore:
        return cls(parse_entries(environ.get(USERS_VARIABLE, ""), variable=USERS_VARIABLE,
                                 parser=PasswordHash.parse),
                   parse_entries(environ.get(API_KEYS_VARIABLE, ""), variable=API_KEYS_VARIABLE,
                                 parser=ApiKeyHash.parse))

    def __repr__(self) -> str:
        return f"CredentialStore(users={len(self._users)}, api_keys={len(self._api_keys)})"

    @property
    def empty(self) -> bool:
        return not self._users and not self._api_keys

    @property
    def user_count(self) -> int:
        return len(self._users)

    @property
    def api_key_count(self) -> int:
        return len(self._api_keys)

    def verify_password(self, username: str, password: str) -> str | None:
        """Return the principal name for a correct username and password, else None."""
        expected = self._users.get(username)
        correct = (expected or self._decoy).matches(password)
        return username if expected is not None and correct else None

    def verify_api_key(self, key: str) -> str | None:
        """Return the principal name owning this key, else None; every entry is checked."""
        found = None
        for name, expected in self._api_keys:
            if expected.matches(key) and found is None:
                found = name
        return found


class Authenticator:
    """Verify presented credentials; cache successful Basic logins briefly.

    Browsers resend Basic credentials with every request, and PBKDF2 is slow
    by design, so a successful login is remembered for a few minutes under an
    HMAC of the credentials with a random per-process key. Failures are never
    cached, and the cache is bounded.
    """

    def __init__(self, store: CredentialStore, *, cache_seconds: float = 300.0,
                 cache_size: int = 256, clock=time.monotonic):
        self.store = store
        self._key = secrets.token_bytes(32)
        self._cache: OrderedDict[bytes, tuple[str, float]] = OrderedDict()
        self._cache_seconds = cache_seconds
        self._cache_size = cache_size
        self._clock = clock
        self._lock = threading.Lock()

    def _fingerprint(self, username: str, password: str) -> bytes:
        message = username.encode("utf-8") + b"\x00" + password.encode("utf-8")
        return hmac.new(self._key, message, hashlib.sha256).digest()

    def cached_basic(self, username: str, password: str) -> str | None:
        """Fast path: the principal for credentials verified recently, else None."""
        fingerprint = self._fingerprint(username, password)
        with self._lock:
            entry = self._cache.get(fingerprint)
            if entry is None:
                return None
            principal, expires = entry
            if expires <= self._clock():
                del self._cache[fingerprint]
                return None
            self._cache.move_to_end(fingerprint)
            return principal

    def verify_basic(self, username: str, password: str) -> str | None:
        """Slow path: run the key derivation, and remember a success."""
        principal = self.store.verify_password(username, password)
        if principal is not None:
            fingerprint = self._fingerprint(username, password)
            with self._lock:
                self._cache[fingerprint] = (principal, self._clock() + self._cache_seconds)
                self._cache.move_to_end(fingerprint)
                while len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
        return principal

    def verify_api_key(self, key: str) -> str | None:
        if not MIN_API_KEY_LENGTH <= len(key) <= MAX_SECRET_LENGTH or not _API_KEY_SHAPE.fullmatch(key):
            return None
        return self.store.verify_api_key(key)


def parse_basic_authorization(value: str) -> tuple[str, str] | None:
    """Decode an ``Authorization: Basic`` value into (username, password), or None."""
    scheme, _, token = value.strip().partition(" ")
    token = token.strip()
    if scheme.lower() != "basic" or not token or len(token) > 1024:
        return None
    try:
        decoded = base64.b64decode(token, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    username, separator, password = decoded.partition(":")
    if (not separator or not username or not password or len(username) > MAX_USERNAME_LENGTH
            or len(password) > MAX_SECRET_LENGTH or _has_control_characters(decoded)):
        return None
    return username, password


def _read_secret(prompt: str) -> str:
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    return sys.stdin.readline().rstrip("\r\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m investify.service.credentials",
        description="Create salted credential entries for the Investify research service. "
                    "Nothing is stored; copy the printed entry into the service environment.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command, text in (
        ("new-user", "generate a random Basic-auth password and print it with its entry"),
        ("hash-password", "read a chosen password from standard input and print only its entry"),
        ("new-api-key", "generate a random API key and print it with its entry"),
        ("hash-api-key", "read an existing API key from standard input and print only its entry"),
    ):
        commands.add_parser(command, help=text).add_argument("name", help="principal name, e.g. ahmed")
    args = parser.parse_args(argv)
    if not NAME_PATTERN.fullmatch(args.name):
        parser.error("names use letters, digits or . _ @ - and at most 64 characters")
    try:
        if args.command == "new-user":
            password = secrets.token_urlsafe(18)
            print(f"Password for {args.name} (shown once, not stored): {password}")
            print(f"Add to {USERS_VARIABLE}: {args.name}:{hash_password(password)}")
        elif args.command == "hash-password":
            print(f"{args.name}:{hash_password(_read_secret('Password: '))}")
        elif args.command == "new-api-key":
            key = secrets.token_urlsafe(32)
            print(f"API key for {args.name} (shown once, not stored; send it as X-API-Key): {key}")
            print(f"Add to {API_KEYS_VARIABLE}: {args.name}:{hash_api_key(key)}")
        else:
            print(f"{args.name}:{hash_api_key(_read_secret('API key: '))}")
    except CredentialError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

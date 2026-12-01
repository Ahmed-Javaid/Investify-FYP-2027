"""Service configuration from environment variables; standard library only.

``INVESTIFY_ENV`` is ``production`` unless set to ``development``. Production
refuses to start without at least one configured credential and disables the
OpenAPI documentation routes. Development may start without credentials, but
every route except ``/health`` then answers 401: there is no open mode.
"""
from __future__ import annotations

import math
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from investify.service.credentials import (
    API_KEYS_VARIABLE,
    USERS_VARIABLE,
    CredentialError,
    CredentialStore,
)

ENVIRONMENTS = ("production", "development")
_HTTPS_ORIGIN = re.compile(r"https://[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?(:[0-9]{1,5})?")
_LOCAL_ORIGIN = re.compile(r"http://(localhost|127\.0\.0\.1)(:[0-9]{1,5})?")


class ConfigurationError(RuntimeError):
    """The service must not start with this configuration."""


@dataclass(frozen=True)
class ServiceSettings:
    environment: str = "production"
    credentials: CredentialStore = field(default_factory=CredentialStore)
    rate_limit_per_minute: float = 120.0
    rate_limit_burst: int = 60
    auth_failures_per_minute: float = 10.0
    max_body_bytes: int = 64 * 1024
    trust_proxy_headers: bool = False
    cors_origins: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.environment not in ENVIRONMENTS:
            raise ConfigurationError("INVESTIFY_ENV must be production or development")
        if self.production and self.credentials.empty:
            raise ConfigurationError(
                f"production needs {USERS_VARIABLE} or {API_KEYS_VARIABLE}; "
                "there are no default credentials")
        for name, value, low, high in (
            ("INVESTIFY_RATE_LIMIT_PER_MINUTE", self.rate_limit_per_minute, 1, 6000),
            ("INVESTIFY_RATE_LIMIT_BURST", self.rate_limit_burst, 1, 1000),
            ("INVESTIFY_AUTH_FAILURES_PER_MINUTE", self.auth_failures_per_minute, 1, 600),
            ("INVESTIFY_MAX_BODY_BYTES", self.max_body_bytes, 1024, 128 * 1024),
        ):
            if (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                    or not low <= value <= high):
                raise ConfigurationError(f"{name} must be between {low} and {high}")
        if type(self.rate_limit_burst) is not int or type(self.max_body_bytes) is not int:
            raise ConfigurationError("INVESTIFY_RATE_LIMIT_BURST and INVESTIFY_MAX_BODY_BYTES must be integers")
        for origin in self.cors_origins:
            if not (_HTTPS_ORIGIN.fullmatch(origin) or
                    not self.production and _LOCAL_ORIGIN.fullmatch(origin)):
                raise ConfigurationError(
                    "INVESTIFY_CORS_ORIGINS takes exact https origins (http://localhost only in "
                    "development); wildcards are not allowed")

    @property
    def production(self) -> bool:
        return self.environment == "production"

    @classmethod
    def from_environ(cls, environ: Mapping[str, str] | None = None) -> ServiceSettings:
        env = os.environ if environ is None else environ
        try:
            credentials = CredentialStore.from_environment(env)
        except CredentialError as error:
            raise ConfigurationError(str(error)) from None
        origins = tuple(item.strip().lower() for item in env.get("INVESTIFY_CORS_ORIGINS", "").split(",")
                        if item.strip())
        return cls(
            environment=(env.get("INVESTIFY_ENV", "").strip().lower() or "production"),
            credentials=credentials,
            rate_limit_per_minute=_number(env, "INVESTIFY_RATE_LIMIT_PER_MINUTE", 120.0),
            rate_limit_burst=_integer(env, "INVESTIFY_RATE_LIMIT_BURST", 60),
            auth_failures_per_minute=_number(env, "INVESTIFY_AUTH_FAILURES_PER_MINUTE", 10.0),
            max_body_bytes=_integer(env, "INVESTIFY_MAX_BODY_BYTES", 64 * 1024),
            trust_proxy_headers=_flag(env, "INVESTIFY_TRUST_PROXY_HEADERS"),
            cors_origins=origins,
        )


def _number(env: Mapping[str, str], name: str, default: float) -> float:
    text = env.get(name, "").strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        raise ConfigurationError(f"{name} must be a number") from None


def _integer(env: Mapping[str, str], name: str, default: int) -> int:
    text = env.get(name, "").strip()
    if not text:
        return default
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise ConfigurationError(f"{name} must be a whole number")
    return int(text)


def _flag(env: Mapping[str, str], name: str) -> bool:
    text = env.get(name, "").strip().lower()
    if text in ("", "0", "false", "no"):
        return False
    if text in ("1", "true", "yes"):
        return True
    raise ConfigurationError(f"{name} must be 1 or 0")

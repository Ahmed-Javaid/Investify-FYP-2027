"""The service boundary: rate limits, authentication, security headers and logs.

``ServiceGuard`` is the outermost application middleware, so it runs before
routing. Unauthenticated requests therefore learn nothing about which routes
exist. Order for each HTTP request:

1. one token from the client's bucket, else 429 with Retry-After;
2. ``/health`` (and a CORS preflight, when CORS is configured) passes without
   credentials; every other path needs an ``X-API-Key`` or HTTP Basic
   credentials, else 401. A client with too many recent failed attempts gets
   429 before its next attempt is checked;
3. security headers are added to every response, including errors;
4. one log line records method, path, status, duration, client address and
   principal name. Request bodies, query strings, headers and attempted
   usernames are never logged.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import time

import anyio
import anyio.to_thread
from starlette.datastructures import Headers
from starlette.requests import ClientDisconnect

from investify.service.credentials import Authenticator, parse_basic_authorization
from investify.service.ratelimit import TokenBucketLimiter, client_key, retry_after_seconds
from investify.service.settings import ServiceSettings

logger = logging.getLogger("investify.service")

REALM = 'Basic realm="Investify research service", charset="UTF-8"'
API_POLICY = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
DOCS_POLICY = ("default-src 'none'; script-src https://cdn.jsdelivr.net 'unsafe-inline'; "
               "style-src https://cdn.jsdelivr.net 'unsafe-inline'; img-src https://fastapi.tiangolo.com data:; "
               "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
SECURITY_HEADERS = (
    (b"cache-control", b"no-store"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
)
_REPLACED = {name for name, _ in SECURITY_HEADERS} | {b"content-security-policy", b"server"}


class _Locked:
    def __init__(self, wait: float):
        self.wait = wait


async def send_json(send, status: int, value: dict, headers: tuple[tuple[bytes, bytes], ...] = ()) -> None:
    body = json.dumps(value, allow_nan=False).encode("utf-8")
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json; charset=utf-8"),
                            (b"content-length", str(len(body)).encode("ascii")), *headers]})
    await send({"type": "http.response.body", "body": body})


def _loggable(text: str) -> str:
    # Escape control characters so a crafted path or forwarded address cannot forge log lines.
    return text[:200].encode("unicode_escape").decode("ascii")


class ServiceGuard:
    def __init__(self, app, *, settings: ServiceSettings, page_policy: str,
                 docs_paths: frozenset[str] = frozenset()):
        self.app = app
        self.settings = settings
        self.authenticator = Authenticator(settings.credentials)
        self.limiter = TokenBucketLimiter(settings.rate_limit_per_minute, settings.rate_limit_burst)
        failures = settings.auth_failures_per_minute
        self.failures = TokenBucketLimiter(failures, max(1, int(failures)))
        self.page_policy = page_policy.encode("ascii")
        self.docs_paths = docs_paths
        self._kdf_limiter = None

    def _policy(self, path: str) -> bytes:
        if path == "/":
            return self.page_policy
        if path in self.docs_paths:
            return DOCS_POLICY.encode("ascii")
        return API_POLICY.encode("ascii")

    def _is_preflight(self, scope) -> bool:
        if not self.settings.cors_origins or scope["method"] != "OPTIONS":
            return False
        names = {name for name, _ in scope.get("headers", ())}
        return b"origin" in names and b"access-control-request-method" in names

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        path = scope.get("path", "")
        client = client_key(scope, self.settings.trust_proxy_headers)
        state = {"status": None, "principal": "-", "note": ""}
        policy = self._policy(path)

        async def guarded_send(message):
            if message["type"] == "http.response.start":
                state["status"] = message["status"]
                headers = [(name, value) for name, value in message.get("headers", ())
                           if name.lower() not in _REPLACED]
                headers.extend(SECURITY_HEADERS)
                headers.append((b"content-security-policy", policy))
                message = {**message, "headers": headers}
            await send(message)

        try:
            wait = self.limiter.acquire(client)
            if wait:
                seconds = retry_after_seconds(wait)
                state["note"] = " rate_limited"
                await send_json(guarded_send, 429, {"error": f"Too many requests; retry after {seconds} seconds"},
                                ((b"retry-after", str(seconds).encode("ascii")),))
                return
            if path == "/health" or self._is_preflight(scope):
                await self.app(scope, receive, guarded_send)
                return
            outcome = await self._authenticate(scope, client)
            if isinstance(outcome, _Locked):
                seconds = retry_after_seconds(outcome.wait)
                state["note"] = " auth_locked"
                await send_json(guarded_send, 429,
                                {"error": f"Too many failed sign-in attempts; retry after {seconds} seconds"},
                                ((b"retry-after", str(seconds).encode("ascii")),))
                return
            if outcome is None:
                await send_json(guarded_send, 401, {"error": "Authentication required"},
                                ((b"www-authenticate", REALM.encode("ascii")),))
                return
            state["principal"] = outcome
            await self.app(scope, receive, guarded_send)
        except ClientDisconnect:
            state["note"] = " client_disconnected"
        except Exception as error:  # noqa: BLE001 - the boundary must answer every failure
            # The type and location are enough to investigate; an exception's
            # message can contain request data, so it is not logged.
            frame = error.__traceback__
            while frame is not None and frame.tb_next is not None:
                frame = frame.tb_next
            where = (f"{os.path.basename(frame.tb_frame.f_code.co_filename)}:{frame.tb_lineno}"
                     if frame is not None else "unknown")
            logger.error("unhandled %s at %s for %s %s", type(error).__name__, where,
                         scope.get("method", "-"), _loggable(path))
            if state["status"] is None:
                with contextlib.suppress(Exception):  # the client may already be gone
                    await send_json(guarded_send, 500, {"error": "Internal server error"})
        finally:
            logger.info("%s %s %s %.1fms client=%s principal=%s%s", scope.get("method", "-"),
                        _loggable(path), state["status"] or "-",
                        (time.perf_counter() - started) * 1000, _loggable(client), state["principal"],
                        state["note"])

    async def _authenticate(self, scope, client: str):
        """Return the principal name, None for missing/invalid credentials, or _Locked."""
        headers = Headers(scope=scope)
        api_keys = headers.getlist("x-api-key")
        authorizations = headers.getlist("authorization")
        if not api_keys and not authorizations:
            return None
        wait = self.failures.wait_time(client)
        if wait:
            return _Locked(wait)
        principal = None
        if len(api_keys) + len(authorizations) == 1:
            if api_keys:
                principal = self.authenticator.verify_api_key(api_keys[0])
            else:
                credentials = parse_basic_authorization(authorizations[0])
                if credentials is not None:
                    principal = self.authenticator.cached_basic(*credentials)
                    if principal is None:
                        if self._kdf_limiter is None:
                            # At most two key derivations at once, so failed logins
                            # cannot occupy the worker threads that serve requests.
                            self._kdf_limiter = anyio.CapacityLimiter(2)
                        principal = await anyio.to_thread.run_sync(
                            self.authenticator.verify_basic, *credentials, limiter=self._kdf_limiter)
        if principal is None:
            self.failures.acquire(client)
            logger.warning("authentication failed client=%s", _loggable(client))
        return principal

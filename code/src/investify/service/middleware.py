"""The service boundary: rate limits, authentication, security headers and logs.

``ServiceGuard`` is the outermost application middleware, so it runs before
routing. Unauthenticated requests therefore learn nothing about which routes
exist. Order for each HTTP request:

1. one token from the client's bucket, else 429 with Retry-After;
2. ``/health`` (and a CORS preflight, when CORS is configured) passes without
   credentials, and ``/login`` serves and checks the sign-in page; every other
   path needs an ``X-API-Key``, HTTP Basic credentials or a valid session
   cookie from ``/login``, else a browser page request is sent to ``/login``
   and anything else gets 401. A client with too many recent failed attempts
   gets 429 before its next attempt is checked. A request that changes state
   on the strength of the cookie must come from the service's own pages;
3. security headers are added to every response, including errors, with HSTS
   in production;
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
from urllib.parse import urlsplit

import anyio
import anyio.to_thread
from starlette.datastructures import Headers
from starlette.requests import ClientDisconnect

from investify.service.credentials import Authenticator, parse_basic_authorization
from investify.service.ratelimit import TokenBucketLimiter, client_key, retry_after_seconds
from investify.service.session import (
    LOGIN_BODY_LIMIT,
    LOGIN_PATH,
    LOGIN_POLICY,
    LOGOUT_PATH,
    SessionSigner,
    cleared_cookie,
    login_page,
    parse_login_form,
    session_cookie,
    session_token,
)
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
HSTS = (b"strict-transport-security", b"max-age=31536000")
_REPLACED = ({name for name, _ in SECURITY_HEADERS}
             | {b"content-security-policy", b"server", b"strict-transport-security"})
LOGIN_BODY_SECONDS = 10.0
SIGNED_OUT = "Your session has ended; sign in again"


class _Locked:
    def __init__(self, wait: float):
        self.wait = wait


async def send_json(send, status: int, value: dict, headers: tuple[tuple[bytes, bytes], ...] = ()) -> None:
    body = json.dumps(value, allow_nan=False).encode("utf-8")
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json; charset=utf-8"),
                            (b"content-length", str(len(body)).encode("ascii")), *headers]})
    await send({"type": "http.response.body", "body": body})


async def send_html(send, status: int, body: bytes, headers: tuple[tuple[bytes, bytes], ...] = ()) -> None:
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"text/html; charset=utf-8"),
                            (b"content-length", str(len(body)).encode("ascii")), *headers]})
    await send({"type": "http.response.body", "body": body})


async def send_redirect(send, location: bytes, headers: tuple[tuple[bytes, bytes], ...] = ()) -> None:
    await send({"type": "http.response.start", "status": 303,
                "headers": [(b"location", location), (b"content-length", b"0"), *headers]})
    await send({"type": "http.response.body", "body": b""})


def _same_origin(headers: Headers, *, allow_unmarked: bool) -> bool:
    """Whether a browser says the request came from this service's own pages.

    Browsers mark every request with Sec-Fetch-Site and every POST with Origin.
    A request with neither comes from a script, which carries no cookie on its
    own; ``allow_unmarked`` accepts it for the sign-in form only.
    """
    site = headers.get("sec-fetch-site")
    if site is not None:
        return site == "same-origin"
    origin, host = headers.get("origin"), headers.get("host")
    if origin is None:
        return allow_unmarked
    return bool(host) and urlsplit(origin).netloc.lower() == host.lower()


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
        self.sessions = SessionSigner()
        self._kdf_limiter = None

    def _kdf(self):
        if self._kdf_limiter is None:
            # At most two key derivations at once, so failed logins
            # cannot occupy the worker threads that serve requests.
            self._kdf_limiter = anyio.CapacityLimiter(2)
        return self._kdf_limiter

    def _policy(self, path: str) -> bytes:
        if path == "/":
            return self.page_policy
        if path == LOGIN_PATH:
            return LOGIN_POLICY.encode("ascii")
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
                if self.settings.production:
                    headers.append(HSTS)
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
            if path == LOGIN_PATH:
                await self._login(scope, receive, guarded_send, client, state)
                return
            secure = self.settings.production
            if path == LOGOUT_PATH and scope["method"] == "POST":
                await send_redirect(guarded_send, LOGIN_PATH.encode("ascii"),
                                    ((b"set-cookie", cleared_cookie(secure=secure)),))
                return
            headers = Headers(scope=scope)
            token = session_token(headers.getlist("cookie"))
            outcome = await self._authenticate(scope, client, token)
            if isinstance(outcome, _Locked):
                seconds = retry_after_seconds(outcome.wait)
                state["note"] = " auth_locked"
                await send_json(guarded_send, 429,
                                {"error": f"Too many failed sign-in attempts; retry after {seconds} seconds"},
                                ((b"retry-after", str(seconds).encode("ascii")),))
                return
            if outcome is None:
                if scope["method"] in ("GET", "HEAD") and "text/html" in headers.get("accept", ""):
                    # A browser opening a page goes to the sign-in page, not the Basic prompt.
                    cleared = ((b"set-cookie", cleared_cookie(secure=secure)),) if token is not None else ()
                    await send_redirect(guarded_send, LOGIN_PATH.encode("ascii"), cleared)
                elif token is not None:
                    # No Basic challenge here, so the browser shows no prompt over the page.
                    await send_json(guarded_send, 401, {"error": SIGNED_OUT})
                else:
                    await send_json(guarded_send, 401, {"error": "Authentication required"},
                                    ((b"www-authenticate", REALM.encode("ascii")),))
                return
            principal, by_session = outcome
            if (by_session and scope["method"] not in ("GET", "HEAD", "OPTIONS")
                    and not _same_origin(headers, allow_unmarked=False)):
                state["note"] = " cross_site_refused"
                await send_json(guarded_send, 403, {"error": "Cross-site request refused"})
                return
            state["principal"] = principal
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

    async def _authenticate(self, scope, client: str, token: str | None):
        """Return (principal, by_session), None for missing or invalid credentials, or _Locked.

        An API key or Basic credentials take precedence over a session cookie. A
        wrong key or password counts towards the lockout; a stale or altered
        cookie does not, so the pages left open across a restart cannot lock
        everyone out.
        """
        headers = Headers(scope=scope)
        api_keys = headers.getlist("x-api-key")
        authorizations = headers.getlist("authorization")
        if not api_keys and not authorizations:
            principal = self.sessions.verify(token) if token else None
            return (principal, True) if principal is not None else None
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
                    principal = await self._verify_password(*credentials)
        if principal is None:
            self.failures.acquire(client)
            logger.warning("authentication failed client=%s", _loggable(client))
            return None
        return principal, False

    async def _verify_password(self, username: str, password: str) -> str | None:
        principal = self.authenticator.cached_basic(username, password)
        if principal is None:
            principal = await anyio.to_thread.run_sync(
                self.authenticator.verify_basic, username, password, limiter=self._kdf())
        return principal

    async def _read_form(self, receive, headers: Headers) -> bytes | None:
        """The body of a URL-encoded form of at most LOGIN_BODY_LIMIT bytes, else None."""
        if headers.get("content-type", "").split(";")[0].strip().lower() != "application/x-www-form-urlencoded":
            return None
        declared = headers.get("content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > LOGIN_BODY_LIMIT):
            return None
        body = bytearray()
        try:
            with anyio.fail_after(LOGIN_BODY_SECONDS):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        raise ClientDisconnect()
                    body.extend(message.get("body", b""))
                    if len(body) > LOGIN_BODY_LIMIT:
                        return None
                    if not message.get("more_body", False):
                        return bytes(body)
        except TimeoutError:
            return None

    async def _login(self, scope, receive, send, client: str, state: dict) -> None:
        """GET shows the sign-in page; POST checks it and sets the session cookie."""
        method = scope["method"]
        if method in ("GET", "HEAD"):
            await send_html(send, 200, login_page())
            return
        if method != "POST":
            await send_json(send, 405, {"error": "Method not allowed"}, ((b"allow", b"GET, HEAD, POST"),))
            return
        headers = Headers(scope=scope)
        if not _same_origin(headers, allow_unmarked=True):
            state["note"] = " cross_site_refused"
            await send_html(send, 403, login_page("This sign-in came from another site and was refused."))
            return
        wait = self.failures.wait_time(client)
        if wait:
            seconds = retry_after_seconds(wait)
            state["note"] = " auth_locked"
            await send_html(send, 429, login_page(f"Too many failed sign-in attempts. Try again in {seconds} seconds."),
                            ((b"retry-after", str(seconds).encode("ascii")),))
            return
        body = await self._read_form(receive, headers)
        credentials = parse_login_form(body) if body is not None else None
        if credentials is None:
            await send_html(send, 400, login_page("Enter a username and a password."))
            return
        principal = await self._verify_password(*credentials)
        if principal is None:
            self.failures.acquire(client)
            logger.warning("authentication failed client=%s", _loggable(client))
            await send_html(send, 401, login_page("That username and password do not match."))
            return
        state["principal"] = principal
        cookie = session_cookie(self.sessions.issue(principal), secure=self.settings.production)
        await send_redirect(send, b"/", ((b"set-cookie", cookie),))

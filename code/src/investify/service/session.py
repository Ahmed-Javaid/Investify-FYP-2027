"""The browser sign-in page and its signed session cookie; standard library only.

A browser signs in once on ``/login`` with the same username and password as
HTTP Basic. The service then sets a session cookie that names the user, its
expiry and an HMAC-SHA256 tag made with a random per-process key, so the
cookie cannot be forged or extended, and every session ends when the process
restarts. The cookie is HttpOnly, SameSite=Strict, limited to eight hours,
and Secure in production. The page has no script; its one inline style block
is allowed by hash in the Content-Security-Policy.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
import time
from urllib.parse import parse_qs

from investify.service.credentials import MAX_SECRET_LENGTH, MAX_USERNAME_LENGTH

SESSION_COOKIE = "investify_session"
SESSION_SECONDS = 8 * 3600
LOGIN_PATH = "/login"
LOGOUT_PATH = "/logout"
LOGIN_BODY_LIMIT = 2048
_MAX_TOKEN_LENGTH = 400


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class SessionSigner:
    """Issue and check session tokens of the form ``user.expiry.tag``."""

    def __init__(self, *, seconds: int = SESSION_SECONDS, clock=time.time, key: bytes | None = None):
        self._key = key or secrets.token_bytes(32)
        self.seconds = seconds
        self._clock = clock

    def _tag(self, payload: str) -> bytes:
        return hmac.new(self._key, payload.encode("ascii"), hashlib.sha256).digest()

    def issue(self, principal: str) -> str:
        payload = f"{_encode(principal.encode('utf-8'))}.{int(self._clock()) + self.seconds}"
        return f"{payload}.{_encode(self._tag(payload))}"

    def verify(self, token: str) -> str | None:
        """The principal a valid, unexpired token names, else None."""
        if not token or len(token) > _MAX_TOKEN_LENGTH:
            return None
        parts = token.split(".")
        if len(parts) != 3 or not parts[1].isdigit():
            return None
        payload = f"{parts[0]}.{parts[1]}"
        try:
            presented = _decode(parts[2])
            principal = _decode(parts[0]).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            return None
        if not hmac.compare_digest(presented, self._tag(payload)):
            return None
        if int(parts[1]) <= self._clock() or not principal:
            return None
        return principal


def session_cookie(token: str, *, secure: bool) -> bytes:
    flags = f"Path=/; Max-Age={SESSION_SECONDS}; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "")
    return f"{SESSION_COOKIE}={token}; {flags}".encode("ascii")


def cleared_cookie(*, secure: bool) -> bytes:
    flags = "Path=/; Max-Age=0; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "")
    return f"{SESSION_COOKIE}=; {flags}".encode("ascii")


def session_token(cookie_headers: list[str]) -> str | None:
    """The session token from the Cookie request headers, if one is present."""
    for header in cookie_headers:
        for item in header.split(";"):
            name, separator, value = item.strip().partition("=")
            if separator and name == SESSION_COOKIE:
                return value.strip()[:_MAX_TOKEN_LENGTH + 1]
    return None


def parse_login_form(body: bytes) -> tuple[str, str] | None:
    """(username, password) from a URL-encoded sign-in form, or None."""
    try:
        fields = parse_qs(body.decode("ascii"), keep_blank_values=True, strict_parsing=True,
                          max_num_fields=4, errors="strict")
    except (UnicodeDecodeError, ValueError):
        return None
    usernames, passwords = fields.get("username", []), fields.get("password", [])
    if len(usernames) != 1 or len(passwords) != 1:
        return None
    username, password = usernames[0], passwords[0]
    if (not username or not password or len(username) > MAX_USERNAME_LENGTH or len(password) > MAX_SECRET_LENGTH
            or any(ord(character) < 32 or ord(character) == 127 for character in username + password)):
        return None
    return username, password


_STYLE = """
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#F8F5F2;color:#13202E;
font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{width:min(400px,calc(100vw - 32px));background:#fff;border:1px solid #E4DDD5;border-radius:14px;
padding:32px 28px;box-shadow:0 10px 30px rgba(19,32,46,.08)}
.brand{margin:0 0 18px;font-size:14px;font-weight:800;letter-spacing:.14em;color:#267B86}
h1{margin:0 0 6px;font-size:22px;line-height:1.25}
.lead{margin:0 0 18px;font-size:14px;color:#4A5665}
.error{margin:0 0 4px;padding:10px 12px;border-radius:9px;background:#FBEAEA;color:#8A2328;font-size:14px}
label{display:block;margin:14px 0 6px;font-size:13px;font-weight:600}
input{width:100%;padding:11px 12px;border:1px solid #CFC6BC;border-radius:9px;background:#FFFDFB;color:inherit;font:inherit}
input:focus{outline:3px solid rgba(38,123,134,.25);border-color:#267B86}
button{width:100%;margin-top:22px;padding:12px;border:0;border-radius:9px;background:#267B86;color:#fff;
font:inherit;font-weight:700;cursor:pointer}
button:hover{background:#1F6670}
.note{margin:22px 0 0;font-size:12px;color:#6B7480}
"""
_STYLE_HASH = base64.b64encode(hashlib.sha256(_STYLE.encode("ascii")).digest()).decode("ascii")
LOGIN_POLICY = (f"default-src 'none'; style-src 'sha256-{_STYLE_HASH}'; form-action 'self'; "
                "frame-ancestors 'none'; base-uri 'none'")


def login_page(message: str | None = None) -> bytes:
    """The sign-in page; ``message`` is one of the service's own fixed texts, never user input."""
    notice = f'<p class="error" role="alert">{message}</p>\n' if message else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in | Investify</title>
<style>{_STYLE}</style>
</head>
<body>
<main>
<p class="brand">INVESTIFY</p>
<h1>Sign in to the research service</h1>
<p class="lead">Recorded NVDA decisions with checked explanations. An educational research prototype, not investment advice.</p>
{notice}<form method="post" action="{LOGIN_PATH}">
<label for="username">Username</label>
<input id="username" name="username" autocomplete="username" required maxlength="{MAX_USERNAME_LENGTH}" autofocus>
<label for="password">Password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required maxlength="{MAX_SECRET_LENGTH}">
<button type="submit">Sign in</button>
</form>
<p class="note">For the FYP evaluation panel, the supervisor and the team (FYP F26-003).</p>
</main>
</body>
</html>
""".encode("utf-8")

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
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#F5F7FB;color:#0B1324;
font:16px/1.55 "Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,Roboto,"Helvetica Neue",Arial,sans-serif;
background-image:radial-gradient(circle at 10% 6%,rgba(125,211,252,.45),transparent 38%),
radial-gradient(circle at 94% 16%,rgba(196,181,253,.45),transparent 36%)}
main{width:min(960px,100%);display:grid;grid-template-columns:1.05fr .95fr;background:rgba(255,255,255,.88);
border:1px solid rgba(30,41,59,.14);border-radius:32px;box-shadow:0 30px 60px -32px rgba(15,23,42,.35);overflow:hidden}
.story{padding:42px 40px;background:linear-gradient(160deg,rgba(13,148,136,.08),rgba(124,58,237,.07));
border-right:1px solid rgba(30,41,59,.1)}
.brand{display:flex;align-items:center;gap:10px;margin:0 0 30px;font-weight:800;font-size:19px;letter-spacing:-.02em}
h1{margin:0 0 14px;font-size:36px;line-height:1.04;letter-spacing:-.045em}
h1 em{display:block;font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-weight:600;color:#0F766E}
.lead{margin:0 0 22px;color:#334155;font-size:15px}
.facts{list-style:none;margin:0;padding:0;display:grid;gap:9px;font-size:14px;color:#334155}
.facts li{padding-left:18px;position:relative}
.facts li::before{content:"";position:absolute;left:0;top:.6em;width:8px;height:8px;border-radius:50%;background:#0284C7}
.wip{display:inline-block;margin-top:26px;padding:8px 14px;border:1px solid rgba(30,41,59,.2);border-radius:999px;
font:600 11.5px/1 "Cascadia Mono",ui-monospace,Consolas,monospace;letter-spacing:.1em;text-transform:uppercase;color:#5B6B82}
.form{padding:42px 38px}
h2{margin:0 0 6px;font-size:24px;letter-spacing:-.03em}
.sub{margin:0 0 18px;font-size:14px;color:#5B6B82}
.error{margin:0 0 4px;padding:11px 15px;border-radius:16px;background:#FDECEE;color:#9F1239;font-size:14px}
label{display:block;margin:16px 0 7px;font-size:13px;font-weight:650}
input{width:100%;padding:13px 17px;border:1px solid rgba(30,41,59,.26);border-radius:999px;background:#fff;color:inherit;font:inherit}
input:focus{outline:3px solid rgba(2,132,199,.25);border-color:#0284C7}
button{width:100%;margin-top:24px;padding:14px;border:0;border-radius:999px;color:#fff;font:inherit;font-weight:700;cursor:pointer;
background:linear-gradient(100deg,#0D9488,#0284C7 48%,#7C3AED);box-shadow:0 12px 28px -12px rgba(2,132,199,.6)}
button:hover{filter:brightness(1.06)}
.note{margin:22px 0 0;font-size:12.5px;color:#5B6B82}
@media(max-width:760px){main{grid-template-columns:1fr}.story{border-right:0;border-bottom:1px solid rgba(30,41,59,.1);
padding:30px 26px}.form{padding:30px 26px}h1{font-size:30px}}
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
<section class="story">
<p class="brand"><svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true"><defs><linearGradient id="mark" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0D9488"/><stop offset=".5" stop-color="#0284C7"/><stop offset="1" stop-color="#7C3AED"/></linearGradient></defs><rect x="1.5" y="1.5" width="29" height="29" rx="10" fill="none" stroke="url(#mark)" stroke-width="2"/><path d="M6.5 17.5l3-3.2 2.8 2.6 2.4-2.2 3.3 4.3 7.5-8.6" fill="none" stroke="url(#mark)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>Investify</p>
<h1>See the evidence. <em>Check every claim.</em></h1>
<p class="lead">An educational research prototype: it shows what pushed a model's Buy, Hold or Sell call and checks every number in the explanation. Not investment advice.</p>
<ul class="facts"><li>FAST NUCES, Final Year Project F26-003</li><li>Soban Ahmad, Rafay Ul Haq and Ahmed Javaid</li><li>Supervised by Mr. Irfan Ullah</li></ul>
<span class="wip">Work in progress &middot; Iteration 2 of 4</span>
</section>
<section class="form">
<h2>Sign in to the research service</h2>
<p class="sub">For the FYP evaluation panel, the supervisor and the team.</p>
{notice}<form method="post" action="{LOGIN_PATH}">
<label for="username">Username</label>
<input id="username" name="username" autocomplete="username" required maxlength="{MAX_USERNAME_LENGTH}" autofocus>
<label for="password">Password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required maxlength="{MAX_SECRET_LENGTH}">
<button type="submit">Sign in</button>
</form>
<p class="note">Recorded NVDA decisions with checked explanations. No prices, headlines or posts are served.</p>
</section>
</main>
</body>
</html>
""".encode("utf-8")

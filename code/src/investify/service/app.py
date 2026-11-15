"""FastAPI research service over the recorded NVDA decision demo.

Every route answers with the same bytes as the standard-library demo server
(``investify.demo_server``): it calls the same ``DemoCatalog``, ``record_view``,
``risk_view``, ``verify_view`` and ``explain_view`` and encodes the result with
the same ``json.dumps`` call, so the existing page works unchanged. The
deployment boundary (authentication, rate limits, security headers, logs) is
``middleware.ServiceGuard``; request models and body limits are here.

Nothing is trained, fetched or generated at serving time. No local LLM is
configured, so ``/api/explain`` returns the verified deterministic explanation.

Deliberate differences from the standard-library server, all on requests the
page never sends: unknown body fields are refused (400; that server ignored
them); body type errors are worded by the request model (400); bodies over
``INVESTIFY_MAX_BODY_BYTES`` (64 KiB by default, against 128 KiB there) get
413; a body sent without a length is read up to the same limit (that server
refused it); a JSON body nested too deeply gets 400 and a body that stops
arriving gets 408 instead of a dropped connection; a wrong method gets 405
instead of 404 or 501; a response that cannot be encoded gets 500 instead of
a dropped connection.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from collections.abc import Callable
from typing import Annotated, Any
from urllib.parse import parse_qs

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import Response

from investify import demo_server
from investify.demo_server import DemoCatalog, explain_view, record_view, risk_view, verify_view
from investify.explain.local_llm import LocalExplainer
from investify.service.middleware import ServiceGuard
from investify.service.settings import ServiceSettings

logger = logging.getLogger("investify.service")

SERVICE_VERSION = "0.1.0"
BODY_TIMEOUT_SECONDS = 10.0
TOO_LARGE = "Explanation request is empty or too large"
PROFILE_NOTICE = "Project prototype, not a validated risk instrument. No answers are defaulted."
DOCS_URL = "/docs"
OPENAPI_URL = "/openapi.json"
# The files the standard-library server hashes for /health, in its order.
HEALTH_SOURCES = (
    "src/investify/demo_server.py", "src/investify/explain/verifier.py",
    "src/investify/explain/pipeline.py", "app/mideval_demo.html",
    "src/investify/explain/local_llm.py", "src/investify/explain/template.py",
    "src/investify/explain/context.py", "src/investify/risk_profile.py",
    "src/investify/risk_comparator.py", "src/investify/decision_record.py",
    "app/demo_state.js",
)
_INLINE_SCRIPT = re.compile(rb"<script>(.*?)</script>", re.S)
_TELEMETRY_OFF = {"tracing": False, "metrics": False, "logs": False,
                  "operation_spans": False, "auto_configure": False}

Identifier = Annotated[str, Field(max_length=64)]


class _StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class VerifyRequest(_StrictRequest):
    """POST /api/verify: check an explanation against one recorded decision."""

    corpus: Identifier
    session: Identifier
    text: str
    payload: Any = Field(default=None, description=(
        "JSON claims beside the text, or null. The verifier reports a malformed payload as a failed claim."))
    strict_prose: bool = True


class ExplainRequest(_StrictRequest):
    """POST /api/explain: the verified guided explanation for one recorded decision."""

    corpus: Identifier
    session: Identifier


class RiskComparatorRequest(_StrictRequest):
    """POST /api/risk-comparator: score the separate prototype blend for one held-out session."""

    corpus: Identifier
    session: Identifier
    capacity: dict[str, str]
    tolerance: list[int]


class RequestRejected(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def json_response(status: int, value: Any) -> Response:
    """Encode exactly as the standard-library server does."""
    return Response(json.dumps(value, allow_nan=False).encode("utf-8"), status_code=status,
                    media_type="application/json; charset=utf-8")


def _html_newlines(text: bytes) -> bytes:
    # HTML parsing turns CRLF and lone CR into LF before a script is hashed;
    # the page file is stored with CRLF line endings.
    return text.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def page_policy(page_html: bytes) -> str:
    """Content-Security-Policy for the demo page: its inline script is allowed by hash."""
    hashes = "".join(
        f" 'sha256-{base64.b64encode(hashlib.sha256(_html_newlines(script)).digest()).decode('ascii')}'"
        for script in _INLINE_SCRIPT.findall(page_html))
    return ("default-src 'none'; script-src 'self'" + hashes + "; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'")


def _reject_constant(value: str):
    raise ValueError(f"Non-finite JSON number: {value}")


async def read_json_body(request: Request, limit: int) -> Any:
    """Read a JSON body with the standard-library server's checks and a size limit."""
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise RequestRejected(415, "Use a JSON explanation request")
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            length = int(declared)
        except ValueError:
            length = 0
        if not 0 < length <= limit:
            raise RequestRejected(413, TOO_LARGE)
    body = bytearray()
    try:
        with anyio.fail_after(BODY_TIMEOUT_SECONDS):
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > limit:
                    raise RequestRejected(413, TOO_LARGE)
    except TimeoutError:
        raise RequestRejected(408, "The request body did not arrive in time") from None
    if not body:
        raise RequestRejected(413, TOO_LARGE)
    try:
        return json.loads(bytes(body), parse_constant=_reject_constant)
    except RecursionError:
        raise RequestRejected(400, "The JSON request is nested too deeply") from None


def validate_request(model: type[BaseModel], raw: Any) -> dict:
    """Apply the request model; its message names the field, never the submitted value."""
    try:
        return model.model_validate(raw).model_dump()
    except ValidationError as error:
        problem = error.errors(include_url=False, include_context=False, include_input=False)[0]
        field = ".".join(str(part) for part in problem["loc"])[:80]
        prefix = f"Invalid request field {field}" if field else "Invalid request"
        raise RequestRejected(400, f"{prefix}: {problem['msg']}") from None


def _body(model: type[BaseModel]) -> dict:
    return {"requestBody": {"required": True,
                            "content": {"application/json": {"schema": model.model_json_schema()}}}}


def create_app(settings: ServiceSettings | None = None, *, catalog: DemoCatalog | None = None,
               explainer: LocalExplainer | None = None) -> FastAPI:
    """Build the service. Settings come from the environment unless given."""
    settings = ServiceSettings.from_environ() if settings is None else settings
    catalog = DemoCatalog() if catalog is None else catalog
    explainer = LocalExplainer() if explainer is None else explainer
    root = demo_server.ROOT
    page_html = (root / "app/mideval_demo.html").read_bytes()
    state_js = (root / "app/demo_state.js").read_bytes()
    source_hashes = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in (root / name for name in HEALTH_SOURCES)}
    development = not settings.production
    docs_paths = frozenset({DOCS_URL, DOCS_URL + "/oauth2-redirect"}) if development else frozenset()
    middleware = [Middleware(ServiceGuard, settings=settings, page_policy=page_policy(page_html),
                             docs_paths=docs_paths)]
    if settings.cors_origins:
        middleware.append(Middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                                     allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-API-Key"],
                                     allow_credentials=False, max_age=600))
    app = FastAPI(
        title="Investify research service", version=SERVICE_VERSION,
        description="Recorded NVDA decisions with live explanation checking. Educational output only; "
                    "not investment advice.",
        docs_url=DOCS_URL if development else None, redoc_url=None,
        openapi_url=OPENAPI_URL if development else None,
        redirect_slashes=False, middleware=middleware, telemetry=_TELEMETRY_OFF,
    )

    async def http_error(_request: Request, error: StarletteHTTPException) -> Response:
        messages = {404: "Page not found", 405: "Method not allowed"}
        response = json_response(error.status_code, {"error": messages.get(error.status_code, str(error.detail))})
        for name, value in (error.headers or {}).items():
            response.headers[name] = value
        return response

    async def validation_error(_request: Request, _error: RequestValidationError) -> Response:
        return json_response(400, {"error": "Invalid request"})

    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)

    async def answer(request: Request, model: type[BaseModel], view: Callable[[dict], dict]) -> Response:
        try:
            raw = await read_json_body(request, settings.max_body_bytes)
            data = validate_request(model, raw)
            value = await run_in_threadpool(view, data)
        except RequestRejected as rejected:
            return json_response(rejected.status, {"error": rejected.message})
        except (UnicodeError, ValueError) as error:
            return json_response(400, {"error": str(error)})
        return json_response(200, value)

    @app.get("/", include_in_schema=False)
    async def page() -> Response:
        return Response(page_html, media_type="text/html; charset=utf-8")

    @app.get("/static/demo_state.js", include_in_schema=False)
    async def page_state() -> Response:
        return Response(state_js, media_type="text/javascript; charset=utf-8")

    @app.get("/health", summary="Readiness and source hashes; open without credentials")
    async def health() -> Response:
        return json_response(200, {"ready": bool(catalog.records),
                                   "records": sum(len(rows) for rows in catalog.records.values()),
                                   "source_sha256": source_hashes,
                                   "verifier_contract": demo_server.VERIFIER_CONTRACT_VERSION})

    @app.get("/api/catalog", summary="Recorded corpora, sessions and comparator scopes")
    async def catalog_summary() -> Response:
        return json_response(200, await run_in_threadpool(catalog.summary))

    @app.get("/api/profile-contract", summary="The prototype profile questions; no answers are defaulted")
    async def profile_contract() -> Response:
        return json_response(200, {"version": demo_server.PROFILE_VERSION,
                                   "capacity_options": demo_server.CAPACITY_OPTIONS,
                                   "capacity_weights": demo_server.CAPACITY_WEIGHTS,
                                   "tolerance_questions": demo_server.TOLERANCE_QUESTIONS,
                                   "notice": PROFILE_NOTICE})

    @app.get("/api/explainer-status", summary="Whether a local LLM is configured (never, in this service)")
    async def explainer_status() -> Response:
        config = explainer.config
        return json_response(200, {"configured": config.model is not None, "model": config.model,
                                   "base_url": config.base_url, "max_attempts": config.max_attempts,
                                   "timeout_seconds": config.timeout_seconds,
                                   "prompt_version": demo_server.PROMPT_VERSION})

    @app.get("/api/record", summary="One recorded decision with its evidence and verified template",
             openapi_extra={"parameters": [
                 {"name": "corpus", "in": "query", "required": True, "schema": {"type": "string"}},
                 {"name": "session", "in": "query", "required": True, "schema": {"type": "string"}}]})
    async def record(request: Request) -> Response:
        # Parse exactly as the standard-library server does: first value wins.
        query = parse_qs(request.scope.get("query_string", b"").decode("latin-1"))
        corpus, session = query.get("corpus", [""])[0], query.get("session", [""])[0]
        try:
            view = await run_in_threadpool(record_view, catalog, corpus, session)
        except ValueError as error:
            return json_response(400, {"error": str(error)})
        return json_response(200, view)

    @app.post("/api/verify", summary="Check explanation text and JSON claims against the record",
              openapi_extra=_body(VerifyRequest))
    async def verify(request: Request) -> Response:
        return await answer(request, VerifyRequest, lambda data: verify_view(catalog, data))

    @app.post("/api/explain", summary="The verified guided explanation for a recorded decision",
              openapi_extra=_body(ExplainRequest))
    async def explain(request: Request) -> Response:
        return await answer(request, ExplainRequest, lambda data: explain_view(catalog, data, explainer))

    @app.post("/api/risk-comparator", summary="The separate prototype risk blend for a held-out session",
              openapi_extra=_body(RiskComparatorRequest))
    async def risk_comparator(request: Request) -> Response:
        return await answer(request, RiskComparatorRequest, lambda data: risk_view(catalog, data))

    records = sum(len(rows) for rows in catalog.records.values())
    logger.info("service ready: environment=%s records=%d basic_users=%d api_keys=%d docs=%s cors=%s "
                "proxy_headers=%s", settings.environment, records, settings.credentials.user_count,
                settings.credentials.api_key_count, "on" if development else "off",
                "on" if settings.cors_origins else "off", "trusted" if settings.trust_proxy_headers else "ignored")
    if settings.credentials.empty:
        logger.warning("no credentials are configured; every route except /health answers 401")
    for corpus in sorted(catalog.errors):
        logger.warning("recorded corpus %s is unavailable", corpus)
    return app

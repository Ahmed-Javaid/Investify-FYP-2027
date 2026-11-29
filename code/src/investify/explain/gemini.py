"""Optional Gemini explainer: Google's hosted model behind the same claim checker.

Off by default. When the operator sets ``INVESTIFY_EXPLAINER=gemini`` and
``GEMINI_API_KEY`` (and optionally ``INVESTIFY_GEMINI_MODEL``), ``/api/explain``
sends one recorded decision's prompt, exactly the messages of
``local_llm.build_messages`` (the evidence context and the checked reference
text and payload, all derived numbers), to Google's Gemini API. The reply goes
through ``verify_generated`` like a local model's; a reply that fails, or no
reply, gives the checked guided explanation instead. Nothing else is sent: no
profile answers, credentials, prices, volumes, headlines or posts.

The endpoint host is fixed, the key travels only in the ``x-goog-api-key``
header and never appears in errors, logs or responses, redirects are refused,
and verified generations are cached per prompt so repeated clicks do not spend
the project's quota. Standard library only. Mock provider responses belong only
in labelled tests, never in evaluation results.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from investify.decision_record import DecisionRecord
from investify.explain.local_llm import (MAX_RESPONSE_BYTES, Completion, ExplainerResult, InvalidGeneration,
                                         LocalExplainer, ProviderUnavailable, _NoRedirects, build_messages)

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
# Google's stable, lowest-cost Flash-Lite model on 29 November 2026; its
# thinking level is minimal by default, so no thinking configuration is sent.
DEFAULT_MODEL = "gemini-3.5-flash-lite"
PROVIDERS = ("none", "gemini")
DATA_NOTICE = ("This explanation is written by Google's Gemini API from the recorded decision's derived numbers "
               "only. On Google's free tier, Google may use prompts and replies to improve its products, and human "
               "reviewers may read them.")
_MODEL = re.compile(r"gemini-[a-z0-9][a-z0-9.-]{0,62}")
_ENUM = re.compile(r"[A-Z][A-Z_]{0,39}")
_FINISH = {"STOP": "stop", "MAX_TOKENS": "length"}


@dataclass(frozen=True)
class GeminiConfig:
    model: str | None = None
    api_key: str | None = field(default=None, repr=False, compare=False)
    timeout_seconds: float = 20
    max_attempts: int = 2
    max_tokens: int = 4096

    provider = "gemini"
    base_url = API_ROOT
    data_notice = DATA_NOTICE

    def __post_init__(self):
        if self.model is not None and (not isinstance(self.model, str) or not _MODEL.fullmatch(self.model)):
            raise ValueError("The Gemini model must be an exact model code such as " + DEFAULT_MODEL)
        if self.model is not None and self.api_key is None:
            raise ValueError("A Gemini model needs GEMINI_API_KEY")
        if self.api_key is not None and (not isinstance(self.api_key, str) or not 10 <= len(self.api_key) <= 256
                                         or not self.api_key.isascii()
                                         or any(c.isspace() or ord(c) < 32 for c in self.api_key)):
            raise ValueError("The Gemini API key format is invalid")
        if (type(self.timeout_seconds) not in {int, float} or
                not math.isfinite(self.timeout_seconds) or not 0 < self.timeout_seconds <= 60):
            raise ValueError("timeout must be finite and in (0, 60] seconds")
        if type(self.max_attempts) is not int or not 1 <= self.max_attempts <= 2:
            raise ValueError("the explainer permits one or two attempts")
        if type(self.max_tokens) is not int or not 256 <= self.max_tokens <= 8192:
            raise ValueError("max_tokens must be an integer in [256, 8192]")


def _error_status(error: HTTPError) -> str:
    """Google's error status enum (for example RESOURCE_EXHAUSTED), never its message."""
    try:
        status = json.loads(error.read(64 * 1024)).get("error", {}).get("status")
    except (OSError, ValueError, AttributeError, TypeError):
        return ""
    return f" ({status})" if isinstance(status, str) and _ENUM.fullmatch(status) else ""


class GeminiClient:
    """Translate the pilot's chat-completion body into one generateContent call."""

    def __init__(self, config: GeminiConfig, *, opener=None):
        if config.model is None or not config.api_key:
            raise ValueError("The Gemini client needs a model and an API key")
        self.config = config
        # Direct connection: no proxy from the environment, no redirect elsewhere.
        self.opener = opener or build_opener(ProxyHandler({}), _NoRedirects())

    @staticmethod
    def request_body(body: dict) -> dict:
        messages = body["messages"]
        system = [m["content"] for m in messages if m["role"] == "system"]
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in messages if m["role"] != "system"]
        generation = {"temperature": body.get("temperature", 0), "maxOutputTokens": body["max_tokens"],
                      "responseMimeType": "application/json",
                      "responseJsonSchema": body["response_format"]["json_schema"]["schema"]}
        if type(body.get("seed")) is int:
            generation["seed"] = body["seed"]
        request = {"contents": contents, "generationConfig": generation}
        if system:
            request["systemInstruction"] = {"parts": [{"text": "\n\n".join(system)}]}
        return request

    def complete(self, body: dict) -> Completion:
        request = Request(f"{API_ROOT}/models/{self.config.model}:generateContent", method="POST",
                          data=json.dumps(self.request_body(body), allow_nan=False).encode("utf-8"),
                          headers={"Content-Type": "application/json", "x-goog-api-key": self.config.api_key})
        try:
            with self.opener.open(request, timeout=self.config.timeout_seconds) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            raise ProviderUnavailable(f"Gemini returned HTTP {error.code}{_error_status(error)}") from None
        except (URLError, TimeoutError, OSError):
            raise ProviderUnavailable("Gemini is unreachable or timed out") from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise InvalidGeneration("Provider response exceeded the size limit")
        try:
            data = json.loads(raw)
            blocked = (data.get("promptFeedback") or {}).get("blockReason")
            if blocked:
                raise InvalidGeneration("Gemini blocked the prompt" + (
                    f" ({blocked})" if isinstance(blocked, str) and _ENUM.fullmatch(blocked) else ""))
            candidate = data["candidates"][0]
            parts = (candidate.get("content") or {}).get("parts") or []
            # Thought summaries arrive only on request and are never part of the answer.
            text = "".join(part["text"] for part in parts if isinstance(part, dict) and not part.get("thought")
                           and isinstance(part.get("text"), str))
            finish = candidate.get("finishReason")
            finish_reason = None if finish is None else _FINISH.get(finish, str(finish).lower()[:40])
            if not text and finish_reason in (None, "stop"):
                raise InvalidGeneration("Gemini returned no text")
            metadata = data.get("usageMetadata")
            usage = None
            if isinstance(metadata, dict):
                usage = {name: metadata[key] for key, name in (("promptTokenCount", "prompt_tokens"),
                                                               ("candidatesTokenCount", "completion_tokens"),
                                                               ("thoughtsTokenCount", "thinking_tokens"),
                                                               ("totalTokenCount", "total_tokens"))
                         if type(metadata.get(key)) is int and metadata[key] >= 0}
            served = data.get("modelVersion")
            return Completion(text, served if isinstance(served, str) else None, usage, finish_reason)
        except (KeyError, IndexError, TypeError, ValueError, UnicodeError, AttributeError) as error:
            if isinstance(error, InvalidGeneration):
                raise
            raise InvalidGeneration("Provider returned an invalid completion envelope") from None


class GeminiExplainer(LocalExplainer):
    """The pilot's attempt loop, checks and fallback, with Gemini as the client."""

    CACHE_SIZE = 256

    def __init__(self, config: GeminiConfig, *, client=None):
        super().__init__(config, client=client or GeminiClient(config))
        self._cache: OrderedDict[str, ExplainerResult] = OrderedDict()
        self._lock = threading.Lock()

    def explain(self, record: DecisionRecord, *, corpus: str) -> ExplainerResult:
        key = hashlib.sha256(json.dumps([self.config.model, build_messages(record, corpus)],
                                        sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        result = super().explain(record, corpus=corpus)
        if result.status == "generated_verified":
            with self._lock:
                self._cache[key] = result
                while len(self._cache) > self.CACHE_SIZE:
                    self._cache.popitem(last=False)
        return result


def explainer_from_environ(environ: Mapping[str, str] | None = None) -> LocalExplainer:
    """The explainer the operator chose; the unconfigured pilot unless Gemini is switched on."""
    env = os.environ if environ is None else environ
    provider = env.get("INVESTIFY_EXPLAINER", "").strip().lower() or "none"
    if provider not in PROVIDERS:
        raise ValueError("INVESTIFY_EXPLAINER must be none or gemini")
    if provider == "none":
        return LocalExplainer()
    key = env.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError("INVESTIFY_EXPLAINER=gemini needs GEMINI_API_KEY")
    model = env.get("INVESTIFY_GEMINI_MODEL", "").strip() or DEFAULT_MODEL
    return GeminiExplainer(GeminiConfig(model=model, api_key=key))

"""The optional Gemini explainer, tested with LABELLED MOCK provider replies only.

No test reaches Google. A fake opener records each request and answers with a
prepared reply; these replies are test fixtures, never evaluation results.
The checks: Gemini is off unless the operator switches it on; the request goes
only to Google's fixed endpoint, with the key in a header; only the record's
prompt is sent; a reply is shown only when it passes the claim checker, and
otherwise the checked guided explanation is; errors never carry the key; and
verified generations are cached. Standard library only.
"""
import io
import json
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investify.demo_server import CORPORA, DemoCatalog, explain_view, explainer_status  # noqa: E402
from investify.explain.gemini import (API_ROOT, DEFAULT_MODEL, GeminiClient, GeminiConfig,  # noqa: E402
                                      GeminiExplainer, explainer_from_environ)
from investify.explain.local_llm import LocalExplainer, build_messages, response_schema  # noqa: E402
from investify.explain.template import render_guided  # noqa: E402

KEY = "mock-key-for-tests-0123456789"
CATALOG = DemoCatalog()
CORPUS_KEY, SESSION = "temperature_frozen", "2023-12-21"
RECORD = CATALOG.get(CORPUS_KEY, SESSION)
CORPUS = CORPORA[CORPUS_KEY][0]


class _Reply:
    def __init__(self, data: bytes):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self, limit=-1):
        return self.data if limit < 0 else self.data[:limit]


class MockOpener:
    """LABELLED MOCK of Google's endpoint: records requests, answers in order."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return _Reply(json.dumps(reply).encode("utf-8"))

    def bodies(self):
        return [json.loads(request.data) for request in self.requests]


def mock_reply(text, finish="STOP", thought=None):
    parts = ([{"text": thought, "thought": True}] if thought else []) + [{"text": text}]
    return {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 700, "thoughtsTokenCount": 0,
                              "totalTokenCount": 1600},
            "modelVersion": DEFAULT_MODEL}


def guided_json(replace=None):
    guide = render_guided(RECORD)
    text = guide.text if replace is None else guide.text.replace(*replace)
    return json.dumps({"text": text, "payload": guide.payload})


def mock_explainer(*replies):
    opener = MockOpener(*replies)
    config = GeminiConfig(model=DEFAULT_MODEL, api_key=KEY)
    return GeminiExplainer(config, client=GeminiClient(config, opener=opener)), opener


def http_error(code, status):
    body = json.dumps({"error": {"code": code, "message": "quota for " + KEY, "status": status}}).encode()
    return HTTPError(API_ROOT, code, "error", {}, io.BytesIO(body))


class GeminiSwitchTests(unittest.TestCase):
    def test_gemini_is_off_unless_the_operator_switches_it_on(self):
        default = explainer_from_environ({})
        self.assertIs(type(default), LocalExplainer)
        self.assertIsNone(default.config.model)
        self.assertIs(type(explainer_from_environ({"INVESTIFY_EXPLAINER": "none", "GEMINI_API_KEY": KEY})),
                      LocalExplainer)
        with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY"):
            explainer_from_environ({"INVESTIFY_EXPLAINER": "gemini"})
        with self.assertRaisesRegex(ValueError, "none or gemini"):
            explainer_from_environ({"INVESTIFY_EXPLAINER": "openai", "GEMINI_API_KEY": KEY})
        chosen = explainer_from_environ({"INVESTIFY_EXPLAINER": "Gemini", "GEMINI_API_KEY": KEY})
        self.assertIsInstance(chosen, GeminiExplainer)
        self.assertEqual(chosen.config.model, DEFAULT_MODEL)
        other = explainer_from_environ({"INVESTIFY_EXPLAINER": "gemini", "GEMINI_API_KEY": KEY,
                                        "INVESTIFY_GEMINI_MODEL": "gemini-3.6-flash"})
        self.assertEqual(other.config.model, "gemini-3.6-flash")

    def test_odd_model_codes_and_keys_are_refused_and_the_key_is_never_shown(self):
        for model in ("gemini-x/../y", "gemini-3.5?key=1", "gpt-4", "", "gemini-3.5-flash-lite:streamGenerate"):
            with self.subTest(model=model), self.assertRaises(ValueError):
                GeminiConfig(model=model, api_key=KEY)
        for key in ("short", "has space in it 0123", "bad\nline-0123456789"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                GeminiConfig(model=DEFAULT_MODEL, api_key=key)
        with self.assertRaises(ValueError):
            GeminiConfig(model=DEFAULT_MODEL)
        config = GeminiConfig(model=DEFAULT_MODEL, api_key=KEY)
        self.assertNotIn(KEY, repr(config))
        status = explainer_status(GeminiExplainer(config, client=GeminiClient(config, opener=MockOpener())))
        self.assertNotIn(KEY, json.dumps(status))
        self.assertEqual((status["provider"], status["model"], status["base_url"]), ("gemini", DEFAULT_MODEL, API_ROOT))
        self.assertIn("free tier", status["data_notice"])
        self.assertNotIn("provider", explainer_status(LocalExplainer()))


class GeminiRequestTests(unittest.TestCase):
    def test_the_request_goes_only_to_google_with_the_key_in_a_header(self):
        explainer, opener = mock_explainer(mock_reply(guided_json()))
        explainer.explain(RECORD, corpus=CORPUS)
        request = opener.requests[0]
        self.assertEqual(request.full_url, f"{API_ROOT}/models/{DEFAULT_MODEL}:generateContent")
        self.assertEqual(request.get_method(), "POST")
        self.assertNotIn(KEY, request.full_url)
        self.assertEqual(request.get_header("X-goog-api-key"), KEY)
        self.assertNotIn(KEY, request.data.decode("utf-8"))

    def test_only_the_records_prompt_and_output_contract_are_sent(self):
        explainer, opener = mock_explainer(mock_reply(guided_json()))
        explainer.explain(RECORD, corpus=CORPUS)
        body = opener.bodies()[0]
        messages = build_messages(RECORD, CORPUS)
        self.assertEqual(set(body), {"systemInstruction", "contents", "generationConfig"})
        self.assertEqual(body["systemInstruction"], {"parts": [{"text": messages[0]["content"]}]})
        self.assertEqual(body["contents"], [{"role": "user", "parts": [{"text": messages[1]["content"]}]}])
        self.assertEqual(body["generationConfig"], {
            "temperature": 0, "maxOutputTokens": 4096, "responseMimeType": "application/json",
            "responseJsonSchema": response_schema(RECORD), "seed": RECORD.seed})


class GeminiReplyTests(unittest.TestCase):
    def test_a_reply_that_passes_the_checker_is_shown(self):
        explainer, opener = mock_explainer(mock_reply(guided_json(), thought="private reasoning"))
        result = explainer.explain(RECORD, corpus=CORPUS)
        self.assertEqual(result.status, "generated_verified")
        self.assertFalse(result.used_template)
        attempt = result.attempts[0]
        self.assertEqual(attempt.served_model, DEFAULT_MODEL)
        self.assertNotIn("private reasoning", attempt.raw_output)
        self.assertEqual(attempt.usage, {"prompt_tokens": 900, "completion_tokens": 700, "thinking_tokens": 0,
                                         "total_tokens": 1600})
        view = explain_view(CATALOG, {"corpus": CORPUS_KEY, "session": SESSION}, explainer)
        self.assertEqual((view["status"], view["requested_model"]), ("generated_verified", DEFAULT_MODEL))
        self.assertEqual(len(opener.requests), 1, "the verified generation is cached")

    def test_a_reply_with_a_wrong_number_is_rejected_and_the_checked_template_shown(self):
        wrong = guided_json(replace=("Calibrated confidence in this decision: 33.34%.",
                                     "Calibrated confidence in this decision: 1.00%."))
        self.assertNotEqual(wrong, guided_json())
        explainer, opener = mock_explainer(mock_reply(wrong), mock_reply(wrong))
        result = explainer.explain(RECORD, corpus=CORPUS)
        self.assertEqual(result.status, "template_verification_failed")
        self.assertTrue(result.used_template)
        self.assertEqual(result.emitted.text, render_guided(RECORD).text)
        self.assertEqual(len(opener.requests), 2)
        retry = opener.bodies()[1]["contents"]
        self.assertEqual([turn["role"] for turn in retry], ["user", "user"])
        self.assertIn("The previous attempt failed", retry[1]["parts"][0]["text"])
        opener.replies.append(mock_reply(guided_json()))
        self.assertEqual(explainer.explain(RECORD, corpus=CORPUS).status, "generated_verified")
        self.assertEqual(len(opener.requests), 3, "a rejected generation is not cached")

    def test_quota_and_network_errors_fall_back_without_the_key(self):
        for error, expected in ((http_error(429, "RESOURCE_EXHAUSTED"), "Gemini returned HTTP 429 (RESOURCE_EXHAUSTED)"),
                                (http_error(400, "INVALID_ARGUMENT"), "Gemini returned HTTP 400 (INVALID_ARGUMENT)"),
                                (URLError("down"), "Gemini is unreachable or timed out")):
            with self.subTest(expected=expected):
                explainer, opener = mock_explainer(error)
                result = explainer.explain(RECORD, corpus=CORPUS)
                self.assertEqual((result.status, result.reason), ("template_unavailable", expected))
                self.assertTrue(result.used_template)
                self.assertEqual(len(opener.requests), 1, "an unavailable provider is not asked again")
                view = explain_view(CATALOG, {"corpus": CORPUS_KEY, "session": SESSION},
                                    mock_explainer(error)[0])
                self.assertNotIn(KEY, json.dumps(view))

    def test_blocked_truncated_and_empty_replies_fall_back(self):
        cases = (({"promptFeedback": {"blockReason": "SAFETY"}}, "Gemini blocked the prompt (SAFETY)"),
                 (mock_reply(guided_json()[:200], finish="MAX_TOKENS"), "Provider did not complete the generation"),
                 ({"candidates": []}, "Provider returned an invalid completion envelope"),
                 (mock_reply(""), "Gemini returned no text"))
        for reply, reason in cases:
            with self.subTest(reason=reason):
                explainer, _opener = mock_explainer(reply, reply)
                result = explainer.explain(RECORD, corpus=CORPUS)
                self.assertEqual((result.status, result.reason), ("template_generation_failed", reason))
                self.assertEqual(result.emitted.text, render_guided(RECORD).text)


if __name__ == "__main__":
    unittest.main()

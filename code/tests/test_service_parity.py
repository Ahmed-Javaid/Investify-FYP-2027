"""The FastAPI service answers with the standard-library demo's exact bytes.

Each view route is compared with the existing view function's own output, and
every route is also compared with a live standard-library server over the same
catalog, so the page and the recorded-evidence checks work unchanged behind the
service. Skips cleanly when FastAPI and httpx2 are not installed.
"""
import copy
import http.client
import json
import secrets
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

try:
    from starlette.testclient import TestClient
except (ModuleNotFoundError, RuntimeError):  # the standard-library CI job has no FastAPI
    TestClient = None

from investify.demo_server import (  # noqa: E402
    CORPORA,
    DemoCatalog,
    explain_view,
    make_server,
    record_view,
    risk_view,
    verify_view,
)
from investify.explain.local_llm import LocalExplainer  # noqa: E402

API_KEY = secrets.token_urlsafe(32)
CAPACITY = {"horizon": "5+ years", "buffer": "6+ months", "stability": "Salaried and stable",
            "dependants": "0", "age": "18-30"}


def encoded(value):
    return json.dumps(value, allow_nan=False).encode("utf-8")


def corruptions(corpus, session, template):
    """The labelled cases of scripts/verify_mideval_demo.py, plus payload variants."""
    text, payload = template["text"], template["payload"]
    first = payload["contributions"][0]
    flipped = "opposes" if first["direction"] == "supports" else "supports"
    wrong_payload = copy.deepcopy(payload)
    wrong_payload["confidence"] -= 0.05
    cases = {
        "clean": (text, payload),
        "wrong_displayed_probability": (text.replace(f"{payload['confidence'] * 100:.2f}%", "1.00%", 1), payload),
        "wrong_displayed_direction": (text.replace(f") {first['direction']} the", f") {flipped} the", 1), payload),
        "wrong_displayed_feature_value": (
            text.replace(f"{first['name']} (value {first['value']:.4f})",
                         f"{first['name']} (value {first['value'] + 10:.4f})", 1), payload),
        "wrong_displayed_decision": (
            text.replace(f"horizon): {payload['decision']}.",
                         f"horizon): {'Sell' if payload['decision'] == 'Buy' else 'Buy'}.", 1), payload),
        "missing_notice": (text.replace(payload["non_advice_notice"], ""), payload),
        "unsupported_sentence": (text + "\nThe stock will definitely double.", payload),
        "wrong_payload_probability": (text, wrong_payload),
        "text_only": (text, None),
        "malformed_payload": (text, ["not", "an", "object"]),
    }
    bodies = {name: {"corpus": corpus, "session": session, "text": body_text, "payload": body_payload,
                     "strict_prose": True} for name, (body_text, body_payload) in cases.items()}
    bodies["lenient_prose"] = {"corpus": corpus, "session": session,
                               "text": text + "\nThe stock will definitely double.", "strict_prose": False}
    return bodies


@unittest.skipIf(TestClient is None, "FastAPI and httpx2 are not installed (requirements-service.txt)")
class ServiceParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from investify.service.app import create_app
        from investify.service.credentials import CredentialStore, hash_api_key
        from investify.service.settings import ServiceSettings

        cls.catalog = DemoCatalog()
        settings = ServiceSettings(
            environment="development", rate_limit_per_minute=6000, rate_limit_burst=1000,
            credentials=CredentialStore.from_environment({"INVESTIFY_API_KEYS": "parity:" + hash_api_key(API_KEY)}))
        cls.client = TestClient(create_app(settings, catalog=cls.catalog))
        cls.server = make_server(0, catalog=cls.catalog)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def service(self, method, path, body=None, *, raw=None, content_type="application/json"):
        data = raw if raw is not None else (encoded(body) if body is not None else None)
        headers = {"X-API-Key": API_KEY}
        if data is not None:
            headers["Content-Type"] = content_type
        response = self.client.request(method, path, content=data, headers=headers)
        return response.status_code, response.content, response.headers.get("content-type")

    def stdlib(self, method, path, body=None, *, raw=None, content_type="application/json"):
        data = raw if raw is not None else (encoded(body) if body is not None else None)
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        connection.request(method, path, data, {"Content-Type": content_type} if data is not None else {})
        response = connection.getresponse()
        result = response.status, response.read(), response.getheader("Content-Type")
        connection.close()
        return result

    def sessions(self, corpus):
        return self.catalog.summary()["corpora"][corpus]["sessions"]

    def sample(self):
        for corpus in CORPORA:
            sessions = self.sessions(corpus)
            for session in dict.fromkeys([sessions[0], sessions[len(sessions) // 2], sessions[-1]]):
                yield corpus, session

    def test_the_recorded_catalog_is_complete(self):
        # Four corpora of 186 sessions: the Mid-1 temperature records (frozen,
        # refit) and the archived September records (Alpaca, FNSPID).
        self.assertEqual(set(self.catalog.records), set(CORPORA))
        self.assertEqual(sum(len(rows) for rows in self.catalog.records.values()), 744)
        self.assertEqual(self.catalog.errors, {})

    def test_served_temperature_records_are_exact_copies_of_the_run(self):
        from investify.served_records import SERVED_SOURCES, encode, served_copy

        for served, source in SERVED_SOURCES.items():
            with self.subTest(served=served):
                original = json.loads((ROOT / "artifacts" / source).read_text(encoding="utf-8"))
                committed = (ROOT / "artifacts" / served).read_text(encoding="utf-8")
                self.assertEqual(committed.replace("\r\n", "\n"), encode(served_copy(original)))
                kept = json.loads(committed)["decision_records"]
                for before, after in zip(original["decision_records"], kept, strict=True):
                    for key in ("session_date", "decision", "probabilities", "feature_vector", "shap_values",
                                "base_value", "raw_model_output", "top_k"):
                        self.assertEqual(before[key], after[key], (served, before["session_date"], key))

    def test_the_policy_never_shows_a_direction_on_these_records(self):
        for corpus, session in self.sample():
            with self.subTest(corpus=corpus, session=session):
                policy = record_view(self.catalog, corpus, session)["policy"]
                self.assertEqual(policy["eligible"], corpus.startswith("temperature_"))
                self.assertEqual((policy["required_boldest"], policy["required_most_cautious"]), (0.5, 0.8))
                self.assertIn(policy["action_every_profile"], {"Observe", "Hold"})

    def test_page_script_health_and_metadata_routes_match_byte_for_byte(self):
        for path in ("/", "/static/demo_state.js", "/health", "/api/catalog", "/api/profile-contract",
                     "/api/explainer-status", "/no-such-page", "/../../PROJECT_STATUS.md"):
            with self.subTest(path=path):
                self.assertEqual(self.service("GET", path), self.stdlib("GET", path))

    def test_record_view_for_every_recorded_session(self):
        for corpus in CORPORA:
            for session in self.sessions(corpus):
                status, body, kind = self.service("GET", f"/api/record?corpus={corpus}&session={session}")
                self.assertEqual((status, kind), (200, "application/json; charset=utf-8"))
                self.assertEqual(body, encoded(record_view(self.catalog, corpus, session)), (corpus, session))

    def test_record_errors_and_query_parsing_match_the_standard_library(self):
        session = self.sessions("alpaca")[-1]
        for path in ("/api/record?corpus=alpaca&session=1900-01-01", "/api/record?corpus=unknown&session=2023-01-01",
                     "/api/record", f"/api/record?corpus=&corpus=alpaca&session={session}",
                     f"/api/record?session={session}&session=1900-01-01&corpus=alpaca",
                     f"/api/record?corpus=alpaca&session={session}&extra=1"):
            with self.subTest(path=path):
                self.assertEqual(self.service("GET", path), self.stdlib("GET", path))

    def test_verify_view_for_clean_and_corrupted_explanations(self):
        for corpus, session in self.sample():
            template = record_view(self.catalog, corpus, session)["template"]
            for case, body in corruptions(corpus, session, template).items():
                with self.subTest(corpus=corpus, session=session, case=case):
                    expected = encoded(verify_view(self.catalog, copy.deepcopy(body)))
                    self.assertEqual(self.service("POST", "/api/verify", body)[:2], (200, expected))
                    if case == "clean":
                        self.assertFalse(json.loads(expected)["replaced_by_template"])

    def test_explain_view_for_every_recorded_session(self):
        explainer = LocalExplainer()
        for corpus in CORPORA:
            for session in self.sessions(corpus):
                body = {"corpus": corpus, "session": session}
                expected = encoded(explain_view(self.catalog, dict(body), explainer))
                self.assertEqual(self.service("POST", "/api/explain", body)[:2], (200, expected), (corpus, session))

    def test_risk_view_for_held_out_sessions_and_its_refusals(self):
        for corpus in CORPORA:
            heldout = self.catalog.comparators[corpus].manifest["heldout_sessions"]
            for session in (heldout[0], heldout[-1]):
                for tolerance in ([0, 0, 0], [1, 2, 0], [2, 2, 2]):
                    body = {"corpus": corpus, "session": session, "capacity": CAPACITY, "tolerance": tolerance}
                    with self.subTest(corpus=corpus, session=session, tolerance=tolerance):
                        expected = encoded(risk_view(self.catalog, copy.deepcopy(body)))
                        self.assertEqual(self.service("POST", "/api/risk-comparator", body)[:2], (200, expected))
            for body in ({"corpus": corpus, "session": self.sessions(corpus)[0], "capacity": CAPACITY,
                          "tolerance": [2, 2, 2]},
                         {"corpus": corpus, "session": heldout[-1], "capacity": {}, "tolerance": []},
                         {"corpus": corpus, "session": heldout[-1], "capacity": {**CAPACITY, "age": "17"},
                          "tolerance": [0, 1, 2]},
                         {"corpus": corpus, "session": heldout[-1], "capacity": CAPACITY, "tolerance": [0, 1, 3]}):
                with self.subTest(corpus=corpus, refused=body["session"]):
                    status, response, kind = self.service("POST", "/api/risk-comparator", body)
                    self.assertEqual(status, 400)
                    self.assertEqual((status, response, kind), self.stdlib("POST", "/api/risk-comparator", body))

    def test_rejected_bodies_match_the_standard_library_where_both_decide(self):
        session = self.sessions("alpaca")[-1]
        cases = [
            ("/api/verify", {"raw": b'{"text": "x"}', "content_type": "text/plain"}),
            ("/api/verify", {"raw": b'{"text": "x"}', "content_type": "application/jsonx"}),
            ("/api/verify", {"raw": b'{"text": "x"}', "content_type": "Application/JSON"}),
            ("/api/risk-comparator", {"raw": b"{}", "content_type": "application/x-www-form-urlencoded"}),
            ("/api/verify", {"raw": b"{not json"}),
            ("/api/verify", {"raw": b'{"corpus": "alpaca", "session": "x", "text": NaN}'}),
            ("/api/verify", {"raw": b'{"text": "x", "payload": Infinity}'}),
            ("/api/verify", {"raw": b"\xff\xfe\x00"}),
            ("/api/verify", {"raw": b""}),
            ("/api/verify", {"body": {"corpus": "alpaca", "session": "1900-01-01", "text": "x"}}),
            ("/api/verify", {"body": {"corpus": "nope", "session": session, "text": "x"}}),
            ("/api/explain", {"body": {"corpus": "alpaca", "session": "1900-01-01"}}),
            ("/api/explain", {"body": {"corpus": "fnspid", "session": "not-a-date"}}),
            ("/api/risk-comparator", {"body": {"corpus": "nope", "session": session, "capacity": CAPACITY,
                                               "tolerance": [0, 0, 0]}}),
            ("/api/no-such-route", {"body": {}}),
        ]
        for path, request in cases:
            with self.subTest(path=path, request=str(request)[:60]):
                body = request.get("body")
                options = {key: value for key, value in request.items() if key != "body"}
                self.assertEqual(self.service("POST", path, body, **options),
                                 self.stdlib("POST", path, body, **options))

    def test_malformed_fields_are_refused_by_both_servers(self):
        session = self.sessions("alpaca")[-1]
        for path, body in (
            ("/api/verify", {"corpus": "alpaca", "session": session}),
            ("/api/verify", {"corpus": "alpaca", "session": session, "text": "x", "strict_prose": "yes"}),
            ("/api/verify", {"corpus": 1, "session": session, "text": "x"}),
            ("/api/verify", ["not", "an", "object"]),
            ("/api/explain", {"corpus": "alpaca"}),
            ("/api/risk-comparator", {"corpus": "alpaca", "session": session, "capacity": CAPACITY,
                                      "tolerance": [0, 0, 0], "defaults": True}),
            ("/api/risk-comparator", {"corpus": "alpaca", "session": session, "capacity": CAPACITY,
                                      "tolerance": [True, 0, 0]}),
            ("/api/risk-comparator", None),
        ):
            with self.subTest(path=path, body=str(body)[:60]):
                status, response, _ = self.service("POST", path, body if body is not None else {})
                self.assertEqual(status, 400)
                self.assertEqual(self.stdlib("POST", path, body if body is not None else {})[0], 400)
                self.assertIsInstance(json.loads(response)["error"], str)


class ServedArtifactExposureTests(unittest.TestCase):
    """The recorded artifacts the service reads hold no headline, post or tweet text."""

    STRING_FIELDS = {
        ".decision_records[].created_utc", ".decision_records[].data_hashes.corpus",
        ".decision_records[].data_hashes.corpus_manifest_sha256", ".decision_records[].data_hashes.git_commit",
        ".decision_records[].decision", ".decision_records[].model_version",
        ".decision_records[].non_advice_notice", ".decision_records[].risk_tier",
        ".decision_records[].session_date", ".decision_records[].ticker", ".decision_records[].top_k[].direction",
        ".decision_records[].top_k[].name", ".provenance.corpus", ".provenance.data_hashes.corpus",
        ".provenance.data_hashes.corpus_manifest_sha256", ".provenance.data_hashes.git_commit",
        ".provenance.feature_cols[]", ".provenance.model_version", ".provenance.run_completed_utc",
        ".provenance.ticker", ".provenance.xgboost_config.objective", ".provenance.xgboost_config.tree_method",
    }

    def walk(self, value, path, strings, keys):
        if isinstance(value, dict):
            for key, item in value.items():
                keys.add(key)
                self.walk(item, f"{path}.{key}", strings, keys)
        elif isinstance(value, list):
            for item in value:
                self.walk(item, path + "[]", strings, keys)
        elif isinstance(value, str):
            strings.setdefault(path, set()).add(value)

    def test_only_identifiers_dates_hashes_and_the_notice_are_text(self):
        for _, filename in CORPORA.values():
            with self.subTest(filename=filename):
                data = json.loads((ROOT / "artifacts" / filename).read_text(encoding="utf-8"))
                strings, keys = {}, set()
                self.walk(data, "", strings, keys)
                self.assertLessEqual(set(strings), self.STRING_FIELDS)
                for path, values in strings.items():
                    limit = 110 if path.endswith("non_advice_notice") else 64
                    self.assertTrue(all(len(value) <= limit for value in values), path)
                self.assertTrue(all(isinstance(key, str) and len(key) <= 40 and " " not in key for key in keys))


if __name__ == "__main__":
    unittest.main()

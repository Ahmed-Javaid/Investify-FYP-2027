"""Development-laptop preview of three FYP-2 non-functional requirement (NFR) bounds.

This is NOT the target environment. Iteration 3 (FYP-2 mid) measures the NFRs in the
deployed environment; this preview only shows where the current code stands on the
development laptop, against the proposal's bounds:

    decision path            under 800 ms at the 95th percentile (p95)
    CPU TreeSHAP             under 50 ms per decision
    explanation + checking   under 5 seconds

What is measured:

1. Research-service latency for GET /health, GET /api/record and POST /api/verify on a
   real uvicorn server (python -m investify.service in the service environment) bound to
   127.0.0.1, in production mode. The test credentials are created here with
   investify.service.credentials (a random API key and a random Basic-auth password, held
   only in this process's memory; the server receives only their salted hashes) and are
   never written anywhere. Each route gets warm-up requests and then sequential timed
   requests over one keep-alive connection with http.client. A request's time runs from
   sending it to reading the whole body, so it includes the client on the same laptop.
   The rate limits are raised to their configured maximum so the measurement is not
   throttled; every timed answer must be 200.
2. The time to build and verify one template explanation, in this process: emit(record)
   (render the numeric template, verify it, refuse to emit if it fails) for every recorded
   decision of both corpora, and the guided explanation that /api/explain serves without a
   model (LocalExplainer().explain: render the guided template and verify it).
3. TreeSHAP time per decision on the saved XGBoost booster embedded in the Mid-1
   frozen-classifier scientific trace, one decision row at a time: the engine's path
   (investify.engine.build_shap_explainer and compute_shap_values, shap's TreeExplainer)
   and XGBoost's own TreeSHAP (pred_contribs). Run in the scientific environment.
4. The machine: CPU model, physical and logical cores, RAM and operating system.

    py -3.11 tools/measure_nfr_preview.py
"""
import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

REPOSITORY = Path(__file__).resolve().parents[1]
CODE = REPOSITORY / "code"
SERVICE_PYTHON = Path(r"E:\AI-Tools\Temp\investify-service-venv-20261115\Scripts\python.exe")
SCIENCE_PYTHON = Path(r"E:\AI-Tools\Temp\investify-science-py311-20261012\Scripts\python.exe")
TRACE = CODE / "artifacts/scientific_runs/alpaca_revision_conservative_20261012_run01/recovery01/engine_frozen_alpaca"
TARGETS = {"decision_path_p95_ms": 800.0, "cpu_treeshap_ms": 50.0, "explanation_with_verification_s": 5.0}
LABEL = ("Development-laptop preview, not the target environment. Iteration 3 (FYP-2 mid) measures these NFRs "
         "in the deployed environment.")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def git(*args) -> str:
    return subprocess.check_output(["git", "-C", str(REPOSITORY), *args], text=True).rstrip()  # keeps " M" status columns


def summary(seconds: list[float], unit: str = "ms") -> dict:
    """Percentiles by linear interpolation between closest ranks (numpy's default method)."""
    scale = 1000.0 if unit == "ms" else 1.0
    values = sorted(value * scale for value in seconds)

    def percentile(q):
        position = (len(values) - 1) * q
        low = int(position)
        high = min(low + 1, len(values) - 1)
        return values[low] + (values[high] - values[low]) * (position - low)

    return {"unit": unit, "n": len(values), "p50": round(percentile(0.50), 4), "p95": round(percentile(0.95), 4),
            "p99": round(percentile(0.99), 4), "mean": round(sum(values) / len(values), 4),
            "min": round(values[0], 4), "max": round(values[-1], 4)}


def cpu_load_percent() -> int | None:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                              "(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage "
                              "-Average).Average"], capture_output=True, text=True, timeout=60).stdout.strip()
        return int(float(out)) if out else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def package_versions(python: Path, names: list[str]) -> dict:
    script = ("import json, sys, importlib.metadata as m\n"
              f"names = {names!r}\n"
              "out = {}\n"
              "for name in names:\n"
              "    try:\n"
              "        out[name] = m.version(name)\n"
              "    except m.PackageNotFoundError:\n"
              "        out[name] = None\n"
              "print(json.dumps({'executable': sys.executable, 'python': sys.version.split()[0], 'packages': out}))\n")
    return json.loads(subprocess.check_output([str(python), "-I", "-c", script], text=True))


# --------------------------------------------------------------------------- 1. service latency

def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Client:
    """Sequential requests over one keep-alive connection, reconnecting if the server closes it."""

    def __init__(self, port: int):
        self.port, self.connection, self.reconnects = port, None, 0

    def request(self, method: str, path: str, body: bytes | None, headers: dict) -> tuple[int, bytes, float]:
        for attempt in (1, 2):
            if self.connection is None:
                self.connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
            started = time.perf_counter()
            try:
                self.connection.request(method, path, body, headers)
                response = self.connection.getresponse()
                data = response.read()
            except (ConnectionError, http.client.HTTPException, OSError):
                self.connection.close()
                self.connection = None
                self.reconnects += 1
                if attempt == 2:
                    raise
                continue
            elapsed = time.perf_counter() - started
            if response.getheader("connection", "").lower() == "close":
                self.connection.close()
                self.connection = None
            return response.status, data, elapsed
        raise RuntimeError("unreachable")

    def close(self):
        if self.connection is not None:
            self.connection.close()


def start_service(python: Path, port: int, api_key_hash: str, password_hash: str, log_path: Path):
    env = {key: value for key, value in os.environ.items() if not key.startswith("INVESTIFY_")}
    env.update(INVESTIFY_ENV="production", INVESTIFY_API_KEYS=f"nfr-preview:{api_key_hash}",
               INVESTIFY_BASIC_AUTH_USERS=f"nfr-preview:{password_hash}",
               INVESTIFY_RATE_LIMIT_PER_MINUTE="6000", INVESTIFY_RATE_LIMIT_BURST="1000",
               PYTHONPATH=str(CODE / "src"), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    command = [str(python), "-m", "investify.service", "--host", "127.0.0.1", "--port", str(port)]
    log = open(log_path, "w", encoding="utf-8")
    started = time.perf_counter()
    process = subprocess.Popen(command, cwd=CODE, env=env, stdout=log, stderr=subprocess.STDOUT)
    deadline = started + 180
    while time.perf_counter() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"The service exited with code {process.returncode}; see {log_path}")
        try:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            connection.request("GET", "/health")
            response = connection.getresponse()
            response.read()
            connection.close()
            if response.status == 200:
                return process, log, command, time.perf_counter() - started
        except OSError:
            pass
        time.sleep(0.25)
    process.terminate()
    raise RuntimeError("The service did not answer /health within 180 seconds")


def timed_route(client: Client, requests: list[tuple[str, str, bytes | None, dict]], count: int, warmup: int,
                check) -> dict:
    statuses, failures, samples, sizes = {}, [], [], []
    for index in range(warmup + count):
        method, path, body, headers = requests[index % len(requests)]
        status, data, elapsed = client.request(method, path, body, headers)
        if index < warmup:
            continue
        statuses[str(status)] = statuses.get(str(status), 0) + 1
        problem = None if status == 200 else f"HTTP {status}"
        if problem is None:
            problem = check(json.loads(data))
        if problem:
            failures.append({"request": index - warmup, "path": path.split("?")[0], "problem": problem})
        samples.append(elapsed)
        sizes.append(len(data))
    return {"timed_requests": count, "warmup_requests": warmup, "distinct_requests": min(len(requests), count),
            "latency": summary(samples), "status_counts": statuses, "failed_checks": len(failures),
            "failures": failures[:10], "response_bytes_mean": round(sum(sizes) / len(sizes), 1)}


def measure_service(args, catalog, render) -> dict:
    import base64

    from investify.service.credentials import hash_api_key, hash_password

    api_key = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(18)
    port = free_port()
    log_path = Path(args.work_dir) / "service.log"
    process, log, command, startup = start_service(Path(args.service_python), port, hash_api_key(api_key),
                                                   hash_password(password), log_path)
    key = {"X-API-Key": api_key}
    sessions = []
    for pair in zip(*(sorted(catalog.records[corpus]) for corpus in ("alpaca", "fnspid"))):
        sessions.extend(zip(("alpaca", "fnspid"), pair))
    try:
        client = Client(port)
        results = {}
        load_before = cpu_load_percent()
        results["/health"] = timed_route(
            client, [("GET", "/health", None, {})], args.requests, args.warmup,
            lambda body: None if body.get("ready") is True else "not ready")
        results["/api/record"] = timed_route(
            client, [("GET", f"/api/record?corpus={corpus}&session={session}", None, key)
                     for corpus, session in sessions], args.requests, args.warmup,
            lambda body: None if body.get("template", {}).get("text") else "no template text")
        bodies = []
        for corpus, session in sessions:
            template = render(catalog.get(corpus, session))
            bodies.append(("POST", "/api/verify", json.dumps(
                {"corpus": corpus, "session": session, "text": template.text, "payload": template.payload,
                 "strict_prose": True}, allow_nan=False).encode("utf-8"),
                dict(key, **{"Content-Type": "application/json"})))
        results["/api/verify"] = timed_route(
            client, bodies, args.requests, args.warmup,
            lambda body: (None if body.get("candidate", {}).get("passed") is True
                          and body.get("replaced_by_template") is False else "template candidate not accepted"))
        client.close()
        # Basic auth, as a browser signs in: the first request runs PBKDF2 (600,000 iterations);
        # the service then caches the success for five minutes, so later requests skip it.
        basic = {"Authorization": "Basic " + base64.b64encode(f"nfr-preview:{password}".encode()).decode("ascii")}
        corpus, session = sessions[0]
        path = f"/api/record?corpus={corpus}&session={session}"
        first = Client(port)
        status_first, _, first_seconds = first.request("GET", path, None, basic)
        cached = [first.request("GET", path, None, basic) for _ in range(args.warmup + 50)][args.warmup:]
        first.close()
        basic_result = {"first_request_ms_with_key_derivation": round(first_seconds * 1000, 4),
                        "first_request_status": status_first,
                        "cached_requests": summary([elapsed for _, _, elapsed in cached]),
                        "cached_status_counts": {str(s): sum(1 for c in cached if c[0] == s) for s in {c[0] for c in cached}}}
        load_after = cpu_load_percent()
    finally:
        process.terminate()
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()
    return {
        "method": ("real uvicorn server on 127.0.0.1 (python -m investify.service, production mode), "
                   "sequential requests over one keep-alive connection with http.client from the same laptop"),
        "server": {"command": subprocess.list2cmdline(command), "startup_seconds_until_health_200": round(startup, 3),
                   "settings": {"INVESTIFY_ENV": "production", "INVESTIFY_RATE_LIMIT_PER_MINUTE": "6000",
                                "INVESTIFY_RATE_LIMIT_BURST": "1000",
                                "credentials": ("one API key and one Basic-auth user created for this run with "
                                                "investify.service.credentials (hash_api_key, hash_password); "
                                                "the server receives only the salted hashes; nothing is stored")},
                   "log": str(log_path)},
        "authentication_for_timed_routes": "X-API-Key (salted HMAC-SHA256 check per request); /health needs none",
        "requests": {"/health": "GET /health",
                     "/api/record": "GET one recorded decision, alternating corpora over all 372 sessions",
                     "/api/verify": ("POST the session's own numeric template text and payload with strict_prose; "
                                     "every answer must accept it")},
        "cpu_load_percent": {"before": load_before, "after": load_after},
        "routes": results,
        "client_reconnects": client.reconnects,
        "basic_auth_sign_in": basic_result,
    }


# --------------------------------------------------------------------------- 2. template explanation

def measure_explanations(catalog) -> dict:
    from investify.demo_server import CORPORA
    from investify.explain.local_llm import LocalExplainer
    from investify.explain.pipeline import emit

    records = [(corpus, record) for corpus in ("alpaca", "fnspid") for record in catalog.records[corpus].values()]
    explainer = LocalExplainer()
    for corpus, record in records[:10]:  # warm-up
        emit(record)
        explainer.explain(record, corpus=CORPORA[corpus][0])
    template, guided, template_passed, guided_passed = [], [], 0, 0
    for corpus, record in records:
        started = time.perf_counter()
        emitted = emit(record)
        template.append(time.perf_counter() - started)
        template_passed += emitted.verification.passed and not emitted.replaced_by_template
        started = time.perf_counter()
        result = explainer.explain(record, corpus=CORPORA[corpus][0])
        guided.append(time.perf_counter() - started)
        guided_passed += result.emitted.verification.passed
    return {
        "records": len(records),
        "numeric_template": {"what": "investify.explain.pipeline.emit(record): render the template, verify it, "
                                     "refuse to emit a failing one",
                             "verified": template_passed, "per_explanation": summary(template)},
        "guided_explanation": {"what": ("LocalExplainer().explain(record) with no model configured, as /api/explain "
                                        "serves it: render the guided template and verify it"),
                               "verified": guided_passed, "per_explanation": summary(guided)},
    }


# --------------------------------------------------------------------------- 3. TreeSHAP (worker)

def treeshap_worker(passes: int) -> dict:
    import base64

    import numpy as np
    import pandas as pd
    import xgboost as xgb

    sys.path.insert(0, str(CODE / "src"))
    from investify.engine import build_shap_explainer, compute_shap_values

    trace = json.loads((TRACE / "scientific_trace.json").read_text(encoding="utf-8"))
    snapshot = trace["evaluation_model"]
    raw = base64.b64decode(snapshot["base64"], validate=True)
    if hashlib.sha256(raw).hexdigest() != snapshot["sha256"]:
        raise ValueError("The saved booster's bytes differ from its recorded hash")
    started = time.perf_counter()
    model = xgb.XGBClassifier(n_jobs=4)
    model.load_model(bytearray(raw))
    load_seconds = time.perf_counter() - started
    booster = model.get_booster()
    scaler = trace["evaluation_scaler"]
    columns = scaler["features"]
    records = json.loads((TRACE / "decision_records.json").read_text(encoding="utf-8"))["decision_records"]
    matrix = np.array([[np.nan if r["feature_vector"][c] is None else r["feature_vector"][c] for c in columns]
                       for r in records], dtype=float)
    scaled = (matrix - np.asarray(scaler["mean"], dtype=float)) / np.asarray(scaler["scale"], dtype=float)
    frame = pd.DataFrame(scaled, columns=columns)
    margins = booster.predict(xgb.DMatrix(frame), output_margin=True)
    replay = float(np.max(np.abs(margins - np.asarray(trace["evaluation"]["raw_margins_all_classes"]))))
    if replay > 1e-6:
        raise ValueError(f"The saved booster does not reproduce its recorded margins (max difference {replay})")

    started = time.perf_counter()
    explainer = build_shap_explainer(model)
    explainer_seconds = time.perf_counter() - started
    rows = [frame.iloc[[index]] for index in range(len(frame))]
    for row in rows[:10]:  # warm-up
        compute_shap_values(explainer, row, columns)
        booster.predict(xgb.DMatrix(row), pred_contribs=True, strict_shape=True)
    shap_times, native_times, predict_times = [], [], []
    shap_rows, native_rows = [None] * len(rows), [None] * len(rows)
    for _ in range(passes):
        for index, row in enumerate(rows):
            started = time.perf_counter()
            values = compute_shap_values(explainer, row, columns)
            shap_times.append(time.perf_counter() - started)
            shap_rows[index] = values[0]
            started = time.perf_counter()
            contributions = booster.predict(xgb.DMatrix(row), pred_contribs=True, strict_shape=True)
            native_times.append(time.perf_counter() - started)
            native_rows[index] = contributions[0]
            started = time.perf_counter()
            booster.predict(xgb.DMatrix(row), output_margin=True)
            predict_times.append(time.perf_counter() - started)
    shap_array = np.stack(shap_rows)                 # (rows, features, classes)
    native_array = np.stack(native_rows)             # (rows, classes, features + bias)
    agreement = float(np.max(np.abs(shap_array - np.transpose(native_array[:, :, :-1], (0, 2, 1)))))
    additivity = float(np.max(np.abs(native_array.sum(axis=2) - margins)))
    started = time.perf_counter()
    compute_shap_values(explainer, frame, columns)
    batch_seconds = time.perf_counter() - started
    config = json.loads(booster.save_config())
    return {
        "model": {"source": str(TRACE.relative_to(REPOSITORY) / "scientific_trace.json") + " (evaluation_model)",
                  "format": snapshot.get("format"), "bytes": len(raw), "sha256": snapshot["sha256"],
                  "boosted_rounds": booster.num_boosted_rounds(), "trees": len(booster.get_dump()),
                  "classes": int(config["learner"]["learner_model_param"]["num_class"]), "features": columns,
                  "decision_rows": len(rows), "load_seconds": round(load_seconds, 4),
                  "replay_max_margin_difference": replay},
        "threads": {"xgboost_n_jobs": 4, "shap": "TreeExplainer default"},
        "passes_over_all_rows": passes,
        "engine_shap_path": {"what": ("investify.engine.build_shap_explainer(model) once, then "
                                      "compute_shap_values(explainer, one_row, columns) per decision"),
                             "explainer_construction_seconds": round(explainer_seconds, 4),
                             "per_decision": summary(shap_times),
                             "all_rows_in_one_call_ms_per_row": round(batch_seconds * 1000 / len(rows), 4)},
        "xgboost_pred_contribs": {"what": "Booster.predict(DMatrix(one_row), pred_contribs=True) per decision",
                                  "per_decision": summary(native_times)},
        "model_prediction": {"what": "Booster.predict(DMatrix(one_row), output_margin=True) per decision",
                             "per_decision": summary(predict_times)},
        "checks": {"max_difference_shap_vs_xgboost_contributions": agreement,
                   "max_additivity_error_contributions_plus_bias_vs_margin": additivity},
        "packages": {name: __import__(module).__version__ for name, module in
                     (("numpy", "numpy"), ("pandas", "pandas"), ("xgboost", "xgboost"), ("shap", "shap"))},
        "python": sys.version.split()[0],
    }


def measure_treeshap(args) -> dict:
    command = [str(args.science_python), str(Path(__file__).resolve()), "--treeshap-worker",
               "--passes", str(args.treeshap_passes)]
    output = subprocess.run(command, cwd=CODE, capture_output=True, text=True, timeout=1800)
    if output.returncode != 0:
        return {"measured": False, "error": output.stderr.strip().splitlines()[-1:] or ["no output"]}
    return dict(json.loads(output.stdout.strip().splitlines()[-1]), measured=True)


# --------------------------------------------------------------------------- main

def compare(service: dict, explanations: dict, treeshap: dict) -> list[dict]:
    record_p95 = service["routes"]["/api/record"]["latency"]["p95"]
    verify_p95 = service["routes"]["/api/verify"]["latency"]["p95"]
    rows = [{
        "nfr": "decision path under 800 ms p95",
        "target": TARGETS["decision_path_p95_ms"], "unit": "ms",
        "measured": record_p95, "measured_what": "GET /api/record p95 over HTTP (API key)",
        "meets_on_this_laptop": record_p95 < TARGETS["decision_path_p95_ms"],
        "note": ("The current service serves recorded decisions, so this route reads a recorded decision and renders "
                 "its template; it runs no model or TreeSHAP at request time."),
    }]
    if treeshap.get("measured"):
        composed = (record_p95 + treeshap["model_prediction"]["per_decision"]["p95"]
                    + treeshap["engine_shap_path"]["per_decision"]["p95"] + verify_p95)
        rows.append({
            "nfr": "decision path under 800 ms p95 (composed estimate for a live decision)",
            "target": TARGETS["decision_path_p95_ms"], "unit": "ms", "measured": round(composed, 4),
            "measured_what": ("sum of p95 values: GET /api/record + one-row model prediction + one-row engine "
                              "TreeSHAP + POST /api/verify; a sum of p95 values is an upper estimate, not a "
                              "measured end-to-end request"),
            "meets_on_this_laptop": composed < TARGETS["decision_path_p95_ms"],
            "note": ("Feature building from live data is not included; the live decision path is measured in "
                     "Iteration 3."),
        })
        shap_p95 = treeshap["engine_shap_path"]["per_decision"]["p95"]
        rows.append({
            "nfr": "CPU TreeSHAP under 50 ms", "target": TARGETS["cpu_treeshap_ms"], "unit": "ms",
            "measured": shap_p95, "measured_what": "engine TreeSHAP path, one decision row, p95",
            "meets_on_this_laptop": shap_p95 < TARGETS["cpu_treeshap_ms"],
            "also": {"xgboost_pred_contribs_p95_ms": treeshap["xgboost_pred_contribs"]["per_decision"]["p95"],
                     "worst_single_decision_ms": treeshap["engine_shap_path"]["per_decision"]["max"]},
        })
    else:
        rows.append({"nfr": "CPU TreeSHAP under 50 ms", "target": TARGETS["cpu_treeshap_ms"], "unit": "ms",
                     "measured": None, "meets_on_this_laptop": None,
                     "note": f"Not measured: {treeshap.get('error')}"})
    worst = max(explanations["numeric_template"]["per_explanation"]["max"],
                explanations["guided_explanation"]["per_explanation"]["max"]) / 1000.0
    rows.append({
        "nfr": "explanation including verification under 5 seconds",
        "target": TARGETS["explanation_with_verification_s"], "unit": "s", "measured": round(worst, 6),
        "measured_what": ("slowest single template or guided explanation built and verified in-process, over "
                          f"{explanations['records']} recorded decisions each"),
        "meets_on_this_laptop": worst < TARGETS["explanation_with_verification_s"],
        "also": {"post_api_verify_p95_ms": verify_p95},
        "note": ("Template path only. The bound is for the prompted Phi-3-mini explainer, whose generation time "
                 "Iteration 3 measures with the explainer in the deployed environment."),
    })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", help="default evidence/nfr_preview_<today>.json (relative to the repository)")
    parser.add_argument("--requests", type=int, default=300, help="timed requests per route")
    parser.add_argument("--warmup", type=int, default=20, help="untimed requests per route before timing")
    parser.add_argument("--treeshap-passes", "--passes", dest="treeshap_passes", type=int, default=3,
                        help="timed passes over every saved decision row")
    parser.add_argument("--service-python", default=str(SERVICE_PYTHON))
    parser.add_argument("--science-python", default=str(SCIENCE_PYTHON))
    parser.add_argument("--work-dir", default=r"E:\AI-Tools\Temp\investify-nfr-preview",
                        help="where the server log goes")
    parser.add_argument("--treeshap-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.treeshap_worker:
        print(json.dumps(treeshap_worker(args.treeshap_passes)))
        return 0

    output = REPOSITORY / (args.output or f"evidence/nfr_preview_{datetime.now().strftime('%Y%m%d')}.json")
    if output.exists():
        raise SystemExit(f"{output} exists: receipts are never overwritten")
    Path(args.work_dir).mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(CODE / "src"))
    sys.path.insert(0, str(REPOSITORY / "tools"))
    from investify.demo_server import DemoCatalog
    from investify.explain.template import render
    from reproduce_iteration2 import machine

    started = now()
    catalog = DemoCatalog()
    if set(catalog.records) != {"alpaca", "fnspid"}:
        raise SystemExit(f"Recorded decisions unavailable: {catalog.errors}")
    service = measure_service(args, catalog, render)
    explanations = measure_explanations(catalog)
    treeshap = measure_treeshap(args)
    receipt = {
        "schema": "investify-nfr-preview-v1",
        "label": LABEL,
        "created_utc": now(), "started_utc": started,
        "targets_from_the_proposal": {"decision_path": "under 800 ms p95", "cpu_treeshap": "under 50 ms",
                                      "explanation_including_verification": "under 5 seconds",
                                      "source": "docs/REQUIREMENTS.md (original NFR bounds)"},
        "comparison_with_targets": compare(service, explanations, treeshap),
        "machine": machine(),
        "code": {"commit": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
                 "tracked_changes_in_code": git("status", "--porcelain", "--untracked-files=no", "--",
                                                "code").splitlines(),
                 "tool_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
        "environments": {
            "measuring_process": {"python": sys.version.split()[0], "executable": sys.executable},
            "service": package_versions(Path(args.service_python), ["fastapi", "starlette", "uvicorn", "pydantic",
                                                                    "h11", "anyio"]),
            "science": package_versions(Path(args.science_python), ["numpy", "pandas", "xgboost", "shap",
                                                                    "scikit-learn"]),
        },
        "service_latency": service,
        "template_explanation": explanations,
        "treeshap": treeshap,
        "scope": ("Timings on the development laptop with the client on the same machine and other desktop "
                  "programs running. They show headroom against the bounds, not the deployed service's "
                  "performance, which Iteration 3 measures on the target VM."),
    }
    output.write_text(json.dumps(receipt, indent=1) + "\n", encoding="utf-8")
    for row in receipt["comparison_with_targets"]:
        print(f"{row['nfr']}: {row['measured']} {row['unit']} (target {row['target']}) "
              f"meets_on_this_laptop={row['meets_on_this_laptop']}")
    print("Receipt:", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

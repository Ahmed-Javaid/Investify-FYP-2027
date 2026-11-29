"""Reproduce the Iteration 2 results under new run identities and compare every number.

Stage "run" re-runs the three committed experiment scripts exactly as they were run for the
committed receipts, but under new run ids and new receipt names (default tag repro_20261129):

1. code/scripts/audit_panel_companies.py over the saved company snapshot and NVDA's
   12 October news pages (receipt evidence/company_audit_<tag>.json);
2. code/scripts/run_panel_experiment.py, Gate B on the seven-company panel, reading the
   existing FinBERT score cache so nothing is re-scored (run folder
   code/artifacts/scientific_runs/panel7_actualclose_divadj_<tag>_run01);
3. code/scripts/run_c3_ablation.py under C3 rule version 2, reading the same FinBERT cache
   and the existing Cardiff title-score cache (run folder c3_reddit3_<tag>_run01).

Steps 2 and 3 read the audit receipt that step 1 just wrote, and start together once the
audit matches the committed one. C3 needs a Gate B receipt only for its control verdicts; by
default it reads the committed Gate B receipt so both runs can start while code/src,
code/scripts and code/config are still clean (the runners refuse to start otherwise). The
compare stage then checks the reproduced Gate B controls separately and re-derives the C3
decision from them. --c3-after-gate-b runs C3 after Gate B on the reproduced receipt instead.

Stage "compare" walks every value in the committed receipts and run files (audit receipt;
Gate B receipt, gate_b.json and results.json; C3 receipt and c3_results.json), pairs it with
the reproduced value, and writes evidence/reproduction_iteration2_<date>.json. A value
matches when it is equal, or for floating-point values when the absolute difference is at
most 1e-9. Run identity (run ids, times, commit, receipt paths and their hashes) is listed
separately as expected to differ and is not counted as a result.

The runners refuse existing outputs, so nothing committed is reused or overwritten. Logs go
under E:/AI-Tools/Temp. This tool uses only the standard library; the experiment scripts run
in the scientific environment given by --science-python.

    py -3.11 tools/reproduce_iteration2.py run
    py -3.11 tools/reproduce_iteration2.py compare
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

REPOSITORY = Path(__file__).resolve().parents[1]
CODE = REPOSITORY / "code"
SCIENCE_PYTHON = Path(r"E:\AI-Tools\Temp\investify-science-py311-20261012\Scripts\python.exe")
SNAPSHOTS = Path(r"E:\Uni_Stuff\FYP\Investify\code\data\raw\snapshots")
COMPANY_SNAPSHOT = SNAPSHOTS / "companies_20261115T114237Z"
REFERENCE_NEWS = SNAPSHOTS / "alpaca_nvda_20261012T155013436Z"
REDDIT_SNAPSHOT = SNAPSHOTS / "reddit_arcticshift_20261115T120738Z"
FINBERT_CACHE = Path(r"E:\AI-Tools\Cache\finbert_scores\panel7_20261115_run01")
CARDIFF_CACHE = Path(r"E:\AI-Tools\Cache\cardiff_scores\c3_20261129_run01")
THREADS = "10"   # as recorded in both committed runs; it sets torch threads only (XGBoost n_jobs is in spike.yaml)

DOWNLOAD_RECEIPT = "evidence/company_download_20261115.json"
REDDIT_RECEIPT = "evidence/reddit_download_20261129.json"
C3_RULE = "code/config/protocols/c3_divergence_20261129_v2.yaml"
ORIGINAL = {
    "audit_receipt": "evidence/company_audit_20261115.json",
    "gate_b_receipt": "evidence/panel_gate_b_20261115_run01.json",
    "gate_b_run": "code/artifacts/scientific_runs/panel7_actualclose_divadj_20261115_run01",
    "c3_receipt": "evidence/c3_divergence_20261129_run01.json",
    "c3_run": "code/artifacts/scientific_runs/c3_reddit3_20261129_run01",
}
TOLERANCE = 1e-9
SCIENCE_PACKAGES = ("numpy", "pandas", "scikit-learn", "scipy", "xgboost", "pandas_market_calendars", "torch",
                    "transformers", "pyarrow", "PyYAML", "shap")


def outputs(tag: str) -> dict:
    gate_run_id, c3_run_id = f"panel7_actualclose_divadj_{tag}_run01", f"c3_reddit3_{tag}_run01"
    return {
        "audit_receipt": f"evidence/company_audit_{tag}.json",
        "gate_b_run_id": gate_run_id,
        "gate_b_receipt": f"evidence/panel_gate_b_{tag}_run01.json",
        "gate_b_run": f"code/artifacts/scientific_runs/{gate_run_id}",
        "c3_run_id": c3_run_id,
        "c3_receipt": f"evidence/c3_divergence_{tag}_run01.json",
        "c3_run": f"code/artifacts/scientific_runs/{c3_run_id}",
    }


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load(relative: str) -> dict:
    return json.loads((REPOSITORY / relative).read_text(encoding="utf-8"))


def git(*args) -> str:
    return subprocess.check_output(["git", "-C", str(REPOSITORY), *args], text=True).strip()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------- run stage

def input_checks() -> list[dict]:
    """Every input the committed runs recorded a hash for must still have that hash."""
    audit, gate, c3 = load(ORIGINAL["audit_receipt"]), load(ORIGINAL["gate_b_receipt"]), load(ORIGINAL["c3_receipt"])
    pairs = [
        ("company download receipt", REPOSITORY / DOWNLOAD_RECEIPT, audit["download_receipt"]["sha256"]),
        ("committed audit receipt (read by both committed runs)", REPOSITORY / ORIGINAL["audit_receipt"],
         gate["provenance"]["audit_receipt"]["sha256"]),
        ("committed audit receipt, as the C3 run recorded it", REPOSITORY / ORIGINAL["audit_receipt"],
         c3["provenance"]["audit_receipt"]["sha256"]),
        ("committed Gate B receipt (C3's control verdicts)", REPOSITORY / ORIGINAL["gate_b_receipt"],
         c3["provenance"]["gate_b_receipt"]["sha256"]),
        ("committed Gate B results.json", REPOSITORY / ORIGINAL["gate_b_run"] / "results.json", gate["results_sha256"]),
        ("committed Gate B gate_b.json", REPOSITORY / ORIGINAL["gate_b_run"] / "gate_b.json", gate["gate_b_sha256"]),
        ("committed C3 c3_results.json", REPOSITORY / ORIGINAL["c3_run"] / "c3_results.json", c3["results_sha256"]),
        ("Reddit download receipt", REPOSITORY / REDDIT_RECEIPT, c3["provenance"]["reddit_receipt"]["sha256"]),
        ("config/spike.yaml", CODE / "config" / "spike.yaml", gate["provenance"]["config_sha256"]),
        ("FinBERT score cache", FINBERT_CACHE / "finbert_scores.parquet", gate["provenance"]["scoring"]["cache_sha256"]),
        ("FinBERT score cache, as the C3 run recorded it", FINBERT_CACHE / "finbert_scores.parquet",
         c3["provenance"]["news_scoring"]["cache_sha256"]),
        ("Cardiff title-score cache", CARDIFF_CACHE / "cardiff_scores.parquet", c3["social"]["social_cache_sha256"]),
    ]
    checks = []
    for name, path, expected in pairs:
        actual = sha256(path) if path.exists() else None
        checks.append({"input": name, "path": str(path), "recorded_sha256": expected, "sha256_now": actual,
                       "matches": actual == expected})
    for name, folder in (("company snapshot", COMPANY_SNAPSHOT), ("NVDA reference news", REFERENCE_NEWS),
                         ("Reddit snapshot", REDDIT_SNAPSHOT)):
        checks.append({"input": name, "path": str(folder), "exists": folder.is_dir(), "matches": folder.is_dir()})
    return checks


def code_state() -> dict:
    tracked = git("status", "--porcelain", "--untracked-files=no", "--", "code/src", "code/scripts", "code/config")
    return {"commit": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "tracked_changes_in_code_src_scripts_config": tracked.splitlines()}


def audit_result_fields(receipt: dict) -> dict:
    return {key: receipt[key] for key in ("schema", "rule_file", "cutoff_rule", "snapshot", "download_receipt",
                                          "thresholds", "companies", "admitted", "excluded", "scope")}


def launch(command: list[str], log_path: Path) -> tuple[subprocess.Popen, object]:
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    log = open(log_path, "x", encoding="utf-8")
    log.write(f"# started {now()}\n# cwd {REPOSITORY}\n# {subprocess.list2cmdline(command)}\n")
    log.flush()
    process = subprocess.Popen(command, cwd=REPOSITORY, stdout=log, stderr=subprocess.STDOUT, env=env)
    return process, log


def cmd_run(args) -> int:
    names = outputs(args.tag)
    python = str(args.science_python)
    for key in ("audit_receipt", "gate_b_receipt", "gate_b_run", "c3_receipt", "c3_run"):
        if (REPOSITORY / names[key]).exists():
            raise SystemExit(f"{names[key]} already exists: choose a new --tag")
    state = code_state()
    if state["tracked_changes_in_code_src_scripts_config"]:
        raise SystemExit("code/src, code/scripts or code/config has tracked changes; the runners would refuse")
    checks = input_checks()
    failed = [check["input"] for check in checks if not check["matches"]]
    if failed:
        raise SystemExit(f"Inputs differ from what the committed runs recorded: {failed}")
    log_dir = Path(args.log_dir or rf"E:\AI-Tools\Temp\investify-reproduction-{args.tag}")
    log_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = log_dir / "run_manifest.json"
    if manifest_path.exists():
        raise SystemExit(f"{manifest_path} exists: choose a new --tag")
    gate_b_for_c3 = names["gate_b_receipt"] if args.c3_after_gate_b else ORIGINAL["gate_b_receipt"]
    commands = {
        "audit": [python, "code/scripts/audit_panel_companies.py", "--snapshot", str(COMPANY_SNAPSHOT),
                  "--reference-news", str(REFERENCE_NEWS), "--download-receipt", DOWNLOAD_RECEIPT,
                  "--output", names["audit_receipt"]],
        "gate_b": [python, "code/scripts/run_panel_experiment.py", "--audit-receipt", names["audit_receipt"],
                   "--run-id", names["gate_b_run_id"], "--receipt", names["gate_b_receipt"],
                   "--score-cache", str(FINBERT_CACHE), "--threads", THREADS],
        "c3": [python, "code/scripts/run_c3_ablation.py", "--rule-file", C3_RULE,
               "--audit-receipt", names["audit_receipt"], "--gate-b-receipt", gate_b_for_c3,
               "--reddit-snapshot", str(REDDIT_SNAPSHOT), "--reddit-receipt", REDDIT_RECEIPT,
               "--run-id", names["c3_run_id"], "--receipt", names["c3_receipt"],
               "--score-cache", str(FINBERT_CACHE), "--social-cache", str(CARDIFF_CACHE), "--threads", THREADS],
    }
    manifest = {"schema": "investify-reproduction-run-manifest-v1", "tag": args.tag, "outputs": names,
                "tool": {"path": "tools/reproduce_iteration2.py", "sha256_at_run": sha256(Path(__file__))},
                "code_state_at_start": state, "input_checks": checks, "log_dir": str(log_dir),
                "c3_gate_b_receipt": gate_b_for_c3,
                "c3_gate_b_receipt_reason": ("reproduced Gate B receipt (C3 started after Gate B)" if args.c3_after_gate_b
                                             else "committed Gate B receipt: C3 starts together with the reproduced "
                                                  "Gate B run, which has not written its receipt yet; the reproduced "
                                                  "controls are compared separately"),
                "steps": {}}

    def record(step, command, started, process_code, finished):
        manifest["steps"][step] = {"command": subprocess.list2cmdline(command), "argv": command,
                                   "log": str(log_dir / f"{step}.log"), "started_utc": started,
                                   "completed_utc": finished, "exit_code": process_code}
        manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")

    started = now()
    process, log = launch(commands["audit"], log_dir / "audit.log")
    code = process.wait()
    log.close()
    record("audit", commands["audit"], started, code, now())
    if code != 0:
        raise SystemExit(f"The audit failed (exit {code}); see {log_dir / 'audit.log'}")
    same = audit_result_fields(load(names["audit_receipt"])) == audit_result_fields(load(ORIGINAL["audit_receipt"]))
    manifest["audit_matches_before_downstream_runs"] = same
    if not same:
        manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
        raise SystemExit("The reproduced audit differs from the committed one; Gate B and C3 were not started. "
                         "Run the compare stage to see which values differ.")
    print(f"Audit reproduced identically: {names['audit_receipt']}", flush=True)

    order = [["gate_b"], ["c3"]] if args.c3_after_gate_b else [["gate_b", "c3"]]
    for group in order:
        running = {}
        for step in group:
            running[step] = (now(), *launch(commands[step], log_dir / f"{step}.log"))
            print(f"Started {step}: log {log_dir / (step + '.log')}", flush=True)
            time.sleep(2)
        for step, (step_started, process, log) in running.items():
            code = process.wait()
            log.close()
            record(step, commands[step], step_started, code, now())
            print(f"{step} finished with exit code {code}", flush=True)
        if any(manifest["steps"][step]["exit_code"] != 0 for step in group):
            raise SystemExit("A run failed; see the logs")
    manifest["code_state_at_end"] = code_state()
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print("Run manifest:", manifest_path)
    return 0


# --------------------------------------------------------------------------- compare stage

# Leaf paths that carry the run's own identity. They are recorded with both values but are
# expected to differ and are not counted as results. A path matches a key when it equals the
# key or continues it with "/" or "[".
IDENTITY = {
    "created_utc": "time this audit receipt was written",
    "run_directory": "the reproduction writes a new run folder",
    "results_sha256": "hash of a results file that embeds its own run id and times",
    "provenance/run_id": "new run id",
    "provenance/started_utc": "time of the run",
    "provenance/completed_utc": "time of the run",
    "provenance/code_commit": "commit checked out at run time; see code_changes_since_the_committed_runs",
    "provenance/untracked_paths_not_used_by_this_run": "untracked files in code/ at run time",
    "provenance/audit_receipt/path": "the reproduced runs read the reproduced audit receipt",
    "provenance/audit_receipt/sha256": "the reproduced runs read the reproduced audit receipt",
    "provenance/scoring/seeded_from_october_cache": ("the committed run created the FinBERT cache by copying the October "
                                                     "scores; the reproduction reads that finished cache"),
}
C3_READS_REPRODUCED_GATE_B = {
    "provenance/gate_b_receipt/path": "C3 read the reproduced Gate B receipt",
    "provenance/gate_b_receipt/sha256": "C3 read the reproduced Gate B receipt",
}


def flatten(value, path: str = "") -> dict:
    """Every leaf of a JSON value by path; an empty object or list is a leaf of its own."""
    if isinstance(value, dict) and value:
        out = {}
        for key, item in value.items():
            out.update(flatten(item, f"{path}/{key}" if path else str(key)))
        return out
    if isinstance(value, list) and value:
        out = {}
        for index, item in enumerate(value):
            out.update(flatten(item, f"{path}[{index}]"))
        return out
    return {path: value}


def identity_reason(path: str, identity: dict) -> str | None:
    for key, reason in identity.items():
        if path == key or path.startswith(key + "/") or path.startswith(key + "["):
            return reason
    return None


def match(original, reproduced) -> str:
    if type(original) is bool or type(reproduced) is bool:
        return "exact" if type(original) is type(reproduced) and original == reproduced else "differs"
    numeric = (int, float)
    if isinstance(original, numeric) and isinstance(reproduced, numeric):
        if original == reproduced:
            return "exact"
        if isinstance(original, float) and isinstance(reproduced, float) and math.isnan(original) and math.isnan(reproduced):
            return "exact"
        if math.isfinite(original) and math.isfinite(reproduced) and abs(original - reproduced) <= TOLERANCE:
            return "within_1e-9"
        return "differs"
    return "exact" if original == reproduced else "differs"


def compare_document(name: str, original_path: str, reproduced_path: str, identity: dict) -> dict:
    original_file, reproduced_file = REPOSITORY / original_path, REPOSITORY / reproduced_path
    document = {"document": name, "original": {"path": original_path}, "reproduction": {"path": reproduced_path}}
    if not reproduced_file.exists():
        document.update(status="reproduction missing", counts={"compared": 0, "exact": 0, "within_1e-9": 0,
                                                                "differs": 0}, values=[], identity_fields=[])
        return document
    document["original"]["sha256"] = sha256(original_file)
    document["reproduction"]["sha256"] = sha256(reproduced_file)
    document["byte_identical"] = document["original"]["sha256"] == document["reproduction"]["sha256"]
    before, after = flatten(load(original_path)), flatten(load(reproduced_path))
    rows, identity_rows = [], []
    counts = {"compared": 0, "exact": 0, "within_1e-9": 0, "differs": 0}
    for path in list(before) + [path for path in after if path not in before]:
        original = before.get(path, "<absent>")
        reproduced = after.get(path, "<absent>")
        reason = identity_reason(path, identity)
        if reason is not None:
            identity_rows.append({"path": path, "original": original, "reproduction": reproduced,
                                  "equal": original == reproduced, "why_it_may_differ": reason})
            continue
        verdict = match(original, reproduced) if path in before and path in after else "differs"
        counts["compared"] += 1
        counts[verdict] += 1
        rows.append([path, original, reproduced, verdict])
    document.update(status="compared", counts=counts, identity_fields=identity_rows, values=rows,
                    differing=[{"path": p, "original": o, "reproduction": r} for p, o, r, v in rows if v == "differs"])
    return document


def science_environment(python: Path) -> dict:
    script = ("import json, sys, importlib.metadata as m\n"
              f"names = {list(SCIENCE_PACKAGES)!r}\n"
              "versions = {}\n"
              "for name in names:\n"
              "    try:\n"
              "        versions[name] = m.version(name)\n"
              "    except m.PackageNotFoundError:\n"
              "        versions[name] = None\n"
              "print(json.dumps({'executable': sys.executable, 'python': sys.version.split()[0], 'packages': versions}))\n")
    try:
        return json.loads(subprocess.check_output([str(python), "-I", "-c", script], text=True))
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        return {"executable": str(python), "error": f"{type(error).__name__}: {error}"}


def machine() -> dict:
    """CPU, logical cores, RAM and OS of this computer (Windows details where available)."""
    info = {"platform": platform.platform(), "machine": platform.machine(), "logical_cores": os.cpu_count()}
    if sys.platform == "win32":
        import ctypes
        import winreg

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            info["ram_bytes"] = int(status.ullTotalPhys)
            info["ram_gib"] = round(status.ullTotalPhys / 2 ** 30, 1)
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            info["cpu"] = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            def value(name):
                try:
                    return winreg.QueryValueEx(key, name)[0]
                except OSError:
                    return None
            build = value("CurrentBuild")
            edition = value("EditionID")
            # ProductName still reads "Windows 10" on Windows 11; build 22000 and later is Windows 11.
            family = "Windows 11" if build and int(build) >= 22000 else "Windows 10" if build else "Windows"
            edition = {"Professional": "Pro", "Core": "Home"}.get(edition, edition)
            info["os"] = {"name": f"{family} {edition or ''}".strip(), "display_version": value("DisplayVersion"),
                          "build": f"10.0.{build}.{value('UBR')}" if build else None}
        try:
            cim = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                  "Get-CimInstance Win32_Processor | Select-Object NumberOfCores, "
                                  "NumberOfLogicalProcessors, MaxClockSpeed | ConvertTo-Json -Compress"],
                                 capture_output=True, text=True, timeout=60)
            cpu = json.loads(cim.stdout)
            cpu = cpu[0] if isinstance(cpu, list) else cpu
            info["physical_cores"] = cpu.get("NumberOfCores")
            info["max_clock_mhz"] = cpu.get("MaxClockSpeed")
        except (OSError, ValueError, subprocess.SubprocessError):
            info["physical_cores"] = None
    else:
        info["cpu"] = platform.processor()
    return info


def c3_decision(c3_receipt: dict, gate_receipt: dict) -> str:
    """The C3 outcome rule of code/scripts/run_c3_ablation.py, applied to other control verdicts."""
    controls = gate_receipt["controls"]
    controls_ok = (controls["canary_5_session"]["verdict"] == "LEAK" and controls["canary_5_session"]["ci_lo"] > 0
                   and all(controls[f"permuted_{h}_session"]["verdict"] == "PASS" for h in (1, 5)))
    if c3_receipt["social"]["test_row_coverage_by_horizon"]["5"] < 0.20:
        return "not_testable_on_this_data"
    return "adds_value" if c3_receipt["primary_test"]["ci_lo"] > 0 and controls_ok else "no_measurable_value"


def cross_checks(names: dict) -> list[dict]:
    checks = []
    try:
        gate_r, c3_r = load(names["gate_b_receipt"]), load(names["c3_receipt"])
        gate_o, c3_o = load(ORIGINAL["gate_b_receipt"]), load(ORIGINAL["c3_receipt"])
    except FileNotFoundError as error:
        return [{"check": "cross-checks", "passed": False, "detail": f"missing file: {error.filename}"}]
    decided = c3_decision(c3_r, gate_r)
    checks.append({"check": "C3 outcome re-derived with the reproduced Gate B controls (the C3 rule from "
                            "run_c3_ablation.py)", "original_outcome": c3_o["outcome"],
                   "outcome_with_reproduced_controls": decided, "passed": decided == c3_o["outcome"]})
    results = {(row["arm"], row["horizon_days"]): row for row in load(names["gate_b_run"] + "/results.json")["results"]}
    c3_results = load(names["c3_run"] + "/c3_results.json")["results"]
    for horizon in (1, 5):
        clean, n_arm = results[("A_CLEAN", horizon)], c3_results[f"N_{horizon}"]
        same = all(clean[key] == n_arm[key] for key in ("macro_f1", "per_fold_f1", "per_fold_baseline", "ci_lo", "ci_hi"))
        checks.append({"check": f"C3 arm N at {horizon} session(s) equals the reproduced Gate B clean arm "
                                f"(macro-F1, per-fold F1, per-fold chance, interval)",
                       "gate_b_clean_macro_f1": clean["macro_f1"], "c3_n_macro_f1": n_arm["macro_f1"], "passed": same})
    for label, path in (("FinBERT score cache", FINBERT_CACHE / "finbert_scores.parquet"),
                        ("Cardiff title-score cache", CARDIFF_CACHE / "cardiff_scores.parquet")):
        recorded = (gate_o["provenance"]["scoring"]["cache_sha256"] if label.startswith("FinBERT")
                    else c3_o["social"]["social_cache_sha256"])
        now_hash = sha256(path)
        checks.append({"check": f"{label} unchanged after the runs (nothing was re-scored or written)",
                       "path": str(path), "recorded_sha256": recorded, "sha256_after_runs": now_hash,
                       "passed": now_hash == recorded})
    return checks


def write_receipt(path: Path, receipt: dict) -> None:
    """Indented JSON with each compared value on one line: [path, original, reproduction, match]."""
    blocks = {}
    for index, document in enumerate(receipt["documents"]):
        marker = f"@@values-{index}@@"
        blocks[json.dumps(marker)] = ("[]" if not document["values"] else
                                      "[\n" + ",\n".join("    " + json.dumps(row) for row in document["values"]) + "\n   ]")
        document["values"] = marker
    text = json.dumps(receipt, indent=1)
    for marker, block in blocks.items():
        text = text.replace(marker, block, 1)
    json.loads(text)
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(text + "\n")


def cmd_compare(args) -> int:
    names = outputs(args.tag)
    log_dir = Path(args.log_dir or rf"E:\AI-Tools\Temp\investify-reproduction-{args.tag}")
    manifest_path = log_dir / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
    receipt_path = REPOSITORY / (args.receipt or f"evidence/reproduction_iteration2_{datetime.now().strftime('%Y%m%d')}.json")
    if receipt_path.exists() or receipt_path.parent != REPOSITORY / "evidence":
        raise SystemExit(f"Write a new receipt directly under evidence/ ({receipt_path} exists or is elsewhere)")
    c3_identity = dict(IDENTITY)
    if manifest and manifest.get("c3_gate_b_receipt") != ORIGINAL["gate_b_receipt"]:
        c3_identity.update(C3_READS_REPRODUCED_GATE_B)
    documents = [
        compare_document("company audit receipt", ORIGINAL["audit_receipt"], names["audit_receipt"], IDENTITY),
        compare_document("Gate B receipt", ORIGINAL["gate_b_receipt"], names["gate_b_receipt"], IDENTITY),
        compare_document("Gate B decision (gate_b.json)", ORIGINAL["gate_b_run"] + "/gate_b.json",
                         names["gate_b_run"] + "/gate_b.json", IDENTITY),
        compare_document("Gate B arm results (results.json)", ORIGINAL["gate_b_run"] + "/results.json",
                         names["gate_b_run"] + "/results.json", IDENTITY),
        compare_document("C3 receipt", ORIGINAL["c3_receipt"], names["c3_receipt"], c3_identity),
        compare_document("C3 arm results (c3_results.json)", ORIGINAL["c3_run"] + "/c3_results.json",
                         names["c3_run"] + "/c3_results.json", c3_identity),
    ]
    totals = {key: sum(document["counts"][key] for document in documents)
              for key in ("compared", "exact", "within_1e-9", "differs")}
    checks = cross_checks(names)
    commits = {"gate_b": load(ORIGINAL["gate_b_receipt"])["provenance"]["code_commit"],
               "c3": load(ORIGINAL["c3_receipt"])["provenance"]["code_commit"]}
    reproduced_commit = (manifest or {}).get("code_state_at_start", {}).get("commit") or git("rev-parse", "HEAD")
    changes = {run: git("diff", "--name-only", commit, reproduced_commit, "--", "code/src", "code/scripts",
                        "code/config").splitlines() for run, commit in commits.items()}
    receipt = {
        "schema": "investify-reproduction-iteration2-v1",
        "created_utc": now(),
        "question": ("Do the committed Iteration 2 experiments give the same numbers when re-run from the committed "
                     "code and the same saved inputs under new run identities?"),
        "answer": ("yes: every compared value matches" if totals["differs"] == 0 and all(c["passed"] for c in checks)
                   and all(d["status"] == "compared" for d in documents)
                   else "no: see the differing values and cross-checks"),
        "tag": args.tag, "outputs": names,
        "match_rule": {"exact": "equal values (and equal type for true/false)",
                       "within_1e-9": "floating-point values whose absolute difference is at most 1e-9",
                       "identity_fields": "run identity recorded with both values, expected to differ, not counted"},
        "totals": totals,
        "documents_byte_identical": {d["document"]: d.get("byte_identical") for d in documents},
        "cross_checks": checks,
        "c3_gate_b_receipt": (manifest or {}).get("c3_gate_b_receipt"),
        "c3_gate_b_receipt_reason": (manifest or {}).get("c3_gate_b_receipt_reason"),
        "commits": {"committed_runs": commits, "reproduction_runs": reproduced_commit,
                    "head_at_compare": git("rev-parse", "HEAD")},
        "code_changes_since_the_committed_runs": changes,
        "code_state_at_compare": code_state(),
        "tool": {"path": "tools/reproduce_iteration2.py", "sha256_at_compare": sha256(Path(__file__)),
                 "sha256_at_run": (manifest or {}).get("tool", {}).get("sha256_at_run")},
        "environment": {"science": science_environment(Path(args.science_python)),
                        "compare_python": sys.version.split()[0], "machine": machine()},
        "run_manifest": manifest,
        "scope": ("Re-execution of the committed code on the same saved inputs, in the same scientific environment, "
                  "on the development laptop. It shows the reported Iteration 2 numbers are reproducible from the "
                  "committed code and data; it is not new evidence of market performance."),
        "documents": documents,
    }
    write_receipt(receipt_path, receipt)
    print(f"Compared {totals['compared']} values: {totals['exact']} exact, {totals['within_1e-9']} within 1e-9, "
          f"{totals['differs']} differ")
    for document in documents:
        print(f"  {document['document']}: {document['counts']} byte_identical={document.get('byte_identical')}")
    for check in checks:
        print(f"  cross-check passed={check['passed']}: {check['check']}")
    print("Receipt:", receipt_path)
    return 0 if receipt["answer"].startswith("yes") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--tag", default="repro_20261129", help="names every new run id and receipt")
    common.add_argument("--log-dir", help="default E:/AI-Tools/Temp/investify-reproduction-<tag>")
    sub = parser.add_subparsers(dest="stage", required=True)
    run = sub.add_parser("run", parents=[common], help="re-run the audit, Gate B and C3 under new identities")
    run.add_argument("--science-python", type=Path, default=SCIENCE_PYTHON)
    run.add_argument("--c3-after-gate-b", action="store_true",
                     help="run C3 after Gate B, reading the reproduced Gate B receipt")
    run.set_defaults(handler=cmd_run)
    compare = sub.add_parser("compare", parents=[common], help="compare the reproduction with the committed results")
    compare.add_argument("--receipt", help="default evidence/reproduction_iteration2_<today>.json")
    compare.add_argument("--science-python", type=Path, default=SCIENCE_PYTHON,
                         help="recorded in the receipt's environment section")
    compare.set_defaults(handler=cmd_compare)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())

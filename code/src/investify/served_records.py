"""Served copies of recorded decisions: every number, identifier-only text.

The research service ships its recorded decision files inside the image. The
Mid-1 temperature records also carry run provenance (local file paths, package
versions, audit notes) that the service never reads and must not ship.
``served_copy`` keeps each record's numbers and the identifier fields the
exposure test allows, and drops the rest. The served files are committed next
to the archived ones; ``tests/test_service_parity.py`` rebuilds them from the
originals and compares, so a served copy cannot drift from its source.

Rebuild with ``python scripts/export_served_records.py``.
"""
from __future__ import annotations

import json
from pathlib import Path

TEMPERATURE_RUN = "scientific_runs/temperature_calibration_20261013_run01"
SERVED_SOURCES = {
    "decision_records_temperature_frozen.json": f"{TEMPERATURE_RUN}/frozen/decision_records.json",
    "decision_records_temperature_refit.json": f"{TEMPERATURE_RUN}/refit/decision_records.json",
}
RECORD_KEYS = ("ticker", "session_date", "horizon_days", "decision", "probabilities", "feature_vector",
               "shap_values", "base_value", "raw_model_output", "top_k", "risk_tier", "model_version",
               "data_hashes", "seed", "created_utc", "non_advice_notice")
PROVENANCE_KEYS = ("model_version", "data_hashes", "seed", "corpus", "ticker", "horizon_days",
                   "calibration_fold_id", "eval_fold_id", "n_calibration_rows", "n_eval_rows",
                   "feature_cols", "run_completed_utc", "temperature")
HASH_KEYS = ("corpus", "corpus_manifest_sha256", "git_commit")


def _hashes(value: dict) -> dict:
    return {key: value[key] for key in HASH_KEYS if key in value}


def served_copy(original: dict) -> dict:
    """The served form of one recorded decision file."""
    provenance = original["provenance"]
    served_provenance = {key: (_hashes(provenance[key]) if key == "data_hashes" else provenance[key])
                         for key in PROVENANCE_KEYS if key in provenance}
    records = []
    for record in original["decision_records"]:
        records.append({key: (_hashes(record[key]) if key == "data_hashes" else record[key])
                        for key in RECORD_KEYS if key in record})
    return {"provenance": served_provenance, "decision_records": records}


def encode(value: dict) -> str:
    return json.dumps(value, indent=2, allow_nan=False) + "\n"


def export(artifacts: Path) -> list[Path]:
    """Write every served copy from its original; returns the files written."""
    written = []
    for served, source in SERVED_SOURCES.items():
        original = json.loads((artifacts / source).read_text(encoding="utf-8"))
        target = artifacts / served
        target.write_text(encode(served_copy(original)), encoding="utf-8", newline="\n")
        written.append(target)
    return written

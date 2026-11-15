"""Run the Iteration 2 multi-company experiment: every harness arm at 1 and 5 sessions on the
audited panel, then Gate B exactly as code/config/protocols/gate_b_20261115_v1.yaml fixes it.

Inputs: the company-audit receipt (which companies were admitted and where their pages
are), the saved provider pages, and the local FinBERT checkpoint. Headlines are scored once
and cached by text hash; NVDA's October scores are reused. Results go to a new run folder
under code/artifacts/scientific_runs/ and a receipt directly under evidence/. Nothing
earlier is overwritten: both outputs must not exist yet.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investify.panel import gate_b  # noqa: E402
from investify.panel.calendar import CUTOFF_RULE, NYSEActualCloseCalendar  # noqa: E402
from investify.panel.data import bars_frame, news_frame, read_pages  # noqa: E402
from investify.panel.harness import PANEL_ARMS, build_panel_matrices, panel_row_mask, run_panel_arm  # noqa: E402
from investify.panel.protocols import load_committed  # noqa: E402
from investify.panel.splits import SPLIT_CONTRACT  # noqa: E402

CODE = Path(__file__).resolve().parents[1]
REPOSITORY = CODE.parent
FINBERT = Path("E:/AI-Tools/Cache/models/ProsusAI_finbert_0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031")
FINBERT_REVISION = "0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031"
OCTOBER_SCORES = Path("E:/AI-Tools/Cache/finbert_scores/alpaca_revision_conservative_20261012_run01/finbert_scores.parquet")
PACKAGES = ("numpy", "pandas", "scikit-learn", "scipy", "xgboost", "pandas_market_calendars", "torch", "transformers")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git(*args) -> str:
    return subprocess.check_output(["git", "-C", str(REPOSITORY), *args], text=True).strip()


def score_headlines(news: dict[str, pd.DataFrame], cache_dir: Path, threads: int) -> tuple[dict, dict]:
    """Attach FinBERT polarity to every headline, scoring only texts not already cached."""
    import torch
    from investify.features.sentiment import FinBERTScorer

    torch.set_num_threads(threads)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "finbert_scores.parquet"
    seeded = False
    if not cache_file.exists() and OCTOBER_SCORES.exists():
        shutil.copyfile(OCTOBER_SCORES, cache_file)     # the October cache stays untouched
        seeded = True
    scorer = FinBERTScorer(str(cache_dir), device="cpu", model_path=FINBERT)
    texts = pd.concat([frame[["headline"]] for frame in news.values()], ignore_index=True).drop_duplicates()
    scorer.score(texts, text_col="headline", batch_size=64)
    scored = {}
    for ticker, frame in news.items():
        merged = scorer.score(frame, text_col="headline")
        if merged["polarity"].isna().any():
            raise ValueError(f"{ticker}: headlines without a score")
        scored[ticker] = merged
    return scored, {"cache": str(cache_file), "cache_sha256": sha256_file(cache_file),
                    "seeded_from_october_cache": seeded, "model_path": str(FINBERT), "revision": FINBERT_REVISION,
                    "unique_headlines": int(len(texts)), "threads": threads}


def strip_arrays(result: dict) -> dict:
    keep = {key: value for key, value in result.items() if key != "folds"}
    keep["folds"] = [{key: value for key, value in fold.items() if not isinstance(value, np.ndarray)}
                     for fold in result["folds"]]
    return keep


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-receipt", type=Path, required=True)
    parser.add_argument("--run-id", required=True, help="e.g. panel7_actualclose_divadj_20261116_run01")
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--score-cache", type=Path, required=True, help="new folder under E:/AI-Tools/Cache/finbert_scores")
    parser.add_argument("--threads", type=int, default=10)
    args = parser.parse_args()

    run_dir = CODE / "artifacts" / "scientific_runs" / args.run_id
    receipt_path = args.receipt.resolve()
    if run_dir.exists() or receipt_path.exists() or receipt_path.parent != (REPOSITORY / "evidence").resolve():
        raise ValueError("Use a new run id and a new receipt directly under evidence/")
    dirty = git("status", "--porcelain", "--untracked-files=no", "--", "code/src", "code/scripts", "code/config")
    if dirty:
        raise ValueError(f"Commit the code and rules before a scientific run:\n{dirty}")
    untracked = git("status", "--porcelain", "--", "code/src", "code/scripts", "code/config").splitlines()
    gate_rule, gate_identity = load_committed(CODE / "config/protocols/gate_b_20261115_v1.yaml", REPOSITORY)
    _, audit_rule_identity = load_committed(CODE / "config/protocols/company_audit_20261115_v1.yaml", REPOSITORY)
    audit = json.loads(args.audit_receipt.read_text(encoding="utf-8"))
    if audit["rule_file"]["sha256"] != audit_rule_identity["sha256"]:
        raise ValueError("The audit receipt was produced under a different rule file")
    cfg = yaml.safe_load((CODE / "config/spike.yaml").read_text(encoding="utf-8"))
    started = datetime.now(timezone.utc).isoformat()

    snapshot = Path(audit["snapshot"])
    prices, news, inputs = {}, {}, {}
    for ticker in audit["admitted"]:
        company = audit["companies"][ticker]
        news_folder = Path(company["news_source"])
        symbols = ["FB", "META"] if ticker == "META" else [ticker]
        frame, counts = news_frame(read_pages(news_folder), ticker=ticker, symbols=symbols,
                                   start=company["window"]["start"], end="2023-12-31")
        if counts["kept_rows"] != company["news_counts"]["kept_rows"]:
            raise ValueError(f"{ticker}: news rows differ from the audit")
        bars = bars_frame(read_pages(snapshot / ticker / "prices" / "all"), ticker)
        prices[ticker] = bars[["ticker", "date", "open", "high", "low", "close", "volume"]].copy()
        news[ticker] = frame
        inputs[ticker] = {"news_pages": str(news_folder), "news_rows": int(len(frame)),
                          "price_pages": str(snapshot / ticker / "prices" / "all"), "price_rows": int(len(bars)),
                          "price_adjustment": "all (split and cash dividend)"}
        print(f"{ticker}: {len(frame)} headlines, {len(bars)} bars", flush=True)

    scored, scoring = score_headlines(news, args.score_cache.resolve(), args.threads)
    calendar = NYSEActualCloseCalendar()
    matrices = build_panel_matrices(prices, scored, cfg, calendar)
    from investify.engine import linear_baseline_predict

    results, clean, permuted = [], {}, {}
    canary_5 = None
    for horizon in cfg["labels"]["horizons_days"]:
        mask = panel_row_mask(matrices["A_CLEAN"], horizon, cfg)
        for name, arm in PANEL_ARMS.items():
            keep = name == "A_CLEAN"
            result = run_panel_arm(arm, matrices[arm.matrix], mask, horizon, cfg, keep_predictions=keep,
                                   linear_rule=linear_baseline_predict if keep else None)
            print(f"{name} h={horizon}: f1={result['macro_f1']:.4f} chance={result['chance']:.4f} "
                  f"lift={result['lift']:+.4f} [{result['ci_lo']:+.4f}, {result['ci_hi']:+.4f}] {result['verdict']}",
                  flush=True)
            if name == "A_CLEAN":
                clean[horizon] = result
            elif name == "PERMUTED_LABELS":
                permuted[horizon] = result
            elif name == "D_CENTRED" and horizon == 5:
                canary_5 = result
            results.append(strip_arrays(result))
    decision = gate_b.evaluate(clean, permuted, canary_5, cfg)

    run_dir.mkdir(parents=True)
    provenance = {
        "run_id": args.run_id, "started_utc": started, "completed_utc": datetime.now(timezone.utc).isoformat(),
        "code_commit": git("rev-parse", "HEAD"), "untracked_paths_not_used_by_this_run": untracked,
        "rule_files": {"gate_b": gate_identity, "company_audit": audit_rule_identity},
        "audit_receipt": {"path": str(args.audit_receipt), "sha256": sha256_file(args.audit_receipt)},
        "companies": audit["admitted"], "inputs": inputs, "scoring": scoring, "cutoff_rule": CUTOFF_RULE,
        "split_contract": SPLIT_CONTRACT, "config_sha256": sha256_file(CODE / "config/spike.yaml"),
        "packages": {name: importlib.metadata.version(name) for name in PACKAGES},
        "python": sys.version.split()[0],
        "rows": {str(h): int(panel_row_mask(matrices["A_CLEAN"], h, cfg).sum()) for h in cfg["labels"]["horizons_days"]},
        "scope": "Historical walk-forward study on 2018-2023 data; no market-performance or advice claim.",
    }
    (run_dir / "results.json").write_text(json.dumps({"provenance": provenance, "results": results}, indent=1) + "\n",
                                          encoding="utf-8")
    (run_dir / "gate_b.json").write_text(json.dumps(decision, indent=1, default=float) + "\n", encoding="utf-8")
    receipt = {"schema": "investify-panel-gate-b-v1", "run_directory": str(run_dir.relative_to(REPOSITORY)),
               "results_sha256": sha256_file(run_dir / "results.json"), "gate_b_sha256": sha256_file(run_dir / "gate_b.json"),
               "provenance": provenance, "gate_b_status": decision["status"], "conditions": decision["conditions"],
               "controls": decision["controls"],
               "headline": {k: decision["primary_5_session"][k] for k in ("xgboost_macro_f1", "linear_macro_f1",
                                                                          "random_macro_f1")}}
    receipt_path.write_text(json.dumps(receipt, indent=1, default=float) + "\n", encoding="utf-8")
    print("Gate B:", decision["status"], decision["conditions"])
    print("Receipt:", receipt_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

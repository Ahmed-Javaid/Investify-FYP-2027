"""Run contribution C3, the news against social-media divergence ablation, exactly as
code/config/protocols/c3_divergence_20261115_v1.yaml fixes it.

Inputs: the company-audit receipt, the Gate B run receipt (whose canary and permuted-label
controls the decision rule needs), and the Reddit title snapshot. The four arms N, NS, NSD
and NDT use identical rows, folds, per-company scaling, XGBoost settings and seed. Results
go to a new run folder and a receipt directly under evidence/; nothing is overwritten.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investify.harness.metrics import bootstrap_lift_ci  # noqa: E402
from investify.panel.calendar import NYSEActualCloseCalendar  # noqa: E402
from investify.panel.gate_b import calibration_by_fold  # noqa: E402
from investify.panel.harness import PANEL_ARMS, build_panel_matrices, feature_columns, panel_row_mask, run_panel_arm  # noqa: E402
from investify.panel.inputs import load_audited_inputs, score_headlines, sha256_file  # noqa: E402
from investify.panel.protocols import load_committed  # noqa: E402
from investify.panel.social import (CARDIFF_REVISION, SOCIAL_FEATURES, CardiffScorer, add_c3_features,  # noqa: E402
                                    match_companies, read_snapshot, social_session_features)

CODE = Path(__file__).resolve().parents[1]
REPOSITORY = CODE.parent
NOT_TESTABLE_BELOW = 0.20


def git(*args) -> str:
    return subprocess.check_output(["git", "-C", str(REPOSITORY), *args], text=True).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rule-file", type=Path, required=True, help="the committed C3 rule file to follow")
    parser.add_argument("--audit-receipt", type=Path, required=True)
    parser.add_argument("--gate-b-receipt", type=Path, required=True)
    parser.add_argument("--reddit-snapshot", type=Path, required=True)
    parser.add_argument("--reddit-receipt", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--score-cache", type=Path, required=True, help="the FinBERT cache the Gate B run used")
    parser.add_argument("--social-cache", type=Path, required=True, help="folder for the Cardiff title-score cache")
    parser.add_argument("--threads", type=int, default=10)
    args = parser.parse_args()

    run_dir = CODE / "artifacts" / "scientific_runs" / args.run_id
    receipt_path = args.receipt.resolve()
    if run_dir.exists() or receipt_path.exists() or receipt_path.parent != (REPOSITORY / "evidence").resolve():
        raise ValueError("Use a new run id and a new receipt directly under evidence/")
    if git("status", "--porcelain", "--untracked-files=no", "--", "code/src", "code/scripts", "code/config"):
        raise ValueError("Commit the code and rules before a scientific run")
    rule, c3_identity = load_committed(args.rule_file, REPOSITORY)
    if rule.get("protocol") != "c3_divergence":
        raise ValueError("Not a C3 rule file")
    _, gate_identity = load_committed(CODE / "config/protocols/gate_b_20261115_v1.yaml", REPOSITORY)
    audit_rule, _ = load_committed(CODE / "config/protocols/company_audit_20261115_v1.yaml", REPOSITORY)
    audit = json.loads(args.audit_receipt.read_text(encoding="utf-8"))
    gate = json.loads(args.gate_b_receipt.read_text(encoding="utf-8"))
    if gate["provenance"]["rule_files"]["gate_b"]["sha256"] != gate_identity["sha256"]:
        raise ValueError("The Gate B run used a different Gate B rule file")
    cfg = yaml.safe_load((CODE / "config/spike.yaml").read_text(encoding="utf-8"))
    started = datetime.now(timezone.utc).isoformat()

    prices, news, inputs = load_audited_inputs(audit, audit_rule)
    scored_news, news_scoring = score_headlines(news, args.score_cache.resolve(), args.threads)
    calendar = NYSEActualCloseCalendar()
    clean = build_panel_matrices(prices, scored_news, cfg, calendar, variants=("A_CLEAN",))["A_CLEAN"]

    snapshot_posts = read_snapshot(args.reddit_snapshot)
    allowed = {name.lower() for name in rule["social_data"]["subreddits"]}
    in_rule = snapshot_posts["subreddit"].str.lower().isin(allowed)
    posts = snapshot_posts.loc[in_rule].reset_index(drop=True)
    matched = match_companies(posts, audit["admitted"])
    print(f"posts {len(posts)} in the rule's subreddits ({int((~in_rule).sum())} others left out), "
          f"company mentions {len(matched)}", flush=True)
    scorer = CardiffScorer(args.social_cache.resolve(), threads=args.threads)
    matched["polarity"] = scorer.score(matched["title"]).to_numpy()
    if matched["polarity"].isna().any():
        raise ValueError("titles without a score")
    social = social_session_features(matched[["ticker", "event_ts", "polarity"]], calendar)
    matrix = add_c3_features(clean, social, cfg["as_of_join"]["max_lookback_days"])

    base = feature_columns(cfg)
    arms = {"N": base, "NS": base + SOCIAL_FEATURES, "NSD": base + SOCIAL_FEATURES + ["div_news_social"],
            "NDT": base + ["div_news_tech"]}
    results, coverage = {}, {}
    for horizon in cfg["labels"]["horizons_days"]:
        mask = panel_row_mask(matrix, horizon, cfg)
        rows = matrix.loc[mask]
        coverage[str(horizon)] = float(rows["social_polarity"].notna().mean())
        for name, columns in arms.items():
            result = run_panel_arm(PANEL_ARMS["A_CLEAN"], matrix, mask, horizon, cfg, columns=columns,
                                   keep_predictions=True)
            result["arm"], result["features"] = name, columns
            calibration = calibration_by_fold(result["folds"])
            result["calibrated_brier_mean"] = float(np.mean([row["calibrated_brier"] for row in calibration]))
            result["calibration"] = calibration
            result["folds"] = [{k: v for k, v in fold.items() if not isinstance(v, np.ndarray)} for fold in result["folds"]]
            results[f"{name}_{horizon}"] = result
            print(f"{name} h={horizon}: f1={result['macro_f1']:.4f} lift={result['lift']:+.4f} "
                  f"[{result['ci_lo']:+.4f}, {result['ci_hi']:+.4f}] brier={result['calibrated_brier_mean']:.4f}", flush=True)

    def compare(first, second, horizon):
        a, b = results[f"{first}_{horizon}"]["per_fold_f1"], results[f"{second}_{horizon}"]["per_fold_f1"]
        lo, hi = bootstrap_lift_ci(a, b, n_resamples=cfg["leakage_control"]["bootstrap_resamples"], seed=cfg["seed"])
        return {"comparison": f"{first} - {second}", "horizon_days": horizon,
                "mean_difference": float(np.mean(np.asarray(a) - np.asarray(b))), "ci_lo": lo, "ci_hi": hi}

    primary = compare("NSD", "N", 5)
    controls = gate["controls"]
    controls_ok = (controls["canary_5_session"]["verdict"] == "LEAK" and controls["canary_5_session"]["ci_lo"] > 0
                   and all(controls[f"permuted_{h}_session"]["verdict"] == "PASS" for h in (1, 5)))
    if coverage["5"] < NOT_TESTABLE_BELOW:
        outcome = "not_testable_on_this_data"
    elif primary["ci_lo"] > 0 and controls_ok:
        outcome = "adds_value"
    else:
        outcome = "no_measurable_value"
    secondary = [compare("NS", "N", 5), compare("NSD", "NS", 5), compare("NDT", "N", 5)] + [
        compare(a, b, 1) for a, b in (("NSD", "N"), ("NS", "N"), ("NSD", "NS"), ("NDT", "N"))]
    by_year = (matrix.loc[panel_row_mask(matrix, 5, cfg)].assign(year=lambda f: f["date"].dt.year)
               .groupby(["ticker", "year"])["social_polarity"].apply(lambda s: round(float(s.notna().mean()), 4)))
    social_summary = {
        "posts_in_snapshot": int(len(snapshot_posts)), "posts_in_rule_subreddits": int(len(posts)),
        "posts_by_subreddit": dict(Counter(snapshot_posts["subreddit"])),
        "posts_left_out_by_the_rule": int((~in_rule).sum()), "company_mentions": int(len(matched)),
        "mentions_by_subreddit": dict(Counter(matched["subreddit"])),
        "mentions_by_company": dict(Counter(matched["ticker"])),
        "found_by": dict(Counter(posts["found_by"])),
        "test_row_coverage_by_horizon": coverage,
        "coverage_by_company_and_year": {f"{t}/{y}": v for (t, y), v in by_year.items()},
        "cardiff_revision": CARDIFF_REVISION, "social_cache": str(scorer.cache_path),
        "social_cache_sha256": sha256_file(scorer.cache_path),
    }

    run_dir.mkdir(parents=True)
    provenance = {"run_id": args.run_id, "started_utc": started, "completed_utc": datetime.now(timezone.utc).isoformat(),
                  "code_commit": git("rev-parse", "HEAD"),
                  "rule_files": {"c3_divergence": c3_identity, "gate_b": gate_identity},
                  "gate_b_receipt": {"path": str(args.gate_b_receipt), "sha256": sha256_file(args.gate_b_receipt)},
                  "audit_receipt": {"path": str(args.audit_receipt), "sha256": sha256_file(args.audit_receipt)},
                  "reddit_receipt": {"path": str(args.reddit_receipt), "sha256": sha256_file(args.reddit_receipt)},
                  "reddit_snapshot": str(args.reddit_snapshot), "inputs": inputs, "news_scoring": news_scoring,
                  "packages": {name: importlib.metadata.version(name) for name in ("numpy", "pandas", "xgboost", "torch",
                                                                                  "transformers")}}
    (run_dir / "c3_results.json").write_text(json.dumps({"provenance": provenance, "results": results},
                                                        indent=1, default=float) + "\n", encoding="utf-8")
    receipt = {"schema": "investify-c3-divergence-v1", "run_directory": str(run_dir.relative_to(REPOSITORY)),
               "results_sha256": sha256_file(run_dir / "c3_results.json"), "provenance": provenance,
               "outcome": outcome, "primary_test": primary, "controls_from_gate_b_run": controls,
               "secondary_tests": secondary, "social": social_summary,
               "macro_f1": {key: value["macro_f1"] for key, value in results.items()},
               "calibrated_brier": {key: value["calibrated_brier_mean"] for key, value in results.items()}}
    receipt_path.write_text(json.dumps(receipt, indent=1, default=float) + "\n", encoding="utf-8")
    print("C3:", outcome, primary)
    print("Receipt:", receipt_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

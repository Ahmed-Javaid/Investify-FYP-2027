"""Run the committed company audit over downloaded pages and write its receipt.

Reads code/config/protocols/company_audit_20261115_v1.yaml (refusing a locally edited
copy), the company snapshot written by tools/acquire_company_market_data.py and NVDA's
12 October 2026 news pages, applies checks T1-C2 under the actual-close rule, and records
which companies join the panel. Nothing is downloaded, scored or trained.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investify.calendars import NYSECalendar  # noqa: E402
from investify.panel import audit  # noqa: E402
from investify.panel.calendar import CUTOFF_RULE, NYSEActualCloseCalendar  # noqa: E402
from investify.panel.data import bars_frame, news_frame, read_pages  # noqa: E402
from investify.panel.protocols import load_committed  # noqa: E402

REPOSITORY = Path(__file__).resolve().parents[2]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rule-file", type=Path, default=REPOSITORY / audit.RULE_FILE)
    parser.add_argument("--snapshot", type=Path, required=True, help="companies_<timestamp> download folder")
    parser.add_argument("--reference-news", type=Path, required=True, help="NVDA's 12 October news page folder")
    parser.add_argument("--download-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rule, identity = load_committed(args.rule_file, REPOSITORY)
    if not identity["sha256"].startswith(audit.RULE_FILE_SHA256):
        raise ValueError("The audit thresholds were written for a different rule file")
    output = args.output.resolve()
    if output.parent != (REPOSITORY / "evidence").resolve() or output.exists():
        raise ValueError("Write a new receipt directly under evidence/")

    calendar, mid1_calendar = NYSEActualCloseCalendar(), NYSECalendar()
    window = rule["window"]
    reference = rule["reference_company"]["ticker"]
    companies = [{"ticker": reference, "reference": True}] + list(rule["candidates"])
    results = {}
    for company in companies:
        ticker = company["ticker"]
        start = company.get("window_start", window["start"])
        news_folder = args.reference_news if company.get("reference") else args.snapshot / ticker / "news"
        news, counts = news_frame(read_pages(news_folder), ticker=ticker,
                                  symbols=company.get("news_symbols", [ticker]), start=start, end=window["end"])
        bars = {adjustment: bars_frame(read_pages(args.snapshot / ticker / "prices" / adjustment), ticker)
                for adjustment in rule["sources"]["prices"]["request"]["adjustments"]}
        result = audit.audit_company(ticker, news, counts, bars, window_start=start, window_end=window["end"],
                                     calendar=calendar, mid1_calendar=mid1_calendar)
        result["reference"] = bool(company.get("reference"))
        result["news_source"] = str(news_folder)
        results[ticker] = result
        print(f"{ticker}: admitted={result['admitted']} failed={result['failed_checks']} "
              f"rows={counts['kept_rows']} coverage={result['checks']['C1_yearly_coverage']['value']} "
              f"gap={result['checks']['C2_longest_gap']['value']}", flush=True)

    receipt = {
        "schema": "investify-company-audit-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "rule_file": identity,
        "cutoff_rule": CUTOFF_RULE,
        "snapshot": str(args.snapshot.resolve()),
        "download_receipt": {"path": str(args.download_receipt), "sha256": sha256(args.download_receipt)},
        "thresholds": {"T1_midnight_share_below": audit.MIDNIGHT_SHARE_BELOW, "T3_tagged_share": audit.TAGGED_SHARE,
                       "P2_split_move_below": audit.SPLIT_MOVE_BELOW,
                       "C1_yearly_coverage_at_least": audit.YEARLY_COVERAGE_AT_LEAST,
                       "C2_longest_gap_at_most": audit.LONGEST_GAP_AT_MOST},
        "companies": results,
        "admitted": [ticker for ticker, result in results.items() if result["admitted"]],
        "excluded": {ticker: result["failed_checks"] for ticker, result in results.items() if not result["admitted"]},
        "scope": "Timestamp, session and coverage audit of downloaded provider data. No scoring, training or result.",
    }
    output.write_text(json.dumps(receipt, indent=1) + "\n", encoding="utf-8")
    print("admitted:", receipt["admitted"], "excluded:", receipt["excluded"])
    print("Receipt:", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

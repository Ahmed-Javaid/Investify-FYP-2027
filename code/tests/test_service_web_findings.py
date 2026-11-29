"""The web page's fixed research numbers match the committed Iteration 2 receipts.

The page (app/mideval_demo.html) shows the company audit, Gate B, C3 and the
reproduction check as fixed numbers, because the service serves no receipt
files. This test reads the receipts and checks that every such number on the
page is the receipt's value, rounded as displayed. Standard library only.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT.parent / "evidence"
GATE_B_RUN = ROOT / "artifacts/scientific_runs/panel7_actualclose_divadj_20261115_run01/gate_b.json"
PAGE = (ROOT / "app/mideval_demo.html").read_text(encoding="utf-8")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def signed(value, digits=4):
    return ("+" if value >= 0 else "−") + f"{abs(value):.{digits}f}"


def interval(result):
    return f"{signed(result['mean_difference'])} [{signed(result['ci_lo'])}, {signed(result['ci_hi'])}]"


@unittest.skipUnless(EVIDENCE.is_dir() and GATE_B_RUN.is_file(), "the Iteration 2 receipts are not in this bundle")
class WebFindingsMatchReceiptsTests(unittest.TestCase):
    def test_company_audit_counts_and_coverage(self):
        audit = read(EVIDENCE / "company_audit_20261115.json")
        self.assertEqual(len(audit["admitted"]), 7)
        for ticker, company in audit["companies"].items():
            kept = company["news_counts"]["kept_rows"]
            lowest = round(min(company["checks"]["C1_yearly_coverage"]["value"].values()) * 100, 1)
            with self.subTest(ticker=ticker):
                self.assertIn(f"['{ticker}',{kept},{lowest}]", PAGE)

    def test_gate_b_headline_folds_and_conditions(self):
        gate = read(GATE_B_RUN)["primary_5_session"]
        for key in ("xgboost_macro_f1", "linear_macro_f1", "random_macro_f1"):
            self.assertIn(f"{gate[key]:.4f}", PAGE)
        for arm in ("xgboost", "linear", "random"):
            folds = ",".join(f"{value:.4f}"[1:] for value in gate["per_fold"][arm])
            self.assertIn(f"[{folds}]", PAGE, arm)
        self.assertIn(interval(gate["xgboost_minus_linear"]), PAGE)
        self.assertIn(interval(gate["xgboost_minus_random"]), PAGE)
        self.assertIn(interval(gate["class_frequency_minus_calibrated_brier"]), PAGE)

    def test_gate_b_receipt_status_and_canary(self):
        receipt = read(EVIDENCE / "panel_gate_b_20261115_run01.json")
        self.assertEqual(receipt["gate_b_status"], "not_passed")
        self.assertIn("Gate B · not passed", PAGE)
        self.assertIn(f"canary {signed(receipt['controls']['canary_5_session']['lift'])}", PAGE)
        unique = receipt["provenance"]["scoring"]["unique_headlines"]
        self.assertIn(f'data-count="{unique}">{unique:,}<', PAGE)

    def test_c3_primary_test_and_social_coverage(self):
        c3 = read(EVIDENCE / "c3_divergence_20261129_run01.json")
        self.assertEqual(c3["outcome"], "no_measurable_value")
        test = c3["primary_test"]
        self.assertIn(signed(test["mean_difference"]), PAGE)
        self.assertIn(f"[{signed(test['ci_lo'])}, {signed(test['ci_hi'])}]", PAGE)
        self.assertIn(f"{c3['social']['company_mentions']:,} company mentions", PAGE)
        self.assertIn(f"{c3['social']['test_row_coverage_by_horizon']['5'] * 100:.1f}% of test rows", PAGE)

    def test_reproduction_total(self):
        totals = read(EVIDENCE / "reproduction_iteration2_20261129.json")["totals"]
        self.assertEqual(totals["compared"], totals["exact"])
        self.assertIn(f'data-count="{totals["exact"]}">{totals["exact"]:,}<', PAGE)

    def test_no_price_volume_or_headline_text_is_embedded(self):
        # The hero candles are drawn from a seeded random walk in the page script;
        # no recorded price series, volume or headline may appear in the page.
        self.assertIsNone(re.search(r"\b(open|close|high|low|volume)\s*[:=]\s*\d{2,}", PAGE, re.I))
        self.assertIn("Illustrative random walk", PAGE)


if __name__ == "__main__":
    unittest.main()

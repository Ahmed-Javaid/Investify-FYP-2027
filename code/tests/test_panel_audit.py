"""Company audit checks (company_audit_20261115_v1) on small synthetic provider pages."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from investify.calendars import NYSECalendar  # noqa: E402
from investify.panel import audit  # noqa: E402
from investify.panel.calendar import NYSEActualCloseCalendar  # noqa: E402
from investify.panel.data import bars_frame, news_frame, read_pages  # noqa: E402


def save_pages(folder: Path, payloads: list[dict]) -> Path:
    folder.mkdir(parents=True)
    for index, payload in enumerate(payloads, 1):
        text = json.dumps(payload)
        record = {"request_params": {}, "received_utc": "2026-11-15T00:00:00+00:00",
                  "response_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "payload_text": text}
        (folder / f"page-{index:06d}.json").write_text(json.dumps(record), encoding="utf-8")
    return folder


def article(identity, created, updated=None, symbols=("XYZ",), headline="XYZ beats estimates"):
    return {"id": identity, "created_at": created, "updated_at": updated or created, "headline": headline,
            "symbols": list(symbols), "source": "benzinga"}


@pytest.fixture(scope="module")
def calendars():
    return NYSEActualCloseCalendar(), NYSECalendar()


def sessions(cal, start, end):
    first, last = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    return [day for day in cal._sorted_valid_days if first <= day <= last]


def bars_payload(days, closes, ticker="XYZ"):
    return {"bars": {ticker: [{"t": f"{day}T05:00:00Z", "o": c, "h": c, "l": c, "c": c, "v": 1000, "n": 10, "vw": c}
                              for day, c in zip(days, closes)]}, "next_page_token": None}


def test_pages_with_a_changed_payload_are_refused(tmp_path):
    folder = save_pages(tmp_path / "news", [{"news": [], "next_page_token": None}])
    record = json.loads((folder / "page-000001.json").read_text())
    record["payload_text"] = record["payload_text"].replace("null", "\"x\"")
    (folder / "page-000001.json").write_text(json.dumps(record))
    with pytest.raises(ValueError, match="hash check"):
        read_pages(folder)


def test_news_counts_duplicates_untagged_and_the_later_time(tmp_path):
    first = article(1, "2021-03-01T15:00:00Z", "2021-03-01T22:00:00Z")
    payloads = [{"news": [first, first, article(2, "2021-03-02T14:00:00Z", symbols=("ABC",)),
                          article(3, "2021-03-03T00:00:00Z"), article(4, "2017-06-01T12:00:00Z")]}]
    frame, counts = news_frame(read_pages(save_pages(tmp_path / "n", payloads)), ticker="XYZ", symbols=["XYZ"],
                               start="2018-01-01", end="2023-12-31")
    assert counts["identical_duplicates"] == 1 and counts["untagged"] == 1 and counts["outside_window"] == 1
    assert list(frame["id"]) == ["1", "3"]
    assert frame.loc[0, "event_ts"] == pd.Timestamp("2021-03-01T22:00:00Z")   # max(created, updated)


def test_audit_flags_a_missing_session_midnight_rows_and_thin_years(tmp_path, calendars):
    cal, old = calendars
    days = sessions(cal, "2021-01-04", "2021-12-31")
    closes = [100 + i * 0.1 for i in range(len(days))]
    bars = {name: bars_frame([bars_payload(days if name != "raw" else days[:100] + days[101:], closes)], "XYZ")
            for name in ("raw", "split", "all")}
    news_rows = [article(i, f"{day}T15:00:00Z") for i, day in enumerate(days[::3])]
    news_rows.append(article(9999, "2021-06-01T00:00:00Z"))
    frame, counts = news_frame([{"news": news_rows}], ticker="XYZ", symbols=["XYZ"], start="2021-01-01",
                               end="2021-12-31")
    result = audit.audit_company("XYZ", frame, counts, bars, window_start="2021-01-01", window_end="2021-12-31",
                                 calendar=cal, mid1_calendar=old)
    checks = result["checks"]
    assert checks["P1_price_sessions"]["value"]["missing"] == 1 and not checks["P1_price_sessions"]["passed"]
    assert checks["T1_midnight_only_times"]["rows"] == 1 and checks["T1_midnight_only_times"]["passed"] is False
    assert checks["C1_yearly_coverage"]["value"]["2021"] < 0.5 and not checks["C1_yearly_coverage"]["passed"]
    assert checks["C2_longest_gap"]["value"] == 2 and checks["C2_longest_gap"]["passed"]
    assert result["admitted"] is False
    assert set(result["failed_checks"]) == {"T1_midnight_only_times", "P1_price_sessions", "C1_yearly_coverage"}


def test_split_dates_come_from_the_vendor_factor_and_are_checked(calendars):
    cal, _ = calendars
    days = sessions(cal, "2020-08-24", "2020-09-11")
    raw = [400.0] * 5 + [100.0] * (len(days) - 5)       # a 4-for-1 split on the sixth session
    split = [100.0] * len(days)
    frames = {"raw": bars_frame([bars_payload(days, raw)], "XYZ"),
              "split": bars_frame([bars_payload(days, split)], "XYZ")}
    found = audit.split_dates(frames["raw"], frames["split"])
    assert [str(day.date()) for day in found] == [str(days[5])]


def test_dividend_label_changes_are_counted(calendars):
    cal, _ = calendars
    days = sessions(cal, "2021-01-04", "2021-06-30")
    walk = np.exp(np.cumsum(np.random.default_rng(7).normal(0.0, 0.02, len(days))))
    split = pd.DataFrame({"date": pd.to_datetime(days), "close": 100 * walk})
    adjusted = split.copy()
    adjusted.loc[: 60, "close"] *= 0.97       # a 3% dividend factor before the 61st session
    changes = audit.label_changes(split, adjusted)
    assert changes["5_session"]["labelled_rows"] > 80
    assert changes["5_session"]["changed"] >= 1

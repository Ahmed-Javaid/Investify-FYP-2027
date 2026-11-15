"""Read saved Alpaca pages (news and daily bars) back into tables, verifying every page.

Both the 12 October 2026 NVDA news pages and the Iteration 2 company pages store the
provider's exact response text with its SHA-256, so one reader serves both. Nothing here
downloads or changes a saved file.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pandas as pd

from investify.calendars import NY_TZ


def _timestamp(value) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Missing or non-string provider timestamp")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Provider timestamp must carry a timezone")
    return result.astimezone(timezone.utc)


def read_pages(folder: Path) -> list[dict]:
    """Every saved response in order, after checking names and hashes."""
    paths = sorted(Path(folder).glob("page-*.json"))
    if not paths:
        raise FileNotFoundError(f"No saved pages in {folder}")
    payloads = []
    for index, path in enumerate(paths, 1):
        if path.name != f"page-{index:06d}.json":
            raise ValueError(f"Noncontiguous saved pages in {folder}")
        record = json.loads(path.read_text(encoding="utf-8"))
        raw = record["payload_text"].encode("utf-8")
        if hashlib.sha256(raw).hexdigest() != record["response_sha256"]:
            raise ValueError(f"{path} failed its hash check")
        payloads.append(json.loads(raw))
    return payloads


def news_frame(payloads: list[dict], *, ticker: str, symbols: list[str], start: str, end: str):
    """Headline rows for one company and the counts the company audit reports.

    Event time is max(created_at, updated_at). Rows are kept when their publication time is
    inside the window and their event time is not after its end, as for NVDA.
    """
    window_start = _timestamp(f"{start}T00:00:00Z")
    window_end = _timestamp(f"{end}T23:59:59.999999Z")
    received = [article for payload in payloads for article in payload["news"]]
    versions, rows = {}, []
    counts = {"received_rows": len(received), "identical_duplicates": 0, "conflicting_duplicates": 0,
              "untagged": 0, "blank_headlines": 0, "outside_window": 0, "updated_after_window": 0}
    for article in received:
        identity = str(article["id"])
        digest = hashlib.sha256(json.dumps(article, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if identity in versions:
            counts["identical_duplicates" if versions[identity] == digest else "conflicting_duplicates"] += 1
            continue
        versions[identity] = digest
        if not any(symbol in (article.get("symbols") or []) for symbol in symbols):
            counts["untagged"] += 1
            continue
        headline = article.get("headline")
        if not isinstance(headline, str) or not headline.strip():
            counts["blank_headlines"] += 1
            continue
        created, updated = _timestamp(article.get("created_at")), _timestamp(article.get("updated_at"))
        if updated < created:
            raise ValueError(f"Article {identity} was updated before it was created")
        if not window_start <= created <= window_end:
            counts["outside_window"] += 1
            continue
        event = max(created, updated)
        if event > window_end:
            counts["updated_after_window"] += 1
            continue
        rows.append({"id": identity, "ticker": ticker, "headline": headline, "event_ts": pd.Timestamp(event),
                     "created_at": pd.Timestamp(created), "updated_at": pd.Timestamp(updated),
                     "publisher": article.get("source", ""), "n_symbols_tagged": len(article.get("symbols") or [])})
    counts["unique_articles"] = len(versions)
    counts["kept_rows"] = len(rows)
    frame = pd.DataFrame(rows).sort_values(["event_ts", "id"]).reset_index(drop=True) if rows else pd.DataFrame(rows)
    return frame, counts


def bars_frame(payloads: list[dict], ticker: str) -> pd.DataFrame:
    """Daily bars with a timezone-naive New York `date` column, sorted and unique."""
    bars = [bar for payload in payloads for bar in (payload.get("bars") or {}).get(ticker, [])]
    if not bars:
        raise ValueError(f"No bars for {ticker}")
    frame = pd.DataFrame(bars).rename(columns={"o": "open", "h": "high", "l": "low", "c": "close",
                                               "v": "volume", "n": "trades", "vw": "vwap"})
    frame["date"] = (pd.to_datetime(frame["t"], utc=True).dt.tz_convert(NY_TZ)
                     .dt.tz_localize(None).dt.normalize())
    frame = frame.drop(columns=["t"]).sort_values("date").reset_index(drop=True)
    if frame["date"].duplicated().any():
        raise ValueError(f"Repeated bar dates for {ticker}")
    frame.insert(0, "ticker", ticker)
    return frame

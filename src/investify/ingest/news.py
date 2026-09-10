"""Adapter over the Phase 0 extracted FNSPID subset: loads the NVDA rows,
normalises columns, and maps each headline to the trading session it
belongs to under the calendar's 16:00 ET cutoff rule.

Phase 0 finding (artifacts/phase0_report.md): ~99.78% of NVDA rows in
this corpus carry no real time-of-day (defaulted to 00:00:00 UTC). Under
the fixed cutoff rule, 00:00:00 UTC converts to an America/New_York time
that is always after 16:00 the prior evening (winter: 19:00 ET previous
day; summer: 20:00 ET previous day) -- so every midnight-defaulted row
deterministically maps to the NEXT session after its calendar date. This
is a systematic, reproducible mapping, not random noise, but it should
not be mistaken for genuine same-day/next-day precision.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from investify.calendars import NYSECalendar  # noqa: E402


def load_ticker_news(path: str, ticker: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df = df[df["Stock_symbol"] == ticker].copy()
    if df.empty:
        raise ValueError(f"no rows found for ticker={ticker!r} in {path}")

    df["event_ts"] = pd.to_datetime(df["Date"], format="%Y-%m-%d %H:%M:%S UTC", utc=True)
    df = df.rename(columns={"Article_title": "headline", "Stock_symbol": "ticker", "Publisher": "publisher"})
    df = df[["ticker", "headline", "event_ts", "publisher"]].dropna(subset=["event_ts", "headline"])
    df = df.drop_duplicates(subset=["ticker", "headline", "event_ts"])
    return df.sort_values("event_ts").reset_index(drop=True)


def map_to_sessions(news_df: pd.DataFrame, calendar: NYSECalendar) -> pd.DataFrame:
    """Assign each row its trading session per the fixed 16:00 ET cutoff."""
    out = news_df.copy()
    out["session"] = out["event_ts"].apply(calendar.session_for)
    return out

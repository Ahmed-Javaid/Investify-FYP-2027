"""The company audit fixed in code/config/protocols/company_audit_20261115_v1.yaml.

Each check below names the rule-file entry it implements. The thresholds are the rule
file's; RULE_FILE_SHA256 pins the exact committed text they come from, so a changed rule
file cannot be audited with stale thresholds.
"""
from collections import Counter

import numpy as np
import pandas as pd

from investify.calendars import NYSECalendar
from investify.labels import compute_labels
from investify.panel.calendar import NYSEActualCloseCalendar

RULE_FILE = "code/config/protocols/company_audit_20261115_v1.yaml"
RULE_FILE_SHA256 = "ce06cf6af0e41c89"  # first 16 hex digits of the committed file's SHA-256
MIDNIGHT_SHARE_BELOW = 0.01
TAGGED_SHARE = 1.0
SPLIT_MOVE_BELOW = 0.30
YEARLY_COVERAGE_AT_LEAST = 0.50
LONGEST_GAP_AT_MOST = 20
SPLIT_FACTOR_CHANGE = 0.10   # a raw/split close ratio change above 10% marks a vendor split date


def _longest_false_run(values) -> int:
    longest = current = 0
    for value in values:
        current = 0 if value else current + 1
        longest = max(longest, current)
    return longest


def split_dates(raw: pd.DataFrame, split: pd.DataFrame) -> list[pd.Timestamp]:
    joined = raw[["date", "close"]].merge(split[["date", "close"]], on="date", suffixes=("_raw", "_split"))
    factor = joined["close_raw"] / joined["close_split"]
    change = (factor / factor.shift(1) - 1).abs()
    return list(joined.loc[change > SPLIT_FACTOR_CHANGE, "date"])


def label_changes(split: pd.DataFrame, adjusted: pd.DataFrame, horizons=(1, 5)) -> dict:
    """How many labels differ between split-only and split+dividend closes."""
    result = {}
    for horizon in horizons:
        a = compute_labels(split[["date", "close"]], horizon_days=horizon)
        b = compute_labels(adjusted[["date", "close"]], horizon_days=horizon)
        merged = a[["date", "label"]].merge(b[["date", "label"]], on="date", suffixes=("_split", "_all"))
        both = merged.dropna()
        result[f"{horizon}_session"] = {"labelled_rows": int(len(both)),
                                        "changed": int((both["label_split"].astype(str)
                                                        != both["label_all"].astype(str)).sum())}
    return result


def audit_company(ticker: str, news: pd.DataFrame, counts: dict, bars: dict[str, pd.DataFrame], *,
                  window_start: str, window_end: str, calendar: NYSEActualCloseCalendar,
                  mid1_calendar: NYSECalendar) -> dict:
    raw, split, adjusted = bars["raw"], bars["split"], bars["all"]
    # T1: midnight-only event times, in New York or in UTC.
    event = pd.to_datetime(news["event_ts"], utc=True)
    local = event.dt.tz_convert("America/New_York")
    midnight = ((event.dt.hour == 0) & (event.dt.minute == 0) & (event.dt.second == 0)
                | (local.dt.hour == 0) & (local.dt.minute == 0) & (local.dt.second == 0))
    midnight_share = float(midnight.mean()) if len(news) else 1.0
    # T3: every unique article the provider returned carries the company's symbol.
    tagged_share = (1 - counts["untagged"] / counts["unique_articles"]) if counts["unique_articles"] else 0.0
    # P1: daily bars against the NYSE schedule between the first and last bar.
    first, last = raw["date"].min().date(), raw["date"].max().date()
    sessions = [day for day in calendar._sorted_valid_days if first <= day <= last]
    bar_days = {stamp.date() for stamp in raw["date"]}
    missing, extra = sorted(set(sessions) - bar_days), sorted(bar_days - set(sessions))
    same_dates = all(set(frame["date"]) == set(raw["date"]) for frame in (split, adjusted))
    # P2: split-adjusted move on every split date the vendor's adjustment implies.
    split_rows = []
    returns = split.set_index("date")["close"].pct_change()
    for day in split_dates(raw, split):
        split_rows.append({"date": str(day.date()), "split_adjusted_change": float(returns.loc[day])})
    # C1, C2: coverage under the actual-close rule, inside the company's window.
    start_day = max(pd.Timestamp(window_start).date(), first)
    end_day = min(pd.Timestamp(window_end).date(), last)
    window_sessions = [day for day in sessions if start_day <= day <= end_day]
    mapped = news["event_ts"].map(calendar.session_for)
    covered = set(mapped)
    flags = [day in covered for day in window_sessions]
    by_year = Counter(day.year for day in window_sessions)
    hits = Counter(day.year for day, flag in zip(window_sessions, flags) if flag)
    coverage = {str(year): round(hits[year] / by_year[year], 4) for year in sorted(by_year)}
    longest_gap = _longest_false_run(flags)
    # R1 and the data-rule effects (reported, no threshold).
    created_sessions = news["created_at"].map(calendar.session_for)
    old_sessions = news["event_ts"].map(mid1_calendar.session_for)
    checks = {
        "T1_midnight_only_times": {"value": round(midnight_share, 6), "rows": int(midnight.sum()),
                                   "passed": midnight_share < MIDNIGHT_SHARE_BELOW},
        "T2_window_and_duplicates": {"value": {k: counts[k] for k in ("identical_duplicates", "conflicting_duplicates",
                                                                       "outside_window", "updated_after_window",
                                                                       "blank_headlines")},
                                     "passed": None},
        "T3_symbol_tags": {"value": round(tagged_share, 6), "untagged": counts["untagged"],
                           "passed": tagged_share >= TAGGED_SHARE},
        "P1_price_sessions": {"value": {"missing": len(missing), "extra": len(extra), "first_bar": str(first),
                                        "last_bar": str(last), "same_dates_in_all_adjustments": same_dates},
                              "missing_dates": [str(d) for d in missing[:20]], "extra_dates": [str(d) for d in extra[:20]],
                              "passed": not missing and not extra and same_dates},
        "P2_split_sanity": {"value": split_rows,
                            "passed": all(abs(row["split_adjusted_change"]) < SPLIT_MOVE_BELOW for row in split_rows)},
        "C1_yearly_coverage": {"value": coverage,
                               "passed": bool(coverage) and min(coverage.values()) >= YEARLY_COVERAGE_AT_LEAST},
        "C2_longest_gap": {"value": longest_gap, "passed": longest_gap <= LONGEST_GAP_AT_MOST},
        "R1_revisions": {"value": {"updated_after_creation": int((news["updated_at"] > news["created_at"]).sum()),
                                   "moved_to_a_later_session_by_the_later_time":
                                       int((mapped != created_sessions).sum())},
                         "passed": None},
    }
    deciding = ("T1_midnight_only_times", "T3_symbol_tags", "P1_price_sessions", "P2_split_sanity",
                "C1_yearly_coverage", "C2_longest_gap")
    return {
        "ticker": ticker,
        "window": {"start": str(start_day), "end": str(end_day), "sessions": len(window_sessions)},
        "news_counts": counts,
        "sessions_with_news": int(sum(flags)),
        "headlines_per_covered_session_median": float(pd.Series(list(mapped)).value_counts().median()) if len(news) else 0.0,
        "checks": checks,
        "admitted": all(checks[name]["passed"] for name in deciding),
        "failed_checks": [name for name in deciding if not checks[name]["passed"]],
        "data_rule_effects": {
            "rows_moved_by_the_actual_close_cutoff": int((mapped != old_sessions).sum()),
            "early_close_sessions_in_window": len(calendar.early_close_sessions(str(start_day), str(end_day))),
            "labels_changed_by_the_dividend_adjustment": label_changes(split, adjusted),
            "dividend_adjustment_factor_range": [round(float(v), 6) for v in
                                                 np.nanpercentile(split.set_index("date")["close"]
                                                                  / adjusted.set_index("date")["close"], [0, 100])],
        },
    }

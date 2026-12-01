"""NYSE session mapping that cuts news off at each session's actual close.

The Mid-1 rule (investify.calendars.NYSECalendar) cuts news off at a fixed 16:00 New York
time, also on early-close days. This calendar uses the session's actual close from the
NYSE schedule (13:00 on early-close days), so a headline published after a half-day close
counts toward the next session. investify.calendars itself is unchanged, because the
recorded Mid-1 experiment's source identity includes it.

Rule (company_audit_20261115_v1, data_rules.session_cutoff): an event on a trading day
before that session's actual close belongs to that session; an event at or after the
close, or on a non-trading day, belongs to the next session.
"""
from datetime import date, time

import pandas as pd

from investify.calendars import NY_TZ, NYSECalendar

CUTOFF_RULE = "nyse-actual-close-v1"
REGULAR_CLOSE = time(16, 0, 0)


class NYSEActualCloseCalendar(NYSECalendar):
    def __init__(self, valid_days_start: str = "2000-01-01", valid_days_end: str = "2030-12-31"):
        super().__init__(valid_days_start, valid_days_end)
        schedule = self._cal.schedule(start_date=valid_days_start, end_date=valid_days_end)
        closes = schedule["market_close"].dt.tz_convert(NY_TZ)
        self._closes = {day.date(): close for day, close in zip(schedule.index, closes)}
        if set(self._closes) != self._valid_days:
            raise ValueError("The NYSE schedule and its valid days disagree")

    def close_for(self, session: date) -> pd.Timestamp:
        """The session's actual close, timezone-aware in New York time."""
        try:
            return self._closes[session]
        except KeyError:
            raise ValueError(f"{session} is not an NYSE session") from None

    def early_close_sessions(self, start: str, end: str) -> list[date]:
        first, last = pd.Timestamp(start).date(), pd.Timestamp(end).date()
        return [day for day in self._sorted_valid_days
                if first <= day <= last and self._closes[day].time() < REGULAR_CLOSE]

    def session_for(self, timestamp: pd.Timestamp) -> date:
        if timestamp is None or pd.isna(timestamp):
            raise ValueError("session_for requires a nonmissing timestamp")
        if timestamp.tzinfo is None:
            raise ValueError("session_for requires a timezone-aware timestamp -- "
                             "never assume an implicit UTC or local offset")
        t_ny = timestamp.tz_convert(NY_TZ)
        day = t_ny.date()
        if not self._coverage_start <= day <= self._coverage_end:
            raise ValueError(f"Event date {day} is outside the declared NYSE calendar coverage window")
        if self._is_valid_session(day) and t_ny < self._closes[day]:
            return day
        return self._next_valid_day_strictly_after(day)


def map_to_sessions(news: pd.DataFrame, calendar: NYSEActualCloseCalendar, column: str = "event_ts") -> pd.DataFrame:
    """Add a `session` column under the actual-close rule; event times must be timezone-aware."""
    out = news.copy()
    out["session"] = out[column].apply(calendar.session_for)
    return out

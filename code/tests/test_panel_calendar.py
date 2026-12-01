"""The actual-close cutoff (Iteration 2): half-day sessions end at their real close, normal
sessions still end at 16:00, and every other rule of the Mid-1 calendar is unchanged."""
import sys
from datetime import timedelta
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from investify.calendars import NY_TZ, NYSECalendar  # noqa: E402
from investify.panel.calendar import CUTOFF_RULE, NYSEActualCloseCalendar, map_to_sessions  # noqa: E402


@pytest.fixture(scope="module")
def cal():
    return NYSEActualCloseCalendar()


@pytest.fixture(scope="module")
def old():
    return NYSECalendar()


def test_study_window_has_twelve_early_closes_all_at_1300(cal):
    early = cal.early_close_sessions("2018-01-01", "2023-12-31")
    assert len(early) == 12
    assert {cal.close_for(day).strftime("%H:%M") for day in early} == {"13:00"}
    assert pd.Timestamp("2019-11-29").date() in early  # the day after Thanksgiving 2019


def test_half_day_afternoon_maps_to_the_next_session(cal, old):
    day = pd.Timestamp("2019-11-29").date()
    afternoon = pd.Timestamp(f"{day} 14:30:00", tz=NY_TZ)
    following = cal._next_valid_day_strictly_after(day)
    assert cal.session_for(afternoon) == following
    # The Mid-1 rule kept it on the half day because its cutoff was a fixed 16:00.
    assert old.session_for(afternoon) == day


def test_half_day_morning_and_the_exact_close(cal):
    day = pd.Timestamp("2019-11-29").date()
    assert cal.session_for(pd.Timestamp(f"{day} 12:59:59", tz=NY_TZ)) == day
    assert cal.session_for(pd.Timestamp(f"{day} 13:00:00", tz=NY_TZ)) == cal._next_valid_day_strictly_after(day)


def test_normal_sessions_still_close_at_1600(cal, old):
    for day in pd.bdate_range("2021-03-01", "2021-03-31"):
        if day.date() not in cal._valid_days:
            continue
        for clock in ("09:30:00", "15:59:59", "16:00:00", "16:05:00", "23:59:59"):
            stamp = pd.Timestamp(f"{day.date()} {clock}", tz=NY_TZ)
            assert cal.session_for(stamp) == old.session_for(stamp)


def test_holidays_weekends_and_daylight_saving_follow_the_old_rule(cal, old):
    stamps = [pd.Timestamp("2019-12-25 10:00:00", tz=NY_TZ),        # Christmas
              pd.Timestamp("2021-07-03 12:00:00", tz=NY_TZ),        # Saturday
              pd.Timestamp("2022-01-14 21:30:00", tz="UTC"),        # 16:30 New York in winter
              pd.Timestamp("2022-07-14 19:30:00", tz="UTC")]        # 15:30 New York in summer
    for stamp in stamps:
        assert cal.session_for(stamp) == old.session_for(stamp)
    assert cal.session_for(stamps[2]) > stamps[2].tz_convert(NY_TZ).date()
    assert cal.session_for(stamps[3]) == stamps[3].tz_convert(NY_TZ).date()


def test_naive_missing_and_out_of_coverage_timestamps_are_refused(cal):
    with pytest.raises(ValueError, match="timezone-aware"):
        cal.session_for(pd.Timestamp("2020-01-02 10:00:00"))
    with pytest.raises(ValueError, match="nonmissing"):
        cal.session_for(pd.NaT)
    with pytest.raises(ValueError, match="outside"):
        cal.session_for(pd.Timestamp("1999-06-01 10:00:00", tz=NY_TZ))
    with pytest.raises(ValueError, match="not an NYSE session"):
        cal.close_for(pd.Timestamp("2019-12-25").date())


def test_map_to_sessions_adds_the_column_without_touching_inputs(cal):
    frame = pd.DataFrame({"event_ts": [pd.Timestamp("2023-11-24 13:30:00", tz=NY_TZ),
                                       pd.Timestamp("2023-11-24 12:00:00", tz=NY_TZ)]})
    mapped = map_to_sessions(frame, cal)
    assert "session" not in frame
    assert list(mapped["session"]) == [pd.Timestamp("2023-11-27").date(), pd.Timestamp("2023-11-24").date()]
    assert CUTOFF_RULE == "nyse-actual-close-v1"


def test_next_session_is_strictly_after(cal):
    stamp = pd.Timestamp("2018-07-03 13:15:00", tz=NY_TZ)    # after the 13:00 close of a half day
    assert cal.session_for(stamp) == pd.Timestamp("2018-07-05").date()
    assert cal.next_session(stamp) == cal._next_valid_day_strictly_after(pd.Timestamp("2018-07-05").date())
    assert cal.next_session(stamp) - cal.session_for(stamp) >= timedelta(days=1)

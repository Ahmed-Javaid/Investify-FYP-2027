"""C3 social features (c3_divergence_20261115_v1): the matching rule, prior-session joins and
the two divergence formulas. No model is loaded."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from investify.calendars import NY_TZ  # noqa: E402
from investify.panel.calendar import NYSEActualCloseCalendar  # noqa: E402
from investify.panel.social import add_c3_features, match_companies, read_snapshot, social_session_features  # noqa: E402


def matches(title):
    posts = pd.DataFrame({"id": ["a"], "subreddit": ["stocks"], "created_utc": [1600000000], "title": [title]})
    return set(match_companies(posts, ["NVDA", "AAPL", "META", "AMD", "PLTR"])["ticker"])


@pytest.mark.parametrize("title,expected", [
    ("NVDA earnings tonight", {"NVDA"}),
    ("Bought $AMD and $nvda calls", {"AMD"}),            # tickers count only in upper case
    ("Nvidia vs AMD: which one?", {"NVDA", "AMD"}),
    ("Apple's new iPhone and Palantir", {"AAPL", "PLTR"}),
    ("META is down 20%", {"META"}),
    ("Meta discussion thread for the week", set()),        # mixed-case Meta does not count
    ("FB earnings beat", {"META"}),
    ("Facebook renamed to Meta Platforms", {"META"}),
    ("SNVDA and NVDAX are not tickers here", set()),
    ("[deleted]", set()),
])
def test_matching_rule(title, expected):
    assert matches(title) == expected


def test_snapshot_reader_deduplicates_posts_found_twice(tmp_path):
    for folder, ids in (("stocks/NVDA/NVDA", ["p1", "p2"]), ("stocks/_listing", ["p2", "p3"])):
        path = tmp_path / folder
        path.mkdir(parents=True)
        posts = [{"id": i, "subreddit": "stocks", "created_utc": 1600000000 + n, "title": f"NVDA {i}"}
                 for n, i in enumerate(ids)]
        (path / "page-0000001.json").write_text(json.dumps({"posts": posts}), encoding="utf-8")
    frame = read_snapshot(tmp_path)
    assert list(frame["id"]) == ["p1", "p2", "p3"]
    assert frame.set_index("id").loc["p2", "found_by"] == "title_search"


def test_social_features_use_only_the_prior_session_and_divergence_formulas():
    cal = NYSEActualCloseCalendar()
    days = [d for d in cal._sorted_valid_days if pd.Timestamp("2021-02-01").date() <= d <= pd.Timestamp("2021-04-30").date()]
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, len(days))))
    matrix = pd.DataFrame({"ticker": "NVDA", "date": pd.to_datetime(days), "close": close,
                           "mean_polarity": rng.uniform(-1, 1, len(days))})
    posts = pd.DataFrame({"ticker": "NVDA", "polarity": [0.8, -0.4],
                          "event_ts": [pd.Timestamp(f"{days[10]} 11:00", tz=NY_TZ).tz_convert("UTC"),
                                       pd.Timestamp(f"{days[10]} 14:00", tz=NY_TZ).tz_convert("UTC")]})
    social = social_session_features(posts, cal)
    joined = add_c3_features(matrix, social, max_lookback_days=7)
    by_date = joined.set_index("date")
    assert np.isnan(by_date.loc[pd.Timestamp(days[10]), "social_polarity"])       # never its own session
    assert by_date.loc[pd.Timestamp(days[11]), "social_polarity"] == pytest.approx(0.2)
    row = by_date.loc[pd.Timestamp(days[11])]
    assert row["div_news_social"] == pytest.approx(row["mean_polarity"] - 0.2)
    index = 30
    r5 = close[index] / close[index - 5] - 1
    sigma20 = pd.Series(close).pct_change().rolling(20).std().iloc[index]
    assert joined.loc[index, "div_news_tech"] == pytest.approx(joined.loc[index, "mean_polarity"]
                                                               - np.tanh(r5 / (sigma20 * np.sqrt(5))))
    assert joined[["ticker", "date"]].equals(matrix[["ticker", "date"]])

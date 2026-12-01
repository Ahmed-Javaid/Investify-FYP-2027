"""The leakage canary that CI runs on every push and pull request (Iteration 2).

The full canary (tests/test_leak_canary.py) needs the Git-ignored NVDA store and licensed
news, so the hosted runners cannot run it. This test drives the same harness code --
build_arm_matrix, clean_row_mask and run_arm from investify.harness.arms, with the fixed
config/spike.yaml settings -- over a seeded synthetic market: a random-walk price series on
real NYSE sessions, and headline polarities that are pure noise. The deliberately centred
Bollinger arm must still be detected as a leak and the clean arm must not show one, so the
build fails if the detector goes quiet. The mutation test shows the check is not vacuous:
with the centred feature replaced by the trailing one, the same assertion fails.

Every real experiment still repeats the canary on its own data and records it in its receipt.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from investify.calendars import NY_TZ, NYSECalendar  # noqa: E402
from investify.features.indicators import bollinger_position  # noqa: E402
from investify.harness import arms as harness_arms  # noqa: E402
from investify.harness.arms import ARMS, build_arm_matrix, clean_row_mask, run_arm  # noqa: E402

HORIZON = 5          # the primary horizon in config/spike.yaml
SEED = 20261115      # fixes the synthetic market; numpy's PCG64 stream is platform-independent
CONFIG = Path(__file__).parent.parent / "config" / "spike.yaml"


def synthetic_market(calendar: NYSECalendar, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A driftless random walk (2% daily volatility) on the NYSE sessions of 2016-2021, and
    0-5 headlines per session at random times whose polarity carries no information."""
    rng = np.random.default_rng(seed)
    first, last = pd.Timestamp("2016-01-04").date(), pd.Timestamp("2021-12-31").date()
    sessions = [day for day in calendar._sorted_valid_days if first <= day <= last]
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.02, len(sessions))))
    prices = pd.DataFrame({"ticker": "SYN", "date": pd.to_datetime(sessions), "open": close, "high": close,
                           "low": close, "close": close,
                           "volume": rng.integers(5_000_000, 15_000_000, len(sessions)).astype(float)})
    rows = []
    for day in sessions:
        for _ in range(int(rng.integers(0, 6))):
            stamp = pd.Timestamp(f"{day} 07:00", tz=NY_TZ) + pd.Timedelta(minutes=int(rng.integers(0, 13 * 60)))
            rows.append({"ticker": "SYN", "headline": f"synthetic headline {len(rows)}",
                         "event_ts": stamp.tz_convert("UTC"), "polarity": float(rng.uniform(-1.0, 1.0))})
    return prices, pd.DataFrame(rows)


def run_clean_and_centred(cfg, prices, news, calendar):
    clean = build_arm_matrix(ARMS["A_CLEAN"], prices, news, cfg, calendar)
    centred = build_arm_matrix(ARMS["D_CENTRED"], prices, news, cfg, calendar)
    mask = clean_row_mask(clean, HORIZON, cfg)
    return (run_arm(ARMS["A_CLEAN"], clean, mask, HORIZON, cfg),
            run_arm(ARMS["D_CENTRED"], centred, mask, HORIZON, cfg))


def assert_canary_fires(clean: dict, centred: dict, threshold: float) -> None:
    assert centred["verdict"] == "LEAK", (
        f"leak canary went quiet: D_CENTRED verdict {centred['verdict']!r}, lift {centred['lift']:+.4f}, "
        f"interval [{centred['ci_lo']:+.4f}, {centred['ci_hi']:+.4f}]")
    assert centred["lift"] > threshold, f"D_CENTRED lift {centred['lift']:+.4f} is not above {threshold}"
    assert centred["ci_lo"] > 0, f"D_CENTRED interval [{centred['ci_lo']:+.4f}, {centred['ci_hi']:+.4f}] includes zero"
    assert clean["verdict"] != "LEAK" and clean["lift"] <= threshold, (
        f"the clean arm shows lift {clean['lift']:+.4f} on a market with no signal: the harness itself leaks")
    assert centred["lift"] - clean["lift"] > 0.10, "leaked and clean arms are too close to interpret"


@pytest.fixture(scope="module")
def cfg() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def calendar() -> NYSECalendar:
    return NYSECalendar()


@pytest.fixture(scope="module")
def market(calendar):
    return synthetic_market(calendar)


@pytest.fixture(scope="module")
def results(cfg, market, calendar):
    return run_clean_and_centred(cfg, *market, calendar)


def test_the_synthetic_market_is_large_enough_and_fixed(market):
    prices, news = market
    assert len(prices) > 1400 and len(news) > 3000
    again, _ = synthetic_market(NYSECalendar())
    assert np.array_equal(prices["close"].to_numpy(), again["close"].to_numpy())


def test_canary_fires_and_the_clean_arm_does_not(cfg, results):
    clean, centred = results
    assert clean["n_rows"] == centred["n_rows"] and clean["n_folds"] == centred["n_folds"] == 6
    assert_canary_fires(clean, centred, cfg["leakage_control"]["pass_threshold_abs_lift"])


def test_the_check_fails_when_the_leak_is_removed(cfg, market, calendar, results, monkeypatch):
    clean, _ = results
    prices, news = market
    mask = clean_row_mask(build_arm_matrix(ARMS["A_CLEAN"], prices, news, cfg, calendar), HORIZON, cfg)
    monkeypatch.setattr(harness_arms, "bollinger_position_centred", bollinger_position)
    quiet = run_arm(ARMS["D_CENTRED"], build_arm_matrix(ARMS["D_CENTRED"], prices, news, cfg, calendar),
                    mask, HORIZON, cfg)
    with pytest.raises(AssertionError, match="went quiet|not above|includes zero|too close"):
        assert_canary_fires(clean, quiet, cfg["leakage_control"]["pass_threshold_abs_lift"])

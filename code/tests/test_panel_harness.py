"""Panel splitter, temperature fit, per-company scaling, harness arms and the Gate B decision
(gate_b_20261115_v1) on a seeded synthetic three-company market that carries no signal."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from investify.calendars import NY_TZ  # noqa: E402
from investify.harness.splits import expanding_purged_walk_forward  # noqa: E402
from investify.multiclass_calibration import fit_temperature as frozen_fit  # noqa: E402
from investify.panel import gate_b  # noqa: E402
from investify.panel.calendar import NYSEActualCloseCalendar  # noqa: E402
from investify.panel.calibration import fit_temperature  # noqa: E402
from investify.panel.harness import (PANEL_ARMS, build_panel_matrices, panel_row_mask, run_panel_arm,  # noqa: E402
                                     scale_per_company)
from investify.panel.splits import panel_purged_walk_forward  # noqa: E402

CONFIG = Path(__file__).parent.parent / "config" / "spike.yaml"


@pytest.fixture(scope="module")
def cfg():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def calendar():
    return NYSEActualCloseCalendar()


def market(calendar, ticker, seed, start="2016-01-04", end="2021-12-31"):
    rng = np.random.default_rng(seed)
    days = [d for d in calendar._sorted_valid_days if pd.Timestamp(start).date() <= d <= pd.Timestamp(end).date()]
    close = 50.0 * np.exp(np.cumsum(rng.normal(0.0, 0.02, len(days))))
    prices = pd.DataFrame({"ticker": ticker, "date": pd.to_datetime(days), "open": close, "high": close, "low": close,
                           "close": close, "volume": rng.integers(1_000_000, 9_000_000, len(days)).astype(float)})
    rows = []
    for day in days:
        for _ in range(int(rng.integers(0, 4))):
            stamp = pd.Timestamp(f"{day} 08:00", tz=NY_TZ) + pd.Timedelta(minutes=int(rng.integers(0, 600)))
            rows.append({"ticker": ticker, "headline": f"{ticker} {len(rows)}", "event_ts": stamp.tz_convert("UTC"),
                         "polarity": float(rng.uniform(-1, 1))})
    return prices, pd.DataFrame(rows)


@pytest.fixture(scope="module")
def panel(cfg, calendar):
    parts = {"AAA": market(calendar, "AAA", 1), "BBB": market(calendar, "BBB", 2),
             "CCC": market(calendar, "CCC", 3, start="2019-06-03")}       # a late listing, like PLTR
    prices = {ticker: value[0] for ticker, value in parts.items()}
    news = {ticker: value[1] for ticker, value in parts.items()}
    return build_panel_matrices(prices, news, cfg, calendar, variants=("A_CLEAN", "D_CENTRED"))


def test_one_company_reproduces_the_mid1_splitter(calendar):
    days = pd.Series(pd.to_datetime([d for d in calendar._sorted_valid_days
                                     if pd.Timestamp("2017-01-03").date() <= d <= pd.Timestamp("2021-12-31").date()]))
    ends = days.shift(-5)
    old = expanding_purged_walk_forward(days[:-5], n_folds=6, embargo_days=5, horizon_days=5, purge=True,
                                        label_end_dates=ends[:-5])
    new = panel_purged_walk_forward(days[:-5], ends[:-5], n_folds=6, embargo_days=5)
    for a, b in zip(old, new):
        assert np.array_equal(a.train_idx, b.train_idx) and np.array_equal(a.test_idx, b.test_idx)


def test_panel_folds_keep_each_date_whole_and_purge_label_overlap(panel, cfg):
    clean = panel["A_CLEAN"]
    frame = clean.loc[panel_row_mask(clean, 5, cfg)].reset_index(drop=True)
    folds = panel_purged_walk_forward(frame["date"], frame["label_end_5d"], n_folds=6, embargo_days=5)
    for fold in folds:
        test_dates = set(frame["date"].iloc[fold.test_idx])
        assert set(frame.index[frame["date"].isin(test_dates)]) == set(fold.test_idx)
        start = min(test_dates)
        assert (frame["label_end_5d"].iloc[fold.train_idx] < start).all()
        assert (frame["date"].iloc[fold.train_idx] <= start - pd.Timedelta(days=5)).all()
    with pytest.raises(ValueError, match="sorted"):
        panel_purged_walk_forward(frame["date"][::-1], frame["label_end_5d"][::-1])


def test_panel_temperature_matches_the_frozen_fit_and_accepts_shared_dates():
    rng = np.random.default_rng(5)
    margins = rng.normal(0, 1, (60, 3)).tolist()
    labels = [("Buy", "Hold", "Sell")[i % 3] for i in range(60)]
    dates = [str(d.date()) for d in pd.bdate_range("2020-01-01", periods=60)]
    ends = [str(d.date()) for d in pd.bdate_range("2020-01-08", periods=60)]
    old, new = frozen_fit(margins, labels, dates, ends, "2020-06-01"), fit_temperature(margins, labels, dates, ends, "2020-06-01")
    assert new["temperature"] == pytest.approx(old["temperature"], rel=1e-12)
    doubled = fit_temperature(margins * 2, labels * 2, sorted(dates * 2), sorted(ends * 2), "2020-06-01")
    assert doubled["fit_rows"] == 120
    with pytest.raises(ValueError, match="precede"):
        fit_temperature(margins, labels, dates, ends, "2020-03-01")


def test_scaling_is_per_company_with_a_pooled_fallback(panel, cfg):
    clean = panel["A_CLEAN"].loc[panel_row_mask(panel["A_CLEAN"], 5, cfg)]
    columns = ["macd_hist", "obv_slope"]
    late_dates = sorted(clean.loc[clean["ticker"] == "CCC", "date"].unique())
    cut = late_dates[5]                 # CCC, listed late like PLTR, has only 5 training rows here
    train = clean[clean["date"] < cut]
    test = clean[(clean["date"] >= cut) & (clean["date"] < cut + pd.Timedelta(days=60))]
    train_s, test_s, fallback = scale_per_company(train, test, columns)
    assert fallback == ["CCC"]
    for ticker in ("AAA", "BBB"):
        assert train_s.loc[train_s["ticker"] == ticker, "macd_hist"].mean() == pytest.approx(0.0, abs=1e-9)


@pytest.fixture(scope="module")
def runs(panel, cfg):
    from investify.engine import linear_baseline_predict

    clean, centred = panel["A_CLEAN"], panel["D_CENTRED"]
    out = {"clean": {}, "permuted": {}}
    for horizon in (1, 5):
        mask = panel_row_mask(clean, horizon, cfg)
        out["clean"][horizon] = run_panel_arm(PANEL_ARMS["A_CLEAN"], clean, mask, horizon, cfg,
                                              keep_predictions=True, linear_rule=linear_baseline_predict)
        out["permuted"][horizon] = run_panel_arm(PANEL_ARMS["PERMUTED_LABELS"], clean, mask, horizon, cfg)
    out["canary"] = run_panel_arm(PANEL_ARMS["D_CENTRED"], centred, panel_row_mask(clean, 5, cfg), 5, cfg)
    return out


def test_canary_leaks_and_the_controls_do_not_on_a_market_with_no_signal(runs):
    assert runs["canary"]["verdict"] == "LEAK" and runs["canary"]["ci_lo"] > 0
    for horizon in (1, 5):
        assert runs["permuted"][horizon]["verdict"] != "LEAK"
        assert runs["clean"][horizon]["verdict"] != "LEAK"
    assert runs["clean"][5]["n_companies"] == 3


def test_gate_b_is_not_passed_without_signal_and_reports_every_part(runs, cfg):
    result = gate_b.evaluate(runs["clean"], runs["permuted"], runs["canary"], cfg)
    assert result["status"] in {"not_passed", "halted_control_shows_signal"}
    assert not (result["conditions"]["B1_beats_linear"] and result["conditions"]["B2_beats_chance"])
    calibration = result["primary_5_session"]["calibration"]
    assert [row["fold"] for row in calibration] == [1, 2, 3, 4, 5]
    assert all(0.05 <= row["temperature"] <= 1000 for row in calibration)
    assert set(result["controls"]) == {"permuted_1_session", "permuted_5_session", "canary_5_session"}

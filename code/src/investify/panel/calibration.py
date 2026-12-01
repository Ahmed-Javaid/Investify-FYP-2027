"""Temperature calibration for a panel (gate_b_20261115_v1, amendment calibration_function).

Same objective, bounds and 120-step golden-section search as
investify.multiclass_calibration.fit_temperature, which requires one row per date; here
several companies may share a date. Outcomes must still be known before evaluation.
"""
from datetime import date
from math import exp, log

import numpy as np

from investify.multiclass_calibration import negative_log_likelihood

VERSION = "panel-multiclass-temperature-v1"
CLASSES = ("Buy", "Hold", "Sell")
BOUNDS = (0.05, 1000.0)


def fit_temperature(rows, labels, dates, label_end_dates, evaluation_start: str) -> dict:
    if not (len(rows) == len(labels) == len(dates) == len(label_end_dates)) or not len(rows):
        raise ValueError("Calibration rows and outcomes must align")
    start = date.fromisoformat(evaluation_start)
    if (any(date.fromisoformat(end) >= start for end in label_end_dates)
            or any(date.fromisoformat(day) >= start for day in dates)):
        raise ValueError("Calibration outcomes must precede evaluation")
    if list(dates) != sorted(dates):
        raise ValueError("Calibration dates must be chronological")
    rows = [list(map(float, row)) for row in rows]
    low, high = log(BOUNDS[0]), log(BOUNDS[1])
    ratio = (5 ** .5 - 1) / 2
    a, b = high - ratio * (high - low), low + ratio * (high - low)
    fa = negative_log_likelihood(rows, labels, exp(a))
    fb = negative_log_likelihood(rows, labels, exp(b))
    for _ in range(120):
        if fa < fb:
            high, b, fb = b, a, fa
            a = high - ratio * (high - low)
            fa = negative_log_likelihood(rows, labels, exp(a))
        else:
            low, a, fa = a, b, fb
            b = low + ratio * (high - low)
            fb = negative_log_likelihood(rows, labels, exp(b))
    value = exp((low + high) / 2)
    return {"version": VERSION, "temperature": value, "fit_rows": len(rows), "fit_first": dates[0],
            "fit_last": dates[-1], "evaluation_start": evaluation_start, "search_bounds": list(BOUNDS),
            "iterations": 120, "calibration_nll_before": negative_log_likelihood(rows, labels, 1.0),
            "calibration_nll_after": negative_log_likelihood(rows, labels, value),
            "at_upper_bound": value > BOUNDS[1] * 0.999}


def calibrated_probabilities(margins: np.ndarray, temperature: float) -> np.ndarray:
    scaled = np.asarray(margins, dtype=float) / temperature
    scaled -= scaled.max(axis=1, keepdims=True)
    weights = np.exp(scaled)
    return weights / weights.sum(axis=1, keepdims=True)

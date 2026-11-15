"""Gate B decision (gate_b_20261115_v1) from the panel harness's per-fold predictions.

B1: XGBoost beats the linear rule on fold macro-F1 (95% interval above zero).
B2: XGBoost beats the stratified-random guesser (95% interval above zero).
B3: temperature-calibrated XGBoost has a lower Brier score than the class-frequency
    forecast on folds 1-5 (95% interval of the difference above zero).
B4: both permuted-label controls PASS and the centred-Bollinger canary is LEAK.
All at the 5-session horizon; the 1-session numbers are reported and decide nothing.
"""
import numpy as np

from investify.harness.metrics import CLASS_LABELS, bootstrap_lift_ci, brier_score, macro_f1
from investify.panel.calibration import calibrated_probabilities, fit_temperature


def class_frequency_brier(y_true, shares: dict) -> float:
    proba = np.tile([shares[name] for name in CLASS_LABELS], (len(y_true), 1))
    return brier_score(list(y_true), proba, CLASS_LABELS)


def calibration_by_fold(folds: list[dict]) -> list[dict]:
    """Fold k's temperature comes from fold k-1's predictions whose outcomes were known before fold k."""
    rows = []
    for previous, current in zip(folds[:-1], folds[1:]):
        start = current["test_start"]
        available = (previous["label_end"] < start) & (previous["dates"] < start)
        order = np.argsort(previous["dates"][available], kind="mergesort")
        pick = lambda values: values[available][order].tolist()  # noqa: E731
        fit = fit_temperature(pick(previous["margins"]), pick(previous["y_true"]), pick(previous["dates"]),
                              pick(previous["label_end"]), start)
        calibrated = calibrated_probabilities(current["margins"], fit["temperature"])
        raw = calibrated_probabilities(current["margins"], 1.0)
        rows.append({"fold": current["fold"], "temperature": fit["temperature"],
                     "at_upper_bound": fit["at_upper_bound"], "fit_rows": fit["fit_rows"],
                     "excluded_unavailable_outcomes": int((~available).sum()),
                     "raw_brier": brier_score(list(current["y_true"]), raw, CLASS_LABELS),
                     "calibrated_brier": brier_score(list(current["y_true"]), calibrated, CLASS_LABELS),
                     "class_frequency_brier": class_frequency_brier(current["y_true"], current["train_class_shares"]),
                     "mean_top_probability": float(calibrated.max(axis=1).mean())})
    return rows


def _interval(first, second, cfg):
    lo, hi = bootstrap_lift_ci(first, second, n_resamples=cfg["leakage_control"]["bootstrap_resamples"],
                               seed=cfg["seed"])
    return {"mean_difference": float(np.mean(np.asarray(first) - np.asarray(second))), "ci_lo": lo, "ci_hi": hi,
            "above_zero": lo > 0}


def horizon_summary(clean: dict, cfg: dict) -> dict:
    xgb = clean["per_fold_f1"]
    linear = [macro_f1(list(fold["y_true"]), list(fold["linear_pred"])) for fold in clean["folds"]]
    chance = clean["per_fold_baseline"]
    calibration = calibration_by_fold(clean["folds"])
    return {"horizon_days": clean["horizon_days"], "xgboost_macro_f1": float(np.mean(xgb)),
            "linear_macro_f1": float(np.mean(linear)), "random_macro_f1": float(np.mean(chance)),
            "per_fold": {"xgboost": xgb, "linear": linear, "random": chance},
            "xgboost_minus_linear": _interval(xgb, linear, cfg),
            "xgboost_minus_random": _interval(xgb, chance, cfg),
            "calibration": calibration,
            "class_frequency_minus_calibrated_brier": _interval([row["class_frequency_brier"] for row in calibration],
                                                                [row["calibrated_brier"] for row in calibration], cfg)}


def evaluate(clean: dict[int, dict], permuted: dict[int, dict], canary_5: dict, cfg: dict) -> dict:
    primary = horizon_summary(clean[5], cfg)
    secondary = horizon_summary(clean[1], cfg)
    controls = {f"permuted_{h}_session": {"verdict": permuted[h]["verdict"], "lift": permuted[h]["lift"],
                                          "ci_lo": permuted[h]["ci_lo"], "ci_hi": permuted[h]["ci_hi"]}
                for h in sorted(permuted)}
    controls["canary_5_session"] = {"verdict": canary_5["verdict"], "lift": canary_5["lift"],
                                    "ci_lo": canary_5["ci_lo"], "ci_hi": canary_5["ci_hi"]}
    conditions = {
        "B1_beats_linear": primary["xgboost_minus_linear"]["above_zero"],
        "B2_beats_chance": primary["xgboost_minus_random"]["above_zero"],
        "B3_better_calibrated": primary["class_frequency_minus_calibrated_brier"]["above_zero"],
        "B4_controls": (all(permuted[h]["verdict"] == "PASS" for h in permuted)
                        and canary_5["verdict"] == "LEAK" and canary_5["ci_lo"] > 0),
    }
    halted = any(permuted[h]["verdict"] == "LEAK" for h in permuted)
    return {"status": "halted_control_shows_signal" if halted else ("passed" if all(conditions.values()) else "not_passed"),
            "conditions": conditions, "controls": controls, "primary_5_session": primary,
            "reported_1_session": secondary}

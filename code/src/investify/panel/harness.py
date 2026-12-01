"""Multi-company leakage harness for Iteration 2 (gate_b_20261115_v1).

Each company's feature matrix is built with the unchanged Mid-1 code
(investify.harness.arms.build_arm_matrix) under the actual-close calendar. The companies
are pooled and every arm runs over date-block purged walk-forward folds, with scaling fitted
inside each training fold separately for each company and the fixed config/spike.yaml
XGBoost settings. The permuted-label arms are the negative controls: their training labels
are shuffled, so they must score at chance.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from investify.harness.arms import ARMS, CLASS_TO_INT, INT_TO_CLASS, build_arm_matrix
from investify.harness.metrics import CLASS_LABELS, bootstrap_lift_ci, macro_f1, stratified_random_baseline, verdict
from investify.harness.splits import shuffled_kfold
from investify.panel.splits import panel_purged_walk_forward
from investify.scaling import fit_scaler

MINIMUM_COMPANY_TRAINING_ROWS = 20
PERMUTATION_SEED = 42


@dataclass(frozen=True)
class PanelArm:
    name: str
    matrix: str          # which build_arm_matrix variant supplies the features
    splitter: str        # purged | nopurge | shuffled
    permute_labels: bool
    changes: str


PANEL_ARMS = {
    "A_CLEAN": PanelArm("A_CLEAN", "A_CLEAN", "purged", False, "Nothing. Correct throughout."),
    "B_SHUFFLED": PanelArm("B_SHUFFLED", "A_CLEAN", "shuffled", False, "Shuffled K-fold instead of walk-forward."),
    "C_NOPURGE": PanelArm("C_NOPURGE", "A_CLEAN", "nopurge", False, "Purge and embargo removed."),
    "D_CENTRED": PanelArm("D_CENTRED", "D_CENTRED", "purged", False, "bollinger_pos with a centred window (the canary)."),
    "D_CENTRED_SMA200": PanelArm("D_CENTRED_SMA200", "D_CENTRED_SMA200", "purged", False, "dist_sma200 centred."),
    "E_SAMEBAR_TEXT": PanelArm("E_SAMEBAR_TEXT", "E_SAMEBAR_TEXT", "purged", False, "Calendar-date news bucket."),
    "PERMUTED_LABELS": PanelArm("PERMUTED_LABELS", "A_CLEAN", "purged", True,
                                "Training labels shuffled within each fold (negative control)."),
}


def feature_columns(cfg: dict) -> list[str]:
    return cfg["features"]["technical"] + cfg["features"]["sentiment"]


def build_panel_matrices(prices: dict[str, pd.DataFrame], news: dict[str, pd.DataFrame], cfg: dict,
                         calendar, variants=("A_CLEAN", "D_CENTRED", "D_CENTRED_SMA200", "E_SAMEBAR_TEXT")):
    """One pooled matrix per feature variant, rows sorted by (date, ticker) and aligned."""
    matrices = {}
    for variant in variants:
        parts = [build_arm_matrix(ARMS[variant], prices[ticker], news[ticker], cfg, calendar) for ticker in sorted(prices)]
        pooled = pd.concat(parts, ignore_index=True)
        matrices[variant] = pooled.sort_values(["date", "ticker"], kind="mergesort").reset_index(drop=True)
    keys = matrices["A_CLEAN"][["ticker", "date"]]
    for variant, frame in matrices.items():
        if not frame[["ticker", "date"]].equals(keys):
            raise ValueError(f"{variant} rows do not align with the clean matrix")
    return matrices


def panel_row_mask(clean: pd.DataFrame, horizon: int, cfg: dict) -> np.ndarray:
    technical = cfg["features"]["technical"]
    return (clean[technical].notna().all(axis=1) & clean[f"label_{horizon}d"].notna()).to_numpy()


def scale_per_company(train: pd.DataFrame, test: pd.DataFrame, columns: list[str]):
    """Fold-local scaling fitted on each company's training rows; a company with fewer than
    MINIMUM_COMPANY_TRAINING_ROWS training rows uses the scaler fitted on all training rows."""
    pooled = fit_scaler(train, columns)
    train_s, test_s = train.copy(), test.copy()
    train_s[columns] = train_s[columns].astype(float)
    test_s[columns] = test_s[columns].astype(float)
    fallback = []
    for ticker in sorted(set(train["ticker"]) | set(test["ticker"])):
        in_train, in_test = train["ticker"] == ticker, test["ticker"] == ticker
        if in_train.sum() >= MINIMUM_COMPANY_TRAINING_ROWS:
            scaler = fit_scaler(train.loc[in_train], columns)
        else:
            scaler = pooled
            fallback.append(ticker)
        if in_train.any():
            train_s.loc[in_train, columns] = scaler.transform(train.loc[in_train, columns])
        if in_test.any():
            test_s.loc[in_test, columns] = scaler.transform(test.loc[in_test, columns])
    return train_s, test_s, fallback


def make_folds(arm: PanelArm, frame: pd.DataFrame, horizon: int, cfg: dict):
    n_folds, embargo = cfg["splits"]["n_folds"], cfg["splits"]["embargo_days"]
    if arm.splitter == "shuffled":
        return shuffled_kfold(n_rows=len(frame), n_folds=n_folds, seed=cfg["seed"])
    if arm.splitter == "nopurge":
        return panel_purged_walk_forward(frame["date"], n_folds=n_folds, embargo_days=0, purge=False)
    return panel_purged_walk_forward(frame["date"], frame[f"label_end_{horizon}d"], n_folds=n_folds,
                                     embargo_days=embargo, purge=True)


def run_panel_arm(arm: PanelArm, matrix: pd.DataFrame, row_mask: np.ndarray, horizon: int, cfg: dict,
                  *, columns: list[str] | None = None, keep_predictions: bool = False,
                  linear_rule=None) -> dict:
    """One arm at one horizon over the shared rows. With keep_predictions, the per-fold margins,
    labels, dates and (if linear_rule is given) the linear rule's classes are returned too."""
    columns = columns or feature_columns(cfg)
    label = f"label_{horizon}d"
    frame = matrix.loc[row_mask].reset_index(drop=True)
    rng = np.random.default_rng(PERMUTATION_SEED) if arm.permute_labels else None
    per_fold_f1, per_fold_chance, folds_out = [], [], []
    for fold in make_folds(arm, frame, horizon, cfg):
        train, test = frame.iloc[fold.train_idx], frame.iloc[fold.test_idx]
        train_s, test_s, fallback = scale_per_company(train, test, columns)
        train_labels = train[label].astype(str).to_numpy()
        if rng is not None:
            train_labels = rng.permutation(train_labels)
        y_train = np.array([CLASS_TO_INT[value] for value in train_labels])
        model = XGBClassifier(**cfg["xgboost"])
        model.fit(train_s[columns], y_train, sample_weight=compute_sample_weight("balanced", y_train))
        if list(model.classes_) != [0, 1, 2]:
            raise ValueError("a training fold is missing a class")
        margins = model.predict(test_s[columns], output_margin=True)
        y_pred = np.array([INT_TO_CLASS[int(index)] for index in np.argmax(margins, axis=1)])
        y_true = test[label].astype(str).to_numpy()
        f1 = macro_f1(y_true, y_pred)
        chance = stratified_random_baseline(train_labels, y_true, seed=cfg["seed"])
        per_fold_f1.append(f1)
        per_fold_chance.append(chance)
        shares = {name: float(np.mean(train_labels == name)) for name in CLASS_LABELS}
        record = {"fold": fold.fold_id, "train_rows": int(len(train)), "test_rows": int(len(test)),
                  "test_start": str(pd.Timestamp(test["date"].min()).date()),
                  "test_end": str(pd.Timestamp(test["date"].max()).date()),
                  "macro_f1": f1, "chance": chance, "train_class_shares": shares, "scaling_fallback": fallback,
                  "predicted_counts": {name: int(np.sum(y_pred == name)) for name in CLASS_LABELS},
                  "true_counts": {name: int(np.sum(y_true == name)) for name in CLASS_LABELS}}
        if keep_predictions:
            record.update(margins=np.asarray(margins, dtype=float), y_true=y_true, y_pred=y_pred,
                          dates=test["date"].dt.strftime("%Y-%m-%d").to_numpy(),
                          label_end=pd.to_datetime(test[f"label_end_{horizon}d"]).dt.strftime("%Y-%m-%d").to_numpy(),
                          tickers=test["ticker"].to_numpy())
            if linear_rule is not None:
                record["linear_pred"] = np.asarray(linear_rule(test_s, cfg)).astype(str)
        folds_out.append(record)
    mean_f1, chance = float(np.mean(per_fold_f1)), float(np.mean(per_fold_chance))
    ci_lo, ci_hi = bootstrap_lift_ci(per_fold_f1, per_fold_chance, n_resamples=cfg["leakage_control"]["bootstrap_resamples"],
                                     seed=cfg["seed"])
    threshold = cfg["leakage_control"]["pass_threshold_abs_lift"]
    return {"arm": arm.name, "horizon_days": horizon, "changes": arm.changes, "n_rows": int(len(frame)),
            "n_companies": int(frame["ticker"].nunique()), "n_folds": len(folds_out), "macro_f1": mean_f1,
            "macro_f1_sd": float(np.std(per_fold_f1, ddof=1)), "chance": chance, "lift": mean_f1 - chance,
            "ci_lo": ci_lo, "ci_hi": ci_hi, "threshold": threshold,
            "verdict": verdict(mean_f1 - chance, ci_lo, ci_hi, threshold=threshold),
            "per_fold_f1": [float(x) for x in per_fold_f1], "per_fold_baseline": [float(x) for x in per_fold_chance],
            "folds": folds_out}

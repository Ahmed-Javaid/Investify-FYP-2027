"""Date-block purged walk-forward folds for a multi-company panel (gate_b_20261115_v1).

The unique session dates are cut into n_folds + 1 equal blocks; the first trains only, and
each later block is one test fold, so every company's rows for a date fall in the same
block. Training rows are those dated before the block, minus rows whose label end date is
on or after the block's first date (purge) and rows inside the embargo. With one company
this reproduces investify.harness.splits.expanding_purged_walk_forward exactly.
"""
import numpy as np
import pandas as pd

from investify.harness.splits import Fold

SPLIT_CONTRACT = "panel-date-block-purge-v1"


def panel_purged_walk_forward(dates, label_end_dates=None, *, n_folds: int = 6, embargo_days: int = 5,
                              purge: bool = True) -> list[Fold]:
    if n_folds < 2:
        raise ValueError(f"n_folds must be >= 2, got {n_folds}")
    if type(embargo_days) is not int or embargo_days < 0:
        raise ValueError("embargo_days must be a nonnegative calendar-day count")
    dates = pd.Series(pd.to_datetime(np.asarray(dates))).reset_index(drop=True)
    if dates.isna().any():
        raise ValueError("dates must be nonmissing")
    if not dates.is_monotonic_increasing:
        raise ValueError("panel rows must be sorted by date")
    values = dates.to_numpy(dtype="datetime64[ns]")
    unique = np.unique(values)
    if len(unique) < n_folds + 1:
        raise ValueError("too few dates for the requested folds")
    if purge:
        if label_end_dates is None or len(label_end_dates) != len(dates):
            raise ValueError("purging requires label end dates aligned with the rows")
        endpoints = pd.to_datetime(np.asarray(label_end_dates))
        known = ~pd.isna(endpoints)
        if (endpoints[known] <= values[known]).any():
            raise ValueError("label end dates must follow their feature sessions")
        endpoints = np.asarray(endpoints, dtype="datetime64[ns]")
    folds = []
    for fold_id, block in enumerate(np.array_split(unique, n_folds + 1)[1:]):
        test_idx = np.flatnonzero(np.isin(values, block))
        start = block[0]
        candidates = np.flatnonzero(values < start)
        drop = np.zeros(len(candidates), dtype=bool)
        if purge:
            ends = endpoints[candidates]
            drop |= np.isnat(ends) | (ends >= start)
        drop |= values[candidates] > start - np.timedelta64(embargo_days, "D")
        train_idx = candidates[~drop]
        if train_idx.size == 0:
            raise ValueError(f"fold {fold_id}: purge and embargo removed every training row")
        folds.append(Fold(fold_id=fold_id, train_idx=train_idx, test_idx=test_idx))
    return folds

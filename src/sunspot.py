"""Helper functions"""
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def score_table(predictions):
    records = []
    for name, frame in predictions.groupby("model", sort=False):
        error = frame.error.to_numpy()
        records.append(dict(model=name, n=len(error), RMSE=float(np.sqrt(np.mean(error**2))),
                            MAE=float(np.mean(np.abs(error))), bias=float(np.mean(error)),
                            clipped=int((frame.raw_prediction < 0).sum())))
    return pd.DataFrame(records).set_index("model").sort_values("RMSE", kind="stable")


def interval_radius(errors, coverage=0.90):
    """Finite-sample absolute-error order statistic, descriptive under dependence."""
    values = np.sort(np.abs(np.asarray(errors, dtype=float)))
    if len(values) == 0 or not np.isfinite(values).all():
        raise ValueError("Calibration errors must be nonempty and finite.")
    rank = int(np.ceil((len(values) + 1) * coverage))
    if rank > len(values):
        raise ValueError("Too few calibration errors for the requested coverage.")
    return float(values[rank - 1])


def paired_block_bootstrap(errors_a, errors_b, block_length=6, repetitions=4000, seed=5600):
    """Circular moving-block bootstrap of paired MSE differences (A minus B).

    Resample contiguous months and preserve pairing. This summarizes uncertainty
    in a fixed evaluation period; it does not recreate model selection/training.
    """
    a, b = np.asarray(errors_a), np.asarray(errors_b)
    if a.shape != b.shape or a.ndim != 1 or not 1 <= block_length <= len(a):
        raise ValueError("Require aligned error vectors and a valid block length.")
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(a), size=(repetitions, int(np.ceil(len(a)/block_length))))
    indices = (starts[:, :, None] + np.arange(block_length)) % len(a)
    indices = indices.reshape(repetitions, -1)[:, :len(a)]
    differences = a**2 - b**2
    draws = differences[indices].mean(axis=1)
    return dict(mean_difference=float(differences.mean()),
                lower=float(np.quantile(draws, .025)), upper=float(np.quantile(draws, .975)))

"""Helper functions"""
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SNAPSHOT_SHA256 = "28525cc0adeb43200dc8b5fd858d184cd56f669834a3701b6c34b588ae12fe51"
COLUMNS = ["year", "month", "day", "decimal_year", "sunspot", "station_sd", "n_obs", "definitive"]
EXTRA_FEATURES = ["daily_mean_7", "daily_mean_27", "daily_mean_81", "daily_mean_162",
                  "daily_sd_27", "daily_change_27"]


def load_daily(path, cutoff="2026-10-31", verify_hash=True):
    """Read the semicolon CSV; preserve flags and distinguish zero from missing."""
    path = Path(path)
    digest = sha256(path.read_bytes()).hexdigest()
    if verify_hash and digest != SNAPSHOT_SHA256:
        raise ValueError("Snapshot checksum changed. Restore the supplied file or explicitly document a new analysis.")
    raw = pd.read_csv(path, sep=";", header=None, names=COLUMNS)
    dates = pd.to_datetime(raw[["year", "month", "day"]])
    if dates.duplicated().any() or not dates.is_monotonic_increasing:
        raise ValueError("Dates must be unique and increasing.")
    raw.index = pd.DatetimeIndex(dates, name="date")
    if not raw.index.equals(pd.date_range(raw.index.min(), raw.index.max(), name="date")):
        raise ValueError("Calendar dates are missing from the file.")
    if not raw.definitive.isin([0, 1]).all():
        raise ValueError("Unrecognized definitive/provisional flag.")
    for col in ["sunspot", "station_sd", "n_obs"]:
        if (raw[col] < -1).any():
            raise ValueError(f"Unexpected negative value in {col}.")
        raw[col] = raw[col].replace(-1, np.nan)
    raw = raw.loc[:pd.Timestamp(cutoff)].copy()
    if raw.empty or raw.index.max() != pd.Timestamp(cutoff):
        raise ValueError("The snapshot does not contain the full requested information window.")
    return raw, digest


def monthly_table(daily):
    """Targets use complete calendar months only; never interpolate outcomes."""
    groups = daily.groupby(daily.index.to_period("M"))
    monthly = groups.agg(mean=("sunspot", "mean"), observed_days=("sunspot", "count"),
                         provisional_days=("definitive", lambda x: int((x == 0).sum())))
    monthly.index = monthly.index.to_timestamp("M")
    monthly.index.name = "target_end"
    monthly["expected_days"] = monthly.index.days_in_month
    monthly["complete"] = monthly.observed_days.eq(monthly.expected_days)
    monthly["mean"] = monthly["mean"].where(monthly.complete)
    return monthly


def make_design(daily, start="1981-01-01", max_lags=12):
    """Index each row by forecast origin t, with outcome the next calendar month.

    Features at t use values on/before t. No centered windows, interpolation,
    target-month data, station counts, or provisional flags enter predictors.
    """
    monthly = monthly_table(daily)
    # Prespecify the modern measurement era. Earlier data remain in the audit.
    series = daily.loc[pd.Timestamp(start):, "sunspot"]
    means = monthly.loc[pd.Timestamp(start):, "mean"]
    origins = means.index
    X = pd.DataFrame(index=origins)
    X.index.name = "origin"
    for lag in range(1, max_lags + 1):
        X[f"month_lag_{lag}"] = means.shift(lag - 1).values
    for days in [7, 27, 81, 162]:
        X[f"daily_mean_{days}"] = series.rolling(days, min_periods=days).mean().reindex(origins)
    X["daily_sd_27"] = series.rolling(27, min_periods=27).std(ddof=1).reindex(origins)
    recent = series.rolling(27, min_periods=27).mean()
    X["daily_change_27"] = (recent - recent.shift(27)).reindex(origins)
    X["persistence"] = means.values
    # Arithmetic average of prior monthly means: equal weight per calendar month.
    X["ma3"] = means.rolling(3, min_periods=3).mean().values
    X["ma6"] = means.rolling(6, min_periods=6).mean().values
    X["target_end"] = origins + pd.offsets.MonthEnd(1)
    X["target"] = means.reindex(pd.DatetimeIndex(X.target_end)).to_numpy()
    features = [f"month_lag_{i}" for i in range(1, max_lags + 1)] + EXTRA_FEATURES
    required = features + ["persistence", "ma3", "ma6"]
    valid = X[required].notna().all(axis=1)
    design = X.loc[valid].copy()
    assert (design.target_end > design.index).all()
    return design, monthly


@dataclass(frozen=True)
class Spec:
    name: str
    kind: str
    lags: int = 0
    alpha: float = 0.0

    def as_dict(self):
        return asdict(self)


def feature_names(spec):
    return [f"month_lag_{i}" for i in range(1, spec.lags + 1)] + EXTRA_FEATURES


def fit_at_origin(design, origin, spec):
    """Only labels realized by origin can train a forecast issued at origin."""
    origin = pd.Timestamp(origin)
    train = design.loc[(design.target_end <= origin) & design.target.notna()]
    if train.empty:
        raise ValueError("No realized training labels before this forecast origin.")
    if spec.kind == "baseline":
        return None, train
    estimator = LinearRegression() if spec.kind == "ols" else Ridge(alpha=spec.alpha)
    model = make_pipeline(StandardScaler(), estimator)
    model.fit(train[feature_names(spec)], train.target)
    assert train.target_end.max() <= origin
    return model, train


def predict_at_origin(design, origin, spec):
    origin = pd.Timestamp(origin)
    row = design.loc[[origin]]
    model, train = fit_at_origin(design, origin, spec)
    raw = float(row[spec.name].iloc[0]) if spec.kind == "baseline" else float(model.predict(row[feature_names(spec)])[0])
    return max(0.0, raw), raw, model, train


def backtest(design, specs, target_start, target_end):
    """Expanding-window, monthly refit; model settings remain fixed in each run."""
    rows = design.loc[design.target_end.between(pd.Timestamp(target_start), pd.Timestamp(target_end))]
    if rows.empty or rows.target.isna().any():
        raise ValueError("Evaluation requires observed, complete target months.")
    records = []
    for origin, row in rows.iterrows():
        for spec in specs:
            pred, raw, _, train = predict_at_origin(design, origin, spec)
            records.append(dict(model=spec.name, origin=origin, target_end=row.target_end,
                                actual=float(row.target), prediction=pred, raw_prediction=raw,
                                train_last_target=train.target_end.max(), n_train=len(train)))
    out = pd.DataFrame(records)
    out["error"] = out.actual - out.prediction
    assert (out.train_last_target <= out.origin).all()
    return out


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

"""Date-safe preparation and one-month-ahead forecasting utilities."""
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd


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
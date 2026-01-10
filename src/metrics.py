from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import pandas as pd


@dataclass(frozen=True)
class LatestPrev:
    latest_date: object
    latest_value: float
    prev_date: object
    prev_value: float


def latest_prev_from_timeseries(df: pd.DataFrame, *, date_col: str = "date", value_col: str = "value") -> Optional[LatestPrev]:
    """
    Takes a time series (date/value) and returns the last two valid points.
    """
    if df is None or df.empty:
        return None

    tmp = df[[date_col, value_col]].copy()
    tmp[value_col] = pd.to_numeric(tmp[value_col], errors="coerce")
    tmp = tmp.dropna(subset=[date_col, value_col]).sort_values(date_col)
    if len(tmp) < 2:
        return None

    latest = tmp.iloc[-1]
    prev = tmp.iloc[-2]
    return LatestPrev(
        latest_date=latest[date_col],
        latest_value=float(latest[value_col]),
        prev_date=prev[date_col],
        prev_value=float(prev[value_col]),
    )


def compute_change(latest: float, prev: float) -> tuple[float, Optional[float]]:
    """
    Returns (abs_change, pct_change). pct_change is None if prev is 0 or non-finite.
    """
    abs_change = latest - prev
    if not (math.isfinite(prev) and prev != 0):
        return abs_change, None
    return abs_change, (latest / prev) - 1.0


def make_metric_row(
    *,
    metric: str,
    source: str,
    latest_prev: LatestPrev,
    unit: str,
    show_bp: bool = False,
) -> dict[str, object]:
    abs_change, pct_change = compute_change(latest_prev.latest_value, latest_prev.prev_value)

    row: dict[str, object] = {
        "Metric": metric,
        "LatestDate": latest_prev.latest_date,
        "LatestValue": latest_prev.latest_value,
        "PrevDate": latest_prev.prev_date,
        "PrevValue": latest_prev.prev_value,
        "Change": abs_change,
        "ChangePct": pct_change,
        "Unit": unit,
        "Source": source,
    }

    if show_bp:
        # Input rates are in percent; convert percentage-point change to basis points
        row["ChangeBp"] = abs_change * 100.0

    return row






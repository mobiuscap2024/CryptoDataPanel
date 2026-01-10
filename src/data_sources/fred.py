from __future__ import annotations

import datetime as dt
import io
from typing import Optional

import pandas as pd

from ..config import CONFIG
from ..http import HTTP


def fetch_fred_series(
    series_id: str,
    *,
    cosd: Optional[dt.date] = None,
) -> pd.DataFrame:
    """
    Fetch a FRED series as a (date, value) time series using the public fredgraph.csv endpoint.
    No API key required.
    """
    params: dict[str, str] = {"id": series_id}
    if cosd is not None:
        params["cosd"] = cosd.isoformat()

    csv_text = HTTP.get_text(CONFIG.fred_graph_csv_url, params=params).text
    df = pd.read_csv(io.StringIO(csv_text))

    if df.empty or "observation_date" not in df.columns or series_id not in df.columns:
        return pd.DataFrame(columns=["date", "value"])

    df = df.rename(columns={"observation_date": "date", series_id: "value"})[["date", "value"]].copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
    return df




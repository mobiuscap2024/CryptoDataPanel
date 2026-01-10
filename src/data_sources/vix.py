from __future__ import annotations

import datetime as dt
import io

import pandas as pd

from ..config import CONFIG
from ..http import HTTP


def fetch_vix_history() -> pd.DataFrame:
    """
    Fetches VIX history from CBOE's public CSV.

    Returns DataFrame with:
      - date: datetime.date
      - value: float (VIX close)
    """
    csv_text = HTTP.get_text(CONFIG.cboe_vix_history_csv_url).text
    df = pd.read_csv(io.StringIO(csv_text))

    # Columns are like: DATE, OPEN, HIGH, LOW, CLOSE
    if "DATE" not in df.columns:
        return pd.DataFrame(columns=["date", "value"])

    df = df.rename(columns={"DATE": "date", "CLOSE": "value"})
    df = df[["date", "value"]].copy()

    def _parse_date(x: str) -> dt.date:
        # e.g. 01/02/1990
        return dt.datetime.strptime(str(x), "%m/%d/%Y").date()

    df["date"] = df["date"].map(_parse_date)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)
    return df


